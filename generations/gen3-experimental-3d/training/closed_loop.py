"""Closed-loop proprioceptive + attitude residual policy for 20 Hz Gen 3 control."""
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS, calc_peak_speed, targets_at, validate_gait
from training.domain_rand import EpisodeDynamics
from training.gait_evaluator import _roll_from_quat, _wrap_angle, params_to_radians

RESIDUAL_POLICY_PATH = Path(__file__).with_name("residual_policy.json")
MAX_RESIDUAL_DEG = 12.0

POLICY_KEYS = (
    "kp_yaw",
    "kd_yaw",
    "kp_pitch",
    "kd_pitch",
    "k_roll_yaw",
    "k_roll_pitch",
    "k_pitch_att",
    "k_amp_roll",
)


def _pitch_from_quat(q: list[float]) -> float:
    x, y, z, w = q
    sinp = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    return math.asin(sinp)


class ClosedLoopResidualPolicy:
    """8-parameter proprioceptive & attitude residual controller layered on gait.targets_at()."""

    def __init__(self, weights: dict[str, float] | np.ndarray | None = None) -> None:
        if weights is None:
            self.w = {k: 0.0 for k in POLICY_KEYS}
        elif isinstance(weights, np.ndarray):
            self.w = {k: float(v) for k, v in zip(POLICY_KEYS, weights)}
        else:
            self.w = {k: float(weights.get(k, 0.0)) for k in POLICY_KEYS}

    def compute_targets(
        self,
        base_targets: dict[int, int],
        config: dict[str, Any],
        measured_pos: dict[int, float],
        measured_vel: dict[int, float],
        roll_rad: float,
        pitch_rad: float,
    ) -> dict[int, int]:
        """Apply bounded closed-loop residual corrections clamped to calibrated joint bounds."""
        amp_scale = max(0.7, min(1.2, 1.0 + self.w["k_amp_roll"] * abs(roll_rad)))
        out: dict[int, int] = {}
        max_counts = MAX_RESIDUAL_DEG * math.pi / 180.0 * COUNTS_PER_RADIAN

        for joint in config["joints"]:
            sid = joint["id"]
            zero = joint["zero"]
            base = float(base_targets[sid])
            scaled_base = zero + (base - zero) * amp_scale

            pos = measured_pos.get(sid, base)
            vel = measured_vel.get(sid, 0.0)
            err_norm = (scaled_base - pos) / max(1.0, float(config.get("tracking_error", 492)))
            vel_norm = vel / max(1.0, float(config.get("speed", 2144)))

            if joint["axis"] == "yaw":
                delta_deg = (
                    self.w["kp_yaw"] * err_norm * 10.0
                    + self.w["kd_yaw"] * vel_norm * 10.0
                    + self.w["k_roll_yaw"] * roll_rad * 10.0
                )
            else:
                delta_deg = (
                    self.w["kp_pitch"] * err_norm * 10.0
                    + self.w["kd_pitch"] * vel_norm * 10.0
                    + self.w["k_roll_pitch"] * roll_rad * 10.0
                    + self.w["k_pitch_att"] * pitch_rad * 10.0
                )
            delta_counts = max(-max_counts, min(max_counts, math.radians(delta_deg) * COUNTS_PER_RADIAN * joint["sign"]))
            target = round(scaled_base + delta_counts)
            out[sid] = max(int(joint["min"]), min(int(joint["max"]), target))
        return out

    def to_dict(self) -> dict[str, float]:
        return dict(self.w)

    @classmethod
    def load(cls, path: Path = RESIDUAL_POLICY_PATH) -> "ClosedLoopResidualPolicy":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(data.get("weights", {}))
        return cls()

    def save(self, path: Path = RESIDUAL_POLICY_PATH, metrics: dict[str, Any] | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"weights": self.to_dict(), "metrics": metrics or {}}
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


class OnnxResidualPolicy:
    """ONNX Runtime 20 Hz closed-loop CPG-RL residual controller (<1 ms on CPU/Pi)."""

    def __init__(self, onnx_path: Path) -> None:
        import onnxruntime as ort

        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.prev_action = np.zeros(NUM_JOINTS, dtype=np.float32)

    def compute_targets(
        self,
        base_targets: dict[int, int],
        config: dict[str, Any],
        measured_pos: dict[int, float],
        measured_vel: dict[int, float],
        roll_rad: float,
        pitch_rad: float,
    ) -> dict[int, int]:
        err = np.array(
            [
                ((float(base_targets[j["id"]]) - measured_pos.get(j["id"], float(base_targets[j["id"]]))) / (j["sign"] * COUNTS_PER_RADIAN)) / 0.5
                for j in config["joints"]
            ],
            dtype=np.float32,
        )
        vel = np.array(
            [
                (measured_vel.get(j["id"], 0.0) / (j["sign"] * COUNTS_PER_RADIAN)) / 5.0
                for j in config["joints"]
            ],
            dtype=np.float32,
        )
        obs = np.concatenate([np.clip(err, -5.0, 5.0), np.clip(vel, -5.0, 5.0), [roll_rad, pitch_rad, 0.0], self.prev_action]).astype(np.float32)
        action = np.clip(self.session.run(None, {self.input_name: obs[None, :]})[0][0], -1.0, 1.0)
        self.prev_action = action.astype(np.float32)
        max_rad = math.radians(15.0)
        out: dict[int, int] = {}
        for idx, j in enumerate(config["joints"]):
            sid = j["id"]
            delta_counts = float(action[idx]) * max_rad * COUNTS_PER_RADIAN * j["sign"]
            target = round(float(base_targets[sid]) + delta_counts)
            out[sid] = max(int(j["min"]), min(int(j["max"]), target))
        return out


def load_any_policy(training_dir: Path) -> ClosedLoopResidualPolicy | OnnxResidualPolicy:
    """Prefer residual_policy.onnx when onnxruntime is installed; else fall back to JSON policy."""
    onnx_path = training_dir / "residual_policy.onnx"
    if onnx_path.exists():
        try:
            return OnnxResidualPolicy(onnx_path)
        except ImportError:
            pass
    return ClosedLoopResidualPolicy.load(training_dir / "residual_policy.json")


def evaluate_closed_loop(
    sim,
    config: dict[str, Any],
    base_params: dict[str, Any],
    policy_vec: np.ndarray,
    dynamics: EpisodeDynamics,
    *,
    duration: float = 10.0,
    ramp: float = 2.0,
    dt: float = 0.05,
) -> dict[str, Any]:
    """Evaluate a ClosedLoopResidualPolicy layered on top of a validated base gait."""
    try:
        rad = params_to_radians(base_params)
        validate_gait(
            config, rad["yaw"], rad["pitch"], rad["bias"],
            rad["frequency"], rad["lag"], rad["offset"],
            duration, ramp, overrides=rad["overrides"],
        )
    except (ValueError, KeyError, TypeError) as exc:
        return {"score": -1000.0, "valid": False, "error": str(exc)}

    policy = ClosedLoopResidualPolicy(policy_vec)
    sim.reset(**dynamics.as_kwargs())
    sim.start()

    start_pose = sim.head_pose()
    x0, y0 = start_pose["position"][0], start_pose["position"][1]
    yaw0 = start_pose["yaw"]

    max_roll = 0.0
    mech_energy_j = 0.0
    has_torques = hasattr(sim, "joint_torques_and_velocities")
    steps = max(1, int(round(duration / dt)))
    t = 0.0

    # Initialize measured feedback from neutral
    measured_pos = {j["id"]: float(j["zero"]) for j in config["joints"]}
    measured_vel = {j["id"]: 0.0 for j in config["joints"]}
    pose = start_pose

    for _ in range(steps):
        base_targets = targets_at(
            t, config, rad["yaw"], rad["pitch"], rad["bias"],
            rad["frequency"], rad["lag"], rad["offset"],
            duration, ramp, overrides=rad["overrides"],
        )
        roll_rad = _roll_from_quat(pose["quaternion"])
        pitch_rad = _pitch_from_quat(pose["quaternion"])
        targets = policy.compute_targets(base_targets, config, measured_pos, measured_vel, roll_rad, pitch_rad)

        sim.write_positions(targets, config["speed"])
        telem = sim.read_telemetry(dt=dt)
        for sid, row in telem.items():
            if row.get("valid"):
                measured_pos[sid] = float(row["position"])
                measured_vel[sid] = float(row["velocity"])
        pose = sim.head_pose()
        max_roll = max(max_roll, abs(_roll_from_quat(pose["quaternion"])))
        if has_torques:
            vels, taus = sim.joint_torques_and_velocities()
            mech_energy_j += sum(abs(tau * vel) for tau, vel in zip(taus, vels)) * dt
        t += dt

    end_pose = sim.head_pose()
    dx = end_pose["position"][0] - x0
    dy = end_pose["position"][1] - y0
    forward_m = dx * math.cos(yaw0) + dy * math.sin(yaw0)
    lateral_m = -dx * math.sin(yaw0) + dy * math.cos(yaw0)
    lateral_drift_m = abs(lateral_m)
    delta_yaw = _wrap_angle(end_pose["yaw"] - yaw0)
    roll_excess = max(0.0, max_roll - 0.35)
    roll_penalty = 1.10 * roll_excess + 1.40 * (roll_excess ** 2) + (1.50 if max_roll > 1.05 else 0.0)
    cot_proxy = mech_energy_j / max(0.15, math.hypot(dx, dy) * 15.0)
    peak_speed = calc_peak_speed(
        config, rad["yaw"], rad["pitch"], rad["bias"],
        rad["frequency"], ramp, overrides=rad["overrides"],
    )
    speed_ratio = peak_speed / config["speed"]
    score = forward_m - 0.65 * lateral_drift_m - 0.45 * abs(delta_yaw) - 0.85 * roll_penalty - 0.06 * min(cot_proxy, 5.0)
    return {
        "score": float(score),
        "valid": True,
        "forward_m": float(forward_m),
        "lateral_m": float(lateral_m),
        "lateral_drift_m": float(lateral_drift_m),
        "delta_yaw_deg": float(math.degrees(delta_yaw)),
        "max_roll_deg": float(math.degrees(max_roll)),
        "speed_ratio": float(speed_ratio),
        "mech_energy_j": float(mech_energy_j),
    }
