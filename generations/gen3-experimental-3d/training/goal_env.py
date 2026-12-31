"""Many robots learning to reach a point, on CPU or GPU, for Stable-Baselines3."""
import math
from collections import defaultdict, deque

import numpy as np
from gymnasium import spaces
from stable_baselines3.common.vec_env import VecEnv

from gait import COUNTS_PER_RADIAN, NUM_JOINTS, load_map
from physics.model import TAIL_M, build_model, servo_limits
from physics.params import load_params
from physics.scenes import HEAD_X, make_scene
from physics.sensors import NODES, BodySensors, segment_motion
from physics.servo import CONTROL_S, TICKS, ServoBank
from training.backends import make_backend
from training.gait_bank import GaitBank, hand_made, missing_gaits, snapshot
from training.goal_policy import HIGHEST, LOWEST, OBSERVATIONS, GoalController, up_direction

EPISODE_S = 30.0  # long enough for the slow gaits that fit through narrow places
LIGHT_TOUCH_N, HARDEST_N = 8.0, 60.0  # sideways push against obstacles that is free, and the most that is counted
# What only the judge of the training sees: belly loads, every segment's lie, head speed, friction, weight, strength, delay.
JUDGE_ONLY = 2 * NODES + 3 * NODES + 3 + 4
REACHED_M = 0.15
# Harder groups are added as the policy succeeds: (environment, lowest and highest difficulty).
LEVELS = (
    (("tile", 0, .5), ("wood", 0, .5), ("concrete", 0, .5)),
    (("carpet", 0, 1), ("rubber", 0, 1), ("wet_tile", 0, 1), ("mixed_grip", 0, 1), ("ramp_up", 0, .4), ("ramp_down", 0, .4), ("ramp_across", 0, .4)),
    (("bumps", 0, .7), ("gravel", 0, .7), ("step_field", 0, .5), ("crossing_ramps", 0, .6), ("ramp_up", .3, .8), ("ramp_across", .3, .8)),
    (("pegs", 0, .5), ("boxes", 0, .5), ("doorway", 0, .5), ("step", 0, .4), ("pipe_over", 0, .4), ("gap", 0, .4)),
    (("corridor", 0, .7), ("bent_corridor", 0, .6), ("low_ceiling", 0, .7), ("pipe", 0, .6), ("pegs", .4, 1), ("boxes", .4, 1)),
    (("rubble", 0, 1), ("room", 0, 1), ("mission", 0, 1), ("stairs", 0, .5), ("step_field", .4, 1)),
)
# Seeds from here on are never used in training.
BENCHMARK_SEED = 1_000_000
# Every place type is first practised on this one layout; once learned, each attempt gets a new one.
PRACTICE_SEED = 0
LEARNED_RATE, LEARNED_TRIES = 0.8, 50


def level_names(level):
    return [name for name, *_ in LEVELS[level]]


def benchmark(names=None, difficulties=(0.15, 0.5, 0.85), seeds=2):
    names = names or [name for name in dict.fromkeys(n for level in LEVELS for n, *_ in level)]
    return [make_scene(name, d, BENCHMARK_SEED + s) for name in names for d in difficulties for s in range(seeds)]


class GoalEnv(VecEnv):
    def __init__(self, robots, device="auto", seed=0, fixed=None, level=0, randomize=True, table=None):
        """table is a calibration from gait_bank.snapshot. Without one, the present calibration or the hand-made gaits are used."""
        self.config, self.params = load_map(), load_params()
        self.model = build_model(self.config, self.params)
        self.backend = make_backend(self.model, robots, device)
        self.rng = np.random.default_rng(seed)
        self.fixed, self.level, self.randomize = fixed, level, randomize
        super().__init__(robots, spaces.Box(-10, 10, (OBSERVATIONS + JUDGE_ONLY,), np.float32), spaces.Box(LOWEST, HIGHEST, dtype=np.float32))
        self.stall, self.no_load = servo_limits(self.params)
        self.rated = self.params["servo"]["rated_torque_nm"]
        servo = self.params["servo"]
        self.table = table or (hand_made() if missing_gaits() else snapshot())
        self.controller = GoalController(robots, GaitBank(self.table))
        self.bank = ServoBank(robots, NUM_JOINTS, servo["delay_s"], self.no_load, servo["deadband_counts"] / COUNTS_PER_RADIAN)
        self.sensors = BodySensors(self.model, robots, np.random.default_rng([seed, 1]) if randomize else None)
        self.scenes = [None] * robots
        self.goal, self.origin = np.zeros((robots, 2)), np.zeros((robots, 2))
        self.clock, self.distance = np.zeros(robots), np.zeros(robots)
        self.last_action = np.zeros((robots, len(LOWEST) - 2))  # adjustments and corrections
        self.total, self.energy = np.zeros(robots), np.zeros(robots)
        self.recent = []  # reached or not, for promotion
        self.practice = 0.5  # share of attempts at the newest level
        self.learned = set()  # place types that now change their layout every attempt
        # A window shorter than one round of robots would see the quick successes before the timeouts.
        self.tries = defaultdict(lambda: deque(maxlen=max(LEARNED_TRIES, robots // 3)))
        self.actions = None
        self.next_fixed = 0
        self.felt = self.sensors.now
        self.touch, self.hidden = np.zeros((robots, 2 * NODES)), np.zeros((robots, 4))

    # --- scenes -------------------------------------------------------------
    def _scene(self):
        if self.fixed is not None:
            scene = self.fixed[self.next_fixed % len(self.fixed)]
            self.next_fixed += 1
            return scene, self.level
        # Half the robots practise the newest level; the rest keep the earlier ones fresh.
        level = self.level if self.rng.random() < self.practice else int(self.rng.integers(self.level + 1))
        name, low, high = LEVELS[level][self.rng.integers(len(LEVELS[level]))]
        if name not in self.learned:
            return make_scene(name, (low + high) / 2, PRACTICE_SEED), level
        return make_scene(name, float(self.rng.uniform(low, high)), int(self.rng.integers(PRACTICE_SEED + 1, BENCHMARK_SEED))), level

    def _reset(self, rows):
        rows = np.asarray(rows, int)
        count, picked = len(rows), [self._scene() for _ in rows]
        mass, strength = np.ones(count), np.ones(count)
        servo = self.params["servo"]
        self.bank.delay[rows] = servo["delay_s"]
        self.bank.speed[rows] = self.no_load
        if self.randomize:
            mass, strength = self.rng.uniform(0.8, 1.25, count), self.rng.uniform(0.75, 1.0, count)
            self.bank.delay[rows] = np.clip(servo["delay_s"] + self.rng.uniform(-0.04, 0.06, count), 0, 0.3)
            self.bank.speed[rows] = self.no_load * strength
        qpos = np.zeros((count, self.model.nq))
        for k, (i, (scene, level)) in enumerate(zip(rows, picked)):
            self.scenes[i] = dict(scene, level=level)
            self.goal[i], self.origin[i] = scene["goal"], scene["origin"]
            qpos[k, :7] = [scene["origin"][0] + HEAD_X, scene["origin"][1],
                           self.params["body"]["radius_m"] + 0.003 + scene["spawn_z"], 1, 0, 0, 0]
        self.backend.reset(rows, [s for s, _ in picked], qpos, mass, strength)
        self.touch[rows] = 0
        self.hidden[rows] = np.stack([[s["friction"] for s, _ in picked], mass, strength, 5 * self.bank.delay[rows]], 1)
        self.controller.reset(rows)
        self.sensors.reset(rows, [s for s, _ in picked])
        self.bank.reset(rows, 0.0)
        self.clock[rows] = self.total[rows] = self.energy[rows] = 0
        self.last_action[rows] = 0
        self.distance[rows] = self._distance()[rows]

    # --- measurements -------------------------------------------------------
    def _chain(self):
        """Head and tail XY relative to the scene, from joint angles alone."""
        q = self.backend.qpos
        w, x, y, z = q[:, 3:7].T
        rot = np.empty((len(q), 3, 3))
        rot[:, 0] = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], 1)
        rot[:, 1] = np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], 1)
        rot[:, 2] = np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], 1)
        point = q[:, :3].copy()
        offsets = self.model.body_pos[2:, 0]
        for joint in range(NUM_JOINTS):
            point = point + rot[:, :, 0] * offsets[joint]
            c, s = np.cos(q[:, 7 + joint])[:, None], np.sin(q[:, 7 + joint])[:, None]
            a, b, d = rot[:, :, 0].copy(), rot[:, :, 1].copy(), rot[:, :, 2].copy()
            if joint % 2 == 0:
                rot[:, :, 0], rot[:, :, 2] = a * c - d * s, a * s + d * c
            else:
                rot[:, :, 0], rot[:, :, 1] = a * c + b * s, -a * s + b * c
        tail = point - rot[:, :, 0] * TAIL_M
        return q[:, :2] - self.origin, tail[:, :2] - self.origin

    def _distance(self):
        head, tail = self._chain()
        return np.linalg.norm(self.goal - (head + tail) / 2, axis=1)

    def _observe(self):
        head, tail = self._chain()
        load = (self.backend.force + self.torque_loss()) / self.stall
        if self.randomize:  # the overhead camera is right to about a centimetre
            head, tail = head + self.rng.normal(0, 0.01, head.shape), tail + self.rng.normal(0, 0.01, tail.shape)
        robot = self.controller.observe(self.backend.qpos[:, 7:], self.backend.qvel[:, 6:], load, head, tail, self.goal, self.felt)
        lie = up_direction(segment_motion(self.backend.qpos, self.backend.qvel, self.sensors.axes)[0]).reshape(len(robot), -1)
        return np.concatenate([robot, self.touch / 10, lie, self.backend.qvel[:, :3], self.hidden], 1).astype(np.float32)

    def torque_loss(self):
        return -self.model.dof_damping[6:] * self.backend.qvel[:, 6:]

    # --- VecEnv -------------------------------------------------------------
    def reset(self):
        self._reset(np.arange(self.num_envs))
        self.felt = self.sensors.now
        return self._observe()

    def step_async(self, actions):
        self.actions = np.clip(actions, LOWEST, HIGHEST)

    def step_wait(self):
        target, changed = self.controller.act(self.actions)
        self.bank.command(target)
        work, strain, touch = np.zeros(self.num_envs), np.zeros(self.num_envs), 0
        for tick in range(TICKS):
            self.backend.step(self.bank.tick(tick, self.backend.qpos[:, 7:]))
            touch = touch + self.backend.touch / TICKS
            torque = self.backend.force + self.torque_loss()
            work += np.abs(torque * self.backend.qvel[:, 6:]).sum(1) * CONTROL_S / TICKS
            strain += np.clip(np.abs(torque) - self.rated, 0, None).sum(1) / TICKS
        self.clock += CONTROL_S
        broken = ~np.isfinite(self.backend.qpos).all(1) | (np.abs(self.backend.qvel) > 200).any(1)
        before = self.distance
        with np.errstate(invalid="ignore"):
            now = np.where(broken, before, self._distance())
        self.distance = now
        reached = (now < REACHED_M) & ~broken
        fine = self.actions[:, 2:]
        jerk = ((fine - self.last_action) ** 2).mean(1)
        self.last_action = fine.copy()
        push = np.clip(np.nan_to_num(self.backend.push()) - LIGHT_TOUCH_N, 0, HARDEST_N)
        self.energy += work
        # Crossing a metre earns 10; effort costs about 1 over the same metre, so standing still never pays.
        # Light contact is free. A hard push costs about 3 a second, and a needless change of gait a little.
        reward = 10 * (before - now) - 0.003 * work - 0.002 * strain - 0.002 * jerk - 0.005 - 0.004 * push - 0.05 * changed + 5.0 * reached - 5.0 * broken
        self.total += reward
        timeout = self.clock >= EPISODE_S - 1e-6
        done = reached | timeout | broken
        steady = np.nan_to_num(np.clip(self.backend.qpos, -1e3, 1e3)), np.nan_to_num(np.clip(self.backend.qvel, -1e3, 1e3))
        self.touch = np.nan_to_num(touch)
        self.felt = self.sensors.read(*steady, self.touch)
        seen = np.nan_to_num(self._observe(), nan=0.0, posinf=0.0, neginf=0.0)
        infos = [{} for _ in range(self.num_envs)]
        rows = np.flatnonzero(done)
        for i in rows:
            scene = self.scenes[i]
            infos[i] = dict(
                terminal_observation=seen[i].copy(), **{"TimeLimit.truncated": bool(timeout[i] and not reached[i] and not broken[i])},
                episode=dict(r=float(self.total[i]), l=int(round(self.clock[i] / CONTROL_S)), t=0.0),
                result=dict(name=scene["name"], group=scene["group"], difficulty=scene["difficulty"], seed=scene["seed"], reached=bool(reached[i]),
                            seconds=float(self.clock[i]), distance=float(now[i]), energy_j=float(self.energy[i]), broken=bool(broken[i])))
            if scene["seed"] == PRACTICE_SEED and scene["name"] not in self.learned:
                self.tries[scene["name"]].append(bool(reached[i]))
            if scene["level"] == self.level:
                self.recent.append(bool(reached[i]))
        if len(rows):
            self._reset(rows)
            self.felt = {name: np.where(done.reshape(-1, *[1] * (v.ndim - 1)), self.sensors.now[name], v) for name, v in self.felt.items()}
            fresh = self._observe()
            seen[rows] = fresh[rows]
        return np.clip(seen, -10, 10), reward.astype(np.float32), done, infos

    def places(self):
        """How far each place type of the current level has come."""
        return [dict(name=name, learned=name in self.learned, tries=len(self.tries[name]), needed=self.tries[name].maxlen,
                     rate=float(np.mean(self.tries[name])) if self.tries[name] else 0.0) for name in level_names(self.level)]

    def promote(self, needed=LEARNED_RATE, window=200):
        """Randomize newly learned types, then move up a level after `window` good attempts on the current one."""
        window = max(window, self.num_envs)
        self.recent = self.recent[-window:]
        rate = float(np.mean(self.recent)) if self.recent else 0.0
        new = {name for name, tries in self.tries.items()
               if name not in self.learned and len(tries) == tries.maxlen and np.mean(tries) >= needed}
        if new:
            # Success on the practice layout must not count toward the next level.
            self.learned, self.recent = self.learned | new, []
        # A type that is tried but not learned may stay behind, as long as the level as a whole passes.
        tried = all(place["learned"] or place["tries"] == place["needed"] for place in self.places())
        if tried and len(self.recent) == window and rate >= needed and self.level < len(LEVELS) - 1:
            self.level, self.recent = self.level + 1, []
        return rate

    def close(self):
        self.backend.close()

    def get_attr(self, attr_name, indices=None):
        return [getattr(self, attr_name, None)] * len(list(self._get_indices(indices)))

    def set_attr(self, attr_name, value, indices=None):
        setattr(self, attr_name, value)

    def env_method(self, method_name, *args, indices=None, **kwargs):
        return [getattr(self, method_name)(*args, **kwargs)]

    def env_is_wrapped(self, wrapper_class, indices=None):
        return [False] * len(list(self._get_indices(indices)))
