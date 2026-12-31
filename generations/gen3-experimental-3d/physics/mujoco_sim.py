"""MuJoCo simulator with the same calls as simulation.SimulationInterface."""
import math

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS
from physics import scenes
from physics.model import TAIL_M, TIMESTEP, build_model, place_scene, servo_limits
from physics.params import load_params
from physics.sensors import BodySensors
from physics.servo import CONTROL_S, ServoBank


class MujocoSimulation:
    engine = "mujoco"

    def __init__(self, config, scene=None, params=None):
        self.config = config
        self.params = params or load_params()
        self.scene = scene or scenes.make_scene()
        self.armed = False
        self.time = 0.0
        self.model = self.data = None
        self.pending = []  # (apply_at, joint angles, speed)
        self.signs = np.array([j["sign"] for j in config["joints"]], float)
        self.zeros = np.array([j["zero"] for j in config["joints"]], float)
        self.ids = [j["id"] for j in config["joints"]]

    def connect(self):
        import mujoco
        self.mujoco = mujoco
        self.model = build_model(self.config, self.params)
        self.data = mujoco.MjData(self.model)
        self.links = np.array([mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, f"link{i}") for i in range(NUM_JOINTS + 1)])
        self.base = {k: getattr(self.model, k).copy() for k in ("body_mass", "body_inertia", "actuator_forcerange")}
        self.sensors = BodySensors(self.model, 1)
        self.reset()
        return True, f"MuJoCo {mujoco.__version__}: {self.scene['label']}"

    def reset(self, lateral_friction=None, delay=None, deadband=None, torque=None, mass_scale=1.0,
              slope_deg=0.0, origin=(scenes.HEAD_X, 0), heading=0.0):
        """Friction comes from the scene unless the gait trainer sets it."""
        servo = self.params["servo"]
        self.stop()
        self.time = 0.0
        self.origin = np.array([*self.scene["origin"], 0.0])
        scene = self.scene if lateral_friction is None else dict(self.scene, friction=lateral_friction)
        place_scene(self.model, scene, slope_deg)
        stall, self.no_load = servo_limits(self.params)
        self.settings = dict(delay=servo["delay_s"] if delay is None else delay,
                             deadband=servo["deadband_counts"] if deadband is None else deadband)
        self.model.body_mass[:] = self.base["body_mass"] * mass_scale
        self.model.body_inertia[:] = self.base["body_inertia"] * mass_scale
        self.model.actuator_forcerange[:] = self.base["actuator_forcerange"] * (1 if torque is None else min(1.0, torque / stall))
        self.mujoco.mj_setConst(self.model, self.data)
        self.mujoco.mj_resetData(self.model, self.data)
        height = self.params["body"]["radius_m"] + 0.003 + self.scene["spawn_z"]
        self.data.qpos[:7] = [origin[0] + self.origin[0], origin[1] + self.origin[1], height,
                              math.cos(heading / 2), 0, 0, math.sin(heading / 2)]
        self.bank = ServoBank(1, NUM_JOINTS, 0.0, self.no_load, self.settings["deadband"] / COUNTS_PER_RADIAN)
        self.mujoco.mj_forward(self.model, self.data)
        self.sensors.reset([0], [self.scene])
        self.reading, self.sensed_at = self.sensors.now, -math.inf
        self.touch, self.touch_steps = np.zeros(self.model.nsensordata), 0

    def blend_dynamics(self, settings):
        if "slope_deg" in settings:
            self.model.opt.gravity[:] = scenes.gravity(self.scene, settings["slope_deg"])
        for name in ("delay", "deadband"):
            if name in settings:
                self.settings[name] = settings[name]
        self.bank.deadband[:] = self.settings["deadband"] / COUNTS_PER_RADIAN

    def start(self):
        self.armed = True

    def stop(self):
        self.armed = False
        self.pending.clear()
        if self.data is not None:
            self.data.ctrl[:] = self.data.qpos[7:]
            self.data.qfrc_applied[:] = 0

    def disconnect(self):
        self.stop()
        self.model = self.data = None

    def write_positions(self, positions, speed):
        if not self.armed:
            raise RuntimeError("Simulation is not armed")
        angles = np.array([(positions[i] if i in positions else np.nan) for i in self.ids], float)
        self.pending.append((self.time + self.settings["delay"], (angles - self.zeros) / (self.signs * COUNTS_PER_RADIAN), speed))

    def step(self, seconds):
        for _ in range(max(1, round(seconds / TIMESTEP))):
            while self.pending and self.pending[0][0] <= self.time + 1e-9:
                _, angles, speed = self.pending.pop(0)
                self.bank.queue[0] = np.where(np.isnan(angles), self.bank.queue[0], angles)
                self.bank.speed[:] = min(speed / COUNTS_PER_RADIAN, self.no_load)
            if self.armed:
                self.data.ctrl[:] = self.bank.tick(0, self.data.qpos[None, 7:], TIMESTEP)[0]
            else:
                self.data.ctrl[:] = self.data.qpos[7:]  # torque off: gearbox drag only
            self.mujoco.mj_step(self.model, self.data)
            self.time += TIMESTEP
            self.touch += self.data.sensordata
            self.touch_steps += 1
        if not np.isfinite(self.data.qpos).all():
            raise RuntimeError("Simulation became unstable")

    def read_telemetry(self, dt=0.05):
        self.step(dt)
        return self.telemetry()

    def telemetry(self):
        stall, _ = servo_limits(self.params)
        rows = zip(self.ids, self.signs, self.zeros, self.data.qpos[7:], self.data.qvel[6:], self.joint_torques_and_velocities()[1])
        return {sid: dict(valid=True, position=round(zero + sign * q * COUNTS_PER_RADIAN),
                          velocity=round(sign * v * COUNTS_PER_RADIAN), load=round(1000 * sign * force / stall))
                for sid, sign, zero, q, v, force in rows}

    def joint_torques_and_velocities(self):
        # Output torque: the motor force left after its speed-dependent loss and gear friction.
        net = self.data.actuator_force + self.data.qfrc_passive[6:]
        return self.data.qvel[6:].tolist(), net.tolist()

    def body_readings(self):
        """What the sensors last reported, renewed 20 times a simulated second."""
        if self.time - self.sensed_at >= CONTROL_S - 1e-6:
            self.sensed_at = self.time
            touch = self.touch / self.touch_steps if self.touch_steps else self.data.sensordata
            self.reading = self.sensors.read(self.data.qpos[None], self.data.qvel[None], touch[None])
            self.touch, self.touch_steps = np.zeros(self.model.nsensordata), 0
        return self.reading

    def _link(self, body):
        # Same reference as PyBullet: the centre of mass of each body.
        w, x, y, z = self.data.xquat[body]
        return dict(position=(self.data.xipos[body] - self.origin).tolist(), quaternion=[float(x), float(y), float(z), float(w)])

    def link_poses(self):
        return [self._link(body) for body in self.links]

    def link_positions(self):
        return [pose["position"] for pose in self.link_poses()]

    def weight_n(self):
        return float(self.model.body_mass[self.links].sum()) * 9.81

    def center_of_mass(self):
        return (self.data.subtree_com[self.links[0]] - self.origin).tolist()

    def ends(self):
        """Head and tail XY, the two points an overhead camera can track on the robot."""
        head, last = self.links[0], self.links[-1]
        tail = self.data.xpos[last] - self.data.xmat[last].reshape(3, 3)[:, 0] * TAIL_M
        return (self.data.xpos[head] - self.origin)[:2].tolist(), (tail - self.origin)[:2].tolist()

    def head_pose(self):
        pose = self._link(self.links[0])
        forward = self.data.xmat[self.links[0]]
        return dict(pose, yaw=math.atan2(forward[3], forward[0]))
