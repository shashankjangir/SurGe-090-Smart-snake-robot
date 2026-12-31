"""Gen 3 prototype assembly; mass, inertia and contact remain illustrative."""
import json
import math
import tempfile
from pathlib import Path

from collections import deque

from gait import COUNTS_PER_RADIAN, NUM_JOINTS

# ST3215 response fitted to the 24-26 Oct hardware logs (tools/replay_run.py --all): feedback trails
# the command by 0.25 s on average (sim with this delay: 0.23 s) and settles 2-4 counts short. Stall torque 2.94 Nm at 12 V, scaled to 3S.
SERVO_DELAY = .1
SERVO_DEADBAND = 3
SERVO_TORQUE = 2.94 * 11.1 / 12
PHYSICS_DT = 1 / 240

MODELS = Path(__file__).resolve().parent / 'backend/web_dashboard/static/models'


def robot_xml(config, length, mass):
    assembly = json.loads((MODELS / 'gen3-cad.json').read_text(encoding='utf-8')) if length is None else None
    parts = ['<robot name="gen3_bench">']
    for i in range(NUM_JOINTS + 1):
        span = length if assembly is None else abs(assembly['bodies'][max(i, 1)]['origin'][0] - assembly['bodies'][max(i, 1)-1]['origin'][0])
        center = [-span/2, 0, 0] if assembly is None else assembly['bodies'][i]['center']
        xyz = ' '.join(str(v) for v in center)
        visual = f'<box size="{span} 0.04 0.04"/>' if assembly is None else f'<mesh filename="{(MODELS / f"gen3-body-{i}.obj").as_posix()}"/>'
        # contact section follows the CAD body (0.064 m round), so the body rests on its skin
        h = .04 if assembly is None or 'size' not in assembly['bodies'][i] else min(assembly['bodies'][i]['size'][1:])
        # Round body: contact is a cylinder along the spine, so pitch waves roll and lift on
        # the real skin instead of box edges. shortcut: uniform link mass until segments are weighed.
        r = h / 2
        parts.append(f'''<link name="link{i}">
          <inertial><origin xyz="{xyz}"/><mass value="{mass}"/>
            <inertia ixx="{mass * r**2 / 2}" ixy="0" ixz="0" iyy="{mass * (3 * r**2 + span**2) / 12}" iyz="0" izz="{mass * (3 * r**2 + span**2) / 12}"/></inertial>
          <visual><origin xyz="{xyz}"/><geometry>{visual}</geometry></visual>
          <collision><origin xyz="{xyz}" rpy="0 1.5707963 0"/><geometry><cylinder radius="{r}" length="{span*.85}"/></geometry></collision>
        </link>''')
        if i:
            joint = config['joints'][i-1]
            axis = '0 0 1' if joint['axis'] == 'yaw' else '0 1 0'
            limits = [(joint[k] - joint['zero']) / (joint['sign'] * COUNTS_PER_RADIAN) for k in ('min', 'max')]
            offset = -length if assembly is None else assembly['bodies'][i]['origin'][0] - assembly['bodies'][i-1]['origin'][0]
            parts.append(f'''<joint name="servo{joint['id']}" type="revolute">
              <parent link="link{i-1}"/><child link="link{i}"/>
              <origin xyz="{offset} 0 0"/><axis xyz="{axis}"/>
              <limit lower="{min(limits)}" upper="{max(limits)}" effort="2.94" velocity="5"/>
            </joint>''')
    return ''.join(parts) + '</robot>'


class SimulationInterface:
    def __init__(self, config, length=None, mass=.25, torque=SERVO_TORQUE, headless=False,
                 delay=SERVO_DELAY, deadband=SERVO_DEADBAND):
        self.config = config
        self.length, self.mass, self.torque = length, mass, torque
        self.delay, self.deadband = delay, deadband
        self.headless = headless
        self.p = None
        self.armed = False
        self.time = 0.
        self.dynamics_blend = None
        self.dynamics = dict(lateral_friction=.8, anisotropic_x=1.0, slope_deg=0.0,
                             delay=delay, deadband=deadband, torque=torque, mass_scale=1.0, restitution=0.0)
        self.pending = deque()  # (apply_at, positions, speed): commands still in flight

    def connect(self):
        import pybullet
        import pybullet_data
        from pybullet_utils.bullet_client import BulletClient
        self.p = BulletClient(connection_mode=pybullet.DIRECT if self.headless else pybullet.GUI)
        self.p.setAdditionalSearchPath(pybullet_data.getDataPath())
        self.p.setTimeStep(PHYSICS_DT)
        self.p.setGravity(0, 0, -9.81)
        self.p.loadURDF('plane.urdf')
        with tempfile.TemporaryDirectory(prefix='surge-gen3-') as directory:
            path = Path(directory) / 'snake.urdf'
            path.write_text(robot_xml(self.config, self.length, self.mass), encoding='utf-8')
            self.body = self.p.loadURDF(str(path), [0, 0, .06],
                flags=self.p.URDF_USE_SELF_COLLISION | self.p.URDF_USE_SELF_COLLISION_EXCLUDE_PARENT)
        self.stop()
        # A smooth round shell grips equally in every direction; directional grip needs belly hardware.
        for i in range(-1, NUM_JOINTS):
            self.p.changeDynamics(self.body, i, lateralFriction=.8,
                                  anisotropicFriction=[1, 1, 1], restitution=0)
        self._base_masses = [self.p.getDynamicsInfo(self.body, i)[0] for i in range(-1, NUM_JOINTS)]
        self.p.resetDebugVisualizerCamera(1.7, 35, -35, [.5, 0, 0])
        return True, 'Gen 3 prototype assembly; mass and contact illustrative'

    def reset(self, lateral_friction=0.8, anisotropic_x=1.0, delay=None, deadband=None, torque=None,
              mass_scale=1.0, slope_deg=0.0, restitution=0.0, origin=(0, 0), heading=0.0):
        """Fast episode reset reusing the connected BulletClient and URDF body."""
        if self.p is None or not hasattr(self, 'body'):
            raise RuntimeError('Simulation is not connected')
        self.stop()
        self.time = 0.0
        self.dynamics_blend = None
        self.apply_dynamics(dict(lateral_friction=lateral_friction, anisotropic_x=anisotropic_x,
                                 slope_deg=slope_deg, delay=self.delay if delay is None else delay,
                                 deadband=self.deadband if deadband is None else deadband,
                                 torque=self.torque if torque is None else torque,
                                 mass_scale=mass_scale, restitution=restitution))
        orientation = self.p.getQuaternionFromEuler([0, 0, heading])
        self.p.resetBasePositionAndOrientation(self.body, [*origin, .06], orientation)
        self.p.resetBaseVelocity(self.body, [0, 0, 0], [0, 0, 0])
        for i in range(NUM_JOINTS):
            self.p.resetJointState(self.body, i, targetValue=0.0, targetVelocity=0.0)
            self.p.setJointMotorControl2(self.body, i, self.p.VELOCITY_CONTROL, force=0)

    def apply_dynamics(self, settings):
        self.dynamics = settings
        self.delay = settings['delay']
        self.deadband = settings['deadband']
        self.torque = settings['torque']
        slope_rad = math.radians(settings['slope_deg'])
        self.p.setGravity(-9.81 * math.sin(slope_rad), 0.0, -9.81 * math.cos(slope_rad))
        base_masses = getattr(self, '_base_masses', None)
        for idx, link_idx in enumerate(range(-1, NUM_JOINTS)):
            kwargs = dict(lateralFriction=settings['lateral_friction'],
                          anisotropicFriction=[settings['anisotropic_x'], 1, 1], restitution=settings['restitution'])
            if base_masses is not None:
                kwargs['mass'] = base_masses[idx] * settings['mass_scale']
            self.p.changeDynamics(self.body, link_idx, **kwargs)

    def blend_dynamics(self, settings):
        self.dynamics_blend = (self.time, self.dynamics, {**self.dynamics, **settings})

    def start(self):
        self.armed = True

    def stop(self):
        self.armed = False
        self.pending.clear()
        if self.p is not None and hasattr(self, 'body'):
            for i in range(NUM_JOINTS):
                self.p.setJointMotorControl2(self.body, i, self.p.VELOCITY_CONTROL, force=0)

    def disconnect(self):
        if self.p is not None:
            try:
                self.stop()
            finally:
                self.p.disconnect()
                self.p = None

    def write_positions(self, positions, speed):
        if not self.armed:
            raise RuntimeError('Simulation is not armed')
        # Radio + bus latency: the servo sees the command only after the delay.
        self.pending.append((self.time + self.delay, dict(positions), speed))

    def _apply(self, positions, speed):
        states = self.p.getJointStates(self.body, list(range(NUM_JOINTS)))
        for i, joint in enumerate(self.config['joints']):
            if joint['id'] in positions:
                angle = (positions[joint['id']] - joint['zero']) / (joint['sign'] * COUNTS_PER_RADIAN)
                current = states[i][0]
                if abs(angle - current) * COUNTS_PER_RADIAN <= self.deadband:
                    angle = current  # inside the servo dead zone: hold where it is
                self.p.setJointMotorControl2(self.body, i, self.p.POSITION_CONTROL,
                    targetPosition=angle, maxVelocity=speed / COUNTS_PER_RADIAN, force=self.torque)

    def link_positions(self):
        # World-space centers of the floating base and each child link.
        base_pos = list(self.p.getBasePositionAndOrientation(self.body)[0])
        links = self.p.getLinkStates(self.body, list(range(NUM_JOINTS)), computeForwardKinematics=1)
        return [base_pos] + [list(s[0]) for s in links]

    def link_poses(self):
        base = self.p.getBasePositionAndOrientation(self.body)
        links = self.p.getLinkStates(self.body, list(range(NUM_JOINTS)), computeForwardKinematics=1)
        return [dict(position=list(base[0]), quaternion=list(base[1]))] + [
            dict(position=list(s[0]), quaternion=list(s[1])) for s in links
        ]

    def center_of_mass(self):
        positions = self.link_positions()
        # The episode mass scale is shared by all links and cancels in the weighted average.
        total_mass = sum(self._base_masses)
        return [sum(mass * position[axis] for mass, position in zip(self._base_masses, positions))
                / total_mass for axis in range(3)]

    def head_pose(self):
        """ID 1 head-body COM; local +X points away from the tail, Z is up."""
        position, quaternion = self.p.getBasePositionAndOrientation(self.body)
        forward = self.p.getMatrixFromQuaternion(quaternion)
        return dict(position=list(position), quaternion=list(quaternion),
                    yaw=math.atan2(forward[3], forward[0]))

    def step(self, seconds):
        if self.dynamics_blend:
            started, old, new = self.dynamics_blend
            progress = min(1., self.time - started)
            weight = (1 - math.cos(math.pi * progress)) / 2
            self.apply_dynamics({key: value + (new[key] - value) * weight for key, value in old.items()})
            if progress >= 1:
                self.dynamics_blend = None
        for _ in range(max(1, round(seconds / PHYSICS_DT))):
            while self.pending and self.pending[0][0] <= self.time:
                self._apply(*self.pending.popleft()[1:])
            self.p.stepSimulation()
            self.time += PHYSICS_DT

    def joint_torques_and_velocities(self):
        """Return (velocities_rad_s, torques_nm) lists for all NUM_JOINTS in one Bullet call."""
        states = self.p.getJointStates(self.body, list(range(NUM_JOINTS)))
        return [s[1] for s in states], [s[3] for s in states]

    def read_telemetry(self, dt=.05):
        # Advances physics by dt (the control period by default; replay passes logged intervals).
        self.step(dt)
        states = self.p.getJointStates(self.body, list(range(NUM_JOINTS)))
        state = {}
        for i, joint in enumerate(self.config['joints']):
            position, velocity, _, _ = states[i]
            state[joint['id']] = {'valid': True,
                'position': round(joint['zero'] + joint['sign'] * position * COUNTS_PER_RADIAN),
                'velocity': round(joint['sign'] * velocity * COUNTS_PER_RADIAN), 'load': None}
        return state
