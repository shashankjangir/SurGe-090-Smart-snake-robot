"""The gait player must move exactly like the original gait code, and change gaits without a jump."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gait import COUNTS_PER_RADIAN, load_map, targets_at
from training import snake_caterpillar
from training.closed_loop import ClosedLoopResidualPolicy, POLICY_KEYS
from training.gait_bank import GAITS, GaitBank, GaitPlayer, hand_made
from training.gait_evaluator import params_to_radians

STEP = 0.05


class GaitBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, cls.table = load_map(), hand_made()
        rng = np.random.default_rng(3)
        for floor in cls.table["closed_loop_residual"].values():
            floor["params"] = floor["params"] | {key: float(rng.uniform(-1, 1)) for key in POLICY_KEYS}
        cls.bank = GaitBank(cls.table)
        cls.sign = np.array([j["sign"] for j in cls.config["joints"]], float)

    def original(self, name, t, measured):
        params = self.table[name]["normal"]["params"]
        rad, late = params_to_radians(params), 1000.0  # past the start ramp, so the full wave is compared
        if name == snake_caterpillar.STAGE:
            start = round(late * rad["frequency"]) / rad["frequency"]
            targets = snake_caterpillar.targets(start + t, self.config, rad["yaw"], rad["pitch"], rad["frequency"], None, 2.0)
        else:
            targets = targets_at(t, self.config, *(rad[k] for k in ("yaw", "pitch", "bias", "frequency", "lag", "offset")), None, 1e-9,
                                 overrides=rad["overrides"], pitch_freq_ratio=rad["pitch_freq_ratio"])
        if name == "closed_loop_residual":
            angle, velocity, roll, pitch = measured
            counts = lambda values: {j["id"]: float(s * v * COUNTS_PER_RADIAN) for j, s, v in zip(self.config["joints"], self.sign, values[0])}
            position = {sid: value + 2048 for sid, value in counts(angle).items()}
            policy = ClosedLoopResidualPolicy(np.array([params[k] for k in POLICY_KEYS]))
            targets = policy.compute_targets(targets, self.config, position, counts(velocity), float(roll[0]), float(pitch[0]))
        return np.array([(targets[j["id"]] - j["zero"]) / (j["sign"] * COUNTS_PER_RADIAN) for j in self.config["joints"]])

    def test_all_gaits_match_the_original_code(self):
        rng = np.random.default_rng(1)
        measured = rng.uniform(-.4, .4, (1, 12)), rng.uniform(-1, 1, (1, 12)), np.array([.2]), np.array([-.1])
        for g, name in enumerate(GAITS):
            frequency = self.bank.frequency[g, 1]
            for t in (.3, 1.7, 4.45):
                angles = self.bank.angles(np.array([g]), np.array([1]), np.array([2 * np.pi * frequency * t]), np.ones(1), measured)[0]
                np.testing.assert_allclose(angles, self.original(name, t, measured), atol=2 / COUNTS_PER_RADIAN, err_msg=f"{name} at {t}")

    def test_every_change_of_gait_is_smooth(self):
        count = len(GAITS)
        old, new = (grid.ravel() for grid in np.meshgrid(np.arange(count), np.arange(count)))
        robots, rows = count * count, np.arange(count * count)
        player, one = GaitPlayer(self.bank, robots, STEP), np.ones(robots)
        measured = np.zeros((robots, 12)), np.zeros((robots, 12)), np.zeros(robots), np.zeros(robots)
        self.assertFalse(player.choose(rows, old, np.ones(robots, int)).any())  # the first gait is not a change
        last, wanted = player.target.copy(), []
        for step in range(90):
            if step == 45:
                np.testing.assert_array_equal(player.choose(rows, new, np.ones(robots, int)), old != new)
            target = player.step(one * 1.3, one * 1.25, one * .35, np.full((robots, 12), .14), measured)
            self.assertTrue(np.isfinite(target).all())
            self.assertLessEqual(np.abs(target).max(), player.LIMIT + 1e-9)
            self.assertLessEqual(np.abs(target - last).max(), player.fastest + 1e-9)
            wanted.append(np.abs(target - last).max())
            last = target.copy()
        player.reset(rows[:3])
        self.assertTrue((player.target[:3] == 0).all())


if __name__ == "__main__":
    unittest.main()
