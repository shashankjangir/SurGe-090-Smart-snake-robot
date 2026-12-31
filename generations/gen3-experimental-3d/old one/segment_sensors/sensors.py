"""Reads the body sensors of the Ø64 mm snake from USB. Listens only: it never writes to the port or to the motors.

The lines come from firmware/common/sensor_protocol.h, either from the laptop's sensor receiver or straight from
one segment board on USB.
"""
from datetime import datetime
import json
import math
import threading
import time

NODES = 13
SEGMENTS = ['Head', *(f'Segment {i}' for i in range(1, 12)), 'Tail']
PERIOD_S = 0.05
STALE_S = 0.5
HOT_C = 60  # docs/ideas/gen3-segment-design.md: stop and cool above this
IMU_OK, HEAT_OK, CAN_OK, DOWN_OK, FORWARD_OK = 1, 2, 4, 8, 16
ESPRESSIF_USB = 0x303A  # the XIAO boards; the motor transmitter uses another USB chip
DEMO, SIMULATION = 'demo', 'simulation'
NO_DISTANCE = 0xFFFF


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc << 1 ^ 0x07 if crc & 0x80 else crc << 1) & 0xFF
    return crc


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
    if kind == 'S' and len(values) == 13 and 0 <= values[0] < NODES:
        node, seq, w, x, y, z, gx, gy, gz, left, right, heat, status = values
        return dict(kind='segment', node=node, seq=seq, quaternion=[v / 16384 for v in (w, x, y, z)],
                    gyro=[v / 16 for v in (gx, gy, gz)], pads=[left, right],
                    heat=heat / 10 if status & HEAT_OK else None, status=status)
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
    """Roll, pitch and yaw in degrees since the snake lay straight, in the snake's own directions.

    Every IMU starts with its own idea of north. The raised arrow on its seat points to the head, so its X axis in
    the straight pose gives the snake's forward direction in that IMU's frame.
    """
    w, x, y, z = straight
    heading = math.atan2(2 * (x * y + w * z), 1 - 2 * (y * y + z * z))
    away = [math.cos(heading / 2), 0, 0, -math.sin(heading / 2)]
    turn = multiply(q, [w, -x, -y, -z])
    w, x, y, z = multiply(multiply(away, turn), [away[0], 0, 0, -away[3]])
    return [round(math.degrees(v), 1) for v in (
        math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
        math.asin(max(-1, min(1, 2 * (w * y - z * x)))),
        math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))]


def line_for(body):
    return f'{body}*{crc8(body.encode()):02X}'


def demo_lines(count):
    """Made-up readings of a slithering snake, in the same text as the real boards."""
    t, seq = count * PERIOD_S, count % 256
    for node in range(NODES):
        yaw = math.radians(35) * math.sin(2 * math.pi * .4 * t - node * .9)
        press = 900 + 700 * math.sin(2 * math.pi * .4 * t - node * .9)
        heat, status = (-32768, IMU_OK | CAN_OK | DOWN_OK | FORWARD_OK) if node == 0 else (310 + 8 * node, IMU_OK | HEAT_OK | CAN_OK)
        yield line_for(f'S,{node},{seq},{round(16384 * math.cos(yaw / 2))},0,0,{round(16384 * math.sin(yaw / 2))},0,0,0,'
                       f'{round(press)},{round(1800 - press)},{heat},{status}')
    if seq % 2 == 0:
        near = 700 + 300 * math.sin(.5 * t)
        zones = ','.join(str(round(near + 60 * abs(i % 4 - 1.5))) for i in range(16))
        yield line_for(f'D,{seq},{round(42 + 4 * math.sin(3 * t))},{zones}')


def simulation_lines(reading, count):
    if reading is None:
        return []
    from physics.sensors import lines
    return [line_for(body) for body in lines(reading, 0, count)]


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
        self.state, self.port, self.error, self.board = 'disconnected', None, None, None
        self.segments, self.straight, self.distance = {}, {}, None
        self.lost = self.damaged = 0

    def connect(self, port, open_port=None):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise RuntimeError('The sensors are already connected')
            self._clear()
            self.state, self.port = 'connecting', port
            self.cancel = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(port, open_port or open_serial, self.cancel), daemon=True)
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
                if self.state == 'connecting' and time.monotonic() - began > 4:
                    raise RuntimeError('This port does not send sensor data. Choose the sensor receiver, or one segment board.')
        except Exception as exc:
            with self.lock:
                self.state, self.error = 'error', str(exc)
        finally:
            if stream:
                stream.close()
            self.stop_recording()

    def accept(self, line, now=None):
        now = time.monotonic() if now is None else now
        if line.startswith('SURGE-SENSORS,1,'):
            with self.lock:
                self.board = line.strip().split(',')[2]
                if self.state == 'connecting':
                    self.state = 'connected'
            return
        reading = parse(line)
        with self.lock:
            if reading is None:
                self.damaged += line[:2] in ('S,', 'D,')
                return
            if self.state == 'connecting':
                self.state = 'connected'
            if reading['kind'] == 'distance':
                self.distance = dict(reading, at=now)
            else:
                before = self.segments.get(reading['node'])
                if before and now - before['at'] < STALE_S:
                    self.lost += max(0, (reading['seq'] - before['seq']) % 256 - 1)  # 0: the same reading again
                self.segments[reading['node']] = dict(reading, at=now)
            if self.record:
                self.record.write(json.dumps(dict(reading, time=round(time.time(), 3))) + '\n')

    def set_straight(self):
        """Take the present pose as straight and level."""
        now = time.monotonic()
        with self.lock:
            ready = {n: s['quaternion'] for n, s in self.segments.items() if s['status'] & IMU_OK and now - s['at'] < STALE_S}
            if not ready:
                raise RuntimeError('No segment is sending its direction yet')
            self.straight = ready
        return len(ready)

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
            rows = []
            for node, name in enumerate(SEGMENTS):
                s = self.segments.get(node)
                if s is None:
                    rows.append(dict(node=node, name=name, state='missing'))
                    continue
                live, imu = now - s['at'] < STALE_S, bool(s['status'] & IMU_OK)
                rows.append(dict(node=node, name=name, state='live' if live else 'stale', age=round(now - s['at'], 1),
                                 imu=imu, can=bool(s['status'] & CAN_OK), pads=s['pads'], heat=s['heat'],
                                 hot=s['heat'] is not None and s['heat'] >= HOT_C, gyro=s['gyro'],
                                 turn=turned_since(s['quaternion'], self.straight[node]) if imu and node in self.straight else None))
            d = self.distance
            distance = None if d is None else dict(down=d['down'], forward=d['forward'], live=now - d['at'] < STALE_S)
            return dict(state=self.state, port=self.port, demo=self.port == DEMO, error=self.error, board=self.board,
                        segments=rows, distance=distance, straight=bool(self.straight), recording=bool(self.record),
                        lost=self.lost, damaged=self.damaged)

    close = disconnect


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
