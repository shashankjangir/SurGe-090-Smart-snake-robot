"""Unit tests for Phase 1 & 2 PathGaitBrain and Phase 3 selector syntax."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from gait import load_map, validate_gait
from surge_control.gen3 import GaitMotionGenerator
from surge_control.spatial_route import SpatialRoute
from training.autonomous_brain import ISOTROPIC_STAGES, PathGaitBrain, TURNING_STAGES, UNSTICK_STAGES, YAW_ONLY_STAGES


class AutonomousBrainTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_map()
        self.brain = PathGaitBrain(ROOT / "training" / "repertoire.json")

    def test_phase1_straight_corner_stalled_selection(self):
        # Straight ahead target
        stage_s, params_s, reason_s = self.brain.select_gait({"target": [2.0, 0.0]}, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 1.0, self.cfg)
        self.assertIn("straight", reason_s)
        validate_gait(self.cfg, math.radians(params_s["yaw"]), math.radians(params_s["pitch"]), math.radians(params_s.get("bias", 0.0)),
                      params_s["frequency"], math.radians(params_s["lag"]), math.radians(params_s["offset"]), 10.0, 2.0,
                      speed=self.cfg["speed"], pitch_freq_ratio=params_s.get("pitch_freq_ratio", 1.0))

        # Sharp corner (60 deg left)
        stage_c, params_c, reason_c = self.brain.select_gait({"target": [0.5, 0.86]}, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 2.0, self.cfg)
        self.assertIn("corner", reason_c)
        self.assertIn(stage_c, TURNING_STAGES)

        # Stalled segment (>3s)
        stage_u, params_u, reason_u = self.brain.select_gait({"target": [1.0, 0.0]}, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 5.0, self.cfg, stall_time_s=4.0)
        self.assertIn("stalled", reason_u)
        self.assertIn(stage_u, UNSTICK_STAGES)

    def test_phase2_slick_floor_switches_to_isotropic(self):
        self.brain.active_stage = "lateral_undulation"
        self.brain.active_expected_mps = 0.12
        # Simulate 2.2s with near-zero displacement -> slick floor triggered
        for t in (0.0, 0.8, 1.6, 2.2):
            self.brain.update_traction({"position": [0.005 * t, 0.0, 0.06], "yaw": 0.0}, t)
        self.assertTrue(self.brain.slick_floor)
        stage, _, reason = self.brain.select_gait({"target": [2.0, 0.0]}, {"position": [0.01, 0.0, 0.06], "yaw": 0.0}, 2.3, self.cfg)
        self.assertIn("slick", reason)
        self.assertNotIn(stage, YAW_ONLY_STAGES)
        self.assertIn(stage, ISOTROPIC_STAGES)

    def test_cross_fade_with_spatial_route(self):
        route = SpatialRoute([[0.0, 0.0], [1.5, 0.0], [1.5, 1.5]])
        cfg = dict(self.cfg, speed=3000)
        gen = GaitMotionGenerator(cfg, {
            "yaw": math.radians(5.0), "pitch": 0.0, "bias": 0.0,
            "frequency": 0.1, "lag": math.radians(72.0), "offset": 0.0, "speed": 3000,
        }, 30.0, 2.0)
        status = self.brain.step(route, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 2.0, cfg, gen)
        self.assertEqual(status["reason"], "straight:starting_gait")
        status = self.brain.step(route, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 10.1, cfg, gen)
        self.assertTrue(status["active_stage"])
        targets, _ = gen.evaluate(10.3)
        self.assertEqual(len(targets), 12)

    def test_no_safe_gait_keeps_current_generator_revision(self):
        config = dict(self.cfg, speed=10)
        route = SpatialRoute([[0.0, 0.0], [1.5, 0.0]])
        gen = GaitMotionGenerator(config, {
            "yaw": 0.0, "pitch": 0.0, "bias": 0.0, "frequency": 0.1,
            "lag": 0.0, "offset": 0.0, "speed": 10,
        }, 20.0, 2.0)
        status = self.brain.step(route, {"position": [0.0, 0.0, 0.06], "yaw": 0.0}, 2.0, config, gen)
        self.assertIsNone(status["active_stage"])
        self.assertIn("no_gait_within_limits", status["reason"])
        self.assertEqual(gen.current_revision, 1)
        self.assertIsNone(gen.transition)


if __name__ == "__main__":
    unittest.main()
