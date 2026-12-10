"""Offline tests for Gen 3 12-DOF forward/inverse kinematics and /api/gen3/ik/solve."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from gait import NUM_JOINTS, load_map
from ik import forward_kinematics, solve_ik


class InverseKinematicsTests(unittest.TestCase):
    def test_neutral_forward_kinematics_chain(self):
        cfg = load_map()
        head, links = forward_kinematics(np.zeros(NUM_JOINTS), cfg)
        self.assertEqual(len(links), NUM_JOINTS + 1)
        self.assertGreater(head[0], 0.5)
        self.assertAlmostEqual(head[1], 0.0, places=5)
        self.assertAlmostEqual(head[2], 0.0, places=5)

    def test_solve_ik_converges_within_bounds_and_anchors_tail(self):
        cfg = load_map()
        res = solve_ik([0.52, 0.10, 0.14], cfg, anchor_tail_joints=4)
        self.assertTrue(res["converged"], f"IK did not converge: {res}")
        self.assertLess(res["error_m"], 0.005)
        for sid in ("9", "10", "11", "12"):
            self.assertEqual(res["angles_deg"][sid], 0.0)
        for j in cfg["joints"]:
            cnt = res["targets"][str(j["id"])]
            self.assertTrue(j["min"] <= cnt <= j["max"])

    def test_ik_solve_endpoint(self):
        import time
        from web_dashboard.web_app import create_app

        app = create_app()
        try:
            client = app.test_client()
            ok = client.post("/api/gen3/ik/solve", json={"x": 0.52, "y": -0.1, "z": 0.14, "anchor_tail_joints": 4})
            self.assertEqual(ok.status_code, 200)
            body = ok.get_json()
            self.assertTrue(body["converged"])
            self.assertEqual(len(body["targets"]), NUM_JOINTS)
            self.assertEqual(body['map_revision'], app.config['GEN3'].get_map_revision())
            stale = client.post('/api/gen3/start', json={
                'request_id': 'stale-ik', 'mode': 'pose', 'execution': 'preview',
                'pose': body['angles_deg'], 'expected_map_revision': 'older-map',
            })
            self.assertEqual(stale.status_code, 400)
            self.assertIn('Calibration changed', stale.get_json()['error'])

            bad = client.post("/api/gen3/ik/solve", json={"x": "nan"})
            self.assertEqual(bad.status_code, 400)
        finally:
            app.config["GEN3"].close()
            app.config["CONTROL"].close()


if __name__ == "__main__":
    unittest.main()
