import importlib.util
import math
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gait import COUNTS_PER_RADIAN, load_map
from physics.servo import ServoBank
from training.system_id import trace_lag

HAS_MUJOCO = importlib.util.find_spec('mujoco') is not None
HAS_TRAINER = HAS_MUJOCO and importlib.util.find_spec('stable_baselines3') is not None


class ServoTests(unittest.TestCase):
    def test_commands_arrive_after_the_delay_and_within_the_speed_limit(self):
        bank = ServoBank(1, 1, delay_s=0.10, speed_rad_s=2.0, deadband_rad=0.0)
        history = []
        for period in range(6):
            bank.command(1.0)
            history += [float(bank.tick(i, np.zeros((1, 1)))[0, 0]) for i in range(5)]
        moving = next(i for i, v in enumerate(history) if v > 0)
        self.assertAlmostEqual(moving * 0.01, 0.10, delta=0.011)
        self.assertLessEqual(np.diff(history).max(), 2.0 * 0.01 + 1e-9)

    def test_measured_lag_is_recovered(self):
        t = np.arange(0, 10, 0.05)
        self.assertAlmostEqual(trace_lag(t, 500 * np.sin(2 * t), 500 * np.sin(2 * (t - 0.16))), 0.16, delta=0.02)
        self.assertIsNone(trace_lag(t, np.zeros_like(t), np.zeros_like(t)))


@unittest.skipUnless(HAS_MUJOCO, 'MuJoCo is not installed')
class PhysicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from physics.mujoco_sim import MujocoSimulation
        cls.config = load_map()
        cls.sim = MujocoSimulation(cls.config)
        cls.sim.connect()

    def use(self, name, difficulty=.5, seed=3):
        from physics.scenes import make_scene
        self.sim.scene = make_scene(name, difficulty, seed)
        self.sim.reset()
        return self.sim.scene

    def test_joints_can_use_their_full_travel(self):
        # MuJoCo reads angles as degrees unless told otherwise, which once locked every joint.
        limits = np.degrees(self.sim.model.jnt_range[1:])
        self.assertTrue((limits[:, 1] > 90).all() and (limits[:, 0] < -90).all())

    def test_same_seed_gives_the_same_scene(self):
        from physics.scenes import SCENES, make_scene
        for name in SCENES:
            self.assertEqual(make_scene(name, .7, 5), make_scene(name, .7, 5))
        self.assertNotEqual(make_scene('pegs', .7, 5), make_scene('pegs', .7, 6))
        for bad in (('nowhere', .5, 0), ('tile', 2, 0), ('tile', .5, -1)):
            with self.assertRaises(ValueError):
                make_scene(*bad)

    def test_robot_starts_clear_and_settles_in_every_environment(self):
        from physics.scenes import SCENES
        for name in SCENES:
            for difficulty in (0., 1.):
                for seed in (0, 1):
                    with self.subTest(name=name, difficulty=difficulty, seed=seed):
                        scene = self.use(name, difficulty, seed)
                        depth = min([c.dist for c in self.sim.data.contact], default=0)
                        self.assertGreater(depth, -0.002)
                        self.sim.step(.4)
                        heights = [p[2] - scene['spawn_z'] for p in self.sim.link_positions()]
                        self.assertGreater(min(heights), .02)
                        self.assertLess(max(heights), .06)

    def test_robot_never_passes_through_a_wall(self):
        # It may climb over: the servos are strong enough to wedge the body up between two walls.
        self.use('corridor', 1.)
        params = dict(yaw=54, pitch=7, lag=49, frequency=.46)
        self.sim.start()
        for step in range(120):
            phase, targets = 2 * math.pi * params['frequency'] * step * .05, {}
            for k, joint in enumerate(self.config['joints']):
                wave = phase - k // 2 * math.radians(params['lag'])
                angle = math.radians(params['yaw']) * math.sin(wave) if joint['axis'] == 'yaw' else math.radians(params['pitch']) * math.cos(wave)
                targets[joint['id']] = round(joint['zero'] + joint['sign'] * angle * COUNTS_PER_RADIAN)
            self.sim.write_positions(targets, 3000)
            self.sim.step(.05)
            for wall in self.sim.scene['boxes']:
                for point in self.sim.link_positions():
                    inside = all(abs(p - c) < h for p, c, h in zip(point, wall['pos'], wall['half']))
                    self.assertFalse(inside, (step, point))
        self.assertTrue(self.sim.data.ncon)


@unittest.skipUnless(HAS_TRAINER, 'Training packages are not installed')
class PushTests(unittest.TestCase):
    def test_pushing_a_wall_is_felt_and_the_floor_is_not(self):
        from physics.model import build_model
        from physics.scenes import HEAD_X, box, make_scene
        from training.backends import CpuBackend
        model = build_model(load_map())
        free = make_scene('tile', 0, 0)
        blocked = dict(free, boxes=[box(0, side * .055, .05, 2, .04, .1, kind='wall') for side in (-1, 1)])
        backend = CpuBackend(model, 2)
        self.addCleanup(backend.close)
        qpos = np.zeros((2, model.nq))
        qpos[:, :7] = [HEAD_X, 0, .035, 1, 0, 0, 0]
        backend.reset([0, 1], [free, blocked], qpos, np.ones(2), np.ones(2))
        bend = np.where(np.arange(12) % 2, .5 * (-1.) ** (np.arange(12) // 2), 0)
        for step in range(100):
            backend.step(np.tile(bend * min(1, step / 50), (2, 1)))
        self.assertEqual(backend.push()[0], 0)
        self.assertGreater(backend.push()[1], 5)


class TrainingTests(unittest.TestCase):
    def test_trainer_environment(self):
        # PyTorch and NumPy's MKL load clashing OpenMP libraries on Windows, so the trainer runs alone.
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('trainer_checks.py'))],
                                capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])


if __name__ == '__main__':
    unittest.main()
