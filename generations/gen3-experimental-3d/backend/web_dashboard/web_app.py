"""SURGE Gen 3 dashboard. Importing this module never starts hardware or threads."""
import atexit
from collections import OrderedDict
import copy
import gzip
import hmac
import importlib.util
import ipaddress
import json
import math
import secrets
import socket
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flask import Flask, jsonify, request, render_template, send_from_directory, g
from werkzeug.exceptions import HTTPException
from gait import GAIT_ANGLE_LIMIT_DEG
from surge_control.gen3 import Gen3Control


def create_app():
    app = Flask(__name__, root_path=str(Path(__file__).resolve().parent))
    control_lock = threading.RLock()
    gen3 = Gen3Control(control_lock)
    app.config['GEN3'] = gen3
    static_dir = Path(app.static_folder)
    cache_lock = threading.Lock()
    version_cache = {'at': 0., 'v': ''}

    def asset_version():
        # Changes whenever any static file changes, so ?v= URLs can be cached for a year.
        # Rescanned at most once every 5s because every static request asks.
        now = time.monotonic()
        with cache_lock:
            if now - version_cache['at'] > 5:
                stamp = repr([(str(p), p.stat().st_mtime_ns, p.stat().st_size)
                              for p in sorted(static_dir.rglob('*')) if p.is_file()])
                version_cache.update(at=time.monotonic(), v=format(zlib.crc32(stamp.encode()), 'x'))
            return version_cache['v']

    @app.context_processor
    def inject_asset_version():
        return {'asset_v': asset_version()}

    compressible = ('text/', 'application/javascript', 'application/json', 'image/svg+xml')
    gzip_cache = OrderedDict()

    @app.after_request
    def compress_and_cache(response):
        is_static = request.path.startswith('/static/')
        if is_static and request.args.get('v') and request.args.get('v') == asset_version():
            response.cache_control.no_cache = None
            response.cache_control.public = True
            response.cache_control.max_age = 31536000
            response.cache_control.immutable = True
        if (response.status_code != 200 or 'gzip' not in request.headers.get('Accept-Encoding', '')
                or response.headers.get('Content-Encoding') or response.mimetype is None
                or not response.mimetype.startswith(compressible)):
            return response
        response.direct_passthrough = False
        body = response.get_data()
        if len(body) < 1024:
            return response
        key = (request.path, response.headers.get('ETag')) if is_static else None
        with cache_lock:
            compressed = gzip_cache.get(key) if key else None
            if compressed is not None:
                gzip_cache.move_to_end(key)
        if compressed is None:
            compressed = gzip.compress(body, 9 if is_static else 5)
            if key:
                with cache_lock:
                    if len(gzip_cache) >= 256:
                        gzip_cache.popitem(last=False)
                    gzip_cache[key] = compressed
        response.set_data(compressed)
        response.headers['Content-Encoding'] = 'gzip'
        response.vary.add('Accept-Encoding')
        return response

    def is_loopback():
        return request.remote_addr in ('127.0.0.1', '::1', 'localhost', None)

    def trusted_host():
        # DNS rebinding needs a public name, so IP addresses and this machine's name are safe.
        name = urlsplit(request.host_url).hostname
        if name in ('localhost', socket.gethostname().lower()):
            return True
        try:
            return bool(ipaddress.ip_address(name))
        except ValueError:
            return False

    @app.before_request
    def connection_owner():
        public_stop = request.path == '/api/gen3/stop'
        if request.path.startswith('/api/') and not public_stop:
            if not trusted_host():
                return jsonify(error='Open the dashboard at http://localhost'), 403
            if request.method not in ('GET', 'HEAD', 'OPTIONS') and request.path != '/api/phone/input' and not is_loopback():
                return jsonify(error='Commands are accepted only on the laptop, at http://localhost'), 403
        origin = request.headers.get('Origin')
        if (request.path.startswith('/api/') and request.method in ('POST', 'PUT', 'PATCH', 'DELETE')
                and origin and not public_stop and origin != request.host_url.rstrip('/')):
            return jsonify(error='Use the dashboard from the same origin'), 403
        if request.path.startswith('/api/') and request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            payload = request.get_json(silent=True)
            if payload is not None and not isinstance(payload, dict):
                return jsonify(error='Request body must be a JSON object'), 400
        if request.method == 'POST' and public_stop:
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or not data.get('run_id'):
                gen3.cancel.set()
        if request.path.startswith('/api/'):
            # Diagnostic methods reserve the serial connection under their own state lock.
            independent = {
                '/api/phone/input', '/api/gen3/diagnostics', '/api/gen3/metrics', '/api/gen3/pose/capture',
                '/api/gen3/ik/solve', '/api/gen3/ml/stop', '/api/gen3/ml/policy/stop',
                '/api/old/pybullet/start', '/api/old/pybullet/stop',
            }
            if (request.method != 'GET' and request.path not in independent and not request.path.startswith('/api/sensors/')):
                control_lock.acquire()
                g.control_locked = True
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            # Stopping training and writing run notes never touch the robot.
            harmless = (request.path in ('/api/gen3/ml/stop', '/api/gen3/ml/policy/stop')
                        or request.path.startswith('/api/gen3/runs/'))
            if request.path.startswith('/api/gen3/') and not public_stop and not harmless:
                with control_lock:
                    if gen3.firmware.snapshot()['is_busy']:
                        return jsonify(error='Wait for the firmware build to finish'), 409
                    if request.path.startswith('/api/gen3/firmware/') and gen3.state['busy']:
                        return jsonify(error='Stop motion before firmware maintenance'), 409

    @app.teardown_request
    def release_request_lock(exc):
        if g.pop('control_locked', False):
            control_lock.release()

    @app.get('/')
    @app.get('/gen3')
    def gen3_page():
        return render_template('pages/gen3.html', gait_angle_limit=GAIT_ANGLE_LIMIT_DEG)

    @app.get('/api/gen3/status')
    def gen3_status():
        return jsonify(gen3.snapshot())

    @app.get('/api/gen3/ports')
    def gen3_ports():
        from serial.tools import list_ports
        ports = list_ports.comports()
        # USB-UART bridges on ESP32 boards: CP210x, CH340, FTDI, Espressif native USB.
        # Bluetooth COM ports have no VID and caused write timeouts, so they are never picked.
        # Receiver and transmitter share the same bridge, so only a single board is unambiguous.
        boards = [p for p in ports if p.vid in (0x10C4, 0x1A86, 0x0403, 0x303A)]
        # The sensor boards use Espressif USB, so a board with a USB bridge chip is the likelier transmitter.
        boards = [p for p in boards if p.vid != 0x303A] or boards
        if len(boards) > 1:
            # Both boards attached: prefer the USB socket the transmitter last connected from.
            try:
                learned = json.loads(Path(app.config['TRANSMITTER_FILE']).read_text(encoding='utf-8'))['location']
            except (OSError, ValueError, KeyError):
                learned = None
            boards = [p for p in boards if learned and p.location == learned]
        return jsonify(ports=[dict(device=p.device, description=p.description) for p in ports],
                       recommended=boards[0].device if len(boards) == 1 else None)

    def remember_transmitter(device):
        # The socket path (e.g. 1-2.4) survives Windows renumbering COM ports.
        from serial.tools import list_ports
        location = next((p.location for p in list_ports.comports() if p.device == device), None)
        if location:
            try:
                Path(app.config['TRANSMITTER_FILE']).write_text(json.dumps({'location': location}), encoding='utf-8')
            except OSError:
                pass  # A missed hint must never fail a connection.

    app.config.setdefault('TRANSMITTER_FILE', gen3.map_path.parent / 'transmitter_port.json')
    app.config['REMEMBER_TRANSMITTER'] = remember_transmitter

    @app.get('/api/gen3/map')
    def gen3_map():
        with control_lock:
            data = gen3.load_map_with_revision()
            res = copy.deepcopy(data['config'])
            res['revision'] = data['revision']
            return jsonify(res)

    @app.post('/api/gen3/map')
    def gen3_save_map():
        payload = request.get_json() or {}
        expected_revision = payload.pop('expected_revision', None) or payload.pop('revision', None)
        if not expected_revision:
            raise ValueError('Calibration revision is required; reload the map')
        config = payload.get('config', payload)
        with control_lock:
            gen3.save_map(config, expected_revision=expected_revision)
        return jsonify(success=True)

    @app.post('/api/gen3/simulation/connect')
    def gen3_simulation_connect():
        data = request.get_json(silent=True) or {}
        options = {k: data[k] for k in ('environment', 'difficulty', 'seed') if k in data}
        if data.get('engine', 'mujoco') != 'mujoco':
            raise ValueError('The simulation runs on MuJoCo only')
        gen3.connect_simulation(**options)
        return jsonify(success=True, state='connecting'), 202

    @app.post('/api/gen3/simulation/disconnect')
    def gen3_simulation_disconnect():
        gen3.disconnect_simulation()
        return jsonify(success=True, state=gen3.state['simulation_state'])

    @app.post('/api/gen3/simulation/settings')
    def gen3_simulation_settings():
        data = request.get_json() or {}
        gen3.tune_simulation(data.get('run_id'), data.get('settings'))
        return jsonify(success=True), 202

    @app.post('/api/gen3/simulation/pause')
    def gen3_simulation_pause():
        data = request.get_json() or {}
        gen3.set_simulation_paused(data.get('run_id'), data.get('paused'))
        return jsonify(success=True)

    @app.post('/api/gen3/start')
    def gen3_start():
        with control_lock:
            data = request.get_json()
            if not isinstance(data, dict):
                raise ValueError('Job settings must be an object')
            if data.get('execution') in ('hardware', 'simulation') and ml_job['running']:
                raise RuntimeError('Finish or stop the ML training job before starting motion')
            if not isinstance(data.get('request_id'), str) or not 1 <= len(data['request_id']) <= 128:
                raise ValueError('Start requires a request_id')
            run_id = gen3.start(data)
        if data.get('execution') == 'hardware':
            remember_transmitter(data.get('port'))
        return jsonify(success=True, run_id=run_id), 202

    @app.post('/api/gen3/controller')
    def gen3_controller():
        return jsonify(success=True, controller=gen3.controller_input(request.get_json() or {}))

    @app.post('/api/gen3/apply')
    def gen3_apply():
        data = request.get_json() or {}
        if data.get('run_id') != gen3.active_run_id or not data.get('request_id'):
            raise ValueError('Current run_id and request_id are required')
        candidate = data.get('settings', data)
        revision = data.get('expected_revision')
        if type(revision) is not int or revision < 1:
            raise ValueError('A positive integer expected_revision is required')
        request_id = data['request_id']
        with control_lock:
            res = gen3.live_apply(candidate, revision, request_id)
        return jsonify(res)

    @app.post('/api/gen3/stop')
    def gen3_stop():
        with control_lock:
            data = request.get_json(silent=True) or {}
            if data.get('run_id') and (gen3.state.get('run_id') != data['run_id'] or
                                       gen3.state.get('execution') != 'simulation'):
                raise RuntimeError('That simulation is no longer the active job')
            gen3.stop()
        return jsonify(success=True)

    @app.post('/api/gen3/diagnostics')
    def gen3_diagnostics():
        data = request.get_json() or {}
        return jsonify(gen3.read_diagnostics(data.get('port')))

    @app.post('/api/gen3/center')
    def gen3_center():
        data = request.get_json() or {}
        if not isinstance(data.get('request_id'), str) or not 1 <= len(data['request_id']) <= 128:
            raise ValueError('Center requires a request_id')
        data['mode'] = 'center'
        data['execution'] = 'hardware'
        with control_lock:
            if ml_job['running']:
                raise RuntimeError('Stop training before starting hardware')
            gen3.start(data)
        return jsonify(success=True), 202

    @app.post('/api/gen3/metrics')
    def gen3_refresh_metrics():
        gen3.read_diagnostics((request.get_json() or {}).get('port'), sample_telemetry=True)
        return jsonify(success=True)

    @app.post('/api/gen3/pose/capture')
    def gen3_capture_pose():
        return jsonify(gen3.capture_pose((request.get_json() or {}).get('port')))

    @app.get('/api/gen3/pose/presets')
    def gen3_pose_presets():
        return jsonify(presets=gen3.get_pose_presets())

    @app.post('/api/gen3/pose/presets')
    def gen3_save_pose_preset():
        return jsonify(presets=gen3.save_pose_preset(request.get_json() or {}))

    @app.get('/api/gen3/presets')
    def gen3_get_presets():
        return jsonify(presets=gen3.get_presets())

    @app.post('/api/gen3/presets')
    def gen3_save_preset():
        data = request.get_json() or {}
        if 'preset' in data:
            if set(data) != {'preset', 'expected'}:
                raise ValueError('Expected preset snapshot is required')
            presets = gen3.save_preset(data['preset'], expected=data['expected'])
        else:
            presets = gen3.save_preset(data)
        return jsonify(success=True, presets=presets)

    @app.delete('/api/gen3/presets/<name>')
    def gen3_delete_preset(name):
        presets = gen3.delete_preset(name)
        return jsonify(success=True, presets=presets)

    @app.get('/api/gen3/runs')
    def gen3_runs():
        execution = request.args.get('execution')
        if execution not in (None, 'hardware', 'simulation', 'preview'):
            raise ValueError('Select a valid run type')
        return jsonify(runs=gen3.list_runs(execution))

    @app.get('/api/gen3/runs/<run_id>/samples')
    def gen3_run_samples(run_id):
        if not run_id.startswith('web-') or not run_id[4:].isdigit():
            raise ValueError('Invalid run ID')
        runs = gen3.map_path.parent / 'runs'
        name = run_id + '.json'
        if (runs / 'samples' / name).is_file() or not (runs / (run_id + '.csv')).is_file():
            return send_from_directory(runs / 'samples', name, as_attachment=True)
        from training.system_id import read_samples
        response = jsonify(list(read_samples(runs / name)))
        response.headers.set('Content-Disposition', 'attachment', filename=name)
        return response

    @app.post('/api/gen3/runs/<run_id>/annotate')
    def gen3_annotate_run(run_id):
        data = request.get_json() or {}
        res = gen3.annotate_run(
            run_id,
            displacement_cm=data.get('displacement_cm'),
            surface=data.get('surface'),
            notes=data.get('notes')
        )
        return jsonify(success=True, annotations=res)

    @app.post('/api/gen3/firmware/build')
    def gen3_firmware_build():
        data = request.get_json() or {}
        env = data.get('env')
        with control_lock:
            if gen3.state['busy'] or gen3.io_lock.locked():
                raise RuntimeError('Stop and disconnect motion before building firmware')
            gen3.firmware.build(env)
        return jsonify(success=True)

    @app.post('/api/gen3/firmware/upload')
    def gen3_firmware_upload():
        raise ValueError('Firmware upload is unavailable; no board will be flashed. Use the documented owner-operated upload procedure.')

    @app.get('/api/gen3/firmware/status')
    def gen3_firmware_status():
        return jsonify(gen3.firmware.snapshot())

    @app.get('/api/gen3/log/<name>')
    def gen3_log(name):
        if not name.startswith('web-') or not name.endswith(('.csv', '.json', '.events.jsonl')):
            raise ValueError('Select a Gen 3 web log')
        return send_from_directory(gen3.map_path.parent / 'runs', name, as_attachment=True)

    ml_json_cache = {}

    def _cached_json(path, default=None):
        if not path.exists():
            return default
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        with cache_lock:
            hit = ml_json_cache.get(path)
            if hit and hit[0] == sig:
                return hit[1]
        data = json.loads(path.read_text(encoding='utf-8'))
        with cache_lock:
            ml_json_cache[path] = (sig, data)
        return data

    @app.get('/api/gen3/ml/gaits')
    def gen3_ml_gaits():
        from surge_control.data.gait_presets import ARCHIVED_ORIGINAL_PRESETS, STAGE_TO_PRESET_NAME
        from training.train_gait import CURRICULA, SCORE_VERSION, is_current, vector_to_params
        from physics.params import body_id
        hardcoded_names = list(STAGE_TO_PRESET_NAME.values())
        best_path = gen3.map_path.parent / 'training' / 'best_gaits.json'
        curricula_list = list(CURRICULA.keys())
        if not best_path.exists():
            return jsonify(available=False, stages={}, updated_at=None, last_trained_stage=None,
                           curricula=curricula_list, missing=curricula_list, synced=False,
                           hardcoded_presets=hardcoded_names, archived_originals=ARCHIVED_ORIGINAL_PRESETS)
        try:
            data = _cached_json(best_path)
        except (OSError, ValueError) as exc:
            return jsonify(available=False, error=str(exc), stages={}, updated_at=None, last_trained_stage=None,
                           curricula=curricula_list, missing=curricula_list, synced=False,
                           hardcoded_presets=hardcoded_names, archived_originals=ARCHIVED_ORIGINAL_PRESETS), 500
        stages = data.get('stages', {})
        missing = [c for c in curricula_list if not is_current(stages.get(c))]  # not calibrated for the present body
        older_body = sum((stages.get(c) or {}).get('reward_version') == SCORE_VERSION
                         and stages[c].get('body_id') != body_id() for c in missing)
        rep_path = gen3.map_path.parent / 'training' / 'repertoire.json'
        res_path = gen3.map_path.parent / 'training' / 'residual_policy.json'
        rep_data = _cached_json(rep_path, {})
        repertoire = rep_data.get('cells', {}) if isinstance(rep_data, dict) else {}
        residual_policy = _cached_json(res_path, None)
        return jsonify(available=True, stages=stages, updated_at=data.get('updated_at'),
                       last_trained_stage=data.get('last_trained_stage'),
                       curricula=curricula_list, missing=missing, older_body=older_body,
                       starts={c: vector_to_params(c, CURRICULA[c]['mean']) for c in curricula_list}, synced=(len(missing) == 0),
                       hardcoded_presets=hardcoded_names, archived_originals=ARCHIVED_ORIGINAL_PRESETS,
                       repertoire=repertoire, residual_policy=residual_policy)

    ml_lock = threading.Lock()
    ml_job = {
        'proc': None, 'running': False, 'stage': None, 'requested_stage': None,
        'optimizer': 'cmaes', 'rounds': 8, 'round': 0, 'phase': 'Idle',
        'bench': None, 'elite_mean': None, 'best': None, 'fwd': None, 'lat': None,
        'last_status': None, 'history': [], 'exit_code': None, 'lines': []
    }
    app.config['ML_JOB'] = ml_job

    def _ml_reader(proc):
        import re
        base_re = re.compile(r'^\[([^\]]+)\]\s+baseline\s+bench_score=([-\d.]+)\s+fwd=([-\d.]+)m\s+lat=([-\d.]+)m')
        round_re = re.compile(
            r'^\[([^\]]+)\]\s+round\s+(\d+)/(\d+)\s+elite_mean=([-\d.]+)\s+bench=([-\d.]+)\s+fwd=([-\d.]+)m\s+lat=([-\d.]+)m\s+->\s+([A-Z ]+)\s+\(best=([-\d.]+)\)'
        )
        try:
            if proc.stdout:
                for line in proc.stdout:
                    text = line.rstrip('\r\n')
                    if not text:
                        continue
                    with ml_lock:
                        ml_job['lines'] = (ml_job['lines'] + [text])[-20:]
                        m_base = base_re.match(text)
                        if m_base:
                            ml_job.update(
                                stage=m_base.group(1), round=0, phase='CMA-ES Eval',
                                bench=float(m_base.group(2)), best=float(m_base.group(2)),
                                fwd=float(m_base.group(3)), lat=float(m_base.group(4)),
                                last_status='BASELINE',
                            )
                            continue
                        m_rnd = round_re.match(text)
                        if m_rnd:
                            st_label = m_rnd.group(8).strip()
                            entry = {
                                'stage': m_rnd.group(1), 'round': int(m_rnd.group(2)),
                                'rounds': int(m_rnd.group(3)), 'elite_mean': float(m_rnd.group(4)),
                                'bench': float(m_rnd.group(5)), 'fwd': float(m_rnd.group(6)),
                                'lat': float(m_rnd.group(7)), 'status': st_label, 'best': float(m_rnd.group(9)),
                            }
                            ml_job.update(
                                stage=entry['stage'], round=entry['round'], rounds=entry['rounds'],
                                elite_mean=entry['elite_mean'], bench=entry['bench'],
                                fwd=entry['fwd'], lat=entry['lat'], best=entry['best'],
                                last_status=st_label,
                                phase=('Promoted' if st_label == 'UPGRADED' else 'Kept Best'),
                                history=(ml_job['history'] + [entry])[-60:],
                            )
        except Exception:
            pass
        finally:
            try:
                if proc.stdout:
                    proc.stdout.close()
            except OSError:
                pass
            code = proc.wait()
            with ml_lock:
                ml_job['running'] = False
                ml_job['exit_code'] = code
                ml_job['proc'] = None
                ml_job['phase'] = 'Completed' if code == 0 else 'Stopped'

    def _terminate_ml_proc(proc):
        if not proc or proc.poll() is not None:
            return
        try:
            if sys.platform == 'win32':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            else:
                import os, signal
                os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            try:
                proc.kill()
            except OSError:
                pass

    def _close_ml_job():
        """Learned-policy training saves itself first; other jobs just end."""
        proc = ml_job.get('proc')
        if proc and ml_job['requested_stage'] == 'policy' and stop_policy():
            try:
                proc.wait(30)
            except subprocess.TimeoutExpired:
                pass
        _terminate_ml_proc(proc)

    atexit.register(_close_ml_job)

    @app.get('/api/gen3/ml/status')
    def gen3_ml_status():
        with ml_lock:
            return jsonify(
                running=ml_job['running'], stage=ml_job['stage'], requested_stage=ml_job['requested_stage'],
                optimizer=ml_job['optimizer'], rounds=ml_job['rounds'], round=ml_job['round'],
                phase=ml_job['phase'], bench=ml_job['bench'], elite_mean=ml_job['elite_mean'],
                best=ml_job['best'], fwd=ml_job['fwd'], lat=ml_job['lat'],
                last_status=ml_job['last_status'], history=list(ml_job['history']),
                exit_code=ml_job['exit_code'], lines=list(ml_job['lines'])
            )

    @app.post('/api/gen3/ml/train')
    def gen3_ml_train():
        # Checked before the slow import, which would hold the lock past the motion deadline.
        if gen3.state['busy']:
            return jsonify(error='Finish the active run before starting ML training'), 409
        from training.train_gait import CURRICULA
        data = request.get_json(silent=True) or {}
        stage = str(data.get('stage', 'lateral_undulation'))
        if stage != 'all' and stage not in CURRICULA:
            return jsonify(error='Invalid training stage'), 400
        optimizer = str(data.get('optimizer', 'cmaes'))
        if optimizer not in ('cmaes', 'cem'):
            return jsonify(error='Optimizer must be cmaes or cem'), 400
        try:
            rounds = max(1, min(50, int(data.get('rounds', 12))))
            workers = max(1, min(8, int(data.get('workers', 6))))
        except (TypeError, ValueError):
            return jsonify(error='Invalid rounds or workers'), 400
        cmd = [sys.executable, '-u', '-m', 'training.train_gait',
               '--stage', stage, '--rounds', str(rounds), '--workers', str(workers), '--optimizer', optimizer]
        if data.get('hardware_data') is True:
            cmd.extend(['--hardware-runs', str(gen3.map_path.parent / 'runs')])
        if stage == 'all':
            cmd.append('--until-synced')
        return start_ml_job(cmd, stage=stage, optimizer=optimizer, rounds=rounds)

    def start_ml_job(cmd, *, stage, optimizer, rounds):
        # The request holds the control lock, so hardware admission and training cannot race.
        if gen3.state['busy']:
            return jsonify(error='Finish the active run before starting ML training'), 409
        with ml_lock:
            if ml_job['running']:
                return jsonify(error='Training job is already running'), 409
            popen_kwargs = {'cwd': str(gen3.map_path.parent), 'stdout': subprocess.PIPE,
                            'stderr': subprocess.STDOUT, 'text': True, 'bufsize': 1}
            if sys.platform != 'win32':
                popen_kwargs['start_new_session'] = True
            elif stage == 'policy':
                # Its own hidden console, so closing the dashboard window cannot kill it before it saves.
                popen_kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
            try:
                proc = subprocess.Popen(cmd, **popen_kwargs)
            except OSError:
                return jsonify(error='Could not start training process'), 503
            ml_job.update(
                proc=proc, running=True, stage=(None if stage == 'all' else stage), requested_stage=stage,
                optimizer=optimizer, rounds=rounds, round=0, phase='Starting',
                bench=None, elite_mean=None, best=None, fwd=None, lat=None,
                last_status=None, history=[], exit_code=None, lines=[f'Started {stage}'],
            )
            threading.Thread(target=_ml_reader, args=(proc,), daemon=True).start()
        return jsonify(started=True, stage=stage, optimizer=optimizer, rounds=rounds), 202

    # Loaded by path: the tests and the Pi launcher import this module without its folder on sys.path.
    def load_routes(name):
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    stop_policy = load_routes('physics_routes').register(app, gen3, start_ml_job, ml_job, ml_lock)
    load_routes('old_pybullet').register(app)
    load_routes('sensor_routes').register(app, gen3.map_path.parent / 'runs' / 'sensors', gen3.simulated_sensors)

    @app.post('/api/gen3/ml/stop')
    def gen3_ml_stop():
        with ml_lock:
            proc = ml_job.get('proc')
            if proc and proc.poll() is None:
                ml_job['phase'] = 'Stopping'
                ml_job['lines'] = (ml_job['lines'] + ['Stop requested'])[-20:]
            else:
                proc = None
        if proc is not None:
            _terminate_ml_proc(proc)
            return jsonify(stopped=True)
        return jsonify(stopped=False)

    @app.post('/api/gen3/ml/sync-presets')
    def gen3_ml_sync_presets():
        data = request.get_json(silent=True) or {}
        try:
            rounds = max(1, min(50, int(data.get('rounds', 8))))
            workers = max(1, min(8, int(data.get('workers', 3))))
        except (TypeError, ValueError):
            return jsonify(error='Invalid rounds or workers'), 400
        cmd = [sys.executable, '-u', '-m', 'backend.surge_control.data.preset_curriculum_sync',
               '--rounds', str(rounds), '--workers', str(workers)]
        return start_ml_job(cmd, stage='sync-presets', optimizer='auto', rounds=rounds)

    @app.get('/api/gen3/ml/preset-status')
    def gen3_ml_preset_status():
        """Get status of preset-curriculum mapping (which presets are trained, which need training)."""
        from surge_control.data.gait_presets import DEFAULT_PRESETS, STAGE_TO_PRESET_NAME, ARCHIVED_ORIGINAL_PRESETS
        from training.train_gait import CURRICULA, load_best_gaits
        from surge_control.data.preset_curriculum_sync import _match_by_name, _preset_param_vector, _param_distance
        
        store = load_best_gaits()
        trained_stages = store.get('stages', {})
        
        # Map presets to curriculum stages
        preset_status = []
        for preset in DEFAULT_PRESETS:
            name = preset['name']
            stage = next((s for s, pn in STAGE_TO_PRESET_NAME.items() if pn == name), None)
            
            # Check archived originals too
            if not stage:
                for archived in ARCHIVED_ORIGINAL_PRESETS:
                    if archived.get('replaced_by') == name:
                        stage = next((s for s, pn in STAGE_TO_PRESET_NAME.items() if pn == archived.get('replaced_by')), None)
                        break
            
            # Try name-based matching for presets not in STAGE_TO_PRESET_NAME
            if not stage:
                stage = _match_by_name(name)
                if stage and stage in CURRICULA:
                    # Verify parameter compatibility
                    spec = CURRICULA[stage]
                    keys = spec.get('keys', [])
                    if keys:
                        curr_mean = spec.get('mean', [])
                        preset_vec = _preset_param_vector(preset, keys)
                        max_len = max(len(curr_mean), len(preset_vec))
                        curr_vec = list(curr_mean) + [0.0] * (max_len - len(curr_mean))
                        preset_vec = preset_vec + [0.0] * (max_len - len(preset_vec))
                        score = _param_distance(curr_vec, preset_vec)
                        if score >= 100.0:
                            stage = None
            
            is_trained = stage in trained_stages if stage else False
            record = trained_stages.get(stage, {}) if stage else {}
            
            preset_status.append({
                'name': name,
                'curriculum_stage': stage,
                'is_trained': is_trained,
                'bench_score': record.get('bench_score', 0.0) if is_trained else 0.0,
                'trained_at': record.get('trained_at') if is_trained else None,
                'train_count': record.get('train_count', 0) if is_trained else 0,
            })
        
        # Also include curricula that don't have a preset mapping
        unmapped_stages = []
        for stage in CURRICULA:
            if stage not in STAGE_TO_PRESET_NAME and stage not in ['taper_overrides', 'closed_loop_residual']:
                record = trained_stages.get(stage, {})
                unmapped_stages.append({
                    'stage': stage,
                    'is_trained': stage in trained_stages,
                    'bench_score': record.get('bench_score', 0.0),
                    'trained_at': record.get('trained_at'),
                })
        
        return jsonify(
            presets=preset_status,
            unmapped_curricula=unmapped_stages,
            total_presets=len(DEFAULT_PRESETS),
            trained_count=sum(1 for p in preset_status if p['is_trained']),
            last_sync=store.get('updated_at'),
        )

    @app.post('/api/gen3/ik/solve')
    def gen3_ik_solve():
        from ik import solve_ik
        data = request.get_json(silent=True) or {}
        try:
            x = float(data.get('x', 0.65))
            y = float(data.get('y', 0.0))
            z = float(data.get('z', 0.15))
            anchor = int(data.get('anchor_tail_joints', 4))
            calibration = gen3.load_map_with_revision()
            result = solve_ik([x, y, z], calibration['config'], anchor_tail_joints=anchor)
            return jsonify({**result, 'map_revision': calibration['revision']})
        except (TypeError, ValueError) as exc:
            return jsonify(error=str(exc)), 400

    # Phone controller: the phone page posts virtual gamepad state; the laptop dashboard
    # (opened at localhost) reads it as a standard gamepad, so every controller safety rule still applies.
    phone = {'key': secrets.token_urlsafe(6), 'pad': None, 'laptop_seen': 0.}
    phone_lock = threading.Lock()
    app.config['PHONE'] = phone
    PHONE_STALE = .3

    def lan_addresses():
        found = set()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(('10.255.255.255', 1))  # UDP connect sends no packet
                found.add(probe.getsockname()[0])
        except OSError:
            pass
        try:
            found.update(info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
        except OSError:
            pass
        return sorted(a for a in found if not a.startswith(('127.', '169.254.')))

    @app.get('/phone')
    def phone_page():
        return render_template('pages/phone.html')

    @app.get('/api/phone/link')
    def phone_link():
        if not is_loopback():
            return jsonify(error='The pairing link is only shown on the laptop'), 403
        port = request.host.rsplit(':', 1)[1] if ':' in request.host.split(']')[-1] else '80'
        urls = [f'http://{ip}:{port}/phone?key={phone["key"]}' for ip in lan_addresses()]
        return jsonify(key=phone['key'], urls=urls, lan=app.config.get('LAN_BOUND', False))

    @app.post('/api/phone/input')
    def phone_input():
        data = request.get_json(silent=True) or {}
        key = data.get('key')
        if not isinstance(key, str) or not hmac.compare_digest(key.encode(), phone['key'].encode()):
            return jsonify(error='Open the controller link shown on the laptop dashboard'), 403
        def values(name, count, low):
            items = data.get(name)
            if (not isinstance(items, list) or len(items) != count or
                    any(type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= 1 for v in items)):
                raise ValueError(f'{name} must be {count} numbers from {low} to 1')
            return [float(v) for v in items]
        axes, buttons = values('axes', 4, -1), values('buttons', 17, 0)
        client, sequence = data.get('client'), data.get('sequence')
        if not isinstance(client, str) or not 1 <= len(client) <= 64 or type(sequence) is not int:
            raise ValueError('Phone input requires client and integer sequence')
        with phone_lock:
            last = phone['pad']
            # Late packets from the same phone are dropped so input never jumps backwards.
            if not last or last['client'] != client or sequence > last['sequence']:
                phone['pad'] = dict(axes=axes, buttons=buttons, client=client, sequence=sequence, at=time.monotonic())
            listening = time.monotonic() - phone['laptop_seen'] < 1.5
        return jsonify(success=True, laptop_listening=listening)

    @app.get('/api/phone/pad')
    def phone_pad():
        if not is_loopback():
            return jsonify(error='Only the laptop dashboard reads phone input'), 403
        with phone_lock:
            phone['laptop_seen'] = time.monotonic()
            pad = phone['pad']
        fresh = pad is not None and time.monotonic() - pad['at'] <= PHONE_STALE
        return jsonify(pad=dict(axes=pad['axes'], buttons=pad['buttons']) if fresh else None)

    @app.errorhandler(ValueError)
    def bad_request(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(RuntimeError)
    def device_error(exc):
        return jsonify(error=str(exc)), 409

    @app.errorhandler(Exception)
    def unexpected_error(exc):
        http = isinstance(exc, HTTPException)
        if not request.path.startswith('/api/') or (http and exc.code < 400):
            if http:
                return exc
            raise exc
        if http:
            return jsonify(error=exc.description), exc.code
        app.logger.exception('Unhandled error on %s', request.path)
        return jsonify(error='The dashboard server hit an unexpected error; see its log'), 500

    @app.get("/design-system")
    def design_system():
        return render_template("pages/design_system.html")

    @app.post('/api/localization')
    def localization():
        from surge_control.manual import Localization
        data = request.get_json() or {}
        if data.get('reset') is True:
            if gen3.state['busy']:
                raise RuntimeError('Stop motion before resetting localization')
            gen3.localization = Localization()
        else:
            try:
                gen3.localization.update(data)
            except ValueError:
                if gen3.state['busy'] and gen3.manual and gen3.manual.assist != 'manual':
                    gen3.stop()
                raise
        return jsonify(success=True)

    @app.get("/api/system_stats")
    def stats():
        try:
            import psutil
            cpu, ram = psutil.cpu_percent(), psutil.virtual_memory().percent
        except ImportError:
            cpu, ram = 0., 0.
        return jsonify(cpu=cpu, ram=ram, temp="N/A", battery=gen3.battery_snapshot())

    return app

app = create_app()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    app.config['LAN_BOUND'] = args.host not in ('127.0.0.1', 'localhost', '::1')
    atexit.register(app.config['GEN3'].close)
    atexit.register(app.config['OLD_PYBULLET'].close)
    atexit.register(app.config['SENSORS'].close)
    try:
        app.run(host=args.host, port=args.port, debug=False, threaded=True)
    finally:
        app.config['GEN3'].close()
