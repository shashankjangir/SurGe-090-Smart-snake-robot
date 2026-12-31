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


# The MuJoCo servo follows its delayed command with almost no extra lag (0.142 to 0.152 s measured with a
# 0.14 s delay), so the whole measured lag is used as the delay.
SIMULATED_RESPONSE_S = 0.0


def trace_lag(times, targets, positions, max_lag=0.6, step=0.01) -> float | None:
    """Seconds by which feedback trails the command, or None when the joint barely moved."""
    times, targets, positions = (np.asarray(v, dtype=float) for v in (times, targets, positions))
    if len(times) < 40 or np.ptp(targets) < 60 or np.any(np.diff(times) <= 0):
        return None
    grid = np.arange(times[0], times[-1], step)
    command, feedback = np.interp(grid, times, targets), np.interp(grid, times, positions)
    shifts = range(int(max_lag / step))
    if len(grid) <= 2 * len(shifts):
        return None
    misfit = [np.mean((command[:len(grid) - k] - feedback[k:]) ** 2) for k in shifts]
    return float(np.argmin(misfit) * step)


def estimate_hardware_dynamics(runs_dir: Path) -> dict[str, Any]:
    """Return empirical tracking error, deadband, and delay bounds."""
    if not runs_dir.exists():
        return {"samples": 0, "calibrated": False}

    errors: list[float] = []
    stall_errors: list[float] = []
    lags: list[float] = []

    for manifest_path in sorted(runs_dir.glob("*.json")):
        try:
            meta = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict) or meta.get("execution") != "hardware":
                continue
            traces: dict[Any, list[tuple[float, float, float]]] = {}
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
                try:
                    sample = (float(row["elapsed_s"]), target, pos)
                    traces.setdefault(row["id"], []).append(sample)
                except (KeyError, TypeError, ValueError):
                    pass
            lags += [lag for trace in traces.values() if (lag := trace_lag(*zip(*trace))) is not None]
        except (OSError, ValueError):
            continue

    if not errors:
        return {"samples": 0, "calibrated": False}

    err_arr = np.asarray(errors, dtype=float)
    deadband_est = float(np.clip(np.percentile(stall_errors, 50) if stall_errors else 3.0, 1.0, 12.0))
    if not lags:
        return {"samples": len(errors), "calibrated": False}
    lag = np.asarray(lags)
    return {
        "samples": len(errors),
        "calibrated": True,
        "median_error_counts": float(np.median(err_arr)),
        "p95_error_counts": float(np.percentile(err_arr, 95)),
        "deadband_range": (max(1.0, deadband_est - 2.0), min(12.0, deadband_est + 3.0)),
        # Measured command-to-position lag, including the servo's own response.
        "lag_traces": len(lags),
        "median_lag_s": float(np.median(lag)),
        "delay_range": tuple(float(v) for v in np.clip(np.percentile(lag, (10, 90)) - SIMULATED_RESPONSE_S, 0.0, 0.40)),
    }
