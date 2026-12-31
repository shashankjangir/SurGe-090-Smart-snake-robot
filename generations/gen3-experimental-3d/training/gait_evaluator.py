"""Headless MuJoCo rollout and safety-gated reward scoring for all Gen 3 motion families."""
import functools
import math
from typing import Any

import numpy as np

from gait import NUM_JOINTS, calc_peak_speed, targets_at, validate_gait, validate_overrides
from training.domain_rand import EpisodeDynamics
from training import snake_caterpillar
from training.gait_jobs import judge


def _wrap_angle(rad: float) -> float:
    return (rad + math.pi) % (2.0 * math.pi) - math.pi


def _roll_from_quat(q: list[float]) -> float:
    """Extract body roll (rad) around local +X from an [x, y, z, w] quaternion."""
    x, y, z, w = q
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    return math.atan2(sinr_cosp, cosr_cosp)


def unstable_is_invalid(evaluate):
    """Score a run that makes the physics blow up as unsafe instead of ending the training."""
    @functools.wraps(evaluate)
    def run(*args, **kwargs):
        try:
            return evaluate(*args, **kwargs)
        except RuntimeError as exc:
            return {"score": -1000.0, "valid": False, "error": str(exc)}
    return run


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


@unstable_is_invalid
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
    feedback=None,
) -> dict[str, Any]:
    """Validate gait safety, run a headless rollout, and return score + telemetry metrics.

    feedback(targets, sim) may correct the joint targets from what the robot measures.
    """
    train_config = dict(config, speed=max(int(config.get("speed", 2144)), 3000))
    localized = stage == snake_caterpillar.STAGE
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
        if localized:
            peak_speed = snake_caterpillar.peak_speed(
                train_config, rad["yaw"], rad["pitch"], rad["frequency"], ramp,
            )
            if peak_speed > train_config["speed"]:
                raise ValueError("Snake caterpillar pulse exceeds the simulated speed limit")
    except (ValueError, KeyError, TypeError) as exc:
        return {"score": -1000.0, "valid": False, "error": str(exc)}

    settings = dynamics.as_kwargs()
    if localized:
        settings["torque"] = min(settings["torque"], snake_caterpillar.TORQUE_CAP_NM)
    sim.reset(**settings)
    sim.start()

    x0, y0, _ = sim.center_of_mass()
    yaw = yaw0 = sim.head_pose()["yaw"]
    turned = 0.0

    max_roll = 0.0
    mech_energy_j = 0.0
    torque_sq_sum = 0.0
    links = []
    steps = max(1, int(round(duration / dt)))
    t = 0.0
    for _ in range(steps):
        targets = snake_caterpillar.targets(
            t, train_config, rad["yaw"], rad["pitch"], rad["frequency"], duration, ramp,
        ) if localized else targets_at(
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
        if feedback is not None:
            targets = feedback(targets, sim)
        sim.write_positions(targets, train_config["speed"])
        sim.step(dt)
        pose = sim.head_pose()
        max_roll = max(max_roll, abs(_roll_from_quat(pose["quaternion"])))
        turned += _wrap_angle(pose["yaw"] - yaw)  # added up, so more than half a turn is still counted
        yaw = pose["yaw"]
        links.append([p[:2] for p in sim.link_positions()])
        vels, taus = sim.joint_torques_and_velocities()
        mech_energy_j += sum(abs(tau * vel) for tau, vel in zip(taus, vels)) * dt
        torque_sq_sum += sum(tau * tau for tau in taus)
        t += dt

    x1, y1, _ = sim.center_of_mass()
    dx = x1 - x0
    dy = y1 - y0
    forward_m = dx * math.cos(yaw0) + dy * math.sin(yaw0)
    lateral_m = -dx * math.sin(yaw0) + dy * math.cos(yaw0)
    # How wide a passage the gait needs: the spread of the body across its travel, at the widest moment.
    travel = math.hypot(dx, dy)
    across = np.asarray(links) @ (np.array([-dy, dx]) / travel if travel > 0.05 else np.array([-math.sin(yaw0), math.cos(yaw0)]))
    width = float(np.ptp(across, axis=1).max()) + 2 * sim.params["body"]["radius_m"]
    lateral_drift_m = abs(lateral_m)

    if not localized:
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
    torque_rms = math.sqrt(torque_sq_sum / max(1, steps * NUM_JOINTS))
    score, passed = judge(stage, forward_m, lateral_m, math.degrees(turned), max(dt, duration - ramp), mech_energy_j,
                          sim.weight_n(), torque_rms / sim.params["servo"]["rated_torque_nm"])

    return {
        "score": float(score),
        "valid": True,
        "passed": passed,
        "forward_m": float(forward_m),
        "lateral_m": float(lateral_m),
        "lateral_drift_m": float(lateral_drift_m),
        "delta_yaw_deg": float(math.degrees(turned)),
        "max_roll_deg": float(math.degrees(max_roll)),
        "speed_ratio": float(speed_ratio),
        "mech_energy_j": float(mech_energy_j),
        "torque_rms": float(torque_rms),
        "width_m": float(width),
    }
