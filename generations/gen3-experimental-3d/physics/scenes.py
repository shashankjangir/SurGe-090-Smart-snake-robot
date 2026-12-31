"""Environments and obstacles. One generator feeds the dashboard, training and benchmarks.

A scene is plain data: boxes and cylinders, one floor friction, a slope and a goal. The same
(name, difficulty, seed) always gives the same scene. Lengths are metres; the straight robot starts
centred on the origin, lying along X with its head toward +X.
"""
import math

import numpy as np

from physics.params import body_lengths, load_params

MAX_BOXES, MAX_CYLINDERS = 40, 24
SURFACES = load_params()["surfaces"]
BODY = 2 * load_params()["body"]["radius_m"]  # body width
HEAD_X = body_lengths()["head_x"]  # head reference when the body is centred on the origin
START = (body_lengths()["half"] + 0.024, 0.06)  # half length and half width kept clear around the straight robot
# Fixed features were laid out for a robot with a 0.41 m half length. For a longer one they move or stretch by this much.
EXTRA = max(0.0, START[0] - 0.41)

# Rough ground is pre-built as an atlas so every parallel robot can share one height field.
ROUGH_KINDS = ("bumps", "gravel", "step_field")
ROUGH_LEVELS, ROUGH_VARIANTS = 4, 2
PATCH_M, CELL_M, ROUGH_MAX_M = 5.0, 0.05, 0.05
ATLAS_CENTER = (0.0, 200.0)


def _quat(roll=0.0, pitch=0.0, yaw=0.0):
    cr, sr, cp, sp = math.cos(roll / 2), math.sin(roll / 2), math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return [cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy]


def box(x, y, z, lx, ly, lz, *, yaw=0.0, roll=0.0, pitch=0.0, friction=None, kind="obstacle"):
    """Full side lengths; z is the centre height."""
    return dict(pos=[x, y, z], half=[lx / 2, ly / 2, lz / 2], quat=_quat(roll, pitch, yaw), friction=friction, kind=kind)


def cylinder(x, y, z, radius, length, *, roll=0.0, pitch=0.0, yaw=0.0, kind="obstacle"):
    return dict(pos=[x, y, z], radius=radius, half=length / 2, quat=_quat(roll, pitch, yaw), friction=None, kind=kind)


def _lerp(low, high, d):
    return low + (high - low) * d


def _goal(rng, distance=(0.9, 1.5), spread=math.pi):
    angle, reach = rng.uniform(-spread, spread), rng.uniform(*distance)
    return [reach * math.cos(angle), reach * math.sin(angle)]


def _clear(x, y, margin, goal):
    away_from_robot = abs(x) > START[0] + margin or abs(y) > START[1] + margin
    return away_from_robot and math.hypot(x - goal[0], y - goal[1]) > margin + 0.12


def _surface(name):
    def build(d, rng):
        return dict(friction=SURFACES[name] * rng.uniform(1 - 0.25 * d, 1 + 0.25 * d), goal=_goal(rng))
    return build


def _mixed_grip(d, rng):
    names, mats = list(SURFACES), []
    for x in np.arange(-1.6, 1.61, 0.8):
        for y in np.arange(-1.6, 1.61, 0.8):
            mats.append(box(x, y, 0.0005, 0.78, 0.78, 0.003, friction=SURFACES[names[rng.integers(len(names))]], kind="mat"))
    return dict(friction=SURFACES["tile"], boxes=mats, goal=_goal(rng))


def _ramp(direction):
    def build(d, rng):
        return dict(friction=SURFACES["rubber"], slope_deg=_lerp(2, 15, d), slope_direction=direction, goal=_goal(rng))
    return build


def _crossing_ramps(d, rng):
    angle, wedges = math.radians(_lerp(3, 12, d)), []
    for i, x in enumerate((0.75, 1.25, 1.75)):
        x += EXTRA
        for j, y in enumerate((-0.75, -0.25, 0.25, 0.75)):
            sign = 1 if (i + j) % 2 else -1
            wedges.append(box(x, y, 0.25 * math.sin(angle) - 0.02, 0.5, 0.5, 0.04, pitch=sign * angle, kind="ramp"))
    return dict(friction=SURFACES["concrete"], boxes=wedges, goal=[1.6 + EXTRA, rng.uniform(-0.4, 0.4)])


def _rough(kind):
    def build(d, rng):
        level = min(ROUGH_LEVELS - 1, int(d * ROUGH_LEVELS))
        return dict(friction=SURFACES["concrete"], rough=[kind, level, int(rng.integers(ROUGH_VARIANTS))], goal=_goal(rng))
    return build


def _step(d, rng):
    height = _lerp(0.01, 0.06, d)
    return dict(friction=SURFACES["wood"], boxes=[box(1.45 + EXTRA, 0, height / 2, 1.6, 2.4, height, kind="step")],
                goal=[1.35 + EXTRA, rng.uniform(-0.3, 0.3)])


def _stairs(d, rng):
    height, tread = _lerp(0.01, 0.05, d), 0.30
    steps = [box(0.6 + EXTRA + i * tread + 1.0, 0, height * (i + 0.5), 2.0, 1.6, height, kind="step") for i in range(4)]
    return dict(friction=SURFACES["concrete"], boxes=steps, goal=[1.7 + EXTRA, rng.uniform(-0.2, 0.2)])


def _gap(d, rng):
    width, height = _lerp(0.02, 0.15, d), 0.10
    return dict(friction=SURFACES["wood"], spawn_z=height, goal=[1.2 + EXTRA, rng.uniform(-0.2, 0.2)], boxes=[
        box(-0.35, 0, height / 2, 1.7 + 2 * EXTRA, 1.6, height, kind="platform"),
        box(0.5 + EXTRA + width + 0.9, 0, height / 2, 1.8, 1.6, height, kind="platform")])


def _pegs(d, rng):
    goal, pegs = _goal(rng, (1.1, 1.6)), []
    count, radius = round(_lerp(6, 24, d)), 0.025
    spacing = 2 * radius + BODY * _lerp(4, 1.8, d)
    for _ in range(600):
        if len(pegs) == count:
            break
        x, y = rng.uniform(-1.6 - EXTRA, 1.6 + EXTRA, 2)
        if _clear(x, y, radius + 0.03, goal) and all(math.hypot(x - p["pos"][0], y - p["pos"][1]) > spacing for p in pegs):
            pegs.append(cylinder(x, y, 0.09, radius, 0.18, kind="peg"))
    return dict(friction=SURFACES["tile"], cylinders=pegs, goal=goal)


def _boxes(d, rng):
    goal, found = _goal(rng, (1.1, 1.6)), []
    for _ in range(600):
        if len(found) == round(_lerp(4, 20, d)):
            break
        x, y = rng.uniform(-1.6 - EXTRA, 1.6 + EXTRA, 2)
        lx, ly, lz = rng.uniform(0.08, 0.28), rng.uniform(0.08, 0.28), rng.uniform(0.05, 0.22)
        margin = math.hypot(lx, ly) / 2
        if _clear(x, y, margin + 0.04, goal) and all(
                math.hypot(x - b["pos"][0], y - b["pos"][1]) > margin + math.hypot(*b["half"][:2]) + 0.09 for b in found):
            found.append(box(x, y, lz / 2, lx, ly, lz, yaw=rng.uniform(-math.pi, math.pi)))
    return dict(friction=SURFACES["tile"], boxes=found, goal=goal)


def _doorway(d, rng):
    opening, y0 = BODY * _lerp(6, 2, d), rng.uniform(-0.3, 0.3) * d
    x = 0.65 + EXTRA
    walls = [box(x, y0 + side * (opening / 2 + 0.75), 0.10, 0.05, 1.5, 0.20, kind="wall") for side in (-1, 1)]
    return dict(friction=SURFACES["tile"], boxes=walls, goal=[1.25 + EXTRA, rng.uniform(-0.3, 0.3)])


def _corridor(d, rng):
    width, y = BODY * _lerp(6, 2.2, d), 0.0
    walls = [box(0.55, side * (width / 2 + 0.02) + y, 0.08, 2.0 + 2 * EXTRA, 0.04, 0.16, kind="wall") for side in (-1, 1)]
    return dict(friction=SURFACES["tile"], boxes=walls, goal=[1.2 + EXTRA, 0.0])


def _bent_corridor(d, rng):
    width, side = BODY * _lerp(7, 3.2, d), 1 if rng.random() < 0.5 else -1
    turn, w, back = 0.75 + EXTRA, 0.04, 0.5 + EXTRA
    walls = [
        box((turn + width / 2 - back) / 2, -side * (width / 2 + w / 2), 0.08, turn + width / 2 + back, w, 0.16, kind="wall"),
        box((turn - width / 2 - back) / 2, side * (width / 2 + w / 2), 0.08, turn - width / 2 + back, w, 0.16, kind="wall"),
        box(turn + width / 2 + w / 2, side * 0.5, 0.08, w, 1.0 + width, 0.16, kind="wall"),
        box(turn - width / 2 - w / 2, side * (0.5 + width / 2 + w), 0.08, w, 1.0, 0.16, kind="wall")]
    return dict(friction=SURFACES["tile"], boxes=walls, goal=[turn, side * 0.75])


def _low_ceiling(d, rng):
    height = BODY * _lerp(2.6, 1.4, d)
    legs = [box(0.8 + EXTRA, side * 0.35, height / 2, 0.7, 0.04, height, kind="wall") for side in (-1, 1)]
    return dict(friction=SURFACES["wood"], boxes=legs + [box(0.8 + EXTRA, 0, height + 0.015, 0.7, 0.74, 0.03, kind="roof")],
                goal=[1.4 + EXTRA, 0.0])


def _pipe(d, rng):
    inner, sides, thick = _lerp(0.20, 0.09, d) / 2, 12, 0.012
    width = 2 * (inner + thick) * math.tan(math.pi / sides) * 1.02
    z0, walls = inner + thick, []
    for i in range(sides):
        a = 2 * math.pi * i / sides
        reach = inner + thick / 2
        walls.append(box(0.45, reach * math.sin(a), z0 - reach * math.cos(a), 1.8 + 2 * EXTRA, width, thick, roll=a, kind="pipe"))
    return dict(friction=SURFACES["tile"], boxes=walls, spawn_z=thick, goal=[1.1 + EXTRA, 0.0])


def _pipe_over(d, rng):
    radius = _lerp(0.015, 0.05, d)
    return dict(friction=SURFACES["wood"], goal=[1.2 + EXTRA, rng.uniform(-0.2, 0.2)], cylinders=[
        cylinder(0.65 + EXTRA, 0, radius, radius, 1.6, roll=math.pi / 2, kind="pipe")])


def _pole(d, rng):
    return dict(friction=SURFACES["rubber"], goal=[0.0, 0.12 + 0.05], cylinders=[
        cylinder(0, 0.12, 0.6, _lerp(0.06, 0.03, d), 1.2, kind="pole")])


def _rubble(d, rng):
    goal, blocks = _goal(rng, (0.9, 1.3)), []
    for _ in range(round(_lerp(16, 40, d))):
        x, y = rng.uniform(-1.5 - EXTRA, 1.5 + EXTRA, 2)
        size = rng.uniform(0.06, 0.20, 2)
        if not _clear(x, y, max(size) * 0.75, goal):
            continue
        height = rng.uniform(0.01, _lerp(0.02, 0.07, d))
        blocks.append(box(x, y, height / 2, *size, height, roll=rng.normal(0, 0.12), pitch=rng.normal(0, 0.12),
                          yaw=rng.uniform(-math.pi, math.pi), kind="rubble"))
    return dict(friction=SURFACES["concrete"], boxes=blocks, goal=goal)


def _room(d, rng):
    half = 1.8 + EXTRA
    walls = [box(0, s * half, 0.12, 2 * half, 0.05, 0.24, kind="wall") for s in (-1, 1)] + \
            [box(s * half, 0, 0.12, 0.05, 2 * half, 0.24, kind="wall") for s in (-1, 1)]
    legs = []
    for cx, cy in ((-0.9, 0.9), (0.95, -0.85), (0.95, 0.9))[:1 + round(2 * d)]:
        legs += [cylinder(cx + sx * 0.25, cy + sy * 0.2, 0.2, 0.02, 0.4, kind="table") for sx in (-1, 1) for sy in (-1, 1)]
        walls.append(box(cx, cy, 0.41, 0.6, 0.5, 0.02, kind="table"))
    walls.append(box(-0.95, -0.95, 0.06, 0.4, 0.3, 0.12, kind="furniture"))
    walls.append(box(0.75, 0.0, 0.002, 0.7, 0.9, 0.006, friction=SURFACES["carpet"], kind="mat"))
    side = 1 if rng.random() < 0.5 else -1
    return dict(friction=SURFACES["wood"], boxes=walls, cylinders=legs, goal=[1.4, side * 0.35])


def _mission(d, rng):
    step = _lerp(0.01, 0.04, d)
    boxes = _doorway(d * 0.6, rng)["boxes"] + [box(1.75 + EXTRA, 0, step / 2, 1.0, 2.0, step, kind="step")]
    pegs = [cylinder(x + EXTRA, y, 0.09, 0.025, 0.18, kind="peg") for x, y in ((0.95, 0.25), (0.95, -0.25), (1.12, 0.0))]
    return dict(friction=SURFACES["tile"], boxes=boxes, cylinders=pegs, goal=[1.6 + EXTRA, rng.uniform(-0.3, 0.3)])


SCENES = {
    "tile": ("Floors", "Tile", _surface("tile")), "wood": ("Floors", "Wood", _surface("wood")),
    "concrete": ("Floors", "Concrete", _surface("concrete")), "carpet": ("Floors", "Carpet", _surface("carpet")),
    "rubber": ("Floors", "Rubber mat", _surface("rubber")), "wet_tile": ("Floors", "Wet tile", _surface("wet_tile")),
    "mixed_grip": ("Floors", "Mixed grip patches", _mixed_grip),
    "ramp_up": ("Slopes", "Ramp up", _ramp(0.0)), "ramp_down": ("Slopes", "Ramp down", _ramp(math.pi)),
    "ramp_across": ("Slopes", "Ramp across", _ramp(math.pi / 2)),
    "crossing_ramps": ("Slopes", "Alternating ramps", _crossing_ramps),
    "bumps": ("Rough ground", "Bumps", _rough("bumps")), "gravel": ("Rough ground", "Gravel-like", _rough("gravel")),
    "step_field": ("Rough ground", "Step field", _rough("step_field")),
    "step": ("Steps and gaps", "Single step", _step), "stairs": ("Steps and gaps", "Low stairs", _stairs),
    "gap": ("Steps and gaps", "Gap", _gap),
    "pegs": ("Obstacles", "Peg field", _pegs), "boxes": ("Obstacles", "Random boxes", _boxes),
    "doorway": ("Obstacles", "Doorway", _doorway),
    "corridor": ("Confined", "Straight corridor", _corridor), "bent_corridor": ("Confined", "Bent corridor", _bent_corridor),
    "low_ceiling": ("Confined", "Low ceiling", _low_ceiling), "pipe": ("Confined", "Inside a pipe", _pipe),
    "pipe_over": ("Climbing", "Over a pipe", _pipe_over), "pole": ("Climbing", "Beside a pole", _pole),
    "rubble": ("Mixed", "Rubble", _rubble), "room": ("Mixed", "Room with furniture", _room),
    "mission": ("Mixed", "Mission course", _mission),
}


def make_scene(name="tile", difficulty=0.3, seed=0):
    if name not in SCENES:
        raise ValueError(f"Unknown environment: {name}")
    if isinstance(difficulty, bool) or not isinstance(difficulty, (int, float)) or not 0 <= difficulty <= 1:
        raise ValueError("Difficulty must be between 0 and 1")
    if type(seed) is not int or not 0 <= seed < 2 ** 31:
        raise ValueError("Seed must be a whole number from 0")
    group, label, build = SCENES[name]
    # The name is part of the seed so equal seeds do not repeat one layout across environments.
    rng = np.random.default_rng([seed, *name.encode()])
    scene = dict(boxes=[], cylinders=[], rough=None, slope_deg=0.0, slope_direction=0.0, spawn_z=0.0)
    scene.update(build(float(difficulty), rng), name=name, label=label, group=group, difficulty=float(difficulty), seed=seed)
    if len(scene["boxes"]) > MAX_BOXES or len(scene["cylinders"]) > MAX_CYLINDERS:
        raise ValueError(f"{name} has too many obstacles")
    scene["friction"] = float(scene["friction"])
    scene["goal"] = [float(v) for v in scene["goal"]]
    scene["origin"] = list(rough_origin(*scene["rough"])) if scene["rough"] else [0.0, 0.0]
    return scene


def gravity(scene, extra_slope_deg=0.0):
    """Tilt gravity instead of the floor: identical physics, and the floor stays level on screen."""
    angle, direction = math.radians(scene["slope_deg"]), scene["slope_direction"]
    x = -math.sin(angle) * math.cos(direction) - math.sin(math.radians(extra_slope_deg))
    y = -math.sin(angle) * math.sin(direction)
    return [9.81 * x, 9.81 * y, -9.81 * math.sqrt(max(0.0, 1 - x * x - y * y))]


def _patch(kind, level, variant):
    cells = round(PATCH_M / CELL_M)
    rng = np.random.default_rng([ROUGH_KINDS.index(kind), level, variant, 90])
    top = _lerp(0.008, 0.04, level / (ROUGH_LEVELS - 1))
    axis = (np.arange(cells) + 0.5) * CELL_M - PATCH_M / 2
    x, y = np.meshgrid(axis, axis)
    if kind == "bumps":
        height = np.zeros((cells, cells))
        for cx, cy, width in zip(rng.uniform(-2.4, 2.4, 160), rng.uniform(-2.4, 2.4, 160), rng.uniform(0.08, 0.18, 160)):
            height = np.maximum(height, np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * width ** 2)))
    elif kind == "gravel":
        height = rng.random((cells, cells))
    else:
        block = 3
        height = np.kron(rng.integers(0, 4, (cells // block + 1,) * 2) / 3, np.ones((block, block)))[:cells, :cells]
    # Level start area, blended into the rough ground over 10 cm.
    outside = np.maximum(np.abs(x) - START[0] - 0.05, np.abs(y) - START[1] - 0.05)
    return top * height * np.clip(outside / 0.10, 0, 1)


def rough_origin(kind, level, variant):
    column = ROUGH_KINDS.index(kind) * ROUGH_VARIANTS + variant
    columns = len(ROUGH_KINDS) * ROUGH_VARIANTS
    return (ATLAS_CENTER[0] + (column - (columns - 1) / 2) * PATCH_M,
            ATLAS_CENTER[1] + (level - (ROUGH_LEVELS - 1) / 2) * PATCH_M)


def rough_atlas():
    """All rough patches in one grid, rows along +Y, heights in metres."""
    rows = [np.hstack([_patch(kind, level, variant) for kind in ROUGH_KINDS for variant in range(ROUGH_VARIANTS)])
            for level in range(ROUGH_LEVELS)]
    return np.vstack(rows)


def describe():
    """Environment list for the dashboard."""
    return [dict(name=name, group=group, label=label) for name, (group, label, _) in SCENES.items()]


def visual(scene):
    """What the browser draws, with rough ground sampled around the robot."""
    data = {key: scene[key] for key in ("name", "label", "group", "difficulty", "seed", "friction", "goal", "boxes",
                                       "cylinders", "slope_deg", "slope_direction", "spawn_z")}
    if scene["rough"]:
        height = _patch(*scene["rough"])
        data["heights"] = dict(size=PATCH_M, cells=height.shape[0], values=np.round(height, 4).ravel().tolist())
    return data
