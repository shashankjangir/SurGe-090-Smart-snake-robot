# Session record, 26 December 2026: training and the dashboard

Read this to pick up the work after moving the folder to another drive or PC.

## 1. What changed

All paths are under `generations/gen3-experimental-3d/` unless they start with `docs/`. Nothing was committed, so
keep the hidden `.git` folder when you copy.

| Change | Files |
| --- | --- |
| New **Old Training Methods** tab: status table, old PPO residual and selector methods | `backend/web_dashboard/templates/pages/gen3.html`, `templates/components/old_training_methods.html` |
| Descriptions with formulas at the end of ML Training | `templates/components/training_methods.html` |
| Two result tables merged into **Training Results (Original vs. Trained)** | `gen3.html`, `static/pages/gen3-ml-training.js` |
| Results table scrolls in its box, 5 motions visible, headings pinned | `gen3.html`, `gen3-ml-training.js`, `static/gen3.css` |
| Network animation moved to the Old tab; it learns while that tab is open | `gen3.html`, `old_training_methods.html`, `gen3-ml-training.js` |
| Pipeline diagram redrawn to match the code, renamed **Gait Training Pipeline** | `gen3.html` |
| Workers box no longer sticks out of the Gait Training card | `static/gen3.css` |
| Crash fixed: `tripod_caterpillar` with Workers = 1 | `training/train_gait.py`, `tests/test_training.py` |
| Unusable `residual_policy.onnx` moved to `training/old/` | `training/old/`, `docs/GEN3_HANDOFF.md` |
| Tab count updated from 5 to 6 | `tests/test_keyboard_navigation.cjs` |

Last test run: 38 Node scripts and 34 Python tests (`test_training.py`, `test_web.py`) passed.

## 2. How training works

### Gait tuning (finds better presets)

A gait is described by a few numbers: amplitude (how far joints bend), frequency (how fast), lag (delay between
joints) and bias (lean, for turning). Each of the 43 motions is tuned separately. No neural network is involved.

```mermaid
flowchart LR
  A[Guess 24 settings] --> B[Safety check]
  B --> C[Simulate 10 s in PyBullet<br/>random floor, slope, delay]
  C --> D[Score each]
  D --> E[Keep best 6,<br/>guess near them]
  E --> F[Test on 12 fixed conditions]
  F -->|save only if better| G[best_gaits.json]
  F --> A
```

CMA-ES (default) and CEM are two ways of choosing the next guesses.

### Learned policy (reaches a target point, simulation only)

```mermaid
flowchart LR
  S[Simulated snake and target<br/>71 numbers] --> H1[256 units] --> H2[128 units] --> O[17 outputs<br/>5 wave settings, 12 joint corrections]
  O -->|20 times a second| S
  S -->|reward: closer is good,<br/>energy and strain are bad| P[PPO nudges the network]
  P --> H1
```

It does not use the trained presets. It starts from scratch, on flat floors, and moves to harder places when it
reaches 80% of targets. Code: `training/train_policy.py`, `training/goal_env.py`.

### Simulator fitting

`tools/fit_servo.py` and `training/system_id.py` adjust the simulated servos to match recorded hardware runs.
They do not train a controller.

## 3. Results and state on 26 December

- Gait tuning: all 43 motions synced. 30 of the 43 trained scores are still negative.
- Policy `laptop-first`: finished, 3,002,368 steps in about 20 minutes on this laptop, level 4 of 0 to 5.
  Marked not hardware ready.
- Policy `mylaptop`: unfinished, 164,032 of 5,000,000 steps.

`laptop-first` on 168 scenes it never trained on (the comparison is 8 basic fixed waves, not the 43 presets):

| Scenes | Reached target |
| --- | --- |
| All | 68% (fixed waves 23%) |
| Floors | 93% |
| Rough ground | 89% |
| Slopes | 79% |
| Mixed | 67% |
| Steps and gaps | 56% |
| Obstacles | 50% |
| Climbing, confined | 33% |

## 4. Watching it happen

Start the dashboard and open the **ML Training** tab.

| What | How | What you see |
| --- | --- | --- |
| Policy training | **Learned policy** card, set steps, **Start training** | A live chart of goals reached, and the level |
| Gait tuning | **Gait Training** card, **Train Selected** | Round, status and 10 s benchmark updating |
| A trained gait | **Load Trained** or **Preview in Sim** | The snake moving in 3D |
| A trained policy | **Simulation** tab, choose the policy, **Start simulation** | The snake steering to the target in 3D |

Training itself runs without 3D graphics. The animated network on the Old tab is a demo and is not the policy's
network. A live view of the real network does not exist yet.

## 5. Moving to the external SSD

Copy the whole project folder, including hidden folders (`.git`, `.claude`, `.scratch`).

**Same laptop, new drive letter.** Start the dashboard from the new folder:

```powershell
C:\Users\gannu\miniconda3\envs\surge\python.exe generations/gen3-experimental-3d/backend/web_dashboard/web_app.py --port 5000
```

**Another PC.** Double-click `Start Dashboard.cmd` in the project folder. The SSD carries its own Python, and
results save straight into this project. See [the portable guide](../../portable/GUIDE.md).

**Git on the SSD.** If Git reports "dubious ownership", run this with your SSD path:

```powershell
git config --global --add safe.directory "E:/your-folder"
```

**Claude's memory** is stored under `C:\Users\gannu\.claude\` and will not travel. Section 6 has the points that
matter.

## 6. Standing preferences and rules

- `legacy/` (Gen 1 and Gen 2) is locked. Do not open, search or edit it. Work only on Gen 3.
- Plans and idea notes go in `docs/ideas/`.
- Dashboard: keep the existing design, prefer fewer cards, laptop-only interface, no controller timeout,
  speed 3000.
- Part redesign targets at least ±120° clearance, with sensors decided first.
- Read `AGENTS.md` and `docs/GEN3_HANDOFF.md` before hardware or dashboard work.

## 7. Open items

- A written plan for training the policy on top of the gait presets was offered and not yet decided.
- A live view of the policy's real network is possible but not built.
- Some labels outside the pipeline card may still say "8-regime"; the benchmark has 12 conditions.
- Nothing is committed to Git.
