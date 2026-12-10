"""Fit simulator dynamics from recorded Gen 3 hardware feedback."""
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


def read_samples(manifest_path):
    """Read JSON telemetry, with a read-only fallback for earlier CSV runs."""
    samples = manifest_path.parent / "samples" / manifest_path.name
    if samples.is_file():
        yield from json.loads(samples.read_text(encoding="utf-8"))
    elif manifest_path.with_suffix(".jsonl").is_file():
        with manifest_path.with_suffix(".jsonl").open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)
    elif manifest_path.with_suffix(".csv").is_file():
        with manifest_path.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
            yield from csv.DictReader(handle)


def estimate_hardware_dynamics(runs_dir: Path) -> dict[str, Any]:
    """Return empirical tracking error, deadband, and delay bounds."""
    if not runs_dir.exists():
        return {"samples": 0, "calibrated": False}

    errors: list[float] = []
    stall_errors: list[float] = []
    intervals: list[float] = []

    for manifest_path in sorted(runs_dir.glob("*.json")):
        try:
            meta = json.loads(manifest_path.read_text(encoding="utf-8"))
            if meta.get("execution") != "hardware":
                continue
            for row in read_samples(manifest_path):
                if row.get("stage") != "motion":
                    continue
                try:
                    dt, target, pos, vel = (float(row.get(field, row.get(legacy))) for field, legacy in
                        (("interval_s", "dt"), ("target_counts", "target"),
                         ("position_counts", "position"), ("velocity_raw", "velocity")))
                except (ValueError, TypeError):
                    continue
                if not all(np.isfinite((dt, target, pos, vel))):
                    continue
                err = abs(target - pos)
                errors.append(err)
                if abs(vel) < 5.0 and err > 0.0:
                    stall_errors.append(err)
                if 0.01 < dt < 0.5:
                    intervals.append(dt)
        except (OSError, ValueError):
            continue

    if not errors:
        return {"samples": 0, "calibrated": False}

    err_arr = np.asarray(errors, dtype=float)
    deadband_est = float(np.clip(np.percentile(stall_errors, 50) if stall_errors else 3.0, 1.0, 12.0))
    mean_dt = float(np.mean(intervals)) if intervals else 0.05
    # Heuristic: bus + radio round-trip delay scales with loop period and tracking error ratio.
    delay_center = float(np.clip(mean_dt * 1.8 + 0.0005 * float(np.median(err_arr)), 0.04, 0.22))
    return {
        "samples": len(errors),
        "calibrated": True,
        "median_error_counts": float(np.median(err_arr)),
        "p95_error_counts": float(np.percentile(err_arr, 95)),
        "deadband_range": (max(1.0, deadband_est - 2.0), min(12.0, deadband_est + 3.0)),
        "delay_range": (max(0.03, delay_center - 0.04), min(0.25, delay_center + 0.05)),
    }
