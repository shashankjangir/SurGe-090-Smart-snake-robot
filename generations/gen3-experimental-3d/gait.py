"""Calibrated alternating-axis targets; no hardware access."""
import json
import math
from pathlib import Path

COUNTS_PER_RADIAN = 4096 / (2 * math.pi)
GAIT_ANGLE_LIMIT_DEG = 120
COUNT_MIN, COUNT_MAX = 683, 3413  # 120 degrees each side of 2048. The receiver firmware must report the same two numbers.
MAP_PATH = Path(__file__).with_name("joint_map.json")
# 12-motor upgrade (Nov 2026): IDs 11 (pitch) and 12 (yaw) added at the tail.
NUM_JOINTS = 12
JOINT_IDS = range(1, NUM_JOINTS + 1)


def number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be finite and in {low}..{high}")
    return value


def load_map(path=MAP_PATH, require_calibrated=False):
    with open(path, encoding="utf-8") as stream:
        config = json.load(stream)
    validate_map(config, require_calibrated)
    return config


def validate_map(config, require_calibrated=False):
    if not isinstance(config, dict) or type(config.get("calibrated")) is not bool:
        raise ValueError("Map must contain a boolean calibrated flag")
    if require_calibrated and not config["calibrated"]:
        raise ValueError("Measure joint axes, signs, zeros, limits and tracking envelope; then set calibrated to true")
    joints = config.get("joints")
    if not isinstance(joints, list) or len(joints) != NUM_JOINTS:
        raise ValueError(f"Exactly {NUM_JOINTS} joints in physical head-to-tail order are required")
    ids = []
    for j in joints:
        if not isinstance(j, dict) or type(j.get("id")) is not int or j["id"] not in JOINT_IDS:
            raise ValueError(f"Joint IDs must be integers 1..{NUM_JOINTS}")
        ids.append(j["id"])
        if j.get("axis") not in ("yaw", "pitch") or type(j.get("sign")) is not int or j["sign"] not in (-1, 1):
            raise ValueError("Each joint needs yaw/pitch axis and sign +1/-1")
        for field in ("zero", "min", "max"):
            if type(j.get(field)) is not int:
                raise ValueError(f"Joint {j['id']} {field} must be integer counts")
        if not COUNT_MIN <= j["min"] < j["zero"] < j["max"] <= COUNT_MAX:
            raise ValueError(f"Joint {j['id']} requires {COUNT_MIN} <= min < zero < max <= {COUNT_MAX}")
    if set(ids) != set(JOINT_IDS):
        raise ValueError("Duplicate or missing joint IDs")
    if any(a["axis"] == b["axis"] for a, b in zip(joints, joints[1:])):
        raise ValueError("Physical joint axes must alternate")
    number(config.get("speed"), "speed", 1, 3000)
    number(config.get("tracking_error"), "tracking_error", 1, 796)
    number(config.get("tracking_timeout"), "tracking_timeout", .1, 2)


def validate_overrides(raw):
    """Per-joint gait settings in degrees -> {id: dict(enabled, gain, phase, bias)} in radians.

    Missing joints or fields keep the shared waveform (enabled, gain 1, no shift)."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("Joint overrides must be an object keyed by joint ID")
    result = {sid: dict(enabled=True, gain=1.0, phase=0.0, bias=0.0) for sid in JOINT_IDS}
    for key, row in raw.items():
        try:
            sid = int(key)
        except (TypeError, ValueError):
            raise ValueError(f"Joint override keys must be IDs 1..{NUM_JOINTS}")
        if sid not in result or str(sid) != str(key) or not isinstance(row, dict):
            raise ValueError(f"Joint override keys must be IDs 1..{NUM_JOINTS} with object values")
        if set(row) - {"enabled", "gain", "phase", "bias"}:
            raise ValueError(f"Unknown setting in joint {sid} override")
        enabled = row.get("enabled", True)
        if type(enabled) is not bool:
            raise ValueError(f"Joint {sid} enabled must be true or false")
        result[sid] = dict(
            enabled=enabled,
            gain=number(row.get("gain", 1), f"joint {sid} gain", 0, 2),
            phase=math.radians(number(row.get("phase", 0), f"joint {sid} phase", -180, 180)),
            bias=math.radians(number(row.get("bias", 0), f"joint {sid} bias", -GAIT_ANGLE_LIMIT_DEG, GAIT_ANGLE_LIMIT_DEG)))
    return result


def joint_wave(override, center, amplitude):
    """Center and amplitude (radians) one joint actually follows after its override."""
    if override is None:
        return center, amplitude
    if not override["enabled"]:
        return 0.0, 0.0
    return override["bias"] + override["gain"] * center, override["gain"] * amplitude


def validate_pose(config, degrees):
    """Manual pose {id: degrees} -> calibrated target counts for every joint (missing = zero)."""
    if not isinstance(degrees, dict) or not degrees:
        raise ValueError("Pose must be an object of joint ID to degrees")
    targets = {j["id"]: j["zero"] for j in config["joints"]}
    joints = {j["id"]: j for j in config["joints"]}
    for key, value in degrees.items():
        try:
            sid = int(key)
        except (TypeError, ValueError):
            raise ValueError(f"Pose keys must be IDs 1..{NUM_JOINTS}")
        if sid not in joints or str(sid) != str(key):
            raise ValueError(f"Pose keys must be IDs 1..{NUM_JOINTS}")
        j = joints[sid]
        angle = math.radians(number(value, f"joint {sid} angle", -120, 120))
        target = round(j["zero"] + j["sign"] * angle * COUNTS_PER_RADIAN)
        if not j["min"] <= target <= j["max"]:
            raise ValueError(f"Joint {sid} angle {value}° is outside its calibrated limits")
        targets[sid] = target
    return targets


def validate_gait(config, yaw, pitch, bias, frequency, lag, offset, duration, ramp, speed=None, overrides=None, pitch_freq_ratio=1.0):
    validate_map(config)
    effective_speed = config["speed"] if speed is None else number(speed, "speed", 1, 3000)
    ratio = number(pitch_freq_ratio, "pitch_freq_ratio", 0.5, 2.5)
    angle_limit = math.radians(GAIT_ANGLE_LIMIT_DEG)
    for name, value in (("yaw", yaw), ("pitch", pitch)):
        number(value, name, 0, angle_limit)
    number(bias, "bias", -angle_limit, angle_limit)
    number(frequency, "frequency", -.6, .6)
    number(lag, "lag", -2 * math.pi, 2 * math.pi)
    number(offset, "offset", -2 * math.pi, 2 * math.pi)
    if duration is not None:
        number(duration, "duration", .1, 300)
    number(ramp, "ramp", 1, 30)
    if duration is not None and duration < 2 * ramp:
        raise ValueError("duration must be at least twice ramp")
    for j in config["joints"]:
        center, amplitude = joint_wave((overrides or {}).get(j["id"]),
                                       bias if j["axis"] == "yaw" else 0,
                                       yaw if j["axis"] == "yaw" else pitch)
        ends = [round(j["zero"] + j["sign"] * (center + s * amplitude) * COUNTS_PER_RADIAN) for s in (-1, 1)]
        if min(ends) < j["min"] or max(ends) > j["max"]:
            raise ValueError(f"Gait exceeds calibrated limits for joint {j['id']}")
        # Include the derivative of the cosine startup/shutdown envelope.
        freq_eff = abs(frequency) * (ratio if j["axis"] == "pitch" else 1.0)
        peak_speed = COUNTS_PER_RADIAN * (2 * math.pi * freq_eff * amplitude + math.pi / (2 * ramp) * (amplitude + abs(center)))
        if peak_speed > effective_speed:
            raise ValueError(f"Gait exceeds speed envelope for joint {j['id']}: {peak_speed:.1f} > {effective_speed}")


def calc_peak_speed(config, yaw, pitch, bias, frequency, ramp, overrides=None, pitch_freq_ratio=1.0):
    """Returns the peak instantaneous speed demand across all joints in counts/s."""
    max_demand = 0.0
    for j in config["joints"]:
        center, amplitude = joint_wave((overrides or {}).get(j["id"]),
                                       bias if j["axis"] == "yaw" else 0,
                                       yaw if j["axis"] == "yaw" else pitch)
        freq_eff = abs(frequency) * (pitch_freq_ratio if j["axis"] == "pitch" else 1.0)
        speed_demand = COUNTS_PER_RADIAN * (2 * math.pi * freq_eff * amplitude + math.pi / (2 * ramp) * (amplitude + abs(center)))
        if speed_demand > max_demand:
            max_demand = speed_demand
    return max_demand


def envelope(t, duration, ramp):
    if duration is None:
        fraction = max(0., min(1., t / ramp))
    else:
        fraction = max(0., min(1., t / ramp, (duration - t) / ramp))
    return (1 - math.cos(math.pi * fraction)) / 2


def targets_at(t, config, yaw, pitch, bias, frequency, lag, offset, duration, ramp, overrides=None, pitch_freq_ratio=1.0):
    scale = envelope(t, duration, ramp)
    phase = 2 * math.pi * frequency * t
    indices = {"yaw": 0, "pitch": 0}
    targets = {}
    for j in config["joints"]:
        axis = j["axis"]
        k = indices[axis]
        indices[axis] += 1
        override = (overrides or {}).get(j["id"])
        center, amplitude = joint_wave(override, bias if axis == "yaw" else 0, yaw if axis == "yaw" else pitch)
        shift = override["phase"] if override else 0
        wave_arg = (pitch_freq_ratio * (phase - k * lag) + offset + shift) if axis == "pitch" else (phase - k * lag + shift)
        angle = scale * (center + amplitude * math.sin(wave_arg))
        target = round(j["zero"] + j["sign"] * angle * COUNTS_PER_RADIAN)
        if not j["min"] <= target <= j["max"]:
            raise ValueError(f"Target outside joint {j['id']} limits")
        targets[j["id"]] = target
    return targets


def slew(previous, desired, speed, dt):
    limit = speed * min(max(dt, 0), .05)
    return {sid: value + max(-limit, min(limit, desired[sid] - value)) for sid, value in previous.items()}
