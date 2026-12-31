# Gen 3 ML Gait Training Advancement: Primary-Source Research & Architecture Roadmap

**Target System:** SurGe-090 Gen 3 (12-DOF alternating-axis snake robot: 12× Waveshare ST3215 serial-bus servos at 1 Mbps, ESP-NOW 20 Hz host control loop, zero 2048, bounds 796–3300, speed 2144, `tracking_error` 492, `tracking_timeout` 0.5).  
**Current Baseline:** Open-loop pure-NumPy diagonal Cross-Entropy Method (`train_gait.py`) over 9 scalar curricula (2–5D) evaluated via single-core headless PyBullet `ProcessPoolExecutor` rollouts (`gait_evaluator.py`, `dt = 0.05` s) across 8 domain-randomized regimes (`domain_rand.py`).

---

## 1. Diagnosis of Current Baseline Bottlenecks

| Component | Current Implementation | Limitation |
| :--- | :--- | :--- |
| **Control Architecture** | Open-loop `targets_at(t, ...)` serpenoid equation | Cannot react to slip, slope transitions, obstacle contact, or battery voltage sag. |
| **Optimizer** | Diagonal-covariance NumPy CEM (`CURRICULA`) | Diagonal variance ignores strong parameter couplings (e.g., `frequency × lag`, `yaw × pitch × offset`) and stalls in $\ge 5\text{D}$ spaces. |
| **Simulator** | PyBullet CPU via `ProcessPoolExecutor` | ~100–500 steps/s per core; evaluating populations with 8-regime domain randomization takes minutes per generation, blocking high-sample RL/QD. |
| **Sim-to-Real** | Hand-tuned uniform `EpisodeDynamics` (`delay`, `deadband`, `torque`) | Ignores real ST3215 closed-loop servo dynamics (backlash, thermal/voltage sag, bus latency jitter) observable in `runs/*.csv`. |
| **Reward Shaping** | Terminal displacement + `max_roll` + static `speed_ratio` | No mechanical/electrical Cost of Transport (CoT), no per-step velocity tracking, and no multi-regime behavioral archive. |

---

## 2. Pillar 1: Closed-Loop CPG + Residual RL & Sensory Feedback

### Primary-Source Evidence
1. **CPG-RL (Bellegarda & Ijspeert, *IEEE RA-L* / IROS 2022, [arXiv:2211.00458](https://arxiv.org/abs/2211.00458)):** Instead of predicting raw joint angles, a Deep RL policy outputs **intrinsic oscillator modulations** (amplitude, frequency, phase offsets) to a Central Pattern Generator (CPG). This guarantees smooth, bounded trajectories, shrinks the action space, and enabled zero-shot sim-to-real transfer on a Unitree A1 under a 115% payload disturbance with minimal sensory feedback.
2. **CPG-Regulated RL for Snake Robots (X. Liu, C. D. Onal, & J. Fu, *IEEE T-RO* / 2022, [arXiv:2207.04899](https://arxiv.org/abs/2207.04899)):** Combines a Matsuoka-oscillator CPG with an RL module that modulates steering and speed to handle unmodeled ground friction and stochastic dynamics.
3. **Constrained-Residual Gait Generator (Liu et al., *IEEE Trans. Industrial Electronics*, 2024):** Uses a **residual RL layer** on top of a base serpentine gait generator to output bounded per-joint or per-segment corrections for closed-loop path following.
4. **Decentralized / Distributed CPG-RL (Sartoretti et al., *IEEE T-RO*):** Maps spatially distributed body segments onto decentralized policies so local joint/contact feedback modulates local curvature without centralized full-state fragility.
5. **Anisotropic Friction & Energy-Saving Snake RL (Y. Liu & A. B. Farimani, 2021, [arXiv:2103.04511](https://arxiv.org/abs/2103.04511)):** Demonstrates in PyBullet/MuJoCo that modeling directional friction (e.g., `[1.0, 0.01, 0.01]`) with PPO/TRPO discovers gaits with up to **38% lower energy consumption** and higher forward speed than fixed serpenoid equations.

### Gen 3 Architecture Mapping (20 Hz ESP-NOW Constraint)
- **Keep ESP32 firmware thin (no PyTorch on MCU):** Run policy inference on the **host PC / Raspberry Pi** in Python or **ONNX Runtime** (<1 ms per 20 Hz tick, well inside the 50 ms budget) and stream the resulting 12 target positions over ESP-NOW.
- **Residual CPG formulation:**
  $$\theta_i(t) = \text{clip}\Big(\theta_i^{\text{CPG}}(t;\, \mathbf{u}_{\text{mod}}) + \Delta\theta_i^{\text{RL}}(\mathbf{o}_t),\; 796,\; 3300\Big)$$
  where $\mathbf{u}_{\text{mod}}$ are slow CPG modulations (amplitude, frequency, steering bias) and $\Delta\theta_i^{\text{RL}} \in [-\delta_{\max}, \delta_{\max}]$ are bounded residual offsets from a compact MLP (`64×64`) observing:
  - Normalized joint position error $(q_i^{\text{cmd}} - q_i^{\text{meas}})$ and load/current proxy from ST3215 telemetry (12×2 = 24D)
  - Head IMU roll/pitch/yaw rates (if available) + target velocity/heading command $(v_x^*, \dot{\psi}^*)$ + CPG phase $(\sin\phi, \cos\phi)$.
- **Safety invariant:** Existing `validate_gait()` and `calc_peak_speed()` speed-ratio caps remain enforced as a hard post-filter before ESP-NOW transmission.

---

## 3. Pillar 2: Sim-to-Real & System Identification for Serial-Bus Servos

### Primary-Source Evidence
1. **Actuator Network (Hwangbo et al., *Science Robotics* 2019, [arXiv:1901.08652](https://arxiv.org/abs/1901.08652)):** Idealized PD/position models miss backlash, gear friction, and command latency. Hwangbo et al. trained a small MLP ("Actuator Net") via supervised learning on real robot logs—mapping a short history of position errors and joint velocities to actual realized torque—and embedded it in simulation for zero-shot agile transfer.
2. **Rapid Motor Adaptation — RMA (Kumar et al., *RSS* 2021, [arXiv:2107.04034](https://arxiv.org/abs/2107.04034)):** Splits control into (a) a **base policy** conditioned on an extrinsic latent vector $z_t$ (encoding friction, mass, torque scale, latency) and (b) an **adaptation module** (1D CNN / MLP) trained via supervised regression in sim to estimate $z_t$ from the last $H$ steps (e.g., 0.5–1.0 s) of state-action history. Adapts online in <0.5 s to ice, carpet, slopes, or battery sag without explicit system ID at runtime.
3. **Dynamics Randomization (Peng et al., *ICRA* 2018, [arXiv:1710.06537](https://arxiv.org/abs/1710.06537)):** Randomizing mass, friction, latency, and actuator gains during training forces policies to be robust—**provided** the randomization bounds bracket true hardware behavior rather than over-widening into overly conservative gaits.

### Actionable System ID Pipeline for ST3215 (`runs/*.csv`)
1. **Log-Driven Parameter Fit:** Replay step/chirp/serpenoid runs from `surge_control/data/runs/*.csv` (commanded tick, measured position, velocity, load, voltage, temperature) and fit:
   - Effective transport delay $\tau_d$ (cross-correlation between $q^{\text{cmd}}(t)$ and $q^{\text{meas}}(t+\tau)$),
   - Deadband & static friction torque,
   - Voltage-dependent stall torque derating $\tau_{\max}(V_{\text{bus}})$ (replacing the single scalar `torque` guess in `domain_rand.py`).
2. **ST3215 Actuator Net:** Train a lightweight PyTorch MLP (`[q_err(t..t-3), dq(t..t-3), V_bus] -> torque_or_next_q`) on logged hardware trajectories and plug it into the simulator step.
3. **RMA Adaptation for Gen 3:** Feed the last 10–15 ticks (0.5–0.75 s at 20 Hz) of `(q_cmd, q_meas, load)` into a 1D-Conv adaptation head so the policy infers surface `lateral_friction`, `anisotropic_x`, and `slope_deg` online.

---

## 4. Pillar 3: Optimizer & Simulator Upgrades

### A. Optimizers: Why Diagonal CEM Plateaus
- **Diagonal CEM (`train_gait.py`):** Updates each parameter's variance independently. Whenever two parameters are correlated (e.g., higher `frequency` requires smaller `yaw`/`pitch` to stay below `speed = 2144`, or `lag` interacts with `offset`), axis-aligned sampling wastes >80% of rollouts in invalid/suboptimal regions.
- **CMA-ES (Hansen, 2016, [arXiv:1604.00772](https://arxiv.org/abs/1604.00772)):** Adapts the **full covariance matrix** $C$ and evolution paths. Drop-in replacement for `train_gait.py` in 3–20D parameter spaces (`pycma` or `evosax.CMA_ES`) with dramatically faster convergence on correlated gait parameters.
- **OpenES (Salimans et al., 2017, [arXiv:1703.03864](https://arxiv.org/abs/1703.03864)) & Evosax (Lange, 2022, [arXiv:2212.04180](https://arxiv.org/abs/2212.04180)):** Scales black-box policy optimization to neural CPG-modulators (hundreds to thousands of weights) on GPU via `jax.vmap` using antithetic sampling and rank-normalized fitness.
- **PPO (Schulman et al., 2017, [arXiv:1707.06347](https://arxiv.org/abs/1707.06347)) & SAC (Haarnoja et al., 2018, [arXiv:1801.01290](https://arxiv.org/abs/1801.01290)):** Once moving to closed-loop policies $\pi(a_t \mid o_t)$, per-step credit assignment beats episode-level ES. **PPO** is the standard for massively parallel GPU rollouts (1,024–4,096 envs); **SAC** is preferred if training directly on slower CPU sims or fine-tuning from real hardware replay buffers due to off-policy sample efficiency.

### B. Simulators: Breaking the PyBullet CPU Bottleneck
| Simulator | Backend & Docs | Throughput vs PyBullet | Best Fit for Gen 3 |
| :--- | :--- | :--- | :--- |
| **PyBullet** (current) | Single-core C++ CPU + `ProcessPoolExecutor` | 1× baseline (~100–500 fps/core) | Keep as **reference verifier** & quick local sanity checks. |
| **MuJoCo MJX** | JAX/XLA GPU/TPU ([mujoco.readthedocs.io/en/stable/mjx.html](https://mujoco.readthedocs.io/en/stable/mjx.html)) | 100×–1,000× (`jax.vmap` over 2,048+ envs) | **Best match for `evosax` + CPG-RL + RMA**: native `condim=3`/`4` anisotropic ground friction, differentiable/JIT-compiled rollouts, single-file MJCF snake model. |
| **NVIDIA Isaac Lab** | PhysX GPU + PyTorch ([docs.nvidia.com/isaaclab](https://docs.nvidia.com/isaaclab)) | 1,000×+ (4,096+ envs, RSL-RL / SB3) | Best if scaling to **complex 3D terrain / obstacle-aided locomotion** with depth/RGB or tiled heightfields on NVIDIA RTX GPUs. |
| **Genesis** | Pythonic multi-physics GPU ([github.com/Genesis-Embodied-AI/genesis-world](https://github.com/Genesis-Embodied-AI/genesis-world)) | 1,000×+ (URDF/MJCF native) | Strong alternative for deformable/granular terrain (sand/grass) and pure-Python workflows. |

---

## 5. Pillar 4: Reward Shaping, Safety & Multi-Objective Curricula

1. **Cost of Transport (CoT) & Energy Efficiency:**
   Replace the static `0.15 * speed_ratio` penalty in `gait_evaluator.py` with per-step mechanical/electrical CoT:
   $$\text{CoT} = \frac{\sum_t \sum_{i=1}^{12} |\tau_i(t)\,\dot{q}_i(t)|\,\Delta t}{m\,g\,\|\Delta \mathbf{p}_{xy}\|}, \qquad r_{\text{energy}}(t) = -w_\tau \sum_i \tau_i^2 - w_{\dot{\tau}} \sum_i (\Delta \tau_i)^2$$
   Adding torque-rate ($\Delta \tau$) smoothness prevents high-frequency chattering that overheats ST3215 servos.
2. **Velocity-Tracking & Turning Coupling:**
   Instead of fixed-horizon `forward_m - 0.35 * lateral_drift_m`, command target $(v_x^*, \dot{\psi}^*)$ and reward exponential tracking $\exp(-\|v_x - v_x^*\|^2 / \sigma_v^2) + \exp(-(\dot{\psi} - \dot{\psi}^*)^2 / \sigma_\psi^2)$ so a **single** closed-loop policy smoothly blends forward undulation and yaw turning.
3. **Anti-Rollover & Joint-Limit Safety:**
   Keep `roll_penalty = max(0.0, |roll| - 0.45)` for non-rolling gaits, plus a soft margin penalty near ST3215 bounds `[796, 3300]` and `tracking_error = 492` so the policy never saturates hardware protection.
4. **Curriculum & Quality-Diversity (MAP-Elites):**
   - **Curriculum:** Train first on nominal flat friction + full torque, then exponentially ramp `domain_rand.py` ranges (`slope_deg`, `delay`, `torque` sag) and target speeds (following standard curriculum RL schedules for complex constraints).
   - **MAP-Elites (Mouret & Clune, 2015, [arXiv:1504.04909](https://arxiv.org/abs/1504.04909)):** Instead of one `best_gaits.json` entry per regime, illuminate a **2D/3D behavioral archive** indexed by `(forward_speed, turning_rate, CoT)` or `(anisotropic_x, slope_deg)` so the host controller can hot-swap optimal gaits for any terrain/battery state.

---

## 6. Phased Implementation Roadmap for SurGe-090 Gen 3

1. **Phase 1 — Drop-in Optimizer & SysID (1–2 days, zero architecture break):**
   - Swap diagonal CEM in `train_gait.py` for **CMA-ES** (`pycma` or `cmaes`) on the existing 9 `CURRICULA` + `taper_overrides`.
   - Write a `sysid_st3215.py` script fitting `delay`, `deadband`, and voltage-scaled `torque` from `surge_control/data/runs/*.csv` to calibrate `domain_rand.py`.
2. **Phase 2 — Vectorized Simulator & CoT Reward (3–5 days):**
   - Port the Gen 3 URDF/joint map (`joint_map.json`) to MJCF and run batched rollouts in **MuJoCo MJX** (or **Genesis**), keeping PyBullet as the cross-check oracle.
   - Add per-step torque/velocity CoT and smoothness terms to `gait_evaluator.py`, and generate a **MAP-Elites** gait library.
3. **Phase 3 — Closed-Loop CPG + Residual RL + RMA (1–2 weeks):**
   - Train a **CPG-RL** policy (PPO in MJX/Isaac Lab) outputting `(Δamp, Δfreq, Δbias)` + bounded 12-DOF residuals $\Delta\theta_i^{\text{RL}}$ conditioned on ST3215 `(q_err, load)` history (RMA adaptation module).
   - Export policy to **ONNX**; run inference at **20 Hz** on the host/Pi and stream 12 position ticks over ESP-NOW through the existing `validate_gait()` safety gate.

---

## 7. Primary-Source References

1. Bellegarda, G., & Ijspeert, A. (2022). *CPG-RL: Learning Central Pattern Generators for Quadruped Locomotion*. IEEE Robotics and Automation Letters (RA-L), 7(4), 12547–12554. [arXiv:2211.00458](https://arxiv.org/abs/2211.00458)
2. Liu, X., Onal, C. D., & Fu, J. (2022). *Reinforcement Learning of a CPG-Regulated Locomotion Controller for a Soft Snake Robot*. IEEE Transactions on Robotics. [arXiv:2207.04899](https://arxiv.org/abs/2207.04899) / [DOI:10.48550/arXiv.2207.04899](https://doi.org/10.48550/arXiv.2207.04899)
3. Liu, X., et al. (2024). *A Reinforcement Learning Path Following Strategy for Snake Robots Based on Transferable Constrained-Residual Gait Generator*. IEEE Transactions on Industrial Electronics.
4. Liu, Y., & Barati Farimani, A. (2021). *An Energy-Saving Snake Locomotion Gait Policy Obtained Using Deep Reinforcement Learning*. ASME Journal of Mechanisms and Robotics / [arXiv:2103.04511](https://arxiv.org/abs/2103.04511)
5. Sartoretti, G., et al. (2019). *Distributed Learning of Decentralized Control Policies for Articulated Mobile Robots*. IEEE Transactions on Robotics.
6. Hwangbo, J., Lee, J., Dosovitskiy, A., Bellicoso, D., Tsounis, V., Koltun, V., & Hutter, M. (2019). *Learning agile and dynamic motor skills for legged robots*. Science Robotics, 4(26). [arXiv:1901.08652](https://arxiv.org/abs/1901.08652)
7. Kumar, A., Fu, Z., Pathak, D., & Malik, J. (2021). *RMA: Rapid Motor Adaptation for Legged Robots*. Robotics: Science and Systems (RSS). [arXiv:2107.04034](https://arxiv.org/abs/2107.04034)
8. Peng, X. B., Andrychowicz, M., Zaremba, W., & Abbeel, P. (2018). *Sim-to-Real Transfer of Robotic Control with Dynamics Randomization*. IEEE ICRA. [arXiv:1710.06537](https://arxiv.org/abs/1710.06537)
9. Hansen, N. (2016). *The CMA Evolution Strategy: A Tutorial*. [arXiv:1604.00772](https://arxiv.org/abs/1604.00772)
10. Salimans, T., Ho, J., Chen, X., Sidor, S., & Sutskever, I. (2017). *Evolution Strategies as a Scalable Alternative to Reinforcement Learning*. [arXiv:1703.03864](https://arxiv.org/abs/1703.03864)
11. Lange, R. T. (2022). *evosax: JAX-based Evolution Strategies*. [arXiv:2212.04180](https://arxiv.org/abs/2212.04180)
12. Schulman, J., Wolski, F., Dhariwal, P., Radford, A., & Klimov, O. (2017). *Proximal Policy Optimization Algorithms*. [arXiv:1707.06347](https://arxiv.org/abs/1707.06347)
13. Haarnoja, T., Zhou, A., Abbeel, P., & Levine, S. (2018). *Soft Actor-Critic: Off-Policy Maximum Entropy Deep Reinforcement Learning with a Stochastic Actor*. ICML. [arXiv:1801.01290](https://arxiv.org/abs/1801.01290)
14. Mouret, J.-B., & Clune, J. (2015). *Illuminating search spaces by mapping elites*. [arXiv:1504.04909](https://arxiv.org/abs/1504.04909)
15. Google DeepMind. *MuJoCo MJX Official Documentation*: https://mujoco.readthedocs.io/en/stable/mjx.html
16. NVIDIA. *Isaac Lab Official Documentation*: https://docs.nvidia.com/isaaclab/
17. Genesis Embodied AI. *Genesis Physics Engine & Documentation*: https://github.com/Genesis-Embodied-AI/genesis-world & https://genesis-world.readthedocs.io/
