"""Finite Gen 3 jobs, live gait transitions, 
diagnostics, calibration concurrency, and firmware management.
Importing this module never opens serial ports.
"""
from bisect import bisect_left
from collections import deque
from contextlib import contextmanager
import copy
import functools
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import threading
import time

_p2 = Path(__file__).resolve().parents[2]
ROOT = _p2 if _p2.name == 'gen3-experimental-3d' else _p2 / 'gen3-experimental-3d'
spec = importlib.util.spec_from_file_location('surge_gen3_runner', ROOT / 'test_3d_snake.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
from gait import GAIT_ANGLE_LIMIT_DEG, NUM_JOINTS, JOINT_IDS, validate_map, validate_gait, validate_overrides, validate_pose, joint_wave, envelope, COUNTS_PER_RADIAN
from surge_control.data import calibration, gait_presets, pose_presets, run_journal
from surge_control.data.atomic_json import atomic_json
from surge_control.data.run_samples import RunSamples
from surge_control.data.gait_presets import DEFAULT_PRESETS
from surge_control.spatial_route import SpatialRoute
from surge_control.manual import ManualController, Localization
from surge_control.steering import joint_offsets, body_pose
from training import snake_caterpillar

SIM_DYNAMICS_BOUNDS = {
    'lateral_friction': (0.1, 2.0), 'anisotropic_x': (0.01, 1.0), 'slope_deg': (-15.0, 15.0),
    'delay': (0.0, 0.5), 'deadband': (0.0, 20.0), 'torque': (0.5, 5.0), 'mass_scale': (0.5, 2.0),
}

# MuJoCo is the only simulator here. The old PyBullet one runs alone in web_dashboard/old_pybullet.py.
SIMULATION_AVAILABLE = importlib.util.find_spec('mujoco') is not None
SIMULATION_UNAVAILABLE_MESSAGE = (
    'MuJoCo is not installed in the Python running this dashboard. Run: python -m pip install mujoco==3.11.0')

ALLOWED_FIRMWARE_ENVS = ('receiver_gen2_1', 'transmitter_gen2_1')


def locked(method):
    @functools.wraps(method)
    def call(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return call


class GaitMotionGenerator:
    """Monotonic continuous phase integration and smooth C^1 raised-cosine parameter transitions."""

    def __init__(self, config, initial_params, duration, ramp, overrides=None, *, speed_limit=3000,
                 motion_preset=None):
        self.config = config
        # Per-joint enable/gain/phase/bias; fixed for the run, validated with every live update.
        self.overrides = overrides
        self.duration = duration
        self.ramp = ramp
        self.speed_limit = speed_limit
        self.motion_preset = motion_preset
        self.applied_settings = copy.deepcopy(initial_params)
        self.pending_settings = None
        self.current_revision = 1
        self.last_request_id = None
        self.requests = {}
        self.phase = 0.0
        self.last_t = None
        self.transition = None
        self.lock = threading.Lock()
        self.manual = None
        self.manual_pose = None
        self.pitch_freq_ratio = 1.0

    def evaluate(self, t):
        with self.lock:
            dt = 0.0 if self.last_t is None else max(0.0, t - self.last_t)
            self.last_t = t
            if self.motion_preset == snake_caterpillar.STAGE:
                params = self.applied_settings
                return snake_caterpillar.targets(t, self.config, params['yaw'], params['pitch'],
                                                params['frequency'], self.duration, self.ramp), params

            if self.transition and self.transition['state'] == 'transitioning':
                tau = max(0.0, min(1.0, (t - self.transition['start_t']) / self.transition['duration']))
                w = (1.0 - math.cos(math.pi * tau)) / 2.0
                p_from = self.transition['from_settings']
                p_to = self.transition['to_settings']
                current_params = {
                    'yaw': p_from['yaw'] + (p_to['yaw'] - p_from['yaw']) * w,
                    'pitch': p_from['pitch'] + (p_to['pitch'] - p_from['pitch']) * w,
                    'bias': p_from['bias'] + (p_to['bias'] - p_from['bias']) * w,
                    'frequency': p_from['frequency'] + (p_to['frequency'] - p_from['frequency']) * w,
                    'lag': p_from['lag'] + (p_to['lag'] - p_from['lag']) * w,
                    'offset': p_from['offset'] + (p_to['offset'] - p_from['offset']) * w,
                    'speed': p_from['speed'] + (p_to['speed'] - p_from['speed']) * w,
                }
                ratio_from = self.transition.get('from_pitch_freq_ratio', self.pitch_freq_ratio)
                ratio_to = self.transition.get('to_pitch_freq_ratio', ratio_from)
                current_params['pitch_freq_ratio'] = ratio_from + (ratio_to - ratio_from) * w
                if tau >= 1.0:
                    self.applied_settings = copy.deepcopy(p_to)
                    self.pitch_freq_ratio = ratio_to
                    self.pending_settings = None
                    self.transition['state'] = 'applied'
            else:
                current_params = self.applied_settings

            if self.manual:
                current_params = self.manual.parameters(current_params, dt, self.manual_pose, t)
            # Monotonic phase integration
            self.phase += 2.0 * math.pi * current_params['frequency'] * dt

            scale = envelope(t, self.duration, self.ramp)
            indices = {"yaw": 0, "pitch": 0}
            targets = {}
            for j in self.config["joints"]:
                axis = j["axis"]
                k = indices[axis]
                indices[axis] += 1
                override = (self.overrides or {}).get(j["id"])
                center, amplitude = joint_wave(override, current_params['bias'] if axis == "yaw" else 0.0,
                                               current_params['yaw'] if axis == "yaw" else current_params['pitch'])
                shift = override['phase'] if override else 0.0
                if self.manual and self.manual.steer3d:
                    center += self.manual.steer3d.angle(j['id'])
                    amplitude *= self.manual.steer3d.wave_scale(j['id'])
                pitch_freq_ratio = current_params.get('pitch_freq_ratio', self.pitch_freq_ratio)
                wave_arg = (pitch_freq_ratio * (self.phase - k * current_params['lag']) + current_params['offset'] + shift) if axis == "pitch" else (self.phase - k * current_params['lag'] + shift)
                angle = scale * (center + amplitude * math.sin(wave_arg))
                if self.manual and self.manual.inspection:
                    angle = scale * (self.manual.head_y if j['id'] == 1 else self.manual.head_x if j['id'] == 2 else 0.)
                target = round(j["zero"] + j["sign"] * angle * COUNTS_PER_RADIAN)
                targets[j["id"]] = max(j["min"], min(j["max"], target))
            if self.manual:
                targets = self.manual.limit_targets(targets, self.config['joints'], current_params['speed'], t)
            return targets, current_params

    def request_update(self, request_id, expected_revision, candidate_settings, t_now, *,
                       next_pitch_ratio=None, minimum_transition=1.5):
        with self.lock:
            if self.motion_preset == snake_caterpillar.STAGE:
                raise ValueError('Stop the trained snake caterpillar run before changing the waveform')
            if not isinstance(candidate_settings, dict):
                raise ValueError('Live settings must be an object')
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
                raise ValueError('Invalid request ID')
            if request_id in self.requests:
                previous, result = self.requests[request_id]
                if previous != candidate_settings:
                    raise ValueError('Request ID reused with different settings')
                return dict(result, status='idempotent')
            if len(self.requests) >= 1000:
                raise ValueError('Update limit reached; start a new run')
            for key, fixed in (('duration', self.duration), ('ramp', self.ramp)):
                if key in candidate_settings and candidate_settings[key] != fixed:
                    raise ValueError(f'{key} is fixed for the active run')
            if set(candidate_settings) - {'yaw', 'pitch', 'bias', 'frequency', 'pitch_freq_ratio', 'lag', 'offset', 'speed', 'duration', 'ramp'}:
                raise ValueError('Unknown live setting')

            if expected_revision != self.current_revision:
                raise ValueError(f"Stale settings revision: current revision is {self.current_revision}, received {expected_revision}")

            if self.transition and self.transition['state'] == 'transitioning':
                raise ValueError('Wait for the current transition to finish')
            if self.duration is not None:
                remaining = self.duration - t_now
                if remaining <= self.ramp:
                    raise ValueError("Cannot update settings during final return/shutdown ramp")
                available = remaining - self.ramp
            else:
                available = 30.0

            candidate_deg = {
                'yaw': runner.number(candidate_settings.get('yaw', math.degrees(self.applied_settings['yaw'])), 'yaw', 0, GAIT_ANGLE_LIMIT_DEG),
                'pitch': runner.number(candidate_settings.get('pitch', math.degrees(self.applied_settings['pitch'])), 'pitch', 0, GAIT_ANGLE_LIMIT_DEG),
                'bias': runner.number(candidate_settings.get('bias', math.degrees(self.applied_settings['bias'])), 'bias', -GAIT_ANGLE_LIMIT_DEG, GAIT_ANGLE_LIMIT_DEG),
                'frequency': runner.number(candidate_settings.get('frequency', self.applied_settings['frequency']), 'frequency', -0.6, 0.6),
                'lag': runner.number(candidate_settings.get('lag', math.degrees(self.applied_settings['lag'])), 'lag', -360, 360),
                'offset': runner.number(candidate_settings.get('offset', math.degrees(self.applied_settings['offset'])), 'offset', -360, 360),
                'speed': runner.number(candidate_settings.get('speed', self.applied_settings['speed']), 'speed', 1, self.speed_limit)
            }
            candidate_rad = {
                'yaw': math.radians(candidate_deg['yaw']),
                'pitch': math.radians(candidate_deg['pitch']),
                'bias': math.radians(candidate_deg['bias']),
                'frequency': candidate_deg['frequency'],
                'lag': math.radians(candidate_deg['lag']),
                'offset': math.radians(candidate_deg['offset']),
                'speed': candidate_deg['speed']
            }

            # Validate candidate
            ratio = self.pitch_freq_ratio
            next_ratio = runner.number(candidate_settings.get(
                'pitch_freq_ratio', ratio if next_pitch_ratio is None else next_pitch_ratio
            ), 'pitch_freq_ratio', 0.5, 2.5)
            validate_gait(
                self.config,
                candidate_rad['yaw'], candidate_rad['pitch'], candidate_rad['bias'],
                candidate_rad['frequency'], candidate_rad['lag'], candidate_rad['offset'],
                self.duration, self.ramp, speed=candidate_rad['speed'], overrides=self.overrides,
                pitch_freq_ratio=next_ratio
            )

            old = self.applied_settings
            limit = min(old['speed'], candidate_rad['speed'])
            trans_duration = minimum_transition
            # Bound every derivative throughout the interpolation, including rotating downstream axes.
            def demand(seconds):
                rate = math.pi / (2 * seconds)
                env_rate = math.pi / (2 * self.ramp)
                oscillator_rate = 2 * math.pi * max(abs(old['frequency']), abs(candidate_rad['frequency']))
                phase_elapsed = t_now - self.last_t if self.last_t is not None else 0
                worst = 0.0
                indices = {'yaw': 0, 'pitch': 0}
                for joint in self.config['joints']:
                    axis = joint['axis']; k = indices[axis]; indices[axis] += 1
                    amplitude = max(old[axis], candidate_rad[axis])
                    bias = max(abs(old['bias']), abs(candidate_rad['bias'])) if axis == 'yaw' else 0
                    da = abs(candidate_rad[axis] - old[axis]) * rate
                    db = abs(candidate_rad['bias'] - old['bias']) * rate if axis == 'yaw' else 0
                    phase_rate = oscillator_rate + k * abs(candidate_rad['lag'] - old['lag']) * rate
                    if axis == 'pitch':
                        phase_rate *= max(ratio, next_ratio)
                        phase_rate += abs(candidate_rad['offset'] - old['offset']) * rate
                        if next_ratio != ratio:
                            phase_bound = abs(self.phase) + oscillator_rate * (seconds + max(0, phase_elapsed))
                            phase_bound += k * max(abs(old['lag']), abs(candidate_rad['lag']))
                            phase_rate += abs(next_ratio - ratio) * rate * phase_bound
                    override = (self.overrides or {}).get(joint['id'])
                    if override and not override['enabled']:
                        continue
                    gain = override['gain'] if override else 1.0
                    own_bias = abs(override['bias']) if override else 0.0
                    worst = max(worst, COUNTS_PER_RADIAN * (env_rate * (gain * (amplitude + bias) + own_bias) + gain * (da + db + amplitude * phase_rate)))
                return worst
            steps = range(math.floor((available - trans_duration) / .25) + 1)
            first_safe = bisect_left(steps, True, key=lambda step: demand(trans_duration + step * .25) <= limit)
            if first_safe == len(steps):
                raise ValueError('Transition speed demand exceeds available time and speed limit')
            trans_duration += first_safe * .25

            self.current_revision += 1
            self.last_request_id = request_id
            self.pending_settings = copy.deepcopy(candidate_rad)
            from_settings = self.applied_settings
            self.transition = {
                'start_t': t_now,
                'duration': trans_duration,
                'from_settings': copy.deepcopy(from_settings),
                'to_settings': copy.deepcopy(candidate_rad),
                'from_pitch_freq_ratio': ratio,
                'to_pitch_freq_ratio': next_ratio,
                'request_id': request_id,
                'revision': self.current_revision,
                'state': 'transitioning'
            }
            result = {'status': 'accepted', 'revision': self.current_revision,
                      'request_id': request_id, 'transition_duration': trans_duration}
            self.requests[request_id] = (copy.deepcopy(candidate_settings), result)
            return result


    def abort_transition(self):
        with self.lock:
            if self.transition and self.transition['state'] == 'transitioning':
                self.transition['state'] = 'aborted'
            self.pending_settings = None


class FirmwareManager:
    """Allowlisted PlatformIO builds; browser upload remains unavailable."""

    def __init__(self):
        self.lock = threading.Lock()
        self.active_job = None
        self.status = {
            'state': 'idle',
            'env': None,
            'log': [],
            'last_artifact': None,
            'error': None
        }

    def snapshot(self):
        with self.lock:
            res = copy.deepcopy(self.status)
            res['is_busy'] = self.active_job is not None and self.active_job.is_alive()
            return res

    def build(self, env):
        if env not in ALLOWED_FIRMWARE_ENVS:
            raise ValueError(f"Environment must be one of {ALLOWED_FIRMWARE_ENVS}")
        with self.lock:
            if self.active_job and self.active_job.is_alive():
                raise RuntimeError("Another firmware job is currently running")
            audit_file = ROOT / 'runs' / 'firmware_audit.jsonl'
            try:
                audit_file.parent.mkdir(exist_ok=True)
                with audit_file.open('a', encoding='utf-8') as f:
                    f.write(json.dumps({
                        'timestamp': time.time(),
                        'event': 'firmware_build',
                        'env': env,
                        'operator': 'local'
                    }) + '\n')
            except Exception:
                pass
            self.status = {
                'state': 'building',
                'env': env,
                'log': [f"Starting build for environment: {env} (shell=False)"],
                'last_artifact': None,
                'error': None
            }
            self.active_job = threading.Thread(target=self._run_build, args=(env,), daemon=True)
            self.active_job.start()

    def _run_build(self, env):
        try:
            cmd = [sys.executable, "-m", "platformio", "run", "-e", env]
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT.parents[1]),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                shell=False
            )
            try:
                output, _ = proc.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise RuntimeError('Firmware build exceeded 120 seconds; process stopped')
            with self.lock:
                self.status['log'].extend(output.splitlines()[-500:])
            if proc.returncode == 0:
                with self.lock:
                    self.status['state'] = 'build_success'
                    artifact = ROOT.parents[1] / '.pio' / 'build' / env / 'firmware.bin'
                    self.status['last_artifact'] = str(artifact) if artifact.is_file() else None
                    self.status['log'].append(f"Build succeeded for {env}.")
            else:
                with self.lock:
                    self.status['state'] = 'build_error'
                    self.status['error'] = f"Build failed with exit code {proc.returncode}"
                    self.status['log'].append(self.status['error'])
        except Exception as exc:
            with self.lock:
                self.status['state'] = 'build_error'
                self.status['error'] = str(exc)
                self.status['log'].append(f"Build exception: {exc}")

    def upload(self, env, port, mock=True):
        raise ValueError('Firmware upload unavailable; no serial port opened or flash written')


class Gen3Control:
    def __init__(self, lock, map_path=ROOT / 'joint_map.json', hardware_factory=None):
        self.lock = lock
        self.io_lock = threading.Lock()
        self.map_path = Path(map_path)
        self.hardware_factory = hardware_factory or functools.partial(runner.ST3215Interface, num_motors=NUM_JOINTS)
        self.thread = None
        self.cancel = threading.Event()
        self.firmware = FirmwareManager()
        self.motion_generator = None
        self.residual_policy = None
        self.goal_policy = None
        self.body_reading = None  # simulated body sensors of the active run
        self.path_brain = None
        self.simulation_dynamics = None
        self.pending_simulation_dynamics = None
        self.manual = None
        self.localization = Localization()
        self.simulation_route = None
        self.simulation = None
        self.simulation_thread = None
        self.simulation_revision = None
        self.simulation_disconnect_requested = False
        self.active_run_id = None
        self.run_stamp = 0
        self.active_run_log = None
        self.start_requests = {}
        self.start_run_ids = {}
        self.last_diagnostic = None
        self.motor_health = None  # voltages reported during a run
        self.job_started = None
        self.feedback_sample = -math.inf
        self.state = dict(
            busy=False,
            elapsed_seconds=0,
            motion_duration=None,
            status='Idle; no connection',
            telemetry={},
            tracking=None,
            bus=None,
            simulation_links=None,
            simulation_poses=None,
            simulation_head=None,
            simulation_route=None,
            simulation_state='disconnected',
            simulation_error=None,
            simulation_engine=None,
            simulation_scene=None,
            stage='idle',
            log=None,
            execution=None,
            run_id=None,
            active_settings=None,
            pending_settings=None,
            settings_revision=1,
            transition_state='idle',
            controller=None,
            server_time=time.time()
        )

    def snapshot(self):
        with self.lock:
            # Build immutable view: copy only top-level keys, avoid deep-copying telemetry
            state_view = self.state
            route = state_view.get('simulation_route')
            if isinstance(route, dict) and isinstance(route.get('actual_path'), list) and len(route['actual_path']) > 500:
                state_view = dict(state_view, simulation_route=dict(route, actual_path=route['actual_path'][-500:]))

            telem = state_view.get('telemetry') or {}
            # Shallow copy telemetry dict; rows are frozen on publish (deque -> list) so safe to share
            snap = dict(state_view)
            snap['telemetry'] = {
                mid: dict(row, error_history=list(row['error_history']) if isinstance(row.get('error_history'), deque) else row.get('error_history', ()))
                for mid, row in telem.items()
            }
            for key in ('bus', 'tracking', 'active_settings', 'pending_settings', 'controller'):
                if snap.get(key) is not None:
                    snap[key] = dict(snap[key])
            if snap['busy'] and self.job_started is not None and snap.get('stage') not in ('align', 'motion', 'settle'):
                snap['elapsed_seconds'] = max(0, time.monotonic() - self.job_started)
            snap['firmware'] = self.firmware.snapshot()
            snap['diagnostic'] = self.last_diagnostic  # already frozen snapshot
            snap['server_time'] = time.time()
            snap['simulation_available'] = SIMULATION_AVAILABLE
            return snap

    def battery_snapshot(self):
        with self.lock:
            # Whichever is newer: the stopped diagnostic or the voltages sent along during a run.
            diagnostic = max((d for d in (self.last_diagnostic, self.motor_health) if d), key=lambda d: d.get('timestamp') or 0, default={})
            voltages = [row['voltage'] / 10 for row in diagnostic.get('servos', {}).values()
                        if row.get('valid') and type(row.get('voltage')) in (int, float)
                        and math.isfinite(row['voltage']) and 0 < row['voltage'] <= 255]
            sampled_at = diagnostic.get('timestamp')
            age = max(0, time.time() - sampled_at) if sampled_at is not None else None
            voltage = min(voltages) if voltages else None  # each motor may have its own battery; the weakest one counts
            return dict(
                chemistry='LiPo', cells=3, capacity_mah=2200,
                percent=max(0, min(100, round((voltage - 11.1) / 1.5 * 100))) if voltage is not None else None,
                voltage=round(voltage, 2) if voltage is not None else None,
                sample_count=len(voltages), sampled_at=sampled_at,
                age_s=round(age, 1) if age is not None else None,
                state='unavailable' if voltage is None or age is None else 'stale' if age > 30 else 'fresh'
            )

    def get_map_revision(self):
        return calibration.revision(self.map_path)

    def load_map_with_revision(self):
        with self.lock:
            rev = self.get_map_revision()
            config = runner.load_map(self.map_path)
            return {'config': config, 'revision': rev}

    @locked
    def save_map(self, config, expected_revision=None):
        validate_map(config)
        if self.state['busy'] or self.firmware.snapshot()['is_busy']:
            raise RuntimeError('Stop the Gen 3 job before saving calibration')

        calibration.save(self.map_path, config, expected_revision, 'local')

    @staticmethod
    def _scene(environment, difficulty, seed):
        from physics.scenes import make_scene
        return make_scene(environment, difficulty, seed)

    def _publish_scene(self, scene):
        self.state['simulation_engine'] = 'mujoco'
        self.state['simulation_scene'] = scene and {k: scene[k] for k in ('name', 'label', 'difficulty', 'seed', 'goal')}
        if scene:
            # Show the robot where it will start.
            self.state.update(simulation_poses=self.simulation.link_poses(), simulation_links=self.simulation.link_positions(),
                              simulation_head=self.simulation.head_pose())

    @locked
    def simulated_sensors(self):
        """Readings of the simulated sensor boards, or None without a simulation."""
        iface = self.simulation
        if iface is None or not hasattr(iface, 'body_readings'):
            return None
        if self.state['busy']:
            return self.body_reading
        iface.sensors.read(iface.data.qpos[None], iface.data.qvel[None], iface.data.sensordata[None])
        return iface.sensors.now

    @locked
    def simulation_scene(self):
        """Obstacles for the viewport, or None when nothing is connected."""
        scene = getattr(self.simulation, 'scene', None)
        if scene is None:
            return None
        from physics.scenes import visual
        return visual(scene)

    @locked
    def set_environment(self, environment, difficulty, seed):
        if self.state['busy']:
            raise RuntimeError('Stop the active run before changing the environment')
        if self.state['simulation_state'] != 'connected':
            raise RuntimeError('Connect the simulation before choosing an environment')
        self.simulation.scene = self._scene(environment, difficulty, seed)
        self.simulation.reset()
        self._publish_scene(self.simulation.scene)

    @locked
    def connect_simulation(self, environment='tile', difficulty=.3, seed=0):
        scene = self._scene(environment, difficulty, seed)
        if self.state['busy'] or self.firmware.snapshot()['is_busy']:
            raise RuntimeError('Stop the active job before connecting simulation')
        if self.state['simulation_state'] in ('connecting', 'connected', 'running', 'disconnecting'):
            raise RuntimeError('Simulation is already connected or changing state')
        config = runner.load_map(self.map_path)
        revision = self.get_map_revision()
        self.cancel.clear()
        self.simulation_disconnect_requested = False
        self.state.update(simulation_state='connecting', simulation_error=None)

        def connect():
            iface = None
            cancelled = False
            try:
                from physics.mujoco_sim import MujocoSimulation
                iface = MujocoSimulation(config, scene)
                ok, message = iface.connect()
                if not ok:
                    raise RuntimeError(message)
                with self.lock:
                    if not self.cancel.is_set() and not self.simulation_disconnect_requested:
                        self.simulation = iface
                        self.simulation_revision = revision
                        self.state.update(simulation_state='connected', simulation_error=None)
                        self._publish_scene(scene)
                        iface = None
                    else:
                        cancelled = True
                        self.state['simulation_state'] = 'disconnecting'
            except Exception as exc:
                message = SIMULATION_UNAVAILABLE_MESSAGE if isinstance(exc, ModuleNotFoundError) else str(exc)
                with self.lock:
                    self.state.update(simulation_state='error', simulation_error=message)
            finally:
                if iface is not None:
                    try:
                        iface.disconnect()
                        if cancelled:
                            with self.lock:
                                self.state.update(simulation_state='disconnected', simulation_error=None)
                    except Exception as exc:
                        with self.lock:
                            self.state.update(simulation_state='error', simulation_error=f'Simulation cleanup failed: {exc}')
        self.simulation_thread = threading.Thread(target=connect, daemon=True)
        self.simulation_thread.start()

    @locked
    def disconnect_simulation(self):
        if self.state['simulation_state'] in ('connecting', 'running'):
            self.simulation_disconnect_requested = True
            self.cancel.set()
            self.state['simulation_state'] = 'disconnecting'
            if self.state['busy']:
                self.stop()
            return
        if self.state['simulation_state'] == 'disconnecting':
            return
        iface, self.simulation = self.simulation, None
        self.simulation_revision = None
        try:
            if iface is not None:
                iface.disconnect()
        except Exception as exc:
            self.state.update(simulation_state='error', simulation_error=str(exc))
            raise RuntimeError('Simulation disconnect failed') from exc
        self.state.update(simulation_state='disconnected', simulation_error=None, simulation_links=None,
                          simulation_poses=None, simulation_head=None)

    @locked
    def start(self, data):
        if not isinstance(data, dict):
            raise ValueError('Job settings must be an object')
        request_id = data.get('request_id')
        if request_id is not None and (not isinstance(request_id, str) or not 1 <= len(request_id) <= 128):
            raise ValueError('request_id must be a string of 1..128 characters')
        key = request_id
        if request_id and key in self.start_requests:
            if self.start_requests[key] != data:
                raise ValueError('Request ID was reused with different settings')
            return self.start_run_ids[key]
        if self.state['busy']:
            raise RuntimeError('A Gen 3 job already owns the connection')
        if self.firmware.snapshot()['is_busy']:
            raise RuntimeError('Firmware maintenance owns the controller')

        mode = data.get('mode', 'read')
        execution = data.get('execution', 'preview')
        motion_preset = data.get('motion_preset')
        trained_params = None
        if motion_preset is not None:
            if motion_preset != snake_caterpillar.STAGE or mode != 'gait':
                raise ValueError('Unknown motion preset')
            if 'controller' in data or 'simulation_path' in data or data.get('closed_loop') or data.get('joints'):
                raise ValueError('Snake caterpillar runs as a standalone trained gait')
            trained_params = gait_presets.trained_caterpillar(self.map_path.parent / 'runs')
        if execution == 'hardware' and self.io_lock.locked():
            raise RuntimeError('Gen 3 diagnostics own the connection')
        if execution != 'simulation' and data.get('closed_loop'):
            raise ValueError('Experimental closed-loop policies require simulation')
        manual = None
        if 'controller' in data:
            if mode != 'gait' or data.get('joints') or 'simulation_path' in data:
                raise ValueError('Controller requires a shared gait without joint overrides or a second route')
            manual = ManualController(data['controller'])
            if 'steering_sign' not in data['controller']:
                manual.steering_sign = -1
            manual.update(data.get('input'))
            manual.check()
            if manual.assist != 'manual' and execution != 'simulation':
                if execution != 'hardware' or not manual.verified or 'steering_sign' not in data['controller']:
                    raise ValueError('Navigation requires simulation or verified external localization and steering sign')
                self.localization.pose()
        if mode not in ('read', 'jog', 'gait', 'pose', 'center', 'align') or execution not in ('preview', 'simulation', 'hardware'):
            raise ValueError('Select read, jog, gait, pose, center, or align and a valid execution mode')
        route = None
        if 'simulation_path' in data:
            if execution != 'simulation' or mode != 'gait':
                raise ValueError('Routes are only supported for simulation gait jobs')
            route = SpatialRoute(data['simulation_path'])
        if self.state['simulation_state'] in ('connecting', 'disconnecting'):
            raise RuntimeError('Wait for the simulation connection to finish changing')
        if execution == 'simulation' and 'simulation_tracking' not in data:
            raise ValueError('Verify simulation tracking limits before starting')
        if 'simulation_tracking' in data and (execution != 'simulation' or mode not in ('gait', 'pose')):
            raise ValueError('Simulation tracking settings are only valid for simulation gait or pose jobs')
        if execution == 'simulation':
            if self.state['simulation_state'] != 'connected' or self.simulation is None:
                raise RuntimeError('Connect the simulation engine before starting')
            if self.simulation_revision != self.get_map_revision():
                raise RuntimeError('The joint map changed; disconnect and reconnect the simulation engine')
        if mode in ('read', 'jog', 'center', 'align') and execution != 'hardware':
            raise ValueError(f'{mode.capitalize()} requires hardware execution')

        port = data.get('port', '')
        if execution == 'hardware' and (not isinstance(port, str) or not port.strip() or len(port) > 128):
            raise ValueError('Select the transmitter serial port')

        raw_duration = data.get('duration')
        duration = None if raw_duration is None else runner.number(raw_duration, 'duration', 2, 300)
        ramp = runner.number(data.get('ramp', 2), 'ramp', 1, 30)
        sid, ticks, values = None, 0, None
        run_speed = runner.number(data.get('speed', 500), 'speed', 1, 3000)
        if mode not in ('gait', 'pose') and run_speed not in (100, 500):
            raise ValueError('Commissioning actions use default speed')
        self.motion_generator = None
        self.goal_policy = self.body_reading = None
        self.pose_targets = None
        self.joint_overrides = None
        if data.get('goal_policy') is not None:
            if execution != 'simulation' or mode != 'gait' or getattr(self.simulation, 'engine', None) != 'mujoco':
                raise ValueError('Learned policies run only in the MuJoCo simulation')
            if manual or route or motion_preset or data.get('closed_loop'):
                raise ValueError('A learned policy runs on its own; clear the route and controller first')
            from training.goal_policy import GoalPolicy
            self.goal_policy = GoalPolicy(data['goal_policy'], self.map_path.parent / 'training' / 'policies')

        def apply_simulation_tracking(config):
            if 'simulation_tracking' in data:
                tracking = data['simulation_tracking']
                if not isinstance(tracking, dict) or set(tracking) != {'tracking_error', 'tracking_timeout', 'verified'} or tracking['verified'] is not True:
                    raise ValueError('Verify both simulation tracking settings before starting')
                config['tracking_error'] = runner.number(tracking['tracking_error'], 'tracking_error', 1, 796)
                config['tracking_timeout'] = runner.number(tracking['tracking_timeout'], 'tracking_timeout', .1, 2)

        if mode == 'jog':
            sid = data.get('id')
            ticks = data.get('ticks')
            if type(sid) is not int or sid not in JOINT_IDS or type(ticks) is not int or not 1 <= abs(ticks) <= 57:
                raise ValueError(f'Jog requires ID 1–{NUM_JOINTS} and nonzero ticks between -57 and 57')
            config = dict(speed=100, tracking_error=25, tracking_timeout=.5)
        elif mode == 'center':
            sid = data.get('id')
            if type(sid) is not int or sid not in JOINT_IDS or not data.get('free_shaft'):
                raise ValueError(f'Centering requires single ID 1..{NUM_JOINTS} and explicit free_shaft confirmation')
            config = dict(speed=100, tracking_error=25, tracking_timeout=.5)
        elif mode == 'align':
            config = runner.load_map(self.map_path)
            values = None
        elif mode == 'gait':
            config = runner.load_map(self.map_path, require_calibrated=execution == 'hardware')
            apply_simulation_tracking(config)
            overrides = validate_overrides(data.get('joints'))
            fields = [('yaw', 5, 0, GAIT_ANGLE_LIMIT_DEG), ('pitch', 5, 0, GAIT_ANGLE_LIMIT_DEG), ('bias', 0, -GAIT_ANGLE_LIMIT_DEG, GAIT_ANGLE_LIMIT_DEG),
                      ('frequency', .1, -.6, .6), ('lag', 90, -360, 360), ('offset', 90, -360, 360)]
            waveform = data if trained_params is None else trained_params
            numbers = [runner.number(waveform.get(k, default), k, low, high) for k, default, low, high in fields]
            speed_limit = min(3000, config['speed']) if execution == 'hardware' else 3000
            run_speed = runner.number(run_speed, 'speed', 1, speed_limit)
            pitch_freq_ratio = runner.number(data.get('pitch_freq_ratio', 1.0), 'pitch_freq_ratio', 0.5, 2.5)
            values = tuple(v if i == 3 else math.radians(v) for i, v in enumerate(numbers)) + (duration, ramp)
            runner.validate_gait(config, *values, speed=run_speed, overrides=overrides, pitch_freq_ratio=pitch_freq_ratio)
            if trained_params is not None:
                if snake_caterpillar.peak_speed(config, values[0], values[1], values[3], ramp) > run_speed:
                    raise ValueError('Speed is too low for the trained snake caterpillar wave')
                # Each localized pulse reaches its full command at some point in a run.
                for joint in config['joints']:
                    angle = values[0] if joint['axis'] == 'yaw' else -values[1]
                    target = round(joint['zero'] + joint['sign'] * angle * COUNTS_PER_RADIAN)
                    if not joint['min'] <= target <= joint['max']:
                        raise ValueError(f"Snake caterpillar exceeds joint {joint['id']} limits")
            self.joint_overrides = data.get('joints') or None

            # Initialize live motion generator
            initial_rad = {
                'yaw': values[0],
                'pitch': values[1],
                'bias': values[2],
                'frequency': values[3],
                'lag': values[4],
                'offset': values[5],
                'speed': run_speed
            }
            if execution == 'simulation' and isinstance(data.get('simulation_dynamics'), dict):
                dyn = data['simulation_dynamics']
                self.simulation_dynamics = {
                    k: runner.number(dyn[k], k, lo, hi)
                    for k, (lo, hi) in SIM_DYNAMICS_BOUNDS.items() if k in dyn
                }
            else:
                self.simulation_dynamics = None
            if execution == 'simulation' and trained_params is not None:
                dynamics = self.simulation_dynamics or {}
                dynamics['torque'] = min(dynamics.get('torque', snake_caterpillar.TORQUE_CAP_NM),
                                         snake_caterpillar.TORQUE_CAP_NM)
                self.simulation_dynamics = dynamics
            self.motion_generator = GaitMotionGenerator(config, initial_rad, duration, ramp, overrides,
                                                        speed_limit=speed_limit, motion_preset=motion_preset)
            self.motion_generator.pitch_freq_ratio = pitch_freq_ratio
            self.motion_generator.manual = manual
            if data.get('closed_loop'):
                from training.closed_loop import load_any_policy
                self.residual_policy = load_any_policy(self.map_path.parent / 'training')
            else:
                self.residual_policy = None
            if route is not None and data.get('autonomous_brain') is True:
                from training.autonomous_brain import PathGaitBrain
                self.path_brain = PathGaitBrain(self.map_path.parent / 'training' / 'repertoire.json')
            else:
                self.path_brain = None
            if manual and manual.steering == '3d':
                if execution == 'hardware':
                    raise ValueError('3D Motions steering is simulation and dry-run only until trialled on the robot')
                manual.attach_steering(config['joints'], joint_offsets(config['joints']))
        elif mode == 'pose':
            # Every joint goes to its own angle, holds for `duration`, then returns to neutral.
            if 'expected_map_revision' in data and data['expected_map_revision'] != self.get_map_revision():
                raise ValueError('Calibration changed; reload the map and solve the pose again')
            config = runner.load_map(self.map_path, require_calibrated=execution == 'hardware')
            apply_simulation_tracking(config)
            self.pose_targets = validate_pose(config, data.get('pose'))
        else:
            config = None

        if request_id:
            # Keep the most recent 1,000 starts as the retry window.
            if len(self.start_requests) >= 1000:
                oldest = next(iter(self.start_requests))
                del self.start_requests[oldest]
                self.start_run_ids.pop(oldest, None)
            self.start_requests[key] = copy.deepcopy(data)
        self.manual = manual
        self.simulation_route = route
        self.cancel.clear()
        self.pending_simulation_dynamics = None
        self.run_stamp = max(time.time_ns(), self.run_stamp + 1)
        self.active_run_id = f"web-{self.run_stamp}"
        self.active_run_log = self.map_path.parent / 'runs' / f'{self.active_run_id}.json'
        if request_id:
            self.start_run_ids[request_id] = self.active_run_id
        self.job_started = time.monotonic()
        self.feedback_sample = -math.inf
        self.state.update(
            busy=True,
            elapsed_seconds=0,
            motion_duration=duration if mode != 'read' else None,
            status='Starting',
            telemetry={},
            feedback_at=None,
            torque_off_confirmed=None,
            brain=None,
            tracking=None,
            bus=None,
            simulation_links=None,
            simulation_poses=None,
            simulation_head=None,
            simulation_route=route.snapshot() if route else None,
            stage='starting',
            log=None,
            execution=execution,
            run_id=self.active_run_id,
            active_settings=(dict({k: math.degrees(v) if k in ('yaw', 'pitch', 'bias', 'lag', 'offset') else v
                                   for k, v in initial_rad.items()}, duration=duration, ramp=ramp,
                                  pitch_freq_ratio=pitch_freq_ratio,
                                  **({'motion_preset': motion_preset} if motion_preset else {}))
                             if mode == 'gait' else None),
            pending_settings=None,
            settings_revision=1,
            transition_state='idle'
        )
        self.state['controller'] = manual.snapshot() if manual else None
        if execution == 'simulation':
            self.state['simulation_state'] = 'running'
        self.thread = threading.Thread(
            target=self._run,
            args=(mode, execution, port, config, values, duration, ramp, run_speed, sid, ticks),
            daemon=True
        )
        self.thread.start()
        return self.active_run_id

    @locked
    def tune_simulation(self, run_id, settings):
        if (not self.state['busy'] or self.state.get('execution') != 'simulation'
                or run_id != self.active_run_id or self.cancel.is_set() or not self.motion_generator):
            raise RuntimeError('No active simulation gait to tune')
        if not isinstance(settings, dict) or not settings or settings.keys() - SIM_DYNAMICS_BOUNDS.keys():
            raise ValueError('Choose valid simulation physics settings')
        values = {key: runner.number(value, key, *SIM_DYNAMICS_BOUNDS[key]) for key, value in settings.items()}
        if 'torque' in values and self.motion_generator.motion_preset == snake_caterpillar.STAGE:
            values['torque'] = min(values['torque'], snake_caterpillar.TORQUE_CAP_NM)
        self.pending_simulation_dynamics = {**(self.pending_simulation_dynamics or {}), **values}

    def live_apply(self, candidate_settings, expected_revision, request_id):
        with self.lock:
            if self.cancel.is_set() or not self.state['busy'] or not self.motion_generator:
                raise RuntimeError("No active gait motion job to update")
            if self.manual:
                raise RuntimeError('Stop controller motion before using live Apply')

            t_now = self.motion_generator.last_t or 0.0
            res = self.motion_generator.request_update(request_id, expected_revision, candidate_settings, t_now)

            if res['status'] == 'idempotent':
                return res
            self.state['pending_settings'] = copy.deepcopy(candidate_settings)
            self.state['settings_revision'] = self.motion_generator.current_revision
            self.state['transition_state'] = 'transitioning'

            if self.active_run_log:
                try:
                    with self.active_run_log.with_suffix('.events.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(dict(event='accepted', operator='local', elapsed=t_now, settings=candidate_settings, **res)) + '\n')
                except OSError as exc:
                    self.stop()
                    raise RuntimeError('Update logging failed; Stop requested') from exc
            return res

    @locked
    def controller_input(self, data):
        if not self.state['busy'] or self.cancel.is_set() or not self.manual:
            raise RuntimeError('No active controller job')
        if data.get('run_id') != self.active_run_id:
            raise ValueError('Current controller run_id required')
        if data.get('deadman') is False:
            self.manual.input['deadman'] = False
            self.stop()
            self.state['controller'] = self.manual.snapshot()
            return self.state['controller']
        self.manual.update(data)
        self.state['controller'] = self.manual.snapshot()
        return self.state['controller']

    @locked
    def set_simulation_paused(self, run_id, paused):
        if type(paused) is not bool or not isinstance(run_id, str):
            raise ValueError('A run_id and boolean paused value are required')
        if (run_id != self.state.get('run_id') or not self.state['busy'] or
                self.state['execution'] != 'simulation' or self.state['stage'] not in ('motion', 'settle') or
                self.manual is not None or self.cancel.is_set()):
            raise RuntimeError('Start a dashboard simulation gait before pausing or resuming')
        self.state.update(simulation_paused=paused, status='Paused' if paused else 'Running')

    def stop(self):
        self.cancel.set()
        if self.motion_generator:
            self.motion_generator.abort_transition()
        if self.active_run_log:
            try:
                t_now = max(0.0, time.monotonic() - (self.job_started or time.monotonic()))
                with self.active_run_log.with_suffix('.events.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(event='stop', operator='local', elapsed=t_now)) + '\n')
            except Exception:
                pass
        if self.state['busy']:
            self.state['status'] = 'Stop requested; waiting for torque-off cleanup'

    @contextmanager
    def diagnostic_connection(self, port):
        with self.lock:
            if self.state['busy'] or self.firmware.snapshot()['is_busy']:
                raise RuntimeError('Stop active motion and firmware jobs before accessing diagnostics')
            if not isinstance(port, str) or not port.strip():
                raise ValueError('Select a valid transmitter serial port')
            if not self.io_lock.acquire(blocking=False):
                raise RuntimeError('Gen 3 diagnostics already own the connection')
        try:
            iface = self.hardware_factory(port=port)
            try:
                ok, message = iface.connect()
                if not ok:
                    raise RuntimeError(message)
                yield iface
            finally:
                iface.disconnect()
        finally:
            self.io_lock.release()

    def read_diagnostics(self, port, sample_telemetry=False):
        telemetry = None
        with self.diagnostic_connection(port) as iface:
            if sample_telemetry:
                started = time.monotonic()
                telemetry = iface.read_telemetry()
                latency = time.monotonic() - started
                if latency > runner.MAX_GAP:
                    raise RuntimeError('Telemetry deadline exceeded')
                for motor in JOINT_IDS:
                    row = telemetry.get(motor, {})
                    position = row.get('position')
                    row['valid'] = bool(row.get('valid')) and type(position) is int and 0 <= position <= 4095
                    telemetry[motor] = row
                sampled_at = time.time()
            diag_snapshot = {'timestamp': time.time(), 'port': port, 'servos': iface.read_diagnostics()}
        with self.lock:
            if telemetry is not None and not self.state['busy'] and sampled_at >= (self.state.get('feedback_at') or 0):
                previous = self.state.get('bus') or {}
                interval = sampled_at - previous['at'] if previous.get('port') == port and previous.get('kind') == 'idle' else None
                self.state.update(telemetry=telemetry, feedback_at=sampled_at,
                                  bus=dict(port=port, at=sampled_at, latency_ms=round(latency * 1000, 1),
                                           interval_s=interval, kind='idle'))
            self.last_diagnostic = diag_snapshot
            return self.last_diagnostic

    def capture_pose(self, port):
        with self.diagnostic_connection(port) as iface:
            config = runner.load_map(self.map_path)
            started = time.monotonic()
            telemetry = iface.read_telemetry()
            if time.monotonic() - started > runner.MAX_GAP:
                raise RuntimeError('Telemetry deadline exceeded; capture again')
        pose = {}
        for joint in config['joints']:
            row = telemetry.get(joint['id'], {})
            position = row.get('position')
            if not row.get('valid') or type(position) is not int or not 0 <= position <= 4095:
                raise ValueError(f"Joint {joint['id']} has missing or invalid feedback; capture again")
            if not joint['min'] <= position <= joint['max']:
                raise ValueError(f"Joint {joint['id']} is outside its calibrated limits")
            pose[str(joint['id'])] = joint['sign'] * (position - joint['zero']) * 360 / 4096
        return dict(pose=pose, joints=config['joints'])

    @locked
    def get_pose_presets(self):
        return pose_presets.load(self.map_path.parent / 'runs')

    @locked
    def save_pose_preset(self, data):
        name = data.get('name')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError('Pose name must be 1 to 80 characters')
        config = runner.load_map(self.map_path)
        if data.get('joints') != config['joints']:
            raise ValueError('Joint calibration changed; capture the pose again')
        pose = data.get('pose')
        if not isinstance(pose, dict) or set(pose) != {str(j['id']) for j in config['joints']}:
            raise ValueError('A complete pose for every joint is required')
        validate_pose(config, pose)
        return pose_presets.save(self.map_path.parent / 'runs', name, data, pose, config['joints'])

    def _run(self, mode, execution, port, config, values, duration, ramp, run_speed, sid, ticks):
        iface = self.simulation if execution == 'simulation' else None
        failed = False
        status = 'Completed; torque off'
        log = self.active_run_log
        self.active_run_log = log
        owner = self

        job_config = copy.deepcopy(config) if config is not None else {}
        if config is not None:
            job_config['speed'] = run_speed

        if self.motion_generator:
            if self.residual_policy is not None and execution != 'preview':
                from training.closed_loop import _pitch_from_quat
                from training.gait_evaluator import _roll_from_quat
            else:
                _pitch_from_quat = _roll_from_quat = None

            def target_at(t):
                if execution == 'simulation' and self.pending_simulation_dynamics:
                    with self.lock:
                        settings, self.pending_simulation_dynamics = self.pending_simulation_dynamics, None
                    iface.blend_dynamics(settings)
                if self.manual:
                    with self.lock:
                        self.manual.check()
                        if self.manual.assist != 'manual':
                            if execution == 'simulation':
                                head = self.state['simulation_head'] or iface.head_pose()
                                pose = dict(x=head['position'][0], y=head['position'][1], yaw=head['yaw'])
                            else:
                                pose = self.localization.pose()
                            self.motion_generator.manual_pose = pose
                        if self.manual.steer3d and execution == 'simulation':
                            self.manual.pose3d = body_pose(self.state['simulation_poses'] or iface.link_poses())
                        if execution != 'preview':
                            age = time.monotonic() - self.feedback_sample
                            self.manual.feedback(self.state['telemetry'] if age <= .5 else {}, job_config['tracking_error'], runner.PERIOD)
                if execution == 'simulation' and self.simulation_route:
                    head_pose = self.state['simulation_head'] or iface.head_pose()
                    self.simulation_route.update(head_pose, t)
                    if self.simulation_route.state in ('completed', 'stalled'):
                        raise InterruptedError(f'Route {self.simulation_route.state}')
                    if self.path_brain is not None:
                        brain_status = self.path_brain.step(self.simulation_route, head_pose, t, job_config, self.motion_generator)
                        with self.lock:
                            self.state['brain'] = brain_status
                            self.state['settings_revision'] = self.motion_generator.current_revision
                if self.goal_policy is not None:
                    head, tail = iface.ends()
                    goal = iface.scene['goal']
                    if math.dist(goal, [(h + b) / 2 for h, b in zip(head, tail)]) < .15:
                        raise InterruptedError('Goal reached')
                    with self.lock:
                        targets = self.goal_policy.targets(t, job_config, self.state['telemetry'], head, tail, goal, iface.body_readings())
                        self.state['brain'] = self.goal_policy.playing
                        if duration is not None and t > duration - ramp:  # fade out like a gait, so the robot ends straight
                            fade = envelope(t, duration, ramp)
                            zero = {j['id']: j['zero'] for j in job_config['joints']}
                            targets = {sid: round(zero[sid] + fade * (count - zero[sid])) for sid, count in targets.items()}
                        return targets
                with self.lock:
                    targets, current_params = self.motion_generator.evaluate(t)
                if self.manual:
                    with self.lock:
                        self.state['controller'] = self.manual.snapshot()
                job_config['speed'] = current_params['speed']
                if execution == 'simulation' and self.simulation_route:
                    targets = self.simulation_route.targets(targets, job_config, envelope(t, duration, ramp))
                if self.residual_policy is not None and execution != 'preview':
                    with self.lock:
                        age = time.monotonic() - self.feedback_sample
                        telem = self.state['telemetry']
                        if age > 0.5 or any(not telem.get(j, {}).get('valid') or telem[j].get('velocity') is None for j in JOINT_IDS):
                            return targets
                        measured_pos = {j: float(telem[j]['position']) for j in JOINT_IDS}
                        measured_vel = {j: float(telem[j]['velocity']) for j in JOINT_IDS}
                    roll_rad, pitch_rad = 0.0, 0.0
                    if execution == 'simulation':
                        q = (self.state['simulation_head'] or iface.head_pose())['quaternion']
                        roll_rad, pitch_rad = _roll_from_quat(q), _pitch_from_quat(q)
                        head_yaw = (self.state['simulation_head'] or iface.head_pose())['yaw']
                        previous = getattr(self.residual_policy, 'heading', None)
                        if previous and 0 < t - previous[0] < .5:
                            turned = (head_yaw - previous[1] + math.pi) % (2 * math.pi) - math.pi
                            self.residual_policy.yaw_rate = turned / (t - previous[0])
                        self.residual_policy.heading = (t, head_yaw)
                    targets = self.residual_policy.compute_targets(targets, job_config, measured_pos, measured_vel, roll_rad, pitch_rad)
                return targets
        elif self.pose_targets is not None:
            pose_targets = dict(self.pose_targets)
            target_at = lambda t: pose_targets
        elif values is not None:
            target_at = lambda t: runner.targets_at(t, job_config, *values)
        else:
            target_at = (lambda t: {j['id']: j['zero'] for j in config['joints']}) if mode == 'align' else None

        class MotionStop:
            def wait(inner, delay):
                return owner.cancel.wait(delay) or inner.is_set()

            def is_set(inner):
                if owner.cancel.is_set():
                    return True
                with owner.lock:
                    if owner.manual:
                        try:
                            owner.manual.check()
                        except InterruptedError as exc:
                            owner.state['status'] = str(exc)
                            owner.stop()
                    return owner.cancel.is_set()

        flush_id = int(sid) if mode == 'jog' and sid is not None else NUM_JOINTS

        class LiveWriter:
            def __init__(self):
                self._pending_rows = []
                self._flush_count = 0

            def writerow(self, row):
                writer.writerow(row)
                is_joint = len(row) == 8 and isinstance(row[3], int)
                if not is_joint:
                    stream.flush()
                    return
                self._pending_rows.append(row)
                if row[3] != flush_id:
                    return
                self._flush_count += 1
                if self._flush_count % 10 == 0:
                    stream.flush()
                rows = self._pending_rows
                self._pending_rows = []
                if execution == 'simulation':
                    poses = iface.link_poses()
                    head = iface.head_pose()
                    sensed = iface.body_readings() and iface.sensors.now if hasattr(iface, 'body_readings') else None
                with owner.lock:
                    if execution == 'simulation':
                        owner.body_reading = sensed
                        owner.state['simulation_poses'] = poses
                        owner.state['simulation_links'] = [p['position'] for p in poses]
                        owner.state['simulation_head'] = head
                        owner.state['simulation_route'] = owner.simulation_route.snapshot(recent_limit=500) if owner.simulation_route else None
                    owner.feedback_sample = time.monotonic()
                    owner.state['feedback_at'] = time.time()
                    if owner.state.get('bus') is not None and row[2]:
                        owner.state['bus']['interval_s'] = row[2]
                    owner.state['stage'] = row[0]
                    if row[0] == 'align':
                        owner.state['elapsed_seconds'] = 0.0
                    elif isinstance(row[1], (int, float)):
                        owner.state['elapsed_seconds'] = max(0.0, float(row[1]))
                    owner.state['tracking'] = dict(error=job_config.get('tracking_error'), timeout=job_config.get('tracking_timeout'))
                    for r in rows:
                        # Peak and recent error are kept at the 20 Hz loop rate; the browser polls slower.
                        previous = owner.state['telemetry'].get(r[3]) or {}
                        error = abs(r[5] - r[4]) if isinstance(r[5], (int, float)) and isinstance(r[4], (int, float)) else None
                        history = previous.get('error_history')
                        if isinstance(history, deque):
                            if error is not None:
                                history.append(error)
                        else:
                            history = deque(history or (), maxlen=40)
                            if error is not None:
                                history.append(error)
                        owner.state['telemetry'][r[3]] = dict(
                            valid=True,
                            target=r[4],
                            position=r[5],
                            velocity=r[6],
                            load=r[7],
                            error=error,
                            peak_error=max((v for v in (previous.get('peak_error'), error) if v is not None), default=None),
                            error_history=history
                        )
                    if owner.motion_generator:
                        trans = owner.motion_generator.transition
                        owner.state['transition_state'] = trans['state'] if trans else 'applied'
                        if owner.motion_generator.pending_settings is None and trans and trans['state'] == 'applied':
                            owner.state['active_settings'] = {k: math.degrees(v) if k in ('yaw', 'pitch', 'bias', 'lag', 'offset') else v for k, v in trans['to_settings'].items()}
                            owner.state['active_settings'].update(
                                duration=duration, ramp=ramp, pitch_freq_ratio=owner.motion_generator.pitch_freq_ratio,
                            )
                            owner.state['pending_settings'] = None

        try:
            log.parent.mkdir(exist_ok=True)
            with self.lock:
                self.state['log'] = log.name
            atomic_json(log.with_suffix('.json'), dict(
                operator='local',
                mode=mode,
                execution=execution,
                joint_map=config,
                simulation_tracking=(dict(tracking_error=job_config['tracking_error'], tracking_timeout=job_config['tracking_timeout']) if execution == 'simulation' and config is not None else None),
                simulation_path=self.simulation_route.path if execution == 'simulation' and self.simulation_route else None,
                values=values,
                pitch_freq_ratio=self.motion_generator.pitch_freq_ratio if self.motion_generator else None,
                **({'motion_preset': self.motion_generator.motion_preset}
                   if self.motion_generator and self.motion_generator.motion_preset else {}),
                joint_overrides=self.joint_overrides,
                pose_targets=self.pose_targets,
                duration=duration,
                ramp=ramp,
                speed=run_speed,
                id=sid,
                ticks=ticks,
                timestamp=time.time(),
                annotations={},
                controller=self.manual.snapshot() if self.manual else None
            ))

            with RunSamples(log.parent / 'samples' / log.name) as writer:
                stream = writer
                if execution == 'preview':
                    with self.lock:
                        self.state['stage'] = 'preview'
                    preview_duration = 10 if duration is None else duration
                    for n in range(math.ceil(preview_duration / runner.PERIOD) + 1):
                        if self.manual and n:
                            self.cancel.wait(runner.PERIOD)
                        if MotionStop().is_set():
                            raise InterruptedError('Stop requested')
                        t = min(n * runner.PERIOD, preview_duration)
                        targets = target_at(t)
                        for motor, target in targets.items():
                            writer.writerow(['preview', t, runner.PERIOD, motor, target, '', '', ''])
                    status = 'Preview complete; no hardware connected'
                else:
                    if execution == 'simulation':
                        iface = self.simulation
                    else:
                        iface = self.hardware_factory(port=port)
                        ok, message = iface.connect()
                        if not ok:
                            raise RuntimeError(message)
                        # Time the feedback round trip the loop already makes; adds no bus traffic.
                        read_telemetry = getattr(iface, 'read_telemetry', None)
                        def timed_read_telemetry():
                            started = time.monotonic()
                            result = read_telemetry()
                            with self.lock:
                                bus = self.state.get('bus') or {}
                                bus.update(port=port, at=time.time(), latency_ms=round((time.monotonic() - started) * 1000, 1))
                                self.state['bus'] = bus
                                if getattr(iface, 'health', None):
                                    self.motor_health = dict(timestamp=time.time(), servos=copy.deepcopy(iface.health))
                            return result
                        if read_telemetry:
                            iface.read_telemetry = timed_read_telemetry
                    if self.cancel.is_set():
                        raise InterruptedError('Stop requested')
                    with self.lock:
                        self.state['status'] = 'Running' if mode != 'read' else 'Reading; torque off'
                    if mode == 'read':
                        started = time.monotonic()
                        state = iface.read_telemetry()
                        if time.monotonic() - started > runner.MAX_GAP:
                            raise RuntimeError('Telemetry deadline exceeded')
                        for motor in JOINT_IDS:
                            row = state.get(motor, {})
                            position = row.get('position')
                            row['valid'] = bool(row.get('valid')) and type(position) is int and 0 <= position <= 4095
                            state[motor] = row
                        missing = [str(i) for i, row in state.items() if not row['valid']]
                        with self.lock:
                            self.state.update(telemetry=state, stage='read_torque_off', feedback_at=time.time())
                        for motor, row in state.items():
                            writer.writerow(['read_torque_off', 0, 0, motor, '', row.get('position', ''), row.get('velocity', ''), row.get('load', '')])
                        if missing:
                            status = 'Torque off; missing/invalid feedback: ' + ', '.join(missing)
                    else:
                        if execution == 'simulation' and hasattr(iface, 'reset'):
                            dynamics = dict(self.simulation_dynamics or {})
                            if getattr(iface, 'engine', None) == 'mujoco':
                                # Friction and servo values come from the environment and robot_params.json.
                                # Torque stays for the trained caterpillar, which caps it.
                                dynamics = {k: v for k, v in dynamics.items() if k in ('slope_deg', 'mass_scale', 'torque')}
                            if self.simulation_route:
                                start = self.simulation_route.path[0]
                                next_point = next(point for point in self.simulation_route.path[1:] if point != start)
                                dynamics.update(origin=start, heading=math.atan2(
                                    next_point[1] - start[1], next_point[0] - start[0],
                                ))
                            iface.reset(**dynamics)
                            if self.simulation_route:
                                self.simulation_route.update(iface.head_pose(), 0)
                        runner.run_motion(
                            iface,
                            job_config,
                            target_at,
                            duration,
                            LiveWriter(),
                            jog_id=sid,
                            jog_ticks=ticks,
                            stop_event=MotionStop(),
                            is_paused=(lambda: self.state.get('simulation_paused', False)) if execution == 'simulation' else None,
                            center=mode == 'center'
                        )
        except Exception as exc:
            failed = not isinstance(exc, InterruptedError)
            status = 'Goal reached; torque off' if str(exc) == 'Goal reached' else f'Stopped: {exc}'
        finally:
            if execution == 'simulation':
                with self.lock:
                    if self.simulation_route:
                        route = self.simulation_route
                        if route.state not in ('completed', 'stalled'):
                            route.state = 'error' if failed else 'stopped' if self.cancel.is_set() else 'timed_out'
                        self.state['simulation_route'] = route.snapshot()
                        if not failed:
                            status = 'Completed route; torque off' if route.state == 'completed' else f'Stopped: route {route.state.replace("_", " ")}; torque off'
                            if route.state == 'stalled' and getattr(iface, 'dynamics', {}).get('anisotropic_x', 0) > .5:
                                status += '. The floor grips equally in every direction; lower Anisotropic X ratio or choose another gait'
                        try:
                            atomic_json(log.parent / 'routes' / log.with_suffix('.json').name, self.state['simulation_route'])
                            if self.path_brain and not failed:
                                self.path_brain.sync_observations()
                        except OSError as exc:
                            status += f'; route log failed: {exc}'
                    engine_lost = False
                    try:
                        if iface is not None:
                            if self.simulation_disconnect_requested:
                                iface.disconnect()
                            else:
                                iface.stop()
                                if failed:
                                    iface.link_poses()  # An engine that still answers stays connected; Start resets it.
                    except Exception as exc:
                        engine_lost = True
                        status += f'; simulation cleanup failed: {exc}'
                        try:
                            if iface is not None: iface.disconnect()
                        except Exception as cleanup_exc:
                            status += f'; disconnect failed: {cleanup_exc}'
                    if engine_lost or self.simulation_disconnect_requested:
                        self.state['simulation_links'] = None
                        self.state['simulation_poses'] = None
                        self.state['simulation_head'] = None
                        self.simulation = None
                        self.simulation_revision = None
                    self.state['simulation_state'] = 'error' if engine_lost else 'disconnected' if self.simulation_disconnect_requested else 'connected'
                    self.state['simulation_error'] = status if engine_lost else None
                    self.simulation_disconnect_requested = False
                    final_elapsed = self.state.get('elapsed_seconds') if self.state.get('stage') in ('motion', 'settle') else max(0, time.monotonic() - self.job_started)
                    self.state.update(busy=False, simulation_paused=False, elapsed_seconds=final_elapsed,
                                      status=status, pending_settings=None, transition_state='idle')
            else:
                torque_off_confirmed = None
                if iface is not None:
                    try:
                        connected = getattr(iface, 'is_connected', True)
                        iface.disconnect()
                        torque_off_confirmed = connected
                    except Exception as exc:
                        torque_off_confirmed = False
                        status += f'; torque-off acknowledgement failed: {exc}. Disconnect robot power.'
                with self.lock:
                    final_elapsed = self.state.get('elapsed_seconds') if self.state.get('stage') == 'motion' else max(0, time.monotonic() - self.job_started)
                    self.state.update(busy=False, elapsed_seconds=final_elapsed,
                                      status=status, pending_settings=None, transition_state='idle',
                                      torque_off_confirmed=torque_off_confirmed)

    @locked
    def get_presets(self):
        return gait_presets.load(self.map_path.parent / 'runs', runner.load_map(self.map_path))

    @locked
    def save_preset(self, preset, expected=...):
        if not isinstance(preset, dict) or not preset.get('name'):
            raise ValueError("Preset must have a valid name")
        if not isinstance(preset['name'], str) or not 1 <= len(preset['name'].strip()) <= 80:
            raise ValueError('Preset name must be 1 to 80 characters')
        if set(preset) - {'name', 'description', 'mode', 'yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'pitch_freq_ratio', 'speed', 'ramp', 'duration'}:
            raise ValueError('Unknown preset field')
        if not isinstance(preset.get('description', ''), str) or len(preset.get('description', '')) > 500:
            raise ValueError('Invalid preset description')
        for key in ('yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'speed', 'ramp', 'duration'):
            runner.number(preset.get(key), key, -10000, 10000)
        config = runner.load_map(self.map_path)
        speed = runner.number(preset['speed'], 'speed', 1, min(3000, config['speed']))
        gait_presets.validate_preset(config, preset, speed)
        runs_dir = self.map_path.parent / 'runs'
        gait_presets.save(runs_dir, preset, expected)
        return gait_presets.load(runs_dir, config)

    @locked
    def delete_preset(self, name):
        runs_dir = self.map_path.parent / 'runs'
        config = runner.load_map(self.map_path)
        gait_presets.delete(runs_dir, name)
        return gait_presets.load(runs_dir, config)

    def list_runs(self, execution=None):
        return run_journal.list_runs(self.map_path.parent / 'runs', execution)

    @locked
    def annotate_run(self, run_id, displacement_cm=None, surface=None, notes=None):
        return run_journal.annotate(self.map_path.parent / 'runs', run_id, displacement_cm, surface, notes)

    def close(self):
        self.cancel.set()
        self.simulation_disconnect_requested = True
        if self.simulation_thread:
            self.simulation_thread.join(timeout=5)
        if self.thread:
            self.thread.join(timeout=5)
        with self.lock:
            if self.simulation is not None and not self.state['busy']:
                self.simulation.disconnect()
                self.simulation = None
                self.state['simulation_state'] = 'disconnected'
