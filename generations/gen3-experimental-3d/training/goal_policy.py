"""What the brain sees and does. It plays calibrated gaits; training and the dashboard both use this file."""
import json
import math
from pathlib import Path

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS
from physics.params import body_id
from physics.servo import CONTROL_S
from training.gait_bank import FLOOR_NAMES, GAITS, PITCH, GaitBank, GaitPlayer

POLICY_DIR = Path(__file__).with_name("policies")
VERSION = 4  # 4: plays the calibrated gaits. 3 and older made their own wave.
# The first action is a gait's place in GAITS; the rest run from -1 to 1.
SPEED, SIZE, TURN = 0.3, 0.25, math.radians(20)  # largest changes to a calibrated gait
RESIDUAL = math.radians(8)
SMOOTH_S = 0.4
DECIDE_S = 2.0  # a gait is kept this long before the next choice; the glide into it takes the first second
ACTIONS = 1 + 1 + 3 + NUM_JOINTS  # gait, floor type, (speed, size, turn), joint corrections
LOWEST, HIGHEST = -np.ones(ACTIONS, np.float32), np.ones(ACTIONS, np.float32)
LOWEST[0], HIGHEST[0] = 0, len(GAITS) - 1
LOOK_BACK = (10, 20, 30, 40)  # control steps: how far the robot really moved in the last 0.5 to 2 seconds
SENSED = 3 + 3 + 1 + 16  # head: up, turning, distance down and ahead. The joint angles give the rest of the body.
READY = 5 * NUM_JOINTS + 2 + 3 + 2  # place of the flag that says a gait choice is listened to now
HELPFUL = slice(READY + 1, READY + 1 + len(GAITS))  # how fast each gait would close in on the goal, from its calibration
OBSERVATIONS = HELPFUL.stop + len(GAITS) + len(FLOOR_NAMES) + 4 + 4 + 3 * len(LOOK_BACK) + SENSED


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
    """Turns the brain's actions into joint angles for many robots, using only what the robot can measure."""

    def __init__(self, robots, bank):
        self.bank, self.player = bank, GaitPlayer(bank, robots, CONTROL_S)
        self.adjust, self.residual = np.zeros((robots, 3)), np.zeros((robots, NUM_JOINTS))
        self.wait = np.zeros(robots)
        self.track, self.age = np.zeros((robots, LOOK_BACK[-1] + 1, 3)), np.zeros(robots, int)  # newest place first
        self.measured = None

    def reset(self, rows):
        self.player.reset(rows)
        self.adjust[rows], self.residual[rows], self.wait[rows], self.age[rows] = 0, 0, 0, 0

    def act(self, action):
        """Returns the joint angles and which robots changed their gait."""
        action = np.clip(np.nan_to_num(np.asarray(action, float)), LOWEST, HIGHEST)
        changed, rows = np.zeros(len(action), bool), np.flatnonzero(self.wait < 1e-6)
        if len(rows):
            floor = np.minimum(((action[rows, 1] + 1) / 2 * len(FLOOR_NAMES)).astype(int), len(FLOOR_NAMES) - 1)
            changed[rows] = self.player.choose(rows, np.round(action[rows, 0]).astype(int), floor)
            self.wait[rows] = DECIDE_S
        self.wait -= CONTROL_S
        blend = CONTROL_S / SMOOTH_S
        self.adjust += blend * (action[:, 2:5] - self.adjust)
        self.residual += blend * 2 * (RESIDUAL * action[:, 5:] - self.residual)
        speed, size, turn = self.adjust.T
        return self.player.step(1 + SPEED * speed, 1 + SIZE * size, TURN * turn, self.residual, self.measured), changed

    def _moved(self, middle, heading):
        """How far the robot moved and turned over the look-back times, seen from the robot. It shows how well the floor grips."""
        self.track = np.roll(self.track, 1, axis=1)
        self.track[:, 0] = np.column_stack([middle, heading])
        fresh = self.age == 0
        self.track[fresh] = self.track[fresh, :1]
        self.age += 1
        step = self.track[:, :1] - self.track[:, LOOK_BACK]
        c, s = np.cos(heading)[:, None], np.sin(heading)[:, None]
        turned = (step[..., 2] + math.pi) % (2 * math.pi) - math.pi
        return np.concatenate([c * step[..., 0] + s * step[..., 1], c * step[..., 1] - s * step[..., 0], turned], 1)

    def observe(self, angle, velocity, load, head, tail, goal, reading):
        """Head and tail XY come from the overhead camera on the robot."""
        middle, along = (head + tail) / 2, head - tail
        to_goal, heading = goal - middle, np.arctan2(along[:, 1], along[:, 0])
        distance = np.linalg.norm(to_goal, axis=1)
        bearing = np.arctan2(to_goal[:, 1], to_goal[:, 0]) - heading
        w, x, y, z = reading["quaternion"][:, 0].T
        roll = np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
        self.measured = angle, velocity, roll, np.arcsin(np.clip(2 * (w * y - z * x), -1, 1))
        play = self.player
        forward, left, turn, width, _ = self.bank.card[play.gait, play.floor].T
        cards = self.bank.card[:, play.floor]
        helpful = cards[..., 0] * np.cos(bearing) + cards[..., 1] * np.sin(bearing)
        return np.concatenate([
            angle, (play.target - angle) * 2, np.clip(velocity / 5, -3, 3), np.clip(load, -1, 1), self.residual / RESIDUAL,
            np.stack([np.sin(play.phase), np.cos(play.phase)], 1), self.adjust,
            np.stack([play.blend, np.clip(self.wait / DECIDE_S, 0, 1), self.wait < 1e-6], 1), 10 * helpful.T,
            np.eye(len(GAITS))[play.gait], np.eye(len(FLOOR_NAMES))[play.floor],
            np.stack([5 * forward, 5 * left, 2 * turn, width], 1),  # what this gait did in calibration
            np.stack([np.cos(bearing), np.sin(bearing), np.clip(distance, 0, 2), np.linalg.norm(along, axis=1)], 1),
            2 * self._moved(middle, heading), sensed(reading)], axis=1).astype(np.float32)


def list_policies(folder=POLICY_DIR):
    found = []
    for path in sorted(Path(folder).glob("*/policy.json")):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            usable = (info["version"] == VERSION and info["model_id"] == body_id()
                      and path.with_name("policy.onnx").is_file() and path.with_name("gaits.json").is_file())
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
            raise ValueError("This brain was trained for another body or by the old method. Train it again.")
        import onnxruntime
        self.info = info
        self.session = onnxruntime.InferenceSession(str(Path(folder) / name / "policy.onnx"), providers=["CPUExecutionProvider"])
        table = json.loads((Path(folder) / name / "gaits.json").read_text(encoding="utf-8"))
        self.controller = GoalController(1, GaitBank(table))
        self.next_at, self.counts = 0.0, None

    @property
    def playing(self):
        """The gait and floor type in use, for the dashboard."""
        play = self.controller.player
        return dict(gait=GAITS[play.gait[0]], floor=FLOOR_NAMES[play.floor[0]])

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
        angles = self.controller.act(action)[0][0]
        counts = np.round(zero + sign * angles * COUNTS_PER_RADIAN)
        self.counts = {j["id"]: int(min(j["max"], max(j["min"], c))) for j, c in zip(joints, counts)}
        return self.counts
