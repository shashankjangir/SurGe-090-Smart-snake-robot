"""Offline unit and smoke tests for Gen 3 headless gait training."""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gait import NUM_JOINTS, load_map
from physics.mujoco_sim import MujocoSimulation
from simulation import SimulationInterface
from training.domain_rand import EpisodeDynamics
from training.gait_evaluator import evaluate_candidate
from training.snake_caterpillar import targets
from training.train_gait import train_stage


class TrainingPipelineTests(unittest.TestCase):
    def test_snake_caterpillar_handoff_and_tail_wrap(self):
        config = load_map()
        frequency = 0.3
        pair_time = 1.0 / (frequency * (NUM_JOINTS // 2))
        zero = {joint["id"]: joint["zero"] for joint in config["joints"]}

        def frame(pair_phase):
            return targets(pair_time * pair_phase, config, math.radians(35), math.radians(10),
                           frequency, 15.0, 0.2)

        def active(positions):
            return {sid for sid, value in positions.items() if value != zero[sid]}

        self.assertEqual(active(frame(0.0)), set())
        self.assertEqual(active(frame(0.5)), {1, 2})
        self.assertEqual(active(frame(1.0)), {2})
        self.assertLess(abs(frame(0.5)[2] - zero[2]), abs(frame(1.0)[2] - zero[2]))
        self.assertEqual(active(frame(1.5)), {2, 3, 4})
        self.assertEqual(active(frame(6.5)), {1, 2, 12})
        for handoff in range(1, 8):
            before, after = frame(handoff - 1e-4), frame(handoff + 1e-4)
            self.assertEqual(before, after)
        for sample in range(161):
            active_ids = active(frame(sample / 20))
            self.assertLessEqual(len(active_ids & set(range(1, NUM_JOINTS + 1, 2))), 1)
            self.assertLessEqual(len(active_ids), 3)

    def test_safety_gate_rejects_out_of_bounds_gait(self):
        config = load_map()
        bad_params = {
            "yaw": 121.0,
            "pitch": 0.0,
            "bias": 0.0,
            "frequency": 0.3,
            "lag": 72.0,
            "offset": 0.0,
        }
        res = evaluate_candidate(None, config, bad_params, EpisodeDynamics(), duration=2.0, ramp=1.0)
        self.assertFalse(res["valid"])
        self.assertEqual(res["score"], -1000.0)

    def test_simulation_reset_restores_pose_velocity_and_mass_scale(self):
        config = load_map()
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            base_mass = sim._base_masses[0]
            sim.p.resetBasePositionAndOrientation(sim.body, [0.4, -0.2, 0.25], [0, 0, 0, 1])
            sim.p.resetJointState(sim.body, 0, targetValue=0.4, targetVelocity=1.2)

            sim.reset(lateral_friction=0.6, anisotropic_x=0.15, mass_scale=1.1)
            pos, _ = sim.p.getBasePositionAndOrientation(sim.body)
            lin_vel, ang_vel = sim.p.getBaseVelocity(sim.body)
            j0_pos, j0_vel, _, _ = sim.p.getJointState(sim.body, 0)
            scaled_mass = sim.p.getDynamicsInfo(sim.body, -1)[0]

            self.assertAlmostEqual(pos[0], 0.0, places=5)
            self.assertAlmostEqual(pos[1], 0.0, places=5)
            self.assertAlmostEqual(pos[2], 0.06, places=5)
            self.assertEqual(list(lin_vel), [0.0, 0.0, 0.0])
            self.assertEqual(list(ang_vel), [0.0, 0.0, 0.0])
            self.assertAlmostEqual(j0_pos, 0.0, places=5)
            self.assertAlmostEqual(j0_vel, 0.0, places=5)
            self.assertAlmostEqual(scaled_mass, base_mass * 1.1, places=4)

            # Second reset with mass_scale=0.9 must scale from base_mass, not 1.1 * base_mass.
            sim.reset(mass_scale=0.9)
            rescaled_mass = sim.p.getDynamicsInfo(sim.body, -1)[0]
            self.assertAlmostEqual(rescaled_mass, base_mass * 0.9, places=4)
            self.assertEqual(len(sim.link_positions()), NUM_JOINTS + 1)
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)

    def test_single_episode_rollout_and_cem_smoke(self):
        config = load_map()
        sim = MujocoSimulation(config)
        try:
            sim.connect()
            res = evaluate_candidate(
                sim,
                config,
                {"yaw": 35.0, "pitch": 20.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 90.0},
                EpisodeDynamics(),
                duration=2.0,
                ramp=1.0,
            )
            self.assertTrue(res["valid"])
            self.assertTrue(all(k in res for k in ("score", "forward_m", "lateral_drift_m", "max_roll_deg")))
        finally:
            sim.disconnect()

    def test_cmaes_train_stage_smoke(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            best_path = Path(tmpdir) / "best_gaits.json"
            record = train_stage(
                "caterpillar_pitch",
                rounds=1,
                pop_size=4,
                elite_k=2,
                duration=2.0,
                ramp=1.0,
                workers=1,
                seed=7,
                best_path=best_path,
            )
            self.assertTrue(best_path.exists())
            saved = json.loads(best_path.read_text(encoding="utf-8"))
            self.assertIn("caterpillar_pitch", saved["stages"])
            self.assertIn("bench_score", record)

    def test_gen3_dashboard_ml_training_route_and_endpoint(self):
        backend_dir = Path(__file__).resolve().parents[1] / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from web_dashboard.web_app import create_app

        app = create_app()
        client = app.test_client()
        page = client.get("/gen3")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('id="tab-ml-training"', html)
        self.assertIn('id="panel-ml-training"', html)
        self.assertIn('id="ml-nn-canvas"', html)

        api = client.get("/api/gen3/ml/gaits")
        self.assertEqual(api.status_code, 200)
        payload = api.get_json()
        self.assertIn("stages", payload)
        self.assertIn("repertoire", payload)
        self.assertTrue(payload["available"])

        ml_status = client.get("/api/gen3/ml/status")
        self.assertEqual(ml_status.status_code, 200)
        self.assertFalse(ml_status.get_json()["running"])
        # Local requests need no login. An unknown motion is refused, so this test never starts real training.
        self.assertEqual(client.post("/api/gen3/ml/train", json={"stage": "no_such_motion"}).status_code, 400)
        self.assertEqual(client.post("/api/gen3/ml/stop", json={}).status_code, 200)

    def test_closed_loop_residual_suite_returns_speed_ratio(self):
        from training.closed_loop import POLICY_KEYS
        from training.train_gait import evaluate_benchmark

        config = load_map()
        params = {k: 0.0 for k in POLICY_KEYS}
        params["_base_params"] = {"yaw": 35.0, "pitch": 20.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 90.0}
        sim = MujocoSimulation(config)
        try:
            sim.connect()
            res = evaluate_benchmark(
                params,
                stage="closed_loop_residual",
                duration=2.0,
                ramp=1.0,
                sim=sim,
                config=config,
            )
            self.assertTrue(res["valid"])
            self.assertIn("speed_ratio", res)
        finally:
            sim.disconnect()

    def test_tripod_benchmark_runs_without_a_worker_pool(self):
        from training.train_gait import CURRICULA, evaluate_benchmark, vector_to_params

        config = load_map()
        params = vector_to_params("tripod_caterpillar", CURRICULA["tripod_caterpillar"]["mean"])
        sim = MujocoSimulation(config)
        try:
            sim.connect()
            res = evaluate_benchmark(params, stage="tripod_caterpillar", duration=2.0, ramp=1.0, sim=sim, config=config)
            self.assertTrue(res["valid"])
        finally:
            sim.disconnect()

    def test_cmaes_and_repertoire_and_system_id_and_closed_loop(self):
        import numpy as np
        from training.cmaes import CMAES
        from training.closed_loop import ClosedLoopResidualPolicy, POLICY_KEYS, evaluate_closed_loop
        from training.repertoire import behavior_cell, load_repertoire, update_repertoire
        from training.system_id import estimate_hardware_dynamics

        # 1. CMA-ES converges toward optimum on 3D quadratic
        rng = np.random.default_rng(123)
        target = np.array([2.0, -1.0, 0.5])
        opt = CMAES(np.array([0.0, 0.0, 0.0]), np.array([1.5, 1.5, 1.5]),
                    np.array([-5.0, -5.0, -5.0]), np.array([5.0, 5.0, 5.0]), pop_size=12, elite_k=4)
        for _ in range(15):
            cands = opt.ask(rng)
            scores = -np.sum((cands - target) ** 2, axis=1)
            mean = opt.tell(cands, scores)
        self.assertLess(float(np.linalg.norm(mean - target)), 0.5)

        # 2. MAP-Elites repertoire stores best per niche
        with tempfile.TemporaryDirectory() as tmpdir:
            rep_path = Path(tmpdir) / "repertoire.json"
            m1 = {"valid": True, "score": 0.5, "forward_m": 1.0, "delta_yaw_deg": 0.0}
            m2 = {"valid": True, "score": 0.9, "forward_m": 1.0, "delta_yaw_deg": 0.0}
            self.assertTrue(update_repertoire("lateral_undulation", {"yaw": 35}, m1, path=rep_path))
            self.assertTrue(update_repertoire("lateral_undulation", {"yaw": 38}, m2, path=rep_path))
            cells = load_repertoire(rep_path)["cells"]
            self.assertEqual(cells[behavior_cell(m2)]["score"], 0.9)

            # 3. System-ID learns from recorded hardware JSON.
            self.assertFalse(estimate_hardware_dynamics(Path(tmpdir))["calibrated"])
            (Path(tmpdir) / "web-test.json").write_text(json.dumps({"execution": "hardware"}), encoding="utf-8")
            samples = Path(tmpdir) / 'samples'
            samples.mkdir()
            wave = lambda t: 2048 + 200 * float(np.sin(2 * np.pi * .3 * t))
            rows = [dict(stage='motion', interval_s=.05, id=1, elapsed_s=n * .05, target_counts=wave(n * .05),
                         position_counts=wave(n * .05 - .25), velocity_raw=20) for n in range(100)]
            untimed = dict(stage='motion', interval_s=.05, id=2, target_counts=2100, position_counts=2095, velocity_raw=0)
            (samples / "web-test.json").write_text(json.dumps([*rows, untimed]), encoding="utf-8")
            fit = estimate_hardware_dynamics(Path(tmpdir))
            self.assertTrue(fit["calibrated"])
            self.assertEqual(fit["samples"], 101)
            self.assertEqual(fit["lag_traces"], 1)
            self.assertAlmostEqual(fit["median_lag_s"], .25, delta=.02)

        # 4. Closed-loop residual policy respects joint bounds and evaluates cleanly in MuJoCo
        config = load_map()
        policy = ClosedLoopResidualPolicy(np.zeros(len(POLICY_KEYS)))
        sim = MujocoSimulation(config)
        try:
            sim.connect()
            res = evaluate_closed_loop(
                sim, config,
                {"yaw": 35.0, "pitch": 0.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 0.0},
                np.zeros(len(POLICY_KEYS)),
                EpisodeDynamics(),
                duration=2.0, ramp=1.0,
            )
            self.assertTrue(res["valid"])
            self.assertIn("mech_energy_j", res)
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)
            policy_targets = policy.compute_targets(
                {j["id"]: j["zero"] for j in config["joints"]},
                config,
                {j["id"]: float(j["zero"]) for j in config["joints"]},
                {j["id"]: 0.0 for j in config["joints"]},
                0.1, 0.0,
            )
            for j in config["joints"]:
                self.assertTrue(j["min"] <= policy_targets[j["id"]] <= j["max"])

    def test_old_simulator_scores_are_replaced_and_the_better_start_is_kept(self):
        from training.repertoire import load_repertoire
        from training.train_gait import SCORE_VERSION, is_current, load_best_gaits, ordered_stages_for_training, save_best_gaits
        from physics.params import body_id
        from training.domain_rand import FLOORS
        old = {"score": 99.0, "valid": True, "forward_m": 9.0, "regimes": 12}
        saved = {"yaw": 0.0, "pitch": 30.0, "bias": 0.0, "frequency": 0.4, "lag": 60.0, "offset": 0.0}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "best_gaits.json"
            save_best_gaits({"stages": {"caterpillar_pitch": dict(params=saved, bench_score=99.0, bench_metrics=old, reward_version=2, train_count=4)}}, path)
            cells = {"s4_y2": dict(stage="caterpillar_pitch", score=99.0, params=saved, metrics=old)}
            path.with_name("repertoire.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")
            record = train_stage("caterpillar_pitch", rounds=1, pop_size=4, elite_k=2, duration=2.0, ramp=1.0, workers=1, seed=7, best_path=path)
            self.assertEqual(record["reward_version"], SCORE_VERSION)
            self.assertLess(record["bench_score"], 50)
            self.assertGreaterEqual(record["bench_score"], record["baseline_metrics"]["score"])
            self.assertEqual(set(record["floors"]), set(FLOORS))
            self.assertFalse(is_current(dict(record, body_id="another body")))
            self.assertTrue(is_current(load_best_gaits(path)["stages"]["caterpillar_pitch"]))
            self.assertTrue(all(c["metrics"]["engine"] == "mujoco" for c in load_repertoire(path.with_name("repertoire.json"))["cells"].values()))
        store = {"stages": {"a": dict(reward_version=SCORE_VERSION, body_id=body_id(), floors=dict.fromkeys(FLOORS), train_count=0), "b": dict(reward_version=2, train_count=9)}}
        self.assertEqual(ordered_stages_for_training(store, ["a", "b"]), ["b", "a"])

    def test_only_a_gait_that_does_its_job_passes(self):
        from training.gait_jobs import judge
        ask = dict(seconds=8, energy_j=40, weight_n=26, strain=.4)
        self.assertLess(judge("serpenoid_3d", 0, 0, 0, **dict(ask, energy_j=0, strain=0))[0], 1)
        fast, passed = judge("sidewinding_right", 0, -1, 0, **ask)
        self.assertTrue(passed)
        self.assertGreater(fast, 1)
        self.assertFalse(judge("sidewinding_left", 0, -1, 0, **ask)[1])
        self.assertFalse(judge("lateral_undulation", .3, .5, 0, **ask)[1])
        self.assertTrue(judge("turning_yaw", 0, .1, -200, **ask)[1])
        self.assertFalse(judge("lateral_undulation_curve", 0, .1, -200, **ask)[1])
        self.assertGreater(judge("lateral_undulation", .5, 0, 0, **ask)[0], judge("lateral_undulation", .6, .5, 40, **ask)[0])

    def test_mirrored_gait_does_the_same_to_the_other_side(self):
        from training.train_gait import CURRICULA, _mirrored_record, vector_to_params
        config, sim = load_map(), MujocoSimulation(load_map())
        sim.connect()
        self.addCleanup(sim.disconnect)
        for stage in ("sidewinding_right", "diagonal_sidewind_right"):
            params = vector_to_params(stage, CURRICULA[stage]["mean"])
            version = {"params": params, "bench_metrics": {}, "baseline_metrics": {}}
            other = _mirrored_record(dict(version, floors={"normal": version}), stage)["floors"]["normal"]["params"]
            one, two = (evaluate_candidate(sim, config, p, EpisodeDynamics(), stage=stage) for p in (params, other))
            self.assertGreater(abs(one["lateral_m"]), .3)
            self.assertAlmostEqual(one["lateral_m"], -two["lateral_m"], delta=.25 * abs(one["lateral_m"]))

    def test_every_left_and_right_gait_is_calibrated_as_a_pair(self):
        from training.train_gait import CURRICULA, MIRROR_PAIRS
        for stage in CURRICULA:
            if "_right" in stage:
                self.assertEqual(MIRROR_PAIRS.get(stage), stage.replace("_right", "_left"))

    def test_belly_skin_makes_slithering_work(self):
        from physics.params import load_params
        gait = {"yaw": 50.0, "pitch": 0.0, "bias": 0.0, "frequency": 0.45, "lag": 72.0, "offset": 0.0}
        moved = {}
        for ratio in (1.0, 1.7):
            params = load_params()
            params["body"]["belly_grip_ratio"] = ratio
            sim = MujocoSimulation(load_map(), params=params)
            sim.connect()
            self.addCleanup(sim.disconnect)
            moved[ratio] = evaluate_candidate(sim, load_map(), gait, EpisodeDynamics(), stage="escape_undulation")["forward_m"]
        self.assertGreater(moved[1.7], 3 * abs(moved[1.0]))

    def test_floor_friction_reaches_the_simulator_and_unstable_runs_are_unsafe(self):
        sim = MujocoSimulation(load_map())
        sim.connect()
        self.addCleanup(sim.disconnect)
        floor = sim.mujoco.mj_name2id(sim.model, sim.mujoco.mjtObj.mjOBJ_GEOM, "floor")
        sim.reset(**EpisodeDynamics(lateral_friction=0.9).as_kwargs())
        self.assertAlmostEqual(sim.model.geom_friction[floor, 0], 0.9)
        sim.reset()
        self.assertAlmostEqual(sim.model.geom_friction[floor, 0], sim.scene["friction"])

        def explode(_):
            raise RuntimeError("Simulation became unstable")
        sim.step = explode
        gait = {"yaw": 30.0, "pitch": 5.0, "bias": 0.0, "frequency": 0.3, "lag": 72.0, "offset": 90.0}
        self.assertFalse(evaluate_candidate(sim, load_map(), gait, EpisodeDynamics(), duration=2.0, ramp=1.0)["valid"])

    def test_gait_training_never_loads_the_old_simulator(self):
        for name in ("train_gait", "gait_evaluator", "domain_rand", "closed_loop", "snake_caterpillar", "repertoire", "autonomous_brain"):
            code = (Path(__file__).resolve().parents[1] / "training" / f"{name}.py").read_text(encoding="utf-8")
            self.assertNotRegex(code, r"from simulation import|import pybullet", name)

    def test_isotropic_2_1_sinus_lifting_and_benchmark_regime(self):
        from training.domain_rand import benchmark_suite
        iso_dyn = dict(benchmark_suite())["middle_grip"]

        config = load_map()
        sim = MujocoSimulation(config)
        try:
            sim.connect()
            res = evaluate_candidate(
                sim,
                config,
                {"yaw": 38.0, "pitch": 18.0, "bias": 0.0, "frequency": 0.35, "lag": 65.0, "offset": -90.0, "pitch_freq_ratio": 2.0},
                iso_dyn,
                duration=2.0,
                ramp=1.0,
                stage="sinus_lift_2_1",
            )
            self.assertTrue(res["valid"])
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)



if __name__ == "__main__":
    unittest.main()
