"""Head sensor link: text lines, direction, Wi-Fi and USB sources, and the web routes. Only a local UDP port is opened."""
import importlib.util
import json
import math
from pathlib import Path
import socket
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

# Printed by firmware/tests/test_head_protocol.cpp.
MOTION = 'H,17,16384,-5,6,-7,-32000,1,2,3*53'
DISTANCE = 'D,9,40,0,100,200,65535,400,500,600,700,800,900,1000,1100,1200,1300,1400,1500*7A'


def about(axis, degrees):
    half = math.radians(degrees) / 2
    return [math.cos(half), *(math.sin(half) * v for v in axis)]


def motion(q, seq=1, status=3):
    return sensors.line_for(','.join(map(str, ['H', seq, *(round(16384 * v) for v in q), 0, 0, 0, status])))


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
        got = sensors.parse(MOTION)
        self.assertEqual((got['seq'], got['quaternion'][0], got['gyro'][0], got['status']), (17, 1, -2000, 3))
        far = sensors.parse(DISTANCE)
        self.assertEqual((far['down'], far['forward'][3], far['forward'][15]), (40, None, 1500))
        for bad in ('', 'H', MOTION[:-1], MOTION.replace('17', '18'), 'T:25.0', sensors.line_for('H,1,2'), sensors.line_for('X,1'), 'H,é*00'):
            self.assertIsNone(sensors.parse(bad), bad)

    def test_direction_counts_from_the_straight_pose_whatever_north_the_imu_has(self):
        for north in (0, 77, -160):
            start = about((0, 0, 1), north)
            self.link.accept(motion(start))
            self.link.set_straight()
            for bend, want in ((about((0, 0, 1), 30), (0, 0, 30)), (about((0, 1, 0), 20), (0, 20, 0)), (about((1, 0, 0), -45), (-45, 0, 0))):
                self.link.accept(motion(sensors.multiply(start, bend)))
                for a, b in zip(self.link.snapshot()['head']['turn'], want):
                    self.assertAlmostEqual(a, b, delta=.2)

    def test_quiet_lost_and_damaged_readings_are_shown_as_such(self):
        now = time.monotonic()
        self.assertIsNone(self.link.snapshot(now)['head'])
        self.link.accept(motion([1, 0, 0, 0]), now)
        self.assertTrue(self.link.snapshot(now)['head']['live'])
        self.assertFalse(self.link.snapshot(now + 1)['head']['live'])
        self.link.accept(motion([1, 0, 0, 0], seq=4, status=2), now + .1)
        self.link.accept(motion([1, 0, 0, 0], seq=4, status=2), now + .1)  # repeated, not lost
        self.link.accept('H,broken*00', now)
        state = self.link.snapshot(now + .1)
        self.assertEqual((state['lost'], state['damaged'], state['head']['imu'], state['head']['turn']), (2, 1, False, None))
        with self.assertRaises(RuntimeError):
            self.link.set_straight()

    def test_wifi_follows_one_head_and_ignores_other_senders(self):
        port = sensors.UdpPort(0)
        number = port.socket.getsockname()[1]
        self.link.connect(sensors.WIFI, lambda _: port)
        head = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(head.close)
        head.sendto(b'not a head\n', ('127.0.0.1', number))
        time.sleep(.15)
        self.assertEqual(self.link.snapshot()['state'], 'connecting')
        head.sendto(f'{MOTION}\n{DISTANCE}\n'.encode(), ('127.0.0.1', number))
        state = self.wait(lambda s: s['distance'])
        self.assertEqual((state['state'], state['address'], state['distance']['down']), ('connected', '127.0.0.1', 40))
        port.address = '10.0.0.9'
        head.sendto((motion([1, 0, 0, 0], seq=99) + '\n').encode(), ('127.0.0.1', number))
        time.sleep(.15)
        self.assertEqual(self.link.motion['seq'], 17)

    def test_usb_never_writes_and_reports_a_lost_port(self):
        class Port:
            def __init__(self, chunks): self.chunks, self.closed = list(chunks), False
            def read(self, _):
                time.sleep(.005)
                if not self.chunks: raise OSError('unplugged')
                return self.chunks.pop(0)
            def close(self): self.closed = True
        text = (MOTION + '\n' + DISTANCE + '\n').encode()
        port = Port([text[:20], text[20:], *[b''] * 40])
        self.link.connect('COM9', lambda _: port)
        self.assertEqual(self.wait(lambda s: s['distance'])['state'], 'connected')
        self.assertIn('unplugged', self.wait(lambda s: s['state'] == 'error')['error'])
        self.assertTrue(port.closed)  # and Port has no write(): a write would have failed

    def test_demo_records_and_stops(self):
        with self.assertRaises(RuntimeError):
            self.link.start_recording()
        self.link.connect(sensors.DEMO)
        self.wait(lambda s: s['distance'] and s['head']['live'])
        name = self.link.start_recording()
        time.sleep(.3)
        self.link.disconnect()
        rows = [json.loads(line) for line in (self.folder / name).read_text(encoding='utf-8').splitlines()]
        self.assertGreater(len(rows), 4)
        self.assertIn('demo', name)
        self.assertEqual((self.link.snapshot()['state'], self.link.snapshot()['lost']), ('disconnected', 0))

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
            self.assertEqual(client.post('/api/sensors/connect', json=dict(port='demo')).status_code, 202)
        self.assertEqual(client.post('/api/sensors/connect', json=dict(port='demo')).status_code, 409)
        self.assertEqual(client.post('/api/sensors/disconnect', json={}).status_code, 200)
        self.assertFalse(app.config['GEN3'].snapshot()['busy'])


if __name__ == '__main__':
    unittest.main()
