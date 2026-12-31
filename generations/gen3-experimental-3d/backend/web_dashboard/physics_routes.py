"""Routes for environments, robot values and the brain."""
import importlib.util
import os
import sys

from flask import jsonify, request

from surge_control.data import policy_runs


def register(app, gen3, start_ml_job, ml_job, ml_lock):
    def training():
        return gen3.map_path.parent / "training"

    @app.get("/api/gen3/environments")
    def gen3_environments():
        from physics.params import estimates
        from physics.scenes import describe
        return jsonify(mujoco=importlib.util.find_spec("mujoco") is not None,
                       environments=describe(), estimates=estimates())

    @app.get("/api/gen3/simulation/scene")
    def gen3_scene():
        return jsonify(scene=gen3.simulation_scene())

    @app.post("/api/gen3/simulation/environment")
    def gen3_set_environment():
        data = request.get_json(silent=True) or {}
        gen3.set_environment(data.get("environment"), data.get("difficulty", 0.3), data.get("seed", 0))
        return jsonify(success=True, scene=gen3.simulation_scene())

    @app.get("/api/gen3/ml/policies")
    def gen3_policies():
        from training.goal_policy import list_policies
        policies = [{k: v for k, v in p.items() if k != "cases"} for p in list_policies(training() / "policies")]
        with ml_lock:
            active = ml_job["requested_stage"] == "policy" and ml_job["running"]
            lines = list(ml_job["lines"]) if ml_job["requested_stage"] == "policy" else []
        from physics.params import body_id
        from training.gait_bank import GAITS, missing_gaits
        from training.goal_policy import VERSION
        runs = [dict(run, resumable=run["resumable"] and run.get("version") == VERSION and run.get("model_id") == body_id())
                for run in policy_runs.list_runs(training())]
        calibration = dict(missing=len(missing_gaits(training() / "best_gaits.json")), total=len(GAITS))
        return jsonify(calibration=calibration, policies=policies, runs=runs, active=active, lines=lines[-6:],
                       trainer=all(importlib.util.find_spec(m) for m in ("torch", "stable_baselines3", "mujoco")))

    @app.get("/api/gen3/ml/policies/<name>/cases")
    def gen3_policy_cases(name):
        from training.goal_policy import list_policies
        policy = next((p for p in list_policies(training() / "policies") if p["name"] == name), None)
        if policy is None:
            return jsonify(error="Unknown policy"), 404
        return jsonify(cases=policy.get("cases", []))

    @app.post("/api/gen3/ml/policy/train")
    def gen3_policy_train():
        data = request.get_json(silent=True) or {}
        command = [sys.executable, "-u", "-W", "ignore", "-m", "training.train_policy", "--parent", str(os.getpid())]
        name, resume = data.get("name") or "", data.get("resume") is True
        if data.get("evaluate"):
            policy_runs.run_folder(training(), data["evaluate"])
            return start_ml_job([*command, "--evaluate", data["evaluate"]], stage="policy", optimizer="benchmark", rounds=1)
        steps = data.get("steps", 5_000_000)
        if type(steps) is not int or not 10_000 <= steps <= 2_000_000_000:
            return jsonify(error="Steps must be a whole number from 10,000"), 400
        command += ["--steps", str(steps)]
        if name:
            exists = policy_runs.run_folder(training(), name).exists()
            if exists and not resume:
                return jsonify(error=f"{name} already exists. Resume it or choose another name."), 409
            command += ["--name", name]
        if resume:
            command.append("--resume")
        else:
            from training.gait_bank import missing_gaits
            missing = len(missing_gaits(training() / "best_gaits.json"))
            if missing:
                return jsonify(error=f"Calibrate the gaits for this body first: {missing} are missing"), 409
        return start_ml_job(command, stage="policy", optimizer="ppo", rounds=1)

    @app.get("/api/gen3/ml/policy/view")
    def gen3_training_view():
        """Poses of the watched robot since `after`, and the chosen mode."""
        after = request.args.get("after", 0.0, type=float)
        return jsonify(view=policy_runs.read_view(training()), live=policy_runs.read_live(training(), after))

    @app.post("/api/gen3/ml/policy/view")
    def gen3_set_training_view():
        return jsonify(view=policy_runs.save_view(training(), request.get_json(silent=True) or {}))

    @app.get("/api/gen3/ml/policy/scene")
    def gen3_training_scene():
        from physics.scenes import make_scene, visual
        return jsonify(scene=visual(make_scene(request.args.get("name"), request.args.get("difficulty", type=float),
                                               request.args.get("seed", type=int))))

    def stop_policy():
        """Ask the trainer to save and stop; it exits after the current step."""
        newest = next(iter(policy_runs.list_runs(training(), points=1)), None)
        with ml_lock:
            running = ml_job["running"] and ml_job["requested_stage"] == "policy"
        return bool(running and newest and policy_runs.request_stop(training(), newest["name"]))

    @app.post("/api/gen3/ml/policy/stop")
    def gen3_policy_stop():
        return jsonify(stopping=stop_policy())

    return stop_policy
