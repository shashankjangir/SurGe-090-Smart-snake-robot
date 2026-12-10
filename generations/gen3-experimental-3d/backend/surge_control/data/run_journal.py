"""Recorded runs and their operator annotations."""
import json
import threading

from gait import number

from .atomic_json import atomic_json

_RUN_CACHE_LOCK = threading.Lock()
_RUN_CACHE = {}


def list_runs(runs_dir, execution=None):
    if not runs_dir.exists():
        return []
    entries = []
    for json_file in runs_dir.glob('web-*.json'):
        try:
            st = json_file.stat()
            entries.append((st.st_mtime, st.st_mtime_ns, st.st_size, json_file))
        except OSError:
            continue
    entries.sort(key=lambda e: e[0], reverse=True)
    items = []
    for mtime, mtime_ns, size, json_file in entries:
        csv_exists = json_file.with_suffix('.csv').exists()
        samples_exist = (runs_dir / 'samples' / json_file.name).exists()
        sig = (mtime_ns, size, csv_exists, samples_exist)
        with _RUN_CACHE_LOCK:
            cached = _RUN_CACHE.get(json_file)
            if cached and cached[0] == sig:
                if execution is None or cached[1]['execution'] == execution:
                    items.append(cached[1])
                if len(items) == 50:
                    break
                continue
        try:
            data = json.loads(json_file.read_text(encoding='utf-8'))
            item = {
                'run_id': json_file.stem,
                'timestamp': data.get('timestamp', mtime),
                'mode': data.get('mode'),
                'execution': data.get('execution'),
                'duration': data.get('duration'),
                'speed': data.get('speed'),
                'has_csv': csv_exists,
                'has_samples': samples_exist,
                'annotations': data.get('annotations', {})
            }
            with _RUN_CACHE_LOCK:
                if len(_RUN_CACHE) > 200:
                    _RUN_CACHE.clear()
                _RUN_CACHE[json_file] = (sig, item)
            if execution is None or item['execution'] == execution:
                items.append(item)
            if len(items) == 50:
                break
        except Exception:
            continue
    return items


def annotate(runs_dir, run_id, displacement_cm=None, surface=None, notes=None):
    if not isinstance(run_id, str) or not run_id.startswith('web-') or not run_id[4:].isdigit():
        raise ValueError('Invalid run ID')
    json_file = runs_dir / f'{run_id}.json'
    if not json_file.exists():
        raise ValueError(f"Run {run_id} not found")
    data = json.loads(json_file.read_text(encoding='utf-8'))
    annotations = data.get('annotations', {})
    if displacement_cm is not None:
        annotations['displacement_cm'] = number(displacement_cm, 'displacement_cm', -10000, 10000)
    if surface is not None:
        annotations['surface'] = str(surface).strip()[:100]
    if notes is not None:
        annotations['notes'] = str(notes).strip()[:1000]
    data['annotations'] = annotations
    atomic_json(json_file, data)
    return annotations
