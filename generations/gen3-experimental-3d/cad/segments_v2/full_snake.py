"""Full Gen 3 v2 snake: head, 11 middles, tail, 12 ST3215 servos, driver board and head sensors, with 12 moving joints.

Every shape is one of our three printed parts or the maker's own STEP file. Run assembly/prepare_parts.py first.
Joints turn +-120 degrees. Odd IDs are pitch, even IDs are yaw. The straight robot lies along X, head at low X, Z up.
"""
import copy
from pathlib import Path

import build123d as bd
from cad import model, step
from cad.build123d import mechanism_state

PARTS = Path(__file__).resolve().parent / "assembly" / "parts"
COLOURS = {"head": "#d98c3f", "middle": "#5b7fa6", "tail": "#6a9a62", "servo_body": "#2b2d31", "waveshare_servo_driver_esp32": "#1f6f4a",
           "vl53l5cx_pololu_3417": "#7a3fa0", "vl53l4cd_pololu_3692": "#7a3fa0", "xiao_esp32s3_sense": "#1d1f24"}


def is_pitch(joint):
    return joint % 2 == 1


@model
def full_snake():
    read = {}

    def part(name, label, where):
        if name not in read:
            solids = step.read(PARTS / f"{name}.step").solids()
            read[name] = bd.Compound(list(solids)) if len(solids) > 1 else solids[0]
        one = copy.copy(read[name])
        one.location = where * one.location
        one.label, one.color = label, COLOURS.get(name, "#c4c7cc")
        return one

    place = [bd.Rot(90, 0, 0)]                                 # link frames; link 0 is the head
    for joint in range(1, 13):
        length = 82 if joint == 1 else 106
        place.append(place[-1] * bd.Pos(length, 0, 0) * bd.Rot(-90 if is_pitch(joint) else 90, 0, 0))

    links = []
    for n, at in enumerate(place):
        if n == 0:
            items = [("head", "head"), ("horns_head", "horns_id01"), ("xiao_esp32s3_sense", "camera_xiao_s3_sense"),
                     ("vl53l5cx_pololu_3417", "distance_front_vl53l5cx"), ("vl53l4cd_pololu_3692", "distance_floor_vl53l4cd")]
        elif n == 12:
            items = [("tail", "tail"), ("servo_body", "servo_id12"), ("waveshare_servo_driver_esp32", "servo_driver_esp32")]
        else:
            horns = "horns_mid_to_pitch" if is_pitch(n + 1) else "horns_mid_to_yaw"
            items = [("middle", f"middle_{n:02d}"), ("servo_body", f"servo_id{n:02d}"), (horns, f"horns_id{n + 1:02d}")]
        label = "link_head" if n == 0 else "link_tail" if n == 12 else f"link_mid_{n:02d}"
        links.append(bd.Compound(children=[part(f, l, at) for f, l in items], label=label))

    for joint in range(1, 13):
        origin = place[joint].position
        along = (place[joint] * bd.Pos(0, 1, 0)).position - origin
        kind = "pitch" if is_pitch(joint) else "yaw"
        name = f"id{joint:02d}_{kind}"
        hinge = bd.RevoluteJoint(name, links[joint - 1], axis=bd.Axis(origin, along), angular_range=(-120, 120))
        bd.RigidJoint(name, links[joint], hinge.location)
        hinge.connect_to(links[joint].joints[name], angle=0)
    snake = bd.Compound(children=links, label="full_snake")
    mechanism_state(snake, "straight")
    mechanism_state(snake, "pitch_wave", **{f"id{j:02d}_pitch": 35 * s for j, s in zip((1, 3, 5, 7, 9, 11), (1, -1, -1, 1, 1, -1))})
    mechanism_state(snake, "yaw_wave", **{f"id{j:02d}_yaw": 45 * s for j, s in zip((2, 4, 6, 8, 10, 12), (1, -1, -1, 1, 1, -1))})
    mechanism_state(snake, "one_joint_each_way_120", id03_pitch=120, id08_yaw=-120)
    return snake


if __name__ == "__main__":
    full_snake()
