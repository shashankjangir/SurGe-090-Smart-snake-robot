"""Check repository paths and dashboard assets without opening hardware."""
from pathlib import Path
import configparser
import csv
import re

ROOT = Path(__file__).resolve().parents[1]


def verify(root=ROOT):
    assert (root / 'generations/gen3-experimental-3d/README.md').is_file()
    # Gen 1 and Gen 2 are locked in legacy/; only their presence is checked.
    for name in ('gen1-dynamixel', 'gen2-st3215'):
        assert (root / 'legacy' / name).is_dir(), name
        assert not (root / 'generations' / name).exists(), f'{name} belongs in legacy/'
    assert not (root / 'gen3-experimental-3d').exists(), 'Gen 3 belongs in generations/'
    for name in ('docs/GEN3_HANDOFF.md', 'docs/REPOSITORY_LAYOUT.md',
                 'docs/reorganization/moves.csv', 'platformio.ini',
                 'generations/gen3-experimental-3d/joint_map.json'):
        assert (root / name).is_file(), name
    config = configparser.ConfigParser()
    config.read(root / 'platformio.ini')
    firmware = config['platformio']['src_dir']
    assert firmware == 'generations/gen3-experimental-3d/firmware', firmware
    assert (root / firmware / 'receiver_gen2_1/receiver_gen2_1.cpp').is_file()
    assert (root / firmware / 'transmitter_gen2_1/transmitter_gen2_1.cpp').is_file()
    with (root / 'docs/reorganization/moves.csv').open(encoding='utf-8', newline='') as stream:
        moved = list(csv.DictReader(stream))
    destinations = [item['current_path'] for item in moved]
    assert len(set(destinations)) == len(destinations), 'Duplicate move destinations'
    for destination in destinations:
        path = (root / destination).resolve()
        assert path.is_relative_to(root.resolve()), destination
        # The historical move list also records private settings, caches and run logs.
    web = root / 'generations/gen3-experimental-3d/backend/web_dashboard'
    assets = set()
    for template in (web / 'templates').rglob('*.html'):
        source = template.read_text(encoding='utf-8')
        references = re.findall(r'(?:src|href)="/static/([^"?]+)', source)
        for reference in references:
            assert (web / 'static' / reference).is_file(), f'{template.name}: {reference}'
            assets.add(reference)
    return len(moved), len(assets)


if __name__ == '__main__':
    moved, assets = verify()
    print(f'Layout OK: {moved} move records and {assets} dashboard asset paths verified; no hardware opened.')
