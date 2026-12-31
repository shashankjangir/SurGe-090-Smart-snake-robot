"""Offline regression coverage for Gen 3 connection ownership and lifecycle."""
import csv
import io
import math
from pathlib import Path
import sys
import threading
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from surge_control.gen3 import GaitMotionGenerator, runner
from surge_control.data.atomic_json import atomic_json
from surge_control.data.run_samples import RunSamples
from surge_control.hardware import GEN3_PROFILE, ST3215Interface
from surge_control.spatial_route import SpatialRoute
from web_dashboard.web_app import create_app


class BackendIntegrationTests(unittest.TestCase):
    def test_hardware_json_runs_are_downloadable_and_filterable(self):
        with TemporaryDirectory() as directory:
            app = create_app()
            control = app.config['GEN3']
            control.map_path = Path(directory) / 'joint_map.json'
            runs = control.map_path.parent / 'runs'
            atomic_json(runs / 'web-1.json', {'execution': 'hardware'})
            atomic_json(runs / 'web-2.json', {'execution': 'simulation'})
            path = runs / 'samples' / 'web-1.json'
            with RunSamples(path) as writer:
                writer.writerow(['motion', .05, .05, 1, 2100, 2095, 0, 10])
                self.assertFalse(path.exists())
            client = app.test_client()
            history = client.get('/api/gen3/runs?execution=hardware').get_json()['runs']
            self.assertEqual([row['run_id'] for row in history], ['web-1'])
            self.assertTrue(history[0]['has_samples'])
            with client.get('/api/gen3/runs/web-1/samples') as response:
                samples = response.get_json()
            self.assertEqual(samples[0]['position_counts'], 2095)
            self.assertFalse(list(runs.glob('*.csv')))

    def test_simulation_physics_updates_are_queued_for_current_run_only(self):
        app = create_app()
        control = app.config['GEN3']
        control.active_run_id = 'sim-run'
        control.motion_generator = object()
        control.state.update(busy=True, execution='simulation')
        client = app.test_client()
        route = '/api/gen3/simulation/settings'
        body = {'run_id': 'sim-run', 'settings': {'slope_deg': 10, 'mass_scale': 1.2}}
        self.assertEqual(client.post(route, json={**body, 'run_id': 'older'}).status_code, 409)
        self.assertEqual(client.post(route, json={**body, 'settings': {'slope_deg': 100}}).status_code, 400)
        self.assertEqual(client.post(route, json=body).status_code, 202)
        self.assertEqual(control.pending_simulation_dynamics, body['settings'])

    def test_pause_keeps_the_current_simulation_job_and_stop_takes_priority(self):
        app = create_app()
        control = app.config['GEN3']
        control.state.update(busy=True, execution='simulation', stage='motion', run_id='sim-run')
        client = app.test_client()
        route = '/api/gen3/simulation/pause'
        body = {'run_id': 'sim-run', 'paused': True}
        self.assertEqual(client.post(route, json={**body, 'run_id': 'older'}).status_code, 409)
        self.assertEqual(client.post(route, json=body).status_code, 200)
        self.assertTrue(control.snapshot()['simulation_paused'])
        self.assertTrue(control.snapshot()['busy'])
        self.assertEqual(client.post(route, json={**body, 'paused': False}).status_code, 200)
        self.assertFalse(control.snapshot()['simulation_paused'])
        self.assertEqual(client.post(route, json=body).status_code, 200)
        self.assertEqual(client.post('/api/gen3/stop', json={}).status_code, 200)
        self.assertTrue(control.cancel.is_set())
        self.assertEqual(client.post(route, json={**body, 'paused': False}).status_code, 409)

    def test_live_preset_blends_within_the_existing_run(self):
        for execution in ('simulation', 'hardware'):
            with self.subTest(execution=execution):
                app = create_app()
                control = app.config['GEN3']
                config = runner.load_map()
                initial = dict(yaw=math.radians(5), pitch=math.radians(5), bias=0,
                               frequency=.1, lag=0, offset=0, speed=config['speed'])
                gait = GaitMotionGenerator(config, initial, duration=25, ramp=2,
                                           speed_limit=config['speed'])
                control.motion_generator = gait
                control.active_run_id = 'test-active'
                control.state.update(busy=True, execution=execution, run_id='test-active')
                for tick in range(81):
                    before, _ = gait.evaluate(tick * .05)

                payload = {'run_id': 'test-active', 'expected_revision': 1, 'request_id': 'next-preset',
                           'settings': {'yaw': 10, 'pitch': 8, 'frequency': -.2, 'pitch_freq_ratio': 1.5}}
                client = app.test_client()
                with patch.object(control, 'stop') as stop, patch.object(control, 'start') as start:
                    result = client.post('/api/gen3/apply', json=payload)
                    self.assertEqual(result.status_code, 200, result.get_json())
                    stop.assert_not_called()
                    start.assert_not_called()

                self.assertEqual(gait.evaluate(4)[0], before)
                interval = result.get_json()['transition_duration']
                last = before
                for tick in range(1, round(interval / .01) + 1):
                    positions, settings = gait.evaluate(4 + tick * .01)
                    self.assertLessEqual(max(abs(positions[j] - last[j]) for j in positions),
                                         math.ceil(config['speed'] * .01) + 1)
                    last = positions
                    if tick == round(interval / .02):
                        self.assertAlmostEqual(math.degrees(settings['yaw']), 7.5, places=2)
                        self.assertAlmostEqual(settings['pitch_freq_ratio'], 1.25, places=2)
                self.assertEqual(gait.transition['state'], 'applied')
                self.assertEqual(gait.pitch_freq_ratio, 1.5)
                self.assertEqual(gait.applied_settings['speed'], config['speed'])
                self.assertEqual((gait.duration, gait.ramp), (25, 2))
                self.assertEqual(control.state['run_id'], 'test-active')

    def test_slow_diagnostics_reserve_device_without_blocking_status_or_stop(self):
        app = create_app()
        gen3 = app.config['GEN3']
        entered = threading.Event()
        release = threading.Event()
        replies = {}

        class Hardware:
            def connect(self):
                return True, 'Disarmed'

            def read_diagnostics(self):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('Test diagnostic was not released')
                return {}

            def disconnect(self):
                pass

        def diagnostic():
            replies['diagnostic'] = app.test_client().post('/api/gen3/diagnostics', json={'port': 'FAKE'})

        def status_and_stop():
            client = app.test_client()
            replies['status'] = client.get('/api/gen3/status')
            replies['competing'] = client.post('/api/gen3/pose/capture', json={'port': 'FAKE'})
            replies['start'] = client.post('/api/gen3/start', json={
                'mode': 'read', 'execution': 'hardware', 'port': 'FAKE', 'request_id': 'test-start',
            })
            replies['stop'] = client.post('/api/gen3/stop', json={})

        gen3.hardware_factory = lambda **kwargs: Hardware()
        diag = threading.Thread(target=diagnostic)
        observer = threading.Thread(target=status_and_stop)
        diag.start()
        try:
            self.assertTrue(entered.wait(2))
            observer.start()
            observer.join(2)
            self.assertFalse(observer.is_alive())
            self.assertEqual({key: replies[key].status_code for key in ('status', 'stop', 'competing', 'start')},
                             {'status': 200, 'stop': 200, 'competing': 409, 'start': 409})
            self.assertTrue(gen3.cancel.is_set())
        finally:
            release.set()
            diag.join(5)
            if observer.ident is not None:
                observer.join(5)
        self.assertEqual(replies['diagnostic'].status_code, 200)
        self.assertFalse(gen3.io_lock.locked())

    def test_lan_devices_can_watch_stop_and_pair_but_not_command(self):
        app = create_app()
        local = app.test_client()
        remote = app.test_client()
        address = {'REMOTE_ADDR': '192.0.2.1'}
        for method, route in (('post', '/api/gen3/start'), ('post', '/api/gen3/map'), ('post', '/api/localization'),
                              ('delete', '/api/gen3/presets/any')):
            self.assertEqual(getattr(remote, method)(route, json={}, environ_base=address).status_code, 403, route)
        self.assertEqual(local.post('/api/gen3/start', json={}).status_code, 400)
        self.assertEqual(remote.get('/api/gen3/status', environ_base=address).status_code, 200)
        self.assertEqual(remote.post('/api/gen3/stop', json={}, environ_base=address).status_code, 200)
        self.assertEqual(remote.get('/api/gen3/session', environ_base=address).status_code, 404)
        with patch.object(app.config['GEN3'], 'start', return_value='fake-run') as start:
            payload = {'request_id': 'lan-gait', 'mode': 'gait', 'execution': 'preview'}
            result = remote.post('/api/gen3/start', json=payload, environ_base=address,
                                 base_url='http://192.0.2.2:5000', headers={'Origin': 'http://192.0.2.2:5000'})
            self.assertEqual(result.status_code, 403)
            start.assert_not_called()
            self.assertEqual(local.post('/api/gen3/start', json=payload).status_code, 202)
            start.assert_called_once_with(payload)
        key = local.get('/api/phone/link').get_json()['key']
        result = remote.post('/api/phone/input', json={'key': key, 'client': 'test-pad', 'sequence': 1,
                                                      'axes': [0, 0, 0, 0], 'buttons': [0] * 17},
                             environ_base=address)
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertIsNotNone(local.get('/api/phone/pad').get_json()['pad'])
        self.assertEqual(local.post('/api/gen3/start', json={}, headers={'Origin': 'https://example.invalid'}).status_code, 403)

    def test_rebound_hostname_cannot_command_or_read_but_can_stop(self):
        client = create_app().test_client()
        evil = dict(base_url='http://evil.example:5000', headers={'Origin': 'http://evil.example:5000'})
        self.assertEqual(client.post('/api/gen3/start', json={}, **evil).status_code, 403)
        self.assertEqual(client.get('/api/phone/link', **evil).status_code, 403)
        self.assertEqual(client.post('/api/gen3/stop', json={}, **evil).status_code, 200)

    def test_training_stop_and_run_notes_work_during_a_firmware_build(self):
        app = create_app()
        firmware = patch.object(app.config['GEN3'].firmware, 'snapshot', return_value={'is_busy': True})
        firmware.start()
        self.addCleanup(firmware.stop)
        client = app.test_client()
        self.assertEqual(client.post('/api/gen3/ml/stop', json={}).status_code, 200)
        self.assertEqual(client.post('/api/gen3/ml/policy/stop', json={}).status_code, 200)
        with patch.object(app.config['GEN3'], 'annotate_run', return_value={}):
            self.assertEqual(client.post('/api/gen3/runs/web-1/annotate', json={'notes': 'x'}).status_code, 200)
        self.assertEqual(client.post('/api/gen3/start', json={}).status_code, 409)

    def test_api_errors_are_json(self):
        app = create_app()
        client = app.test_client()
        missing = client.get('/api/gen3/nope')
        self.assertEqual((missing.status_code, missing.is_json), (404, True))
        self.assertFalse(client.get('/nope').is_json)
        with patch.object(app.config['GEN3'], 'get_presets', side_effect=KeyError('x')), self.assertLogs(app.logger):
            broken = client.get('/api/gen3/presets')
        self.assertEqual(broken.status_code, 500)
        self.assertTrue(broken.get_json()['error'])

    def test_training_is_refused_during_a_run_before_the_slow_import(self):
        app = create_app()
        app.config['GEN3'].state['busy'] = True
        with patch.dict(sys.modules, {'training.train_gait': None}):  # Importing it would raise.
            self.assertEqual(app.test_client().post('/api/gen3/ml/train', json={}).status_code, 409)

    def test_simulation_stays_connected_after_a_motion_fault(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'joint_map.json'
            path.write_bytes((Path(__file__).resolve().parents[1] / 'joint_map.json').read_bytes())
            app = create_app()
            control = app.config['GEN3']
            control.map_path = path
            control.simulation = type('Sim', (), {'stop': lambda self: None, 'link_poses': lambda self: [],
                                                  'disconnect': lambda self: None})()
            control.simulation_revision = control.get_map_revision()
            control.state['simulation_state'] = 'connected'
            with patch.object(runner, 'run_motion', side_effect=RuntimeError('Joint 3: sustained tracking error')):
                control.start(dict(mode='gait', execution='simulation',
                                   simulation_tracking=dict(verified=True, tracking_error=100, tracking_timeout=.5)))
                control.thread.join(5)
            state = control.snapshot()
            self.assertEqual(state['simulation_state'], 'connected')
            self.assertIn('sustained tracking error', state['status'])

    def test_training_and_preset_sync_share_one_cancellable_process(self):
        app = create_app()
        done = threading.Event()
        process_started = threading.Event()

        class Process:
            stdout = io.StringIO()
            pid = 123

            def poll(self):
                return -15 if done.is_set() else None

            def wait(self):
                process_started.set()
                done.wait(5)
                return -15

        with (
            patch('web_dashboard.web_app.subprocess.Popen', return_value=Process()) as popen,
            patch('web_dashboard.web_app.subprocess.run', side_effect=lambda *args, **kwargs: done.set()),
            patch('os.killpg', create=True, side_effect=lambda *args, **kwargs: done.set()),
        ):
            client = app.test_client()
            try:
                self.assertEqual(client.post('/api/gen3/ml/sync-presets', json={}).status_code, 202)
                self.assertTrue(process_started.wait(2))
                self.assertEqual(client.post('/api/gen3/ml/train', json={}).status_code, 409)
                self.assertEqual(client.post('/api/gen3/start', json={
                    'execution': 'simulation', 'request_id': 'sim-while-training',
                }).status_code, 409)
                self.assertEqual(client.post('/api/gen3/ml/stop').get_json(), {'stopped': True})
                self.assertTrue(done.is_set())
                command = popen.call_args.args[0]
                self.assertEqual(command[2:4], ['-m', 'backend.surge_control.data.preset_curriculum_sync'])
                popen.assert_called_once()
            finally:
                done.set()

    def test_missing_or_mismatched_profile_never_arms(self):
        for motors, profile, allowed in ((10, None, True), (12, None, False),
                                         (12, 'PROFILE,1,10,1252,2844,legacy', False),
                                         (12, GEN3_PROFILE, True)):
            with self.subTest(motors=motors, profile=profile):
                iface = ST3215Interface(num_motors=motors, port='FAKE')
                replies = {'SURGE,2.1': 'SURGE,2.1', 'OK,STOP': 'OK,STOP',
                           'PROFILE,': profile, 'OK,RUN': 'OK,RUN'}
                with (
                    patch('serial.Serial'),
                    patch.object(iface, '_send') as send,
                    patch.object(iface, '_wait', side_effect=lambda prefix, *a: replies[prefix]),
                ):
                    self.assertEqual(iface.connect()[0], allowed)
                    if allowed:
                        iface.start()
                        self.assertTrue(iface.armed)
                    else:
                        with self.assertRaises(RuntimeError):
                            iface.start()
                        self.assertNotIn(('RUN',), [call.args for call in send.call_args_list])

    def test_sensor_schema_keeps_last_valid_sample(self):
        iface = ST3215Interface()
        iface._sensor('T:25.0 P:1013.2 D:15.0 X:-0.1 Y:0.0 Z:1.0 BMP:1 MPU:1')
        self.assertEqual(iface.sensors['X'], -0.1)
        sampled_at = iface.sensor_time
        iface._sensor('T:nan')
        self.assertEqual(iface.sensors['T'], 25)
        self.assertEqual(iface.sensor_time, sampled_at)

    def test_cancel_between_target_computation_and_transmit(self):
        config = runner.load_map()
        cancelled = threading.Event()

        class Hardware:
            commands = []

            def start(self):
                pass

            def write_positions(self, positions, speed):
                self.commands.append(positions)

            def read_telemetry(self):
                return {j['id']: dict(valid=True, position=j['zero']) for j in config['joints']}

        def target(t):
            cancelled.set()
            return {j['id']: j['zero'] + 50 for j in config['joints']}

        iface = Hardware()
        with self.assertRaises(InterruptedError):
            runner.run_motion(iface, config, target, 2, csv.writer(io.StringIO()), stop_event=cancelled)
        self.assertEqual(len(iface.commands), 3)

    def test_route_status_limits_trace_without_losing_run_history(self):
        route = SpatialRoute([[0, 0], [1, 0]])
        route.trace = [[i / 1000, 0, 0] for i in range(700)]
        self.assertEqual(route.snapshot(recent_limit=500)['actual_path'], route.trace[-500:])
        self.assertEqual(route.snapshot()['actual_path'], route.trace)
