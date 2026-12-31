# Gen 3 realistic simulation and training plan

Written 25 December 2026. Nothing has run on the robot or the lab GPU.
It builds on the [simulation upgrade idea](gen3-simulation-upgrade.md), the
[ML research](../research/gen3-ml-training-advancement.md) and the
[forward locomotion research](../research/hardware-forward-locomotion.md).

## Status, 26 December 2026

| Phase | State |
| --- | --- |
| 0 Defects | Done. Also found: the old PPO model locked its joints to under 2° |
| 1 Measurements | Servo delay and stiffness fitted. The rest needs the bench: see [the sheet](../gen3/BENCH_MEASUREMENTS.md) |
| 2 Model | Built. Joint tracking passes at 2.1° RMS on hidden runs. Travel, heading and tipping wait for Phase 1 |
| 3 Environments | 29 built, without movable objects. The easy, medium and hard benchmark uses 28; the pole is not scored |
| 4 Training | Works on the laptop. GPU speed and training are untested until the lab PC runs `check.ps1` |
| 5 Dashboard | Done: environment picker, training view, policy picker and failure replay |
| 6 Robot | Not started. Learned policies stay blocked on hardware |

## Goal

One measured model of the robot, used by the dashboard simulation and by training. Policies learn
in many environments on the lab NVIDIA GPU, are watched and tested in the dashboard, and only then
are tried on the robot.

"Realistic" has a test: the simulator must predict recorded robot runs within the limits in
[Phase 2](#phase-2-build-and-validate-the-model). Better graphics do not count.

## Where we are today

Checked on 25 December 2026 against the working tree.

| Finding | Evidence | Consequence |
| --- | --- | --- |
| Forward gaits depend on floor grip the robot does not have | Trained lateral undulation, 10 s at friction 0.5: 2.62 m with the simulator's default 10:1 directional friction, 0.03 m with equal friction. 2:1 sinus-lifting: 1.16 m, then -0.02 m | More training on the current model will not make the robot crawl forward |
| Sidewinding does not depend on it | Sideways travel 1.70 m with 10:1 friction, 1.98 m with equal friction | Best first gait to test on the robot |
| Segment mass is a guess and probably about twice too heavy | Model uses 0.25 kg. A CAD volume estimate gives roughly 0.11 to 0.13 kg | Joint torque comes out about double. Must be weighed |
| Many servo logs, no travel data | 219 hardware runs in `runs/`; 582 joint traces show a median 0.16 s command-to-position lag (10th to 90th percentile 0.12 to 0.23 s). The travel table in `TRAVEL_TRIALS.md` is empty | Servo response can be fitted now. Floor friction cannot |
| Two engines hold two different robots | PyBullet drives the dashboard and gait search. The PPO trainer builds its own MuJoCo model with no command delay, speed limit or deadband | A PPO policy is not trained on the robot shown in the dashboard |
| Only flat or tilted ground exists | `domain_rand.py` varies friction, slope, mass, delay and torque | No obstacles or terrain to learn from |
| The policy uses sensors the robot lacks | Roll and pitch come from the simulator. No IMU is recorded as installed | That policy cannot run on the current robot |

The mass estimate assumes the mesh volumes are closed solids: 71.5 cm³ for a mid body, a servo of
about 39 cm³ and 69 g (third-party listing), and the rest PETG at 1.27 g/cm³ plus some wiring.

### Defects to fix first

1. `training/system_id.py` crashes on the current `runs/` folder because `pose_presets.json` is a
   list. `train_stage()` calls it by default.
2. The same file reports `calibrated: True`, but its delay is a formula based on the loop period,
   not a measured lag.
3. `export_sb3_to_onnx()` adds a final `tanh`. PPO here trained with clipped, not squashed, actions,
   so the exported policy behaves differently from the trained one. **Code fixed 25 December; the saved
   ONNX file still has the old behaviour and must be exported again.**
4. `OnnxResidualPolicy` always sends yaw rate as 0, but training used the real value.
5. The simulator still starts with 10:1 directional friction.

## Design

```
measured parts, joint_map.json, CAD
                 |
          robot model file  --->  MuJoCo model + scene
                                     |            |
                     laptop: MuJoCo on CPU     lab: MuJoCo Warp on GPU
                     dashboard, replay,        thousands of parallel
                     validation                robots, PPO
                                     ^            |
                                     +-- policy bundle --+
```

- **MuJoCo is the single physics engine.** The same model file runs on the laptop CPU and, through
  [MuJoCo Warp](https://mujoco.readthedocs.io/en/stable/mjwarp), on the NVIDIA GPU. Its docs list
  primitive, mesh and heightfield contacts, which cover the environments below.
- **Training uses [mjlab](https://github.com/mujocolab/mjlab)** (MuJoCo Warp with RSL-RL PPO). It
  needs an NVIDIA GPU, and its docs list training on Linux only. The lab PC is assumed to run Windows, so the build
  uses MuJoCo Warp directly with Stable-Baselines3 PPO. Isaac Lab is not a first choice for an 8 GB card.
- **The dashboard keeps its current simulation interface.** A MuJoCo version implements the same
  calls as `SimulationInterface`. PyBullet stays as a cross-check until Phase 2 passes.
- **Friction is equal in all directions by default.** If wheels or belly scales are fitted, they are
  modelled as real parts, not as a friction multiplier.
- **A policy bundle** holds the ONNX file, observation and action layout, model and environment
  version, and benchmark scores. The dashboard refuses a bundle that does not match its model.

## The lab PC and the SSD

The lab PC has an RTX 5060 and 24 GB, taken here as system memory. The RTX 5060 normally has 8 GB of its
own, so training is sized for 8 GB: simple contact shapes, no camera images, and the number of
parallel robots set by measurement.

Update, 26 December 2026: the separate folder below was replaced by [`portable/`](../../portable/GUIDE.md), which runs
the project itself. The original plan was that `lab-ssd/` builds a `SurgeLab` folder with its own Python, packages,
project copy and results. It runs from any drive letter.

| Command | Where | Purpose |
| --- | --- | --- |
| `prepare.ps1` | Laptop | Build or refresh the folder |
| `check.ps1` | Lab | Test the GPU and measure physics speed on the snake model |
| `train.ps1`, `train.ps1 -Resume` | Lab | Train with checkpoints, or continue |
| `dashboard.ps1` | Lab | Open the dashboard |
| `bring-back.ps1` | Laptop | Copy results back without replacing the active policy |

`train.ps1` runs physics and the network on the GPU when it finds one, and on the processor otherwise.

## Phase 0: Fix the defects

Fix the five defects above, each with a test. Re-score saved gaits with equal friction and label
those that only work with directional grip.

**Done when:** system ID runs on `runs/`, and the exported policy matches the trained policy on the
same inputs.

## Phase 1: Measure the real robot

Every value gets a source: measured, datasheet or estimate. Estimates are allowed but stay visible.

| Component | Reference to use | How to get it |
| --- | --- | --- |
| Head, mid, tail | Mass, centre of mass | Kitchen scale; balance each part on an edge |
| ST3215 torque and speed | 30 kg·cm stall, 10 kg·cm rated, 45 RPM no-load at 12 V ([Waveshare](https://docs.waveshare.com/ST3215_Servo)) | Datasheet, then a loaded lift test. Confirm the label on the servo |
| ST3215 friction, inertia, backlash | [BAM](https://bam.readthedocs.io/en/latest/usage/actuators.html) lists an identified STS3215, but only the 7.4 V version | Use its pendulum method on one spare servo |
| Command delay, deadband | 219 existing runs | Fit by lag correlation, then confirm with step tests |
| Battery sag | None logged | Record voltage during a loaded run |
| Shell on each floor | None | Tilt a board until a segment slides. Friction is the tangent of that angle. Do it lengthways and sideways |
| Joint stops | V2 parts collide near ±92°, although the map allows ±110° | Use ±92° until the ±120° parts are fitted |
| Battery lead | Drags on the robot | Weigh it and note where it attaches |
| Travel | None | Overhead phone video with a tape measure or AprilTags, three repeats per gait |

Travel trials: sidewinding, caterpillar and lateral undulation, slow and low amplitude, on two
floors. Handoff checks come first: 12 of 12 servos reply, signs are confirmed, and the receiver
firmware matches 12 motors. No fuses are recorded as installed, so fit them before loaded tests.

**Done when:** the table is filled and at least 18 travel trials are recorded (3 gaits × 2 floors
× 3 repeats). Keep a third of them hidden from fitting.

## Phase 2: Build and validate the model

- Generate the MuJoCo model from CAD positions, measured masses and `joint_map.json`.
- Use simple contact shapes that follow the shell, with self-collision on.
- Model the servo: delay, deadband, speed limit, torque falling with speed and voltage, friction,
  and a sustained load limit based on the 10 kg·cm rating.
- Fit unknown values on two thirds of the trials and test on the rest.

| Check on hidden trials | Proposed limit |
| --- | --- |
| Joint tracking error | 3° RMS |
| Travel distance | Within 25%, correct direction |
| Heading change | Within 15° |
| Tipping | Same result (tips or not) in 80% of trials |

**Done when:** all four pass. If they do not, fix the model before training on it. These limits are
starting proposals; repeat-to-repeat spread on the real robot may justify changing them.

## Phase 3: Environments

Each environment is a generator with a difficulty from 0 to 1 and a fixed seed. The same code feeds
training, benchmarks and the dashboard. Sizes are relative to the 57 mm body.

| Group | Environments | Range |
| --- | --- | --- |
| Floors | Tile, wood, concrete, carpet, rubber, wet or dusty, patches that change grip | Measured friction ± spread |
| Slopes | Ramp up, down and across; alternating ramps | 0 to 15° |
| Rough ground | Bumps, gravel-like heightfield, step field, grass-like bumps | 5 to 40 mm high |
| Steps and gaps | Single step, kerb, low stairs, trench | 10 to 60 mm step, 20 to 150 mm gap |
| Obstacles | Peg field, random boxes, walls, doorway, movable objects | Gaps from 1.5 to 5 body widths |
| Confined | Straight and bent corridor, pipe inside, low ceiling | 80 to 200 mm |
| Climbing | Pole or pipe outside | 60 to 120 mm diameter |
| Mixed | Rubble course, room with furniture, full mission course | Combines the above |

- For real references, base ramps, step fields, gaps and hurdles on the ASTM E54 response-robot test
  methods. Their exact sizes still need checking, and some must be scaled down for this robot.
- Build at least four in the lab: floor patches, ramp, peg field and step. Those test transfer.
- Loose sand, mud, water and bending grass are not modelled faithfully by rigid contact. They are
  out of scope, and the rough-ground versions must not be described as sand or grass.

**Done when:** every environment loads in the dashboard and the trainer with the same seed, and has
one easy, one medium and one hard benchmark case that training never sees.

## Phase 4: Train on the lab GPU

**Task.** Reach a waypoint in any body orientation. Rewarding only head-first travel would rule out
sidewinding, the gait that already works without directional grip.

**Action.** The policy adjusts gait settings (amplitude, frequency, lag, bias, pitch ratio) and adds
a small correction per joint, at the existing 20 Hz. Existing joint and speed checks stay as the
final filter.

**Two policies.**

| Policy | Inputs | Can run on the robot |
| --- | --- | --- |
| Blind | Joint position, velocity, load, recent commands, waypoint direction | After Phase 6 checks. Waypoint direction needs the overhead camera |
| Sensing | Blind inputs plus IMU, belly contact and nose distance grid | After the [sensor plan](gen3-sensor-plan.md) is built |

Critics may see everything in the simulator during training. Policies see only what the robot can
measure, with noise and delay.

**Curriculum.** Promote to the next level at 80% success: flat measured floors, then mixed friction
and slopes, rough ground, single obstacles, confined spaces, and last mixed courses.

**Randomization.** Vary mass, friction, delay, voltage, servo strength, cable drag and sensor noise
around the measured values, by the measured spread.

**Reward.** Progress, minus energy, torque above the rated load, jerky commands and falls. Contact
with obstacles is not penalised, because snakes push off them.

**Baselines.** Every policy must beat the best saved fixed gait and the current gait-switching brain
on the hidden benchmark, over at least three training seeds. If it does not, ship the fixed gait.

**Done when:** the blind policy beats both baselines on hidden floors, slopes and peg fields.

## Phase 5: Connect training to the dashboard

- **Environment picker** in the Simulation workspace: type, difficulty, seed.
- **Training view** showing real reward, success per environment and curriculum level from the lab
  run. The present neural-network animation trains a small display network in the browser; label it as
  a demo or replace it.
- **Policy picker** that loads a bundle, runs it in the chosen environment and compares it with a
  fixed gait.
- **Failure replay:** open any failed benchmark case from its seed.
- **Transfer by files at first.** Lab runs write logs, checkpoints and bundles to a folder that is
  copied to the laptop. Live streaming can wait until the lab network rules are known.

**Done when:** a policy trained in the lab can be picked, run and compared in the dashboard without
editing code.

## Phase 6: Move to the robot

1. Dry run: the policy computes commands from recorded data and sends nothing.
2. Suspended: the robot is supported, with low amplitude and speed limits.
3. Flat floor: three repeats against the simulator's prediction.
4. Lab-built ramp, peg field and step.

Closed-loop policies are currently refused on hardware. Keep that block until steps 1 and 2 pass and
the owner approves each stage. Feed every real run back into Phase 2.

**Done when:** success on the lab-built environments is within 20 percentage points of simulation.

## Order and effort

- Phase 0 can start now. Phase 1 is bench work and can run beside it.
- Phase 3 can start with estimated values. Phase 4 results count only after Phase 2 passes.
- Software waits mostly on bench measurements and GPU time, so no calendar dates are given. Measure
  training speed on the lab card with a short run before estimating run length.

## Main risks

| Risk | Response |
| --- | --- |
| Smooth shell cannot crawl head-first on flat floors, even with learning | Accept sidewinding as the flat-floor gait, or fit belly wheels or scales and model them |
| The ±120° redesign changes mass and shape | Generate the model from one data file; re-measure and retrain |
| Policy exploits simulator errors | Hidden benchmarks, PyBullet cross-check, real trials |
| Lab machine is shared or restricted | Resumable training, file-based transfer |

## Decisions needed

1. **Belly hardware:** smooth shell, or wheels or scales? This decides whether head-first crawling is
   a realistic goal. Recommended: smooth shell first, since it needs no new parts.
2. **Which body to model:** current V2 parts or the ±120° redesign? Recommended: V2, because it
   exists and can be measured.
3. **First mission:** recommended: reach a waypoint through a peg field on a flat floor.
4. **Lab machine:** RTX 5060 is known. Still needed: graphics memory, Windows version, whether scripts
   are allowed, and how long a run may last. `check.ps1` records the first two.
5. **Speed limit:** the live `joint_map.json` says 3000 counts/s, while the project notes say 2144.
   The servo's no-load speed is about 3072 at 12 V, so 3000 leaves almost no margin under load.
   Which one is intended?
