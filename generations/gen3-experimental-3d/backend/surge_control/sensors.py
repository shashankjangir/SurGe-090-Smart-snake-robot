"""Reads the head board of the Ø64 mm snake: one IMU, two distance sensors and the camera's address.

Listens only: it never writes to the head or to the motors. The lines come from firmware/common/head_protocol.h over
Wi-Fi (UDP), or over USB for a test on the desk.
"""
from datetime import datetime
import json
import math
import socket
import threading
import time

PERIOD_S = 0.05
STALE_S = 0.5
IMU_OK, DOWN_OK, FORWARD_OK, CAMERA_OK = 1, 2, 4, 8
UDP_PORT = 5090
ESPRESSIF_USB = 0x303A  # the XIAO boards; the motor transmitter uses another USB chip
WIFI, SIMULATION, DEMO = 'wifi', 'simulation', 'demo'
NO_DISTANCE = 0xFFFF


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc << 1 ^ 0x07 if crc & 0x80 else crc << 1) & 0xFF
    return crc


def line_for(body):
    return f'{body}*{crc8(body.encode()):02X}'


def parse(line):
    """One checked text line as a dict, or None for anything damaged or unknown."""
    body, star, check = line.strip().rpartition('*')
    try:
        if not star or len(check) != 2 or crc8(body.encode('ascii')) != int(check, 16):
            return None
        kind, *fields = body.split(',')
        values = [int(v) for v in fields]
    except (ValueError, UnicodeError):
        return None
    if kind == 'H' and len(values) == 9:
        return dict(kind='motion', seq=values[0], quaternion=[v / 16384 for v in values[1:5]],
                    gyro=[v / 16 for v in values[5:8]], status=values[8])
    if kind == 'D' and len(values) == 18:
        distances = [None if v == NO_DISTANCE else v for v in values[1:]]
        return dict(kind='distance', seq=values[0], down=distances[0], forward=distances[1:])
    return None


def multiply(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return [aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw]


def turned_since(q, straight):
    """Roll, pitch and yaw in degrees since `straight`, in the snake's own directions.

    The IMU starts with its own idea of north. Its X arrow points forward, so its heading in the straight pose gives
    the snake's forward direction.
    """
    w, x, y, z = straight
    heading = math.atan2(2 * (x * y + w * z), 1 - 2 * (y * y + z * z))
    away = [math.cos(heading / 2), 0, 0, -math.sin(heading / 2)]
    w, x, y, z = multiply(multiply(away, multiply(q, [w, -x, -y, -z])), [away[0], 0, 0, -away[3]])
    return [round(math.degrees(v), 1) for v in (
        math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
        math.asin(max(-1, min(1, 2 * (w * y - z * x)))),
        math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))]


def demo_lines(count):
    """Made-up readings, in the same text as the real board."""
    t, seq = count * PERIOD_S, count % 256
    yaw = math.radians(35) * math.sin(2 * math.pi * .4 * t)
    yield line_for(f'H,{seq},{round(16384 * math.cos(yaw / 2))},0,0,{round(16384 * math.sin(yaw / 2))},0,0,0,{IMU_OK | DOWN_OK | FORWARD_OK}')
    if seq % 2 == 0:
        near = 700 + 300 * math.sin(.5 * t)
        zones = ','.join(str(round(near + 60 * abs(i % 4 - 1.5))) for i in range(16))
        yield line_for(f'D,{seq},{round(42 + 4 * math.sin(3 * t))},{zones}')


def simulation_lines(reading, count):
    """The simulated head (physics.sensors) as the text of the real board."""
    if reading is None:
        return
    seq = count % 256
    q = [round(16384 * float(v)) for v in reading['quaternion'][0, 0]]
    gyro = [max(-32767, min(32767, round(16 * math.degrees(v)))) for v in reading['gyro'][0, 0]]
    yield line_for('H,' + ','.join(map(str, [seq, *q, *gyro, IMU_OK | DOWN_OK | FORWARD_OK])))
    if seq % 2 == 0:
        far = [NO_DISTANCE if math.isnan(v) else round(float(v)) for v in (reading['down'][0], *reading['forward'][0])]
        yield line_for('D,' + ','.join(map(str, [seq, *far])))


class UdpPort:
    """Datagrams from the head. The first board with valid data owns the port until it is closed."""

    def __init__(self, number=UDP_PORT):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.socket.bind(('', number))
        except OSError as exc:
            self.socket.close()
            raise RuntimeError('Another program already listens for the head') from exc
        self.socket.settimeout(.05)
        self.address = None

    def read(self, size):
        try:
            data, (address, _) = self.socket.recvfrom(size)
        except (TimeoutError, ConnectionResetError):
            return b''
        if self.address is None and any(parse(line.decode('ascii', 'replace')) for line in data.split(b'\n')):
            self.address = address
        return data if address == self.address else b''

    def close(self):
        self.socket.close()


def open_serial(device):
    import serial
    port = serial.Serial()
    port.port, port.baudrate, port.timeout = device, 115200, .05
    port.dtr = port.rts = False
    port.open()
    return port


def list_boards():
    from serial.tools import list_ports
    return [dict(device=p.device, description=p.description) for p in list_ports.comports() if p.vid == ESPRESSIF_USB]


class SensorLink:
    def __init__(self, folder, simulated=None):
        self.folder = folder  # recordings go here
        self.sources = {DEMO: demo_lines}  # without hardware: count -> text lines
        if simulated:
            self.sources[SIMULATION] = lambda count: simulation_lines(simulated(), count)
        self.lock = threading.Lock()
        self.thread = None
        self.cancel = threading.Event()
        self.record = None
        self._clear()

    def _clear(self):
        self.state, self.port, self.error, self.address = 'disconnected', None, None, None
        self.motion = self.distance = self.straight = None
        self.lost = self.damaged = 0

    def connect(self, port, open_port=None):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise RuntimeError('The sensors are already connected')
            self._clear()
            self.state, self.port = 'connecting', port
            self.cancel = threading.Event()
            opener = open_port or (lambda name: UdpPort() if name == WIFI else open_serial(name))
            self.thread = threading.Thread(target=self._run, args=(port, opener, self.cancel), daemon=True)
            self.thread.start()

    def disconnect(self):
        self.cancel.set()
        if self.thread:
            self.thread.join(3)
        self.stop_recording()
        with self.lock:
            if self.state != 'error':
                self.state = 'disconnected'

    def _run(self, port, open_port, cancel):
        stream = None
        try:
            if port in self.sources:
                count = 0
                with self.lock:
                    self.state = 'connected'
                while not cancel.wait(PERIOD_S):
                    count += 1
                    for line in self.sources[port](count):
                        self.accept(line)
                return
            stream = open_port(port)
            began, buffer = time.monotonic(), b''
            while not cancel.is_set():
                buffer += stream.read(4096)
                *lines, buffer = buffer.split(b'\n')
                buffer = buffer[-512:]
                for line in lines:
                    self.accept(line.decode('ascii', 'replace'))
                self.address = getattr(stream, 'address', None)
                if port != WIFI and self.state == 'connecting' and time.monotonic() - began > 4:
                    raise RuntimeError('This port does not send sensor data. Choose the head board.')
        except Exception as exc:
            with self.lock:
                self.state, self.error = 'error', str(exc)
        finally:
            if stream:
                stream.close()
            self.stop_recording()

    def accept(self, line, now=None):
        now = time.monotonic() if now is None else now
        reading = parse(line)
        with self.lock:
            if reading is None:
                self.damaged += line[:2] in ('H,', 'D,')
                return
            if self.state == 'connecting':
                self.state = 'connected'
            if reading['kind'] == 'distance':
                self.distance = dict(reading, at=now)
            else:
                if self.motion and now - self.motion['at'] < STALE_S:
                    self.lost += max(0, (reading['seq'] - self.motion['seq']) % 256 - 1)  # 0: the same reading again
                self.motion = dict(reading, at=now)
            if self.record:
                self.record.write(json.dumps(dict(reading, time=round(time.time(), 3))) + '\n')

    def set_straight(self):
        """Take the present pose as straight and level."""
        with self.lock:
            m = self.motion
            if not m or not m['status'] & IMU_OK or time.monotonic() - m['at'] >= STALE_S:
                raise RuntimeError('The head is not sending its direction yet')
            self.straight = m['quaternion']

    def start_recording(self):
        with self.lock:
            if self.state != 'connected':
                raise RuntimeError('Connect the sensors before recording')
            if self.record:
                raise RuntimeError('Already recording')
            self.folder.mkdir(parents=True, exist_ok=True)
            name = f"{datetime.now():%Y-%m-%d_%H-%M-%S}{'_' + self.port if self.port in self.sources else ''}.jsonl"
            self.record = (self.folder / name).open('x', encoding='utf-8')
            return name

    def stop_recording(self):
        with self.lock:
            record, self.record = self.record, None
        if record:
            record.close()

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            m, d = self.motion, self.distance
            live = bool(m) and now - m['at'] < STALE_S
            head = None if m is None else dict(
                live=live, imu=bool(m['status'] & IMU_OK), camera=bool(m['status'] & CAMERA_OK), gyro=m['gyro'],
                turn=turned_since(m['quaternion'], self.straight) if self.straight and m['status'] & IMU_OK else None)
            distance = None if d is None else dict(down=d['down'], forward=d['forward'], live=now - d['at'] < STALE_S)
            return dict(state=self.state, port=self.port, demo=self.port == DEMO, error=self.error, address=self.address,
                        head=head, distance=distance, recording=bool(self.record), lost=self.lost, damaged=self.damaged)

    close = disconnect
