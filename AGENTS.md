# Project continuation

## Locked: `legacy/`

`legacy/` holds Gen 1 and Gen 2. The owner has locked it. Do not read, search, edit,
move, run or index anything in it, and do not use it as a reference. Work only on
Gen 3. If a task seems to need `legacy/`, stop and ask the owner first.

## Gen 3

For Gen 3 operation, calibration, firmware, dashboard or simulation work, first read
[the current handoff](docs/GEN3_HANDOFF.md) and
[the measured joint map](generations/gen3-experimental-3d/joint_map.json).
Use the live file for settings and preserve existing local edits.

As reviewed on 17 November 2026, Gen 3 has 12 joints. Odd IDs are pitch, even IDs
are yaw. Pitch ID 1 has sign +1, pitch IDs 3/5/7/9/11 have sign -1, and all yaw
signs are +1. The user marked IDs 11/12 calibrated on 10 November. The map saves
`calibrated: true`, zero 2048, bounds 683–3413 (±120° since 31 December 2026), speed 3000,
`tracking_error` 492 and `tracking_timeout` 0.5. Shared gait amplitude and bias
use the same 120-degree limit. Hardware runs are refused until the receiver firmware with these limits is installed. Read the [upgrade note](docs/hardware/12_MOTOR_UPGRADE.md)
for commissioning limits.

The maintained dashboard lives under `generations/gen3-experimental-3d/backend/`.
Screens go in `web_dashboard/templates/pages/` and `web_dashboard/static/pages/`.
Shared pieces go in the corresponding `components/` folders. Browser requests
and storage go in `static/data/`; server record storage goes in
`surge_control/data/`. Keep one job per file and search for existing behavior
before adding code. See the [asset guide](generations/gen3-experimental-3d/backend/web_dashboard/static/README.md).

Keep the maintained dashboard's glass, pixel-snake headline, ticker, stickers and
state effects. Design tokens live in `static/tokens.css`. Shared styling and the
commented helper-text rules live in `static/components.css`. The owner wants no cards:
`static/open-layout.css` draws every section open; do not add boxed sections. The
[UI refresh record](docs/gen3/DASHBOARD_UI_REFRESH.md) explains the design.

The robot firmware is in `generations/gen3-experimental-3d/firmware/`. The owner chose the simplest robot
(30 December 2026): 12 motors with their own batteries, the Waveshare driver board in the tail, and one `head_board` (IMU, two
distance sensors, camera). No segment boards, CAN or belly pads; the first plan is in `old one/segment_sensors/`.
`common/head_protocol.h` and `surge_control/sensors.py` must change together. The head only reads. A Raspberry Pi will run the
robot; training happens on the lab PC. The brain (`VERSION` 4 in `training/goal_policy.py`) may see only what this robot measures; `JUDGE_ONLY`
values in `training/goal_env.py` are for the training judge alone. Not tried on real boards yet; see
[the head guide](docs/hardware/SENSOR_SETUP.md). Its targets keep
the `gen2_1` names, but they are Gen 3 files.

Since 27 December 2026 the simulation uses the Ø64 mm body from `cad/segments_v2/`; run
`tools/export_body.py` after changing that CAD. `old one/` holds the previous body: nothing may load it.
`joint_map.json` is still calibrated for the old robot.
The Simulation page is MuJoCo only. The old PyBullet simulator stands alone in `web_dashboard/old_pybullet.py`; do not link it to anything.
Training has two steps since 30 December 2026: calibrate all 43 gaits to the body (`training/train_gait.py`, `SCORE_VERSION` 4, one version per floor type), then
train the brain (`training/train_policy.py`), which plays them through `training/gait_bank.py`. `physics.params.body_id()` ties both to one body. `training/old/from_scratch/`
is the retired method; nothing may load it. The owner starts calibration and training from the dashboard; do not start them. See [the plan](docs/ideas/gen3-calibrate-then-brain-plan.md). Read [the new body setup](docs/hardware/NEW_BODY_SETUP.md).
`training/live_view.py` lets the ML Training page watch a run (Live, Fast, Preview). It must never change learning state.
Both 3D views build the robot with `static/components/robot-model.js`.

The refined dashboard in `generations/gen3-dashboard-refined/` is independent. The Pi package is a legacy 10-joint
distribution. Check each copy's own map and dependencies when editing it.
The last confirmed transmitter was COM8 on 3 November. OTA firmware was
installed then; later receiver changes remain unflashed.

For questions about how the code fits together, use the graph first:
`graphify query "<question>"`. Refresh it with `graphify update .` after code changes.

## Agent records

- Track issues locally under `.scratch/` using [the issue-tracker rules](docs/agents/issue-tracker.md).
- Use [the five triage labels](docs/agents/triage-labels.md).
- Use [the glossary and ADR conventions](docs/agents/domain.md) for domain documentation.
- Follow [the repository guide](docs/REPOSITORY_LAYOUT.md) for verification commands.
