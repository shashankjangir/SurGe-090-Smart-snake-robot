"""Continuous pure-numpy CEM gait trainer across all 9 motions and 8 physical regimes."""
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

from gait import load_map  # noqa: E402
from simulation import SimulationInterface  # noqa: E402
from training.closed_loop import POLICY_KEYS, ClosedLoopResidualPolicy, evaluate_closed_loop  # noqa: E402
from training.cmaes import CMAES  # noqa: E402
from training.domain_rand import EpisodeDynamics, benchmark_suite, sample_dynamics  # noqa: E402
from training.gait_evaluator import build_taper_overrides, evaluate_candidate  # noqa: E402
from training.repertoire import update_repertoire  # noqa: E402
from training.system_id import estimate_hardware_dynamics  # noqa: E402

BEST_GAITS_PATH = Path(__file__).with_name("best_gaits.json")

MIRROR_PAIRS: dict[str, str] = {
    "sidewinding_right": "sidewinding_left",
    "diagonal_sidewind_right": "diagonal_sidewind_left",
    "lateral_rolling": "rolling_mirror",
}
MIRROR_PARTNER: dict[str, str] = {
    **MIRROR_PAIRS,
    **{v: k for k, v in MIRROR_PAIRS.items()},
}


def _mirrored_record(rec: dict[str, Any], source_stage: str) -> dict[str, Any]:
    """Return an exact directional mirror of a promoted gait record (negated offset)."""
    mirrored = json.loads(json.dumps(rec))
    if "offset" in mirrored.get("params", {}):
        mirrored["params"]["offset"] = -float(mirrored["params"]["offset"])
    for mkey in ("bench_metrics", "baseline_metrics"):
        if mkey in mirrored and isinstance(mirrored[mkey], dict):
            if "lateral_m" in mirrored[mkey]:
                mirrored[mkey]["lateral_m"] = -float(mirrored[mkey]["lateral_m"])
            if "delta_yaw_deg" in mirrored[mkey]:
                mirrored[mkey]["delta_yaw_deg"] = -float(mirrored[mkey]["delta_yaw_deg"])
    mirrored["mirrored_from"] = source_stage
    return mirrored


def ordered_stages_for_training(store: dict[str, Any], stages: list[str]) -> list[str]:
    """Order stages so untrained and least-trained motions always train first."""
    st = store.get("stages", {})
    return sorted(
        stages,
        key=lambda s: (
            0 if s not in st else 1,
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
}

_WORKER_SIM = None
_WORKER_CONFIG = None


def _init_worker() -> None:
    global _WORKER_SIM, _WORKER_CONFIG
    _WORKER_CONFIG = load_map()
    _WORKER_SIM = SimulationInterface(_WORKER_CONFIG, headless=True)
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
) -> dict[str, Any]:
    """Evaluate a candidate on the fixed 8-regime held-out physical benchmark."""
    suite = benchmark_suite()
    tasks = [(params, dyn, duration, ramp, stage) for _, dyn in suite]
    if pool is not None:
        results = list(pool.map(_eval_worker, tasks))
    elif stage == "tripod_caterpillar":
        params.update(values)
        tripod = values["tripod_deg"]
        params["overrides"] = {
            str(sid): {"enabled": True, "gain": 0.0, "bias": round(tripod if ((sid // 2) % 2 == 1) else -tripod, 4)}
            for sid in range(2, 13, 2)
        }
    elif stage == "closed_loop_residual":
        vec = np.array([params[k] for k in POLICY_KEYS], dtype=float)
        results = [evaluate_closed_loop(sim, config, params["_base_params"], vec, d, duration=duration, ramp=ramp) for _, d, _, _, _ in tasks]
    else:
        results = [evaluate_candidate(sim, config, p, d, duration=duration, ramp=ramp, stage=stage) for p, d, _, _, _ in tasks]

    valid = all(r["valid"] for r in results)
    if not valid:
        return {"score": -1000.0, "valid": False, "forward_m": 0.0, "lateral_m": 0.0, "lateral_drift_m": 0.0, "max_roll_deg": 0.0}
    scores = [float(r["score"]) for r in results]
    # Blend mean and worst-case regime so gaits must work across ALL friction ratios (0.05..1.0).
    robust_score = 0.65 * float(np.mean(scores)) + 0.35 * float(np.min(scores))
    return {
        "score": robust_score,
        "mean_score": float(np.mean(scores)),
        "min_score": float(np.min(scores)),
        "valid": True,
        "forward_m": float(np.mean([r["forward_m"] for r in results])),
        "lateral_m": float(np.mean([r["lateral_m"] for r in results])),
        "lateral_drift_m": float(np.mean([r["lateral_drift_m"] for r in results])),
        "delta_yaw_deg": float(np.mean([r["delta_yaw_deg"] for r in results])),
        "max_roll_deg": float(np.max([r["max_roll_deg"] for r in results])),
        "speed_ratio": float(results[0].get("speed_ratio", 0.0)),
        "regimes": len(suite),
    }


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
) -> dict[str, Any]:
    """Run CMA-ES/CEM optimization + 8-regime benchmark promotion gate for one curriculum stage."""
    spec = CURRICULA[stage]
    rng = np.random.default_rng(seed)
    store = load_best_gaits(best_path)
    hw_fit = estimate_hardware_dynamics(ROOT / "runs") if hardware_fit is None else hardware_fit

    base_params = None
    if stage == "taper_overrides" and "serpenoid_3d" in store.get("stages", {}):
        base_params = dict(store["stages"]["serpenoid_3d"]["params"])
        base_params.pop("overrides", None)
    elif stage == "closed_loop_residual" and "lateral_undulation" in store.get("stages", {}):
        base_params = dict(store["stages"]["lateral_undulation"]["params"])

    mean = np.array(spec["mean"], dtype=float)
    std = np.array(spec["std"], dtype=float)
    min_std = np.array(spec["min_std"], dtype=float)
    low = np.array(spec["low"], dtype=float)
    high = np.array(spec["high"], dtype=float)
    cma = CMAES(mean, std, low, high, pop_size=pop_size, elite_k=elite_k) if optimizer == "cmaes" else None

    local_sim = None
    local_cfg = None
    pool = None
    try:
        if workers > 1:
            pool = ProcessPoolExecutor(max_workers=workers, initializer=_init_worker)
        else:
            local_cfg = load_map()
            local_sim = SimulationInterface(local_cfg, headless=True)
            local_sim.connect()

        baseline_params = vector_to_params(stage, mean, base_params)
        baseline_bench = evaluate_benchmark(
            baseline_params, stage=stage, duration=duration, ramp=ramp,
            sim=local_sim, config=local_cfg, pool=pool,
        )

        # Re-evaluate against the current 8-regime benchmark if an older 5-regime entry exists.
        existing = store.get("stages", {}).get(stage)
        if existing and existing.get("reward_version") == 2 and existing.get("bench_metrics", {}).get("regimes") == len(benchmark_suite()):
            best_score = existing["bench_score"]
            best_record = existing
        else:
            best_score = baseline_bench["score"]
            best_record = {
                "params": baseline_params,
                "bench_score": baseline_bench["score"],
                "bench_metrics": baseline_bench,
                "baseline_metrics": baseline_bench,
                "trained_at": datetime.now(timezone.utc).isoformat(),
            }
            store.setdefault("stages", {})[stage] = best_record
            store["last_trained_stage"] = stage
            store["updated_at"] = best_record["trained_at"]
            save_best_gaits(store, best_path)

        print(
            f"[{stage}] baseline bench_score={baseline_bench['score']:.3f} "
            f"fwd={baseline_bench['forward_m']:.3f}m lat={baseline_bench['lateral_m']:.3f}m"
        )

        for r in range(1, rounds + 1):
            if deadline is not None and time.monotonic() >= deadline:
                break
            if cma is not None:
                candidates = cma.ask(rng)
            else:
                candidates = np.clip(rng.normal(mean, std, size=(pop_size, len(mean))), low, high)
            tasks = [
                (vector_to_params(stage, vec, base_params), sample_dynamics(rng, hw_fit=hw_fit), duration, ramp, stage)
                for vec in candidates
            ]
            if pool is not None:
                results = list(pool.map(_eval_worker, tasks))
            elif stage == "closed_loop_residual":
                results = [
                    evaluate_closed_loop(local_sim, local_cfg, p["_base_params"], np.array([p[k] for k in POLICY_KEYS], dtype=float), d, duration=duration, ramp=ramp)
                    for p, d, _, _, _ in tasks
                ]
            else:
                results = [
                    evaluate_candidate(local_sim, local_cfg, p, d, duration=duration, ramp=ramp, stage=stage)
                    for p, d, _, _, _ in tasks
                ]

            scores = np.array([res["score"] for res in results], dtype=float)
            k = min(elite_k, pop_size)
            elite_idx = np.argsort(scores)[-k:]
            if cma is not None:
                mean = cma.tell(candidates, scores)
            else:
                elites = candidates[elite_idx]
                mean = 0.7 * elites.mean(axis=0) + 0.3 * mean
                std = np.maximum(min_std, 0.7 * elites.std(axis=0) + 0.3 * std)

            cand_params = vector_to_params(stage, mean, base_params)
            bench = evaluate_benchmark(
                cand_params, stage=stage, duration=duration, ramp=ramp,
                sim=local_sim, config=local_cfg, pool=pool,
            )

            status = "KEPT BEST"
            if bench["valid"] and bench["score"] > best_score:
                best_score = bench["score"]
                clean_params = {k: v for k, v in cand_params.items() if k != "_base_params"}
                now_iso = datetime.now(timezone.utc).isoformat()
                best_record = {
                    "params": clean_params,
                    "bench_score": bench["score"],
                    "bench_metrics": bench,
                    "baseline_metrics": baseline_bench,
                    "promoted_round": r,
                    "optimizer": optimizer,
                    "reward_version": 2,
                    "trained_at": now_iso,
                }
                store["stages"][stage] = best_record
                store["last_trained_stage"] = stage
                store["updated_at"] = now_iso
                save_best_gaits(store, best_path)
                if stage == "closed_loop_residual":
                    ClosedLoopResidualPolicy(mean).save(best_path.with_name("residual_policy.json"), metrics=bench)
                else:
                    update_repertoire(stage, clean_params, bench, duration=duration, path=best_path.with_name("repertoire.json"))
                status = "UPGRADED"

            print(
                f"[{stage}] round {r}/{rounds} elite_mean={scores[elite_idx].mean():.3f} "
                f"bench={bench['score']:.3f} fwd={bench['forward_m']:.3f}m lat={bench['lateral_m']:.3f}m -> {status} (best={best_score:.3f})"
            )
            if pause > 0:
                time.sleep(pause)

        now_iso = datetime.now(timezone.utc).isoformat()
        prev_count = int(store.get("stages", {}).get(stage, {}).get("train_count", 0))
        best_record["trained_at"] = now_iso
        best_record["train_count"] = prev_count + 1
        store.setdefault("stages", {})[stage] = best_record
        store["last_trained_stage"] = stage
        store["updated_at"] = now_iso
        partner = MIRROR_PARTNER.get(stage)
        if partner:
            partner_rec = store["stages"].get(partner)
            if partner_rec is None or float(best_record.get("bench_score", -1e9)) >= float(partner_rec.get("bench_score", -1e9)):
                mirrored = _mirrored_record(best_record, stage)
                mirrored["train_count"] = max(int(partner_rec.get("train_count", 0)) if partner_rec else 0, best_record["train_count"])
                store["stages"][partner] = mirrored
                update_repertoire(partner, mirrored["params"], mirrored.get("bench_metrics", {}), duration=duration, path=best_path.with_name("repertoire.json"))
        save_best_gaits(store, best_path)
        return best_record
    finally:
        if pool is not None:
            pool.shutdown(wait=True)
        if local_sim is not None:
            local_sim.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="SurGe-090 Gen 3 headless CEM gait trainer")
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
    for pass_idx in range(max_passes):
        store = load_best_gaits()
        if args.stage == "all":
            base_list = [s for s in stages if s not in MIRROR_PAIRS.values()]
            pending = ordered_stages_for_training(store, base_list)
            if pass_idx > 0:
                pending = [s for s in pending if s not in store.get("stages", {}) or store["stages"][s].get("reward_version") != 2]
        else:
            pending = (
                [s for s in stages if s not in store.get("stages", {}) or store["stages"][s].get("reward_version") != 2]
                if pass_idx > 0
                else stages
            )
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
            )
        if not args.until_synced or (deadline is not None and time.monotonic() >= deadline):
            break


if __name__ == "__main__":
    main()
