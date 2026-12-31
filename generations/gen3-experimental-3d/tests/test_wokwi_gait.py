"""Check the Wokwi export and compare the native gait with the Gen 3 model."""
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

GEN3 = Path(__file__).resolve().parents[1]
WOKWI = GEN3 / "wokwi"
sys.path.insert(0, str(GEN3))
import gait


class WokwiTests(unittest.TestCase):
    def test_exports_match_live_map(self):
        subprocess.run([sys.executable, "-B", str(WOKWI / "sync_map.py"), "--check"], check=True)

    @unittest.skipUnless(shutil.which("g++"), "requires g++ for the native gait")
    def test_native_gait_matches_gen3(self):
        cases = (
            (40, 25, 0, .5, 90, 90, 20, 2),
            (40, 20, 0, .5, 96, 90, 20, 2),
            (0, 25, 0, .4, 72, 0, 20, 2),
            (20, 15, -12, -.3, -80, -45, 10, 2),
            (120, 0, 0, .1, 90, 0, 20, 4),  # The full 120 degrees fits.
            (75, 0, 65, .05, 90, 0, 20, 4),  # Travel exceeds map.
            (90, 0, 0, .6, 90, 0, 20, 1),  # Speed exceeds map.
            (40, 25, 0, .5, 90, 90, 3, 2),  # Ramps overlap.
        )
        samples = (0, .123, 1.27, 2.13, 5.71, 9.83, 19.31, 20)
        case_rows = ",\n".join("{" + ", ".join(map(str, row)) + "}" for row in cases)
        sample_values = ", ".join(map(str, samples))
        source = f"""
#include "gait_model.h"
#include <cassert>
#include <iostream>
int main() {{
  for (const Joint &joint : kJoints) {{
    assert(pulseFor(joint, joint.low) == 500);
    assert(pulseFor(joint, joint.zero) == 1450);
    assert(pulseFor(joint, joint.high) == 2400);
  }}
  const Gait cases[] = {{{case_rows}}};
  const double samples[] = {{{sample_values}}};
  for (const Gait &gait : cases) {{
    const bool valid = validGait(gait);
    std::cout << valid << '\\n';
    if (!valid) continue;
    for (double time : samples) {{
      int targets[kJointCount];
      targetsAt(gait, time, targets);
      for (int target : targets) std::cout << target << ' ';
      std::cout << '\\n';
    }}
  }}
}}
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gait.cpp"
            path.write_text(source, encoding="utf-8")
            binary = path.with_suffix(".exe")
            subprocess.run(["g++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(WOKWI), str(path), "-o", str(binary)], check=True)
            actual = subprocess.check_output([str(binary)], text=True).splitlines()

        config = gait.load_map()
        expected = []
        for yaw, pitch, bias, hz, lag, offset, duration, ramp in cases:
            params = (*map(math.radians, (yaw, pitch, bias)), hz,
                      math.radians(lag), math.radians(offset), duration, ramp)
            try:
                gait.validate_gait(config, *params)
            except ValueError:
                expected.append("0")
                continue
            expected.append("1")
            for sample in samples:
                targets = gait.targets_at(sample, config, *params)
                expected.append(" ".join(str(targets[j["id"]]) for j in config["joints"]))
        self.assertEqual([line.rstrip() for line in actual], expected)
