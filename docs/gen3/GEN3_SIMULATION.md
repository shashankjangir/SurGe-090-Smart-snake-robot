# How I use the Gen 3 simulation

I use the simulator to see whether the control calculation produces the intended shape, to test route logic and to inspect logs before a physical trial. I do not use it as a measurement of the real robot's speed or traction.

For an ESP32 demo of the 12 commanded joint targets and sensor-triggered stops, see the [Gen 3 Wokwi project](../../generations/gen3-experimental-3d/wokwi/README.md).

## MuJoCo, environments and learned policies

MuJoCo, environments and learned policies were added on 25 December 2026.

Since 27 December 2026 the Simulation page runs MuJoCo only. The old PyBullet simulator is on the Old Training Methods page, with its own settings and server file (`old_pybullet.py`). It has no link to the robot, joint map, presets, routes, gamepad or saved runs. Gait tuning and route-gait training run in MuJoCo too, on floors from wet tile (0.20) to rubber (0.90) with equal grip in every direction. PyBullet scores cannot be compared, so every motion counts as untrained until it is trained again from ML Training; its saved gait is scored first as a starting point.

| | MuJoCo (Simulation page) | PyBullet (old, on its own) |
| --- | --- | --- |
| Places | 29 environments with difficulty and layout number | Flat floor |
| Servo response | Fitted to hardware logs, 2.1° RMS on hidden runs | Hand-tuned |
| Floor grip | From the environment, equal in every direction | From the sliders |
| Learned policies | Yes | No |

Robot values live in [robot_params.json](../../generations/gen3-experimental-3d/robot_params.json). Masses, floor friction and
some servo values are still estimates; the [bench sheet](BENCH_MEASUREMENTS.md) explains how to replace them.
Slopes are simulated by tilting gravity, so they are drawn level. Sand, mud, water and bending grass are not modelled.

PyBullet now also starts with equal grip. Presets that needed the old 10:1 grip, including lateral undulation and
3D Motions steering, barely move or turn without it. The travel table further down used the old grip.

**Step 1** in ML Training calibrates every gait to the present body (`training/train_gait.py`). **Step 2** trains the brain,
a network that plays those gaits to reach a goal (`training/train_policy.py`). It sees joint feedback, the head's sensors, and
head and tail position, and runs in simulation only. [The plan](../ideas/gen3-calibrate-then-brain-plan.md) explains both. The
same command runs on a laptop processor or an NVIDIA GPU. The [portable guide](../../portable/GUIDE.md) explains how to run all of this from the SSD on any PC.

Each place type keeps one practice layout until 80% of its last 50 tries succeed (more tries when hundreds of robots
train together). After that every attempt gets a new random layout, goal and difficulty. A level unlocks at 80%
success once each of its types has been tried enough.

**Live Training**, **Fast Training** and **Live Preview** choose how a run is watched. The dashboard writes
`training/policy_runs/view.json` and the trainer reads it, so switching never restarts a run. `training/live_view.py`
sends the poses back through `live.json`. Closing the dashboard makes the trainer save and stop.

Since 27 December 2026 every simulator uses the new Ø64 mm body: 1.35 m long, about 2.67 kg (estimated). Practice places
were stretched to fit it. Travel figures and policies from before that date belong to the old body.

## Start a run

Start the dashboard using [the setup guide](../START_HERE.md), open /gen3 and log in. Select Simulation, choose a gait preset or set the gait sliders, and connect the simulation. Simulation runs use the widest limits the server accepts (speed 3000 counts/s, tracking error 796 counts, tracking timeout 2 s); there is no limits card to verify. Joint position limits still come from the joint map. Hardware is a separate workspace with its own Dry run setting.

Shared yaw and pitch gait amplitudes are limited to 0–120° and shared bias to ±120°. Every generated joint target must also fit that joint's saved limits. The maintained map allows 683–3413 counts, or ±120° around neutral 2048. Hardware keeps its saved speed 3000 counts/s, tracking error 492 counts and timeout 0.5 seconds.

Choose a short waveform first. The simulation panel also supports straight, broad-S and drawn routes. Stop before editing a route. Its controller can use the selected workspace route; it does not create a second route follower.

## Gait presets

Since 7 November 2026 the simulation uses 12 joints / 13 links ([12-motor upgrade](../hardware/12_MOTOR_UPGRADE.md)). The travel figures below were measured with 10 joints and need a rerun.

The simulation defaults are yaw 40°, pitch 25°, 0.5 Hz, lag 90°, offset 90°. Each preset below was run headless in PyBullet for 20 s with a 2 s ramp on 3 November 2026. Forward means toward the head. Flat-ground simulation is not physical proof; lateral undulation in particular depends on floor friction. Sources and the mapping from published gait equations are in [the gait preset research](../research/snake-gait-presets.md).

| Preset | Yaw / pitch | Hz | Lag | Offset | Bias | Simulated travel in 20 s |
|---|---|---|---|---|---|---|
| Lateral undulation · forward | 45° / 0° | 0.5 | 90° | 0° | 0° | 214 cm forward |
| Lateral undulation · reverse | 45° / 0° | −0.5 | 90° | 0° | 0° | 225 cm backward |
| Lateral undulation · curve | 45° / 0° | 0.5 | 90° | 0° | 5° | 157 cm on a ~55° curve |
| Pivot turn | 40° / 0° | 0.5 | 90° | 0° | 15° | ~160° turn, little travel |
| Sidewinding · right | 40° / 20° | 0.5 | 96° | 90° | 0° | 135 cm sideways |
| Sidewinding · left | 40° / 20° | 0.5 | 96° | −90° | 0° | 139 cm sideways |
| Lateral rolling · right | 25° / 25° | 0.4 | 0° | 90° | 0° | 148 cm sideways |
| Lateral rolling · left | 25° / 25° | 0.4 | 0° | −90° | 0° | 97 cm, less straight |
| Caterpillar crawl · forward | 0° / 25° | 0.4 | 72° | 0° | 0° | 110 cm forward |
| Caterpillar crawl · reverse | 0° / 25° | 0.4 | −72° | 0° | 0° | 124 cm backward |
| Helix / corkscrew | 30° / 30° | 0.4 | 108° | 90° | 0° | 63 cm sideways (meant for a pole or pipe) |
| Lifted undulation | 25° / 30° | 0.4 | 90° | 0° | 0° | 100 cm, mostly sideways |

### 3D Motions (controller steered)

3D Motions is the first item in the Simulation preset list. Its wave is lateral undulation (yaw 40°, pitch 0°, 0.5 Hz, lag 90°) and only propels; the controller decides where the snake goes. Load the preset, then use the Simulation Gamepad card (hold LB, press A, hold RT). Left stick left/right moves the desired heading (up to 45°/s, never more than 60° ahead of the body). Up/down sets the desired head pitch (up to +30°, down to −15°). Every control update compares that direction with the body's measured heading and head pitch in PyBullet and recomputes all twelve servo targets.

- Turning is follow-the-leader. The new yaw curvature is laid on the path at the head, and each yaw joint takes the curvature at its own place on that path. A turn therefore starts at the head and travels down the body at the wave speed, about 2.5 s from head to tail. Each yaw joint gets at most 25° of extra bend on top of the wave and stays inside the joint limits. Reversing the stick restarts from the current heading. Releasing it lets the body finish at most 10° more of the turn and then holds that heading.
- Up/down drives a neck: ID 1 and ID 3 lift the front three links (about 7–8 cm at 30°), and ID 2 stops swinging while the head is up. The rest of the body stays on the floor and keeps pushing. A neck reaching to ID 5 was rolled over by the body's sideways swing, so it was not used. The head cannot go below the floor.
- The 3D STEER line in the viewport HUD and the controller status show current → desired heading and head pitch.

Measured in headless PyBullet on 4 November 2026: holding straight drifted ≤1.4° over 5.4 m. Full left turned the body about 20°/s, and releasing the stick held the new heading. Full up raised the head to 28–33°, and full down returned it to the floor. Turns with the head raised are slower, about 3–4°/s, because three fewer links touch the floor. 3D Motions is refused on hardware until it has been trialled; Dry run accepts it. It does not appear in the Hardware 3D Gait Preset menu.

Lifted undulation only approximates sinus lifting: true sinus lifting needs the pitch wave at twice the yaw frequency, which the generator cannot produce. Concertina and two-half turning in place need per-joint overrides or scripting and are not presets.

The same list fills the "3D gaits" group in the Hardware tab's Gait preset menu, which copies only the waveform; hardware speed, ramp and duration stay in the Hardware draft. The "Saved and trained" group is separate, hardware-sized versions (speed limit 900 counts/s, ramp 2.5–3 s, 30 s, peak demand 417–643 counts/s): lateral undulation 30° forward and reverse, sidewinding 30°/10° right and left, lateral rolling 25°, and caterpillar crawl 20° forward. They pass the map's speed and joint-limit checks but have not run on the robot.

The browser shows the intended ground route in blue, the head trail in orange and the next checkpoint in yellow. Follow-head, route-overview and free-camera choices change the view, not the simulated motion. The fullscreen view keeps a Stop control.

## What is moving

PyBullet integrates articulated bodies with gravity, joint motors and ground contact. The route controller changes joint targets. The robot's base is not teleported along the drawn route to make it look successful.

The original V2 export supplies the head, nine middle bodies, tail and motor geometry. The current 12-joint web assets extend it to a head, eleven middle bodies and a tail. The extra middle modules are cloned placeholders pending a native 12-motor assembly export. In the recorded CAD export, the first joint is about 20.61 mm from the head reference, with subsequent pivots about 58.37 mm apart. All neutral servo counts are 2048. The head reference is the rigid body upstream of servo 1.

The browser uses Three.js meshes. Collision geometry and inertia are simplified for PyBullet. Mass, friction and contact parameters remain illustrative; they have not been fitted to measured motion of the assembled robot.

## How I interpret progress

Route completion uses ordered checkpoint visits and an endpoint check. Crossing a later portion of a route does not count as visiting the earlier points. A stalled run, timed-out run, completed run and manually stopped run remain different outcomes.

The route implementation is in [spatial_route.py](../../generations/gen3-experimental-3d/backend/surge_control/spatial_route.py). The simulation runner and CAD handling are in the [Gen 3 source folder](../../generations/gen3-experimental-3d/). I read the source limits before extending route size, speed or duration.

Mathematical previews have no measured feedback. Simulation feedback comes from the model. Hardware feedback comes from the servo bus. The workspace separation keeps these from being shown as the same result.

## CAD regeneration and replay

The [export tools](../../generations/gen3-experimental-3d/tools/) contain native assembly export, simulation asset export and recorded-run replay. Native export depends on the matching SolidWorks installation. I keep the source assembly and calibration intact and review export provenance before replacing generated meshes.

The [previous simulation guide](../archive/2026-11-03/docs/gen3/GEN3_SIMULATION.md) retains the detailed V1/V2 export history and regeneration notes. Some browser checks there used mocked motion; other checks ran real PyBullet. They are labelled separately and should stay that way.

Recorded CSVs contain joint targets and feedback. Replaying them helps inspect servo tracking; it cannot reconstruct unmeasured physical travel. The next comparison needs measured body mass, floor contact and a real travel record in [TRAVEL_TRIALS.md](../../generations/gen3-experimental-3d/TRAVEL_TRIALS.md).
