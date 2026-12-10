"""Check repository paths and dashboard assets without opening hardware."""
from pathlib import Path
import configparser
import re

ROOT = Path(__file__).resolve().parents[1]


def verify(root=ROOT):
    for name in ('docs/GEN3_HANDOFF.md', 'docs/REPOSITORY_LAYOUT.md', 'platformio.ini',
                 'generations/gen2-st3215/README.md', 'generations/gen3-experimental-3d/README.md',
                 'generations/gen3-experimental-3d/joint_map.json',
                 'generations/gen3-experimental-3d/cad/ST3215.step',
                 'generations/gen3-experimental-3d/cad/Servo Driver with ESP32.step',
                 'gen3-experimental-3d/cad/segments_v1/export.py'):
        assert (root / name).is_file(), name
    config = configparser.ConfigParser()
    config.read(root / 'platformio.ini')
    firmware = config['platformio']['src_dir']
    assert firmware == 'generations/gen2-st3215/firmware', firmware
    assert (root / firmware / 'receiver_gen2_1/receiver_gen2_1.cpp').is_file()
    assert (root / firmware / 'transmitter_gen2_1/transmitter_gen2_1.cpp').is_file()
    web = root / 'generations/gen3-experimental-3d/backend/web_dashboard'
    assets = set()
    for template in (web / 'templates').rglob('*.html'):
        source = template.read_text(encoding='utf-8')
        references = re.findall(r'(?:src|href)="/static/([^"?]+)', source)
        for reference in references:
            assert (web / 'static' / reference).is_file(), f'{template.name}: {reference}'
            assets.add(reference)
    return len(assets)


if __name__ == '__main__':
    print(f'Layout OK: {verify()} dashboard asset paths verified.')
