"""Localized yaw and pitch pulses for the snake caterpillar training stage."""
import math

from gait import COUNTS_PER_RADIAN, envelope
from physics.model import servo_limits
from physics.params import load_params

STAGE = "snake_caterpillar"
TORQUE_CAP_NM = 0.25 * servo_limits(load_params())[0]


def raised_cosine(progress):
    phase = math.pi * max(0.0, min(1.0, progress))
    # The third harmonic cancels the endpoint acceleration at each join.
    return 0.5 - (9.0 * math.cos(phase) - math.cos(3.0 * phase)) / 16.0


def targets(t, config, yaw, pitch, frequency, duration, ramp):
    joints = config["joints"]
    pairs = len(joints) // 2
    elapsed = t * frequency * pairs
    scale = envelope(t, duration, ramp)
    positions = {}
    for index, joint in enumerate(joints):
        age = elapsed - index // 2
        phase = age % pairs if age >= 0.0 else 0.0
        if joint["axis"] == "pitch":
            # With the head-facing body frame, negative pitch lifts the front of the pair.
            angle = -pitch * raised_cosine(2.0 * min(phase, 1.0 - phase))
        else:
            angle = yaw * raised_cosine(min((phase - 0.25) / 0.75, 2.0 - phase))
        target = round(joint["zero"] + joint["sign"] * scale * angle * COUNTS_PER_RADIAN)
        if not joint["min"] <= target <= joint["max"]:
            raise ValueError(f"Target outside joint {joint['id']} limits")
        positions[joint["id"]] = target
    return positions


def peak_speed(config, yaw, pitch, frequency, ramp):
    """Conservative counts/s bound including the run's start and stop envelope."""
    pair_rate = frequency * (len(config["joints"]) // 2)
    ramp_rate = 1.0 / ramp
    return COUNTS_PER_RADIAN * math.pi / 2.0 * max(
        yaw * (1.5 * pair_rate / 0.75 + ramp_rate),
        pitch * (3.0 * pair_rate + ramp_rate),
    )
