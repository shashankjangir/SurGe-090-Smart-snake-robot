"""Reproducible Pi export for Gen 3 runtime.

Creates a verified copy of the maintained Gen 3 runtime for Raspberry Pi,
with manifest, checksums, and an export smoke test.

Usage:
    python export_pi_package.py
    python export_pi_package --output-dir /path/to/pi/package
"""
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_BACKEND = ROOT / 'generations/gen3-experimental-3d' / 'backend'
SRC_MAP = ROOT / 'generations/gen3-experimental-3d' / 'joint_map.json'
DEFAULT_OUTPUT = ROOT / 'generations' / 'rasp_pi' / 'generations' / 'gen3-experimental-3d'

# Files that are intentionally different on Pi (installation-specific)
PI_DIFFERENCES = [
    'requirements.txt',   # Pi may need different Python deps (pybullet, etc.)
    'joint_map.json',     # Map may be edited for installation
    'operators.json',     # Local operator credentials (NOT copied - kept on device)
    'transmitter_port.json',  # Last known transmitter location (NOT copied)
]

# Paths to preserve on the Pi (never overwrite)
PRESERVE_PATHS = [
    'operators.json',
    'transmitter_port.json',
    'runs',
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_12_joints(map_path):
    """Verify joint_map.json has exactly 12 joints with correct structure."""
    data = json.loads(Path(map_path).read_text(encoding='utf-8'))
    joints = data.get('joints', [])
    if len(joints) != 12:
        raise ValueError(f'Expected 12 joints, found {len(joints)}')
    ids = [j['id'] for j in joints]
    if sorted(ids) != list(range(1, 13)):
        raise ValueError(f'Joint IDs must be 1..12, got {sorted(ids)}')
    # Verify axes alternate
    axes = [j['axis'] for j in joints]
    for i in range(len(axes) - 1):
        if axes[i] == axes[i + 1]:
            raise ValueError(f'Joint axes must alternate at position {i + 1}')
    # Verify calibrated
    if not data.get('calibrated'):
        raise ValueError('joint_map.json must have calibrated=true')
    # Verify bounds
    for j in joints:
        if not (683 <= j['min'] < j['zero'] < j['max'] <= 3413):
            raise ValueError(f'Joint {j["id"]} has invalid bounds: {j["min"]} < {j["zero"]} < {j["max"]}')
    return data


def copy_tree_with_preserve(src, dst, preserve):
    """Copy src tree to dst, skipping paths in preserve that already exist on dst."""
    src = Path(src)
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)

    for item in src.rglob('*'):
        rel = item.relative_to(src)
        # Skip preserve paths if they already exist on the Pi
        rel_str = str(rel)
        if any(rel_str.startswith(p) or rel_str == p for p in preserve):
            pi_path = dst / rel
            if pi_path.exists():
                continue  # Don't overwrite installation-specific files
        if item.is_dir():
            (dst / rel).mkdir(parents=True, exist_ok=True)
        else:
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dst / rel)


def run_smoke_test(output_dir):
    """Run import smoke test on the exported package."""
    # Verify all key modules can be imported (syntax check at minimum)
    output = Path(output_dir)
    backend = output / 'backend'

    # Check all Python files compile
    errors = []
    for py_file in backend.rglob('*.py'):
        try:
            compile(py_file.read_text(encoding='utf-8'), str(py_file), 'exec')
        except SyntaxError as exc:
            errors.append(f'{py_file}: {exc}')

    # Verify joint_map.json
    map_file = output / 'joint_map.json'
    if not map_file.exists():
        errors.append('joint_map.json missing from export')
    else:
        try:
            verify_12_joints(map_file)
        except ValueError as exc:
            errors.append(f'joint_map.json invalid: {exc}')

    # Check backend directory exists
    if not backend.exists():
        errors.append('backend/ directory missing from export')

    return errors


def main():
    parser = argparse.ArgumentParser(description='Export Gen 3 runtime for Raspberry Pi')
    parser.add_argument('--output-dir', type=str, default=str(DEFAULT_OUTPUT),
                        help='Output directory for Pi package')
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f'Exporting Gen 3 runtime to {output_dir}')

    # 1. Verify source joint_map.json has 12 joints
    print('Verifying source joint_map.json...')
    src_map = verify_12_joints(SRC_MAP)
    print(f'  OK: 12 joints, calibrated={src_map["calibrated"]}, speed={src_map["speed"]} cts/s')

    # 2. Copy backend tree, preserving installation-specific files
    print('Copying backend tree...')
    copy_tree_with_preserve(SRC_BACKEND, output_dir / 'backend', PRESERVE_PATHS)

    # 3. Copy joint_map.json (may be edited for installation - copy as-is)
    shutil.copy2(SRC_MAP, output_dir / 'joint_map.json')

    # 4. Copy supporting files
    for name in ['run_pitch_gait.py', 'ik.py', 'gait.py', 'controller_node.py', 'simulation.py', 'test_3d_snake.py']:
        src = ROOT / 'generations/gen3-experimental-3d' / name
        if src.exists():
            shutil.copy2(src, output_dir / name)

    # 5. Generate manifest
    print('Generating manifest...')
    manifest = {
        'exported_at': time.time(),
        'exported_at_iso': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'source_root': str(ROOT),
        'source_commit': None,  # filled by git if available
        'joint_map': {
            'joints': len(src_map['joints']),
            'calibrated': src_map['calibrated'],
            'speed': src_map['speed'],
            'tracking_error': src_map.get('tracking_error'),
            'tracking_timeout': src_map.get('tracking_timeout'),
        },
        'files': {},
        'intentional_differences': PI_DIFFERENCES,
        'preserve_on_pi': PRESERVE_PATHS,
    }

    # Try to get git commit
    try:
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT),
                                capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            manifest['source_commit'] = result.stdout.strip()
    except Exception:
        pass

    # Compute checksums for all exported files
    for item in sorted(output_dir.rglob('*')):
        if item.is_file():
            rel = str(item.relative_to(output_dir))
            manifest['files'][rel] = {
                'sha256': sha256_file(item),
                'size': item.stat().st_size,
            }

    manifest_path = output_dir / 'manifest.json'
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)

    print(f'  Manifest written to {manifest_path}')

    # 6. Run export smoke test
    print('Running export smoke test...')
    errors = run_smoke_test(output_dir)
    if errors:
        print('  SMOKE TEST FAILED:')
        for exc in errors:
            print(f'    - {exc}')
        sys.exit(1)
    print('  OK: All modules compile, joint_map.json valid (12 joints)')

    print(f'\nExport complete: {output_dir}')
    print(f'  Files: {len(manifest["files"])}')
    print(f'  Preserve on Pi (never overwrite): {PRESERVE_PATHS}')
    print(f'  Intentional differences: {PI_DIFFERENCES}')


if __name__ == '__main__':
    main()
