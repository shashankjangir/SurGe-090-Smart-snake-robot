"""Offline unit and smoke tests for Gen 3 headless gait training."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gait import NUM_JOINTS, load_map
from simulation import SimulationInterface
from training.domain_rand import EpisodeDynamics
from training.gait_evaluator import evaluate_candidate
from training.train_gait import train_stage


class TrainingPipelineTests(unittest.TestCase):
    def test_safety_gate_rejects_out_of_bounds_gait(self):
        config = load_map()
        bad_params = {
            "yaw": 91.0,
            "pitch": 0.0,
            "bias": 0.0,
            "frequency": 0.3,
            "lag": 72.0,
            "offset": 0.0,
        }
        res = evaluate_candidate(None, config, bad_params, EpisodeDynamics(), duration=2.0, ramp=1.0)
        self.assertFalse(res["valid"])
        self.assertEqual(res["score"], -1000.0)

    def test_simulation_reset_restores_pose_velocity_and_mass_scale(self):
        config = load_map()
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            base_mass = sim._base_masses[0]
            sim.p.resetBasePositionAndOrientation(sim.body, [0.4, -0.2, 0.25], [0, 0, 0, 1])
            sim.p.resetJointState(sim.body, 0, targetValue=0.4, targetVelocity=1.2)

            sim.reset(lateral_friction=0.6, anisotropic_x=0.15, mass_scale=1.1)
            pos, _ = sim.p.getBasePositionAndOrientation(sim.body)
            lin_vel, ang_vel = sim.p.getBaseVelocity(sim.body)
            j0_pos, j0_vel, _, _ = sim.p.getJointState(sim.body, 0)
            scaled_mass = sim.p.getDynamicsInfo(sim.body, -1)[0]

            self.assertAlmostEqual(pos[0], 0.0, places=5)
            self.assertAlmostEqual(pos[1], 0.0, places=5)
            self.assertAlmostEqual(pos[2], 0.06, places=5)
            self.assertEqual(list(lin_vel), [0.0, 0.0, 0.0])
            self.assertEqual(list(ang_vel), [0.0, 0.0, 0.0])
            self.assertAlmostEqual(j0_pos, 0.0, places=5)
            self.assertAlmostEqual(j0_vel, 0.0, places=5)
            self.assertAlmostEqual(scaled_mass, base_mass * 1.1, places=4)

            # Second reset with mass_scale=0.9 must scale from base_mass, not 1.1 * base_mass.
            sim.reset(mass_scale=0.9)
            rescaled_mass = sim.p.getDynamicsInfo(sim.body, -1)[0]
            self.assertAlmostEqual(rescaled_mass, base_mass * 0.9, places=4)
            self.assertEqual(len(sim.link_positions()), NUM_JOINTS + 1)
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)

    def test_single_episode_rollout_and_cem_smoke(self):
        config = load_map()
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            res = evaluate_candidate(
                sim,
                config,
                {"yaw": 35.0, "pitch": 20.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 90.0},
                EpisodeDynamics(),
                duration=2.0,
                ramp=1.0,
            )
            self.assertTrue(res["valid"])
            self.assertTrue(all(k in res for k in ("score", "forward_m", "lateral_drift_m", "max_roll_deg")))
        finally:
            sim.disconnect()

    def test_cmaes_train_stage_smoke(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            best_path = Path(tmpdir) / "best_gaits.json"
            record = train_stage(
                "caterpillar_pitch",
                rounds=1,
                pop_size=4,
                elite_k=2,
                duration=2.0,
                ramp=1.0,
                workers=1,
                seed=7,
                best_path=best_path,
            )
            self.assertTrue(best_path.exists())
            saved = json.loads(best_path.read_text(encoding="utf-8"))
            self.assertIn("caterpillar_pitch", saved["stages"])
            self.assertIn("bench_score", record)

    def test_gen3_dashboard_ml_training_route_and_endpoint(self):
        backend_dir = Path(__file__).resolve().parents[1] / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from web_dashboard.web_app import create_app

        app = create_app()
        client = app.test_client()
        page = client.get("/gen3")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('id="tab-ml-training"', html)
        self.assertIn('id="panel-ml-training"', html)
        self.assertIn('id="ml-nn-canvas"', html)

        api = client.get("/api/gen3/ml/gaits")
        self.assertEqual(api.status_code, 200)
        payload = api.get_json()
        self.assertIn("stages", payload)
        self.assertIn("repertoire", payload)
        self.assertTrue(payload["available"])

        ml_status = client.get("/api/gen3/ml/status")
        self.assertEqual(ml_status.status_code, 200)
        self.assertFalse(ml_status.get_json()["running"])
        # Mutation routes work directly in local-only mode without operator login
        self.assertNotEqual(client.post("/api/gen3/ml/train", json={"stage": "lateral_undulation"}).status_code, 403)
        self.assertEqual(client.post("/api/gen3/ml/stop", json={}).status_code, 200)

    def test_closed_loop_residual_suite_returns_speed_ratio(self):
        from training.closed_loop import POLICY_KEYS
        from training.train_gait import evaluate_benchmark

        config = load_map()
        params = {k: 0.0 for k in POLICY_KEYS}
        params["_base_params"] = {"yaw": 35.0, "pitch": 20.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 90.0}
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            res = evaluate_benchmark(
                params,
                stage="closed_loop_residual",
                duration=2.0,
                ramp=1.0,
                sim=sim,
                config=config,
            )
            self.assertTrue(res["valid"])
            self.assertIn("speed_ratio", res)
        finally:
            sim.disconnect()

    def test_cmaes_and_repertoire_and_system_id_and_closed_loop(self):
        import numpy as np
        from training.cmaes import CMAES
        from training.closed_loop import ClosedLoopResidualPolicy, POLICY_KEYS, evaluate_closed_loop
        from training.repertoire import behavior_cell, load_repertoire, update_repertoire
        from training.system_id import estimate_hardware_dynamics

        # 1. CMA-ES converges toward optimum on 3D quadratic
        rng = np.random.default_rng(123)
        target = np.array([2.0, -1.0, 0.5])
        opt = CMAES(np.array([0.0, 0.0, 0.0]), np.array([1.5, 1.5, 1.5]),
                    np.array([-5.0, -5.0, -5.0]), np.array([5.0, 5.0, 5.0]), pop_size=12, elite_k=4)
        for _ in range(15):
            cands = opt.ask(rng)
            scores = -np.sum((cands - target) ** 2, axis=1)
            mean = opt.tell(cands, scores)
        self.assertLess(float(np.linalg.norm(mean - target)), 0.5)

        # 2. MAP-Elites repertoire stores best per niche
        with tempfile.TemporaryDirectory() as tmpdir:
            rep_path = Path(tmpdir) / "repertoire.json"
            m1 = {"valid": True, "score": 0.5, "forward_m": 1.0, "delta_yaw_deg": 0.0}
            m2 = {"valid": True, "score": 0.9, "forward_m": 1.0, "delta_yaw_deg": 0.0}
            self.assertTrue(update_repertoire("lateral_undulation", {"yaw": 35}, m1, path=rep_path))
            self.assertTrue(update_repertoire("lateral_undulation", {"yaw": 38}, m2, path=rep_path))
            cells = load_repertoire(rep_path)["cells"]
            self.assertEqual(cells[behavior_cell(m2)]["score"], 0.9)

            # 3. System-ID learns from recorded hardware JSON.
            self.assertFalse(estimate_hardware_dynamics(Path(tmpdir))["calibrated"])
            (Path(tmpdir) / "web-test.json").write_text(json.dumps({"execution": "hardware"}), encoding="utf-8")
            samples = Path(tmpdir) / 'samples'
            samples.mkdir()
            (samples / "web-test.json").write_text(json.dumps([
                dict(stage='motion', interval_s=.05, id=1, target_counts=2100, position_counts=2095, velocity_raw=0),
                dict(stage='motion', interval_s=.05, id=1, target_counts=2120, position_counts=2112, velocity_raw=20),
            ]), encoding="utf-8")
            fit = estimate_hardware_dynamics(Path(tmpdir))
            self.assertTrue(fit["calibrated"])
            self.assertEqual(fit["samples"], 2)

        # 4. Closed-loop residual policy respects joint bounds and evaluates cleanly in PyBullet
        config = load_map()
        policy = ClosedLoopResidualPolicy(np.zeros(len(POLICY_KEYS)))
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            res = evaluate_closed_loop(
                sim, config,
                {"yaw": 35.0, "pitch": 0.0, "bias": 0.0, "frequency": 0.35, "lag": 72.0, "offset": 0.0},
                np.zeros(len(POLICY_KEYS)),
                EpisodeDynamics(),
                duration=2.0, ramp=1.0,
            )
            self.assertTrue(res["valid"])
            self.assertIn("mech_energy_j", res)
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)
            policy_targets = policy.compute_targets(
                {j["id"]: j["zero"] for j in config["joints"]},
                config,
                {j["id"]: float(j["zero"]) for j in config["joints"]},
                {j["id"]: 0.0 for j in config["joints"]},
                0.1, 0.0,
            )
            for j in config["joints"]:
                self.assertTrue(j["min"] <= policy_targets[j["id"]] <= j["max"])

    def test_isotropic_2_1_sinus_lifting_and_benchmark_regime(self):
        from training.domain_rand import benchmark_suite
        suite_names = [name for name, _ in benchmark_suite()]
        self.assertIn("isotropic_tile", suite_names)
        iso_dyn = dict(benchmark_suite())["isotropic_tile"]
        self.assertEqual(iso_dyn.anisotropic_x, 1.0)

        config = load_map()
        sim = SimulationInterface(config, headless=True)
        try:
            sim.connect()
            res = evaluate_candidate(
                sim,
                config,
                {"yaw": 38.0, "pitch": 18.0, "bias": 0.0, "frequency": 0.35, "lag": 65.0, "offset": -90.0, "pitch_freq_ratio": 2.0},
                iso_dyn,
                duration=2.0,
                ramp=1.0,
                stage="sinus_lift_2_1",
            )
            self.assertTrue(res["valid"])
        finally:
            sim.disconnect()

    def test_urdf_export_and_policy_loader(self):
        from tools.export_urdf import export_urdf
        from training.closed_loop import ClosedLoopResidualPolicy, load_any_policy

        with tempfile.TemporaryDirectory() as tmpdir:
            urdf = export_urdf(Path(tmpdir) / "gen3_snake.urdf")
            text = urdf.read_text(encoding="utf-8")
            self.assertEqual(text.count("<link "), 13)
            self.assertEqual(text.count("<joint "), 12)
            policy = load_any_policy(Path(tmpdir))
            self.assertIsInstance(policy, ClosedLoopResidualPolicy)



if __name__ == "__main__":
    unittest.main()
