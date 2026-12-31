"""Build the MuJoCo robot and place a scene in it."""
import functools
import json
import math

import numpy as np

from gait import COUNTS_PER_RADIAN, NUM_JOINTS
from physics import scenes
from physics.params import CAD, body_lengths, load_params
from physics.sensors import pad_sensors, pad_sites

TIMESTEP = 0.005
TAIL_M = body_lengths()["tail_m"]  # last joint to the end of the tail
FAR = -50.0  # unused obstacles wait below the floor


def servo_limits(params, voltage=None):
    """Stall torque and no-load speed at the battery voltage."""
    servo = params["servo"]
    ratio = (servo["supply_voltage"] if voltage is None else voltage) / servo["reference_voltage"]
    return servo["stall_torque_nm"] * ratio, servo["no_load_speed_rad_s"] * ratio


@functools.lru_cache(maxsize=1)
def _atlas():
    return scenes.rough_atlas()


def robot_mjcf(config, params):
    bodies = json.loads(CAD.read_text(encoding="utf-8"))["bodies"]
    body, servo = params["body"], params["servo"]
    radius, stop = body["radius_m"], math.radians(body["joint_stop_deg"])
    stall, no_load = servo_limits(params)
    # A DC motor loses torque linearly with speed: tau = stall - (stall / no_load) * speed.
    damping = stall / no_load
    masses = [body["head_mass_kg"]] + [body["mid_mass_kg"]] * (NUM_JOINTS - 1) + [body["tail_mass_kg"]]

    def shell(index):
        center, length = bodies[index]["center"][0], bodies[index]["size"][0]
        # Leave the rounded ends of neighbours overlapping so the skin has no gaps at the joints.
        half = max(0.004, length / 2 - radius * 0.85)
        return (f'<geom name="shell{index}" type="capsule" fromto="{center - half:.5f} 0 0 {center + half:.5f} 0 0" '
                f'size="{radius}" mass="{masses[index]}" friction="0.4" contype="1" conaffinity="1"/>'
                + pad_sites(index, center, half, radius))

    nested, actuators = "", []
    for index in range(NUM_JOINTS, 0, -1):
        joint = config["joints"][index - 1]
        bounds = sorted((joint[k] - joint["zero"]) / (joint["sign"] * COUNTS_PER_RADIAN) for k in ("min", "max"))
        low, high = max(bounds[0], -stop), min(bounds[1], stop)
        offset = bodies[index]["origin"][0] - bodies[index - 1]["origin"][0]
        axis = "0 0 1" if joint["axis"] == "yaw" else "0 1 0"
        name = f'servo{joint["id"]}'
        nested = (f'<body name="link{index}" pos="{offset:.5f} 0 0"><joint name="{name}" type="hinge" axis="{axis}" '
                  f'range="{low:.5f} {high:.5f}" damping="{damping:.5f}" armature="{servo["armature_kg_m2"]}" '
                  f'frictionloss="{servo["friction_nm"]}"/>{shell(index)}{nested}</body>')
        actuators.append(f'<position name="{name}" joint="{name}" kp="{servo["stiffness_nm_rad"]}" '
                         f'forcerange="{-stall:.4f} {stall:.4f}"/>')
    return shell(0) + nested, "".join(reversed(actuators))


def build_model(config, params=None):
    """Robot, floor, rough-ground atlas and a pool of movable obstacles."""
    import mujoco
    params = params or load_params()
    robot, actuators = robot_mjcf(config, params)
    atlas = _atlas()
    rows, columns = atlas.shape
    surface = 'priority="1" condim="3" contype="1" conaffinity="1"'
    pool = "".join(f'<geom name="box{i}" type="box" size=".01 .01 .01" pos="0 0 {FAR}" {surface}/>' for i in range(scenes.MAX_BOXES))
    pool += "".join(f'<geom name="cylinder{i}" type="cylinder" size=".01 .01" pos="0 0 {FAR}" {surface}/>'
                    for i in range(scenes.MAX_CYLINDERS))
    # The belly skin grips more sideways than forwards. MuJoCo lines the two directions up with the body only on the flat floor.
    # shortcut: grip on boxes, steps and rough ground is equal in all directions, until MuJoCo can align it there too.
    skin = "".join(f'<pair name="skin{i}" geom1="floor" geom2="shell{i}" condim="3"/>' for i in range(NUM_JOINTS + 1))
    xml = f"""<mujoco model="surge_gen3">
  <compiler angle="radian"/>
  <option timestep="{TIMESTEP}" integrator="implicitfast" cone="elliptic" impratio="10" iterations="20" ls_iterations="20">
    <!-- The obstacle pool moves after compilation, so the precomputed collision tree would be stale. -->
    <flag midphase="disable"/>
  </option>
  <asset><hfield name="rough" nrow="{rows}" ncol="{columns}"
    size="{columns * scenes.CELL_M / 2} {rows * scenes.CELL_M / 2} {scenes.ROUGH_MAX_M} 0.02"/></asset>
  <worldbody>
    <geom name="floor" type="plane" size="0 0 1" {surface}/>
    <geom name="rough" type="hfield" hfield="rough" pos="{scenes.ATLAS_CENTER[0]} {scenes.ATLAS_CENTER[1]} 0.001" {surface}/>
    {pool}
    <body name="link0" pos="0 0 {params['body']['radius_m'] + .003}"><freejoint name="root"/>{robot}</body>
  </worldbody>
  <contact>{skin}</contact>
  <actuator>{actuators}</actuator>
  <sensor>{pad_sensors()}</sensor>
</mujoco>"""
    model = mujoco.MjModel.from_xml_string(xml)
    model.pair_friction[:, 1] = model.pair_friction[:, 0] * params["body"]["belly_grip_ratio"]
    model.hfield_data[:] = np.clip(atlas / scenes.ROUGH_MAX_M, 0, 1).ravel()
    return model


def scene_arrays(model, scene):
    """Per-robot geometry for one scene, ready for a CPU model or one GPU world."""
    import mujoco
    pos, quat, size = model.geom_pos.copy(), model.geom_quat.copy(), model.geom_size.copy()
    friction, rbound, aabb = model.geom_friction.copy(), model.geom_rbound.copy(), model.geom_aabb.copy()
    floor, skin = scene["friction"], model.pair_friction.copy()
    skin[:, :2] *= floor / skin[:, :1]  # keeps the skin's sideways to forward ratio

    def index(name):
        return mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, name)

    for name in ("floor", "rough"):
        friction[index(name), 0] = floor
    for kind, limit in (("box", scenes.MAX_BOXES), ("cylinder", scenes.MAX_CYLINDERS)):
        rows = scene["boxes" if kind == "box" else "cylinders"]
        first = index(f"{kind}0")
        pos[first:first + limit] = (0, 0, FAR)
        for i, item in enumerate(rows, first):
            half = item["half"] if kind == "box" else [item["radius"], item["half"], 0]
            extent = half if kind == "box" else [item["radius"], item["radius"], item["half"]]
            pos[i] = np.add(item["pos"], [*scene["origin"], 0])
            quat[i], size[i] = item["quat"], half
            friction[i, 0] = floor if item["friction"] is None else item["friction"]
            rbound[i] = float(np.linalg.norm(extent))
            aabb[i, :3], aabb[i, 3:] = 0, extent
    return dict(geom_pos=pos, geom_quat=quat, geom_size=size, geom_friction=friction, geom_rbound=rbound, geom_aabb=aabb,
                pair_friction=skin)


def place_scene(model, scene, extra_slope_deg=0.0):
    for name, values in scene_arrays(model, scene).items():
        getattr(model, name)[:] = values
    model.opt.gravity[:] = scenes.gravity(scene, extra_slope_deg)
