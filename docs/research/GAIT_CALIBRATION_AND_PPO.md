# Gait calibration first, PPO second: what the research says

Researched 30 December 2026. No code, training or hardware was run.

The plan being checked:

1. **Stage 1, calibration.** Tune each named gait to this body in MuJoCo. No goal point.
2. **Stage 2, brain.** PPO uses those presets to reach a point past obstacles and terrain.

How much of each source was read:

- **[read]** the text, or the parts quoted here
- **[abstract]** abstract or listing page only
- **[search]** only a search-result summary; check before relying on it

"Inference" means it is my reasoning, not a published result.

## Short answer

- The two-stage idea has good support. Tuned gaits or a pattern generator underneath, with
  RL on top, appears in legged and snake work. I found no paper that does exactly this plan
  on a wheelless snake with obstacles.
- The repository already has much of both stages. The main gap is that the goal policy does
  not use the trained gaits (see "What the repository has now").
- Without wheels or scales, flat lateral undulation (serpentine) is expected to be weak.
  Calibration should be allowed to find that out.

## 1. Tuning gaits to a body

### The gait equation

[Tesch et al. 2009](https://www.cs.cmu.edu/~mtesch/publications/Advanced_Robotics_2009.pdf) [read]
drive an alternating pitch/yaw snake with one equation:

`angle(n, t) = offset + amplitude * sin(...)`, with separate offset and amplitude for the
vertical and lateral joints, a phase shift between the two, a spatial frequency and a time
frequency.

- Linear progression, lateral undulation, sidewinding and rolling come from different values
  of these same parameters. Offsets are used for steering.
- They showed lateral undulation on their robots only while swimming.
- Some tasks (stairs, gaps) needed hand-scripted motions. The parameter gaits could not do them.

Turning in sidewinding
([Astley et al. 2015](https://crablab.gatech.edu/pages/publications/pdf/PNAS-2015-Astley-6200-5.pdf)) [read]:
change the horizontal wave's amplitude along the body for a gentle turn, or shift the
vertical wave by half a cycle to reverse. A different ratio of vertical to horizontal spatial
frequency gave turning almost in place. Shown on a 16-joint robot.

### How the parameters have been searched

| Work | Method and objective | Note |
|---|---|---|
| [Tesch et al. 2011](https://ri.cmu.edu/?p=7379) [search] | Bayesian-style search (expected improvement) over open-loop gait parameters on snake robots | [Bing et al.](https://arxiv.org/pdf/1904.07788) [read] report it gave faster, sturdier motion |
| [Tesch et al. 2013](https://www.ri.cmu.edu/publications/expensive-multiobjective-optimization-for-robotics) [search] | Multi-objective: sidewinding speed and head stability | |
| [Bing et al. 2019](https://arxiv.org/pdf/1904.07788) [read] | Grid of 6,480 parameter sets, then Bayesian optimisation. Objective: least power at a given speed | MuJoCo, snake with passive wheels |
| [Liu et al.](https://arxiv.org/pdf/2207.04899) [read] | Genetic programming to set pattern-generator constants. Objective: speed, heading error, distance | Soft snake with wheels |

### Keeping many variants, not one best

[Cully et al. 2015](https://ar5iv.labs.arxiv.org/html/1407.3501) [read, first half] used MAP-Elites
on a six-legged robot: 36 gait parameters, objective walking speed, about 40 million simulated
tries giving about 13,000 different gaits. After damage, the robot found a working gait from
that map in a median of 8 physical trials or fewer. It is not a snake result, and the cost of
a map that large is far above what 6 to 10 snake parameters should need (inference).

## 2. RL on top of gaits

### Three designs and their evidence

**A. PPO sets the parameters of a wave or pattern generator (continuous).**

- [CPG-RL](https://arxiv.org/pdf/2211.00458) [read]: policy sets oscillator amplitude and
  frequency at 100 Hz. More natural motion and better transfer than direct joint control,
  including under heavy added load. Quadruped, not a snake.
- [Liu et al.](https://arxiv.org/pdf/2207.04899) [read]: real soft snake reaching goals.

  | Controller | Success sim → real | Speed sim → real (m/s) |
  |---|---|---|
  | Plain PPO | 0.95 → 0.50 | 0.14 → 0.027 |
  | PPO + pattern generator | 0.99 → 0.82 | 0.137 → 0.063 |
  | Same, with an amplitude floor | 0.98 → 0.90 | 0.135 → 0.121 |

- [COBRA hierarchical RL](https://arxiv.org/html/2312.03223v1) [read]: snake, policy sets 7
  pattern-generator values at 0.5 Hz, generator runs at 50 Hz. Simulation only.
- [PMTG](https://arxiv.org/abs/1910.02812) [abstract]: a small policy modulates a gait
  generator; learned with little data and transferred to a real quadruped.

**B. A learned layer chooses or blends ready skills.**

- [MELA](https://arxiv.org/pdf/2012.05810) [read]: first train separate expert skills, then a
  gating network blends their network weights every step. Smooth transitions on a real
  quadruped. The authors say picking one expert at a time cannot create new in-between skills.
  Note that the experts were trained further in the second stage.
- [Yang et al.](https://arxiv.org/pdf/2104.04644) [read]: a high-level policy sets gait timing
  at 20 Hz over a fixed controller. Gait changes came out naturally. Quadruped.

**C. Keep the gait and add a small learned correction (residual).**

- [Johannink et al.](https://arxiv.org/abs/1812.03201) [abstract]: final command = hand-made
  controller + learned correction. Shown on a robot arm, not locomotion.
- I found no paper on residual RL over a snake gait controller for obstacles.

**Against using gaits at all.**
[Tsuruhara et al. 2026](https://arxiv.org/pdf/2612.40509) [read] is very close to this robot:
16 servos, alternating pitch/yaw, 70 mm body, head IMU and joint feedback only. The policy
outputs joint offsets. A 3D pedal-wave gait is used only as a style example during training.

- One policy, no gait switching, 79.3% success on three unseen terrain types, far above the
  open-loop gaits.
- Without the gait example it scored higher on the hardest simulated terrains, but moved in a
  jittery way and failed a real 100 mm step that the gait-guided policy climbed.
- The authors say one reference gait can hold the policy back, and leave multiple gaits and
  transitions as future work.

### Making switches smooth

| Method | Source |
|---|---|
| Policy changes slow setpoints; the oscillator integrates them, so joints never jump | [CPG-RL](https://arxiv.org/pdf/2211.00458) [read], [Liu et al.](https://arxiv.org/pdf/2207.04899) [read] |
| Penalty on change between one action and the next | [COBRA](https://arxiv.org/html/2312.03223v1) [read] |
| Fast values every step, slow values held until a learned "change now" signal | [Liu et al.](https://arxiv.org/pdf/2207.04899) [read] |
| Pattern generator for smooth rolling and sidewinding transitions; direct switching jerks | [Bing et al.](https://mediatum.ub.tum.de/doc/1380306/document.pdf) [search] |

I found **no primary source that measures a minimum dwell time** between snake gaits.

## 3. Obstacles and terrain with little sensing

- **Teacher, then student.** [Lee et al. 2020](https://arxiv.org/pdf/2010.11251) [read]: a
  teacher sees hidden simulator facts; a student learns to copy it from a history of body
  sensors only. Also uses a gait generator under the policy (PMTG) and terrain that gets
  harder as the policy improves. Quadruped, worked outdoors with no retraining.
- **Critic sees more than the policy.**
  [Pinto et al.](https://arxiv.org/abs/1710.06542) [abstract]; used for the snake in
  [Tsuruhara et al.](https://arxiv.org/pdf/2612.40509) [read], where the critic gets terrain
  heights and true body velocity.
- **Memory.** [RMA](https://arxiv.org/abs/2107.04034) [abstract] adds an adaptation module
  for unseen conditions; [Miki et al.](https://arxiv.org/abs/2201.08117) [abstract] uses a
  recurrent network to combine depth and body sensing.
- **Goal curriculum.** [Liu et al.](https://arxiv.org/pdf/2207.04899) [read]: 12 levels, goals
  get wider-angled and the accept radius shrinks. A dense reward reached level 12; a
  reach-only reward stalled at level 8.
- **Blind policies react only after contact.**
  [Tsuruhara et al.](https://arxiv.org/pdf/2612.40509) [read] name this as their limit.
- **Range sensing.** [Sinha et al. 2025](https://arxiv.org/pdf/2511.12148) [read, partly] steer
  a planar snake around obstacles with 2D lidar and an evolved (not PPO) network, in PyBullet.

## 4. Sim to real

- **Friction is the big one.** [Hu et al. 2009](https://math.nyu.edu/~shelley/papers/HNSS2009.pdf)
  [read]: real snakes on cloth have friction 0.11 forward, 0.19 sideways, 0.14 backward. On a
  smooth surface the snake could not move forward by lateral undulation.
- MuJoCo can give the two sliding directions different friction
  ([docs](https://mujoco.readthedocs.io/en/stable/computation/index.html)) [read]. Which way
  those directions point on a contact must be tested before use (inference).
- **Servo delay.** [Tan et al. 2018](https://arxiv.org/abs/1804.10332) [abstract] narrowed the
  gap with a measured actuator model, simulated latency and randomisation.
- **Fit the simulator to the robot.** [COBRA](https://arxiv.org/pdf/2406.13700) [read, partly]
  fits friction and actuator values from motion-capture runs of sidewinding. The tuned model
  was closer, and error grew with faster gaits.
- **Do tuned gaits transfer?** Pattern-based controllers transferred better than plain PPO in
  Liu's table above. Transfer is not guaranteed: the amplitude floor was needed because real
  friction was higher than simulated. [Bing et al.](https://mediatum.ub.tum.de/doc/1686666/1686666.pdf)
  [search] also report sim-to-real slithering on a snake robot.

## 5. Code worth reusing

| Repo | Licence | Use |
|---|---|---|
| [biorobotics/snakelib_gait](https://github.com/biorobotics/snakelib_gait) | none shown on the page | read for ideas; do not copy |
| [singhshreevatsa/Snake-Robot](https://github.com/singhshreevatsa/Snake-Robot) | none shown | same; has gaits and a MuJoCo model for ST3215 servos |
| [CMA-ES/pycma](https://github.com/CMA-ES/pycma) | [BSD 3-Clause](https://raw.githubusercontent.com/CMA-ES/pycma/development/LICENSE) | optional; the repo already has its own CMA-ES |
| [icaros-usc/pyribs](https://github.com/icaros-usc/pyribs) | MIT | MAP-Elites style archives |
| [stable-baselines3](https://github.com/DLR-RM/stable-baselines3) | MIT | already in use; recurrent PPO is in SB3-Contrib (licence not checked) |
| [mujoco_playground](https://github.com/google-deepmind/mujoco_playground) | Apache 2.0 | reference for faster training setups |

I saw no code release for the close snake paper (Tsuruhara et al.) in the parts read.

## What the repository has now

Read from the local files under `generations/gen3-experimental-3d/`; nothing was run.

- `training/train_gait.py`: CMA-ES or CEM search per gait in MuJoCo, judged on 12 fixed
  conditions. This is already most of Stage 1.
- `training/repertoire.py`: a MAP-Elites style store indexed by speed and turn rate.
- `training/goal_policy.py`: the policy sets 5 wave values (yaw, pitch, frequency, bias, lag)
  plus 12 joint corrections of up to 8 degrees, smoothed over 0.4 s.
  - The values are centred on fixed constants. I saw no use of `best_gaits.json` there.
  - Lag is limited to 40–110 degrees and the pitch/yaw phase shift is fixed, so the calibrated
    rolling gait (lag 0) cannot be expressed.
- `training/train_ppo_gpu.py` has a separate `make_selector_env` that mixes gaits from the
  repertoire and adds corrections. I did not check whether anything runs it.
- `training/domain_rand.py`: floor friction 0.20–0.95, the same in every direction; servo
  delay 0.08–0.20 s; torque, mass and slope also vary.

## What this suggests for this robot

All of this section is inference.

**Stage 1: calibrate**

1. Use one shared parameter list for every gait (Tesch's form): yaw and pitch amplitude, yaw
   and pitch offset, pitch/yaw phase shift, lag, frequency. A preset is then one row of
   numbers, and switching is moving from one row to another.
2. Tune each gait on its own job: speed in its intended direction (or turn rate), with
   penalties for drift, roll, energy, and demand beyond the servos. No goal point. Test on a
   range of friction, not one value.
3. Save with each preset what it does: forward speed, side speed, turn rate, energy, and which
   floors it failed on. Keep a few presets per gait (slow, fast, gentle turn, sharp turn).
4. Re-run when the body file changes. `model_id()` already detects that.
5. Do not force serpentine to work. If it barely moves on equal friction, record that.

**Stage 2: brain**

1. Action = which gait + bounded changes to its parameters + small joint correction. Centre the
   ranges on the chosen preset.
2. Blend the **parameters**, not the joint angles of two running gaits. Adding two waves in
   joint space can cancel them.
3. Keep one running phase. Never reset it on a switch. Limit how fast each parameter moves,
   penalise action changes, and hold a gait for at least about one wave cycle. The dwell time
   is a starting guess to be tested.
4. Some pairs may have no safe straight-line path (for example rolling to sidewinding, or a
   mirrored phase shift). Check each pair in simulation and go through a "straight" or slower
   shape where needed.
5. Give the policy a short history or a recurrent layer. Two distance sensors in the head see
   little, and the head moves with the gait.
6. Keep the extra facts for the critic only; consider teacher-then-student if the plain
   version stalls.
7. Raise difficulty in steps: flat goal reaching, then mixed friction, ramps, bumps,
   obstacles.
8. Compare against two baselines: fixed preset with a simple steering rule, and PPO with no
   presets. This shows whether the presets help.

**Before trusting either stage**

- Measure servo delay and the body's friction on the real floors, forward and sideways.
- Run each preset on the real robot and compare distance and turn with simulation. Do this
  before training Stage 2 on top of them.

## Not verified

- The CMU repository has no licence file visible to me; absence was not confirmed by listing
  the whole repository.
- The 2011 and 2013 Tesch optimisation papers were not read in full.
- The Bing gait-transition and sim-to-real papers could not be downloaded.
- Exact parameter values for sidewinding and rolling in Tesch 2009 did not extract cleanly;
  see also [the earlier preset note](snake-gait-presets.md).

## Open decisions

1. Which gaits are on the list? Is serpentine kept if it barely moves without scales?
2. What does "calibrated" mean for each gait: fastest, least energy, or least drift?
3. One preset per gait, or a few (speeds and turn rates)?
4. May PPO change preset parameters, or only choose between them? How far?
5. Are joint corrections allowed, and how large?
6. Choose one gait at a time, or blend several?
7. Which obstacles and floors must it handle first? What sizes?
8. How does the real robot know where the goal is and where it is now (camera, IMU, something
   else)? The current policy input expects head and tail positions.
9. Is calibration run only in simulation, or also adjusted on the real robot?
10. Will a skin or belly material with different sideways and forward friction be added?
11. Extend the current goal policy, or restart from the selector version?
12. How is success judged: reach rate, time, energy, or falls?
