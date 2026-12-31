# Gen 3 backend and dashboard fix plan

Date: 26 December 2026. Status: **bugs fixed the same day; the Hardware tab redesign is built (3 cards), the other four tabs have not started**.

**Owner decisions:** D1 no controller timeout, on hardware or in simulation. D2 speed 3000 is correct. D3 commands from the laptop only; the phone is only a controller, so do not optimise pages for phones. D4 was not answered; the checks and links now follow the refined dashboard's new location.

**Fixed:** B2, B3, B6–B13, B17 and T1–T5. A failed bus refresh is visible again.
**Not changed:** B1 (declined), B4 (hardware use of the snake caterpillar is a deliberate, tested feature; needs an owner decision), B5 (password file; needs the owner's yes), B14–B16 (tidying, not bugs), and sections 5 and 8's card redesign.

The findings below describe the state before these fixes.
Scope: `generations/gen3-experimental-3d/`, plus the repository checks that cover it.
This plan replaces the open items of the [9 December plan](../gen3/GEN3_OPTIMIZATION_PLAN.md). Section 6 lists what happened to each of them.

Every finding below was read in the current code or measured in this audit. No robot was connected and no motion was commanded.

## 1. Summary

- **Backend:** the base is sound. Status replies take under 1 ms, and a simulated run stopped 52 ms after Stop. The problems are missing guards, failing tests, and too much code in two files.
- **Dashboard:** the look is fine. The load comes from quantity: 24 cards, hundreds of controls, six gait pickers and three 12-row joint tables. The fix is to merge and fold, not to restyle.
- **First job:** save the current work. 190 deleted, 144 modified and 86 untracked entries are uncommitted, so no fix can be undone cleanly today.

## 2. What stays exactly as it is

Distorted glass, pixel-snake "SURGE 090" headline, headlight, ticker, stickers, search halo, GridBeam, liquid grid, rolling numbers, generation transition, the sliding tab highlight, and all 11 state effects from [the effects plan](gen3-effects-animation-plan.md).

- Colours, fonts, radii and shadows keep coming from `tokens.css`. No new look and no new library.
- STOP stays visible and clickable at all times.
- Existing element IDs stay. The Node tests and page scripts depend on them.
- Each UI step gets before/after screenshots at 1440 and 375 px, and an effects check.

## 3. Decisions needed from the owner

| # | Question | Recommendation |
| --- | --- | --- |
| D1 | Your request turned off the controller input timeout. On hardware, if the laptop sleeps or the browser crashes while LB is held, the robot keeps its last command until the run ends (up to 300 s). The receiver's 750 ms watchdog does not help, because the server keeps sending targets. | Bring back a 0.5 s timeout **for hardware only**. Leave simulation without one. |
| D2 | `joint_map.json` saves speed **3000**, uncommitted. AGENTS.md, the handoff and the Pi copy say 2144. Which is right? | Confirm the value first. Then update the documents or the map, not both. |
| D3 | With `--host 0.0.0.0` (the `dashboard-phone` launch entry), any device on the Wi-Fi can start hardware motion or change calibration. | Allow commands only from the laptop itself. Keep the phone page, paired phone input and Stop open. No login needed. Add an explicit flag for the Pi, which is used remotely. |
| D4 | The refined dashboard moved to `generations/gen3-dashboard-refined/` at the repository root. Was that intended? | Move it back to `generations/`, or drop it from the checks if it is retired. |

## 4. Backend findings and fixes

### Safety and access

| # | Finding | Evidence | Fix |
| --- | --- | --- | --- |
| B1 | Lost controller input never stops a hardware run. | `ManualController.timeout = None`, `manual.py` | D1 |
| B2 | Commands are open to the whole network when LAN mode is on. | `/api/gen3/start` has no local check; only the pairing link and pad reader do | D3 |
| B3 | The same-origin check trusts any Host header, so a hostile website using DNS rebinding could pass it. | A request with Host and Origin `evil.example` returned 200 | Accept only localhost and this machine's own addresses |
| B4 | The trained snake caterpillar can run on hardware, but its torque cap applies only in simulation. The receiver source sets no torque limit. | `start()` in `gen3.py`, `snake_caterpillar.py` | Make it simulation-only until a small supervised trial passes, and say so on the preset |
| B5 | `operators.json` still holds a plain-text password, though login was removed. It is ignored by Git and was never committed. | Only `export_pi_package.py` mentions it | Remove it after the owner confirms. Change that password anywhere else it is used |

### Bugs

| # | Finding | Evidence | Fix |
| --- | --- | --- | --- |
| B6 | Training cannot be stopped while Gen 2.1 is connected or firmware is building. | `/api/gen3/ml/stop` returned 409 | Exempt both training-stop routes from that check |
| B7 | Saving a run note is refused in the same situation. | `/runs/<id>/annotate` returned 409 | Block only routes that move the robot or change calibration |
| B8 | Some bad input returns an HTML 500 page, so the dashboard can only say "Request failed". Unknown API paths also return HTML. | `/api/params` with a list → 500 | One JSON error handler for every `/api/` path |
| B9 | One training log row without `elapsed_s` crashes servo analysis. An empty trace is created before the value is read. | `system_id.py`, `trace_lag()` TypeError; 1 failing test | Read the value first, then add it. Skip empty traces |
| B10 | A refused training request can hold the shared lock for about 330 ms the first time, because it imports the trainer before checking for an active run. The motion loop aborts at 300 ms. | Measured 334 ms, then 1 ms | Check for an active run first, and import outside the lock |
| B11 | The runs list re-reads files on every request when filtered. The cache empties itself past 200 entries, and `runs/` holds 527 JSON files. | Preview filter 136 ms every time; unfiltered 29 ms | Keep a small index, or evict the oldest entry only |
| B12 | Any simulation fault disconnects the simulator, so the user must connect again. | `_run()` cleanup in `gen3.py` | Reset and stay connected after a tracking fault. Disconnect only if the engine itself failed |
| B13 | At startup, one failed request (ports, for example) skips everything after it: presets, runs, poses. | Bootstrap block, `gen3-status.js` | Load each part separately and show its own error |

### Structure

| # | Finding | Fix |
| --- | --- | --- |
| B14 | `web_app.py` is 946 lines inside one function: routes, training process, phone, reports, caching. | Split by job into `routes/` (gen3, training, phone, gen21, pages) and one `training_job.py`. Same URLs, same replies |
| B15 | `gen3.py` is 1,392 lines. `start()` and `_run()` mix validation, motion, recording and cleanup. | Move out `motion_generator.py`, `firmware_builds.py`, `run_request.py` (validation) and `run_worker.py`. `Gen3Control` stays the only owner |
| B16 | About 3,700 lines of dashboard script are never loaded: `shared-mascot.js` (2,664, from another project), `halo-ring.js`, `halo-ring-template.js`. The firmware upload route and method can only refuse. | Confirm no visible effect uses them, then remove. The live search halo is separate and stays |
| B17 | `pollPhonePad()` and its loop in `gen3-status.js` never run: they wait for `hasPairedConsumer`, which no script defines. `phone-pad.js` does this job. | Delete the unused loop |

## 5. Dashboard findings and fixes

Measured at 1440 × 900 and 375 × 812 with nothing connected.

| Tab | Cards | Controls | Height, laptop | Height, phone |
| --- | --- | --- | --- | --- |
| Simulation | 7 | 59 | 2.3 screens | 7.2 screens |
| Hardware | 5 | 112 | 3.2 | 6.1 |
| Calibration | 5 | 75 | 1.3 | 3.1 |
| Runs & Presets | 2 | 586 | 1.1 | 2.7 |
| ML Training | 5 | 148 | 9.6 | 17.1 |
| **Total** | **24** | **980** | | |

Main causes:

- **Six gait pickers:** Simulation preset, Hardware quick preset, Hardware 3D preset, Runs list, save-pattern list, training list. Each has its own search box.
- **Three 12-row joint tables:** simulation feedback, per-joint control, measured feedback.
- **Repeats:** head IK appears in Simulation and Hardware. Simulation gait settings appear again in Runs & Presets.
- **88 primary buttons on ML Training**, most of them "Load into simulation", one per row.
- **On a phone the 3D view starts 2,633 px down**, more than three screens.
- **The Run/STOP dock covers page controls**, including the Hardware "Apply live" area.

### Target: 24 cards to 11

| Tab | New layout | Where the rest goes |
| --- | --- | --- |
| Simulation (3) | **3D view** first and largest · **Setup** (environment, gait, wave, physics as folding sections) · **Joints** (one summary line, table on demand) | Gamepad and head IK become folding sections in Setup |
| Hardware (3) | **Robot status** (port, battery, bus metrics with GridBeam) · **Run** (dry run, one preset picker, main values, "More settings") · **Joints** (one table, three views: Feedback, Pose, Gait adjustments) | Gamepad folds into Run. Head IK and pose teaching fold into the Pose view |
| Calibration (2) | **Diagnostics and joint map** with limits · **Maintenance** (centre, jog), closed by default | |
| Runs & Presets (2) | **Presets**: list on the left, one detail panel on the right with Load, Save as and Delete · **Runs** | The duplicate simulation settings go. Delete buttons leave the rows |
| ML Training (1) | **Training**, with sections for policy, gait training and results | One results table, with "Show original values" replacing the 4,290 px archive. Select a row, then use one Load button |

### Rules for every page

1. One main button per card. Everything else is outlined.
2. Show the values people change often. Fold the rest under "More settings" and remember what was open.
3. One preset picker, shared by every tab, with one search box and filters.
4. Add bottom space equal to the dock, so nothing sits underneath it.
5. On phones, the order is 3D view, main action, settings.
6. Bring back `#hardware-workspace-status` and `#bus-refresh-status`, both hidden in `components.css`. They report connection and failed refreshes.
7. Fold sections with the existing disclosure effect. Nothing moves faster or slower than today.

## 6. Audit of the 9 December plan

| Item | Result now |
| --- | --- |
| Open access, 90° gait cap, pitch ratio in live Apply, receiver profile check before arming | Done in source. The profile check is not verified on the robot |
| Status blocked by slow diagnostics | Fixed: diagnostics no longer hold the shared lock |
| Preset sync writing to the wrong place | Fixed: it trains only the main store. The stray `backend/surge_control/data/runs/presets.json` can go after a check |
| One status request at a time, stale readings marked | Done |
| Ordinary route passes, autonomous route stalls | **Worse:** both stall. See T1 |
| Checks still point at the moved refined dashboard | Still open. See T4 |
| Pi copy matches the maintained app | Still open: all 7 files compared differ, including the map |
| Performance comparison with viewers, screen-reader check | Still open |
| Agent and skill assignments per phase | Dropped. They made the plan long and did not affect the result |

## 7. Tests today

| Suite | Result |
| --- | --- |
| Gen 3 Python | 214 tests: 4 failures, 4 errors, 1 skip |
| Gen 3 Node | 41 of 41 pass |
| Shared Python | 61 pass, 2 skips |
| Gen 2 offline | Pass |
| Layout check | **Fails** |
| Documentation check | 5 broken links |

| # | Cause | Fix |
| --- | --- | --- |
| T1 | Four route tests stall. PyBullet's floor grip changed from directional to equal, and these tests rely on a yaw-only wave, which barely travels on equal grip. Confirmed on 26 December: all four pass with the old grip (`anisotropic_x=0.1`). | Set the grip explicitly in the tests. Tell users in the route panel that routes need directional grip or a gait that travels without it. Do not loosen the assertions |
| T2 | Wokwi export is out of date. | Run `wokwi/sync_map.py` after D2 |
| T3 | Two training tests pass alone but fail in the full run, when PyTorch cannot load `shm.dll`. Cause not confirmed. | Run them in their own process |
| T4 | Layout check, 5 links and three CI steps expect `generations/gen3-dashboard-refined`. CI will fail as written. | Follow D4 |
| T5 | B9 | Fixed with B9 |

## 8. Order of work

Each phase ends with all suites run, results recorded, and one commit.

| Phase | Work | Done when |
| --- | --- | --- |
| 0. Safe base | Review and commit the current work on a branch, without secrets or run logs. Settle D1–D4 | `git status` is clean and the old state can be restored |
| 1. Green tests | T1–T4, B9 | Every suite and both checks pass |
| 2. Safety and bugs | B1–B8, B10, B13 | Each fix has a test that failed first. Stop still works during a slow request |
| 3. Preset and joint pieces | One shared preset picker and one shared joint table, used by the existing pages | Pages look the same, with fewer copies underneath |
| 4. Fewer cards | One tab at a time: Hardware, Simulation, Runs & Presets, ML Training, Calibration | Card counts match section 5. The owner approves screenshots before the next tab |
| 5. Tidy backend | B11, B12, B14–B17, moving code without changing behaviour | Same URLs and replies, checked by the existing tests |
| 6. Copies and documents | Export the Pi copy with `export_pi_package.py`. Correct the speed, the removed login in `docs/SOFTWARE.md`, and the file guide | Checks pass and the documents match the code |

Phase 4 does not depend on phase 5, so the easier dashboard arrives before the internal tidying.

## 9. Not covered

- Real robot behaviour. The 12-motor receiver firmware has not been installed, and Stop timing on the robot is unmeasured.
- Speed with a controller and several viewers running, and on a Raspberry Pi.
- A line-by-line review of the training code, the Gen 1 and Gen 2 folders, CAD, or the refined copy.
