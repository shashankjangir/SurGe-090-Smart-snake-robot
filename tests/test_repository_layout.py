"""The layout check must work without private files from the original machine."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    'verify_layout', Path(__file__).resolve().parents[1] / 'tools/verify_layout.py')
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


class LayoutTests(unittest.TestCase):
    def test_portable_export_and_missing_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                'generations/gen2-st3215/README.md',
                'generations/gen3-experimental-3d/README.md',
                'generations/gen3-experimental-3d/joint_map.json',
                'generations/gen3-experimental-3d/cad/ST3215.step',
                'generations/gen3-experimental-3d/cad/Servo Driver with ESP32.step',
                'gen3-experimental-3d/cad/segments_v1/export.py',
                'docs/GEN3_HANDOFF.md', 'docs/REPOSITORY_LAYOUT.md',
                'generations/gen2-st3215/firmware/receiver_gen2_1/receiver_gen2_1.cpp',
                'generations/gen2-st3215/firmware/transmitter_gen2_1/transmitter_gen2_1.cpp',
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            (root / 'platformio.ini').write_text(
                '[platformio]\nsrc_dir = generations/gen2-st3215/firmware\n')
            self.assertEqual(layout.verify(root), 0)
            templates = root / 'generations/gen3-experimental-3d/backend/web_dashboard/templates'
            templates.mkdir(parents=True)
            (templates / 'index.html').write_text('<script src="/static/missing.js"></script>')
            with self.assertRaisesRegex(AssertionError, 'missing.js'):
                layout.verify(root)
