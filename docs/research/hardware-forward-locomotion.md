# Hardware Forward Locomotion for Gen 3 (Wheelless 12-DOF Alternating-Axis Snake Robot)

Researched 8 December 2026 against primary robotics literature, Waveshare ST3215 specifications, and the SURGE-090 Gen 3 codebase (`generations/gen3-experimental-3d/gait.py`, `simulation.py`, `training/domain_rand.py`, `joint_map.json`, and `backend/web_dashboard/static/models/gen3-cad.json`).

---

## Executive Summary

A wheelless, scaleless 12-DOF alternating-axis (pitch/yaw) snake robot with smooth 3D-printed cylindrical segments fails to move forward via planar lateral undulation on real floors (tile, concrete, wood) because **planar lateral undulation physically requires anisotropic ground friction ($\mu_n \gg \mu_t$)**. Smooth plastic shells have nearly **isotropic friction ($\mu_n \approx \mu_t$)**, causing lateral push forces to cancel symmetrically ($v_{\text{forward}} \approx 0$).

This failure was masked in simulation because `generations/gen3-experimental-3d/simulation.py` (`connect()` / `reset()`) and `training/domain_rand.py` hardcode `anisotropicFriction=[anisotropic_x, 1, 1]` with default `anisotropic_x = 0.1` (a 10:1 normal-to-tangential friction ratio) and even `"carpet_isotropic"` uses `anisotropic_x = 0.40` rather than `1.0`.

To achieve reliable forward locomotion in hardware:
1. **Mechanical quick wins** (passive wheels/rollers or directional belly scales/ratcheting skids) immediately restore $\mu_n \gg \mu_t$ for planar and 3D undulation.
2. **Software-only solutions** break isotropic symmetry via **2:1 sinus-lifting ($f_{\text{pitch}} = 2 f_{\text{yaw}}$)**, **caterpillar/rectilinear pitch waves** (with high-friction belly contact and bounded lifted-segment count), or **sidewinding/lateral rolling**, validated in PyBullet at `anisotropic_x = 1.0`.

---

## 1. Why Planar Lateral Undulation Fails on Real Floors

### 1.1 The Anisotropic Friction Requirement ($\mu_n \gg \mu_t$)
In Hirose's classical serpenoid model (*Biologically Inspired Robots*, 1993) and its formalization by Liljebäck et al. (2013) and Hu et al. (2009), a snake robot with no external obstacles pushes against the ground along its body normal. Forward propulsion requires the normal (lateral) friction coefficient $\mu_n$ (or viscous coefficient $c_n$) to be substantially greater than the tangential (longitudinal) friction coefficient $\mu_t$ (or $c_t$):

- **Propulsion condition:** Net forward thrust is proportional to $(c_n - c_t)$ or $(\mu_n - \mu_t)$ integrated over the undulating wave.
- **Isotropic failure ($\mu_n \approx \mu_t$):** When a smooth, cylindrical 3D-printed shell (PLA/PETG/ABS) slides on tile, concrete, or wood, the contact patch is symmetric in all horizontal directions ($\mu_n / \mu_t \approx 1.0$). Lateral segments slip sideways at roughly the same resistance as they slide forward or backward, so the net propulsive impulse over a cycle cancels to zero and the robot wags in place.

### 1.2 Why Gen 3 PyBullet Simulation Masked the Problem
In `generations/gen3-experimental-3d/simulation.py` (lines 80–83, 110–111) and `training/domain_rand.py` (lines 14, 45–52):
- Default `anisotropic_x = 0.1` sets longitudinal friction to $0.1 \times \mu_{\text{lateral}}$ (a 10:1 anisotropy ratio).
- Even the `"carpet_isotropic"` benchmark regime in `domain_rand.py` uses `anisotropic_x = 0.40` (still 2.5:1 anisotropic).
- **Result:** Planar and near-planar presets appear to crawl >1.5 m in simulation while stalling completely on a real floor where `anisotropic_x ≈ 1.0`.

---

## 2. Software-Only Solutions (No Hardware Modification)

### 2.1 Sinus-Lifting ($f_{\text{pitch}} = 2 f_{\text{yaw}}$)
- **Primary Sources:** Ma (1999, *IEEE ICRA*), Yamada & Hirose (2006/2008, *ACM-R4/R5*), Transeth et al. (2008, *IEEE TRO*), Tesch et al. (2009, *Advanced Robotics*, "Slithering" gait).
- **Mechanism:** During planar lateral undulation, segments near the wave inflection points move mostly perpendicular to the travel direction and generate forward thrust, while segments at the wave peaks/troughs move nearly parallel to travel or drag sideways. By driving the vertical (pitch) joints at **twice the temporal frequency of the horizontal (yaw) joints** ($f_{\text{pitch}} = 2 f_{\text{yaw}}$), the robot periodically lifts the high-drag/transitioning segments off the floor while pressing the thrust-generating segments into the floor.
- **Why it works on isotropic floors:** Dynamic normal-force modulation ($\Delta F_N$) breaks the symmetry of isotropic Coulomb friction ($\mu_n = \mu_t$): weighted segments anchor/push during the forward-thrust phase, and unweighted/lifted segments recover without backward drag.
- **Gap in Gen 3 `gait.py`:** `targets_at()` currently computes a single `phase = 2 * math.pi * frequency * t` shared by both `yaw` and `pitch`. A `pitch_freq_ratio` (default `1.0`, set to `2.0` for sinus-lifting) or independent `pitch_frequency` is required to express true 2:1 sinus-lifting.

### 2.2 Caterpillar / Rectilinear / Traveling-Wave Inchworm Gaits (Pitch-Only Wave)
- **Primary Sources:** Tesch et al. (2009, *Advanced Robotics*, §4.1.1, §5.1 "Linear progression"), Chang, Serrano, & Vela (2016, *IEEE CDC*, shape-centric traveling-wave rectilinear locomotion).
- **Mechanism:** `A_yaw = 0`, `A_pitch > 0`, propagating a vertical arch from head to tail (or tail to head).
- **Critical Hardware Factors for Gen 3:**
  1. **Phase lag sign:** In `gait.py` (`sin(phase - k * lag)`), `frequency > 0` and `lag > 0` sends the wave head-to-tail. PyBullet trials recorded in `docs/GEN3_HANDOFF.md` confirm `lag = +72°` crawls forward and `lag = -72°` crawls backward.
  2. **Static friction & anchor slip:** Because bare 3D-printed shells have low static friction on tile/wood ($\mu_s \approx 0.2\text{--}0.35$), grounded segments easily slip backward when the arch pushes forward. Keeping `A_pitch` moderate (25°–45°) and `lag` in 90°–120° maximizes the number of grounded anchor segments relative to lifted segments.
  3. **Roll stability:** A pure pitch wave on round 57 mm cylinders (`gen3-cad.json`) tends to tip onto its side. Tesch et al. (2009) add a small lateral `bias` (creating a gentle arc) or an S-shaped lateral footprint (`overrides` on yaw joints) to prevent tipping.
  4. **Torque budget vs. lifted segments (ST3215 check):**
     - Waveshare ST3215 stall torque: **2.94 Nm** ($30\text{ kg}\cdot\text{cm}$) at 12 V; scaled to 3S LiPo (11.1 V) in `simulation.py`: `SERVO_TORQUE = 2.94 * 11.1 / 12 = 2.72 Nm`.
     - Gen 3 link spacing from `gen3-cad.json`: $L = 0.05837\text{ m}$ per module; illustrative link mass $m = 0.25\text{ kg}$ (`simulation.py`).
     - Static cantilever gravity torque at the base pitch joint supporting $k$ lifted links:
       $$\tau_{\text{static}} \approx m g L \sum_{j=1}^{k} (j - 0.5)$$
       - $k = 3$ links: $0.25 \times 9.81 \times 0.05837 \times 4.5 \approx \mathbf{0.64\text{ Nm}}$ (24% of 11.1 V stall — safe).
       - $k = 5$ links: $0.25 \times 9.81 \times 0.05837 \times 12.5 \approx \mathbf{1.79\text{ Nm}}$ (66% of 11.1 V stall — near dynamic/sag limit).
       - $k = 6$ links: $0.25 \times 9.81 \times 0.05837 \times 18.0 \approx \mathbf{2.58\text{ Nm}}$ (95% of 11.1 V stall — risks stall, thermal/voltage sag, and tracking-error trip).

### 2.3 Sidewinding and Lateral Rolling (Isotropic Fallback Gaits)
- **Primary Sources:** Marvi et al. (2014, *Science*, `Δφ = π/2 = 90°`, `λ = 0.5 L`), Gong et al. (2016, *IJRR*, `offset = ±90°`), Tesch et al. (2009, *Advanced Robotics*), Mori & Hirose (2002/2006, *IEEE IROS* / *JRM* lateral rolling on ACM-R3).
- **Mechanism:** Combining yaw and pitch waves of equal frequency with a $\pm 90^\circ$ phase offset (`offset = ±π/2`) lifts segments sequentially as the body rolls/plants onto static ground contacts. Because the grounded segments experience **zero sliding velocity** during contact, sidewinding and lateral rolling work reliably on **completely isotropic** flat floors (tile, concrete, wood) without wheels or scales, though net travel is perpendicular to the body's long axis.

---

## 3. Mechanical / Physical Solutions (Low-Cost, High-Impact)

| Solution | Primary Source | Friction Effect | Pros / Cons for Gen 3 |
|---|---|---|---|
| **Passive longitudinal wheels / skate blades** | Mori & Hirose (2001, *IROS*, ACM-R3); Yamada et al. (2005, ACM-R5); Liljebäck et al. (2013, Ch. 2) | $\mu_t \approx 0.02\text{--}0.05$ (rolling), $\mu_n \approx 0.6\text{--}0.9$ (lateral) | **Highest forward speed** on tile/wood/concrete; requires mounting brackets/axles on ventral face (or circumferential ring wheels for 3D gaits). |
| **Directional belly scales / angled bristles / kirigami skins** | Hu et al. (2009, *PNAS*); Marvi & Hu (2012, *J. R. Soc. Interface*); Rafsanjani et al. (2018, *Science Robotics*) | $\mu_{\text{backward}} > \mu_{\text{forward}}$ and $\mu_n > \mu_t$ | Zero moving parts, low profile; works on carpet, concrete, and wood; angled silicone flaps or 3D-printed TPU ratchet skids snap onto existing 57 mm shells. |
| **High-friction silicone bands** (belly strips / O-rings) | Hu et al. (2009); Tesch et al. (2009) | Raises $\mu_s$ uniformly ($\mu_n \approx \mu_t$ remains isotropic) | **Hurts or does not fix planar lateral undulation**, but **significantly improves** caterpillar/rectilinear and sidewinding gaits by preventing anchor slip on smooth tile/wood. |
| **Low-friction PTFE skids** | Liljebäck et al. (2013) | Lowers $\mu$ uniformly unless directional | Only helps if combined with directional edges/wheels or 2:1 sinus-lifting; bare PTFE alone still has $\mu_n \approx \mu_t$. |

---

## 4. Control & Calibration Checks on Gen 3

1. **Joint sign & calibration verification (`joint_map.json`):**
   - Current map: ID 1 pitch `+1`, IDs 3/5/7/9/11 pitch `-1`, all even yaw IDs `2,4,6,8,10,12` `+1`; zero `2048`, limits `796–3300` (±110°).
   - **Check required:** `docs/GEN3_HANDOFF.md` notes IDs 11 and 12 were marked `calibrated: true` on 10 November 2026 without powered jog verification, and installed receiver firmware may still be 10-motor / ±70° until reflashed. A single inverted pitch sign breaks rectilinear and sinus-lifting wave propagation.
2. **Servo deadband, latency, and speed/torque limits:**
   - `simulation.py`: `SERVO_DEADBAND = 3` counts ($\approx 0.26^\circ$), `SERVO_DELAY = 0.1 s` (hardware logs show ~0.25 s command-to-feedback lag), `SERVO_TORQUE = 2.72 Nm` (at 11.1 V 3S LiPo).
   - `joint_map.json`: `speed = 2144` counts/s ($\approx 188^\circ/\text{s}$, ~70% of ST3215 45 RPM = 3072 counts/s no-load at 12 V). Keep gait `calc_peak_speed()` well below `2144` counts/s and `frequency ≤ 0.4–0.5 Hz` so loaded pitch joints do not trip `tracking_error = 492` (`tracking_timeout = 0.5 s`).
3. **Isotropic PyBullet validation (`anisotropic_x = 1.0`):**
   - Any gait tuned for real-world wheelless floor travel **must** be tested in PyBullet with `anisotropic_x = 1.0` (and `lateral_friction = 0.35–0.6` for tile/wood) before hardware trials.

---

## 5. Prioritized Action Plan

### Priority 1: Mechanical Quick Wins (Highest Reliability)
1. **For immediate planar/3D forward crawling on tile/wood/concrete:** Add snap-on **passive caster/inline roller wheels** or **angled TPU/silicone directional belly skids** ($\approx 30^\circ\text{--}45^\circ$ backward-raked teeth/bristles) along the ventral side of the 57 mm segments to create $\mu_n > \mu_t$ and $\mu_{\text{backward}} > \mu_{\text{forward}}$.
2. **For pitch-wave / sidewinding grip on slick tile:** Wrap 1–2 **silicone O-rings / grip tape bands** around the ventral contact zones of each segment (do not expect planar lateral undulation to work with uniform silicone alone).

### Priority 2: Software `2:1` Sinus-Lifting + Isotropic PyBullet Testing
1. **Update `gait.py` (`targets_at` / `validate_gait`):** Add an optional `pitch_freq_ratio` parameter (default `1.0`; set `2.0` for sinus-lifting) so `pitch` runs at $2 f_{\text{yaw}}$ without breaking existing presets.
2. **Add an isotropic regime to `training/domain_rand.py`:** Add `anisotropic_x = 1.0` (e.g., `tile_isotropic` with `lateral_friction=0.45, anisotropic_x=1.0`) and score all candidate presets (2:1 sinus-lifting, rectilinear pitch wave with small lateral bias, and sidewinding) under `anisotropic_x = 1.0`.
3. **Keep lifted arch count $\le 4$ segments** in rectilinear/sinus-lifting presets (`lag` 90°–120°, `A_pitch` 25°–45°) so static + dynamic torque stays well below the 2.72 Nm (3S LiPo) ST3215 limit.

### Priority 3: Hardware Commissioning Checklist
1. Confirm receiver firmware matches 12 motors (`NUM_MOTORS 12`) and verify 12/12 servo torque-off responses.
2. Jog each joint individually (especially pitch IDs 1, 3, 5, 7, 9, 11 and newly added 11, 12) and confirm physical sign matches `joint_map.json` (positive pitch bends upward/dorsally consistently).
3. Measure actual 3S LiPo voltage under load and weigh a sample segment to replace the illustrative `0.25 kg` in `simulation.py`.
4. Run isotropic-capable gaits first (**sidewinding** `offset = ±90°` or **caterpillar** with silicone grip bands, then **2:1 sinus-lifting**) at low frequency (`0.15–0.30 Hz`) and amplitude (`25°–35°`) on the floor before scaling up.

---

## 6. Primary-Source Citations

1. **Hirose, S. (1993).** *Biologically Inspired Robots: Snake-Like Locomotors and Manipulators*. Oxford University Press. (Foundational serpenoid curve and anisotropic friction propulsion theory.)
2. **Ma, S. (1999).** "Analysis of snake movement forms for realization of snake-like robots." *Proceedings of the 1999 IEEE International Conference on Robotics and Automation (ICRA)*, pp. 3007–3013. DOI: [10.1109/ROBOT.1999.774054](https://doi.org/10.1109/ROBOT.1999.774054)
3. **Mori, M., & Hirose, S. (2001).** "Development of active cord mechanism ACM-R3 with agile 3D mobility." *Proceedings 2001 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS)*. DOI: [10.1109/IROS.2001.977200](https://doi.org/10.1109/IROS.2001.977200)
4. **Mori, M., & Hirose, S. (2002 / 2006).** "Three-dimensional serpentine motion and lateral rolling by active cord mechanism ACM-R3." *IEEE/RSJ IROS 2002*, DOI: [10.1109/IRDS.2002.1041493](https://doi.org/10.1109/IRDS.2002.1041493); extended in *Journal of Robotics and Mechatronics* (2006), DOI: [10.20965/jrm.2006.p0521](https://doi.org/10.20965/jrm.2006.p0521).
5. **Yamada, H., Chigisaki, S., Mori, M., Takita, K., Ogami, K., & Hirose, S. (2005).** "Development of amphibious snake-like robot ACM-R5." *Proceedings of the 36th International Symposium on Robotics (ISR)*, Tokyo.
6. **Transeth, A. A., Leine, R. I., Glocker, C., & Pettersen, K. Y. (2008).** "3-D snake robot motion: Nonsmooth modeling, simulations, and experiments." *IEEE Transactions on Robotics*, 24(2), 361–376. DOI: [10.1109/TRO.2008.917003](https://doi.org/10.1109/TRO.2008.917003)
7. **Hu, D. L., Nirody, J., Scott, T., & Shelley, M. J. (2009).** "The mechanics of slithering locomotion." *Proceedings of the National Academy of Sciences (PNAS)*, 106(25), 10081–10085. DOI: [10.1073/pnas.0812533106](https://doi.org/10.1073/pnas.0812533106)
8. **Tesch, M., Lipkin, K., Brown, I., Hatton, R., Peck, A., Rembisz, J., & Choset, H. (2009).** "Parameterized and Scripted Gaits for Modular Snake Robots." *Advanced Robotics*, 23(9), 1131–1158. DOI: [10.1163/156855309X452566](https://doi.org/10.1163/156855309X452566)
9. **Marvi, H., & Hu, D. L. (2012).** "Friction enhancement in concertina locomotion of snakes." *Journal of the Royal Society Interface*, 9(76), 3067–3080. DOI: [10.1098/rsif.2012.0132](https://doi.org/10.1098/rsif.2012.0132)
10. **Liljebäck, P., Pettersen, K. Y., Stavdahl, Ø., & Gravdahl, J. T. (2013).** *Snake Robots: Modelling, Mechatronics, and Control*. Springer London. DOI: [10.1007/978-1-4471-2996-7](https://doi.org/10.1007/978-1-4471-2996-7)
11. **Marvi, H., Gong, C., Gravish, N., Astley, H., Travers, M., Hatton, R. L., Mendelson, J. R., Choset, H., Hu, D. L., & Goldman, D. I. (2014).** "Sidewinding with minimal slip: Snake and robot ascent of sandy slopes." *Science*, 346(6206), 224–229. DOI: [10.1126/science.1255718](https://doi.org/10.1126/science.1255718)
12. **Chang, A. H., Serrano, M. M., & Vela, P. A. (2016).** "Shape-Centric Modeling of Traveling Wave Rectilinear Locomotion for Snake-Like Robots." *2016 IEEE 55th Conference on Decision and Control (CDC)*. DOI: [10.1109/CDC.2016.7799433](https://doi.org/10.1109/CDC.2016.7799433)
13. **Gong, C., Travers, M. J., Astley, H. C., Li, L., Mendelson, J. R., Goldman, D. I., & Choset, H. (2016).** "Kinematic gait synthesis for snake robots." *The International Journal of Robotics Research (IJRR)*, 35(1–3), 100–113.
14. **Rafsanjani, A., Zhang, Y., Liu, B., Rubinstein, S. M., & Bertoldi, K. (2018).** "Kirigami skins make a simple soft actuator crawl." *Science Robotics*, 3(15), eaar7555. DOI: [10.1126/scirobotics.aar7555](https://doi.org/10.1126/scirobotics.aar7555)
15. **Waveshare ST3215 Serial Bus Servo Specifications.** Official Waveshare Wiki: [https://docs.waveshare.com/ST3215_Servo](https://docs.waveshare.com/ST3215_Servo) (30 kg·cm / 2.94 Nm stall torque at 12 V, 4096-step / 0.088° magnetic encoder, 6–12.6 V operating range, 45 RPM no-load at 12 V, 2.7 A stall current).
