"""Train missing maintained Gen 3 preset candidates in the simulation store."""
import json
import subprocess
import threading
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .gait_presets import DEFAULT_PRESETS, STAGE_TO_PRESET_NAME, ARCHIVED_ORIGINAL_PRESETS
from training.train_gait import CURRICULA, BEST_GAITS_PATH, is_current, load_best_gaits, save_best_gaits

@dataclass
class PresetCurriculumMapping:
    """Maps a preset to a curriculum stage."""
    preset_name: str
    curriculum_stage: str
    preset_params: dict[str, Any]
    is_trained: bool = False
    bench_score: float = 0.0
    trained_at: Optional[str] = None


def infer_curriculum_from_preset(preset: dict[str, Any]) -> dict[str, Any]:
    """Infer a CURRICULA entry from a preset's parameters."""
    # Extract variable parameters from preset
    param_keys = ['yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'pitch_freq_ratio', 'speed', 'ramp', 'duration']
    
    # Determine which params are variable vs fixed
    # Heuristic: if preset has non-zero/default values, they're likely variable
    variable_keys = []
    fixed_params = {}
    
    for key in ['yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'pitch_freq_ratio']:
        val = preset.get(key, 0.0)
        if key == 'pitch_freq_ratio' and val == 1.0:
            fixed_params[key] = 1.0
        elif val != 0.0:
            variable_keys.append(key)
        else:
            fixed_params[key] = val
    
    # Build curriculum spec
    if not variable_keys:
        # Fallback: use common gait parameters
        variable_keys = ['yaw', 'pitch', 'frequency', 'lag']
        fixed_params = {k: preset.get(k, 0.0) for k in ['bias', 'offset', 'pitch_freq_ratio']}
    
    # Create mean/std/low/high from preset values
    mean = []
    std = []
    min_std = []
    low = []
    high = []
    
    param_ranges = {
        'yaw': (0.0, 120.0),
        'pitch': (0.0, 120.0),
        'bias': (-45.0, 45.0),
        'frequency': (0.05, 0.6),
        'lag': (-180.0, 180.0),
        'offset': (-180.0, 180.0),
        'pitch_freq_ratio': (0.5, 3.0),
    }
    
    for key in variable_keys:
        val = preset.get(key, 0.0)
        lo, hi = param_ranges.get(key, (-180.0, 180.0))
        mean.append(val)
        std.append((hi - lo) * 0.15)  # 15% of range as initial std
        min_std.append(max(0.01, (hi - lo) * 0.02))
        low.append(max(lo, val - (hi - lo) * 0.3))
        high.append(min(hi, val + (hi - lo) * 0.3))
    
    return {
        "keys": variable_keys,
        "fixed": fixed_params,
        "mean": mean,
        "std": std,
        "min_std": min_std,
        "low": low,
        "high": high,
    }


def _preset_param_vector(preset: dict[str, Any], keys: list[str]) -> list[float]:
    """Extract parameter vector from preset for given keys."""
    return [float(preset.get(k, 0.0)) for k in keys]


def _param_distance(v1: list[float], v2: list[float]) -> float:
    """Euclidean distance between parameter vectors."""
    return sum((a - b) ** 2 for a, b in zip(v1, v2)) ** 0.5


# Name pattern to curriculum stage mapping (for presets not in STAGE_TO_PRESET_NAME)
NAME_PATTERN_MAP = {
    'pitch wave': 'caterpillar_pitch',  # Pitch-only commissioning waves
    'caterpillar crawl': 'caterpillar_pitch',
    'sinus-lifting': 'sinus_lift_2_1',
    'tripod caterpillar': 'tripod_caterpillar',
    'rectilinear low-profile creep': 'rectilinear_creep',
    'rectilinear high-arch': 'rectilinear_high_arch',
    'diagonal sidewinding': 'diagonal_sidewind_right',  # right/left determined by offset sign
    'sidewinding': 'sidewinding_right',
    'lateral undulation': 'lateral_undulation',
    'lateral rolling': 'lateral_rolling',
    'serpenoid': 'serpenoid_3d',
    'turning yaw': 'turning_yaw',
    'corkscrew': 'corkscrew',
    'escape': 'escape_undulation',
    'channel': 'channel_concertina',
    'high-wavenumber': 'high_wavenumber_slither',
    'isotropic': 'isotropic_tripod_arch',
}


def _match_by_name(name: str) -> str | None:
    """Match preset name to curriculum stage using pattern matching."""
    name_lower = name.lower()
    for pattern, stage in NAME_PATTERN_MAP.items():
        if pattern in name_lower:
            # Handle left/right variants
            if 'left' in name_lower and stage.endswith('_right'):
                return stage.replace('_right', '_left')
            if 'right' in name_lower and stage.endswith('_left'):
                return stage.replace('_left', '_right')
            return stage
    return None


def discover_missing_presets() -> list[PresetCurriculumMapping]:
    """Find presets that don't have a corresponding curriculum stage."""
    # Build set of mapped preset names from STAGE_TO_PRESET_NAME
    mapped_preset_names = set(STAGE_TO_PRESET_NAME.values())
    
    # Also check archived originals for their trained replacements
    for archived in ARCHIVED_ORIGINAL_PRESETS:
        mapped_preset_names.add(archived.get('replaced_by', ''))
    
    store = load_best_gaits()
    trained_stages = store.get('stages', {})
    
    mappings = []
    
    for preset in DEFAULT_PRESETS:
        name = preset['name']
        
        # Check if preset has a direct mapping via STAGE_TO_PRESET_NAME
        mapped_stage = next((s for s, pn in STAGE_TO_PRESET_NAME.items() if pn == name), None)
        
        if mapped_stage:
            # Preset has a known curriculum stage
            is_trained = mapped_stage in trained_stages
            record = trained_stages.get(mapped_stage, {})
            mappings.append(PresetCurriculumMapping(
                preset_name=name,
                curriculum_stage=mapped_stage,
                preset_params=preset,
                is_trained=is_trained,
                bench_score=record.get('bench_score', 0.0) if is_trained else 0.0,
                trained_at=record.get('trained_at') if is_trained else None,
            ))
            continue
        
        # Try name-based matching first
        name_stage = _match_by_name(name)
        
        if name_stage and name_stage in CURRICULA:
            # Verify parameter compatibility
            spec = CURRICULA[name_stage]
            keys = spec.get('keys', [])
            if keys:
                curr_mean = spec.get('mean', [])
                preset_vec = _preset_param_vector(preset, keys)
                max_len = max(len(curr_mean), len(preset_vec))
                curr_vec = list(curr_mean) + [0.0] * (max_len - len(curr_mean))
                preset_vec = preset_vec + [0.0] * (max_len - len(preset_vec))
                score = _param_distance(curr_vec, preset_vec)
                
                if score < 100.0:  # Reasonable threshold
                    is_trained = name_stage in trained_stages
                    record = trained_stages.get(name_stage, {})
                    mappings.append(PresetCurriculumMapping(
                        preset_name=name,
                        curriculum_stage=name_stage,
                        preset_params=preset,
                        is_trained=is_trained,
                        bench_score=record.get('bench_score', 0.0) if is_trained else 0.0,
                        trained_at=record.get('trained_at') if is_trained else None,
                    ))
                    continue
        
        # Fallback: parameter similarity matching
        best_stage = None
        best_score = float('inf')
        
        for stage, spec in CURRICULA.items():
            if stage in ('taper_overrides', 'closed_loop_residual', 'snake_caterpillar'):
                continue
            
            keys = spec.get('keys', [])
            if not keys:
                continue
            
            curr_mean = spec.get('mean', [])
            preset_vec = _preset_param_vector(preset, keys)
            max_len = max(len(curr_mean), len(preset_vec))
            curr_vec = list(curr_mean) + [0.0] * (max_len - len(curr_mean))
            preset_vec = preset_vec + [0.0] * (max_len - len(preset_vec))
            
            score = _param_distance(curr_vec, preset_vec)
            
            if score < best_score:
                best_score = score
                best_stage = stage
        
        curriculum_stage = best_stage if best_score < 50.0 else f"auto_{name.lower().replace(' ', '_').replace('°', 'deg').replace('/', '_').replace('(', '').replace(')', '').replace('–', '-').replace('.', '')}"
        
        mappings.append(PresetCurriculumMapping(
            preset_name=name,
            curriculum_stage=curriculum_stage,
            preset_params=preset,
            is_trained=False,
            bench_score=0.0,
            trained_at=None,
        ))
    
    return mappings


def ensure_curriculum_entry(mapping: PresetCurriculumMapping) -> bool:
    """Ensure a curriculum entry exists for the preset. Returns True if created."""
    stage = mapping.curriculum_stage
    
    if stage in CURRICULA:
        return False  # Already exists
    
    if stage.startswith('auto_'):
        # Create new curriculum entry from preset
        CURRICULA[stage] = infer_curriculum_from_preset(mapping.preset_params)
        return True
    
    return False


def auto_train_missing(mappings: list[PresetCurriculumMapping], rounds: int = 8, workers: int = 3) -> dict[str, Any]:
    """Train all missing/untrained presets automatically."""
    from training.train_gait import train_stage, ordered_stages_for_training
    
    store = load_best_gaits()
    trained_stages = set(store.get('stages', {}).keys())
    
    # Find stages that need training (not trained, or trained in the old simulator)
    stages_to_train = []
    for m in mappings:
        stage = m.curriculum_stage
        if stage == 'unknown' or stage not in CURRICULA:
            continue
        if stage in trained_stages:
            if is_current(store['stages'][stage]):
                continue  # Already up to date
        stages_to_train.append(stage)
    
    # Order by priority (untrained first)
    ordered = ordered_stages_for_training(store, stages_to_train)
    
    results = {}
    for stage in ordered:
        if stage not in CURRICULA:
            continue
        try:
            record = train_stage(
                stage,
                rounds=rounds,
                workers=workers,
                duration=10.0,
                ramp=2.0,
                optimizer='cmaes',
            )
            results[stage] = record
        except Exception as e:
            results[stage] = {'error': str(e)}
    
    return results



class AutoPresetTrainer:
    """Background trainer that automatically trains missing presets."""
    
    def __init__(self, rounds: int = 8, workers: int = 3, interval_hours: float = 24.0):
        self.rounds = rounds
        self.workers = workers
        self.interval_seconds = interval_hours * 3600
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
    
    def start(self):
        """Start the background training loop."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
    
    def stop(self):
        """Stop the background training loop."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5.0)
    
    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception as e:
                print(f"[AutoPresetTrainer] Error: {e}")
            
            # Wait for interval or stop signal
            self._stop_event.wait(self.interval_seconds)
    
    def run_once(self) -> dict[str, Any]:
        return run_full_sync(rounds=self.rounds, workers=self.workers)


def run_full_sync(rounds: int = 8, workers: int = 3) -> dict[str, Any]:
    """Train in the canonical store; the preset reader exposes validated candidates."""
    mappings = discover_missing_presets()
    untrained = [mapping for mapping in mappings if not mapping.is_trained]
    print(f'Maintained Gen 3 presets: {len(untrained)} of {len(mappings)} need training')
    for mapping in untrained:
        ensure_curriculum_entry(mapping)
    results = auto_train_missing(untrained, rounds=rounds, workers=workers)
    failed = [stage for stage, result in results.items() if 'error' in result]
    if failed:
        raise RuntimeError('Training failed for: ' + ', '.join(failed))

    print(f'Completed {len(results)} simulation candidates')
    return {'total_presets': len(mappings), 'trained_count': len(results), 'results': results}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Auto-sync presets with ML training curriculum')
    parser.add_argument('--rounds', type=int, default=8, help='Training rounds per stage')
    parser.add_argument('--workers', type=int, default=3, help='Parallel workers')
    parser.add_argument('--daemon', action='store_true', help='Run as background daemon')
    parser.add_argument('--interval-hours', type=float, default=24.0, help='Daemon interval in hours')
    args = parser.parse_args()
    
    if args.daemon:
        trainer = AutoPresetTrainer(rounds=args.rounds, workers=args.workers, interval_hours=args.interval_hours)
        print(f"Starting auto-trainer daemon (interval: {args.interval_hours}h)...")
        trainer.start()
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            print("Stopping...")
            trainer.stop()
    else:
        run_full_sync(rounds=args.rounds, workers=args.workers)
