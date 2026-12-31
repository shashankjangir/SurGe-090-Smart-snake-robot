# SURGE 090 — Gen 3 Optimization, Integration & Cleanup Plan

> **Baseline:** 194/194 Gen 3 Python tests, 43/43 Node scripts, `verify_layout.py`, and `verify_docs.py` pass on current tree.  
> **Principle:** Ponytail minimal-diff discipline — consolidate duplicated code, eliminate idle/hot-loop waste, and wire existing subsystems together cleanly without breaking `joint_map.json` or hardware safety invariants.

---

## Agent & Skill Assignments (by Workstream)

| Workstream | Primary `agency-agents` Role | Supporting Role / Skill Stack | `pstack` Effort |
| --- | --- | --- | --- |
| **WS1: Backend Concurrency & Hot-Loop Speed** | `agency-backend-architect` | `agency-performance-benchmarker`, `ponytail` | `high` |
| **WS2: Cross-Module & ML/IK Integration** | `agency-software-architect` | `agency-code-reviewer`, `ponytail`, `diagnosing-bugs` | `high` |
| **WS3: Frontend Performance & Polling/State** | `agency-frontend-developer` | `agency-performance-benchmarker`, `impeccable`, `make-interfaces-feel-better` | `high` |
| **WS4: UI/UX, Motion & Design-System Wiring** | `agency-ui-designer` | `ui-ux-pro-max`, `unslop-ui`, `gsap-core`, `transitions-dev`, `tweakpane`, `hairline-create`, `diagram-design` | `medium` |
| **WS5: Repo Hygiene, Firmware & CI Parity** | `agency-codebase-archaeologist` | `agency-test-automation-engineer`, `graphify` | `medium` |

---

## Phase 1 — P0 Correctness, Locking & State Integrity

### 1.1 Split `control.lock` from Blocking Serial / PyBullet / File I/O (`WS1`)
- **Problem:** `web_app.py` (`connection_owner`, L42, L131–133, L171–174) and `Gen3Control` (`gen3.py` L784–849) share `ControlRuntime.lock` (`RLock`) across 3s serial `HELLO` retries (`hardware.py` L81–86), `T`/`D` diagnostics, and `runtime.py:_loop` PyBullet stepping. Status polls and `/api/gen3/stop` HTTP responses stall behind I/O.
- **Change:**
  - Keep `self.lock` (`RLock`, explicitly asserted in `Gen3Control.__init__`) strictly for fast in-memory state transitions.
  - Introduce a dedicated `io_lock` (or perform `ST3215Interface.connect()`, `read_diagnostics()`, `capture_pose()`, and `read_telemetry()` outside `self.lock`), swapping results back under `self.lock`.
  - Remove redundant `with control.lock:` blocks in `web_app.py` routes already guarded by `connection_owner`.

### 1.2 Fix `active_run_log` Race & Simulation `reset()` Skip (`WS1`)
- **Problem 1:** `gen3.py:686-722` (`start()`) sets `active_run_id` but leaves `active_run_log` pointing to the *previous* run until `_run()` L874 executes outside the lock. Immediate `stop()`/`live_apply()` writes to the wrong `.events.jsonl`.
  - **Fix:** Assign `self.active_run_log = self.map_path.parent / 'runs' / f'{self.active_run_id}.csv'` inside `start()` under `self.lock` before `self.thread.start()`.
- **Problem 2:** `gen3.py:1093-1094` skips `iface.reset()` when `self.simulation_dynamics` is `None`, leaking final pose/gravity/friction from the previous simulation run.
  - **Fix:** Always call `iface.reset(**(self.simulation_dynamics or {}))` on simulation start.

### 1.3 Fix Operator Session Polling Storm & Transient State Wipe (`WS3`)
- **Problem:** `static/components/operator-login.js` (L74–86) polls `GET /api/gen3/session` every 1s (plus `POST /heartbeat` when operator = 2 sequential req/s), includes `remaining_seconds` in `lastSessionKey` (firing `surge-session` every 1s and mutating 25+ buttons in `gen3-operator.js`), and wipes `gen3-sim.js` state on a single transient fetch error.
- **Change:**
  - Exclude `remaining_seconds` from `lastSessionKey` (compute countdown locally between polls).
  - Have `POST /api/gen3/session/heartbeat` return the full session payload so no second `GET` is needed.
  - Require 3 consecutive failures (or explicit `401`/`403`) before revoking operator UI state.

### 1.4 Reconcile `GAIT_ANGLE_LIMIT_DEG` (`110°` vs `90°`) (`WS2` / `WS5`)
- **Problem:** `generations/gen3-experimental-3d/gait.py:7` uses `GAIT_ANGLE_LIMIT_DEG = 110` (and `CURRICULA` in `training/train_gait.py` searches up to `105°`), while `AGENTS.md`, `docs/GEN3_HANDOFF.md`, `gen3-dashboard-refined/gait.py:7`, and `rasp_pi/.../gait.py:7` enforce `90°`.
- **Change:** Decide with owner whether maintained Gen 3 keeps the `90°` shared gait cap (with `±110°` per-joint travel bounds) or `110°`, then align `gait.py`, `CURRICULA`, `tests/test_training.py`, and `wokwi/sync_map.py`.

---

## Phase 2 — P1 Backend & Frontend Speed Optimizations

### 2.1 Batch PyBullet Queries & Eliminate 20 Hz Hot-Loop Waste (`WS1`)
- **PyBullet Batching:**
  - `generations/gen3-experimental-3d/simulation.py:144,188`: Replace 12× `p.getJointState()` with `p.getJointStates(self.body, range(NUM_JOINTS))`.
  - `simulation.py:157-162` & `gen3.py:970`: Replace 12× `p.getLinkState(..., computeForwardKinematics=True)` with one `p.getLinkStates(self.body, range(NUM_JOINTS), computeForwardKinematics=1)`.
  - Apply the same batching in `backend/surge_control/simulation.py:93,108-116` and avoid calling `setTimeStep` every tick.
- **20 Hz `LiveWriter` & `snapshot()` Overhead (`gen3.py`):**
  - Move `training.closed_loop._pitch_from_quat` and `training.gait_evaluator._roll_from_quat` imports out of `target_at(t)` (`gen3.py:916-917`) to module/run setup.
  - Use `collections.deque(maxlen=40)` for per-joint `error_history` instead of reallocating 12 lists every tick (`gen3.py:991`).
  - Flush CSV every N ticks (e.g. 10 ticks / 0.5s) and on close/stop instead of 20 Hz `stream.flush()`.
  - Replace `copy.deepcopy(state_view)` in `Gen3Control.snapshot()` (`gen3.py:406`) and `web_app.py:830` with shallow/pre-built snapshot dicts, and drop redundant `deepcopy(route.snapshot())` (`gen3.py:1123`).

### 2.2 Cache Static Asset Versions, JSON Reads & Run Journal Index (`WS1`)
- `web_app.py:66-75` (`asset_version`): Cache `static_dir` mtime longer or invalidate via file-size/root-dir check instead of `rglob('*')` every 1s; switch `gzip_cache` (`web_app.py:107`) to LRU eviction instead of clearing all 256 entries at once.
- `web_app.py:456-483` (`gen3_ml_gaits`) & `:638` (`gen3_ik_solve`): Cache `best_gaits.json`/`repertoire.json`/`residual_policy.json` by `(path, mtime_ns)` and reuse `gen3.load_map_with_revision()` (fixing double-read in `gen3.py:438-442`).
- `data/run_journal.py:13-28` (`list_runs`): Maintain an in-memory/mtime-cached index of recent `web-*.json` summaries instead of `stat()`-ing every file in `runs/` and re-parsing 50 JSONs on every GET.
- `web_app.py:131,695-708`: Protect `phone['pad']` and `phone['laptop_seen']` with a lightweight `phone_lock`.

### 2.3 Stop Idle 60fps `rAF` Loops, DOM Thrashing & 10 Hz Idle Polling (`WS3`)
- `static/pages/gen3-ml-training.js` (`tick()`, L368–388): Run `requestAnimationFrame` **only** when `running && !converged && panelVisible && !reducedMotion`; cancel on pause/tab-switch. Call `pollBackendStatus()` in `init()` so page reloads reconnect to active training jobs.
- `static/pages/gen3-sim.js` (`renderLoop()`, L1259–1319):
  - Cache the 48 telemetry DOM elements once in `initTelemetryGrid()` instead of calling `document.getElementById` 48× per frame.
  - Move telemetry text updates out of `rAF` into `pollSimulation()`.
  - Make `draw3DScene()` / `renderCad()` demand-driven (render on new sim state, camera drag/zoom/follow, or resize) instead of spinning at 60fps while disconnected.
  - Lazy-load `/static/models/gen3-cad.json` on first Simulation tab activation or connect.
  - Back off `pollSimulation()` (`gen3-sim.js:762`) from 100 ms to 500–1000 ms when `simulationState === 'disconnected' && !busy`.
- `static/components/distorted-glass.js` (L83–90): Cache `hero.getBoundingClientRect()` on `ResizeObserver`/scroll and throttle `feTurbulence` `baseFrequency` updates to 1 `rAF` per frame.
- `static/pages/gen3-status.js` (L119–155): Update telemetry `<td>` text/attributes in place instead of rebuilding `tr.innerHTML` for all 12 rows on every poll.

---

## Phase 3 — Cross-Module Wiring, UI/UX Polish & Repo Hygiene

### 3.1 Make All Modules Talk Cleanly (`WS2`)
- **Single source of truth for Gen 3 kinematics:** Consolidate `COUNTS_PER_RADIAN`, `evaluate_wave()`, `approach()`, and `wrap_angle()` into `generations/gen3-experimental-3d/gait.py` (or a tiny shared helper) and import from `gen3.py`, `steering.py`, `manual.py`, `spatial_route.py`, `autonomous_brain.py`. Share one `gen3-cad.json` loader/cache between `ik.py` and `steering.py`.
- **Fix `PathGaitBrain.step()` (`training/autonomous_brain.py:252-261`):** Route transitions through `GaitMotionGenerator.request_update()` (or preserve active `duration`/`ramp` and increment `current_revision`) instead of mutating `generator.transition` directly.
- **Wire `gen3-ik.js` through `api()` (`gen3-api.js`):** Replace raw `fetch('/api/gen3/ik/solve', ...)` in `solveHeadIK()` and `solveHardwareIK()` so `X-Session-ID` and `SurgeBusy.track` apply consistently.
- **Expose `closed_loop` & `autonomous_brain` toggles in `gen3-ml-training.js`:** Allow starting simulation runs with `training/residual_policy.onnx` or `PathGaitBrain` directly from the ML tab (and surface a clear warning if `onnxruntime` is missing rather than silently returning zero weights).
- **Lazy-load `ik.solve_ik` & `test_3d_snake.py`:** Defer heavy `numpy`/`test_3d_snake` imports in `web_app.py:20` and `gen3.py:19-21` until needed to speed up dashboard startup.

### 3.2 UI/UX, Motion & Design-System Alignment (`WS4`)
- **Mobile & HTML Fixes:**
  - Add `@media (max-width: 720px)` collapse to `.ml-trainer-options` in `static/gen3.css:1571-1576` to prevent horizontal overflow.
  - Remove the stray closing `</div>` at `templates/pages/gen3.html:1219`.
  - Replace raw hexes (`#d32f2f`, `#200c50`, inline ML SVG hexes, and scattered values in `gen3.css`/`components.css`) with `tokens.css` variables.
- **Design-System Utility Wiring (`DESIGN.md`):**
  - Load local GSAP (or vendor + fallback) in `dashboard-scripts.html` and `design_system.html` so `ds-gsap.js` actually animates hero/panel entrances on `/`, `/gen3`, and `/phone`.
  - Add a subtle Design System / `?ds=1` inspector toggle link in the footer/header, and align `DESIGN.md` filenames (`ds-tweakpane.js`, `hairline-snake.html`).

### 3.3 Repo Hygiene, Firmware & Graphify Refresh (`WS5`)
- Delete stray 0-byte `p['speed']` at repo root; move/archive superseded `SURGE_090_TRAINING_STRATEGY.md` into `docs/gen3/`.
- Consolidate `requirements.txt` (`numpy`, `onnxruntime` in `backend/web_dashboard/requirements.txt`; GPU extras in `training/requirements.txt`).
- Add bounded retention/pruning (or archive script) for `generations/gen3-experimental-3d/runs/` and remove the duplicate `test_urdf_export_and_policy_loader` definition in `tests/test_training.py:64,94`.
- Update `AGENTS.md` to reflect that `rasp_pi/` is now 12-joint, and re-run/regenerate `graphify-out/` (stale since `2026-10-26`).
- **Hardware Gate (Owner-executed):** Flash `receiver_gen2_1` & `transmitter_gen2_1` (12-motor, ±110°, Stop-priority fixes) to COM6/COM8 with servo power disconnected and re-verify diagnostics.

---

## Verification Plan (per Focused Verification Protocol)
1. **After WS1/WS2:** Run `conda run --no-capture-output -n surge python -B -m unittest discover -s generations/gen3-experimental-3d/tests` + `tests/test_training.py` + `tests/test_steering.py`, plus a micro-benchmark of `Gen3Control.snapshot()` and `SimulationInterface.link_poses()` before/after.
2. **After WS3/WS4:** Run all 43 `generations/gen3-experimental-3d/tests/test_*.cjs` scripts and inspect `/gen3` & `/design-system` in a browser for 0 idle `rAF` frames, mobile `<720px` layout, and GSAP/Tweakpane behavior.
3. **After WS5:** Run `python tools/verify_layout.py`, `python tools/verify_docs.py`, and `pio run -e receiver_gen2_1 -e transmitter_gen2_1`.
