# Plan: calibrate the gaits first, then train the brain

30 December 2026. **Approved the same day. Steps 1 to 6 are built and tested in software. The owner has not run the
calibration (step 3) or the brain training (step 7) yet.**

### What was found while building

- Short trials of 15 gaits (3 to 6 rounds, in temporary files): 12 worked on every floor and `tripod_caterpillar` on the two
  floors tried. Slithering went from about 0.1 m to between 0.4 m (grippy) and 1 m (slippery) in 10 s. `caterpillar_pitch` failed one or two of its six tests because it tips over, and
  `snake_caterpillar` did not move.
- A simple rule that picks the gait whose result card points at the goal reached 13 of 16 unseen goals on flat floors.
  The brain therefore starts from that rule and can learn to overrule it. In a one-minute test it reached about 75% on the
  first level, against 13% without the head start. Harder places have not been trained.
- Two turning gaits turn left and two turn right, so the brain can turn both ways.
- The wave of a gait may run either way during tuning, because the names and the directions did not match in this simulator.
- Attempts last 30 s instead of 20 s, so the slow gaits have time.
- The Conda Python can crash when the brain trains among obstacles, because NumPy and PyTorch load different OpenMP
  libraries. Start training from the dashboard's own `portable` Python, as `Start Dashboard.cmd` does.

Sources: [research note](../research/GAIT_CALIBRATION_AND_PPO.md), the current training code, and two throwaway
simulator tests described below. Paths are under `generations/gen3-experimental-3d/` unless they start with `docs/`.

## The idea

1. **Calibrate.** Each gait is tuned to the current body: its size, shape, weight and belly grip. There is no target point.
2. **Brain (PPO).** It picks a calibrated gait, adjusts it a little, and changes smoothly to another one to reach the
   point past obstacles and different ground.

## What is wrong today

| Finding | Where |
| --- | --- |
| The goal training ignores the calibrated gaits. It invents one wave from fixed middle values. | `training/goal_policy.py` |
| Its limits cannot even describe some gaits, such as rolling and the double-speed lift. | `training/goal_policy.py` |
| No gait is calibrated for the new body. All 43 records are from the old simulator's scoring. | `training/best_gaits.json` |
| The score lets a gait that stands still beat one that moves. The saved `serpenoid_3d` moves 0 cm. | `training/gait_evaluator.py` |
| A change of body length or shape is not noticed, only a change in `robot_params.json`. | `model_id()` |

### Test 1: the saved gaits on the new body, tile floor, 10 seconds

| Gait | Average speed |
| --- | --- |
| Sidewinding, diagonal sidewinding, corkscrew | 33–40 cm/s, but they curve |
| Turning | about 15 cm/s, turns about 160° |
| Rolling | 8–10 cm/s |
| Caterpillar | about 3 cm/s |
| Most others | under 3 cm/s |

### Test 2: a belly that grips more sideways than forwards, uncalibrated gaits

| Gait | Equal grip | 1.7 times | 3 times |
| --- | --- | --- | --- |
| Slither (`lateral_undulation`) | 0.4 cm/s | 2.9 cm/s | 6.6 cm/s |
| Fast slither (`escape_undulation`) | 1.1 cm/s | 6.9 cm/s | 13.2 cm/s |

The skin is what makes forward slithering work. Sidewinding, rolling and caterpillar did not depend on it much.

## Decisions by the owner

| Question | Decision |
| --- | --- |
| Gaits | Calibrate all 43 |
| Calibrated means | Does its named job reliably; speed comes after that |
| Gaits that fail | Still given to the brain, all 43 |
| Versions | One per floor type for each gait |
| Belly skin | Include it in the simulator now |
| Where | Simulator now, check on the real robot later |
| Brain's freedom | Calibrated gaits, small adjustments, small joint corrections |
| Switching | Smooth blend, then stay with a gait for a moment |
| Sensing | Overhead camera for position; head sensors for obstacles |
| Contact | Light touch is fine; hard hits and long pushing cost points |
| Places | Floors, slopes, obstacles, rough ground, steps, tight spaces |
| Success | At least 80% of unseen places, and no place group below 50% |
| Body change | Warn, lock brain training, show a Calibrate button |
| Dashboard | Two steps; step 2 is locked until step 1 is done |
| Old goal training | Moves to Old Training Methods as soon as the new one works |
| Computer | Calibration on the laptop, long brain training on the lab PC |

## Stage 1: calibration

1. **Belly skin.** Add one value to `robot_params.json`: sideways grip divided by forward grip. Start at **1.7**, marked
   *estimate*. It is the ratio measured on real snakes on cloth. A value of 1 means no skin.
2. **Floor types.** Slippery (grip 0.15–0.30), normal (0.30–0.60) and grippy (0.60–0.95). Each gait gets one version for each.
3. **A new score.** First a pass mark, then quality:
   - Pass: it moves in its named direction, or turns the named way, by a useful amount in every test for that floor.
     Standing still always fails.
   - Quality: straightness, repeatability, motor strain and energy, then speed.
4. **Tests.** Weight, motor strength, delay and slope vary while tuning. The final score uses fixed tests that never change.
5. **A result card per gait and floor:** pass or fail, forward and sideways speed, turn rate, body width needed, and energy.
   The brain and the dashboard both use it.
6. **Body stamp.** Calibration is stored with an ID made from the weights, skin, body shape and joint limits. If any of them
   changes, the calibration counts as old.

Expected time on the laptop: about 30 to 60 minutes for all 43 gaits on 3 floors with 12 rounds and 6 workers, estimated
from the short trials. It can stop and continue.

## Stage 2: the brain

**What it decides, 20 times a second**

| Output | Limit |
| --- | --- |
| Which of the 43 gaits | Only when the last change has finished and about one wave has passed (tested between 1 and 3 s) |
| Floor type it believes it is on | Selects the slippery, normal or grippy version |
| Speed, size, turning | Small range around the calibrated gait |
| 12 joint corrections | At most 8°, as today |

**Smooth changes.** The joints glide from the old gait to the new one in about a second. The wave never restarts, and the
result always stays inside the joint and motor speed limits. Every gait-to-gait change is tested before training.

**What it senses.** Only what the real robot will have: motors, head IMU, two head distance sensors, and head and tail
position from the overhead camera. It also gets a short memory of the last two seconds and how far it really moved compared
with the gait's result card. That is how it can guess the floor type.

**Points.** Getting closer earns points. Energy, motor strain, jerky corrections, needless gait changes and hard or long
contact cost points.

**All 43 gaits, without wasting time.** Every gait can be chosen. At the start, gaits that passed calibration are simply tried
more often. The brain can learn to change that.

**Practice order.** Floors, slopes, rough ground, obstacles, steps, tight spaces, then mixed courses, as in the current
training. Tight spaces are the hardest, because sidewinding is too wide for them.

## Work order

| Step | Work | Done when |
| --- | --- | --- |
| 1 | Belly skin and body stamp in the simulator, on CPU and NVIDIA | The skin follows each body part when it bends and turns; a ratio of 1 gives the same motion as today |
| 2 | New score, floor types and result cards | A still gait fails; known good gaits pass; mirrored gaits mirror |
| 3 | Dashboard Step 1: Calibrate, progress, results, "older body" warning | **You run the calibration and look at the gaits in 3D** |
| 4 | One gait player for all 43, with smooth changes | All gait pairs change without passing a joint or speed limit |
| 5 | The new brain, its practice places and its test | A short test run learns to reach points on flat floors |
| 6 | Dashboard Step 2: training, live view with the current gait; old method moves to its tab | Step 2 is locked without a valid calibration |
| 7 | **You run the long training on the lab PC**, after `Check This PC` passes | The success mark is met on 168 unseen places, or the weak groups are reported |
| 8 | Later: measure the real robot, correct the simulator, calibrate again | Real and simulated speeds are compared for each gait |

Steps 1 to 6 are code work and short tests. I will not start a calibration or a long training. `legacy/`, `old one/`, the
firmware and `joint_map.json` stay untouched.

## Main files

- Change: `robot_params.json`, `physics/model.py`, `physics/params.py`, `training/train_gait.py`, `training/gait_evaluator.py`,
  `training/domain_rand.py`, `training/goal_policy.py`, `training/goal_env.py`, `training/goal_network.py`,
  `training/train_policy.py`, `training/live_view.py`, and the ML Training page.
- New: `training/gait_bank.py`, the one place that turns a gait, a floor type and a time into joint angles.
- `best_gaits.json` keeps its present layout, with the normal-floor version in the usual place, so presets keep loading.
- The current goal training is copied to `training/old/` before it is replaced.

## Limits and risks

- **The skin is a guess** until one is made and its grip is measured. A smooth robot will not slither forward like the
  simulation. In that case set the ratio to 1 and calibrate again.
- **The skin works on flat floors only in this version.** On boxes, steps and rough ground the simulator does not line up grip
  with the body, so grip there stays equal in all directions. That should make those places harder, not easier.
- **Some of the 43 will probably still fail**, for example the 5° and 10° commissioning waves, which barely move by design.
  They will be shown as failed.
- **43 choices make learning slower** than a short list. If training stalls, the first thing to try is fewer gaits. I would
  ask you first.
- **80% is a target, not a promise.** The earlier policy on the old body reached 68%, and 33% in tight spaces.
- The research supports gaits underneath PPO, but I found no published robot that does exactly this without wheels. One close
  study used a single learned motion with no gait switching and also worked well.
- The body weights are still estimates. Weigh the printed parts before the long training.
