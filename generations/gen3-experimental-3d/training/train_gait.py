"""Gait calibration: tune every named gait to the present body, once for each floor type. There is no target point.

A version is kept only when it does better on fixed tests. See gait_jobs.py for what counts as doing better.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gait import GAIT_ANGLE_LIMIT_DEG, load_map  # noqa: E402
from physics.mujoco_sim import MujocoSimulation  # noqa: E402
from physics.params import body_id  # noqa: E402
from training.closed_loop import POLICY_KEYS, ClosedLoopResidualPolicy, evaluate_closed_loop  # noqa: E402
from training.cmaes import CMAES  # noqa: E402
from training.domain_rand import FLOORS, EpisodeDynamics, benchmark_suite, sample_dynamics  # noqa: E402
from training.gait_evaluator import build_taper_overrides, evaluate_candidate  # noqa: E402
from training.gait_jobs import TURNS  # noqa: E402
from training.snake_caterpillar import STAGE as SNAKE_CATERPILLAR  # noqa: E402
from training.repertoire import update_repertoire  # noqa: E402
from training.system_id import estimate_hardware_dynamics  # noqa: E402

BEST_GAITS_PATH = Path(__file__).with_name("best_gaits.json")
SCORE_VERSION = 4  # 4: does its named job, per floor type, with the belly skin. Older scores cannot be compared.


def calibrated_floors(record: dict[str, Any] | None) -> set[str]:
    """Floor types this gait has been calibrated for on the present body."""
    if not record or record.get("reward_version") != SCORE_VERSION or record.get("body_id") != body_id():
        return set()
    return set(record.get("floors", {}))


def is_current(record: dict[str, Any] | None) -> bool:
    """True when a gait is calibrated for the present body on every floor type."""
    return calibrated_floors(record) == set(FLOORS)


MIRROR_PAIRS: dict[str, str] = {
    "sidewinding_right": "sidewinding_left",
    "diagonal_sidewind_right": "diagonal_sidewind_left",
    "diagonal_sidewind_right_45": "diagonal_sidewind_left_45",
    "lateral_rolling": "rolling_mirror",
}
MIRROR_PARTNER: dict[str, str] = {
    **MIRROR_PAIRS,
    **{v: k for k, v in MIRROR_PAIRS.items()},
}


def _mirrored_record(rec: dict[str, Any], source_stage: str) -> dict[str, Any]:
    """The same gait to the other side. Half a wave between pitch and yaw swaps left and right exactly."""
    mirrored = json.loads(json.dumps(rec))
    for version in (mirrored, *mirrored["floors"].values()):
        offset = float(version["params"]["offset"])
        version["params"]["offset"] = offset - 180 if offset > 0 else offset + 180
        for name in ("bench_metrics", "baseline_metrics"):
            for key in ("lateral_m", "delta_yaw_deg"):
                version[name][key] = -float(version[name].get(key, 0))
    mirrored["mirrored_from"] = source_stage
    return mirrored


# These two improve another gait instead of making their own wave.
BUILDS_ON = {"taper_overrides": "serpenoid_3d", "closed_loop_residual": "lateral_undulation"}


def ordered_stages_for_training(store: dict[str, Any], stages: list[str]) -> list[str]:
    """Order stages so motions not yet trained in MuJoCo, then the least trained, go first."""
    st = store.get("stages", {})
    return sorted(
        stages,
        key=lambda s: (
            1 if is_current(st.get(s)) else 0,
            s in BUILDS_ON,  # needs its base gait first
            int(st.get(s, {}).get("train_count", 0)),
            st.get(s, {}).get("trained_at") or "",
        ),
    )

CURRICULA: dict[str, dict[str, Any]] = {
    "caterpillar_pitch": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [25.0, 0.30, 72.0],
        "std": [12.0, 0.12, 30.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [5.0, 0.10, 20.0],
        "high": [105.0, 0.58, 150.0],
    },
    "caterpillar_reverse": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [25.0, 0.35, -72.0],
        "std": [12.0, 0.10, 30.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [5.0, 0.10, -150.0],
        "high": [105.0, 0.58, -20.0],
    },
    "lateral_undulation": {
        "keys": ["yaw", "frequency", "lag"],
        "fixed": {"pitch": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [35.0, 0.35, 72.0],
        "std": [15.0, 0.12, 30.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [5.0, 0.10, 20.0],
        "high": [105.0, 0.58, 150.0],
    },
    "lateral_undulation_curve": {
        "keys": ["yaw", "bias", "frequency", "lag"],
        "fixed": {"pitch": 0.0, "offset": 0.0},
        "mean": [42.0, 5.0, 0.42, 85.0],
        "std": [12.0, 4.0, 0.10, 25.0],
        "min_std": [1.5, 0.5, 0.02, 4.0],
        "low": [10.0, 1.0, 0.10, 25.0],
        "high": [75.0, 25.0, 0.55, 145.0],
    },
    "reverse_undulation": {
        "keys": ["yaw", "frequency", "lag"],
        "fixed": {"pitch": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [35.0, -0.35, 72.0],
        "std": [15.0, 0.12, 30.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [5.0, -0.55, 20.0],
        "high": [80.0, -0.10, 150.0],
    },
    "sidewinding_right": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": 90.0},
        "mean": [32.0, 14.0, 0.32, 90.0],
        "std": [12.0, 8.0, 0.10, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [10.0, 4.0, 0.10, 30.0],
        "high": [75.0, 45.0, 0.55, 150.0],
    },
    "sidewinding_left": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": -90.0},
        "mean": [32.0, 14.0, 0.32, 90.0],
        "std": [12.0, 8.0, 0.10, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [10.0, 4.0, 0.10, 30.0],
        "high": [75.0, 45.0, 0.55, 150.0],
    },
    "lateral_rolling": {
        "keys": ["yaw", "pitch", "frequency"],
        "fixed": {"bias": 0.0, "lag": 0.0, "offset": 90.0},
        "mean": [28.0, 28.0, 0.25],
        "std": [10.0, 10.0, 0.08],
        "min_std": [1.5, 1.5, 0.02],
        "low": [10.0, 10.0, 0.10],
        "high": [65.0, 65.0, 0.50],
    },
    "rolling_mirror": {
        "keys": ["yaw", "pitch", "frequency"],
        "fixed": {"bias": 0.0, "lag": 0.0, "offset": -90.0},
        "mean": [25.0, 25.0, 0.35],
        "std": [10.0, 10.0, 0.08],
        "min_std": [1.5, 1.5, 0.02],
        "low": [10.0, 10.0, 0.10],
        "high": [65.0, 65.0, 0.50],
    },
    "corkscrew": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": 90.0},
        "mean": [30.0, 30.0, 0.38, 108.0],
        "std": [10.0, 10.0, 0.08, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [10.0, 10.0, 0.10, 45.0],
        "high": [65.0, 65.0, 0.52, 160.0],
    },
    "sinus_lifting": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": 0.0},
        "mean": [25.0, 30.0, 0.38, 90.0],
        "std": [10.0, 10.0, 0.08, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [10.0, 10.0, 0.10, 30.0],
        "high": [65.0, 65.0, 0.52, 150.0],
    },
    "sinus_lift_2_1": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0, "pitch_freq_ratio": 2.0},
        "mean": [38.0, 18.0, 0.35, 65.0, -90.0],
        "std": [12.0, 8.0, 0.08, 25.0, 45.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0],
        "low": [12.0, 6.0, 0.12, 20.0, -180.0],
        "high": [65.0, 35.0, 0.45, 130.0, 180.0],
    },
    "tripod_caterpillar": {
        "keys": ["pitch", "frequency", "lag", "tripod_deg"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [24.0, 0.30, 85.0, 10.0],
        "std": [8.0, 0.08, 25.0, 4.0],
        "min_std": [1.5, 0.02, 4.0, 1.0],
        "low": [10.0, 0.10, 35.0, 4.0],
        "high": [45.0, 0.50, 140.0, 22.0],
    },
    "rectilinear_creep": {
        "keys": ["pitch", "bias", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "offset": 0.0},
        "mean": [12.0, 5.0, 0.20, 60.0],
        "std": [6.0, 3.0, 0.06, 20.0],
        "min_std": [1.0, 0.5, 0.02, 4.0],
        "low": [5.0, 0.0, 0.10, 30.0],
        "high": [28.0, 15.0, 0.35, 110.0],
    },
    "rectilinear_high_arch": {
        "keys": ["pitch", "bias", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "offset": 0.0},
        "mean": [28.0, 10.0, 0.25, 90.0],
        "std": [8.0, 4.0, 0.08, 25.0],
        "min_std": [1.5, 0.5, 0.02, 4.0],
        "low": [14.0, 2.0, 0.10, 45.0],
        "high": [50.0, 25.0, 0.45, 135.0],
    },
    "diagonal_sidewind_right": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [35.0, 20.0, 0.30, 72.0, 45.0],
        "std": [10.0, 8.0, 0.08, 20.0, 15.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 3.0],
        "low": [15.0, 8.0, 0.12, 35.0, 15.0],
        "high": [65.0, 40.0, 0.50, 130.0, 75.0],
    },
    "diagonal_sidewind_left": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [35.0, 20.0, 0.30, 72.0, -45.0],
        "std": [10.0, 8.0, 0.08, 20.0, 15.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 3.0],
        "low": [15.0, 8.0, 0.12, 35.0, -75.0],
        "high": [65.0, 40.0, 0.50, 130.0, -15.0],
    },
    "high_wavenumber_slither": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0, "pitch_freq_ratio": 2.0},
        "mean": [35.0, 8.0, 0.35, 135.0, -90.0],
        "std": [10.0, 5.0, 0.08, 15.0, 35.0],
        "min_std": [1.5, 1.0, 0.02, 4.0, 5.0],
        "low": [15.0, 3.0, 0.12, 95.0, -180.0],
        "high": [65.0, 25.0, 0.50, 160.0, 180.0],
    },
    "escape_undulation": {
        "keys": ["yaw", "frequency", "lag"],
        "fixed": {"pitch": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [50.0, 0.45, 72.0],
        "std": [12.0, 0.08, 20.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [25.0, 0.20, 40.0],
        "high": [75.0, 0.58, 120.0],
    },
    "sinus_lift_2_1_turn": {
        "keys": ["yaw", "pitch", "bias", "frequency", "lag", "offset"],
        "fixed": {"pitch_freq_ratio": 2.0},
        "mean": [36.0, 16.0, 12.0, 0.32, 65.0, -90.0],
        "std": [10.0, 6.0, 6.0, 0.08, 20.0, 35.0],
        "min_std": [1.5, 1.5, 1.0, 0.02, 4.0, 5.0],
        "low": [12.0, 6.0, 2.0, 0.12, 25.0, -180.0],
        "high": [60.0, 32.0, 30.0, 0.45, 120.0, 180.0],
    },
    "isotropic_tripod_arch": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [18.0, 26.0, 0.25, 90.0, 45.0],
        "std": [8.0, 8.0, 0.07, 20.0, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0],
        "low": [5.0, 12.0, 0.10, 45.0, -90.0],
        "high": [38.0, 48.0, 0.45, 135.0, 90.0],
    },
    "channel_concertina": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": 0.0},
        "mean": [42.0, 15.0, 0.25, 108.0],
        "std": [12.0, 6.0, 0.07, 22.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [18.0, 5.0, 0.10, 60.0],
        "high": [70.0, 35.0, 0.45, 150.0],
    },
    "self_learn_forward": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset", "pitch_freq_ratio"],
        "fixed": {"bias": 0.0},
        "mean": [40.0, 20.0, 0.35, 70.0, -90.0, 2.0],
        "std": [18.0, 12.0, 0.10, 30.0, 60.0, 0.45],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0, 0.05],
        "low": [5.0, 0.0, 0.10, 20.0, -180.0, 0.8],
        "high": [105.0, 75.0, 0.55, 150.0, 180.0, 2.4],
    },
    "serpenoid_3d": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [35.0, 20.0, 0.38, 72.0, 90.0],
        "std": [15.0, 10.0, 0.12, 30.0, 45.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0],
        "low": [5.0, 0.0, 0.10, 20.0, -180.0],
        "high": [80.0, 65.0, 0.55, 150.0, 180.0],
    },
    "turning_yaw": {
        "keys": ["yaw", "pitch", "bias", "frequency", "lag"],
        "fixed": {"offset": 90.0},
        "mean": [30.0, 15.0, 18.0, 0.35, 72.0],
        "std": [12.0, 8.0, 10.0, 0.10, 25.0],
        "min_std": [1.5, 1.5, 1.5, 0.02, 4.0],
        "low": [5.0, 0.0, 5.0, 0.10, 20.0],
        "high": [70.0, 50.0, 45.0, 0.55, 140.0],
    },
    "taper_overrides": {
        "keys": ["head_gain", "tail_gain"],
        "fixed": {},
        "mean": [0.85, 1.15],
        "std": [0.25, 0.25],
        "min_std": [0.03, 0.03],
        "low": [0.25, 0.25],
        "high": [1.50, 1.50],
    },
    "closed_loop_residual": {
        "keys": list(POLICY_KEYS),
        "fixed": {},
        "mean": [0.0] * len(POLICY_KEYS),
        "std": [0.25] * len(POLICY_KEYS),
        "min_std": [0.02] * len(POLICY_KEYS),
        "low": [-1.0] * len(POLICY_KEYS),
        "high": [1.0] * len(POLICY_KEYS),
    },

    # === Additional curriculum stages for all 42 presets ===
    "pitch_wave_5": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 90.0},
        "mean": [5.0, 0.10, 90.0],
        "std": [3.0, 0.05, 30.0],
        "min_std": [0.5, 0.01, 4.0],
        "low": [2.0, 0.05, 30.0],
        "high": [15.0, 0.20, 150.0],
    },
    "pitch_wave_10": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 90.0},
        "mean": [10.0, 0.10, 90.0],
        "std": [5.0, 0.05, 30.0],
        "min_std": [1.0, 0.01, 4.0],
        "low": [5.0, 0.05, 30.0],
        "high": [20.0, 0.20, 150.0],
    },
    "caterpillar_crawl_10_commissioning": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [10.0, 0.10, -72.0],
        "std": [5.0, 0.05, 30.0],
        "min_std": [1.0, 0.01, 4.0],
        "low": [5.0, 0.05, -150.0],
        "high": [20.0, 0.20, -20.0],
    },
    "caterpillar_crawl_20": {
        "keys": ["pitch", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [20.0, 0.25, -72.0],
        "std": [8.0, 0.10, 30.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [10.0, 0.10, -150.0],
        "high": [35.0, 0.40, -20.0],
    },
    "sinus_lift_2_1_isotropic": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0, "pitch_freq_ratio": 2.0},
        "mean": [38.0, 18.0, 0.35, 65.0, -90.0],
        "std": [12.0, 8.0, 0.08, 25.0, 45.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0],
        "low": [12.0, 6.0, 0.12, 20.0, -180.0],
        "high": [65.0, 35.0, 0.45, 130.0, 180.0],
    },
    "tripod_caterpillar_isotropic": {
        "keys": ["pitch", "frequency", "lag", "tripod_deg"],
        "fixed": {"yaw": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [24.0, 0.30, 85.0, 10.0],
        "std": [8.0, 0.08, 25.0, 4.0],
        "min_std": [1.5, 0.02, 4.0, 1.0],
        "low": [10.0, 0.10, 35.0, 4.0],
        "high": [45.0, 0.50, 140.0, 22.0],
    },
    "rectilinear_creep_low_profile": {
        "keys": ["pitch", "bias", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "offset": 0.0},
        "mean": [12.0, 5.0, 0.20, 60.0],
        "std": [6.0, 3.0, 0.06, 20.0],
        "min_std": [1.0, 0.5, 0.02, 4.0],
        "low": [5.0, 0.0, 0.10, 30.0],
        "high": [28.0, 15.0, 0.35, 110.0],
    },
    "rectilinear_high_arch_progression": {
        "keys": ["pitch", "bias", "frequency", "lag"],
        "fixed": {"yaw": 0.0, "offset": 0.0},
        "mean": [28.0, 10.0, 0.25, 90.0],
        "std": [8.0, 4.0, 0.08, 25.0],
        "min_std": [1.5, 0.5, 0.02, 4.0],
        "low": [14.0, 2.0, 0.10, 45.0],
        "high": [50.0, 25.0, 0.45, 135.0],
    },
    "diagonal_sidewind_right_45": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [35.0, 20.0, 0.30, 72.0, 45.0],
        "std": [10.0, 8.0, 0.08, 20.0, 15.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 3.0],
        "low": [15.0, 8.0, 0.12, 35.0, 15.0],
        "high": [65.0, 40.0, 0.50, 130.0, 75.0],
    },
    "diagonal_sidewind_left_45": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [35.0, 20.0, 0.30, 72.0, -45.0],
        "std": [10.0, 8.0, 0.08, 20.0, 15.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 3.0],
        "low": [15.0, 8.0, 0.12, 35.0, -75.0],
        "high": [65.0, 40.0, 0.50, 130.0, -15.0],
    },
    "high_wavenumber_slither_base": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0, "pitch_freq_ratio": 2.0},
        "mean": [35.0, 8.0, 0.35, 135.0, -90.0],
        "std": [10.0, 5.0, 0.08, 15.0, 35.0],
        "min_std": [1.5, 1.0, 0.02, 4.0, 5.0],
        "low": [15.0, 3.0, 0.12, 95.0, -180.0],
        "high": [65.0, 25.0, 0.50, 160.0, 180.0],
    },
    "escape_undulation_fast": {
        "keys": ["yaw", "frequency", "lag"],
        "fixed": {"pitch": 0.0, "bias": 0.0, "offset": 0.0},
        "mean": [50.0, 0.45, 72.0],
        "std": [12.0, 0.08, 20.0],
        "min_std": [1.5, 0.02, 4.0],
        "low": [25.0, 0.20, 40.0],
        "high": [75.0, 0.58, 120.0],
    },
    "sinus_lift_2_1_turn_bias": {
        "keys": ["yaw", "pitch", "bias", "frequency", "lag", "offset"],
        "fixed": {"pitch_freq_ratio": 2.0},
        "mean": [36.0, 16.0, 12.0, 0.32, 65.0, -90.0],
        "std": [10.0, 6.0, 6.0, 0.08, 20.0, 35.0],
        "min_std": [1.5, 1.5, 1.0, 0.02, 4.0, 5.0],
        "low": [12.0, 6.0, 2.0, 0.12, 25.0, -180.0],
        "high": [60.0, 32.0, 30.0, 0.45, 120.0, 180.0],
    },
    "isotropic_tripod_arch_3d": {
        "keys": ["yaw", "pitch", "frequency", "lag", "offset"],
        "fixed": {"bias": 0.0},
        "mean": [18.0, 26.0, 0.25, 90.0, 45.0],
        "std": [8.0, 8.0, 0.07, 20.0, 25.0],
        "min_std": [1.5, 1.5, 0.02, 4.0, 5.0],
        "low": [5.0, 12.0, 0.10, 45.0, -90.0],
        "high": [38.0, 48.0, 0.45, 135.0, 90.0],
    },
    "channel_concertina_brace": {
        "keys": ["yaw", "pitch", "frequency", "lag"],
        "fixed": {"bias": 0.0, "offset": 0.0},
        "mean": [42.0, 15.0, 0.25, 108.0],
        "std": [12.0, 6.0, 0.07, 22.0],
        "min_std": [1.5, 1.5, 0.02, 4.0],
        "low": [18.0, 5.0, 0.10, 60.0],
        "high": [70.0, 35.0, 0.45, 150.0],
    },
    SNAKE_CATERPILLAR: {
        "keys": ["yaw", "pitch"],
        "fixed": {"bias": 0.0, "frequency": 0.30, "lag": 60.0, "offset": 30.0},
        "mean": [35.0, 10.0],
        "std": [5.0, 2.0],
        "min_std": [1.0, 0.5],
        "low": [0.0, 0.0],
        "high": [35.0, 10.0],
    },
}

# Gaits with a wide swing may use all of it. Gaits that are small on purpose keep their own limit.
for _spec in CURRICULA.values():
    _spec["high"] = [float(GAIT_ANGLE_LIMIT_DEG) if key in ("yaw", "pitch") and high >= 60 else high
                     for key, high in zip(_spec["keys"], _spec["high"])]

_WORKER_SIM = None
_WORKER_CONFIG = None


def _init_worker() -> None:
    global _WORKER_SIM, _WORKER_CONFIG
    _WORKER_CONFIG = load_map()
    _WORKER_SIM = MujocoSimulation(_WORKER_CONFIG)
    _WORKER_SIM.connect()


def _eval_worker(task: tuple[dict[str, Any], EpisodeDynamics, float, float, str]) -> dict[str, Any]:
    params, dynamics, duration, ramp, stage = task
    if stage == "closed_loop_residual":
        vec = np.array([params[k] for k in POLICY_KEYS], dtype=float)
        return evaluate_closed_loop(
            _WORKER_SIM,
            _WORKER_CONFIG,
            params["_base_params"],
            vec,
            dynamics,
            duration=duration,
            ramp=ramp,
        )
    return evaluate_candidate(
        _WORKER_SIM,
        _WORKER_CONFIG,
        params,
        dynamics,
        duration=duration,
        ramp=ramp,
        stage=stage,
    )


def vector_to_params(stage: str, vec: np.ndarray, base_params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Map a CEM parameter vector into a full gait dictionary (angles in degrees)."""
    spec = CURRICULA[stage]
    params: dict[str, Any] = dict(base_params or {})
    params.update(spec["fixed"])
    values = {k: round(float(v), 4) for k, v in zip(spec["keys"], vec)}
    if stage == "taper_overrides":
        params.setdefault("yaw", 35.0)
        params.setdefault("pitch", 20.0)
        params.setdefault("bias", 0.0)
        params.setdefault("frequency", 0.38)
        params.setdefault("lag", 72.0)
        params.setdefault("offset", 90.0)
        params["head_gain"] = values["head_gain"]
        params["tail_gain"] = values["tail_gain"]
        params["overrides"] = build_taper_overrides(values["head_gain"], values["tail_gain"])
    elif stage == "tripod_caterpillar":
        params.update(values)
        tripod = values["tripod_deg"]
        params["overrides"] = {
            str(sid): {"enabled": True, "gain": 0.0, "bias": round(tripod if ((sid // 2) % 2 == 1) else -tripod, 4)}
            for sid in range(2, 13, 2)
        }
    elif stage == "closed_loop_residual":
        base = dict(base_params or {
            "yaw": 38.55, "pitch": 0.0, "bias": 0.0,
            "frequency": 0.37, "lag": 58.08, "offset": 0.0,
        })
        params.update(values)
        params["_base_params"] = base
    else:
        params.update(values)
    return params


def load_best_gaits(path: Path = BEST_GAITS_PATH) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"stages": {}, "updated_at": None}


def save_best_gaits(data: dict[str, Any], path: Path = BEST_GAITS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def evaluate_benchmark(
    params: dict[str, Any],
    *,
    stage: str,
    duration: float,
    ramp: float,
    sim=None,
    config: dict | None = None,
    pool: ProcessPoolExecutor | None = None,
    floor: str = "normal",
) -> dict[str, Any]:
    """Evaluate a candidate on the fixed test conditions of one floor type."""
    suite = benchmark_suite(floor)
    tasks = [(params, dyn, duration, ramp, stage) for _, dyn in suite]
    if pool is not None:
        results = list(pool.map(_eval_worker, tasks))
    elif stage == "closed_loop_residual":
        vec = np.array([params[k] for k in POLICY_KEYS], dtype=float)
        results = [evaluate_closed_loop(sim, config, params["_base_params"], vec, d, duration=duration, ramp=ramp) for _, d, _, _, _ in tasks]
    else:
        results = [evaluate_candidate(sim, config, p, d, duration=duration, ramp=ramp, stage=stage) for p, d, _, _, _ in tasks]

    valid = all(r["valid"] for r in results)
    if not valid:
        return {"score": -1000.0, "valid": False, "passed": False, "forward_m": 0.0, "lateral_m": 0.0, "lateral_drift_m": 0.0, "max_roll_deg": 0.0}
    scores = [float(r["score"]) for r in results]
    tests_passed = sum(r["passed"] for r in results)
    passed = tests_passed == len(results)
    # Blend mean and worst test; a gait that fails any test stays below 1, under every gait that passes them all.
    robust_score = 0.65 * float(np.mean(scores)) + 0.35 * float(np.min(scores))
    return {
        "score": robust_score if passed else min(robust_score, tests_passed / len(results) - 0.01),
        "passed": passed,
        "tests_passed": tests_passed,
        "mean_score": float(np.mean(scores)),
        "min_score": float(np.min(scores)),
        "valid": True,
        "forward_m": float(np.mean([r["forward_m"] for r in results])),
        "lateral_m": float(np.mean([r["lateral_m"] for r in results])),
        "lateral_drift_m": float(np.mean([r["lateral_drift_m"] for r in results])),
        "delta_yaw_deg": float(np.mean([r["delta_yaw_deg"] for r in results])),
        "max_roll_deg": float(np.max([r["max_roll_deg"] for r in results])),
        "speed_ratio": float(results[0].get("speed_ratio", 0.0)),
        "width_m": float(np.max([r["width_m"] for r in results])),
        "torque_rms": float(np.mean([r["torque_rms"] for r in results])),
        "mech_energy_j": float(np.mean([r["mech_energy_j"] for r in results])),
        "seconds": duration - ramp,  # moving time, for speeds
        "regimes": len(suite),
        "engine": "mujoco",
    }


def _run_all(pool, sim, config, tasks):
    if pool is not None:
        return list(pool.map(_eval_worker, tasks))
    global _WORKER_SIM, _WORKER_CONFIG
    _WORKER_SIM, _WORKER_CONFIG = sim, config
    return [_eval_worker(task) for task in tasks]


def _starts(stage, base_params, saved):
    """Settings worth starting from: hand-made first, then saved, each also with the wave or the bend the other way round."""
    spec = CURRICULA[stage]
    starts = [vector_to_params(stage, np.array(spec["mean"], float), base_params)] + ([saved] if saved else [])
    for key in ("lag", "bias") if stage in TURNS else ("lag",):
        if key in spec["keys"]:
            starts += [dict(params, **{key: -params[key]}) for params in starts]
    return starts


def _train_floor(stage, floor, *, base_params, saved, rounds, pop_size, elite_k, duration, ramp, pause, deadline, rng, optimizer, hw_fit,
                 sim, config, pool):
    """Search for the best settings on one floor type. Returns a version and whether the search finished."""
    spec = CURRICULA[stage]

    def test(params):
        return evaluate_benchmark(params, stage=stage, duration=duration, ramp=ramp, sim=sim, config=config, pool=pool, floor=floor)

    starts = [(params, test(params)) for params in _starts(stage, base_params, saved)]
    baseline = starts[0][1]
    best, bench = max(starts, key=lambda item: item[1]["score"])
    low, high = np.array(spec["low"], float), np.array(spec["high"], float)
    for k, key in enumerate(spec["keys"]):
        if key in ("lag", "bias") and best[key] * spec["mean"][k] < 0:
            low[k], high[k] = -high[k], -low[k]
    mean = np.clip([best[key] for key in spec["keys"]], low, high)
    std, min_std = np.array(spec["std"], float), np.array(spec["min_std"], float)
    cma = CMAES(mean, std, low, high, pop_size=pop_size, elite_k=elite_k) if optimizer == "cmaes" else None
    print(f"[{stage}] baseline bench_score={baseline['score']:.3f} fwd={baseline['forward_m']:.3f}m lat={baseline['lateral_m']:.3f}m", flush=True)

    for r in range(1, rounds + 1):
        if deadline is not None and time.monotonic() >= deadline:
            return best, bench, baseline, False
        candidates = cma.ask(rng) if cma is not None else np.clip(rng.normal(mean, std, size=(pop_size, len(mean))), low, high)
        # Every candidate of a round meets the same conditions, so luck with the floor does not decide.
        conditions = sample_dynamics(rng, hw_fit=hw_fit, floor=floor)
        tried = [vector_to_params(stage, vec, base_params) for vec in candidates]
        scores = np.array([res["score"] for res in _run_all(pool, sim, config, [(p, conditions, duration, ramp, stage) for p in tried])], float)
        order = np.argsort(scores)
        elites = candidates[order[-min(elite_k, pop_size):]]
        if cma is not None:
            mean = cma.tell(candidates, scores)
        else:
            mean = 0.7 * elites.mean(axis=0) + 0.3 * mean
            std = np.maximum(min_std, 0.7 * elites.std(axis=0) + 0.3 * std)
        status, shown = "KEPT BEST", None
        for params in (vector_to_params(stage, mean, base_params), tried[order[-1]]):
            result = test(params)
            if shown is None or result["score"] > shown["score"]:
                shown = result
            if result["valid"] and result["score"] > bench["score"]:
                best, bench, status = params, result, "UPGRADED"
        print(f"[{stage}] round {r}/{rounds} elite_mean={np.sort(scores)[-min(elite_k, pop_size):].mean():.3f} bench={shown['score']:.3f} "
              f"fwd={shown['forward_m']:.3f}m lat={shown['lateral_m']:.3f}m -> {status} (best={bench['score']:.3f})", flush=True)
        if pause > 0:
            time.sleep(pause)
    return best, bench, baseline, True


def train_stage(
    stage: str,
    *,
    rounds: int = 8,
    pop_size: int = 24,
    elite_k: int = 6,
    duration: float = 10.0,
    ramp: float = 2.0,
    workers: int = 3,
    pause: float = 0.0,
    deadline: float | None = None,
    seed: int = 42,
    optimizer: str = "cmaes",
    best_path: Path = BEST_GAITS_PATH,
    hardware_fit: dict | None = None,
    pool: ProcessPoolExecutor | None = None,
) -> dict[str, Any]:
    """Calibrate one gait for every floor type. Each finished floor is saved, so a stopped calibration continues there."""
    rng = np.random.default_rng(seed)
    store = load_best_gaits(best_path)
    hw_fit = estimate_hardware_dynamics(ROOT / "runs") if hardware_fit is None else hardware_fit
    before = store.setdefault("stages", {}).get(stage) or {}
    done = calibrated_floors(before)
    floors = {name: before["floors"][name] for name in FLOORS if name in done}
    count, record = int(before.get("train_count", 0)) if done else 0, before
    todo = [name for name in FLOORS if name not in done] or list(FLOORS)  # a finished gait is tuned further

    sim = config = own_pool = None
    try:
        if pool is None and workers > 1:
            pool = own_pool = ProcessPoolExecutor(max_workers=workers, initializer=_init_worker)
        elif pool is None:
            config = load_map()
            sim = MujocoSimulation(config)
            sim.connect()
        for floor in todo:
            print(f"Calibrating {stage} for a {floor} floor", flush=True)
            base_params = None
            if stage in BUILDS_ON and BUILDS_ON[stage] in store["stages"]:
                base = store["stages"][BUILDS_ON[stage]]
                base_params = dict(base.get("floors", {}).get(floor, base)["params"])
                base_params.pop("overrides", None)
            # The version of another floor is a better start than settings for another body.
            saved = (floors.get(floor) or next(iter(floors.values()), None) or before).get("params")
            if saved and stage in BUILDS_ON:
                keys = CURRICULA[stage]["keys"]
                saved = vector_to_params(stage, [saved[k] for k in keys], base_params) if all(k in saved for k in keys) else None
            params, bench, baseline, finished = _train_floor(
                stage, floor, base_params=base_params, saved=saved, rounds=rounds, pop_size=pop_size, elite_k=elite_k, duration=duration,
                ramp=ramp, pause=pause, deadline=deadline, rng=rng, optimizer=optimizer, hw_fit=hw_fit, sim=sim, config=config, pool=pool)
            if not finished:
                break
            floors[floor] = {"params": {k: v for k, v in params.items() if k != "_base_params"}, "bench_score": bench["score"],
                             "passed": bench["passed"], "bench_metrics": bench, "baseline_metrics": baseline}
            # Presets and older readers use the top level, which is the version for a normal floor.
            record = dict(floors.get("normal", floors[floor]), floors=dict(floors), body_id=body_id(), reward_version=SCORE_VERSION,
                          optimizer=optimizer, trained_at=datetime.now(timezone.utc).isoformat(), train_count=count + 1)
            store["stages"][stage] = record
            partner = MIRROR_PARTNER.get(stage)
            if partner and is_current(record):
                other = store["stages"].get(partner)
                if not is_current(other) or record["bench_score"] >= other["bench_score"]:
                    store["stages"][partner] = _mirrored_record(record, stage)
            store.update(last_trained_stage=stage, updated_at=record["trained_at"])
            save_best_gaits(store, best_path)
            print(f"{stage} on a {floor} floor: {'works' if bench['passed'] else 'does not work'}, "
                  f"{bench['tests_passed']} of {bench['regimes']} tests passed", flush=True)
        if is_current(record):
            repertoire = best_path.with_name("repertoire.json")
            if stage == "closed_loop_residual":
                ClosedLoopResidualPolicy(record["params"]).save(best_path.with_name("residual_policy.json"), metrics=record["bench_metrics"])
            elif stage != SNAKE_CATERPILLAR:
                for name in filter(None, (stage, MIRROR_PARTNER.get(stage))):
                    saved = store["stages"][name]
                    update_repertoire(name, saved["params"], saved["bench_metrics"], duration=duration, path=repertoire)
        return record
    finally:
        if own_pool is not None:
            own_pool.shutdown(wait=True)
        if sim is not None:
            sim.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="SurGe-090 Gen 3 gait calibration (MuJoCo)")
    parser.add_argument("--stage", default="all", choices=["all", *CURRICULA.keys()])
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--hours", type=float, default=0.0, help="Optional time budget in hours (0 = use --rounds)")
    parser.add_argument("--pause", type=float, default=0.0, help="Pause seconds between rounds")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--pop", type=int, default=24)
    parser.add_argument("--elite", type=int, default=6)
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--ramp", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--optimizer", default="cmaes", choices=["cmaes", "cem"])
    parser.add_argument("--until-synced", action="store_true", help="Keep training missing/stale stages until all are synced")
    parser.add_argument("--hardware-runs", type=Path, help="Require recorded hardware data for the simulation fit")
    args = parser.parse_args()
    hardware_fit = estimate_hardware_dynamics(args.hardware_runs) if args.hardware_runs else None
    if hardware_fit is not None:
        if not hardware_fit["calibrated"]:
            parser.error("No usable hardware gait samples. Complete a recorded hardware gait first.")
        print(f'Training with a simulator fit from {hardware_fit["samples"]} hardware samples', flush=True)

    deadline = time.monotonic() + args.hours * 3600.0 if args.hours > 0 else None
    stages = list(CURRICULA.keys()) if args.stage == "all" else [args.stage]
    max_passes = 5 if args.until_synced else 1
    pool = ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker)  # shared, so workers start only once
    for pass_idx in range(max_passes):
        store = load_best_gaits()
        pending = [s for s in stages if s not in MIRROR_PAIRS.values()] if args.stage == "all" else stages
        # First what is missing for this body. When nothing is missing, one pass tunes everything further.
        missing = [s for s in pending if not is_current(store["stages"].get(s))]
        pending = ordered_stages_for_training(store, missing if missing or pass_idx else pending)
        if not pending:
            break
        for idx, stage in enumerate(pending):
            if deadline is not None and time.monotonic() >= deadline:
                break
            train_stage(
                stage,
                rounds=args.rounds,
                pop_size=args.pop,
                elite_k=args.elite,
                duration=args.duration,
                ramp=min(args.ramp, args.duration / 2.0),
                workers=args.workers,
                pause=args.pause,
                deadline=deadline,
                seed=args.seed + (pass_idx * 1000) + idx * 100,
                optimizer=args.optimizer,
                hardware_fit=hardware_fit,
                pool=pool,
            )
        if not args.until_synced or (deadline is not None and time.monotonic() >= deadline):
            break
    pool.shutdown()


if __name__ == "__main__":
    main()
