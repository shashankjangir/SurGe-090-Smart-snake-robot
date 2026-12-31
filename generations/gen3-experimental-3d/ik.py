"""12-DOF alternating-axis Forward and Inverse Kinematics (Damped Least Squares) for Gen 3."""
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS, load_map, validate_pose

CAD_PATH = Path(__file__).resolve().parent / "backend" / "web_dashboard" / "static" / "models" / "gen3-cad.json"
DEFAULT_SEGMENT_LEN = 0.075


_OFFSETS_CACHE: dict[tuple[str, int], list[float]] = {}


def _load_offsets(cad_path: Path = CAD_PATH) -> list[float]:
    """Return signed X offsets (head-to-tail, negative along X) for joints 1..NUM_JOINTS."""
    if cad_path.exists():
        key = (str(cad_path), cad_path.stat().st_mtime_ns)
        cached = _OFFSETS_CACHE.get(key)
        if cached is not None:
            return cached
        assembly = json.loads(cad_path.read_text(encoding="utf-8"))
        bodies = assembly.get("bodies", [])
        if len(bodies) >= NUM_JOINTS + 1:
            offsets = [
                float(bodies[i]["origin"][0] - bodies[i - 1]["origin"][0])
                for i in range(1, NUM_JOINTS + 1)
            ]
            _OFFSETS_CACHE[key] = offsets
            return offsets
    return [-DEFAULT_SEGMENT_LEN] * NUM_JOINTS


def _rot_y(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=float)


def _rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=float)


def joint_limits_rad(config: dict) -> tuple[np.ndarray, np.ndarray]:
    """Lower and upper joint angle limits in URDF radians for joints 1..NUM_JOINTS."""
    lows, highs = [], []
    for j in config["joints"]:
        bounds = [(j[k] - j["zero"]) / (j["sign"] * COUNTS_PER_RADIAN) for k in ("min", "max")]
        lows.append(min(bounds))
        highs.append(max(bounds))
    return np.array(lows, dtype=float), np.array(highs, dtype=float)


def forward_kinematics(
    q_rad: np.ndarray,
    config: dict,
    offsets: list[float] | None = None,
) -> tuple[np.ndarray, list[list[float]]]:
    """Compute head position [x, y, z] relative to tail base and all 13 link positions."""
    offs = offsets if offsets is not None else _load_offsets()
    T = np.eye(4, dtype=float)
    chain_head_frame = [T[:3, 3].copy()]
    for i, j in enumerate(config["joints"]):
        step = np.eye(4, dtype=float)
        step[0, 3] = offs[i]
        step[:3, :3] = _rot_z(float(q_rad[i])) if j["axis"] == "yaw" else _rot_y(float(q_rad[i]))
        T = T @ step
        chain_head_frame.append(T[:3, 3].copy())

    # Invert T (head -> tail) so tail link12 sits at [0, 0, 0] with head along +X.
    R_inv = T[:3, :3].T
    t_tail = T[:3, 3]
    links_tail_frame = [(R_inv @ (p - t_tail)).tolist() for p in chain_head_frame]
    head_xyz = np.array(links_tail_frame[0], dtype=float)
    return head_xyz, links_tail_frame


def solve_ik(
    target_xyz: list[float] | tuple[float, float, float],
    config: dict | None = None,
    *,
    initial_q: np.ndarray | None = None,
    max_iter: int = 120,
    tol_m: float = 0.005,
    damping: float = 0.06,
    anchor_tail_joints: int = 0,
) -> dict[str, Any]:
    """Solve Damped Least Squares IK for head (link0) reaching target_xyz relative to tail."""
    cfg = config if config is not None else load_map()
    offs = _load_offsets()
    target = np.asarray(target_xyz, dtype=float)
    if target.shape != (3,) or not np.all(np.isfinite(target)):
        raise ValueError("target_xyz must be 3 finite numbers [x, y, z] in meters")

    lows, highs = joint_limits_rad(cfg)
    active_count = max(1, NUM_JOINTS - max(0, int(anchor_tail_joints)))
    if initial_q is None:
        # Small non-zero seed on active joints avoids straight-line kinematic singularity.
        q = np.zeros(NUM_JOINTS, dtype=float)
        q[:active_count] = 0.02
    else:
        q = np.clip(np.asarray(initial_q, dtype=float), lows, highs)

    eps = 1e-4
    head_xyz, links = forward_kinematics(q, cfg, offs)
    err_vec = target - head_xyz
    err_m = float(np.linalg.norm(err_vec))

    iters = 0
    for iters in range(1, max_iter + 1):
        if err_m <= tol_m:
            break
        J = np.zeros((3, active_count), dtype=float)
        for col in range(active_count):
            q_pert = q.copy()
            q_pert[col] += eps
            p_pert, _ = forward_kinematics(q_pert, cfg, offs)
            J[:, col] = (p_pert - head_xyz) / eps

        # Damped Least Squares step: dq = J^T (J J^T + lambda^2 I)^-1 e
        JJt = J @ J.T + (damping ** 2) * np.eye(3)
        dq = J.T @ np.linalg.solve(JJt, err_vec)
        step_norm = float(np.linalg.norm(dq))
        if step_norm > 0.25:
            dq = dq * (0.25 / step_norm)

        q[:active_count] = np.clip(q[:active_count] + dq, lows[:active_count], highs[:active_count])
        head_xyz, links = forward_kinematics(q, cfg, offs)
        err_vec = target - head_xyz
        err_m = float(np.linalg.norm(err_vec))

    angles_deg = {str(j["id"]): round(math.degrees(float(q[i])), 2) for i, j in enumerate(cfg["joints"])}
    targets = validate_pose(cfg, angles_deg)

    return {
        "target_xyz": [round(float(v), 4) for v in target],
        "achieved_xyz": [round(float(v), 4) for v in head_xyz],
        "error_m": round(err_m, 5),
        "converged": bool(err_m <= tol_m),
        "iterations": iters,
        "angles_deg": angles_deg,
        "targets": {str(k): int(v) for k, v in targets.items()},
        "links_xyz": [[round(float(c), 4) for c in pt] for pt in links],
    }
