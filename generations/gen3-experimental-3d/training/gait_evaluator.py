"""Headless PyBullet rollout and safety-gated reward scoring for all Gen 3 motion families."""
import math
from typing import Any

from gait import NUM_JOINTS, calc_peak_speed, targets_at, validate_gait, validate_overrides
from training.domain_rand import EpisodeDynamics


def _wrap_angle(rad: float) -> float:
    return (rad + math.pi) % (2.0 * math.pi) - math.pi


def _roll_from_quat(q: list[float]) -> float:
    """Extract body roll (rad) around local +X from PyBullet [x, y, z, w] quaternion."""
    x, y, z, w = q
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    return math.atan2(sinr_cosp, cosr_cosp)


def build_taper_overrides(head_gain: float, tail_gain: float) -> dict[str, dict[str, float]]:
    """Linear head-to-tail gain gradient formatted for gait.validate_overrides()."""
    raw = {}
    for sid in range(1, NUM_JOINTS + 1):
        frac = (sid - 1) / max(1, NUM_JOINTS - 1)
        gain = max(0.0, min(2.0, head_gain + frac * (tail_gain - head_gain)))
        raw[str(sid)] = {"enabled": True, "gain": round(gain, 4)}
    return raw


def params_to_radians(params: dict[str, Any]) -> dict[str, Any]:
    """Convert degree-based gait dictionary to radians expected by gait.py."""
    overrides_raw = params.get("overrides")
    overrides = validate_overrides(overrides_raw) if overrides_raw is not None else None
    return {
        "yaw": math.radians(float(params["yaw"])),
        "pitch": math.radians(float(params["pitch"])),
        "bias": math.radians(float(params["bias"])),
        "frequency": float(params["frequency"]),
        "lag": math.radians(float(params["lag"])),
        "offset": math.radians(float(params["offset"])),
        "pitch_freq_ratio": float(params.get("pitch_freq_ratio", 1.0)),
        "overrides": overrides,
    }


def evaluate_candidate(
    sim,
    config: dict,
    params: dict[str, Any],
    dynamics: EpisodeDynamics,
    *,
    duration: float = 10.0,
    ramp: float = 2.0,
    dt: float = 0.05,
    stage: str = "serpenoid_3d",
) -> dict[str, Any]:
    """Validate gait safety, run a headless rollout, and return score + telemetry metrics."""
    train_config = dict(config, speed=max(int(config.get("speed", 2144)), 3000))
    try:
        rad = params_to_radians(params)
        validate_gait(
            train_config,
            rad["yaw"],
            rad["pitch"],
            rad["bias"],
            rad["frequency"],
            rad["lag"],
            rad["offset"],
            duration,
            ramp,
            speed=3000,
            overrides=rad["overrides"],
            pitch_freq_ratio=rad["pitch_freq_ratio"],
        )
    except (ValueError, KeyError, TypeError) as exc:
        return {"score": -1000.0, "valid": False, "error": str(exc)}

    sim.reset(**dynamics.as_kwargs())
    sim.start()

    start_pose = sim.head_pose()
    x0, y0 = start_pose["position"][0], start_pose["position"][1]
    yaw0 = start_pose["yaw"]

    max_roll = 0.0
    mech_energy_j = 0.0
    torque_sq_sum = 0.0
    torque_jerk_sum = 0.0
    prev_torques = None
    has_torques = hasattr(sim, "joint_torques_and_velocities")
    steps = max(1, int(round(duration / dt)))
    t = 0.0
    for _ in range(steps):
        targets = targets_at(
            t,
            train_config,
            rad["yaw"],
            rad["pitch"],
            rad["bias"],
            rad["frequency"],
            rad["lag"],
            rad["offset"],
            duration,
            ramp,
            overrides=rad["overrides"],
            pitch_freq_ratio=rad["pitch_freq_ratio"],
        )
        sim.write_positions(targets, train_config["speed"])
        sim.step(dt)
        pose = sim.head_pose()
        max_roll = max(max_roll, abs(_roll_from_quat(pose["quaternion"])))
        if has_torques:
            vels, taus = sim.joint_torques_and_velocities()
            mech_energy_j += sum(abs(tau * vel) for tau, vel in zip(taus, vels)) * dt
            torque_sq_sum += sum(tau * tau for tau in taus)
            if prev_torques is not None:
                torque_jerk_sum += sum(abs(tau - prev) for tau, prev in zip(taus, prev_torques))
            prev_torques = taus
        t += dt

    end_pose = sim.head_pose()
    dx = end_pose["position"][0] - x0
    dy = end_pose["position"][1] - y0
    forward_m = dx * math.cos(yaw0) + dy * math.sin(yaw0)
    lateral_m = -dx * math.sin(yaw0) + dy * math.cos(yaw0)
    lateral_drift_m = abs(lateral_m)
    delta_yaw = _wrap_angle(end_pose["yaw"] - yaw0)

    peak_speed = calc_peak_speed(
        train_config,
        rad["yaw"],
        rad["pitch"],
        rad["bias"],
        rad["frequency"],
        ramp,
        overrides=rad["overrides"],
        pitch_freq_ratio=rad["pitch_freq_ratio"],
    )
    speed_ratio = peak_speed / train_config["speed"]
    mean_power_w = mech_energy_j / max(duration, 1e-6)
    torque_rms = math.sqrt(torque_sq_sum / max(1, steps * NUM_JOINTS))
    mean_jerk = torque_jerk_sum / max(1, (steps - 1) * NUM_JOINTS)
    # Dimensionless Cost of Transport proxy (normalized power per unit travel)
    travel_m = math.hypot(dx, dy)
    cot_proxy = mech_energy_j / max(0.15, travel_m * 15.0)
    energy_penalty = 0.06 * min(cot_proxy, 5.0) + 0.04 * min(mean_jerk, 5.0)

    roll_excess = max(0.0, max_roll - 0.35)
    roll_penalty = 1.10 * roll_excess + 1.40 * (roll_excess ** 2) + (1.50 if max_roll > 1.05 else 0.0)

    # Strong sideways + crabbing-ratio penalty for motions that are NOT supposed to move sideways
    crab_ratio = lateral_drift_m / max(abs(forward_m), 0.08)
    sideways_penalty = 1.15 * lateral_drift_m + 1.00 * max(0.0, lateral_drift_m - 0.15) + 0.35 * max(0.0, crab_ratio - 0.25)

    if stage in ("turning_yaw", "lateral_undulation_curve", "sinus_lift_2_1_turn"):
        # Reward turning while strictly penalizing backward walking, sideways drift, and rollover.
        backward_penalty = 1.60 * max(0.0, -forward_m)
        score = (
            0.90 * abs(delta_yaw)
            + 0.45 * min(max(forward_m, 0.0), 0.8)
            - backward_penalty
            - 0.70 * sideways_penalty
            - 0.70 * roll_penalty
            - energy_penalty
            - 0.12 * speed_ratio
        )
    elif stage in ("reverse_undulation", "caterpillar_reverse"):
        score = -forward_m - sideways_penalty - 0.35 * abs(delta_yaw) - 0.75 * roll_penalty - energy_penalty - 0.12 * speed_ratio
    elif stage == "diagonal_sidewind_right":
        score = 0.70 * forward_m - 0.70 * lateral_m - 0.35 * abs(delta_yaw) - 0.50 * roll_penalty - energy_penalty - 0.12 * speed_ratio
    elif stage == "diagonal_sidewind_left":
        score = 0.70 * forward_m + 0.70 * lateral_m - 0.35 * abs(delta_yaw) - 0.50 * roll_penalty - energy_penalty - 0.12 * speed_ratio
    elif stage == "sidewinding_right":
        score = -lateral_m - 0.30 * abs(forward_m) - 0.35 * abs(delta_yaw) - 0.50 * roll_penalty - energy_penalty - 0.12 * speed_ratio
    elif stage == "sidewinding_left":
        score = lateral_m - 0.30 * abs(forward_m) - 0.35 * abs(delta_yaw) - 0.50 * roll_penalty - energy_penalty - 0.12 * speed_ratio
    elif stage in ("lateral_rolling", "rolling_mirror"):
        # Rolling intentionally rotates around local +X, so do not penalize roll angle.
        score = abs(lateral_m) - 0.25 * abs(forward_m) - 0.35 * abs(delta_yaw) - energy_penalty - 0.12 * speed_ratio
    elif stage == "corkscrew":
        score = 0.70 * forward_m + 0.30 * abs(lateral_m) - 0.35 * abs(delta_yaw) - energy_penalty - 0.12 * speed_ratio
    else:
        score = (
            forward_m
            - sideways_penalty
            - 0.45 * abs(delta_yaw)
            - 0.85 * roll_penalty
            - energy_penalty
            - 0.12 * speed_ratio
        )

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
        "mean_power_w": float(mean_power_w),
        "torque_rms": float(torque_rms),
        "cot_proxy": float(cot_proxy),
    }
