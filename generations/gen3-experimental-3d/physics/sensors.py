"""Simulated body sensors.

The robot has only the head's IMU and distance sensors (firmware/common/head_protocol.h). The IMUs of the other segments
and the belly pads exist here alone, for the network that judges the training.

Works on many robots at once from joint positions, speeds and touch forces, so CPU and GPU training share it.
Simplifications: every pad sees the whole load of its side of the segment, each distance zone is one ray through
its middle, and the snake does not see its own body.
"""
import math

import numpy as np

from gait import NUM_JOINTS
from physics import scenes

NODES = NUM_JOINTS + 1
# Pads sit 17 degrees left and right of straight down and stop feeling at 34 degrees.
PAD_ANGLE, PAD_EDGE = math.radians(17), math.radians(34)
PAD_FULL_MV = 2500.0          # the ESP32-C3 cannot measure higher
PAD_OHMS_1N, PAD_POWER = 6000.0, 0.8   # FSR402 curve, about 100 g; unmeasured
# Sensor places in the head frame, from docs/ideas/gen3-segment-design.md.
AHEAD_AT, DOWN_AT, DOWN_TILT = (0.0335, 0.0, -0.004), (0.032, 0.0, -0.014), math.radians(24)
AHEAD_RANGE, DOWN_RANGE = 4.0, 1.3
ZONE_ANGLES = np.radians([16.875, 5.625, -5.625, -16.875])  # 45 degrees over four zones


def pad_sites(index, center, half, radius):
    """Two touch zones on the belly of one segment. They overlap under the body, where both pads carry load."""
    middle, spread = (PAD_EDGE - PAD_ANGLE) / 2, (PAD_EDGE + PAD_ANGLE) / 2
    sites = ""
    for side, sign in (("left", 1), ("right", -1)):
        angle, reach = sign * middle, radius + 0.0015
        sites += (f'<site name="pad_{side}{index}" type="box" size="{half + radius:.5f} {radius * math.sin(spread):.5f} 0.005" '
                  f'pos="{center:.5f} {reach * math.sin(angle):.5f} {-reach * math.cos(angle):.5f}" euler="{angle:.5f} 0 0"/>')
    return sites


def pad_sensors():
    return "".join(f'<touch site="pad_{side}{index}"/>' for index in range(NODES) for side in ("left", "right"))


def rotation(q):
    w, x, y, z = np.moveaxis(np.asarray(q, float), -1, 0)
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
                     2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
                     2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(*w.shape, 3, 3)


def _turn(half_angle, axis):
    q = np.zeros((*np.shape(half_angle), 4))
    q[..., 0], q[..., 1 + axis] = np.cos(half_angle), np.sin(half_angle)
    return q


def _multiply(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], -1)


def segment_motion(qpos, qvel, axes):
    """Direction (w x y z) and turning speed (rad/s, own axes) of every segment, head first."""
    robots = len(qpos)
    turn, spin = np.empty((robots, NODES, 4)), np.empty((robots, NODES, 3))
    turn[:, 0], spin[:, 0] = qpos[:, 3:7], qvel[:, 3:6]
    for joint in range(NUM_JOINTS):
        axis, angle = axes[joint], qpos[:, 7 + joint]
        turn[:, joint + 1] = _multiply(turn[:, joint], _turn(angle / 2, axis))
        a, b = (axis + 1) % 3, (axis + 2) % 3
        c, s, before, after = np.cos(angle), np.sin(angle), spin[:, joint], spin[:, joint + 1]
        after[:, a], after[:, b] = c * before[:, a] + s * before[:, b], c * before[:, b] - s * before[:, a]
        after[:, axis] = before[:, axis] + qvel[:, 6 + joint]
    return turn, spin


def pad_millivolts(newtons, gain=1.0):
    """3.3 V, pad, pin, 10 kOhm to ground."""
    force = np.maximum(np.asarray(newtons, float) * gain, 1e-6)
    return np.minimum(3300 * 10000 / (10000 + PAD_OHMS_1N / force ** PAD_POWER), PAD_FULL_MV)


class World:
    """Obstacles of each robot's scene, for the distance sensors."""

    def __init__(self, robots):
        self.boxes = dict(pos=np.zeros((robots, scenes.MAX_BOXES, 3)), turn=np.zeros((robots, scenes.MAX_BOXES, 3, 3), np.float32),
                          half=np.zeros((robots, scenes.MAX_BOXES, 3), np.float32))
        self.rods = dict(pos=np.zeros((robots, scenes.MAX_CYLINDERS, 3)), turn=np.zeros((robots, scenes.MAX_CYLINDERS, 3, 3), np.float32),
                         size=np.zeros((robots, scenes.MAX_CYLINDERS, 2), np.float32))
        self.box_count, self.rod_count = np.zeros(robots, int), np.zeros(robots, int)
        self.rough, self.atlas = np.zeros(robots, bool), None

    def place(self, robot, scene):
        origin = np.array([*scene["origin"], 0.0])
        for i, item in enumerate(scene["boxes"]):
            self.boxes["pos"][robot, i] = np.add(item["pos"], origin)
            self.boxes["turn"][robot, i], self.boxes["half"][robot, i] = rotation(item["quat"]), item["half"]
        for i, item in enumerate(scene["cylinders"]):
            self.rods["pos"][robot, i] = np.add(item["pos"], origin)
            self.rods["turn"][robot, i], self.rods["size"][robot, i] = rotation(item["quat"]), (item["radius"], item["half"])
        self.box_count[robot], self.rod_count[robot] = len(scene["boxes"]), len(scene["cylinders"])
        self.rough[robot] = bool(scene["rough"])
        if scene["rough"] and self.atlas is None:
            self.atlas = np.clip(scenes.rough_atlas(), 0, scenes.ROUGH_MAX_M)

    def rays(self, start, along, rows=None):
        """Distance to the nearest surface. start: (robots, 3), along: (robots, rays, 3), unit length."""
        rows = np.arange(len(start)) if rows is None else rows
        box_count, rod_count, rough = self.box_count[rows], self.rod_count[rows], self.rough[rows]
        with np.errstate(divide="ignore", invalid="ignore"):
            floor = -start[:, None, 2] / along[..., 2]
            best = np.where((along[..., 2] < 0) & (floor >= 0), floor, np.inf)
            if count := int(box_count.max(initial=0)):
                from_, to = self._local(self.boxes, rows, count, start, along)
                half = self.boxes["half"][rows, None, :count]
                near, far = np.divide(-half - from_, to), np.divide(half - from_, to)
                enter = np.minimum(near, far).max(-1)
                leave = np.maximum(near, far).min(-1)
                hit = (enter <= leave) & (enter >= 0) & (np.arange(count) < box_count[:, None])[:, None]
                best = np.minimum(best, np.where(hit, enter, np.inf).min(-1))
            if count := int(rod_count.max(initial=0)):
                best = np.minimum(best, self._rods(rows, count, start, along))
        if rough.any():
            best[rough] = np.minimum(best[rough], self._ground(start[rough], along[rough]))
        return best

    @staticmethod
    def _local(items, rows, count, start, along):
        turn = items["turn"][rows, :count]
        # Single precision is plenty here and halves the work for a thousand robots.
        from_ = np.einsum("nbji,nbj->nbi", turn, (start[:, None] - items["pos"][rows, :count]).astype(np.float32))[:, None]
        to = np.matmul(along.astype(np.float32)[:, None], turn)
        return from_, to.transpose(0, 2, 1, 3)

    def _rods(self, rows, count, start, along):
        from_, to = self._local(self.rods, rows, count, start, along)
        radius, half = np.moveaxis(self.rods["size"][rows, None, :count], -1, 0)
        a = to[..., 0] ** 2 + to[..., 1] ** 2
        b = from_[..., 0] * to[..., 0] + from_[..., 1] * to[..., 1]
        c = from_[..., 0] ** 2 + from_[..., 1] ** 2 - radius ** 2
        side = (-b - np.sqrt(b * b - a * c)) / a
        side = np.where((side >= 0) & (np.abs(from_[..., 2] + side * to[..., 2]) <= half), side, np.inf)
        cap = (-np.sign(to[..., 2]) * half - from_[..., 2]) / to[..., 2]
        reach = (from_[..., 0] + cap * to[..., 0]) ** 2 + (from_[..., 1] + cap * to[..., 1]) ** 2
        cap = np.where((cap >= 0) & (reach <= radius ** 2), cap, np.inf)
        real = (np.arange(count) < self.rod_count[rows, None])[:, None]
        return np.where(real, np.fmin(side, cap), np.inf).min(-1)

    def _ground(self, start, along, samples=40):
        """Rough ground. It is at most ROUGH_MAX_M high, so only the low part of each ray is sampled."""
        height, slope, lid = start[:, None, 2], along[..., 2], scenes.ROUGH_MAX_M + 0.002
        with np.errstate(divide="ignore", invalid="ignore"):
            enter, leave = np.sort(np.stack([(lid - height) / slope, -height / slope]), 0)
        level = np.abs(slope) < 1e-9
        enter = np.clip(np.where(level, 0, enter), 0, 2.5)
        leave = np.clip(np.where(level, 2.5 * (height < lid), leave), 0, 2.5)
        steps = enter[..., None] + (leave - enter)[..., None] * np.linspace(0, 1, samples)
        points = start[:, None, None] + along[:, :, None] * steps[..., None]
        rows, columns = self.atlas.shape
        size = np.array([columns, rows]) * scenes.CELL_M / 2
        place = (points[..., :2] - scenes.ATLAS_CENTER + size) / (2 * size) * [columns - 1, rows - 1]
        column, row = np.moveaxis(place, -1, 0)
        i, j = np.clip(row.astype(int), 0, rows - 2), np.clip(column.astype(int), 0, columns - 2)
        v, u = row - i, column - j
        top = (self.atlas[i, j] * (1 - v) * (1 - u) + self.atlas[i + 1, j] * v * (1 - u)
               + self.atlas[i, j + 1] * (1 - v) * u + self.atlas[i + 1, j + 1] * v * u) + 0.001
        gap = points[..., 2] - top
        under = (gap <= 0) & (leave > enter)[..., None]
        first = under.argmax(-1)[..., None]
        before = np.maximum(first - 1, 0)
        above, below = np.take_along_axis(gap, before, -1), np.take_along_axis(gap, first, -1)
        near, far = np.take_along_axis(steps, before, -1), np.take_along_axis(steps, first, -1)
        hit = near + (far - near) * np.clip(above / np.maximum(above - below, 1e-9), 0, 1)
        return np.where(under.any(-1), hit[..., 0], np.inf)


class BodySensors:
    """Readings of every segment, one set per control period.

    read() returns the previous period's values, because Wi-Fi and the control loop take about that long. With `rng` each robot
    gets its own imperfect sensors, so a policy cannot rely on perfect ones.
    """

    def __init__(self, model, robots, rng=None):
        self.axes = [int(np.argmax(np.abs(a))) for a in model.jnt_axis[1:]]
        self.robots, self.rng = robots, rng
        self.world = World(robots)
        self.north = np.random.default_rng(7).uniform(-math.pi, math.pi, (robots, NODES))  # every IMU has its own
        self.gain, self.dead = np.ones((robots, NODES, 2)), np.zeros((robots, NODES, 2), bool)
        self.tilt, self.drift = np.zeros((robots, NODES, 3)), np.zeros((robots, NODES, 3))
        self.turn_count = np.zeros(robots, int)
        self.now = self._empty()
        up, left = np.meshgrid(ZONE_ANGLES, ZONE_ANGLES, indexing="ij")  # rows from the top, columns from the left
        ahead = np.stack([np.ones(16), np.tan(left).ravel(), np.tan(up).ravel()], -1)
        self.ahead = ahead / np.linalg.norm(ahead, axis=1, keepdims=True)
        self.below = np.array([[math.cos(DOWN_TILT), 0, -math.sin(DOWN_TILT)]])

    def _empty(self):
        n = self.robots
        level = np.zeros((n, NODES, 4))
        level[..., 0] = 1
        return dict(quaternion=level, gyro=np.zeros((n, NODES, 3)), pads=np.zeros((n, NODES, 2)),
                    down=np.full(n, np.nan), forward=np.full((n, 16), np.nan))

    def reset(self, rows, picked):
        rows = np.asarray(rows, int)
        for robot, scene in zip(rows, picked):
            self.world.place(robot, scene)
        for name, values in self._empty().items():
            self.now[name][rows] = values[rows]
        self.turn_count[rows] = 0
        if self.rng is not None:
            shape = (len(rows), NODES)
            self.gain[rows] = self.rng.uniform(0.5, 1.8, (*shape, 2))
            self.dead[rows] = self.rng.random((*shape, 2)) < 0.03
            self.tilt[rows] = self.rng.normal(0, math.radians(1.5), (*shape, 3))
            self.drift[rows] = self.rng.normal(0, 0.01, (*shape, 3))

    def read(self, qpos, qvel, touch):
        """touch: newtons from the touch sensors, (robots, 2 * segments), averaged since the last reading."""
        before = self.now
        turn, spin = segment_motion(qpos, qvel, self.axes)
        clean = turn[:, 0]
        noise = (lambda scale, shape: self.rng.normal(0, scale, shape)) if self.rng is not None else (lambda scale, shape: 0.0)
        small = np.concatenate([np.ones((*turn.shape[:2], 1)), (self.tilt + noise(0.003, self.tilt.shape)) / 2], -1)
        seen = _multiply(_multiply(_turn(-self.north / 2, 2), turn), small)
        forces = np.asarray(touch, float).reshape(self.robots, NODES, 2)
        # Both zones feel a contact under the middle of the belly; it is one force shared by two pads.
        shared = np.minimum(forces[..., 0], forces[..., 1])[..., None] / 2
        pads = pad_millivolts(forces - shared, self.gain) + noise(15, forces.shape)
        now = dict(quaternion=seen / np.linalg.norm(seen, axis=-1, keepdims=True), gyro=spin + self.drift + noise(0.01, spin.shape),
                   pads=np.where(self.dead, 0, np.clip(pads, 0, PAD_FULL_MV)))
        frame = rotation(clean)
        now["down"] = self._distance(np.arange(self.robots), qpos, frame, DOWN_AT, self.below, DOWN_RANGE, noise)[:, 0]
        fresh = np.flatnonzero(self.turn_count % 2 == 0)  # the forward sensor gives 10 pictures a second
        now["forward"] = before["forward"].copy()
        if len(fresh):
            now["forward"][fresh] = self._distance(fresh, qpos, frame, AHEAD_AT, self.ahead, AHEAD_RANGE, noise)
        self.turn_count += 1
        self.now = now
        return before

    def _distance(self, rows, qpos, frame, place, rays, limit, noise):
        start = qpos[rows, :3] + np.einsum("nij,j->ni", frame[rows], place)
        metres = self.world.rays(start, np.einsum("nij,rj->nri", frame[rows], rays), rows)
        metres = metres * (1 + noise(0.03, metres.shape))
        if self.rng is not None:
            metres = np.where(self.rng.random(metres.shape) < 0.02, np.inf, metres)  # a missed reading
        return np.where(metres <= limit, metres * 1000, np.nan)
