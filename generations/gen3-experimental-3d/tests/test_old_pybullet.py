"""The old PyBullet simulation runs, stops, and stays apart from everything else."""
import importlib.util
from pathlib import Path
import re
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'backend/web_dashboard'
spec = importlib.util.spec_from_file_location('old_pybullet_web', WEB / 'web_app.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)
SETTINGS = dict(yaw=40, pitch=25, frequency=.5, lag=90, offset=90, friction=.8, duration=5)


class OldPybulletTests(unittest.TestCase):
    def setUp(self):
        self.app = web.create_app()
        self.addCleanup(self.app.config['GEN3'].close)
        self.addCleanup(self.app.config['OLD_PYBULLET'].close)
        self.client = self.app.test_client()

    def state(self):
        return self.client.get('/api/old/pybullet').get_json()

    def post(self, path, body):
        return self.client.post('/api/old/pybullet/' + path, json=body)

    def wait(self, check, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            state = self.state()
            if check(state):
                return state
            time.sleep(.05)
        self.fail(f'Timed out: {state}')

    def test_bad_settings_are_refused(self):
        for bad in ({}, dict(SETTINGS, yaw=91), dict(SETTINGS, duration=9999), dict(SETTINGS, friction='high')):
            self.assertEqual(self.post('start', bad).status_code, 400, bad)
        self.assertFalse(self.state()['running'])

    @unittest.skipUnless(importlib.util.find_spec('pybullet'), 'PyBullet is not installed')
    def test_run_and_stop_leave_the_main_simulation_and_records_alone(self):
        gen3 = self.app.config['GEN3']
        joint_map = gen3.map_path.read_bytes()
        before, runs = gen3.snapshot(), len(gen3.list_runs())
        self.assertEqual(self.post('start', SETTINGS).status_code, 202)
        self.assertEqual(self.post('start', SETTINGS).status_code, 409)
        moving = self.wait(lambda s: s['elapsed'] > 1.5 or s['error'])
        self.assertIsNone(moving['error'])
        self.assertEqual(len(moving['poses']), 13)
        during = gen3.snapshot()
        for key in ('busy', 'simulation_state', 'simulation_links', 'telemetry', 'run_id'):
            self.assertEqual(during.get(key), before.get(key), key)
        self.assertEqual(self.post('stop', {}).status_code, 200)
        done = self.wait(lambda s: not s['running'])
        self.assertIsNone(done['error'])
        self.assertLess(done['elapsed'], 5)
        self.assertEqual(len(gen3.list_runs()), runs)
        self.assertEqual(gen3.map_path.read_bytes(), joint_map)

    def test_code_has_no_links_to_the_rest(self):
        for name in ('old_pybullet.py', 'static/data/old-pybullet.js', 'static/pages/old-pybullet.js'):
            code = (WEB / name).read_text(encoding='utf-8')
            for word in ('surge_control', 'load_map', '/api/gen3', 'SurgeSimulation', 'latestGen3State', 'open('):
                self.assertNotIn(word, code, name)
        for path in (*(ROOT / 'backend/surge_control').glob('*.py'), WEB / 'static/pages/gen3-sim.js', WEB / 'static/pages/gen3-environments.js'):
            self.assertIsNone(re.search(r'import pybullet|from simulation import|old_pybullet\.(?!py)|/api/old/', path.read_text(encoding='utf-8')), path.name)


if __name__ == '__main__':
    unittest.main()
