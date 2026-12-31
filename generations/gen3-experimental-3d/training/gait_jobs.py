"""What each gait is for, and how well one run did that job. Standing still never counts as doing it."""
import math

USEFUL_MPS = 0.02      # a gait has to travel at least this fast in its named direction
USEFUL_TURN_DPS = 5.0  # or turn at least this fast
QUICK = 7.5
ON_COURSE = 0.7        # share of the travel that has to be in the named direction (within 45 degrees)
DIAGONAL = math.sqrt(0.5)

LEFT, RIGHT = 1, -1
# Two each way, so the brain can turn on both sides.
TURNS = {"turning_yaw": RIGHT, "lateral_undulation_curve": LEFT, "sinus_lift_2_1_turn": RIGHT, "sinus_lift_2_1_turn_bias": LEFT}
# (forward, left). Everything not listed moves forward; None is any direction.
DIRECTIONS = {
    "reverse_undulation": (-1, 0), "caterpillar_reverse": (-1, 0),
    "sidewinding_right": (0, -1), "sidewinding_left": (0, 1),
    "lateral_rolling": (0, 1), "rolling_mirror": (0, -1),
    "diagonal_sidewind_right": (DIAGONAL, -DIAGONAL), "diagonal_sidewind_right_45": (DIAGONAL, -DIAGONAL),
    "diagonal_sidewind_left": (DIAGONAL, DIAGONAL), "diagonal_sidewind_left_45": (DIAGONAL, DIAGONAL),
    "corkscrew": None,
}


def judge(stage, forward_m, left_m, turn_deg, seconds, energy_j, weight_n, strain):
    """Return (score, passed). A pass is worth at least 1, so a gait that fails can never beat one that works.

    strain is the average motor torque as a share of its long-term rating.
    """
    travel = math.hypot(forward_m, left_m)
    if stage in TURNS:
        useful = turn_deg * TURNS[stage] / seconds / USEFUL_TURN_DPS
        passed = useful >= 1
        tidy = 1 / (1 + travel / 0.5)  # turning on the spot is the tidiest turn
        effort = energy_j / (weight_n * max(0.05, math.radians(abs(turn_deg)) * 0.3))
    else:
        direction = DIRECTIONS.get(stage, (1, 0))
        along = travel if direction is None else forward_m * direction[0] + left_m * direction[1]
        useful = along / seconds / USEFUL_MPS
        passed = useful >= 1 and along >= ON_COURSE * travel
        tidy = max(0.0, along / max(travel, 1e-6)) / (1 + abs(turn_deg) / 45)
        effort = energy_j / (weight_n * max(0.05, travel))
    if not passed:
        return 0.5 * max(-1.0, min(1.0, useful)), False
    # Reliability first. Speed counts up to QUICK times the useful minimum, 15 cm/s, and not beyond.
    return 1 + tidy + 0.5 * max(0.0, 1 - strain) + 0.3 / (1 + effort / 5) + 0.8 * min(1.0, useful / QUICK), True
