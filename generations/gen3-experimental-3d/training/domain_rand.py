"""Random tuning conditions and the fixed test conditions for gait calibration, for each floor type.

Friction is the forward grip; the belly skin in robot_params.json adds the extra sideways grip.
"""
from dataclasses import asdict, dataclass

import numpy as np

from physics.model import servo_limits
from physics.params import load_params

# Grip of the bare shell, lowest and highest. Every gait gets one version for each.
FLOORS = {"slippery": (0.15, 0.30), "normal": (0.30, 0.60), "grippy": (0.60, 0.95)}
STALL_TORQUE = servo_limits(load_params())[0]  # N·m at the battery voltage


TILT_DEG = {"slippery": 3.0, "normal": 5.0, "grippy": 6.0}  # steepest slope used for that floor


@dataclass(frozen=True)
class EpisodeDynamics:
    """Floor, slope and servo values for one run. The defaults are a tile floor and the fitted servo."""

    lateral_friction: float = 0.40
    delay: float = 0.14
    deadband: float = 3.0
    torque: float = STALL_TORQUE
    mass_scale: float = 1.0
    slope_deg: float = 0.0

    def as_kwargs(self) -> dict:
        return asdict(self)


def sample_dynamics(rng: np.random.Generator, hw_fit: dict | None = None, floor: str = "normal") -> EpisodeDynamics:
    """Random conditions for one candidate; servo ranges come from hardware runs when there are any."""
    fitted = hw_fit and hw_fit.get("calibrated")
    delay = hw_fit["delay_range"] if fitted else (0.08, 0.20)
    deadband = hw_fit["deadband_range"] if fitted else (1.0, 7.0)
    return EpisodeDynamics(
        lateral_friction=float(rng.uniform(*FLOORS[floor])),
        delay=float(rng.uniform(*delay)),
        deadband=float(rng.uniform(*deadband)),
        torque=float(rng.uniform(0.65, 1.0) * STALL_TORQUE),
        mass_scale=float(rng.uniform(0.85, 1.25)),
        slope_deg=float(rng.uniform(-TILT_DEG[floor], TILT_DEG[floor])),
    )


def benchmark_suite(floor: str = "normal") -> list[tuple[str, EpisodeDynamics]]:
    """The fixed conditions a gait's version for one floor type is scored on. They never change during a calibration."""
    low, high = FLOORS[floor]
    middle, tilt = (low + high) / 2, TILT_DEG[floor]
    return [
        ("middle_grip", EpisodeDynamics(lateral_friction=middle)),
        ("lowest_grip", EpisodeDynamics(lateral_friction=low)),
        ("highest_grip", EpisodeDynamics(lateral_friction=high)),
        ("uphill", EpisodeDynamics(lateral_friction=middle, slope_deg=tilt)),
        ("downhill", EpisodeDynamics(lateral_friction=middle, slope_deg=-tilt)),
        ("heavy_low_battery_slow_radio", EpisodeDynamics(lateral_friction=middle, mass_scale=1.2, torque=0.7 * STALL_TORQUE,
                                                         delay=0.20, deadband=6.0)),
    ]
