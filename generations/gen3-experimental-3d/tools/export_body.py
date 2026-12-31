"""Turn the segment CAD into the model used by the dashboard, PyBullet, MuJoCo, reach and steering.

Run with a Python that has build123d, trimesh and scipy, after cad/segments_v2/assembly/prepare_parts.py:
    python tools/export_body.py
Writes backend/web_dashboard/static/models/gen3-cad.json and gen3-body-0..12.obj. The previous body is in "old one".
Simulation axes: +X toward the head, +Y left, +Z up. Origins are the joints; body 0 is measured from the middle of the head.
"""
import hashlib
import itertools
import json
from pathlib import Path
import tempfile

import build123d as bd
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/segments_v2'
TARGET = ROOT / 'backend/web_dashboard/static/models'
HEAD_REF, HEAD_JOINT, SPACING, JOINTS = 40, 82, 106, 12     # mm in the CAD's own axes
TO_SIM = np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]])       # CAD: x back, y up, z left


def mesh(name, coarse=False):
    solids = bd.import_step(str(CAD / f'assembly/parts/{name}.step')).solids()
    if name == 'servo_body':                                # outer case only; motor and gears are hidden inside
        solids = [s for s in solids if s.bounding_box().size.X > 40]
    if coarse:                                              # skip the tiniest board parts
        solids = [s for s in solids if np.prod([*s.bounding_box().size]) > 20]
    with tempfile.TemporaryDirectory(prefix='surge-mesh-') as folder:
        path = Path(folder) / 'part.stl'
        assert bd.export_stl(bd.Compound(solids), str(path), tolerance=.3 if coarse else .15, angular_tolerance=.5 if coarse else .3)
        m = trimesh.load(str(path), force='mesh')
    return np.asarray(m.vertices), np.asarray(m.faces)


def placements():
    """Rotation and origin (mm, CAD axes) of every link in the straight robot."""
    out = [(np.eye(3), np.zeros(3))]
    for joint in range(1, JOINTS + 1):
        r, o = out[-1]
        s = -1 if joint % 2 else 1                          # odd IDs are pitch, even IDs are yaw
        out.append((r @ np.array([[1, 0, 0], [0, 0, -s], [0, s, 0]]), o + [HEAD_JOINT if joint == 1 else SPACING, 0, 0]))
    return out


def right_angle_rotations():
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            r = np.zeros((3, 3))
            r[range(3), perm] = signs
            if np.linalg.det(r) > 0:
                yield r


def main():
    shell, dark, metal, board, sensor = '#169fc2', '#202833', '#adb8c5', '#227a52', '#7a3fa0'
    links = []
    for n in range(JOINTS + 1):
        if n == 0:
            parts = [('head', 'HEAD_v2', shell), ('horns_head', 'servo_ID1_horn_and_rear_disc_step', metal),
                     ('xiao_esp32s3_sense', 'camera_xiao_esp32s3_sense', dark), ('vl53l5cx_pololu_3417', 'distance_front_vl53l5cx', sensor),
                     ('vl53l4cd_pololu_3692', 'distance_floor_vl53l4cd', sensor)]
        elif n == JOINTS:
            parts = [('tail', 'TAIL_v2', shell), ('servo_body', f'servo_ID{n}_case_nominal_step', dark),
                     ('waveshare_servo_driver_esp32', 'controller_board_nominal_step', board)]
        else:
            parts = [('middle', f'MID{n}_v2', shell), ('servo_body', f'servo_ID{n}_case_nominal_step', dark),
                     ('horns_mid_to_yaw' if n % 2 else 'horns_mid_to_pitch', f'servo_ID{n + 1}_horn_and_rear_disc_step', metal)]
        links.append(parts)
    names = {p[0] for parts in links for p in parts}
    raw = {name: mesh(name, name.startswith(('waveshare', 'xiao', 'vl53'))) for name in sorted(names)}
    order = sorted(names)
    shapes = [dict(vertices=(raw[n][0] / 1000).round(4).ravel().tolist(), faces=raw[n][1].ravel().tolist()) for n in order]
    bodies, meshes, turns = [], [], list(right_angle_rotations())
    for n, (parts, (r, o)) in enumerate(zip(links, placements())):
        turn = TO_SIM @ r                                   # part axes -> simulation axes
        assert any(np.allclose(turn, t) for t in turns)
        shift = TO_SIM @ (np.array([HEAD_REF, 0, 0]) if n == 0 else np.zeros(3)) / 1000
        placed = [(raw[p][0] / 1000) @ turn.T - shift for p, _, _ in parts]
        low, high = np.min([v.min(0) for v in placed], 0), np.max([v.max(0) for v in placed], 0)
        center = (low + high) / 2
        assert np.abs(center[1:]).max() < 2e-4, (n, center)
        center[1:] = 0
        origin = TO_SIM @ (o - [HEAD_REF, 0, 0]) / 1000 if n else np.zeros(3)
        bodies.append(dict(origin=[round(float(v), 7) + 0. for v in origin], center=center.round(7).tolist(), size=(high - low).round(7).tolist()))
        obj, offset = [], 1
        for (p, label, color), v in zip(parts, placed):
            meshes.append(dict(name=label, body=n, color=color, shape=order.index(p),
                               matrix=np.hstack([turn, (-shift - center)[:, None]]).round(7).ravel().tolist()))
            obj += ['v %.7f %.7f %.7f\n' % tuple(q) for q in v - center]
            obj += ['f %d %d %d\n' % tuple(q + offset) for q in raw[p][1]]
            offset += len(v)
        (TARGET / f'gen3-body-{n}.obj').write_text(''.join(obj), encoding='utf-8')
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    asset = dict(units='m', assembly='Segments v2: 1 head, 11 middles, 1 tail; 12 motors; driver board and head sensors. Made from CAD; not yet '
                 'printed. Masses are estimates.', sources={f'cad/segments_v2/STEP/{n}.step': digest(CAD / f'STEP/{n}.step') for n in ('head', 'middle', 'tail')},
                 bodies=bodies, meshes=meshes, shapes=shapes)
    target = TARGET / 'gen3-cad.json'
    target.write_text(json.dumps(asset, separators=(',', ':')), encoding='utf-8')
    print('Wrote', target.name, target.stat().st_size // 1024, 'KB,', len(shapes), 'shapes,', len(meshes), 'meshes')
    for i in (0, 1, 2, 12):
        print(i, bodies[i])


if __name__ == '__main__':
    main()
