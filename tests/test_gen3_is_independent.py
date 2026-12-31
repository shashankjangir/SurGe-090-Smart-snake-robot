"""Gen 3 must run without anything from legacy/. This test never opens legacy/."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GEN3 = ROOT / 'generations/gen3-experimental-3d'
PROBE = """import sys; sys.path.insert(0, sys.argv[1])
from web_dashboard.web_app import app
print(*(str(r) for r in app.url_map.iter_rules()))
print(*(m.__file__ for m in list(sys.modules.values()) if getattr(m, '__file__', None)), sep='|')"""
CODE = {'.py', '.js', '.cjs', '.html', '.css', '.cpp', '.h', '.ini'}
SKIPPED = {'effects-lab', 'effects-lab-src', 'vendor', 'node_modules', 'preserved-3d-gen3', 'runs', 'policy_runs'}


class Gen3IsIndependent(unittest.TestCase):
    def test_dashboard_loads_nothing_from_legacy(self):
        out = subprocess.run([sys.executable, '-B', '-c', PROBE, str(GEN3 / 'backend')],
                             capture_output=True, text=True, check=True).stdout
        routes, modules = out.strip().split('\n')[-2:]
        self.assertNotIn(str(ROOT / 'legacy'), modules)
        self.assertFalse(set(routes.split()) & {'/api/status', '/api/start', '/api/stop', '/api/connect',
                                                '/api/params', '/api/set_path', '/api/controller', '/3d'})

    def test_no_source_file_points_at_legacy(self):
        self.assertNotIn('legacy', (ROOT / 'platformio.ini').read_text(encoding='utf-8'))
        pattern = re.compile(r'legacy[/\\\\]|gen1-dynamixel|gen2-st3215|gen21')
        for path in GEN3.rglob('*'):
            if path.suffix in CODE and not SKIPPED.intersection(path.parts):
                self.assertIsNone(pattern.search(path.read_text(encoding='utf-8', errors='replace')), path)


if __name__ == '__main__':
    unittest.main()
