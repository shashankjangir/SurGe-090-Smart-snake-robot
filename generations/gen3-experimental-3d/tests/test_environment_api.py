import json
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('environment_web', ROOT / 'backend/web_dashboard/web_app.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)


@unittest.skipUnless(importlib.util.find_spec('mujoco'), 'MuJoCo is not installed')
class EnvironmentApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.map = Path(folder.name) / 'joint_map.json'
        shutil.copy(ROOT / 'joint_map.json', self.map)
        self.app = web.create_app()
        self.app.config['GEN3'].map_path = self.map
        self.addCleanup(self.app.config['GEN3'].close)
        self.client = self.app.test_client()

    def status(self):
        return self.client.get('/api/gen3/status').get_json()

    def wait(self, check, seconds=12):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            state = self.status()
            if check(state):
                return state
            time.sleep(.05)
        self.fail(f"Timed out in state {state['simulation_state']}: {state['status']}")

    def connect(self, **settings):
        response = self.client.post('/api/gen3/simulation/connect', json=dict(engine='mujoco', **settings))
        self.assertEqual(response.status_code, 202, response.get_json())
        self.addCleanup(self.client.post, '/api/gen3/simulation/disconnect', json={})
        return self.wait(lambda s: s['simulation_state'] in ('connected', 'error'))

    def start(self, **extra):
        return self.client.post('/api/gen3/start', json=dict(request_id='t1',
            mode='gait', execution='simulation', yaw=30, pitch=7, frequency=.4, lag=60, offset=90, bias=0, duration=2, ramp=1, speed=3000,
            simulation_tracking=dict(tracking_error=796, tracking_timeout=2, verified=True), **extra))

    def test_lists_environments(self):
        info = self.client.get('/api/gen3/environments').get_json()
        self.assertTrue(info['mujoco'])
        self.assertGreater(len(info['environments']), 25)

    def test_connect_change_environment_and_run_a_gait(self):
        state = self.connect(environment='pegs', difficulty=.5, seed=2)
        self.assertEqual((state['simulation_state'], state['simulation_engine']), ('connected', 'mujoco'))
        self.assertEqual(state['simulation_scene']['name'], 'pegs')
        response = self.client.post('/api/gen3/simulation/environment', json=dict(environment='bumps', difficulty=.4, seed=1))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()['scene']['heights']['values']), response.get_json()['scene']['heights']['cells'] ** 2)
        self.assertEqual(self.start().status_code, 202)
        self.assertEqual(self.client.post('/api/gen3/simulation/environment', json=dict(environment='tile')).status_code, 409)
        final = self.wait(lambda s: not s['busy'])
        self.assertIn('Completed', final['status'])

    def test_bad_choices_are_refused(self):
        for body in (dict(engine='other'), dict(engine='pybullet'), dict(engine='mujoco', environment='nowhere'), dict(engine='mujoco', difficulty=3)):
            self.assertEqual(self.client.post('/api/gen3/simulation/connect', json=body).status_code, 400, body)

    def test_learned_policies_stay_in_simulation(self):
        data = dict(request_id='t2', mode='gait', execution='hardware', port='COM1', goal_policy='any', duration=2, ramp=1)
        response = self.client.post('/api/gen3/start', json=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn('MuJoCo simulation', response.get_json()['error'])

    def test_brain_training_waits_for_the_calibration(self):
        response = self.client.post('/api/gen3/ml/policy/train', json=dict(steps=20000))
        self.assertEqual(response.status_code, 409)
        self.assertIn('Calibrate the gaits', response.get_json()['error'])
        calibration = self.client.get('/api/gen3/ml/policies').get_json()['calibration']
        self.assertEqual((calibration['missing'], calibration['total']), (43, 43))
        self.assertFalse(self.app.config['ML_JOB']['running'])

    def test_a_brain_plays_gaits_in_the_simulation_and_says_which(self):
        import json
        import onnx
        from onnx import TensorProto, helper, numpy_helper
        from physics.params import body_id
        from training.gait_bank import GAITS, hand_made
        from training.goal_policy import ACTIONS, OBSERVATIONS, VERSION
        folder = self.map.parent / 'training' / 'policies' / 'fake'
        folder.mkdir(parents=True)
        action = np.zeros((1, ACTIONS), np.float32)
        action[0, 0] = GAITS.index('sidewinding_left')
        graph = helper.make_graph([helper.make_node('Identity', ['fixed'], ['action'])], 'g',
                                  [helper.make_tensor_value_info('obs', TensorProto.FLOAT, ['n', OBSERVATIONS])],
                                  [helper.make_tensor_value_info('action', TensorProto.FLOAT, [1, ACTIONS])],
                                  [numpy_helper.from_array(action, 'fixed')])
        onnx.save(helper.make_model(graph, opset_imports=[helper.make_opsetid('', 17)], ir_version=8), folder / 'policy.onnx')
        (folder / 'gaits.json').write_text(json.dumps(hand_made()), encoding='utf-8')
        (folder / 'policy.json').write_text(json.dumps(dict(version=VERSION, model_id=body_id(), steps=1, level=0, levels=6)), encoding='utf-8')
        self.connect()
        self.assertEqual(self.start(goal_policy='fake').status_code, 202)
        seen = self.wait(lambda s: s.get('brain'))
        self.assertEqual(seen['brain'], dict(gait='sidewinding_left', floor='normal'))
        self.assertIn('Completed', self.wait(lambda s: not s['busy'])['status'])

    def test_training_request_is_checked(self):
        for body in (dict(steps=5), dict(steps='many'), dict(steps=20000, name='../escape'), dict(evaluate='../escape')):
            self.assertEqual(self.client.post('/api/gen3/ml/policy/train', json=body).status_code, 400, body)
        self.assertFalse(self.app.config['ML_JOB']['running'])

    def test_training_view_is_saved_and_checked(self):
        url = '/api/gen3/ml/policy/view'
        self.assertEqual(self.client.get(url).get_json(), dict(live=None, view=dict(mode='fast', speed=1, robot=0, place=None, difficulty=.3)))
        self.assertEqual(self.client.post(url, json=dict(mode='live', speed=4)).status_code, 200)
        self.client.post(url, json=dict(robot=2))
        self.assertEqual(self.client.get(url).get_json()['view'], dict(mode='live', speed=4, robot=2, place=None, difficulty=.3))
        for body in (dict(mode='other'), dict(speed=3), dict(speed=True), dict(robot=-1), dict(place='nowhere'), dict(difficulty=2), dict(extra=1), [1]):
            self.assertEqual(self.client.post(url, json=body).status_code, 400, body)
        folder = self.map.parent / 'training' / 'policy_runs'
        frames = [dict(t=1.0), dict(t=2.0)]
        for age, expected in ((0, [dict(t=2.0)]), (60, None)):
            (folder / 'live.json').write_text(json.dumps(dict(time=time.time() - age, frames=frames)), encoding='utf-8')
            live = self.client.get(url + '?after=1').get_json()['live']
            self.assertEqual(live and live['frames'], expected)
        scene = self.client.get('/api/gen3/ml/policy/scene?name=pegs&difficulty=0.25&seed=7').get_json()['scene']
        self.assertEqual((scene['name'], scene['seed']), ('pegs', 7))
        for query in ('', '?name=pegs', '?name=nowhere&difficulty=0.2&seed=1'):
            self.assertEqual(self.client.get('/api/gen3/ml/policy/scene' + query).status_code, 400, query)


if __name__ == '__main__':
    unittest.main()
