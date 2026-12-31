"""Read learned-policy runs and their progress, and choose how a run is watched."""
import json
import re
import time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")


def run_folder(training_dir, name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Run names may use letters, digits, - and _ (40 at most)")
    return training_dir / "policy_runs" / name


def list_runs(training_dir, points=200):
    """Newest first, each with its recent progress."""
    found = []
    for path in (training_dir / "policy_runs").glob("*/run.json"):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        progress = []
        try:
            lines = path.with_name("progress.jsonl").read_text(encoding="utf-8").splitlines()
            # Thin long histories evenly and always keep the latest point.
            for line in lines[::max(1, len(lines) // points)] + lines[-1:]:
                progress.append(json.loads(line))
        except (OSError, ValueError):
            pass
        found.append(dict(info, progress=progress, resumable=any(path.with_name("checkpoints").glob("step_*.zip"))))
    return sorted(found, key=lambda run: run.get("updated", 0), reverse=True)


def request_stop(training_dir, name):
    folder = run_folder(training_dir, name)
    if folder.is_dir():
        (folder / "STOP").touch()
        return True
    return False


def read_view(training_dir):
    from training.live_view import read_view
    return read_view(training_dir / "policy_runs")


def save_view(training_dir, change):
    from physics.scenes import SCENES
    from training.live_view import DEFAULT_VIEW, MODES, SPEEDS, replace_json
    if not isinstance(change, dict) or set(change) - set(DEFAULT_VIEW):
        raise ValueError("Unknown training view setting")
    view = read_view(training_dir) | change
    if view["mode"] not in MODES:
        raise ValueError("Mode must be live, fast or preview")
    if type(view["speed"]) is not int or view["speed"] not in SPEEDS:
        raise ValueError("Speed must be 1, 2, 4, or 0 for the fastest")
    if type(view["robot"]) is not int or view["robot"] < 0:
        raise ValueError("Robot must be a whole number from 0")
    if view["place"] is not None and (not isinstance(view["place"], str) or view["place"] not in SCENES):
        raise ValueError("Unknown environment")
    if type(view["difficulty"]) not in (int, float) or not 0 <= view["difficulty"] <= 1:
        raise ValueError("Difficulty must be between 0 and 1")
    folder = training_dir / "policy_runs"
    folder.mkdir(parents=True, exist_ok=True)
    if not replace_json(folder / "view.json", view):
        raise RuntimeError("Could not change the training view. Try again.")
    return view


def read_live(training_dir, after=0.0):
    """Newer frames only. None when no trainer has written lately."""
    try:
        live = json.loads((training_dir / "policy_runs" / "live.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    # Learning from a large batch can pause the pictures for several seconds.
    if time.time() - live["time"] > 30:
        return None
    live["frames"] = [frame for frame in live["frames"] if frame["t"] > after]
    return live
