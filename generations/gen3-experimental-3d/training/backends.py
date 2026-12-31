"""Step many robots at once: MuJoCo on CPU cores, or MuJoCo Warp on an NVIDIA GPU."""
import copy
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from physics.model import scene_arrays
from physics.scenes import gravity

SUBSTEPS = 2  # physics steps per servo tick


class CpuBackend:
    name = "cpu"

    def __init__(self, model, robots, workers=None):
        import mujoco
        self.mujoco, self.robots = mujoco, robots
        self.models = [copy.copy(model) for _ in range(robots)]
        self.data = [mujoco.MjData(m) for m in self.models]
        self.base = model
        workers = workers or max(1, (os.cpu_count() or 2) - 1)
        self.groups = [g for g in np.array_split(np.arange(robots), min(workers, robots)) if len(g)]
        self.pool = ThreadPoolExecutor(len(self.groups))
        self.qpos = np.zeros((robots, model.nq))
        self.qvel = np.zeros((robots, model.nv))
        self.force = np.zeros((robots, model.nu))
        self.touch = np.zeros((robots, model.nsensordata))

    def reset(self, rows, scenes, qpos, mass, strength):
        for i, scene, q, m, s in zip(rows, scenes, qpos, mass, strength):
            model = self.models[i]
            for name, values in scene_arrays(self.base, scene).items():
                getattr(model, name)[:] = values
            model.opt.gravity[:] = gravity(scene)
            model.body_mass[:] = self.base.body_mass * m
            model.body_inertia[:] = self.base.body_inertia * m
            model.actuator_forcerange[:] = self.base.actuator_forcerange * s
            self.mujoco.mj_setConst(model, self.data[i])
            self.mujoco.mj_resetData(model, self.data[i])
            self.data[i].qpos[:] = q
            self.mujoco.mj_forward(model, self.data[i])
            self.qpos[i], self.qvel[i], self.force[i], self.touch[i] = q, 0, 0, 0

    def step(self, ctrl):
        def work(group):
            for i in group:
                data = self.data[i]
                data.ctrl[:] = ctrl[i]
                self.mujoco.mj_step(self.models[i], data, SUBSTEPS)
                self.qpos[i], self.qvel[i], self.force[i], self.touch[i] = data.qpos, data.qvel, data.actuator_force, data.sensordata
        list(self.pool.map(work, self.groups))

    def push(self):
        """Newtons each robot now presses sideways against walls, boxes and steps. The floor under it does not count."""
        total = np.zeros(self.robots)
        for i, data in enumerate(self.data):
            contact = data.contact
            side = (np.abs(contact.frame[:, 2]) < 0.5) & (contact.efc_address >= 0) & (self.base.geom_bodyid[contact.geom] == 0).any(1)
            total[i] = data.efc_force[contact.efc_address[side]].sum()
        return total

    def close(self):
        self.pool.shutdown()


class WarpBackend:
    """One GPU world per robot. Each world has its own obstacles, masses and gravity."""
    FIELDS = ("geom_pos", "geom_quat", "geom_size", "geom_friction", "geom_rbound", "geom_aabb", "pair_friction",
              "body_mass", "body_inertia", "actuator_forcerange")

    def __init__(self, model, robots, device=None):
        import mujoco
        import mujoco_warp as mjw
        import warp as wp
        self.mjw, self.wp, self.robots, self.base = mjw, wp, robots, model
        self.device = wp.get_device(device or "cuda:0")
        # Warp has no midphase tree, so the flag that disables it on the CPU is not accepted here.
        model = copy.copy(model)
        model.opt.disableflags &= ~int(mujoco.mjtDisableBit.mjDSBL_MIDPHASE)
        self.name = str(self.device)
        self.fixed = np.flatnonzero(model.geom_bodyid == 0)
        with wp.ScopedDevice(self.device):
            self.model = mjw.put_model(model)
            data = mujoco.MjData(model)
            mujoco.mj_forward(model, data)
            self.data = mjw.put_data(model, data, nworld=robots, nconmax=96, njmax=400)
            self.host = {}
            for name in self.FIELDS:
                array = getattr(self.model, name)
                source = array.numpy()[:1]
                self.host[name] = np.repeat(source, robots, axis=0)
                setattr(self.model, name, wp.array(self.host[name], dtype=array.dtype))
            self.host["gravity"] = np.tile(np.asarray(model.opt.gravity, np.float32), (robots, 1))
            self.model.opt.gravity = wp.array(self.host["gravity"], dtype=wp.vec3)
        self._pull()

    def _pull(self):
        self.qpos = self.data.qpos.numpy().astype(float)
        self.qvel = self.data.qvel.numpy().astype(float)
        self.force = self.data.actuator_force.numpy().astype(float)
        self.touch = self.data.sensordata.numpy().astype(float)

    def _put(self, target, values):
        self.wp.copy(target, self.wp.array(values, dtype=target.dtype, device=self.device))

    def reset(self, rows, scenes, qpos, mass, strength):
        rows = np.asarray(rows, int)
        for i, scene, m, s in zip(rows, scenes, mass, strength):
            for name, values in scene_arrays(self.base, scene).items():
                self.host[name][i] = values.reshape(self.host[name][i].shape)
            self.host["gravity"][i] = gravity(scene)
            self.host["body_mass"][i] = self.base.body_mass * m
            self.host["body_inertia"][i] = self.base.body_inertia * m
            self.host["actuator_forcerange"][i] = self.base.actuator_forcerange * s
        for name in self.FIELDS:
            self._put(getattr(self.model, name), self.host[name])
        self._put(self.model.opt.gravity, self.host["gravity"])
        mask = np.zeros(self.robots, bool)
        mask[rows] = True
        position, velocity = self.data.qpos.numpy(), self.data.qvel.numpy()
        self.mjw.reset_data(self.model, self.data, self.wp.array(mask, dtype=bool, device=self.device))
        position[rows], velocity[rows] = qpos, 0
        # Warp places fixed geometry only when the data is created, so move the obstacles here.
        placed, turned = self.data.geom_xpos.numpy(), self.data.geom_xmat.numpy()
        w, x, y, z = np.moveaxis(self.host["geom_quat"][:, self.fixed], -1, 0)
        placed[:, self.fixed] = self.host["geom_pos"][:, self.fixed]
        turned[:, self.fixed] = np.stack([
            1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
            2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
            2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(turned[:, self.fixed].shape)
        self._put(self.data.geom_xpos, placed)
        self._put(self.data.geom_xmat, turned)
        self._put(self.data.qpos, position)
        self._put(self.data.qvel, velocity)
        self._pull()

    def step(self, ctrl):
        self._put(self.data.ctrl, np.asarray(ctrl, np.float32))
        with self.wp.ScopedDevice(self.device):
            for _ in range(SUBSTEPS):
                self.mjw.step(self.model, self.data)
        self._pull()

    def push(self):
        contact, count = self.data.contact, int(self.data.nacon.numpy()[0])
        world, first = contact.worldid.numpy()[:count], contact.efc_address.numpy()[:count, 0]
        side = ((np.abs(contact.frame.numpy()[:count, 0, 2]) < 0.5) & (first >= 0)
                & (self.base.geom_bodyid[contact.geom.numpy()[:count]] == 0).any(1))
        return np.bincount(world[side], self.data.efc.force.numpy()[world[side], first[side]], self.robots)

    def close(self):
        pass


def nvidia_available():
    try:
        import warp as wp
        wp.config.quiet = True
        return wp.is_cuda_available()
    except ImportError:
        return False


def make_backend(model, robots, device="auto"):
    if device == "auto":
        device = "gpu" if nvidia_available() else "cpu"
    if device == "cpu":
        return CpuBackend(model, robots)
    return WarpBackend(model, robots, None if device == "gpu" else device)
