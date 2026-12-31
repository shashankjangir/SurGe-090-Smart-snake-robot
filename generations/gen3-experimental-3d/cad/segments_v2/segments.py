"""Gen 3 v2 body segments: middle, head and tail. PROTOTYPE: measure the real parts before printing.

Design and reasons: docs/ideas/gen3-segment-design.md
X runs front to back, Y and Z across. The middle and tail turn about Y at x = 0.
The middle grips the next servo about Z at x = 106, the head at x = 82.
On the head and tail the floor is -Y. Printed in PETG, standing on the front end.
Check: cad model dfm "$ID" --process printing --technology fdm --material petg   (on the *_print models)
"""
import math

import build123d as bd
from cad import model

R = 32.0            # outside radius
NECK = 14.6         # half width of the front neck
ARM_IN = 21.1       # inner face of the fork arms
ARM_HALF = 12.0     # half width of the fork arms
PAD_TILT = math.degrees(math.asin(9.3 / R))
FAR = 60.0          # any cutter reaches past the part


def box(x, y, z):
    return bd.Pos((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2) * bd.Box(x[1] - x[0], y[1] - y[0], z[1] - z[0])


def rod(origin, direction, radius, length):
    return bd.Solid.make_cylinder(radius, length, bd.Plane(origin=origin, z_dir=direction))


def prism(points, vector):
    return bd.Solid.extrude(bd.Face(bd.Wire.make_polygon([bd.Vector(*p) for p in points], close=True)), bd.Vector(*vector))


def prism_xy(points, z0, z1):
    return prism([(x, y, z0) for x, y in points], (0, 0, z1 - z0))


def neck(body):
    """Front end: narrow in Z so the previous segment can swing 120 degrees."""
    for s in (1, -1):
        cut = prism([(-10, -23, s * NECK), (50, -23, s * NECK), (61.6, -23, s * R), (61.6, -23, s * FAR), (-10, -23, s * FAR)], (0, 46, 0))
        body -= cut
        body -= box((-10, 30), sorted((s * 18.4, s * FAR)), (-FAR, FAR))
    return body


def wedge_and_arms(body, joint):
    """Rear end: a wedge between two fork arms that hold the next servo's horns."""
    j = joint
    body -= prism_xy([(j - 40.33, R), (j - 40.33, FAR), (j + 30, FAR), (j + 30, -FAR), (j - 40.33, -FAR), (j - 40.33, -R), (j - 22, -4.5), (j - 22, 4.5)], -ARM_IN, ARM_IN)
    for sz in (1, -1):
        z0, z1 = sorted((sz * ARM_IN, sz * FAR))
        for sy in (1, -1):
            body -= prism_xy([(j - 53, sy * R), (j - 33, sy * ARM_HALF), (j + 30, sy * ARM_HALF), (j + 30, sy * FAR), (j - 53, sy * FAR)], z0, z1)
        body -= box((j, j + 30), (-FAR, FAR), (z0, z1)) - rod((j, 0, z0), (0, 0, 1), ARM_HALF, z1 - z0)
    upright = [e for e in body.edges() if all(abs(q.X - (j - 33)) < 1e-3 and abs(abs(q.Y) - ARM_HALF) < 1e-3 for q in (e.position_at(0), e.position_at(1)))]
    assert len(upright) == 4, len(upright)
    body = bd.fillet(upright, 4.0)
    for sz in (1, -1):                                        # 1.2 mm gusset where each arm leaves the wedge
        low = [(j - 30, 12), (j - 27, 12), (j - 22, 4.5), (j - 22, -4.5), (j - 27, -12), (j - 30, -12)]
        high = [(j - 30, 12), (j - 25.56, 12), (j - 20.8, 4.86), (j - 20.8, -4.86), (j - 25.56, -12), (j - 30, -12)]
        wires = [bd.Wire.make_polygon([bd.Vector(x, y, sz * z) for x, y in pts], close=True) for pts, z in ((low, ARM_IN - 1.2), (high, ARM_IN))]
        body += bd.Solid.make_loft(wires, ruled=True)
    for sz in (1, -1):
        body += rod((j, 0, sz * 18.7), (0, 0, sz), 9.55, ARM_IN - 18.7 + 0.5)
    return body


def fork_cuts(body, joint):
    j = joint
    for s in (1, -1):
        body -= rod((j, 0, s * 18), (0, 0, s), 4.0, 20)
        body -= box((j - 30, j + 20), (-9, 9), sorted((s * 26.1, s * FAR)))
        for dx, dy in ((7, 0), (-7, 0), (0, 7), (0, -7)):     # M3 x 8 into the horn: 2.1 mm of thread
            body -= rod((j + dx, dy, s * 18), (0, 0, s), 1.7, 20)
            body -= rod((j + dx, dy, s * 24.6), (0, 0, s), 3.1, 20)
        body -= box((j - 30, j - 26), (-4, 4), sorted((s * 19, s * FAR)))
    # The servo's rear boss passes here. It faces -Z at yaw joints and +Z at pitch joints, so both sides need it.
    for z in ((-19.5, -18), (18, 19.5)):
        body -= box((j - 13, j + 13), (-3.6, 3.6), z)
    return body


def cradle(body):
    """Servo seat, from Waveshare's ST3215.step. The servo slides in far end first, plugs already fitted.

    Four 2 x 4 mm self-tapping screws hold the case at x = 8.3 and 29.0, z = +-10.25, from the +Y side.
    The -Y side is open for the plugs; two rails catch the far end of the case.
    """
    body -= box((-9, 35.4), (-18.15, 16.8), (-12.6, 12.6))
    body -= box((-9, 30), (-FAR, -15), (-FAR, FAR))           # open plug side
    body -= box((10, 34), (-26, -15), (-9.2, 9.2))            # plugs and wire bend
    for x in (8.3, 29.0):
        for s in (1, -1):
            body += box((x - 2.35, x + 2.35), (15.5, 18.4), sorted((s * 7.9, s * 13.6)))
    for s in (1, -1):
        body -= rod((0, s * 14, 0), (0, s, 0), 11.2, 20)
    for x in (8.3, 29.0):
        for z in (10.25, -10.25):
            body -= rod((x, 15, z), (0, 1, 0), 1.1, 10)
            body -= rod((x, 18.1, z), (0, 1, 0), 2.1, 20)     # head and screwdriver
    return body


def cavity(body, joint, x0):
    """Board space inside the wedge, 1.6 mm walls."""
    j = joint
    room = rod((x0, 0, 0), (1, 0, 0), 30.4, j - 25 - x0)
    room &= prism_xy([(x0, 30.4), (j - 41.2, 30.4), (j - 25, 6.1), (j - 25, -6.1), (j - 41.2, -30.4), (x0, -30.4)], -FAR, FAR)
    for z in ((19.5, FAR), (-FAR, -19.5)):                    # keep the arm roots solid
        room -= box((x0 - 1, j), (-FAR, FAR), z) - prism_xy([(j - 60, 24), (j - 47.5, 24), (j - 38, 14.5), (j - 38, -14.5), (j - 47.5, -24), (j - 60, -24)], *z)
    room &= box((x0, j), (-FAR, FAR), (-28.4, 28.4))
    return body - room


def pad_seats(body, outer, x0, down):
    """Two pressure pad seats, tilted either side of straight down; down is 'y' or 'z'."""
    dirs = []
    for s in (1, -1):
        t = math.radians(s * PAD_TILT)
        dirs.append((0, -math.cos(t), math.sin(t)) if down == "y" else (0, math.sin(t), -math.cos(t)))
    for d in dirs:
        body += rod((x0, d[1] * 28, d[2] * 28), d, 10.5, 8) & outer
    for d in dirs:
        body -= rod((x0, d[1] * 29.4, d[2] * 29.4), d, 9.25, 8)
    return body


def finish(body, label):
    solids = body.solids()
    assert len(solids) == 1, f"{label}: {len(solids)} separate pieces"
    part = solids[0]
    assert part.is_valid, f"{label}: invalid solid"
    part.label, part.color = label, "#5b7fa6"
    return part


def middle_body():
    outer = wedge_and_arms(neck(rod((-4, 0, 0), (1, 0, 0), R, 122)), 106)
    body = cradle(outer)
    body -= box((37, 55), (-26.5, FAR), (-9.5, 9.5))          # battery bay, open at +Y
    body -= box((54, 58.5), (-25.5, 25.5), (-8.5, 8.5))       # 3S protection board
    body -= box((58, 61), (-8, 8), (-6, 6))
    body = cavity(body, 106, 60.1)
    body -= box((61, 74), (10, FAR), (-19, 19))               # service opening for the boards
    body += box((59, 67.5), (-7.5, 7.5), (21.2, 22.4))        # level IMU shelf, pitch position
    body += box((59, 67.5), (-19.9, -18.7), (-12, 3))         # level IMU shelf, yaw position
    for z in ((10.7, 13.4), (-13.4, -10.7)):
        body -= box((34, 61), (-8, 8), z)                     # wire tunnels past the battery
    for y in (-6, 0, 6):
        body -= box((8, 28), (y - 1, y + 1), (12, 16))        # servo vents
    body = fork_cuts(body, 106)
    body = pad_seats(body, outer, 67, "z")
    return finish(pad_seats(body, outer, 40, "y"), "middle")


def head_body():
    outer = wedge_and_arms(rod((12, 0, 0), (1, 0, 0), R, 82), 82)
    body = outer - rod((0, 0, 0), (1, 0, 0), 29.4, 28.4)      # open sensor bay
    body -= box((30, 38.5), (-13, 13), (-20.5, FAR))          # battery slot, open at +Z
    ring = rod((30, 0, 0), (1, 0, 0), 30.4, 8.5)
    body -= ring - box((29, 40), (-14.6, 14.6), (-FAR, FAR))
    body = cavity(body, 82, 40.1)
    body -= box((28, 41), (-10, 10), (-14.5, 14.5))
    body += box((20.5, 29), (-22.2, -21), (-7.5, 7.5))        # level IMU shelf
    body = fork_cuts(body, 82)
    return finish(pad_seats(body, outer, 24, "y"), "head")


def tail_body():
    outer = neck(rod((-4, 0, 0), (1, 0, 0), R, 115))
    body = cradle(outer)
    body -= box((37, 62.5), (-15.6, 15.6), (-13.2, 13.2))
    body -= box((55.5, 63), (-9, 9), (0, 20.2))
    body -= rod((62, 0, 0), (1, 0, 0), 30.4, 60)              # open rear
    body -= box((34, 38), (-6, 6), (-6, 6))
    for x in (41.5, 99.5):
        for y in (11.5, -11.5):                               # driver board posts
            body += rod((x, y, -9.1), (0, 0, -1), 2.5, 25) & outer
            body -= rod((x, y, -9.1), (0, 0, -1), 1.1, 4.5)
    body += box((86, 101), (-FAR, -26.2), (0, 9)) & outer     # level IMU shelf
    return finish(pad_seats(body, outer, 75, "y"), "tail")


def standing(part):
    """As printed: front end on the bed."""
    up = part.rotate(bd.Axis.Y, -90)
    up = up.translate((0, 0, -up.bounding_box().min.Z))
    up.label = part.label
    return up


@model
def middle():
    return middle_body()


@model
def head():
    return head_body()


@model
def tail():
    return tail_body()


@model
def middle_print():
    return standing(middle_body())


@model
def head_print():
    return standing(head_body())


@model
def tail_print():
    return standing(tail_body())


if __name__ == "__main__":
    for part in (middle, head, tail):
        part()
