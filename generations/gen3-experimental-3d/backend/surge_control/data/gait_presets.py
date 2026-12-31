"""Default and saved gait presets."""
import json
import math

from gait import validate_gait
from training import snake_caterpillar

from .atomic_json import atomic_json


DEFAULT_PRESETS = [
    {
        "name": "Pitch wave 5°",
        "description": "5° pitch commissioning wave, 0.1 Hz, 10s duration",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 5.0,
        "bias": 0.0,
        "frequency": 0.1,
        "lag": 90.0,
        "offset": 90.0,
        "speed": 100,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Pitch wave 10°",
        "description": "10° pitch wave with extended 8s ramp within 100 counts/s limit",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 10.0,
        "bias": 0.0,
        "frequency": 0.1,
        "lag": 90.0,
        "offset": 90.0,
        "speed": 100,
        "ramp": 8.0,
        "duration": 30.0
    },
    {
        "name": "Turning yaw trial (trained)",
        "description": "CMA-ES trained turning_yaw across all friction regimes (score 0.87)",
        "mode": "gait",
        "yaw": 38.3214,
        "pitch": 11.1876,
        "bias": 42.9599,
        "frequency": 0.2934,
        "lag": 55.4598,
        "offset": 90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Caterpillar crawl 10° (commissioning)",
        "description": "Pitch-only travelling wave, lag -72°; crawled backward in the 3 Nov 2026 PyBullet check (lag +72° crawls forward). 8s ramp keeps peak demand under 100 counts/s",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 10.0,
        "bias": 0.0,
        "frequency": 0.1,
        "lag": -72.0,
        "offset": 0.0,
        "speed": 100,
        "ramp": 8.0,
        "duration": 30.0
    },
    {
        "name": "Caterpillar crawl 20°",
        "description": "Pitch-only travelling wave at 0.25 Hz, lag -72°; peak demand ~477 counts/s. Crawled backward in the 3 Nov 2026 PyBullet check; lag +72° crawls forward",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 20.0,
        "bias": 0.0,
        "frequency": 0.25,
        "lag": -72.0,
        "offset": 0.0,
        "speed": 500,
        "ramp": 3.0,
        "duration": 24.0
    },
    {
        "name": "Serpenoid combined (trained)",
        "description": "CMA-ES trained serpenoid_3d across all friction regimes (score -0.17)",
        "mode": "gait",
        "yaw": 34.8179,
        "pitch": 0.1416,
        "bias": 0.0,
        "frequency": 0.2935,
        "lag": 92.8445,
        "offset": 55.4319,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Lateral undulation (trained)",
        "description": "CMA-ES trained lateral_undulation across all friction regimes (score 0.38)",
        "mode": "gait",
        "yaw": 29.3119,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": 0.5423,
        "lag": 27.6969,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Lateral undulation reverse (trained)",
        "description": "CMA-ES trained reverse_undulation across all friction regimes (score 0.21)",
        "mode": "gait",
        "yaw": 44.6047,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": -0.4529,
        "lag": 54.986,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sidewinding right (trained)",
        "description": "CMA-ES trained sidewinding_right across all friction regimes (score 1.27)",
        "mode": "gait",
        "yaw": 54.1647,
        "pitch": 6.9894,
        "bias": 0.0,
        "frequency": 0.4617,
        "lag": 49.2052,
        "offset": 90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sidewinding left (trained)",
        "description": "CMA-ES trained sidewinding_left across all friction regimes (score 1.27)",
        "mode": "gait",
        "yaw": 54.1647,
        "pitch": 6.9894,
        "bias": 0.0,
        "frequency": 0.4617,
        "lag": 49.2052,
        "offset": -90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Lateral rolling (trained)",
        "description": "CMA-ES trained lateral_rolling across all friction regimes (score 0.66)",
        "mode": "gait",
        "yaw": 10.264,
        "pitch": 10.1111,
        "bias": 0.0,
        "frequency": 0.4992,
        "lag": 0.0,
        "offset": 90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Caterpillar crawl forward (trained)",
        "description": "CMA-ES trained caterpillar_pitch across all friction regimes (score -4.47)",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 37.8762,
        "bias": 0.0,
        "frequency": 0.378,
        "lag": 50.0248,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sinus-lifting 2:1 · isotropic forward",
        "description": "2:1 pitch-to-yaw frequency lifts turning crests symmetrically for 1:1 isotropic floors",
        "mode": "gait",
        "yaw": 38.0,
        "pitch": 18.0,
        "bias": 0.0,
        "frequency": 0.35,
        "lag": 65.0,
        "offset": -90.0,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Tripod caterpillar · isotropic forward",
        "description": "Pitch traveling arch with alternating tripod yaw stability for slick 1:1 floors",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 24.0,
        "bias": 0.0,
        "frequency": 0.30,
        "lag": 85.0,
        "offset": 0.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Rectilinear low-profile creep",
        "description": "Low-profile belly-scale peristaltic arch (Marvi et al. 2013) with 5° yaw stabilizing arc",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 12.0,
        "bias": 5.0,
        "frequency": 0.20,
        "lag": 60.0,
        "offset": 0.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Rectilinear high-arch progression",
        "description": "High-clearance 1.5-wave vertical progression (Tesch 2009) with 10° yaw anti-tipping bias",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 28.0,
        "bias": 10.0,
        "frequency": 0.25,
        "lag": 90.0,
        "offset": 0.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Diagonal sidewinding · right (45°)",
        "description": "45° phase offset shifts sidewinding diagonally forward-and-right (Tesch 2009 / Astley 2015)",
        "mode": "gait",
        "yaw": 35.0,
        "pitch": 20.0,
        "bias": 0.0,
        "frequency": 0.30,
        "lag": 72.0,
        "offset": 45.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Diagonal sidewinding · left (−45°)",
        "description": "−45° phase offset shifts sidewinding diagonally forward-and-left",
        "mode": "gait",
        "yaw": 35.0,
        "pitch": 20.0,
        "bias": 0.0,
        "frequency": 0.30,
        "lag": 72.0,
        "offset": -45.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "High-wavenumber slithering (Hu 2009)",
        "description": "Short-wavelength ~1.88-wave slithering with subtle 2:1 weight-lifting (Hu et al. PNAS 2009)",
        "mode": "gait",
        "yaw": 35.0,
        "pitch": 8.0,
        "bias": 0.0,
        "frequency": 0.35,
        "lag": 135.0,
        "offset": -90.0,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Fast S-wave escape undulation",
        "description": "High-amplitude 1.0-wave rapid sprint/escape undulation (Jayne 2020) within 2144 cnt/s",
        "mode": "gait",
        "yaw": 50.0,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": 0.45,
        "lag": 72.0,
        "offset": 0.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 12.0
    },
    {
        "name": "Sinus-lifting 2:1 · turning (12° bias)",
        "description": "2:1 isotropic sinus-lifting with 12° yaw steering bias (Hu 2009 / Zhang 2021)",
        "mode": "gait",
        "yaw": 36.0,
        "pitch": 16.0,
        "bias": 12.0,
        "frequency": 0.32,
        "lag": 65.0,
        "offset": -90.0,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Isotropic 3D tripod-arch crawl",
        "description": "18° yaw wave at 45° offset adds a wide 3-point stance on slick 1:1 isotropic floors",
        "mode": "gait",
        "yaw": 18.0,
        "pitch": 26.0,
        "bias": 0.0,
        "frequency": 0.25,
        "lag": 90.0,
        "offset": 45.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Channel-brace concertina approx",
        "description": "Continuous-wave channel-crawling approximation (Marvi & Hu 2012): lateral brace + pitch advance",
        "mode": "gait",
        "yaw": 42.0,
        "pitch": 15.0,
        "bias": 0.0,
        "frequency": 0.25,
        "lag": 108.0,
        "offset": 0.0,
        "speed": 2144,
        "ramp": 2.5,
        "duration": 20.0
    },
    {
        "name": "Taper Overrides (trained)",
        "description": "CMA-ES trained taper_overrides across all friction regimes (score -0.16)",
        "mode": "gait",
        "yaw": 34.8179,
        "pitch": 0.1416,
        "bias": 0.0,
        "frequency": 0.2935,
        "lag": 92.8445,
        "offset": 55.4319,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Lateral Undulation Curve (trained)",
        "description": "CMA-ES trained lateral_undulation_curve across all friction regimes (score 0.91)",
        "mode": "gait",
        "yaw": 68.1366,
        "pitch": 0.0,
        "bias": 21.4751,
        "frequency": 0.3125,
        "lag": 57.815,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Caterpillar Reverse (trained)",
        "description": "CMA-ES trained caterpillar_reverse across all friction regimes (score -3.92)",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 40.372,
        "bias": 0.0,
        "frequency": 0.3124,
        "lag": -47.1739,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Rolling Mirror (trained)",
        "description": "CMA-ES trained rolling_mirror across all friction regimes (score 0.66)",
        "mode": "gait",
        "yaw": 10.264,
        "pitch": 10.1111,
        "bias": 0.0,
        "frequency": 0.4992,
        "lag": 0.0,
        "offset": -90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Corkscrew (trained)",
        "description": "CMA-ES trained corkscrew across all friction regimes (score 0.55)",
        "mode": "gait",
        "yaw": 58.6045,
        "pitch": 11.1299,
        "bias": 0.0,
        "frequency": 0.4833,
        "lag": 53.031,
        "offset": 90.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sinus Lifting (trained)",
        "description": "CMA-ES trained sinus_lifting across all friction regimes (score -0.34)",
        "mode": "gait",
        "yaw": 28.3723,
        "pitch": 10.1363,
        "bias": 0.0,
        "frequency": 0.1,
        "lag": 148.6364,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sinus Lift 2 1 (trained)",
        "description": "CMA-ES trained sinus_lift_2_1 across all friction regimes (score -0.00)",
        "mode": "gait",
        "yaw": 64.0114,
        "pitch": 12.8896,
        "bias": 0.0,
        "frequency": 0.4402,
        "lag": 71.3032,
        "offset": -128.885,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Tripod Caterpillar (trained)",
        "description": "CMA-ES trained tripod_caterpillar across all friction regimes (score -4.82)",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 43.117,
        "bias": 0.0,
        "frequency": 0.4561,
        "lag": 35.8367,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Self Learn Forward (trained)",
        "description": "CMA-ES trained self_learn_forward across all friction regimes (score -0.04)",
        "mode": "gait",
        "yaw": 33.4014,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": 0.3188,
        "lag": 67.4513,
        "offset": -27.7132,
        "pitch_freq_ratio": 1.3941,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Rectilinear Creep (trained)",
        "description": "CMA-ES trained rectilinear_creep across all friction regimes (score -0.30)",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 5.2332,
        "bias": 4.9679,
        "frequency": 0.2229,
        "lag": 95.1848,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Rectilinear High Arch (trained)",
        "description": "CMA-ES trained rectilinear_high_arch across all friction regimes (score -0.34)",
        "mode": "gait",
        "yaw": 0.0,
        "pitch": 14.5499,
        "bias": 6.5152,
        "frequency": 0.1805,
        "lag": 132.9506,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Diagonal Sidewind Right (trained)",
        "description": "CMA-ES trained diagonal_sidewind_right across all friction regimes (score 0.99)",
        "mode": "gait",
        "yaw": 61.8418,
        "pitch": 11.4966,
        "bias": 0.0,
        "frequency": 0.4981,
        "lag": 49.5244,
        "offset": 68.9964,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Diagonal Sidewind Left (trained)",
        "description": "CMA-ES trained diagonal_sidewind_left across all friction regimes (score 0.99)",
        "mode": "gait",
        "yaw": 61.8418,
        "pitch": 11.4966,
        "bias": 0.0,
        "frequency": 0.4981,
        "lag": 49.5244,
        "offset": -68.9964,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "High Wavenumber Slither (trained)",
        "description": "CMA-ES trained high_wavenumber_slither across all friction regimes (score -0.18)",
        "mode": "gait",
        "yaw": 61.053,
        "pitch": 3.137,
        "bias": 0.0,
        "frequency": 0.2456,
        "lag": 142.1706,
        "offset": 33.8902,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Escape Undulation (trained)",
        "description": "CMA-ES trained escape_undulation across all friction regimes (score 0.09)",
        "mode": "gait",
        "yaw": 54.3443,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": 0.4576,
        "lag": 54.1353,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Sinus Lift 2 1 Turn (trained)",
        "description": "CMA-ES trained sinus_lift_2_1_turn across all friction regimes (score 1.46)",
        "mode": "gait",
        "yaw": 40.3502,
        "pitch": 6.9423,
        "bias": 21.1027,
        "frequency": 0.2519,
        "lag": 27.6166,
        "offset": -42.5389,
        "pitch_freq_ratio": 2.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Isotropic Tripod Arch (trained)",
        "description": "CMA-ES trained isotropic_tripod_arch across all friction regimes (score -0.35)",
        "mode": "gait",
        "yaw": 37.6591,
        "pitch": 12.0,
        "bias": 0.0,
        "frequency": 0.1341,
        "lag": 128.5289,
        "offset": 61.8419,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Channel Concertina (trained)",
        "description": "CMA-ES trained channel_concertina across all friction regimes (score -0.32)",
        "mode": "gait",
        "yaw": 18.0,
        "pitch": 5.2721,
        "bias": 0.0,
        "frequency": 0.1036,
        "lag": 143.587,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
    {
        "name": "Closed Loop Residual (trained)",
        "description": "CMA-ES trained closed_loop_residual across all friction regimes (score -0.30)",
        "mode": "gait",
        "yaw": 29.3119,
        "pitch": 0.0,
        "bias": 0.0,
        "frequency": 0.5423,
        "lag": 27.6969,
        "offset": 0.0,
        "pitch_freq_ratio": 1.0,
        "speed": 2144,
        "ramp": 2.0,
        "duration": 10.0
    },
]


ARCHIVED_ORIGINAL_PRESETS = [
    {"stage": "caterpillar_pitch", "original_name": "Caterpillar crawl 20° forward", "replaced_by": "Caterpillar crawl forward (trained)", "yaw": 0.0, "pitch": 20.0, "bias": 0.0, "frequency": 0.2, "lag": 72.0, "offset": 0.0, "speed": 900, "ramp": 2.5, "duration": 30.0},
    {"stage": "lateral_undulation", "original_name": "Lateral undulation 30° / · forward (45°)", "replaced_by": "Lateral undulation (trained)", "yaw": 30.0, "pitch": 0.0, "bias": 0.0, "frequency": 0.2, "lag": 90.0, "offset": 0.0, "speed": 900, "ramp": 2.5, "duration": 30.0},
    {"stage": "reverse_undulation", "original_name": "Lateral undulation 30° reverse / · reverse (45°)", "replaced_by": "Lateral undulation reverse (trained)", "yaw": 30.0, "pitch": 0.0, "bias": 0.0, "frequency": -0.2, "lag": 90.0, "offset": 0.0, "speed": 900, "ramp": 2.5, "duration": 30.0},
    {"stage": "sidewinding_right", "original_name": "Sidewinding 30°/10° right / · right (40°/20°)", "replaced_by": "Sidewinding right (trained)", "yaw": 30.0, "pitch": 10.0, "bias": 0.0, "frequency": 0.2, "lag": 96.0, "offset": 90.0, "speed": 900, "ramp": 2.5, "duration": 30.0},
    {"stage": "sidewinding_left", "original_name": "Sidewinding 30°/10° left / · left (40°/20°)", "replaced_by": "Sidewinding left (trained)", "yaw": 30.0, "pitch": 10.0, "bias": 0.0, "frequency": 0.2, "lag": 96.0, "offset": -90.0, "speed": 900, "ramp": 2.5, "duration": 30.0},
    {"stage": "lateral_rolling", "original_name": "Lateral rolling 25° / · right", "replaced_by": "Lateral rolling (trained)", "yaw": 25.0, "pitch": 25.0, "bias": 0.0, "frequency": 0.15, "lag": 0.0, "offset": 90.0, "speed": 900, "ramp": 3.0, "duration": 30.0},
    {"stage": "serpenoid_3d", "original_name": "Serpenoid combined 5°/5°", "replaced_by": "Serpenoid combined (trained)", "yaw": 5.0, "pitch": 5.0, "bias": 0.0, "frequency": 0.1, "lag": 90.0, "offset": 90.0, "speed": 100, "ramp": 2.0, "duration": 15.0},
    {"stage": "turning_yaw", "original_name": "Turning yaw trial 5° / Pivot turn (40°)", "replaced_by": "Turning yaw trial (trained) / Pivot turn (trained)", "yaw": 5.0, "pitch": 0.0, "bias": 5.0, "frequency": 0.1, "lag": 90.0, "offset": 90.0, "speed": 100, "ramp": 4.0, "duration": 10.0},
]


STAGE_TO_PRESET_NAME = {
    "caterpillar_pitch": "Caterpillar crawl forward (trained)",
    "lateral_undulation": "Lateral undulation (trained)",
    "reverse_undulation": "Lateral undulation reverse (trained)",
    "sidewinding_right": "Sidewinding right (trained)",
    "sidewinding_left": "Sidewinding left (trained)",
    "lateral_rolling": "Lateral rolling (trained)",
    "serpenoid_3d": "Serpenoid combined (trained)",
    "turning_yaw": "Turning yaw trial (trained)",
    "caterpillar_reverse": "Caterpillar Reverse (trained)",
    "lateral_undulation_curve": "Lateral Undulation Curve (trained)",
    "rolling_mirror": "Rolling Mirror (trained)",
    "corkscrew": "Corkscrew (trained)",
    "sinus_lifting": "Sinus Lifting (trained)",
    "sinus_lift_2_1": "Sinus Lift 2 1 (trained)",
    "tripod_caterpillar": "Tripod Caterpillar (trained)",
    "rectilinear_creep": "Rectilinear Creep (trained)",
    "rectilinear_high_arch": "Rectilinear High Arch (trained)",
    "diagonal_sidewind_right": "Diagonal Sidewind Right (trained)",
    "diagonal_sidewind_left": "Diagonal Sidewind Left (trained)",
    "high_wavenumber_slither": "High Wavenumber Slither (trained)",
    "escape_undulation": "Escape Undulation (trained)",
    "sinus_lift_2_1_turn": "Sinus Lift 2 1 Turn (trained)",
    "isotropic_tripod_arch": "Isotropic Tripod Arch (trained)",
    "channel_concertina": "Channel Concertina (trained)",
    "self_learn_forward": "Self Learn Forward (trained)",
    "taper_overrides": "Taper Overrides (trained)",
    "closed_loop_residual": "Closed Loop Residual (trained)",

    # Additional curriculum stages for all 42 presets
    "pitch_wave_5": "Pitch wave 5°",
    "pitch_wave_10": "Pitch wave 10°",
    "caterpillar_crawl_10_commissioning": "Caterpillar crawl 10° (commissioning)",
    "caterpillar_crawl_20": "Caterpillar crawl 20°",
    "sinus_lift_2_1_isotropic": "Sinus-lifting 2:1 · isotropic forward",
    "tripod_caterpillar_isotropic": "Tripod caterpillar · isotropic forward",
    "rectilinear_creep_low_profile": "Rectilinear low-profile creep",
    "rectilinear_high_arch_progression": "Rectilinear high-arch progression",
    "diagonal_sidewind_right_45": "Diagonal sidewinding · right (45°)",
    "diagonal_sidewind_left_45": "Diagonal sidewinding · left (−45°)",
    "high_wavenumber_slither_base": "High-wavenumber slithering (Hu 2009)",
    "escape_undulation_fast": "Fast S-wave escape undulation",
    "sinus_lift_2_1_turn_bias": "Sinus-lifting 2:1 · turning (12° bias)",
    "isotropic_tripod_arch_3d": "Isotropic 3D tripod-arch crawl",
    "channel_concertina_brace": "Channel-brace concertina approx",
}


def validate_preset(config, preset, speed):
    validate_gait(
        config, *(math.radians(preset[key]) for key in ('yaw', 'pitch', 'bias')),
        preset['frequency'], math.radians(preset['lag']), math.radians(preset['offset']),
        preset['duration'], preset['ramp'], speed=speed,
        pitch_freq_ratio=preset.get('pitch_freq_ratio', 1.0),
    )


def _trained_gaits(runs_dir):
    best_file = runs_dir.parent / 'training' / 'best_gaits.json'
    try:
        data = json.loads(best_file.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            return {}, None
        stages = data.get('stages', {})
        if not isinstance(stages, dict):
            return {}, None
    except (OSError, UnicodeError, ValueError):
        return {}, None
    return stages, data.get('last_trained_stage')


def _completed_caterpillar(record):
    return (isinstance(record, dict) and isinstance(record.get('params'), dict)
            and type(record.get('train_count')) is int and record['train_count'] > 0
            and isinstance(record.get('bench_metrics'), dict)
            and record['bench_metrics'].get('valid') is True)


def trained_caterpillar(runs_dir):
    stages, _ = _trained_gaits(runs_dir)
    record = stages.get(snake_caterpillar.STAGE)
    if not _completed_caterpillar(record):
        raise ValueError('Finish snake caterpillar training before starting the preset')
    return record['params']


def _merge_trained_gaits(presets, runs_dir, config):
    stages, last_trained = _trained_gaits(runs_dir)
    if not stages:
        return presets
    used_names = {p['name'] for p in presets}
    ordered_stages = sorted(
        ((i, item) for i, item in enumerate(stages.items()) if isinstance(item[1], dict)),
        key=lambda item: (item[1][0] == last_trained, str(item[1][1].get('trained_at') or ''), item[0]),
        reverse=True,
    )
    trained_list = []
    for _, (stage, rec) in ordered_stages:
        caterpillar = stage == snake_caterpillar.STAGE
        if caterpillar and not _completed_caterpillar(rec):
            continue
        label = 'snake caterpillar' if caterpillar else (
            STAGE_TO_PRESET_NAME.get(stage) or f"{stage.replace('_', ' ').title()} (trained)"
        )
        if label in used_names:
            label += ' · training candidate'
        if label in used_names:
            continue
        try:
            p = rec['params']
            candidate = {
                'name': label,
                'description': f"Trained simulation candidate for {stage} (score {float(rec.get('bench_score', 0)):.2f})",
                'mode': 'gait',
                **{key: p[key] for key in ('yaw', 'pitch', 'frequency', 'lag', 'offset')},
                'bias': p.get('bias', 0.0),
                'pitch_freq_ratio': p.get('pitch_freq_ratio', 1.0),
                'speed': 3000,
                'ramp': 2.0,
                'duration': 10.0,
                'simulation_only': not caterpillar,
                'training_candidate': True,
            }
            if caterpillar:
                candidate['motion_preset'] = snake_caterpillar.STAGE
                candidate['description'] = (
                    'Trained localized wave. Available in Simulation and Hardware.'
                    f' Simulated torque capped at {snake_caterpillar.TORQUE_CAP_NM:.2f} N·m per joint.'
                )
            else:
                validate_preset(config, candidate, candidate['speed'])
        except (KeyError, TypeError, ValueError):
            continue
        used_names.add(label)
        trained_list.append(candidate)
    return trained_list + presets


def _load_saved(runs_dir):
    preset_file = runs_dir / 'presets.json'
    try:
        presets = json.loads(preset_file.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return DEFAULT_PRESETS
    except (OSError, UnicodeError, ValueError) as exc:
        raise RuntimeError('Could not read saved gait presets. Restore or repair presets.json before editing.') from exc
    if not isinstance(presets, list) or any(
        not isinstance(preset, dict) or not isinstance(preset.get('name'), str) for preset in presets
    ):
        raise RuntimeError('Invalid saved gait presets. Restore or repair presets.json before editing.')
    return presets


def load(runs_dir, config):
    presets = []
    hardware_limit = min(3000, config['speed'])
    for preset in _load_saved(runs_dir):
        try:
            validate_preset(config, preset, 3000)
        except (KeyError, TypeError, ValueError):
            continue
        try:
            validate_preset(config, preset, min(preset['speed'], hardware_limit))
            if preset['speed'] > hardware_limit:
                raise ValueError('Preset speed is above the saved hardware limit')
        except (KeyError, TypeError, ValueError):
            preset = dict(preset, simulation_only=True)
        presets.append(preset)
    return _merge_trained_gaits(presets, runs_dir, config)


def save(runs_dir, preset, expected=...):
    presets = _load_saved(runs_dir)
    existing_preset = next((p for p in presets if p['name'] == preset['name']), None)
    if isinstance(expected, dict):
        expected = {k: v for k, v in expected.items() if k != 'simulation_only'}
    if expected is not ... and expected != existing_preset:
        raise RuntimeError('Preset changed; reload the presets before saving')
    # Replace if name exists, else append
    existing = [p for p in presets if p['name'] != preset['name']]
    existing.append(preset)
    preset_file = runs_dir / 'presets.json'
    atomic_json(preset_file, existing)
    return existing


def delete(runs_dir, name):
    presets = _load_saved(runs_dir)
    if not any(p['name'] == name for p in presets):
        raise ValueError('Saved preset not found')
    updated = [p for p in presets if p['name'] != name]
    preset_file = runs_dir / 'presets.json'
    atomic_json(preset_file, updated)
    return updated
