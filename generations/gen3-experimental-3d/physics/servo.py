"""ST3215 command handling: delay, speed limit and deadband, for many robots at once."""
import numpy as np

CONTROL_S = 0.05  # the 20 Hz radio loop
TICKS = 5         # servo updates per control period
TICK_S = CONTROL_S / TICKS


class ServoBank:
    def __init__(self, robots, joints, delay_s, speed_rad_s, deadband_rad):
        self.shape = (robots, joints)
        self.delay = np.broadcast_to(np.asarray(delay_s, float), (robots,)).copy()
        self.speed = np.broadcast_to(np.asarray(speed_rad_s, float), (robots,)).copy()
        self.deadband = np.broadcast_to(np.asarray(deadband_rad, float), (robots,)).copy()
        self.queue = np.zeros((8, *self.shape))  # newest command first, one per control period
        self.reference = np.zeros(self.shape)

    def reset(self, rows, position):
        self.queue[:, rows] = position
        self.reference[rows] = position

    def command(self, target):
        self.queue = np.roll(self.queue, 1, axis=0)
        self.queue[0] = target

    def tick(self, index, position, tick_s=TICK_S):
        """Position each servo drives toward during tick `index` of the current period."""
        age = np.ceil((self.delay - index * TICK_S) / CONTROL_S - 1e-9).astype(int).clip(0, len(self.queue) - 1)
        goal = self.queue[age, np.arange(self.shape[0])]
        limit = self.speed[:, None] * tick_s
        self.reference += np.clip(goal - self.reference, -limit, limit)
        settled = np.abs(self.reference - position) <= self.deadband[:, None]
        return np.where(settled, position, self.reference)
