"""Train the brain: it plays the calibrated gaits to reach a point. Calibrate the gaits first (training.train_gait).

The same command runs on a laptop CPU or an NVIDIA GPU.

    python -m training.train_policy                      new run
    python -m training.train_policy --resume             continue the newest run
    python -m training.train_policy --evaluate NAME      score a finished policy again

Create a file called STOP in the run folder, or press Ctrl+C, to save and stop.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from physics.params import body_id  # noqa: E402
from training.gait_bank import CARD, FLOOR_NAMES, GAITS, snapshot  # noqa: E402
from training.goal_policy import ACTIONS, OBSERVATIONS, POLICY_DIR, VERSION, GoalPolicy  # noqa: E402
from training.live_view import RUNS_DIR, LiveView  # noqa: E402

BASELINE_PATH = Path(__file__).with_name("benchmark_baseline.json")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
GOAL_OVERALL, GOAL_EACH_GROUP = 0.8, 0.5  # share of unseen places the owner wants reached


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def checkpoints(run):
    return sorted((run / "checkpoints").glob("step_*.zip"))


def gpu_robots():
    """The number measured by Check This PC.cmd on this kind of card, if it has been run."""
    try:
        found = json.loads(Path(__file__).with_name("lab_check.json").read_text(encoding="utf-8"))
        return int(found["gpu_physics"]["recommended_robots"])
    except (OSError, ValueError, KeyError):
        return 1024


def choose_run(name, resume):
    if name and not NAME.fullmatch(name):
        raise SystemExit("Names may use letters, digits, - and _ (40 at most).")
    if not resume:
        run = RUNS_DIR / (name or datetime.now().strftime("run-%Y%m%d-%H%M%S"))
        if run.exists():
            raise SystemExit(f"{run.name} already exists. Use --resume or another --name.")
        return run
    runs = [RUNS_DIR / name] if name else sorted(RUNS_DIR.glob("*"), key=lambda p: p.stat().st_mtime)
    runs = [run for run in runs if checkpoints(run)]
    if not runs:
        raise SystemExit("No saved run to resume.")
    return runs[-1]


def export_onnx(model, path):
    import torch

    from training.goal_network import Actor
    device = model.policy.device
    actor = Actor(model.policy).cpu().eval()
    try:
        torch.onnx.export(actor, torch.zeros(1, OBSERVATIONS), str(path), input_names=["obs"], output_names=["action"],
                          dynamic_axes={"obs": {0: "n"}, "action": {0: "n"}}, opset_version=17, dynamo=False)
    finally:
        model.policy.to(device)


def rollout(scenes, choose, table, device="cpu"):
    """One attempt per scene. choose(what the robot sees) -> actions."""
    from training.goal_env import GoalEnv
    env = GoalEnv(len(scenes), device=device, fixed=scenes, randomize=False, table=table)
    try:
        seen, results = env.reset(), [None] * len(scenes)
        while any(r is None for r in results):
            seen, _, done, infos = env.step(choose(seen[:, :OBSERVATIONS]))
            for i in np.flatnonzero(done):
                results[i] = results[i] or infos[i]["result"]
        return results
    finally:
        env.close()


def summary(results):
    groups = defaultdict(list)
    for r in results:
        groups[r["group"]].append(r["reached"])
    share, groups = float(np.mean([r["reached"] for r in results])), {g: float(np.mean(v)) for g, v in groups.items()}
    return dict(success=share, groups=groups, attempts=len(results),
                goal_met=share >= GOAL_OVERALL and min(groups.values()) >= GOAL_EACH_GROUP)


def baseline(scenes, table, device="cpu"):
    """The best single gait for each scene, chosen with hindsight and never changed or steered. Cached for a calibration."""
    # shortcut: only the 8 fastest gaits that passed on a normal floor, because all 43 would take most of an hour.
    cards = {name: dict(zip(CARD, table[name]["normal"]["card"])) for name in GAITS}
    gaits = sorted(GAITS, key=lambda n: -cards[n]["passed"] * (1 + np.hypot(cards[n]["forward"], cards[n]["left"])))[:8]
    key = hashlib.sha256(json.dumps([body_id(), VERSION, table, len(scenes)], sort_keys=True).encode()).hexdigest()[:12]
    try:
        saved = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
        if saved["key"] == key:
            return saved["summary"]
    except (OSError, ValueError, KeyError):
        pass
    print("Scoring single gaits for comparison (once per calibration)", flush=True)
    best = None
    for name in gaits:
        action = np.zeros((len(scenes), ACTIONS))
        action[:, 0] = GAITS.index(name)
        rows = rollout(scenes, lambda _: action, table, device)
        best = rows if best is None else [a if a["reached"] else b for a, b in zip(best, rows)]
    write_json(BASELINE_PATH, dict(key=key, summary=summary(best)))
    return summary(best)


def evaluate(folder, device="cpu"):
    """Score an exported policy on benchmark scenes that training never uses."""
    import onnxruntime
    from training.goal_env import benchmark
    scenes = benchmark()
    session = onnxruntime.InferenceSession(str(folder / "policy.onnx"), providers=["CPUExecutionProvider"])
    table = json.loads((folder / "gaits.json").read_text(encoding="utf-8"))
    results = rollout(scenes, lambda seen: session.run(None, {"obs": seen})[0], table, device)
    info = json.loads((folder / "policy.json").read_text(encoding="utf-8"))
    info.update(benchmark=summary(results), baseline=baseline(scenes, table, device), cases=results)
    write_json(folder / "policy.json", info)
    print(f"Benchmark: policy reached {info['benchmark']['success']:.0%} of goals, "
          f"best single gait {info['baseline']['success']:.0%}. Goal {'met' if info['benchmark']['goal_met'] else 'not met yet'}", flush=True)
    return info


def train(args):
    run = choose_run(args.name, args.resume)
    import torch
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback
    from training.goal_env import LEVELS, GoalEnv, level_names
    from training.goal_network import SimpleRobotPolicy

    previous = json.loads((run / "run.json").read_text(encoding="utf-8")) if args.resume else {}
    if previous and previous.get("version", 1) != VERSION:
        raise SystemExit("This run used the old method. Start a new run.")
    if previous and previous["model_id"] != body_id():
        raise SystemExit("The body changed since this run started. Calibrate the gaits and start a new run.")
    try:
        table = json.loads((run / "gaits.json").read_text(encoding="utf-8")) if previous else snapshot()
    except ValueError as error:
        raise SystemExit(str(error))
    from training.backends import nvidia_available
    gpu = args.device == "gpu" or (args.device == "auto" and nvidia_available())
    robots = args.robots or (gpu_robots() if gpu else 2 * (os.cpu_count() or 4))
    env = GoalEnv(robots, device="gpu" if gpu else "cpu", seed=args.seed + previous.get("steps", 0), level=previous.get("level", 0), table=table)
    # Runs from before practice layouts existed were trained on random ones throughout.
    env.learned = set(previous.get("learned", [n for level in range(env.level + 1) for n in level_names(level)] if previous else []))
    (run / "checkpoints").mkdir(parents=True, exist_ok=True)
    write_json(run / "gaits.json", table)
    (run / "STOP").unlink(missing_ok=True)
    network = "cuda" if gpu and torch.cuda.is_available() else "cpu"
    # Sized for this computer, also on resume, so a run can move between the laptop and a GPU PC.
    steps = 48 if gpu else 256
    batch = min(8192, robots * steps // 4)
    if args.resume:
        model = PPO.load(checkpoints(run)[-1], env=env, device=network, n_steps=steps, batch_size=batch)
    else:
        model = PPO(SimpleRobotPolicy, env, n_steps=steps, batch_size=batch, n_epochs=5, learning_rate=3e-4,
                    gamma=0.995, gae_lambda=0.95, clip_range=0.2, ent_coef=0.002, target_kl=0.03, seed=args.seed, device=network,
                    policy_kwargs=dict(net_arch=[256, 128], log_std_init=-1.0, gait_prior=[
                        2 * float(np.mean([table[name][floor]["card"][-1] for floor in FLOOR_NAMES])) for name in GAITS]))
    view = LiveView(env)
    parent = None
    if args.parent:
        import psutil
        parent = psutil.Process(args.parent)
    started, first_step = time.time(), model.num_timesteps

    def save(finished=False):
        path = run / "checkpoints" / f"step_{model.num_timesteps:012d}.zip"
        model.save(path)
        for old in checkpoints(run)[:-3]:
            old.unlink()
        write_json(run / "run.json", dict(name=run.name, steps=model.num_timesteps, target=args.steps, level=env.level, levels=len(LEVELS), learned=sorted(env.learned),
                                          robots=robots, device=env.backend.name, model_id=body_id(), version=VERSION, finished=finished,
                                          seconds=previous.get("seconds", 0) + time.time() - started, updated=time.time()))

    class Progress(BaseCallback):
        def __init__(self):
            super().__init__()
            self.results, self.saved = deque(maxlen=600), time.time()

        def _dashboard_closed(self):
            if parent is None or parent.is_running():
                return False
            # Nobody reads the output any more, and printing to a closed pipe would end the run unsaved.
            sys.stdout = sys.stderr = open(os.devnull, "w")
            return True

        def _on_rollout_start(self):
            view.new_network(model.policy, model.num_timesteps)

        def _on_step(self):
            self.results.extend(info["result"] for info in self.locals["infos"] if "result" in info)
            view.after_step(self.locals["infos"])
            return not (run / "STOP").exists() and not self._dashboard_closed()

        def _on_rollout_end(self):
            view.learning()
            self._dashboard_closed()
            level, learned = env.level, env.learned
            rate = env.promote()
            per_scene = defaultdict(list)
            for r in self.results:
                per_scene[r["name"]].append(r["reached"])
            rewards = [e["r"] for e in model.ep_info_buffer]
            speed = (model.num_timesteps - first_step) / max(1e-6, time.time() - started)
            row = dict(steps=model.num_timesteps, target=args.steps, level=env.level, levels=len(LEVELS), success=rate,
                       reward=float(np.mean(rewards)) if rewards else None, steps_per_second=round(speed), time=time.time(), places=env.places(),
                       scenes={k: round(float(np.mean(v)), 3) for k, v in per_scene.items()})
            with (run / "progress.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row) + "\n")
            print(f"step {row['steps']:>10,}/{args.steps:,}  level {env.level + 1}/{len(LEVELS)}  reached {rate:4.0%}  "
                  f"{row['steps_per_second']:,} steps/s", flush=True)
            if env.level != level:
                print(f"Level {env.level + 1} unlocked", flush=True)
                self.results.clear()
            for name in sorted(env.learned - learned):
                print(f"Learned {name}: its layout now changes every attempt", flush=True)
            if time.time() - self.saved > 120 or env.level != level or env.learned != learned:
                save()
                self.saved = time.time()

    print(f"Run {run.name}: {robots} robots on {env.backend.name}, network on {network}, from step {first_step:,}", flush=True)
    save()
    try:
        if args.steps > model.num_timesteps:
            model.learn(args.steps - model.num_timesteps, callback=Progress(), reset_num_timesteps=False)
    except KeyboardInterrupt:
        print("Stopping and saving", flush=True)
    finished = model.num_timesteps >= args.steps
    save(finished)
    view.close()
    env.close()
    bundle = POLICY_DIR / run.name
    bundle.mkdir(parents=True, exist_ok=True)
    export_onnx(model, bundle / "policy.onnx")
    write_json(bundle / "gaits.json", table)
    write_json(bundle / "policy.json", dict(version=VERSION, model_id=body_id(), steps=model.num_timesteps, level=env.level,
                                            levels=len(LEVELS), created=time.time(), hardware_ready=False))
    GoalPolicy(run.name)  # fails here rather than in the dashboard if the export is unusable
    print(f"Saved policy {run.name}", flush=True)
    # A stopped run is saved without the benchmark so that stopping is quick; --evaluate adds it later.
    if finished and not args.no_benchmark:
        evaluate(bundle)
    (run / "STOP").unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--steps", type=int, default=5_000_000, help="total steps for the run")
    parser.add_argument("--robots", type=int, default=0, help="0 chooses for this computer")
    parser.add_argument("--device", choices=("auto", "cpu", "gpu"), default="auto")
    parser.add_argument("--name", default="")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--parent", type=int, default=0, help="save and stop when this process ends")
    parser.add_argument("--no-benchmark", action="store_true")
    parser.add_argument("--evaluate", metavar="POLICY")
    args = parser.parse_args()
    if args.evaluate:
        evaluate(POLICY_DIR / args.evaluate)
    else:
        train(args)


if __name__ == "__main__":
    main()
