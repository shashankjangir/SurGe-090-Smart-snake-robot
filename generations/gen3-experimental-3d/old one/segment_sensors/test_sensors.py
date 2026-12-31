"""Sensor link: text lines, segment directions, stale data and the web routes. No serial port is opened."""
import importlib.util
import json
import math
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from surge_control import sensors  # noqa: E402

spec = importlib.util.spec_from_file_location('sensor_web', ROOT / 'backend/web_dashboard/web_app.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

# Printed by firmware/tests/test_sensor_protocol.cpp.
SEGMENT = 'S,5,17,16384,-5,6,-7,-32000,1,2,123,2400,-55,3*B8'
DISTANCE = 'D,9,40,0,100,200,65535,400,500,600,700,800,900,1000,1100,1200,1300,1400,1500*7A'


def about(axis, degrees):
    half = math.radians(degrees) / 2
    return [math.cos(half), *(math.sin(half) * v for v in axis)]


def segment(node, q, seq=1, heat=300, status=7):
    w, x, y, z = (round(16384 * v) for v in q)
    return sensors.line_for(f'S,{node},{seq},{w},{x},{y},{z},0,0,0,100,200,{heat},{status}')


class SensorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / 'sensors'
        self.link = sensors.SensorLink(self.folder)
        self.addCleanup(self.link.close)

    def wait(self, check, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if check(self.link.snapshot()):
                return self.link.snapshot()
            time.sleep(.02)
        self.fail(self.link.snapshot())

    def test_firmware_lines_are_read_and_damage_is_refused(self):
        got = sensors.parse(SEGMENT)
        self.assertEqual((got['node'], got['seq'], got['pads'], got['heat']), (5, 17, [123, 2400], -5.5))
        self.assertEqual((got['quaternion'][0], got['gyro'][0]), (1, -2000))
        far = sensors.parse(DISTANCE)
        self.assertEqual((far['down'], far['forward'][3], far['forward'][15]), (40, None, 1500))
        for bad in ('', 'S', SEGMENT[:-1], SEGMENT.replace('17', '18'), 'T:25.0', sensors.line_for('S,13' + ',0' * 12),
                    sensors.line_for('S,1,2'), sensors.line_for('X,1'), 'S,é*00'):
            self.assertIsNone(sensors.parse(bad), bad)

    def test_direction_is_relative_to_the_straight_pose_whatever_north_each_imu_has(self):
        for node, north in enumerate((0, 77, -160)):
            self.link.accept(segment(node, about((0, 0, 1), north)))
        self.link.set_straight()
        bends = [about((0, 0, 1), 30), about((0, 1, 0), 20), about((1, 0, 0), -45)]
        for node, north in enumerate((0, 77, -160)):
            start = about((0, 0, 1), north)
            self.link.accept(segment(node, sensors.multiply(start, bends[node])))
        turns = [row['turn'] for row in self.link.snapshot()['segments'][:3]]
        for turn, want in zip(turns, ([0, 0, 30], [0, 20, 0], [-45, 0, 0])):
            for a, b in zip(turn, want):
                self.assertAlmostEqual(a, b, delta=.2)

    def test_old_missing_and_hot_segments_are_shown_as_such(self):
        now = time.monotonic()
        self.link.accept(segment(1, [1, 0, 0, 0], heat=650), now)
        self.link.accept(segment(2, [1, 0, 0, 0], heat=-32768, status=5), now - 2)
        rows = self.link.snapshot(now)['segments']
        self.assertEqual([r['state'] for r in rows[:4]], ['missing', 'live', 'stale', 'missing'])
        self.assertTrue(rows[1]['hot'])
        self.assertIsNone(rows[2]['heat'])
        self.link.accept(segment(1, [1, 0, 0, 0], seq=4), now + .1)
        self.link.accept(segment(1, [1, 0, 0, 0], seq=4), now + .1)  # repeated, not lost
        self.link.accept('S,1,broken*00', now)
        self.assertEqual((self.link.snapshot(now)['lost'], self.link.snapshot(now)['damaged']), (2, 1))

    def test_serial_reading_never_writes_and_reports_a_wrong_or_lost_port(self):
        class Port:
            def __init__(self, chunks): self.chunks, self.closed = list(chunks), False
            def read(self, _):
                time.sleep(.005)
                if not self.chunks: raise OSError('unplugged')
                return self.chunks.pop(0)
            def close(self): self.closed = True
        text = (SEGMENT + '\r\n' + DISTANCE + '\r\n').encode()
        port = Port([b'SURGE-SENSORS,1,RECEIVER\r\n', text[:20], text[20:], *[b''] * 40])
        self.link.connect('COM9', lambda _: port)
        state = self.wait(lambda s: s['distance'])
        self.assertEqual((state['state'], state['board'], state['segments'][5]['state']), ('connected', 'RECEIVER', 'live'))
        self.assertIn('unplugged', self.wait(lambda s: s['state'] == 'error')['error'])
        self.assertTrue(port.closed)  # and Port has no write(): a write would have failed

    def test_demo_records_and_stops(self):
        with self.assertRaises(RuntimeError):
            self.link.start_recording()
        self.link.connect(sensors.DEMO)
        self.wait(lambda s: s['distance'] and all(r['state'] == 'live' for r in s['segments']))
        self.assertEqual(self.link.set_straight(), 13)
        name = self.link.start_recording()
        time.sleep(.25)
        self.link.disconnect()
        rows = [json.loads(line) for line in (self.folder / name).read_text(encoding='utf-8').splitlines()]
        self.assertGreater(len(rows), 13)
        self.assertEqual(self.link.snapshot()['lost'], 0)
        self.assertIn('demo', name)
        self.assertEqual(self.link.snapshot()['state'], 'disconnected')

    def test_routes_offer_only_sensor_boards_and_leave_the_motors_alone(self):
        app = web.create_app()
        self.addCleanup(app.config['GEN3'].close)
        self.addCleanup(app.config['SENSORS'].close)
        client = app.test_client()
        listed = [SimpleNamespace(device='COM7', description='CP210x', vid=0x10C4, location='1'),
                  SimpleNamespace(device='COM9', description='XIAO', vid=0x303A, location='2')]
        with mock.patch('serial.tools.list_ports.comports', return_value=listed):
            self.assertEqual([p['device'] for p in client.get('/api/sensors/ports').get_json()['ports']], ['COM9'])
            self.assertEqual(client.get('/api/gen3/ports').get_json()['recommended'], 'COM7')
            self.assertEqual(client.post('/api/sensors/connect', json=dict(port='COM7')).status_code, 400)
            before = app.config['GEN3'].snapshot()['busy']
            self.assertEqual(client.post('/api/sensors/connect', json=dict(port='demo')).status_code, 202)
        self.assertEqual(client.post('/api/sensors/connect', json=dict(port='demo')).status_code, 409)
        self.assertEqual(client.post('/api/sensors/disconnect', json={}).status_code, 200)
        self.assertEqual(client.post('/api/sensors/straight', json={}).status_code, 409)
        self.assertEqual(app.config['GEN3'].snapshot()['busy'], before)


if __name__ == '__main__':
    unittest.main()
