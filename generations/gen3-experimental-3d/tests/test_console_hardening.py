"""Regression checks for the independent console review; no physical transport."""
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'generations/gen3-experimental-3d/backend'))
DASHBOARD_DIR = ROOT / 'generations/gen3-experimental-3d/backend/web_dashboard'
from surge_control.gen3 import Gen3Control, GaitMotionGenerator, runner, DEFAULT_PRESETS
from training import snake_caterpillar


class ConsoleHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'joint_map.json'
        self.config = dict(runner.load_map(), calibrated=True)  # hardware paths need a confirmed map
        self.path.write_text(json.dumps(self.config))
        spec = importlib.util.spec_from_file_location('hardened_web', DASHBOARD_DIR / 'web_app.py')
        web = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(web)
        self.app = web.create_app()
        self.control = self.app.config['GEN3']
        self.control.map_path = self.path
        self.control.hardware_factory = lambda **kw: self.fail('Physical transport requested')
        self.addCleanup(self.control.close)
        self.client = self.app.test_client()

    def generator(self):
        p = dict(yaw=math.radians(5), pitch=0, bias=0, frequency=.1, lag=0, offset=0, speed=100)
        gen = GaitMotionGenerator(self.config, p, 30, 2)
        for i in range(401):
            gen.evaluate(i / 100)
        return gen

    def test_local_mutating_endpoints_accessible_without_login(self):
        for endpoint in ('start', 'apply', 'map', 'presets', 'firmware/build', 'diagnostics', 'center'):
            res = self.client.post('/api/gen3/' + endpoint, json={})
            self.assertNotEqual(res.status_code, 403)

    def test_public_stop_works(self):
        res1 = self.client.post('/api/gen3/stop', json={})
        self.assertEqual(res1.status_code, 200)
        self.assertTrue(res1.get_json()['success'])
        self.control.cancel.clear()
        response = self.client.post('/api/gen3/stop', json={}, headers={'Origin': 'https://untrusted.example'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.control.cancel.is_set())

    def test_stop_signals_before_waiting_for_control_lock(self):
        finished = threading.Event()
        def request_stop():
            with self.app.test_client() as client:
                client.post('/api/gen3/stop', json={})
            finished.set()
        with self.control.lock:
            thread = threading.Thread(target=request_stop)
            thread.start()
            self.assertTrue(self.control.cancel.wait(1))
            self.assertFalse(finished.is_set())
        thread.join(1)
        self.assertTrue(finished.is_set())

    def test_malformed_objects_rejected(self):
        for route in ('/api/gen3/start', '/api/gen3/controller', '/api/gen3/map'):
            self.assertEqual(self.client.post(route, json=[1]).status_code, 400)

    def test_authorized_commissioning_routes_dispatch_without_physical_transport(self):
        for mode in ('read', 'align', 'jog', 'gait', 'center'):
            route = '/api/gen3/center' if mode == 'center' else '/api/gen3/start'
            payload = dict(mode=mode, execution='hardware', port='FAKE', request_id='audit-' + mode)
            with patch.object(self.control, 'start', return_value='offline-run') as start:
                self.assertEqual(self.client.post(route, json=payload).status_code, 202)
                start.assert_called_once_with(payload)
        for route, method, payload, result in (
            ('diagnostics', 'read_diagnostics', {'port': 'FAKE'}, {'servos': {}}),
            ('simulation/connect', 'connect_simulation', {}, None),
            ('simulation/disconnect', 'disconnect_simulation', {}, None),
        ):
            with patch.object(self.control, method, return_value=result) as handler:
                self.assertIn(self.client.post('/api/gen3/' + route, json=payload).status_code, (200, 202))
                handler.assert_called_once()
        with patch.object(self.control.firmware, 'build') as build:
            self.assertEqual(self.client.post('/api/gen3/firmware/build', json={'env': 'receiver_gen2_1'}).status_code, 200)
            build.assert_called_once_with('receiver_gen2_1')

    def test_malformed_payload_and_commissioning_speed_rejected(self):
        self.assertEqual(self.client.post('/api/gen3/start', json=[1]).status_code, 400)
        self.assertEqual(self.client.post('/api/gen3/start', json=dict(
            mode='align', execution='hardware', port='FAKE', speed=1500,
            request_id='commission')).status_code, 400)
        self.assertFalse(self.control.state['busy'])
        with self.assertRaises(ValueError):
            self.generator().request_update('bad', 1, None, 4)

    def test_apply_requires_explicit_revision(self):
        self.control.active_run_id = 'web-test'
        response = self.client.post('/api/gen3/apply', json=dict(
            run_id='web-test', request_id='apply', settings={}))
        self.assertEqual(response.status_code, 400)

    def test_dashboard_assets_are_utf8(self):
        dashboard = DASHBOARD_DIR
        for name in ('static/pages/gen3.js', 'static/gen3.css', 'templates/pages/gen3.html'):
            (dashboard / name).read_text(encoding='utf-8')
        self.assertEqual(self.client.get('/gen3').status_code, 200)

    def test_default_presets_validate_and_numeric_strings_rejected(self):
        for preset in self.control.get_presets():
            saved = {k: v for k, v in preset.items() if k != 'simulation_only'}
            with self.subTest(preset=preset['name']):
                if preset.get('simulation_only'):
                    with self.assertRaisesRegex(ValueError, 'speed'):
                        self.control.save_preset(saved)
                else:
                    self.control.save_preset(saved)
        preset = dict(DEFAULT_PRESETS[0], yaw='0')
        with self.assertRaises(ValueError):
            self.control.save_preset(preset)

    def test_damaged_preset_file_is_never_overwritten(self):
        endpoint = '/api/gen3/presets'
        defaults = self.client.get(endpoint).get_json()['presets']
        self.assertEqual([{k: v for k, v in p.items() if k != 'simulation_only'} for p in defaults], DEFAULT_PRESETS)
        path = self.path.parent / 'runs' / 'presets.json'
        path.parent.mkdir()
        for damaged in (b'{broken', b'\xff', b'{}', b'[{}]'):
            with self.subTest(damaged=damaged):
                path.write_bytes(damaged)
                self.assertEqual(self.client.get(endpoint).status_code, 409)
                self.assertEqual(self.client.post(endpoint, json=DEFAULT_PRESETS[0]).status_code, 409)
                self.assertEqual(self.client.delete(endpoint + '/missing').status_code, 409)
                self.assertEqual(path.read_bytes(), damaged)
        path.write_bytes(b'[]')
        self.assertEqual(self.client.get(endpoint).get_json()['presets'], [])

    def test_dashboard_gait_limit_matches_start_and_live_apply(self):
        from gait import GAIT_ANGLE_LIMIT_DEG

        self.assertEqual(GAIT_ANGLE_LIMIT_DEG, 120)
        from gait import load_map, validate_gait, validate_pose
        validate_gait(load_map(), math.radians(120), 0, 0, .2, 1, 0, 10, 2)
        self.assertEqual(validate_pose(load_map(), {"2": -120})[2], 683)
        html = self.client.get('/gen3').get_data(as_text=True)
        for field in ('yaw', 'pitch', 'bias', 'sim-param-yaw-amp', 'sim-param-pitch-amp',
                      'runs-sim-yaw', 'runs-sim-pitch'):
            self.assertRegex(html, rf'id="{field}"[^>]*max="{GAIT_ANGLE_LIMIT_DEG}"')
        rejected = self.client.post('/api/gen3/start', json={
            'mode': 'gait', 'execution': 'preview', 'yaw': GAIT_ANGLE_LIMIT_DEG + 1,
            'request_id': 'gait-angle-limit',
        })
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(f'0..{GAIT_ANGLE_LIMIT_DEG}', rejected.get_json()['error'])
        with self.assertRaisesRegex(ValueError, rf'0\.\.{GAIT_ANGLE_LIMIT_DEG}'):
            self.generator().request_update('gait-angle', 1, {'yaw': GAIT_ANGLE_LIMIT_DEG + 1}, 4)

    def test_preset_save_rejects_stale_snapshot_without_overwriting(self):
        before = self.path.read_bytes()
        preset = dict(DEFAULT_PRESETS[0], name='test draft')
        create = self.client.post('/api/gen3/presets', json={'preset': preset, 'expected': None})
        self.assertEqual(create.status_code, 200)
        changed = dict(preset, description='Edited draft')
        stale = self.client.post('/api/gen3/presets', json={'preset': changed, 'expected': None})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(next(p for p in self.control.get_presets() if p['name'] == preset['name']), preset)
        replace = self.client.post('/api/gen3/presets', json={'preset': changed, 'expected': preset})
        self.assertEqual(replace.status_code, 200)
        self.assertEqual(next(p for p in self.control.get_presets() if p['name'] == preset['name']), changed)
        self.assertEqual(self.path.read_bytes(), before)

    def test_simulation_connection_lifecycle_and_stale_map(self):
        import types
        class Sim:
            instances = []
            def __init__(self, *args): self.closed = False; self.instances.append(self)
            def connect(self): return True, 'ready'
            def link_poses(self): return []
            def link_positions(self): return []
            def head_pose(self): return {}
            def disconnect(self): self.closed = True
        with patch.dict(sys.modules, {'physics.mujoco_sim': types.SimpleNamespace(MujocoSimulation=Sim)}):
            self.assertEqual(self.client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
            self.control.simulation_thread.join(1)
            self.assertEqual(self.control.snapshot()['simulation_state'], 'connected')
            self.path.write_text(self.path.read_text() + ' ')
            response = self.client.post('/api/gen3/start', json={'request_id':'stale', 'mode':'gait', 'execution':'simulation', 'simulation_tracking': {'tracking_error': 100, 'tracking_timeout': .5, 'verified': True}})
            self.assertEqual(response.status_code, 409)
            self.assertIn('joint map changed', response.get_json()['error'])
            self.assertEqual(self.client.post('/api/gen3/simulation/disconnect', json={}).status_code, 200)
            self.assertTrue(Sim.instances[0].closed)
            self.assertEqual(self.control.snapshot()['simulation_state'], 'disconnected')

    def test_simulation_connection_failure_is_reported_without_hardware(self):
        import types
        class Sim:
            instances = []
            def __init__(self, *args): self.closed = False; self.instances.append(self)
            def connect(self): raise RuntimeError('mock connection failed')
            def disconnect(self): self.closed = True
        with patch.dict(sys.modules, {'physics.mujoco_sim': types.SimpleNamespace(MujocoSimulation=Sim)}):
            self.assertEqual(self.client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
            self.control.simulation_thread.join(1)
            state = self.control.snapshot()
            self.assertEqual(state['simulation_state'], 'error')
            self.assertIn('mock connection failed', state['simulation_error'])
            self.assertTrue(Sim.instances[0].closed)

    def test_missing_mujoco_reports_recovery_step(self):
        import types
        class Sim:
            def __init__(self, *args): pass
            def connect(self): raise ModuleNotFoundError("No module named 'mujoco'")
            def disconnect(self): pass
        with patch.dict(sys.modules, {'physics.mujoco_sim': types.SimpleNamespace(MujocoSimulation=Sim)}):
            self.assertEqual(self.client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
            self.control.simulation_thread.join(1)
        state = self.control.snapshot()
        self.assertEqual(state['simulation_state'], 'error')
        self.assertNotIn('No module named', state['simulation_error'])
        self.assertIn('pip install mujoco', state['simulation_error'])
        self.assertIsInstance(state['simulation_available'], bool)

    def test_stop_during_simulation_connection_closes_engine(self):
        import types
        entered, release = threading.Event(), threading.Event()
        class Sim:
            instances = []
            def __init__(self, *args): self.closed = False; self.instances.append(self)
            def connect(self): entered.set(); release.wait(1); return True, 'ready'
            def disconnect(self): self.closed = True
        with patch.dict(sys.modules, {'physics.mujoco_sim': types.SimpleNamespace(MujocoSimulation=Sim)}):
            self.assertEqual(self.client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.client.post('/api/gen3/stop', json={}).status_code, 200)
            release.set()
            self.control.simulation_thread.join(1)
            self.assertTrue(Sim.instances[0].closed)
            self.assertEqual(self.control.snapshot()['simulation_state'], 'disconnected')

    @unittest.skipUnless(importlib.util.find_spec('mujoco'), 'MuJoCo unavailable')
    def test_headless_simulation_start_stop_and_cleanup(self):
        before = self.path.read_bytes()
        self.assertEqual(self.client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
        self.control.simulation_thread.join(5)
        self.assertEqual(self.control.snapshot()['simulation_state'], 'connected')
        body = dict(request_id='simulation-test', mode='gait', execution='simulation', yaw=1, pitch=0, duration=4,
                    simulation_tracking={'tracking_error': 33, 'tracking_timeout': 1.2, 'verified': True})
        self.assertEqual(self.client.post('/api/gen3/start', json=body).status_code, 202)
        self.assertEqual(self.client.post('/api/gen3/stop', json={}).status_code, 200)
        self.control.thread.join(5)
        self.assertFalse(self.control.state['busy'])
        self.assertEqual(self.control.state['simulation_state'], 'connected')
        manifest = json.loads((self.path.parent / 'runs' / (self.control.active_run_id + '.json')).read_text())
        self.assertEqual(manifest['simulation_tracking'], {'tracking_error': 33, 'tracking_timeout': 1.2})
        self.assertEqual(self.client.post('/api/gen3/start', json=dict(body, request_id='simulation-disconnect')).status_code, 202)
        self.assertEqual(self.client.post('/api/gen3/simulation/disconnect', json={}).status_code, 200)
        self.control.thread.join(5)
        self.assertEqual(self.control.snapshot()['simulation_state'], 'disconnected', self.control.snapshot())
        self.assertIsNone(self.control.simulation)
        self.assertEqual(self.path.read_bytes(), before)

    def test_simulation_tracking_is_request_scoped_and_validated(self):
        before = self.path.read_bytes()
        self.control.simulation = type('FakeSimulation', (), {'disconnect': lambda self: None})()
        self.control.simulation_revision = self.control.get_map_revision()
        self.control.state['simulation_state'] = 'connected'
        data = dict(mode='gait', execution='simulation', yaw=1, pitch=0, duration=4,
                    simulation_tracking={'tracking_error': 33, 'tracking_timeout': 1.2, 'verified': True})
        with self.assertRaisesRegex(ValueError, 'Verify simulation tracking'):
            self.control.start({k: v for k, v in data.items() if k != 'simulation_tracking'})
        captured = []
        with patch.object(self.control, '_run', side_effect=lambda *args: captured.append(args)):
            self.control.start(data)
            self.control.thread.join(1)
        self.assertEqual(captured[0][3]['tracking_error'], 33)
        self.assertEqual(captured[0][3]['tracking_timeout'], 1.2)
        self.assertEqual(self.path.read_bytes(), before)
        for error, timeout in ((1, .1), (796, 2)):
            self.control.state['busy'] = False
            self.control.state['simulation_state'] = 'connected'
            with patch.object(self.control, '_run', side_effect=lambda *args: captured.append(args)):
                self.control.start(dict(data, simulation_tracking={'tracking_error': error, 'tracking_timeout': timeout, 'verified': True}))
                self.control.thread.join(1)
            self.assertEqual((captured[-1][3]['tracking_error'], captured[-1][3]['tracking_timeout']), (error, timeout))
        self.control.state['busy'] = False
        self.control.state['simulation_state'] = 'connected'
        for tracking in ({'tracking_error': 0, 'tracking_timeout': .5, 'verified': True},
                         {'tracking_error': 33, 'tracking_timeout': 3, 'verified': True},
                         {'tracking_error': 33, 'tracking_timeout': .5, 'verified': False},
                         {'tracking_error': float('nan'), 'tracking_timeout': .5, 'verified': True}):
            with self.assertRaises(ValueError):
                self.control.start(dict(data, simulation_tracking=tracking))
        with self.assertRaises(ValueError):
            self.control.start(dict(data, execution='hardware', port='MOCK'))
        self.assertEqual(self.path.read_bytes(), before)

    def test_initial_applied_settings_use_numeric_degrees_and_defaults(self):
        self.control.start(dict(mode='gait', execution='preview', yaw=1, pitch=0, duration=4))
        self.control.thread.join(1)
        settings = self.control.state['active_settings']
        self.assertEqual(settings['yaw'], 1)
        self.assertEqual(settings['lag'], 90)
        self.assertEqual(settings['speed'], 500)
        self.assertEqual(settings['pitch_freq_ratio'], 1)

    def test_trained_caterpillar_publishes_and_can_use_hardware_or_preview(self):
        training = self.path.parent / 'training'
        training.mkdir()
        store = training / 'best_gaits.json'
        stage = snake_caterpillar.STAGE
        record = {'params': dict(yaw=35, pitch=10, frequency=0.3, lag=60, offset=30),
                  'bench_metrics': {'valid': True}}

        def publish():
            store.write_text(json.dumps({'stages': {stage: record}}))

        def presets():
            return self.client.get('/api/gen3/presets').get_json()['presets']

        payload = dict(mode='gait', execution='preview', motion_preset=stage,
                       speed=3000, duration=10, ramp=2, yaw=0, request_id='trained-preview')
        publish()
        self.assertFalse(any(p.get('motion_preset') == stage for p in presets()))
        self.assertEqual(self.client.post('/api/gen3/start', json=payload).status_code, 400)
        record['train_count'] = 1
        publish()
        candidate = next(p for p in presets() if p.get('motion_preset') == stage)
        self.assertFalse(candidate['simulation_only'])
        response = self.client.post('/api/gen3/start', json=payload)
        self.assertEqual(response.status_code, 202, response.get_json())
        self.control.thread.join(2)
        state = self.control.snapshot()
        self.assertIn('Preview complete', state['status'])
        self.assertEqual(state['active_settings']['yaw'], 35)
        targets, _ = self.control.motion_generator.evaluate(3.6)
        self.assertEqual(targets, snake_caterpillar.targets(
            3.6, self.config, math.radians(35), math.radians(10), 0.3, 10, 2,
        ))
        with patch.object(self.control, '_run') as run:
            self.control.start({**payload, 'execution': 'hardware', 'port': 'MOCK',
                                'request_id': 'trained-hardware'})
            self.control.thread.join(2)
        self.assertEqual(run.call_args.args[:3], ('gait', 'hardware', 'MOCK'))
        self.assertEqual(self.control.motion_generator.motion_preset, stage)

    def test_run_timer_uses_monotonic_time_and_freezes_after_completion(self):
        self.assertEqual(self.control.snapshot()['elapsed_seconds'], 0)
        self.control.job_started = 100
        self.control.state['busy'] = True
        with patch('surge_control.gen3.time.monotonic', return_value=107.5):
            self.assertEqual(self.control.snapshot()['elapsed_seconds'], 7.5)
        self.control.state['busy'] = False
        self.control.start(dict(mode='gait', execution='preview', yaw=1, pitch=0, duration=4))
        self.control.thread.join(1)
        finished = self.control.snapshot()
        self.assertFalse(finished['busy'])
        self.assertEqual(finished['motion_duration'], 4)
        with patch('surge_control.gen3.time.monotonic', return_value=999999999):
            self.assertEqual(self.control.snapshot()['elapsed_seconds'], finished['elapsed_seconds'])

    def test_lag_transition_is_bounded_or_rejected(self):
        gen = self.generator()
        try:
            result = gen.request_update('lag', 1, {'lag': 180}, 4)
        except ValueError:
            self.assertEqual(gen.current_revision, 1)
            return
        previous = gen.evaluate(4)[0]
        for i in range(1, math.ceil(result['transition_duration'] * 100) + 1):
            targets, _ = gen.evaluate(4 + i / 100)
            # One-count allowance for encoder quantization at 10 ms.
            self.assertLessEqual(max(abs(targets[k] - previous[k]) for k in targets), 2)
            previous = targets

    def test_overlap_and_live_speed_rejected_without_mutation(self):
        gen = self.generator()
        gen.request_update('first', 1, {'yaw': 6}, 4)
        before = gen.evaluate(4.2)[0]
        with self.assertRaisesRegex(ValueError, 'transition'):
            gen.request_update('second', 2, {'yaw': 7}, 4.2)
        self.assertEqual(gen.evaluate(4.2)[0], before)
        fresh = self.generator()
        res = fresh.request_update('speed', 1, {'speed': 120}, 4)
        self.assertEqual(res['revision'], 2)
        fresh.evaluate(4 + res['transition_duration'] + 0.1)
        self.assertEqual(fresh.applied_settings['speed'], 120)

    def test_live_apply_rejects_pitch_ratio_demand_without_changing_revision_or_journal(self):
        settings = dict(yaw=0., pitch=math.radians(5), bias=0., frequency=-.4, lag=0., offset=0., speed=2144)
        gen = GaitMotionGenerator(self.config, settings, 40, 2)
        gen.pitch_freq_ratio = 2.5
        gen.evaluate(5)
        self.control.motion_generator = gen
        self.control.active_run_id = 'current'
        self.control.state['busy'] = True
        self.control.active_run_log = self.path.parent / 'current.csv'
        response = self.client.post('/api/gen3/apply', json=dict(
            run_id='current', request_id='high-pitch', expected_revision=1, settings={'pitch': 50}
        ))
        self.assertEqual(response.status_code, 400)
        self.assertIn('speed envelope', response.get_json()['error'])
        self.assertEqual(gen.current_revision, 1)
        self.assertIsNone(gen.transition)
        self.assertFalse(self.control.active_run_log.with_suffix('.events.jsonl').exists())
        self.control.state['busy'] = False

        gen.pitch_freq_ratio = 1
        self.assertEqual(gen.request_update('same-pitch', 1, {'pitch': 50}, 5)['status'], 'accepted')

    def test_live_phase_transition_accounts_for_high_pitch_ratio(self):
        settings = dict(yaw=0., pitch=math.radians(20), bias=0., frequency=-.2, lag=0., offset=0., speed=1200)
        gen = GaitMotionGenerator(self.config, settings, 40, 2)
        gen.pitch_freq_ratio = 2.5
        gen.evaluate(5)
        duration = gen.request_update('phase', 1, {'lag': 60, 'offset': -15}, 5)['transition_duration']
        previous = gen.evaluate(5)[0]
        for i in range(1, math.ceil(duration * 100) + 1):
            targets, _ = gen.evaluate(5 + i / 100)
            self.assertLessEqual(max(abs(targets[k] - previous[k]) for k in targets), 13)
            previous = targets

    def test_stop_latches_and_wrong_run_cannot_apply(self):
        self.control.state['busy'] = True
        self.control.active_run_id = 'current'
        self.control.motion_generator = self.generator()
        response = self.client.post('/api/gen3/apply', json=dict(run_id='old', request_id='a', expected_revision=1, settings={'yaw': 6}))
        self.assertEqual(response.status_code, 400)
        self.control.stop()
        with self.assertRaisesRegex(RuntimeError, 'No active'):
            self.control.live_apply({'yaw': 6}, 1, 'a')
        self.control.state['busy'] = False

    def test_live_speed_factor_update_via_api(self):
        self.control.state['busy'] = True
        self.control.active_run_id = 'current'
        self.control.motion_generator = self.generator()
        response = self.client.post('/api/gen3/apply', json=dict(
            run_id='current',
            request_id='speed-change-1',
            expected_revision=1,
            settings={'speed': 3000}
        ))
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['revision'], 2)
        self.assertIn('transition_duration', data)
        self.control.motion_generator.evaluate(4 + data['transition_duration'] + 0.1)
        self.assertEqual(self.control.motion_generator.applied_settings['speed'], 3000)
        rejected = self.client.post('/api/gen3/apply', json=dict(
            run_id='current', request_id='speed-over-limit', expected_revision=2,
            settings={'speed': 3001}
        ))
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.control.motion_generator.applied_settings['speed'], 3000)
        self.control.stop()
        self.control.state['busy'] = False

    def test_calibration_revision_required_and_signed_annotations(self):
        self.assertEqual(self.client.post('/api/gen3/map', json=self.config).status_code, 400)
        runs = self.path.parent / 'runs'; runs.mkdir()
        record = runs / 'web-123.json'; record.write_text('{"speed":100}')
        self.control.annotate_run('web-123', displacement_cm=-5, notes='backward')
        result = json.loads(record.read_text())
        self.assertEqual(result['speed'], 100)
        self.assertEqual(result['annotations']['displacement_cm'], -5)
        with self.assertRaises(ValueError):
            self.control.annotate_run('../joint_map', notes='bad')

    def test_firmware_unavailable_and_start_excludes_build(self):
        with patch.object(self.control.firmware, 'upload') as upload:
            for payload in ({}, dict(confirm_board=True, confirm_power=True, confirm_risk=True, env='receiver_gen2_1', port='FAKE')):
                with self.subTest(payload=payload):
                    response = self.client.post('/api/gen3/firmware/upload', json=payload)
                    self.assertEqual(response.status_code, 400)
                    self.assertIn('unavailable', response.get_json()['error'])
            upload.assert_not_called()
        with patch.object(self.control.firmware, 'snapshot', return_value={'is_busy': True}):
            with self.assertRaisesRegex(RuntimeError, 'Firmware'):
                self.control.start(dict(mode='gait', execution='preview'))

    def test_start_retry_does_not_restart_and_changed_retry_rejected(self):
        data = dict(mode='gait', execution='preview', yaw=1, pitch=0, duration=4, request_id='one')
        self.control.start(data)
        self.control.thread.join(1)
        first_run = self.control.active_run_id
        self.control.start(data)
        self.assertEqual(first_run, self.control.active_run_id)
        with self.assertRaises(ValueError):
            self.control.start(dict(data, yaw=2))

    def test_start_history_evicts_oldest_without_losing_recent_retries(self):
        data = dict(mode='gait', execution='preview', yaw=1, pitch=0, duration=4, request_id='new')
        for index in range(1000):
            key = str(index)
            self.control.start_requests[key] = dict(data, request_id=str(index))
            self.control.start_run_ids[key] = f'web-{index}'
        with patch.object(self.control, '_run'):
            run_id = self.control.start(data)
            self.control.thread.join(1)
        self.assertEqual(len(self.control.start_requests), 1000)
        self.assertEqual(len(self.control.start_run_ids), 1000)
        self.assertNotIn('0', self.control.start_requests)
        self.assertNotIn('0', self.control.start_run_ids)
        self.assertEqual(self.control.start(data), run_id)
        recent = dict(data, request_id='999')
        self.assertEqual(self.control.start(recent), 'web-999')
        with self.assertRaises(ValueError):
            self.control.start(dict(recent, yaw=2))

    def test_align_uses_all_saved_zeros(self):
        calls = []
        class Fake:
            def connect(self): return True, 'fake'
            def disconnect(self): pass
        self.control.hardware_factory = lambda **kw: Fake()
        def capture(iface, config, target_at, *args, **kwargs):
            calls.append(target_at(0))
        with patch.object(runner, 'run_motion', side_effect=capture):
            self.control.start(dict(mode='align', execution='hardware', port='FAKE'))
            self.control.thread.join(1)
        self.assertEqual(calls, [{i: 2048 for i in range(1, 13)}])



if __name__ == '__main__':
    unittest.main()
