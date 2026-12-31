# Gen 3 effects and animation plan

Date: 25 December 2026
Status: Applied on 25 December 2026, all phases including the optional camera settle. Not committed.
Differences from the plan: the row stagger (E4) is CSS only, so `rowsRendered()` was not needed; `body.gen3` had to stop being
a scroll box for E2 and E3 to play; the work was not split into commits because the files held earlier uncommitted edits.
Scope: the `/gen3` page of the maintained dashboard, `generations/gen3-experimental-3d/backend/web_dashboard/`.
Not in scope: Gen 2.1 (`/`), `/phone`, `/3d`, the `rasp_pi/` copy, firmware, robot control and calibration.

Paths below are relative to `web_dashboard/` unless they start with `C:\` or `docs/`.

## 1. Summary

The reference sites and Gen 3 already share many effects: distorted glass, pixel-snake heading, GridBeam,
liquid grid, rolling numbers, the ticker, the sliding tab highlight, and button accepted/refused cues.
Copying those again adds nothing.

What the references have and Gen 3 lacks is **movement between states**: tabs swap instantly, deleted rows
vanish, saved records give no lasting confirmation, disclosures snap open, and connecting the simulator
looks the same as not connecting it. This plan adds 11 effects that fill those gaps, in five phases.

- Plain CSS and the browser's Web Animations API. **No new library.** GSAP, React and the 2.2 MB effects-lab
  bundle stay off `/gen3`.
- One new script, `static/pages/gen3-effects.js`, and one marked block at the end of `static/gen3.css`.
  Only `gen3.html` loads `gen3.css` as a stylesheet, so Gen 2.1 cannot pick the styles up.
- Every effect is finite. Nothing new loops, except the training pipeline while training runs.

## 2. What the reference sites contributed

Reference root: `C:\can i make money\`

| Site | Folder | How it was checked | Used here |
| --- | --- | --- | --- |
| Portfolio | `portfolio\da_riyal_portfolio` | Code read, built site opened | Page change, menu growth, drawn checkmark, "run only near the screen" |
| Pixel Arena | `project 3(prince)` | Code read, static build opened without its server | Heading wipe, card reveal, stagger, collapse, toast, corner reveal, status tick, dialog entrance |
| VK Fitness (4 versions) | `project 1` | Code read | Hero settle, button-to-panel expansion |
| Effects lab | `portfolio\prototypes` | File list only; Gen 3 already has a copy in `effects-lab-src/` | Nothing directly |
| Sage/burgundy preview | `project 2` | Code searched | Nothing: only small hover changes |
| Flying Papers | `project4` | Style guide searched | Nothing: a static style guide that defines no motion |

## 3. Rules for every effect

1. **STOP stays clickable at every moment.** The STOP dock (`#floating-action-dock`) floats over every tab.
   No effect may animate it, delay its colour or label, or draw over it.
2. **No full-page View Transitions on `/gen3`.** The portfolio uses them for page changes. Tested on the live
   Gen 3 page on 25 December in Chromium 156, by asking the browser which element a click on STOP would reach
   mid-animation:

   | Method | Is STOP clickable during the animation? |
   | --- | --- |
   | Full-page View Transition | **No** |
   | The same with `pointer-events: none` (the portfolio's setting) | **No** |
   | CSS slide on the incoming panel | Yes |

3. **Live values change instantly.** Never scramble, fade or delay status, telemetry, limits or errors.
   Animate the frame around a value, not the value. Existing rolling numbers stay as they are.
4. **An effect reports only what the server confirmed.** "Saved" plays after the request succeeds.
   Nothing may suggest that the robot moved or stopped.
5. **Effects fire on a change, not on a poll.** Status arrives every 100 ms during a run. Compare with the previous
   sample, and ignore the first sample after loading.
6. **Panels move with `translate` and `opacity` only, never `scale`.** `sizePresetList()` and `sizeRunsTable()`
   measure the screen to set list heights. A scaled parent would give them wrong numbers.
7. **Use `animation-fill-mode: backwards`, not `both`.** A leftover transform changes how fixed children are placed and
   disables the existing `.card:hover` lift.
8. **Reduced motion shows the final state at once.** Put new CSS inside
   `@media (prefers-reduced-motion: no-preference)`. The existing `.gen3 *` rule is not enough: it misses
   `::before`/`::after`, scroll-driven animations and JavaScript animations.
9. Use the tokens in `tokens.css`: `--dur-fast` 150 ms, `--dur-base` 220 ms, `--dur-slow` 360 ms, `--ease-out`.
   Only E8 runs longer, at 480 ms.

## 4. The effects

| # | Effect | Where on Gen 3 | Reference | Phase |
| --- | --- | --- | --- | --- |
| E1 | **Directional tab slide.** The new panel enters 24 px from the side of the tab you chose, 220 ms | All five tabs | Portfolio `lib/pageChange.ts` (idea only) | 1 |
| E2 | **Heading wipe with a drawn line.** The heading is uncovered left to right, then a thin rule draws under it | Card `h2`s as they scroll into view | Arena `arena-h2-wipe`, `arena-h2-rule` | 1 |
| E3 | **Card rise.** Cards rise 16 px as they enter from the bottom | Runs & Presets and ML Training only | Arena `arena-stack-cycle`, entry half, without scale | 1 |
| E4 | **Row stagger.** The first rows arrive 40 ms apart | Presets and runs (3 visible rows), ML tables (first 8) | Arena `bentoReveal()` | 2 |
| E5 | **Collapse on delete.** The deleted preset folds away before the list redraws, 210 ms | Gait Presets | Arena `collapse()` | 2 |
| E6 | **Record toast.** A short note with a drawn checkmark | Save preset, delete preset, save run annotation, sync presets | Arena `toast()`, `checkmark()`; portfolio `CopyLabel` | 2 |
| E7 | **Smooth disclosures.** Sections grow open instead of snapping | `<details>` in Simulation, gamepad setup and run annotations | VK `view-on-map`; portfolio mobile menu | 2 |
| E8 | **Simulator link-up.** Corner brackets draw round the 3D view and one scan line passes, 480 ms, once | `.sim-3d-canvas-wrapper`, when the simulator connects | Arena `arena-qr-corners` and scan bar | 3 |
| E9 | **Status tick and stale mark.** The status frame ticks once when a run starts or ends. If the connection drops, the feedback table gets a hatched "stale" background until data returns | Hero status strip, Measured Feedback table | Arena `arena-hud-tick` | 3 |
| E10 | **Dialog entrance.** The confirm box rises 8 px over 150 ms; its buttons, including Stop, work immediately | `#factor-confirm-modal` | Arena `dialog-enter` | 3 |
| E11 | **Pipeline flow.** Arrows in the training diagram flow while training runs, and stand still otherwise | ML Training pipeline diagram | Arena `pf-stroke-draw` | 4 |

### Optional, phase 5

**Camera settle (E12).** When the simulator connects, the 3D camera eases in from 1.065× distance over 700 ms, like
VK Fitness's hero photo. It would be the most noticeable effect. It is optional because it touches `gen3-sim.js`,
which has large uncommitted edits. It must move only the camera, never the drawn robot pose, and stop at the first
drag, key press, wheel movement or camera change.

### Left out, and why

| Reference effect | Reason |
| --- | --- |
| Text scramble (`decode`, TechText) | Makes a reading unreadable while it plays |
| Magnetic buttons, 3D tilt, liquid drag | Moves controls away from the pointer; some start motors |
| Click burst | Needs GSAP, and repeats what the accepted/refused button cue already says |
| Particle name, dither portrait, chrome paint | Competes with the pixel-snake heading, which must stay |
| Halo ring, FlexCarousel, spiral slider, lanyard | Built for photos and cards; Gen 3 has no such content |
| Fluid trail, scan overlay, wave field | Constant drawing behind the 3D view. The compact hero already hides effects like these |
| Sticky stacked cards | Hides form fields and tables under one another |
| Sound | A separate decision, not an animation |

## 5. Implementation

### Phase 0: baseline and scaffold

1. Commit or set aside the current dashboard edits first. `gen3.js`, `gen3-status.js`, `gen3-gait-presets.js`,
   `gen3-run-journal.js`, `gen3.css` and `gen3.html` all have uncommitted changes this work would mix with.
2. Record a performance trace of `/gen3` with the window visible: idle, and during a simulation run.
3. Add `static/pages/gen3-effects.js`. (`gen3-motion.js` is taken: it starts and stops the robot.)

```js
'use strict';
// Gen 3 presentation effects only. Never sends a request or changes robot state.
window.SurgeGen3Effects = {
  tabChanged(panel, direction) {},  // E1, and arms E4
  rowsRendered(rows) {},            // E4, only when armed by a tab change
  collapse(element) {},             // E5, a promise that always resolves within 300 ms
  toast(text) {},                   // E6
  observe(state) {}                 // E8, E9; null means the connection was lost
};
```

4. Load it in `templates/pages/gen3.html` with `defer`, directly before `pages/gen3.js`.
5. Call it as `window.SurgeGen3Effects?.method(…)`. If the script fails, the console works as it does today.
   The existing tests, which run these files with a fake page, also keep passing.

### Phase 1: moving between sections (E1–E3)

- **E1:** in `selectTab()` in `pages/gen3.js`, read the old index before the loop and call `tabChanged` only when the
  index differs. This check matters: setting the hash makes `syncHashTab()` click the same tab again.
  Set `data-enter="next"` or `"previous"` on the panel and remove it on `animationend`.
- **E2:** CSS only, with `animation-timeline: view()` inside `@supports`. Use negative insets in the final `clip-path`
  so the focus outline and the line are not cut off. Exclude the dialog heading.
- **E3:** the same technique on `#panel-runs .card, #panel-ml-training .card`. Hardware, Calibration and Simulation
  are left out so controls do not shift under the pointer while scrolling.

```css
/* Gen 3 effects */
@media (prefers-reduced-motion: no-preference) {
  .gen3 .tab-panel[data-enter] { animation: gen3-panel-in var(--dur-base) var(--ease-out) backwards; }
  .gen3 .tab-panel[data-enter="previous"] { --enter-x: -24px; }
}
@keyframes gen3-panel-in { from { opacity: .35; transform: translate3d(var(--enter-x, 24px), 0, 0); } }
```

### Phase 2: records and lists (E4–E7)

- **E4:** call `rowsRendered` at the end of `renderPresets()`, `loadRuns()` and the ML table renders. It animates only
  after a tab change, not after a search, save or sync. Opening Runs calls `loadRuns()` twice and drops the older
  result, so clear the flag when rows are drawn, not when they are requested.
- **E5:** in the Delete handler, after `deleteGaitPreset()` succeeds and before `loadPresets()`. A refused delete must
  leave the card untouched. `collapse()` must resolve on a timer too, because browsers can pause animations in a
  background tab and that would leave `pendingAction` stuck.
- **E6:** needed because these lists redraw after saving, so the pressed button and its green cue disappear.
  Place toasts at the **top right**, under the ticker and away from the STOP dock. Show two at most, for 3.4 seconds.
  Text comes from `textContent`, in a polite live region. Errors stay in the persistent `#error` banner and
  never become toasts.
- **E7:** `::details-content` with `interpolate-size: allow-keywords`, inside `@supports`; other browsers open instantly.
  `gen3-search.js` opens sections and scrolls straight to the result, so it must switch this animation off for that
  jump. Otherwise the target is still moving when the page scrolls to it.

### Phase 3: robot and simulator state (E8–E10)

- **E8 and E9:** call `observe(state)` at the end of `render()` in `gen3-status.js`, and `observe(null)` in the
  failure branch of `readStatus()`.
- **E8** fires on a change to `connected` from any known state except `running`, which would only mean a run ended.
  A refresh with the simulator already connected shows nothing. The overlay is one `aria-hidden` element with
  `pointer-events: none`, removed when finished.
- **E9** animates the border of `.status-primary`, not its text. The stale background clears with the next good sample.
  Keep text contrast at WCAG AA, and keep the existing word "Stale".
- **E10** is CSS only.

### Phase 4: training (E11)

- Add a class to the five connector lines and set `data-running` on the diagram from `backendRunning` in
  `gen3-ml-training.js`. Do not use `running`: that is only the page's demo animation, not real training. Animate `stroke-dashoffset`. Pause it when the tab is hidden or training stops.
- The existing dashed line means "feedback". Keep it visibly different while the others flow.

### Phase 5: camera settle (E12, optional)

- Only after the `gen3-sim.js` edits are committed. Use the existing `requestRender()`; add no second drawing loop.

## 6. Checks after each phase

Run from the repository root:

```powershell
Get-ChildItem generations/gen3-experimental-3d/tests/test_*.cjs | ForEach-Object { node $_.FullName }
```

Baseline on 25 December: **39 of 40 pass**. `test_preset_save.cjs` already fails with
`draftMotionPreset is not defined`. Fixed while applying the plan: the test's fake page lacked that variable.

Add `tests/test_gen3_effects.cjs` to cover:

- selecting the same tab twice plays nothing, and next/previous directions are correct;
- the first status sample plays nothing, 20 identical samples play nothing, and one real change plays once;
- `collapse()` resolves when the animation never finishes, and under reduced motion;
- a failed delete or save produces no collapse and no toast;
- `index.html` does not load `gen3-effects.js`.

Then check in the browser, at 1440, 851 and 375 px wide:

- **STOP:** during E1, E6, E8 and E10, the element at the centre of the STOP button is still the STOP button. While E10
  is open, check the dialog's own Stop button instead. Use the simulator or a dry run only.
- Preset and run lists still show exactly three rows after a tab change (the preset list measured 246 px).
- Quickly pressing arrow keys across all five tabs leaves the right panel visible and focused.
- Search opens a closed section and lands on the right control.
- With reduced motion on, nothing moves and nothing is missing.
- `/`, `/phone` and `/3d` look the same as before.
- The trace shows no new long tasks over 50 ms and no lower frame rate during a simulation run than in phase 0.

## 7. Order and rollback

Do phases 0, 1, 2, 3 and 4 in order, with one commit each, and look at the result before continuing.
Phase 1 gives the largest visible change for the least code. To undo everything, remove the script tag and the
"Gen 3 effects" block from `gen3.css`; the optional calls then do nothing.

When finished, update `DESIGN.md` section 5, `static/README.md` and `docs/gen3/DASHBOARD_UI_REFRESH.md`.

## 8. Notes found along the way

- `renderCurricula()` in `gen3-ml-training.js` looks for `#ml-curricula-grid`, which no template contains. Those cards
  never appear, so no effect is planned for them.
- The Graphify graph in `graphify-out/` is out of date: 3,256 of its 18,204 nodes come from
  `gen3-dashboard-refined`, whose files are deleted in the working tree. This plan was checked against the source files.
