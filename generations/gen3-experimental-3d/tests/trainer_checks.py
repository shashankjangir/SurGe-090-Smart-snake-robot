"""Trainer checks that need PyTorch. test_physics.py runs this file in its own process."""
import importlib.util
import math
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gait import load_map


class TrainingTests(unittest.TestCase):
    def test_environment_matches_mujoco_and_finishes_episodes(self):
        import mujoco
        from physics.model import TAIL_M
        from training.goal_env import EPISODE_S, GoalEnv
        env = GoalEnv(2, device='cpu', seed=4)
        self.addCleanup(env.close)
        env.reset()
        for _ in range(30):
            env.step(env.rng.uniform(-1, 1, (2, env.action_space.shape[0])))
        data = env.backend.data[1]
        mujoco.mj_kinematics(env.backend.models[1], data)
        last = mujoco.mj_name2id(env.model, mujoco.mjtObj.mjOBJ_BODY, 'link12')
        tail = data.xpos[last] - data.xmat[last].reshape(3, 3)[:, 0] * TAIL_M
        np.testing.assert_allclose(env._chain()[1][1] + env.origin[1], tail[:2], atol=1e-9)
        env.clock[:] = EPISODE_S
        *_, done, infos = env.step(np.zeros((2, env.action_space.shape[0])))
        self.assertTrue(done.all())
        self.assertIn('terminal_observation', infos[0])
        self.assertTrue((env.clock == 0).all())

    def test_a_type_keeps_one_layout_until_it_is_learned(self):
        from training.goal_env import LEARNED_TRIES, PRACTICE_SEED, GoalEnv, level_names
        env = GoalEnv(1, device='cpu', seed=1)
        self.addCleanup(env.close)

        def layouts(name):
            return {(s['seed'], s['difficulty'], *s['goal']) for s in (env._scene()[0] for _ in range(60)) if s['name'] == name}

        self.assertEqual(len(layouts('tile')), 1)
        env.tries['tile'].extend([True] * (LEARNED_TRIES - 11) + [False] * 11)  # 78%
        env.promote()
        self.assertEqual(env.learned, set())
        env.tries['tile'].append(True)
        env.tries['tile'].extend([True] * LEARNED_TRIES)
        env.recent = [True] * 200
        env.promote()
        self.assertEqual((env.learned, env.level, env.recent), ({'tile'}, 0, []))
        random = layouts('tile')
        self.assertGreater(len(random), 5)
        self.assertNotIn(PRACTICE_SEED, {seed for seed, *_ in random})
        self.assertEqual(len(layouts('wood')), 1)
        # Good attempts alone do not unlock a level while other types are still untried.
        env.recent = [True] * 200
        env.promote()
        self.assertEqual(env.level, 0)
        env.learned = set(level_names(0))
        env.promote()
        self.assertEqual(env.level, 1)

    def test_switching_view_modes_never_changes_the_learning(self):
        import json
        import tempfile
        import types
        import torch
        from training.goal_env import EPISODE_S, GoalEnv
        from training.goal_network import CHOICES, RobotView
        from training.goal_policy import ACTIONS, OBSERVATIONS
        from training.live_view import LiveView, replace_json
        policy = types.SimpleNamespace(mlp_extractor=types.SimpleNamespace(policy_net=torch.nn.Sequential(RobotView(), torch.nn.Linear(OBSERVATIONS, 8), torch.nn.Tanh())),
                                       action_net=torch.nn.Linear(8, CHOICES + ACTIONS - 1))

        def run(switching):
            with tempfile.TemporaryDirectory() as folder:
                folder, env = Path(folder), GoalEnv(2, device='cpu', seed=4)
                view, shown = LiveView(env, folder), {}
                view.new_network(policy, 0)
                env.reset()
                for step in range(90):
                    if switching and step % 30 == 0:
                        mode = ('live', 'preview', 'live')[step // 30]
                        replace_json(folder / 'view.json', dict(mode=mode, speed=0, robot=1))
                        view.checked = view.written = 0
                    if step == 75:
                        env.clock[:] = EPISODE_S
                    *_, infos = env.step(np.full((2, ACTIONS), .3))
                    view.written = 0
                    view.after_step(infos)
                    if step == 80 and switching:
                        shown = json.loads((folder / 'live.json').read_text(encoding='utf-8'))
                view.close()
                self.assertIsNone(view.problem)
                self.assertFalse((folder / 'live.json').exists())
                state = env.backend.qpos.copy(), env.rng.bit_generator.state
                env.close()
                return state, shown

        (plain, plain_rng), _ = run(False)
        (watched, watched_rng), shown = run(True)
        np.testing.assert_array_equal(plain, watched)
        self.assertEqual(plain_rng, watched_rng)
        self.assertEqual((shown['mode'], shown['robots'], len(shown['frames'][-1]['poses'])), ('live', 2, 13))
        self.assertFalse(shown['attempts'][-2]['result']['reached'])
        self.assertIsNone(shown['attempts'][-1]['result'])

    def test_robot_sees_its_head_one_step_late_and_the_judge_sees_more(self):
        from training.goal_env import JUDGE_ONLY, GoalEnv
        from training.goal_policy import OBSERVATIONS, SENSED
        env = GoalEnv(3, device='cpu', seed=2, randomize=False)
        self.addCleanup(env.close)
        self.assertEqual(env.reset().shape, (3, OBSERVATIONS + JUDGE_ONLY))
        still = np.zeros((3, env.action_space.shape[0]))
        for _ in range(12):
            before = env.sensors.now
            seen, *_ = env.step(still)
            np.testing.assert_array_equal(env.felt['gyro'], before['gyro'])
        head, judge = seen[:, OBSERVATIONS - SENSED:OBSERVATIONS], seen[:, OBSERVATIONS:]
        np.testing.assert_allclose(head[:, 2], 1, atol=.05)                       # up is up
        self.assertTrue(((head[:, 6] > .2) & (head[:, 6] < .8)).all())            # floor ahead of the head, 2 to 8 cm
        weight = 9.81 * env.model.body_mass.sum()
        np.testing.assert_allclose(judge[:, :26].sum(1) * 10 / 2, weight, rtol=.3)
        np.testing.assert_allclose(judge[:, -4], [s['friction'] for s in env.scenes], atol=1e-6)
        noisy = GoalEnv(3, device='cpu', seed=2)
        self.addCleanup(noisy.close)
        noisy.reset()
        for _ in range(150):
            seen, *_ = noisy.step(noisy.rng.uniform(-1, 1, still.shape))
            self.assertTrue(np.isfinite(seen).all())

    def test_robot_network_ignores_what_only_the_judge_sees(self):
        import torch
        from training.goal_env import GoalEnv
        from training.goal_network import Actor, SimpleRobotPolicy
        from training.goal_policy import OBSERVATIONS
        env = GoalEnv(1, device='cpu', seed=2)
        self.addCleanup(env.close)
        policy = SimpleRobotPolicy(env.observation_space, env.action_space, lambda _: 3e-4, net_arch=[256, 128])
        seen = torch.as_tensor(env.reset())
        changed = seen.clone()
        changed[:, OBSERVATIONS:] += 1
        with torch.no_grad():
            self.assertTrue(torch.equal(policy.get_distribution(seen).mode(), policy.get_distribution(changed).mode()))
            self.assertFalse(torch.equal(policy.predict_values(seen), policy.predict_values(changed)))
            alone = Actor(policy)  # as the live view and the exported brain use it
            self.assertTrue(torch.allclose(alone(seen), alone(seen[:, :OBSERVATIONS])))
            self.assertTrue(torch.allclose(alone(seen), policy.get_distribution(seen).mode().clamp(torch.tensor(env.action_space.low), torch.tensor(env.action_space.high))))

    def test_a_gait_choice_counts_only_when_it_is_listened_to(self):
        import torch
        from training.goal_env import GoalEnv
        from training.goal_network import CHOICES, SimpleRobotPolicy
        from training.goal_policy import DECIDE_S, READY
        from physics.servo import CONTROL_S
        env = GoalEnv(1, device='cpu', seed=2, randomize=False)
        self.addCleanup(env.close)
        prior = [0.] * CHOICES
        prior[5] = 30.
        policy = SimpleRobotPolicy(env.observation_space, env.action_space, lambda _: 3e-4, net_arch=[256, 128], gait_prior=prior)
        seen = env.reset()
        self.assertEqual(seen[0, READY], 1)
        with torch.no_grad():
            chosen, _, chance = policy(torch.as_tensor(seen))
            self.assertEqual(int(chosen[0, 0]), 5)
            other = chosen.clone()
            other[0, 0] = 6
            self.assertLess(policy.evaluate_actions(torch.as_tensor(seen), other)[1], chance - 5)
            action = np.zeros((1, env.action_space.shape[0]))
            action[0, 0] = 5
            for step in range(1, 1 + round(DECIDE_S / CONTROL_S)):
                seen, *_ = env.step(action)
                self.assertEqual(env.controller.player.gait[0], 5)
                action[0, 0] = 7  # ignored until the next choice
                self.assertEqual(seen[0, READY], step == round(DECIDE_S / CONTROL_S))
                if step == 3:
                    waiting = torch.as_tensor(seen)
                    self.assertTrue(torch.equal(policy.evaluate_actions(waiting, other)[1], policy.evaluate_actions(waiting, chosen)[1]))
            env.step(action)
        self.assertEqual(env.controller.player.gait[0], 7)

    def test_short_training_saves_a_brain_that_the_dashboard_can_run(self):
        import json
        import tempfile
        from unittest import mock
        from training import gait_bank, goal_policy, train_policy
        table = gait_bank.hand_made()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with mock.patch.object(train_policy, 'RUNS_DIR', folder / 'runs'), mock.patch.object(train_policy, 'POLICY_DIR', folder), \
                    mock.patch.object(train_policy, 'snapshot', lambda: table), \
                    mock.patch.object(train_policy, 'GoalPolicy', lambda name: goal_policy.GoalPolicy(name, folder)), \
                    mock.patch.object(sys, 'argv', ['x', '--steps', '600', '--robots', '2', '--device', 'cpu', '--name', 'short', '--no-benchmark']):
                train_policy.main()
                self.assertTrue(goal_policy.list_policies(folder)[0]['usable'])
                self.assertEqual(json.loads((folder / 'short' / 'gaits.json').read_text(encoding='utf-8')), json.loads(json.dumps(table)))
                sys.argv = ['x', '--resume', '--steps', '1200', '--robots', '2', '--device', 'cpu', '--no-benchmark']
                train_policy.main()

    def test_training_refuses_to_start_without_a_calibration(self):
        import tempfile
        from training.gait_bank import snapshot
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, 'Calibrate'):
            snapshot(Path(folder) / 'best_gaits.json')

    def test_benchmark_seeds_are_never_trained_on(self):
        from training.goal_env import BENCHMARK_SEED, GoalEnv, benchmark
        self.assertTrue(all(scene['seed'] >= BENCHMARK_SEED for scene in benchmark(['tile'])))
        env = GoalEnv(1, device='cpu', seed=1, level=5)
        self.addCleanup(env.close)
        self.assertTrue(all(env._scene()[0]['seed'] < BENCHMARK_SEED for _ in range(40)))

    @unittest.skipUnless(importlib.util.find_spec('mujoco_warp'), 'MuJoCo Warp is not installed')
    def test_gpu_backend_matches_mujoco(self):
        from physics.model import build_model
        from physics.scenes import HEAD_X, make_scene
        from training.backends import CpuBackend, WarpBackend, nvidia_available
        model = build_model(load_map())
        scenes = [make_scene(name, .9, 3) for name in ('gap', 'pipe', 'ramp_across', 'boxes')]
        qpos = np.zeros((4, model.nq))
        for row, scene in zip(qpos, scenes):
            row[:7] = [HEAD_X, 0, .0315 + scene['spawn_z'], 1, 0, 0, 0]
        both = [CpuBackend(model, 4), WarpBackend(model, 4, None if nvidia_available() else 'cpu')]
        order = np.arange(12) // 2
        for backend in both:
            backend.reset(np.arange(4), scenes, qpos, np.ones(4), np.ones(4))
            for step in range(80):
                phase = 2 * math.pi * .44 * step * .01
                wave = np.where(np.arange(12) % 2 == 0, .12 * np.cos(phase - order * .86), .8 * np.sin(phase - order * .86))
                backend.step(np.tile(wave * min(1, step / 60), (4, 1)))
        np.testing.assert_allclose(both[0].qpos, both[1].qpos, atol=.01)
        # The belly pads carry the same load on both.
        np.testing.assert_allclose(both[0].touch.sum(1), both[1].touch.sum(1), rtol=.25, atol=3)
        self.assertGreater(both[1].touch.sum(), 50)
        np.testing.assert_allclose(both[0].push(), both[1].push(), rtol=.5, atol=6)


if __name__ == '__main__':
    unittest.main()
