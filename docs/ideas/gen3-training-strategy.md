# SurGe-090 Gen 3 — Headless Gait Training Strategy (Raspberry Pi)

This document adapts the closed-loop simulation, domain randomization, curriculum loop, and benchmark promotion gate from `c:\4. line following robot` (`scripts/continuous_train.py`, `sim/multipath_sim.py`) to the 12-DOF alternating-axis snake robot in `C:\1. SurGe 090 Smart snake robot\generations\gen3-experimental-3d`.

---

## 1. Architecture & Why Parameter Search (CEM) First

| Aspect | Line Follower (`c:\4. line following robot`) | Snake Robot (`SurGe-090` Gen 3) |
| :--- | :--- | :--- |
| **Control Location** | Onboard ESP32 (`TinyMLP` exported to `ModelWeights.h`) | Python host (`gait.py` → `targets_at()`), streamed over ESP-NOW |
| **Action Space** | 1 scalar `speed_scale` on top of PID | Parametric gait (`yaw`, `pitch`, `bias`, `frequency`, `lag`, `offset`, `ramp`, per-joint `overrides`) |
| **Simulator** | Custom 2D kinematic + slip sim (`multipath_sim.py`) | Headless PyBullet (`simulation.py` → `SimulationInterface(headless=True)`) |
| **Optimizer** | Supervised `TinyMLP` + PID gain search | Pure-`numpy` **Cross-Entropy Method (CEM)** over gait parameters |
| **Safety Gate** | Clamp wheel speeds & CTE penalties | `gait.validate_gait()` (±90° cap, `796–3300` counts, `calc_peak_speed <= speed`) |
| **Promotion Gate** | `UPGRADED` / `KEPT BEST` on `bench_mean_cte_mm` | `UPGRADED` / `KEPT BEST` on fixed multi-friction held-out benchmark |

### Why CEM in Pure `numpy` on Raspberry Pi
1. **Zero heavy ML dependencies:** No PyTorch/CUDA needed on ARM64 Raspberry Pi.
2. **Host-computed motion:** `gait.py` already computes joint targets on the host, so promoted parameters export directly to JSON / dashboard presets without C++ firmware recompilation.
3. **Guaranteed safety bounds:** Every candidate is validated by `gait.validate_gait()` before simulation and before hardware replay.

---

## 2. Target File Layout

All additions live under `generations/gen3-experimental-3d/`:

```text
generations/gen3-experimental-3d/
├── gait.py                         # Existing: targets_at(), validate_gait(), calc_peak_speed()
├── simulation.py                   # Existing: SimulationInterface (add fast reset() for training)
├── joint_map.json                  # Existing: 12-joint calibrated map
├── training/
│   ├── __init__.py
│   ├── domain_rand.py              # Randomizes mass, friction, servo delay, deadband, torque
│   ├── gait_evaluator.py           # Headless PyBullet rollout + reward & safety scoring
│   ├── train_gait.py               # Continuous CEM + curriculum loop + benchmark promotion gate
│   └── best_gaits.json             # Saved best parameters & benchmark history per curriculum
└── tests/
    └── test_training.py            # Offline unit tests for safety validation & 1-episode rollout
```

---

## 3. Implementation Phases

### Phase 1: Fast Headless Episode Reset (`simulation.py`)
`SimulationInterface.connect()` currently writes a temporary `snake.urdf` to disk and creates a new `BulletClient` on every call. Reusing one client per worker process avoids SD-card wear and startup overhead on Raspberry Pi.

Add `reset(self, lateral_friction=0.8, anisotropic_x=0.1, delay=None, deadband=None, torque=None, mass_scale=1.0)` to `SimulationInterface`:
1. Clear `self.pending` and reset `self.time = 0.0`.
2. Reset base pose/velocity:
   - `self.p.resetBasePositionAndOrientation(self.body, [0, 0, 0.06], [0, 0, 0, 1])`
   - `self.p.resetBaseVelocity(self.body, [0, 0, 0], [0, 0, 0])`
3. Reset all `NUM_JOINTS` joints:
   - `self.p.resetJointState(self.body, i, targetValue=0.0, targetVelocity=0.0)`
   - `self.p.setJointMotorControl2(self.body, i, self.p.VELOCITY_CONTROL, force=0)`
4. Apply episode dynamics (`lateralFriction`, `anisotropicFriction=[anisotropic_x, 1, 1]`, optional mass scaling) and update `self.delay`, `self.deadband`, `self.torque`.

### Phase 2: Domain Randomization (`training/domain_rand.py`)
`simulation.py` notes that link mass, inertia, and anisotropic contact are illustrative. Randomize them per training episode so promoted gaits don't overfit to one ideal friction value:
- **Lateral friction:** `Uniform(0.45, 1.15)`
- **Anisotropic X friction:** `Uniform(0.05, 0.25)`
- **Servo delay (`SERVO_DELAY`):** `Uniform(0.06, 0.16)` s (nominal `0.10` s)
- **Servo deadband (`SERVO_DEADBAND`):** `Uniform(1, 6)` counts (nominal `3`)
- **Torque / battery sag (`SERVO_TORQUE`):** `Uniform(0.75, 1.05) * SERVO_TORQUE`
- **Mass scale:** `Uniform(0.85, 1.15)`

### Phase 3: Rollout & Reward Function (`training/gait_evaluator.py`)
For a candidate `(yaw, pitch, bias, frequency, lag, offset)` (and optional `overrides`):
1. **Safety Pre-Check:** Call `gait.validate_gait(config, ...)`. If it raises `ValueError`, immediately return `-1000.0` without stepping PyBullet.
2. **Episode Rollout:** Step at `dt = 0.05` s (20 Hz control loop) for `duration` (`8.0–12.0` s, `ramp = 2.0` s) via `targets_at()` → `sim.write_positions()` → `sim.step(dt)`.
3. **Reward Scoring:**
   - **Forward progress (`+`):** Net displacement projected onto initial heading `(x_end - x_start) * cos(yaw_0) + (y_end - y_start) * sin(yaw_0)`.
   - **Drift / Heading (`-`):**
     - Straight gaits: penalize lateral drift `|Δy_body|` and final heading error `|head_pose()["yaw"]|`.
     - Turning gaits: reward matching target `Δyaw` without stalling.
   - **Rollover penalty (`-`):** Penalize excessive body roll (from `head_pose()["quaternion"]`) to prevent the simulator from exploiting side-flips.
   - **Speed margin (`-`):** Small penalty proportional to `calc_peak_speed(...) / config["speed"]` to prefer smoother, lower-wear gaits when displacement is equal.

### Phase 4: Curricula, CEM Loop & Promotion Gate (`training/train_gait.py`)
Mirror `scripts/continuous_train.py` CLI flags (`--hours`, `--rounds`, `--pause`, `--workers`, `--stage`):

1. **Curricula:**
   - `caterpillar_pitch`: `yaw = 0`, optimize `(pitch, frequency, lag)`
   - `lateral_undulation`: `pitch = 0`, optimize `(yaw, frequency, lag)`
   - `serpenoid_3d`: optimize `(yaw, pitch, frequency, lag, offset)`
   - `turning_yaw`: optimize `(yaw, pitch, bias, frequency, lag)` for target turn rate
   - `taper_overrides`: optimize head-to-tail `gain` gradient via `validate_overrides()`
2. **CEM Update per Round:**
   - Sample `N = 24` candidates from `Normal(mean, std)` clamped to safe bounds.
   - Evaluate in parallel with `ProcessPoolExecutor(max_workers=3)` (leaves 1 core free on a 4-core Pi).
   - Select top `K = 6` elites and update `mean` and `std`.
3. **Benchmark Promotion Gate (`UPGRADED` vs `KEPT BEST`):**
   - Evaluate the round's `mean` candidate on a **fixed deterministic benchmark** (e.g., 5 fixed seeds spanning low/nominal/high friction and latency).
   - Only update `training/best_gaits.json` (and optionally export a `"Trained: <stage>"` preset for `web_app.py`) if `new_bench_score > best_bench_score` and `validate_gait()` passes.

---

## 4. Raspberry Pi Setup & Execution

### Install Lightweight Dependencies on Pi
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pybullet numpy pyserial requests
```
*(If no prebuilt ARM64 wheel is cached for `pybullet`, install `build-essential python3-dev` first so `pip` can compile it.)*

### Run Continuous Training in `tmux`
```bash
cd generations/gen3-experimental-3d
nice -n 10 python3 -m training.train_gait --hours 4 --workers 3
```

### Commission Back on Laptop
1. Copy `training/best_gaits.json` back to the Windows laptop.
2. Replay the promoted parameters in the 3D GUI (`SimulationInterface(..., headless=False)`) to inspect body clearance and contact behavior before running on the physical 12-motor robot.

---

## 5. Verification Checklist
- [ ] **Safety gate test (`tests/test_training.py`):** Confirm out-of-bounds gaits are rejected by `validate_gait()` before PyBullet runs.
- [ ] **Reset test (`tests/test_training.py`):** Confirm `SimulationInterface.reset()` restores `[0, 0, 0.06]` base pose and zero joint velocities.
- [ ] **Smoke run:** `python3 -m training.train_gait --rounds 1 --pop 4 --duration 2.0 --workers 2` completes and writes `training/best_gaits.json`.
- [ ] **GUI replay:** Visually verify promoted presets in 3D GUI before physical hardware trials.
