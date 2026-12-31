# Gen 3 Training, Dashboard ML Tab, and Inverse Kinematics (8 December 2026)

This record covers all work done in the 8 December 2026 session on `generations/gen3-experimental-3d/`: headless gait training across 9 motion families and 8 physical conditions, the ML Training and Progress tabs in the Gen 3 dashboard, preset syncing and input fixes, and 12-DOF inverse kinematics.

---

## 1. Headless CEM Gait Training Pipeline

### Starting point and inspection
`SURGE_090_TRAINING_STRATEGY.md` described a four-phase plan for optimizing open-loop gait parameters (`yaw`, `pitch`, `bias`, `frequency`, `lag`, `offset`, and per-joint `overrides`) in headless PyBullet using the Cross-Entropy Method (CEM) in pure `numpy`. Comparing the strategy against `gait.py`, `simulation.py`, and `joint_map.json` turned up a few details that needed to be handled carefully:

- `SimulationInterface.connect()` created a new `BulletClient` and wrote a temporary URDF on every call. Reusing one client per worker required a `reset()` method that restored `[0, 0, 0.06]` pose, zero joint velocities, and cached `_base_masses` so `mass_scale` would not compound across episodes.
- `gait.validate_gait()` and `targets_at()` take angles in radians (`GAIT_ANGLE_LIMIT_DEG = 90`, `frequency` in `-0.6..0.6` Hz, `peak_speed <= 2144` counts/s), while `gait_presets.py` and the dashboard store angles in degrees. Conversion had to happen at the boundary.
- Short 2-second test rollouts with a 1-second ramp barely completed half a wave cycle, which initially produced negative forward progress in `caterpillar_pitch` (`-0.026 m`) during the 1-round smoke test. Full 10-second rollouts (`ramp = 2.0 s`) gave the wave time to develop.

### Implementation
- `generations/gen3-experimental-3d/simulation.py`: Added `SimulationInterface.reset(lateral_friction=0.8, anisotropic_x=0.1, delay=None, deadband=None, torque=None, mass_scale=1.0, slope_deg=0.0, restitution=0.0)` and cached `_base_masses` at `connect()` time. Slope is applied by tilting the gravity vector (`-9.81 * sin(slope_rad), 0, -9.81 * cos(slope_rad)`).
- `generations/gen3-experimental-3d/training/domain_rand.py`: Added `EpisodeDynamics`, `sample_dynamics()` (friction `0.25–1.40`, anisotropy `0.03–0.45`, slopes `±8°`, restitution `0.0–0.25`, latency `0.04–0.20 s`, deadband `1–7` counts, torque `0.65–1.15×`, mass `0.80–1.30×`), and a fixed 8-regime held-out benchmark (`nominal`, `ice_slippery`, `rubber_high_grip`, `carpet_isotropic`, `uphill_6deg`, `downhill_6deg`, `battery_sag_latency`, `heavy_payload`).
- `generations/gen3-experimental-3d/training/gait_evaluator.py`: Enforces `gait.validate_gait()` before stepping PyBullet (returning `-1000.0` on invalid candidates), runs 20 Hz rollouts, and scores each curriculum according to its goal (forward progress for forward gaits, `-forward_m` for `reverse_undulation`, signed `lateral_m` for `sidewinding_left`/`right`, `|lateral_m|` without roll penalty for `lateral_rolling`, and `|Δyaw|` for `turning_yaw`).
- `generations/gen3-experimental-3d/training/train_gait.py`: Runs parallel CEM updates across 4 worker processes (`ProcessPoolExecutor`) and only promotes parameters into `training/best_gaits.json` when the round's mean beats the previous best on the 8-regime benchmark.
- `generations/gen3-experimental-3d/tests/test_training.py`: Added offline unit tests for safety rejection, `reset()` pose/velocity/non-compounding mass scaling, single-episode rollout, and a 1-round CEM smoke run.

### Training Results (8-Regime Benchmark, 10 s Rollouts, 6 Rounds)
| Motion Curriculum | Baseline Score | Trained Score | Displacement Change (10 s) | Promoted Parameters |
| :--- | ---: | ---: | :--- | :--- |
| `caterpillar_pitch` | `-0.452` | `-0.141` | Forward `0.475 m → 0.726 m` | `pitch=40.29°`, `freq=0.3258 Hz`, `lag=63.64°` |
| `lateral_undulation` | `0.676` | `0.953` | Forward `0.786 m → 1.124 m` | `yaw=38.55°`, `freq=0.3739 Hz`, `lag=58.08°` |
| `reverse_undulation` | `0.663` | `0.872` | Backward `-0.768 m → -0.995 m` | `yaw=37.40°`, `freq=-0.4136 Hz`, `lag=70.53°` |
| `sidewinding_right` | `0.299` | `0.451` | Right lateral `-0.765 m → -0.800 m` | `yaw=34.55°`, `pitch=12.69°`, `freq=0.2834 Hz`, `lag=56.17°` |
| `sidewinding_left` | `0.190` | `0.528` | Left lateral `0.692 m → 0.939 m` | `yaw=33.44°`, `pitch=8.95°`, `freq=0.3782 Hz`, `lag=72.82°` |
| `lateral_rolling` | `0.129` | `0.341` | Lateral roll `0.327 m → 0.550 m` | `yaw=19.63°`, `pitch=24.94°`, `freq=0.3550 Hz`, `lag=0°` |
| `serpenoid_3d` | `-0.625` | `-0.002` | Forward `0.094 m → 0.241 m` | `yaw=47.62°`, `pitch=15.58°`, `freq=0.4483 Hz`, `lag=102.98°`, `offset=61.00°` |
| `turning_yaw` | `0.230` | `1.784` | Sustained turn (`-0.091 m → -0.854 m`) | `yaw=27.95°`, `pitch=10.71°`, `bias=38.68°`, `freq=0.4168 Hz`, `lag=79.16°` |
| `taper_overrides` | `-1000.0` (rejected) | `0.027` | Forward `0.331 m` | `head_gain=0.7613` → `tail_gain=0.9471` |

---

## 2. ML Training Tab, Neural Network Animator, and Progress Page

### Adding the ML Training workspace
- `backend/web_dashboard/web_app.py`: Added `GET /api/gen3/ml/gaits` returning `training/best_gaits.json`, `hardcoded_presets`, and `archived_originals`.
- `backend/web_dashboard/templates/pages/gen3.html` and `static/gen3.css`: Added the `ML Training` tab (`#tab-ml-training` / `#panel-ml-training`) with a `4 → 6 → 6 → 4` MLP canvas (`#ml-nn-canvas`), an MSE loss curve (`#ml-loss-canvas`), a 5-node inline SVG pipeline schematic, a "What Changed" summary table, and curriculum cards with **Load into Simulation** buttons.
- `backend/web_dashboard/static/pages/gen3-ml-training.js`: Implemented the live MLP visualizer (Xavier init, `tanh` hidden layers, forward-pass and backprop signal pulses, weight sign/magnitude edges).

### Problems found and fixed in the UI
1. **MSE spiked on curriculum switch and reset on reload:**
   The initial version initialized fresh random weights on every page load, trained on one curriculum at a time, and added random input jitter on every step. Switching from `lateral_undulation` to `caterpillar_pitch` forced the network to overwrite its weights, making MSE jump up.
   - **Fix:** Switched `trainStep()` to multi-task across all 9 curricula simultaneously without random jitter, saved weights/epoch/loss history in `localStorage` (`surge_gen3_ml_nn_v1`), and added an automatic `Converged ✓` pause when MSE drops below `0.0005`.
2. **`Load into Simulation` did not update the 3D simulation engine:**
   Clicking **Load into Simulation** on the ML Training cards only wrote to DOM `<input>` elements, which left `activeParams` inside `gen3-sim.js` unchanged, and `#sim-param-freq` had `min="0.05"` which clamped negative frequencies (`reverse_undulation` at `-0.41 Hz`).
   - **Fix:** Updated `applyGaitToSimulation()` in `gen3-ml-training.js` to call `window.SurgeSimulation.loadDraft(...)` directly and widened `#sim-param-freq` `min` to `-0.6` in `gen3.html`.

---

## 3. Input Step Limits, Preset Syncing, and Progress Archive

### Blocked input on `Phase Lag` (for example `78`)
In `gen3.html`, Hardware Gait Tuning inputs (`#lag`, `#offset`, `#yaw`, `#pitch`, `#bias`, `#frequency`, `#speed`, `#ramp`, `#duration`) and Simulation sliders (`#sim-param-*`) used coarse HTML `step` attributes (`step="5"` on lag/offset). The browser rejected `78` with a step-validation error even though `gait.py` accepts any finite float within `min`/`max` and the ST3215 servos accept integer encoder counts.
- **Fix:** Changed `step` to `"any"` on all gait inputs and simulation sliders in `gen3.html`, keeping all `min`/`max` limits intact.

### Preset mismatch across Simulation, Hardware, and Runs & Presets
Simulation (`#sim-3d-preset` in `gen3-sim.js`) used a separate hardcoded list from Hardware (`#operate-preset`) and Runs (`#presets-list`), and required clicking a separate **Load preset** button after picking a simulation preset.
- **Fixes:**
  - Added `window.SurgeSimulation.syncPresets(presets)` in `gen3-sim.js` and wired **Sync presets** buttons on all three tabs (`#btn-sync-sim-presets`, `#btn-sync-hardware-presets`, `#btn-sync-runs-presets`).
  - Removed `#btn-load-3d-preset` from `gen3.html` and wired `#sim-3d-preset` `change` in `gen3-sim.js` to load parameters directly into Simulation Gait & Physics.
  - Replaced the original presets in `gait_presets.py` (`DEFAULT_PRESETS`) and `gen3-sim.js` (`PRESETS`) with the trained parameters, deleted duplicate `Trained: ...` entries from active dropdowns, and saved the replaced originals in `ARCHIVED_ORIGINAL_PRESETS` displayed on the new **Progress** tab (`#tab-progress` / `#panel-progress`) with **Load Original** and **Load Trained** comparison buttons.

---

## 4. 12-DOF Head Inverse Kinematics (Simulation and Hardware)

Gen 3 previously used only open-loop sine waves (`gait.py`) and heading/neck bias steering (`steering.py`), with no 3D position inverse kinematics solver.

### Implementation
- `generations/gen3-experimental-3d/ik.py`: Added `forward_kinematics()` and `solve_ik()` using Damped Least Squares (`damping=0.06`, `tol_m=0.005`) over the `gen3-cad.json` link offsets and `joint_map.json` alternating axes/bounds, with `anchor_tail_joints` support and `gait.validate_pose()` validation.
- `backend/web_dashboard/web_app.py`: Added `POST /api/gen3/ik/solve` (in `public_actions` so solving math does not require hardware motion).
- `generations/gen3-experimental-3d/tests/test_ik.py`: Added tests for neutral FK length, convergence on `[0.52, 0.10, 0.14]` with 4 anchored tail joints, joint-limit clamping, and endpoint validation.

### Issues caught and fixed during IK setup
1. **Unreachable default target:** The first test used `[0.65, 0.12, 0.18]` with `anchor_tail_joints=4`. Because the 12-segment CAD chain is `~0.68 m` long (`0.0584 m` per segment), anchoring 4 tail joints left `~0.45 m` of reach, putting `[0.65, 0.12, 0.18]` (`0.47 m` from link 8) outside the workspace (`error_m = 0.045 m`). Adding a small `0.02 rad` non-singular seed for active joints and setting the default target to `[0.52, 0.10, 0.14]` resolved convergence (`error_m < 0.005 m`).
2. **`Gen3API is not defined` in `gen3-ik.js`:** Clicking **Run in Sim** failed because `gen3-api.js` exports `api(path, body, method)`, not `Gen3API`. Fixed `runIKInSimulation()` in `gen3-ik.js` to call `api('start', ...)`.
3. **Hardware Per-Joint Control wiring:** Added `#hw-ik-controls` and `#btn-hw-solve-ik` inside the Hardware **Per-Joint Control** card (`gen3.html` + `gen3-ik.js`) so solving IK populates `#joint-control-body` pose sliders without commanding hardware until the operator clicks **Move to Pose**.

---

## 5. Verification Summary

- `node generations/gen3-experimental-3d/tests/test_asset_bundles.cjs` — passed after final edits.
- `node generations/gen3-experimental-3d/tests/test_gen3_simulation_frontend.cjs` — 8/8 checks passed.
- `node generations/gen3-experimental-3d/tests/test_preset_selection.cjs` — 8 checks passed.
- `node generations/gen3-experimental-3d/tests/test_preset_save.cjs` — passed.
- `conda run --no-capture-output -n surge python -B -m unittest generations/gen3-experimental-3d/tests/test_ik.py generations/gen3-experimental-3d/tests/test_web.py` — 24 tests passed in 3.308s after the final edit; `test_training.py` passed earlier in the 28-test combined run (`6.405s`).
- Not run in this session: live browser click-through of **Run in Sim** / **Move to Pose** against a running `web_app.py` server, 3D GUI (`headless=False`) replay, and physical hardware trials.
