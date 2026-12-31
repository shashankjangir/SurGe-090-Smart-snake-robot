"""All calibrated gaits as one table, played for many robots at once. Training, the dashboard and the robot use this file."""
import json
import math
from pathlib import Path

import numpy as np

from gait import COUNTS_PER_RADIAN, GAIT_ANGLE_LIMIT_DEG, NUM_JOINTS, load_map
from training import snake_caterpillar
from training.closed_loop import MAX_RESIDUAL_DEG, POLICY_KEYS
from training.domain_rand import FLOORS
from training.gait_evaluator import params_to_radians
from training.train_gait import BEST_GAITS_PATH, CURRICULA, is_current, vector_to_params

GAITS = tuple(CURRICULA)  # the order is part of a trained brain: its first output is a place in this list
FLOOR_NAMES = tuple(FLOORS)
PITCH = np.arange(NUM_JOINTS) % 2 == 0  # IDs 1, 3, 5 ... are pitch
ORDER = np.arange(NUM_JOINTS) // 2
PULSE, FEEDBACK = GAITS.index(snake_caterpillar.STAGE), GAITS.index("closed_loop_residual")
CARD = ("forward", "left", "turn", "width", "passed")  # m/s, m/s, rad/s, m, 0 or 1


def missing_gaits(path=BEST_GAITS_PATH):
    """Gaits that are not calibrated for the present body."""
    try:
        stages = json.loads(Path(path).read_text(encoding="utf-8")).get("stages", {})
    except (OSError, ValueError):
        stages = {}
    return [name for name in GAITS if not is_current(stages.get(name))]


def snapshot(path=BEST_GAITS_PATH):
    """The part of a calibration a brain needs. It is saved with the brain, so tuning a gait later cannot change it."""
    missing = missing_gaits(path)
    if missing:
        raise ValueError(f"Calibrate the gaits for this body first: {len(missing)} of {len(GAITS)} are missing")
    stages = json.loads(Path(path).read_text(encoding="utf-8"))["stages"]
    table = {}
    for name in GAITS:
        table[name] = {}
        for floor in FLOOR_NAMES:
            version, m = stages[name]["floors"][floor], stages[name]["floors"][floor]["bench_metrics"]
            table[name][floor] = dict(params=version["params"], card=[
                m["forward_m"] / m["seconds"], m["lateral_m"] / m["seconds"], math.radians(m["delta_yaw_deg"]) / m["seconds"],
                m["width_m"], float(version["passed"])])
    return table


def hand_made():
    """The settings calibration starts from. Enough to test the code and the computer, never to train on."""
    table = {}
    for name in GAITS:
        params = vector_to_params(name, np.array(CURRICULA[name]["mean"], float))
        table[name] = {floor: dict(params=params | params.get("_base_params", {}), card=[0.0] * len(CARD)) for floor in FLOOR_NAMES}
    return table


class GaitBank:
    """Every joint of every gait is centre + size * sin(ratio * phase + shift), except the travelling pulse."""

    def __init__(self, table):
        shape = (len(GAITS), len(FLOOR_NAMES))
        self.centre, self.size, self.shift, self.ratio = (np.zeros((*shape, NUM_JOINTS)) for _ in range(4))
        self.frequency, self.card = np.zeros(shape), np.zeros((*shape, len(CARD)))
        self.gains = np.zeros((len(FLOOR_NAMES), len(POLICY_KEYS)))
        config = load_map()
        self.sign = np.array([j["sign"] for j in config["joints"]], float)
        self.tracking = config["tracking_error"] / COUNTS_PER_RADIAN
        self.speed = config["speed"] / COUNTS_PER_RADIAN
        for g, name in enumerate(GAITS):
            for f, floor in enumerate(FLOOR_NAMES):
                params = table[name][floor]["params"]
                rad = params_to_radians(params)
                rows = [(rad["overrides"] or {}).get(joint + 1) for joint in range(NUM_JOINTS)]
                on = np.array([row is None or row["enabled"] for row in rows], float)
                gain, bias, phase = (np.array([(row or {}).get(key, default) for row in rows], float)
                                     for key, default in (("gain", 1.0), ("bias", 0.0), ("phase", 0.0)))
                ratio = np.where(PITCH, rad["pitch_freq_ratio"], 1.0)
                self.centre[g, f] = on * (bias + gain * np.where(PITCH, 0, rad["bias"]))
                self.size[g, f] = on * gain * np.where(PITCH, rad["pitch"], rad["yaw"])
                self.shift[g, f] = -ratio * ORDER * rad["lag"] + np.where(PITCH, rad["offset"], 0) + phase
                self.ratio[g, f], self.frequency[g, f] = ratio, rad["frequency"]
                self.card[g, f] = table[name][floor]["card"]
        for f, floor in enumerate(FLOOR_NAMES):
            self.gains[f] = [table["closed_loop_residual"][floor]["params"][key] for key in POLICY_KEYS]

    def angles(self, gait, floor, phase, size, measured):
        """Joint angles of each robot's gait at its phase. measured is (angle, velocity, roll, pitch) of the robots."""
        wave = self.size[gait, floor] * np.sin(self.ratio[gait, floor] * phase[:, None] + self.shift[gait, floor])
        pulse = gait == PULSE
        if pulse.any():
            wave[pulse] = self._pulse(phase[pulse], self.size[gait[pulse], floor[pulse]])
        out = self.centre[gait, floor] + size[:, None] * wave
        steady = gait == FEEDBACK
        if steady.any():
            out[steady] = self._feedback(out[steady], self.gains[floor[steady]], *(value[steady] for value in measured))
        return out

    @staticmethod
    def _pulse(phase, size):
        """snake_caterpillar.targets for many robots: one bend that travels from head to tail."""
        pairs = NUM_JOINTS // 2
        age = (phase[:, None] / (2 * math.pi) * pairs - ORDER) % pairs

        def raised(progress):
            angle = math.pi * np.clip(progress, 0, 1)
            return 0.5 - (9 * np.cos(angle) - np.cos(3 * angle)) / 16

        return size * np.where(PITCH, -raised(2 * np.minimum(age, 1 - age)), raised(np.minimum((age - 0.25) / 0.75, 2 - age)))

    def _feedback(self, base, gains, angle, velocity, roll, pitch):
        """ClosedLoopResidualPolicy.compute_targets for many robots."""
        kp_yaw, kd_yaw, kp_pitch, kd_pitch, roll_yaw, roll_pitch, pitch_pitch, amp_roll = gains.T[:, :, None]
        roll, pitch = roll[:, None], pitch[:, None]
        base = base * np.clip(1 + amp_roll * np.abs(roll), 0.7, 1.2)
        behind, moving = self.sign * (base - angle) / self.tracking, self.sign * velocity / self.speed
        fix = np.where(PITCH, kp_pitch * behind + kd_pitch * moving + roll_pitch * roll + pitch_pitch * pitch,
                       kp_yaw * behind + kd_yaw * moving + roll_yaw * roll)
        return base + np.radians(np.clip(10 * fix, -MAX_RESIDUAL_DEG, MAX_RESIDUAL_DEG))


class GaitPlayer:
    """Plays one gait per robot and glides from the old gait to a new one. The wave itself never restarts."""
    BLEND_S = 1.0
    START_S = 1.0
    LIMIT = math.radians(GAIT_ANGLE_LIMIT_DEG)

    def __init__(self, bank, robots, step_s):
        self.bank, self.step_s = bank, step_s
        self.fastest = min(bank.speed, 3000 / COUNTS_PER_RADIAN) * step_s
        self.gait, self.floor, self.old_gait, self.old_floor = (np.zeros(robots, int) for _ in range(4))
        self.blend, self.phase, self.started = np.ones(robots), np.zeros(robots), np.zeros(robots)
        self.target = np.zeros((robots, NUM_JOINTS))

    def reset(self, rows):
        self.gait[rows] = self.floor[rows] = self.old_gait[rows] = self.old_floor[rows] = 0
        self.blend[rows], self.phase[rows], self.started[rows], self.target[rows] = 1, 0, 0, 0

    def choose(self, rows, gait, floor):
        """Start gliding to a gait. Returns which of the rows really changed."""
        changed = (gait != self.gait[rows]) | (floor != self.floor[rows])
        fresh, rows = self.started[rows] == 0, np.asarray(rows)
        glide = rows[changed & ~fresh]
        self.old_gait[glide], self.old_floor[glide], self.blend[glide] = self.gait[glide], self.floor[glide], 0
        self.gait[rows], self.floor[rows] = gait, floor
        return changed & ~fresh

    def step(self, speed, size, turn, fixes, measured):
        """Next joint targets. speed and size multiply the gait; turn (rad) leans the yaw joints; fixes (rad) are per joint."""
        share = self.blend * self.blend * (3 - 2 * self.blend)
        frequency = share * self.bank.frequency[self.gait, self.floor] + (1 - share) * self.bank.frequency[self.old_gait, self.old_floor]
        self.phase += 2 * math.pi * frequency * speed * self.step_s
        angles = self.bank.angles(self.gait, self.floor, self.phase, size, measured)
        gliding = share < 1
        if gliding.any():
            old = self.bank.angles(self.old_gait[gliding], self.old_floor[gliding], self.phase[gliding], size[gliding],
                                   [value[gliding] for value in measured])
            angles[gliding] = share[gliding, None] * angles[gliding] + (1 - share[gliding, None]) * old
        self.started += self.step_s
        self.blend = np.minimum(1, self.blend + self.step_s / self.BLEND_S)
        wanted = np.minimum(1, self.started / self.START_S)[:, None] * (angles + np.where(PITCH, 0, turn[:, None])) + fixes
        wanted = np.clip(wanted, -self.LIMIT, self.LIMIT)
        # Never ask a motor to move faster than the speed limit of the joint map.
        self.target = self.target + np.clip(wanted - self.target, -self.fastest, self.fastest)
        return self.target
