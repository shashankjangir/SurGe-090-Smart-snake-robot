"""Fit the MuJoCo servo model to logged hardware runs and test it on runs it has not seen.

    python tools/fit_servo.py            report only
    python tools/fit_servo.py --save     also store the fit in robot_params.json

Every third run is held back. The error is simulated against measured joint angle while moving.
"""
import argparse
import copy
import itertools
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gait import COUNTS_PER_RADIAN, NUM_JOINTS, load_map  # noqa: E402
from physics.mujoco_sim import MujocoSimulation  # noqa: E402
from physics.params import PARAMS_PATH, load_params  # noqa: E402
from tools.replay_run import load  # noqa: E402

SECONDS = 15  # of motion per run


def usable_runs(folder=ROOT / "runs"):
    found = []
    for path in sorted(folder.glob("*.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict) or meta.get("execution") != "hardware":
                continue
            ticks = [t for t in load(path) if t[0] in ("align", "motion") and len(t[3]) == NUM_JOINTS]
        except (OSError, ValueError, KeyError):
            continue
        moving = np.array([[t[3][i][0] for i in range(1, NUM_JOINTS + 1)] for t in ticks if t[0] == "motion"])
        if len(moving) >= 60 and np.ptp(moving, axis=0).max() > 60:
            found.append(path)
    return found


def replay_error(path, params):
    """(squared error sum in rad^2, samples, RMS degrees) over the joints that moved."""
    meta = json.loads(path.read_text(encoding="utf-8"))
    ticks = [t for t in load(path) if t[0] in ("align", "motion") and len(t[3]) == NUM_JOINTS]
    sim = MujocoSimulation(load_map(), params=params)
    sim.connect()
    first = np.array([ticks[0][3][i][1] for i in sim.ids], float)
    sim.data.qpos[7:] = (first - sim.zeros) / (sim.signs * COUNTS_PER_RADIAN)
    sim.bank.reset([0], sim.data.qpos[7:])
    sim.start()
    speed, command, measured, simulated, began = float(meta.get("speed") or 3000), [], [], [], None
    for stage, elapsed, interval, joints in ticks:
        sim.step(min(max(interval, 0.005), 0.3))
        if stage == "motion":
            began = elapsed if began is None else began
            if elapsed - began > SECONDS:
                break
            command.append([joints[i][0] for i in sim.ids])
            measured.append([joints[i][1] for i in sim.ids])
            simulated.append(sim.data.qpos[7:].copy())
        sim.write_positions({i: joints[i][0] for i in sim.ids}, speed)
    command, measured = np.array(command, float), np.array(measured, float)
    moved = np.ptp(command, axis=0) > 60
    real = (measured - sim.zeros) / (sim.signs * COUNTS_PER_RADIAN)
    squared = (np.array(simulated) - real)[:, moved] ** 2
    return float(squared.sum()), squared.size, math.degrees(math.sqrt(squared.mean()))


def _job(task):
    path, params = task
    return replay_error(path, params)


def score(pool, paths, params):
    rows = list(pool.map(_job, [(path, params) for path in paths]))
    return math.degrees(math.sqrt(sum(r[0] for r in rows) / sum(r[1] for r in rows))), [r[2] for r in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    runs = usable_runs()
    hidden = runs[2::3]
    fitting = [r for r in runs if r not in hidden]
    print(f"{len(fitting)} runs to fit, {len(hidden)} hidden")
    params = load_params()
    grid = {"delay_s": (0.08, 0.10, 0.12, 0.14, 0.16, 0.20), "stiffness_nm_rad": (10.0, 15.0, 20.0, 30.0, 45.0)}
    with ProcessPoolExecutor(args.workers) as pool:
        start, _ = score(pool, hidden, params)
        # Gear friction is not fitted: these logs give the same error from 0.03 to 0.25 Nm.
        subset = fitting[::max(1, len(fitting) // 12)]
        for _, name in itertools.product(range(2), grid):
            trials = {}
            for value in grid[name]:
                candidate = copy.deepcopy(params)
                candidate["servo"][name] = value
                trials[value] = score(pool, subset, candidate)[0]
            params["servo"][name] = min(trials, key=trials.get)
            print(name, {k: round(v, 2) for k, v in trials.items()}, "->", params["servo"][name], flush=True)
        fit_error, _ = score(pool, fitting, params)
        error, each = score(pool, hidden, params)
    print(f"RMS joint error: fitted runs {fit_error:.2f} deg, hidden runs {error:.2f} deg (before fitting {start:.2f})")
    print(f"Hidden runs within 3 deg: {sum(e <= 3 for e in each)} of {len(each)}; worst {max(each):.1f} deg")
    if args.save:
        raw = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
        for name in grid:
            raw["servo"][name] = dict(value=params["servo"][name], status="fitted",
                                      source=f"tools/fit_servo.py on {len(fitting)} runs; {error:.1f} deg RMS on {len(hidden)} hidden runs")
        PARAMS_PATH.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
