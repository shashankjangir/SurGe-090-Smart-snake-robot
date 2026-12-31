"""Simulated body sensors against MuJoCo itself, and their way to the Sensors page."""
import importlib.util
import math
from pathlib import Path
import sys
import time
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'backend')]
from gait import load_map
from physics import sensors
from surge_control.sensors import parse, simulation_lines

spec = importlib.util.spec_from_file_location('simulated_sensor_web', ROOT / 'backend/web_dashboard/web_app.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)


@unittest.skipUnless(importlib.util.find_spec('mujoco'), 'MuJoCo is not installed')
class SimulatedSensorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from physics.mujoco_sim import MujocoSimulation
        cls.sim = MujocoSimulation(load_map())
        cls.sim.connect()

    def use(self, name, difficulty=.5):
        from physics.scenes import make_scene
        self.sim.scene = make_scene(name, difficulty, 3)
        self.sim.reset()

    def pose(self, spread, rng):
        data = self.sim.data
        data.qpos[:2] = np.array(self.sim.scene['origin']) + rng.uniform([-.6, -.5], [.8, .5])
        data.qpos[2] = rng.uniform(.05, .12)
        q = rng.normal(size=4) * [1, .1, .15, .8]
        data.qpos[3:7] = q / np.linalg.norm(q)
        data.qpos[7:] = rng.uniform(-spread, spread, 12)
        data.qvel[:] = rng.uniform(-2, 2, len(data.qvel))
        self.sim.mujoco.mj_forward(self.sim.model, data)

    def test_segment_directions_and_turning_speeds_match_mujoco(self):
        self.use('tile')
        rng, m = np.random.default_rng(3), self.sim.mujoco
        for _ in range(5):
            self.pose(1.2, rng)
            turn, spin = sensors.segment_motion(self.sim.data.qpos[None], self.sim.data.qvel[None], self.sim.sensors.axes)
            for i, body in enumerate(self.sim.links):
                np.testing.assert_allclose(sensors.rotation(turn[0, i]).ravel(), self.sim.data.xmat[body], atol=1e-9)
                speed = np.zeros(6)
                m.mj_objectVelocity(self.sim.model, self.sim.data, m.mjtObj.mjOBJ_XBODY, body, speed, 1)
                np.testing.assert_allclose(spin[0, i], speed[:3], atol=1e-9)

    def test_pads_carry_the_weight_and_roll_moves_it_to_one_side(self):
        self.use('tile')
        self.sim.step(1)
        force = self.sim.data.sensordata.reshape(13, 2)
        self.assertAlmostEqual(force.sum() / 2, self.sim.model.body_mass.sum() * 9.81, delta=.3)
        for roll, side in ((25, 1), (-25, 0)):   # rolling to the right (+x) puts the load on the right pad
            self.sim.reset()
            self.sim.data.qpos[3:7] = [math.cos(math.radians(roll) / 2), math.sin(math.radians(roll) / 2), 0, 0]
            self.sim.step(.15)
            force = self.sim.data.sensordata.reshape(13, 2).sum(0)
            self.assertGreater(force[side], 5 * force[1 - side] + 5, roll)
        self.assertLess(sensors.pad_millivolts(0), 10)
        self.assertEqual(sensors.pad_millivolts(500), sensors.PAD_FULL_MV)

    def test_distance_rays_match_mujoco_in_every_environment(self):
        from physics.scenes import SCENES
        rng, checked = np.random.default_rng(1), 0
        for name in SCENES:
            self.use(name, .9)
            rough, wrong, total = bool(self.sim.scene['rough']), 0, 0
            for _ in range(6):
                self.pose(0, rng)
                q = self.sim.data.qpos[None]
                frame = sensors.rotation(q[:, 3:7])
                start = q[:, :3] + np.einsum('nij,j->ni', frame, sensors.AHEAD_AT)
                along = np.einsum('nij,rj->nri', frame, self.sim.sensors.ahead)
                world = self.sim.sensors.world
                inside = any((np.abs(world._local(world.boxes, [0], int(world.box_count[0]), start, along)[0][0, 0])
                              < world.boxes['half'][0, :world.box_count[0]]).all(1))
                rods = world._local(world.rods, [0], int(world.rod_count[0]), start, along)[0][0, 0]
                inside |= any((np.hypot(rods[:, 0], rods[:, 1]) < world.rods['size'][0, :len(rods), 0]) & (np.abs(rods[:, 2]) < world.rods['size'][0, :len(rods), 1]))
                if inside:
                    continue  # the random pose put the sensor inside an obstacle
                for ray, mine in zip(along[0], self.sim.sensors.world.rays(start, along)[0]):
                    hit = np.zeros(1, np.int32)
                    true = self.sim.mujoco.mj_ray(self.sim.model, self.sim.data, start[0], ray, None, 1, self.sim.links[0], hit)
                    if hit[0] < 0 or self.sim.model.geom_bodyid[hit[0]] or true > 2.4:
                        continue
                    if rough and mine == 0:
                        continue  # started below the ground
                    total += 1
                    wrong += abs(mine - true) > (.03 if rough else 1e-3)
            checked += total
            self.assertLessEqual(wrong, .08 * total if rough else 0, name)
        self.assertGreater(checked, 1000)

    def test_a_wall_ahead_is_seen_at_its_distance(self):
        self.use('tile')
        self.sim.scene = dict(self.sim.scene, boxes=[dict(pos=[1.5, 0, .5], half=[.05, 2, .5], quat=[1, 0, 0, 0], friction=None)])
        self.sim.reset()
        self.sim.step(.2)
        head = self.sim.data.qpos[0] + sensors.AHEAD_AT[0]
        for _ in range(3):
            self.sim.step(.05)
            reading = self.sim.body_readings()
        top = reading['forward'][0][:4]   # upper row looks over the floor
        self.assertAlmostEqual(np.nanmin(top) / 1000, (1.45 - head) / math.cos(sensors.ZONE_ANGLES[1]), delta=.12)
        self.assertTrue(30 < reading['down'][0] < 80, reading['down'])

    def test_head_readings_use_the_text_of_the_real_board(self):
        self.use('tile')
        self.sim.step(.5)
        self.sim.body_readings()
        rows = [parse(line) for line in simulation_lines(self.sim.sensors.now, 4)]
        self.assertEqual([r['kind'] for r in rows], ['motion', 'distance'])
        self.assertTrue(30 < rows[1]['down'] < 80)
        self.assertEqual(list(simulation_lines(None, 1)), [])

    def test_simulated_head_reaches_the_sensors_page(self):
        app = web.create_app()
        control = app.config['GEN3']
        self.addCleanup(control.close)
        self.addCleanup(app.config['SENSORS'].close)
        client = app.test_client()

        def wait(check):
            end = time.monotonic() + 15
            while time.monotonic() < end:
                state = client.get('/api/sensors').get_json()
                if check(state):
                    return state
                time.sleep(.05)
            self.fail(state)
        self.assertEqual(client.post('/api/sensors/connect', json=dict(port='simulation')).status_code, 202)
        self.assertIsNone(wait(lambda s: s['state'] == 'connected')['head'])
        self.assertEqual(client.post('/api/gen3/simulation/connect', json={}).status_code, 202)
        wait(lambda s: s['distance'] and s['head']['live'])
        self.assertEqual(client.post('/api/sensors/straight', json={}).status_code, 200)
        self.assertLess(max(abs(v) for v in client.get('/api/sensors').get_json()['head']['turn']), 1)


if __name__ == '__main__':
    unittest.main()
