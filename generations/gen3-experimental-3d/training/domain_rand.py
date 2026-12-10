"""Domain randomization and 8-regime physical benchmark for Gen 3 PyBullet training."""
from dataclasses import asdict, dataclass

import numpy as np

from simulation import SERVO_TORQUE


@dataclass(frozen=True)
class EpisodeDynamics:
    """Physics, terrain slope, and servo parameters applied to a single rollout."""

    lateral_friction: float = 0.8
    anisotropic_x: float = 0.1
    delay: float = 0.10
    deadband: float = 3.0
    torque: float = SERVO_TORQUE
    mass_scale: float = 1.0
    slope_deg: float = 0.0
    restitution: float = 0.0

    def as_kwargs(self) -> dict:
        return asdict(self)


def sample_dynamics(rng: np.random.Generator, hw_fit: dict | None = None) -> EpisodeDynamics:
    """Sample realistic physical conditions biased toward 1:1 / near-isotropic real floors."""
    delay_lo, delay_hi = (hw_fit["delay_range"] if hw_fit and hw_fit.get("calibrated") else (0.04, 0.20))
    dead_lo, dead_hi = (hw_fit["deadband_range"] if hw_fit and hw_fit.get("calibrated") else (1.0, 7.0))
    # 75% near-isotropic / 1:1 floors (0.55..1.00), 25% moderate anisotropic (0.25..0.55)
    aniso = float(rng.uniform(0.55, 1.00) if rng.random() < 0.75 else rng.uniform(0.25, 0.55))
    return EpisodeDynamics(
        lateral_friction=float(rng.uniform(0.30, 1.35)),
        anisotropic_x=aniso,
        delay=float(rng.uniform(delay_lo, delay_hi)),
        deadband=float(rng.uniform(dead_lo, dead_hi)),
        torque=float(rng.uniform(0.65, 1.15) * SERVO_TORQUE),
        mass_scale=float(rng.uniform(0.85, 1.25)),
        slope_deg=float(rng.uniform(-8.0, 8.0)),
        restitution=float(rng.uniform(0.0, 0.25)),
    )


def benchmark_suite() -> list[tuple[str, EpisodeDynamics]]:
    """Fixed 12-regime held-out benchmark weighted toward realistic 1:1 / near-isotropic ground."""
    return [
        ("nominal_near_iso", EpisodeDynamics(lateral_friction=0.80, anisotropic_x=0.75)),
        ("ice_slippery", EpisodeDynamics(lateral_friction=0.30, anisotropic_x=0.85, delay=0.14, deadband=4.0, torque=0.90 * SERVO_TORQUE, mass_scale=1.0)),
        ("rubber_high_grip", EpisodeDynamics(lateral_friction=1.30, anisotropic_x=0.65, delay=0.07, deadband=2.0, torque=1.05 * SERVO_TORQUE, mass_scale=0.95)),
        ("carpet_isotropic", EpisodeDynamics(lateral_friction=0.95, anisotropic_x=0.80, delay=0.10, deadband=3.5, torque=1.00 * SERVO_TORQUE, mass_scale=1.05, restitution=0.05)),
        ("uphill_6deg", EpisodeDynamics(lateral_friction=0.85, anisotropic_x=0.75, delay=0.10, deadband=3.0, torque=1.05 * SERVO_TORQUE, mass_scale=1.0, slope_deg=6.0)),
        ("downhill_6deg", EpisodeDynamics(lateral_friction=0.70, anisotropic_x=0.75, delay=0.11, deadband=3.5, torque=0.90 * SERVO_TORQUE, mass_scale=1.0, slope_deg=-6.0, restitution=0.10)),
        ("battery_sag_latency", EpisodeDynamics(lateral_friction=0.75, anisotropic_x=0.80, delay=0.18, deadband=6.0, torque=0.68 * SERVO_TORQUE, mass_scale=1.15)),
        ("heavy_payload", EpisodeDynamics(lateral_friction=0.85, anisotropic_x=0.45, delay=0.12, deadband=3.0, torque=0.95 * SERVO_TORQUE, mass_scale=1.25)),
        ("isotropic_tile", EpisodeDynamics(lateral_friction=0.75, anisotropic_x=1.00, delay=0.10, deadband=3.0, torque=0.95 * SERVO_TORQUE, mass_scale=1.00)),
        ("isotropic_slick", EpisodeDynamics(lateral_friction=0.35, anisotropic_x=1.00, delay=0.12, deadband=4.0, torque=0.85 * SERVO_TORQUE, mass_scale=1.00)),
        ("isotropic_carpet", EpisodeDynamics(lateral_friction=1.05, anisotropic_x=0.95, delay=0.10, deadband=3.0, torque=1.00 * SERVO_TORQUE, mass_scale=1.05)),
        ("isotropic_uphill_6deg", EpisodeDynamics(lateral_friction=0.85, anisotropic_x=1.00, delay=0.10, deadband=3.0, torque=1.05 * SERVO_TORQUE, mass_scale=1.00, slope_deg=6.0)),
    ]
