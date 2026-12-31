"""Receiver text protocol. Only the matching firmware accepts the handshake.

No port is opened at import. Missing telemetry stays missing; it is never
replaced by a fabricated centre position. STOP requests torque disable.
"""
import math
import os
import time

GEN3_PROFILE = 'PROFILE,1,12,683,3413,gen3-12'
SENSOR_FIELDS = ('T', 'P', 'D', 'X', 'Y', 'Z', 'BMP', 'MPU')


class ST3215Interface:
    def __init__(self, num_motors=10, port=None, baudrate=115200):
        self.num_motors = num_motors
        self.port_name = port or os.environ.get("SURGE_PORT")
        self.baudrate = baudrate
        self.serial_port = None
        self.is_connected = False
        self.profile = None
        self.armed = False
        self.last_positions = {}  # commanded positions, NOT measured positions
        self.sensors = {}
        self.sensor_time = None
        self.health = {}  # servo id -> voltage in 0.1 V and temperature, refreshed while moving
        self._rx_buffer = b''

    def _send(self, command):
        packet = (command + "\n").encode("ascii")
        if self.serial_port.write(packet) != len(packet):
            raise OSError('Incomplete serial command write')

    def _sensor(self, line):
        if not line.startswith("T:"):
            return False
        try:
            fields = [part.split(':', 1) for part in line.split()]
            keys = tuple(key for key, _ in fields)
            values = {key: float(value) for key, value in fields}
        except ValueError:
            return True
        if keys in (('T',), SENSOR_FIELDS) and all(math.isfinite(value) for value in values.values()):
            if keys == ('T',) or (values['BMP'] in (0, 1) and values['MPU'] in (0, 1)):
                self.sensors = values
                self.sensor_time = time.monotonic()
        return True

    def _wait(self, prefix, timeout=0.35):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if b'\n' not in self._rx_buffer:
                self._rx_buffer += self.serial_port.readline()
            if len(self._rx_buffer) > 1024:
                self._rx_buffer = b''
                raise RuntimeError('Serial reply exceeds maximum length')
            if b'\n' not in self._rx_buffer:
                continue
            packet, self._rx_buffer = self._rx_buffer.split(b'\n', 1)
            line = packet.decode("ascii", errors="replace").strip()
            if line.startswith("ERR,"):
                self.armed = False
                raise RuntimeError(f"Receiver fault: {line}")
            if line == "STOP,WATCHDOG":
                self.armed = False
                if prefix != "OK,STOP":
                    raise RuntimeError("Receiver watchdog stopped motion")
                return line
            if self._sensor(line):
                continue
            if line.startswith(prefix):
                return line
        return None

    def connect(self):
        if not self.port_name:
            return False, "Select a serial port or set SURGE_PORT."
        try:
            import serial
            self.profile = None
            self.serial_port = serial.Serial()
            self.serial_port.port = self.port_name
            self.serial_port.baudrate = self.baudrate
            self.serial_port.timeout = 0.03
            self.serial_port.write_timeout = 0.2
            self.serial_port.dtr = False
            self.serial_port.rts = False
            self.serial_port.open()
            self._rx_buffer = b''
            # A board may still reset when USB opens. Retry the read-only handshake.
            for _ in range(6):
                self._send("HELLO")
                if self._wait("SURGE,2.1", 0.5):
                    self.is_connected = True
                    self.stop()
                    if self.num_motors == 12:
                        self._send('PROFILE')
                        profile = self._wait('PROFILE,')
                        if profile != GEN3_PROFILE:
                            detail = 'mismatch' if profile else 'unavailable on this receiver'
                            raise RuntimeError(f'Gen 3 receiver profile {detail}; 12-joint hardware is disabled')
                        self.profile = profile
                    return True, "Gen 3 connected; torque off"
            raise RuntimeError("No receiver handshake. Flash receiver_gen2_1 (and transmitter_gen2_1 for wireless).")
        except Exception as exc:
            if self.serial_port:
                self.serial_port.close()
            self.is_connected = False
            return False, str(exc)

    def start(self):
        if not self.is_connected:
            raise RuntimeError("Not connected")
        if self.num_motors == 12 and self.profile != GEN3_PROFILE:
            raise RuntimeError('Gen 3 receiver profile was not confirmed')
        self._send("RUN")
        if self._wait("OK,RUN") is None:
            raise RuntimeError("RUN was not acknowledged")
        self.armed = True

    def stop(self):
        self.armed = False
        if self.is_connected:
            self._send("STOP")
            if self._wait("OK,STOP") is None:
                raise RuntimeError("STOP not acknowledged; receiver watchdog expires after 750 ms without targets")

    def disconnect(self):
        try:
            if self.is_connected:
                self.stop()
        finally:
            if self.serial_port:
                self.serial_port.close()
            self.serial_port = None
            self.is_connected = False
            self.armed = False
            self.profile = None

    def write_positions(self, positions_dict, speed=600):
        if not self.is_connected or not self.armed:
            raise RuntimeError("Connect and RUN before sending targets")
        if not math.isfinite(float(speed)) or not 1 <= speed <= 3400:
            raise ValueError("speed must be 1..3400")
        parts = ["P"]
        for motor_id, target in positions_dict.items():
            if not 1 <= int(motor_id) <= self.num_motors or not math.isfinite(float(target)):
                raise ValueError("Invalid motor target")
            # ±120 degrees, matching the receiver.
            ticks = max(683, min(3413, int(target)))
            self.last_positions[motor_id] = ticks
            parts.append(f"{motor_id}:{ticks}:{int(speed)}")
        if len(parts) > 1:
            self._send(",".join(parts))

    def read_telemetry(self):
        if not self.is_connected:
            return {}
        self._send("T")
        line = self._wait("T,", 0.2)
        result = {i: {"valid": False, "load": None, "velocity": None, "position": None}
                  for i in range(1, self.num_motors + 1)}
        if line:
            for field in line[2:].split(","):
                try:
                    if field.startswith('V:'):
                        sid, voltage, temperature = map(int, field[2:].split(':'))
                        if sid in result:
                            self.health[sid] = dict(valid=True, voltage=voltage, temperature=temperature)
                        continue
                    sid, load, velocity, position = map(int, field.split(":"))
                    if sid in result and 0 <= position <= 4095:
                        result[sid] = {"valid": True, "load": load, "velocity": velocity, "position": position}
                except ValueError:
                    continue
        return result

    def read_diagnostics(self):
        if not self.is_connected:
            return {}
        self._send("D")
        line = self._wait("D,", 0.4)
        result = {i: {"valid": False, "reg8": None, "torque": None, "voltage": None, "temperature": None, "status": None}
                  for i in range(1, self.num_motors + 1)}
        if line:
            for field in line[2:].rstrip(",").split(","):
                if not field:
                    continue
                try:
                    parts = list(map(int, field.split(":")))
                    if len(parts) >= 6:
                        sid, reg8, torque, voltage, temp, status = parts[:6]
                        if sid in result:
                            result[sid] = {
                                "valid": reg8 != -1 and status == 0,
                                "reg8": reg8,
                                "torque": torque,
                                "voltage": voltage,
                                "temperature": temp,
                                "status": status
                            }
                except ValueError:
                    continue
        return result
