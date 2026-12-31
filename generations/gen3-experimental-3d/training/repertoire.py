"""MAP-Elites behavioral gait repertoire indexed by forward speed and turn rate."""
import json
import os
from pathlib import Path
from typing import Any

REPERTOIRE_PATH = Path(__file__).with_name("repertoire.json")

# 5 forward-speed bins (m/s) x 5 yaw-rate bins (deg/s)
SPEED_EDGES = (-0.05, 0.03, 0.08, 0.14)
YAW_RATE_EDGES = (-10.0, -3.0, 3.0, 10.0)


def _bin_index(val: float, edges: tuple[float, ...]) -> int:
    for idx, edge in enumerate(edges):
        if val < edge:
            return idx
    return len(edges)


def behavior_cell(metrics: dict[str, Any], duration: float = 10.0) -> str:
    """Map rollout metrics into a discrete (speed_bin, yaw_rate_bin) cell key."""
    dur = max(1e-3, float(duration))
    fwd_mps = float(metrics.get("forward_m", 0.0)) / dur
    yaw_dps = float(metrics.get("delta_yaw_deg", 0.0)) / dur
    return f"s{_bin_index(fwd_mps, SPEED_EDGES)}_y{_bin_index(yaw_dps, YAW_RATE_EDGES)}"


def load_repertoire(path: Path = REPERTOIRE_PATH) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"cells": {}}


def update_repertoire(
    stage: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    *,
    duration: float = 10.0,
    path: Path = REPERTOIRE_PATH,
) -> bool:
    """Insert candidate into its behavioral niche if it beats the current cell occupant."""
    if not metrics.get("valid"):
        return False
    store = load_repertoire(path)
    cells = store.setdefault("cells", {})
    key = behavior_cell(metrics, duration=duration)
    score = float(metrics["score"])
    # Scores from another simulator cannot be compared, so this motion's old cells go and others are simply replaced.
    engine = metrics.get("engine")
    for old in [k for k, cell in cells.items() if cell.get("stage") == stage and cell.get("metrics", {}).get("engine") != engine]:
        del cells[old]
    existing = cells.get(key)
    if existing is None or existing.get("metrics", {}).get("engine") != engine or score > float(existing.get("score", -1e9)):
        cells[key] = {
            "stage": stage,
            "score": score,
            "params": params,
            "metrics": metrics,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return True
    return False
