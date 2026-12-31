"""What the learned policy sees and does. Training and the dashboard both use this file."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS
from physics.params import PARAMS_PATH
from physics.servo import CONTROL_S

POLICY_DIR = Path(__file__).with_name("policies")
VERSION = 3  # 3: motors, one IMU and two distance sensors in the head, overhead camera
# Gait knobs: middle value and half range. A negative pitch wave mirrors sidewinding; a negative
# frequency reverses the wave.
KNOBS = ("yaw", "pitch", "frequency", "bias", "lag")
CENTER = np.array([math.radians(40), 0.0, 0.0, 0.0, math.radians(75)])
RANGE = np.array([math.radians(25), math.radians(35), 0.55, math.radians(30), math.radians(35)])
RESIDUAL = math.radians(8)
SMOOTH_S = 0.4
ACTIONS = len(KNOBS) + NUM_JOINTS
SENSED = 3 + 3 + 1 + 16  # head: up, turning, distance down and ahead. The joint angles give the rest of the body.
OBSERVATIONS = 5 * NUM_JOINTS + 2 + len(KNOBS) + 4 + SENSED
PITCH = np.arange(NUM_JOINTS) % 2 == 0  # IDs 1, 3, 5 ... are pitch
ORDER = np.arange(NUM_JOINTS) // 2
LIMIT = math.radians(90)


def up_direction(quaternion):
    """Which way is up for a segment. It ignores yaw, so it needs no north and does not drift."""
    w, x, y, z = np.moveaxis(quaternion, -1, 0)
    return np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)


def sensed(reading):
    """The head board's readings as policy inputs. `reading` comes from physics.sensors.BodySensors or the real head."""
    down = np.nan_to_num(reading["down"] / 100, nan=2.0)[:, None]          # 1 is 10 cm; nothing seen counts as far
    forward = np.nan_to_num(reading["forward"] / 1000, nan=2.0)            # 1 is 1 m
    return np.concatenate([up_direction(reading["quaternion"][:, 0]), np.clip(reading["gyro"][:, 0] / 5, -3, 3),
                           np.clip(down, 0, 2), np.clip(forward, 0, 2)], 1)


class GoalController:
    """Turns policy actions into joint angles for many robots, using only what the robot can measure."""

    def __init__(self, robots):
        self.knobs = np.tile(CENTER, (robots, 1))
        self.phase = np.zeros(robots)
        self.residual = np.zeros((robots, NUM_JOINTS))
        self.target = np.zeros((robots, NUM_JOINTS))

    def reset(self, rows):
        self.knobs[rows], self.phase[rows], self.residual[rows], self.target[rows] = CENTER, 0, 0, 0

    def act(self, action, elapsed):
        action = np.clip(np.asarray(action, float), -1, 1)
        blend = CONTROL_S / SMOOTH_S
        self.knobs += blend * (CENTER + RANGE * action[:, :len(KNOBS)] - self.knobs)
        self.residual += blend * 2 * (RESIDUAL * action[:, len(KNOBS):] - self.residual)
        yaw, pitch, frequency, bias, lag = self.knobs.T
        self.phase = (self.phase + 2 * math.pi * frequency * CONTROL_S) % (2 * math.pi)
        wave = self.phase[:, None] - ORDER * lag[:, None]
        angles = np.where(PITCH, pitch[:, None] * np.cos(wave), bias[:, None] + yaw[:, None] * np.sin(wave))
        ramp = np.clip(np.asarray(elapsed) / 1.5, 0, 1)[:, None]
        self.target = np.clip(ramp * angles + self.residual, -LIMIT, LIMIT)
        return self.target

    def observe(self, angle, velocity, load, head, tail, goal, reading):
        """Head and tail XY come from the overhead camera on the robot."""
        middle, along = (head + tail) / 2, head - tail
        to_goal = goal - middle
        distance = np.linalg.norm(to_goal, axis=1)
        bearing = np.arctan2(to_goal[:, 1], to_goal[:, 0]) - np.arctan2(along[:, 1], along[:, 0])
        near = np.clip(distance, 0, 2)
        return np.concatenate([
            angle, (self.target - angle) * 2, np.clip(velocity / 5, -3, 3), np.clip(load, -1, 1), self.residual / RESIDUAL,
            np.stack([np.sin(self.phase), np.cos(self.phase)], 1), (self.knobs - CENTER) / RANGE,
            np.stack([np.cos(bearing), np.sin(bearing), near, np.linalg.norm(along, axis=1)], 1), sensed(reading)], axis=1).astype(np.float32)


def model_id():
    """Changes when the robot values change, so an old policy is not run on a new robot model."""
    values = {group: {k: row["value"] for k, row in rows.items()}
              for group, rows in json.loads(PARAMS_PATH.read_text(encoding="utf-8")).items() if not group.startswith("_")}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:12]


def list_policies(folder=POLICY_DIR):
    found = []
    for path in sorted(Path(folder).glob("*/policy.json")):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            usable = info["version"] == VERSION and info["model_id"] == model_id() and path.with_name("policy.onnx").is_file()
            found.append(dict(info, name=path.parent.name, usable=usable))
        except (OSError, ValueError, KeyError):
            continue
    return found


class GoalPolicy:
    """Runs one exported policy at 20 Hz for the dashboard simulation."""

    def __init__(self, name, folder=POLICY_DIR):
        info = next((p for p in list_policies(folder) if p["name"] == name), None)
        if info is None:
            raise ValueError("Unknown policy")
        if not info["usable"]:
            raise ValueError("This policy was trained on different robot values. Train it again.")
        import onnxruntime
        self.info = info
        self.session = onnxruntime.InferenceSession(str(Path(folder) / name / "policy.onnx"), providers=["CPUExecutionProvider"])
        self.controller = GoalController(1)
        self.next_at, self.counts = 0.0, None

    def targets(self, t, config, telemetry, head, tail, goal, reading):
        """Joint targets in counts. telemetry rows hold position, velocity and load; reading holds the body sensors."""
        if self.counts is not None and t + 1e-6 < self.next_at:
            return self.counts
        self.next_at = t + CONTROL_S
        joints = config["joints"]
        sign = np.array([j["sign"] for j in joints], float)
        zero = np.array([j["zero"] for j in joints], float)

        def read(field):
            return np.array([float((telemetry.get(j["id"]) or {}).get(field) or 0) for j in joints])

        position = np.array([float((telemetry.get(j["id"]) or {}).get("position") or j["zero"]) for j in joints])
        seen = self.controller.observe(
            ((position - zero) / (sign * COUNTS_PER_RADIAN))[None], (read("velocity") / (sign * COUNTS_PER_RADIAN))[None],
            (sign * read("load") / 1000)[None], np.array([head[:2]], float), np.array([tail[:2]], float), np.array([goal], float), reading)
        action = self.session.run(None, {"obs": seen})[0]
        angles = self.controller.act(action, [t])[0]
        counts = np.round(zero + sign * angles * COUNTS_PER_RADIAN)
        self.counts = {j["id"]: int(min(j["max"], max(j["min"], c))) for j, c in zip(joints, counts)}
        return self.counts
