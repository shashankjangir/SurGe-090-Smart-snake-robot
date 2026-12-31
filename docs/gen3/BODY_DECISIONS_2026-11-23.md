# Gen 3 body, sensing, power and controls — 23 November 2026

Research and owner decisions for the next body revision. No hardware, firmware, calibration or CAD changes were made during this discussion.

## Design brief

- Preserve a round, snake-like body. Require ±120° mechanical travel at each joint. The existing Ø57 mm outside diameter is a reference dimension; the maximum acceptable diameter is still open.
- Provide full manual control of each of the 12 joints and autonomous movement, with operator takeover. The owner wants broad terrain capability. Define acceptance trials for surfaces, slopes, gaps, obstacles and water exposure before claiming terrain coverage.
- Use one independent power module per motor. Target a factory-assembled 850 mAh standard 3S LiPo in each module to distribute mass along the body. There are 13 bodies and 12 motors, hence 12 motor packs. The head electronics supply remains open.
- Provide one tail charging socket. On connection, charge the tail motor pack first and advance automatically, one pack at a time, through IDs 12 to 1.
- Add a tail touchscreen for local control, monitoring and diagnostics. The owner favors a broad feature set. The screen, its mounting and the functions below are still at the requirements stage.

## Existing hardware and CAD

The owner has the 12 V ST3215, Waveshare bus servo driver with ESP32, and a second ESP32 as transmitter. Odd motor IDs are pitch, even IDs yaw. The saved calibrated joint bounds are about ±110°, and shared gait amplitude and bias have a separate 90° cap. The latest 12-motor receiver installation and powered 12-of-12 check remain unconfirmed. Use the [handoff](../GEN3_HANDOFF.md), [live map](../../generations/gen3-experimental-3d/joint_map.json) and [upgrade record](../hardware/12_MOTOR_UPGRADE.md) for operating settings.

The documented SolidWorks prototype has ten joints. Its dashboard extension clones two mid modules. The prototype has 58.37 mm joint spacing and a Ø36 × 20.5 mm nose bay. A square-cornered 22 × 30 mm proposed board needs 37.2 mm across its diagonal before fit clearance. The rear servo case boss also interferes with fork insertion by 0.55 mm. In one old sweep, all yaw joints at +60° brought the head into the tail. For the new assembly, check individual travel and whole-body poses with batteries, connected plugs, sensing pads and the harness installed. Keep pouches entirely within rigid, protected space. [CAD assessment](../../generations/gen3-experimental-3d/old%20one/cad/segments_v1/reports/feasibility.md) · [Pose sweeps](../../generations/gen3-experimental-3d/old%20one/cad/segments_v1/reports/sweep_poses.csv)

## Sensors and terrain

| Location | Planned measurement or addition | Packaging and control implications |
|---|---|---|
| Head | Forward VL53L5CX depth grid, downward VL53L4CD edge range and optional camera | Removable nose insert with separate optical paths. Verify sightlines throughout head pitch, edge look-ahead versus stopping distance, camera mass and video latency. |
| All 13 bodies | One LSM6DSV16X IMU and two belly force pads per body, 26 pads total | Rigid, keyed IMU mount. The repeated middle shells rotate in 90° increments. Index replaceable pads to physical down in neutral and record sensor orientation. |
| Selected middle bodies | Proposed flush left/right contact strips and replaceable grip sleeves | Detect a trailing segment pressing against an obstacle after the head clears it. Evaluate on a single instrumented pitch–yaw pair first. |
| Joints | Servo position, speed and load; voltage and temperature in stopped diagnostics | Distinguish actual feedback, optional device capabilities and stale readings. Servo temperature and load do not measure pack temperature and current. |
| Power modules | Pack voltage, local current and pack-mounted temperature sensing | The original plan used a tail INA228 and external-pack thermistor. Independent packs require local measurements for individual discharge monitoring. Tail input current remains useful during charging. Evaluate the planned CAN bus for reporting. |
| Lab and autonomy | Overhead camera with head/tail AprilTags; onboard localization if field operation requires it | Measure travel and slip independently. Joint angles describe shape; a waypoint controller also needs measured pose. Test roll, contact and traction on each target terrain. |

The distributed sensor boards, CAN harness, sensors and safety interlocks are proposals. The [original sensor plan](../ideas/gen3-sensor-plan.md), [CAD packaging note](../research/gen3-sensor-cad-packaging.md) and [autonomy research](../research/snake-autonomy-sensing.md) give the component details and evidence.

## Battery selection and runtime

The 12 V ST3215 is specified at 10 kgf·cm rated load and 30 kgf·cm stall torque. Current is 0.2 A unloaded, 0.9 A rated and 2.7 A stalled. Standard 3S LiPo is 11.1 V nominal and 12.6 V fully charged. Check the driver supply separately because Waveshare lists 6–12 V at board VIN. For each motor, screen candidate packs for at least 3 A continuous before accounting for electronics and actual duty. Keep each positive motor feed local, including at servo daisy-chain connectors. Resolve shared signal reference, module protection, charging and whole-robot stop in the electrical design. [Servo](https://docs.waveshare.com/ST3215_Servo) · [Driver](https://docs.waveshare.com/Servo_Driver_with_ESP32) · [Distributed power research and COBRA precedent](../research/gen3-distributed-battery-options.md)

- Three Robu WLY-102535 950 mAh protected cells in series were rejected. Series connection preserves the 0.95 A continuous rating. The PCM overcurrent threshold of 3–4.5 A can exceed the motor stall current. [Cell datasheet](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2022/11/17-1356587-Model-102535-3.7V-950mAh-Micro-LiPo-1.pdf)
- The Bonka 300 mAh 3S 75C XT30 pack was a compact reference at 50 × 17 × 18 mm and 30 g. Its estimated runtime was too short for the owner. Those dimensions and mass apply only to the 300 mAh model. [Product listing](https://www.tntecomp.com/products/bonka-11-1v-300mah-75c-3s-lipo-battery)
- The chosen capacity target is 850 mAh. At 80% usable capacity, 0.68 Ah gives about 45 minutes at 0.9 A average or 82 minutes at 0.5 A. The first depleted module limits the mission. Every additional 10 g per pack adds 120 g across the robot. Exact SKU, dimensions, protection, mass, charge rating and actual gait current remain open. External tether power remains a useful development baseline.

## Tail charging

Two architectures support the same user experience. Choose after identifying the lab charger.

1. **Local chargers.** A tail DC input feeds a shared charging supply. Each pack has a local 3S balance charger with enable and completion/fault signals. Only one is enabled at a time.
2. **External lab balance charger.** The lab has a 3S charger described as capable of 3 A. A selector would need to connect one pack’s required power and balance connections, with the previous pack fully disconnected before selecting the next. Confirm charger model, adjustable settings, wiring compatibility with shared robot grounds, completion detection and restart behavior before designing the socket. A two-pin port alone cannot carry cell-balance connections for this architecture.

Proposed sequence: inserting the plug disables motion and keeps supervision powered. Select ID 12, verify the pack, balance-charge to confirmed completion, disconnect it and advance toward ID 1. Pause on a missing pack, charger fault or lost status and identify the segment. Show “all charged” only after all twelve report completion.

At 850 mAh, 1C is 0.85 A. Use the selected battery’s published charge rating; 3 A would be about 3.53C. With 80% capacity to replace in every pack, charging twelve sequentially at 0.85 A takes at least 9.6 hours before taper and balancing. Overnight charging is a design trade-off. [LiPo charging guidance](https://gensace.de/pages/lipo-battery-guide)

## Tail touchscreen and control

| Screen | Proposed functions |
|---|---|
| Body overview | Tap any joint on a head-to-tail diagram. See axis, command, measured angle, tracking error, active controller, stale data and faults. |
| Manual | Select and jog one joint, enter a target, combine joints into poses and take over from autonomy. Coordinate command ownership with the transmitter. |
| Autonomy | Select, start or pause a mission. Show localization status and why motion stopped. |
| Power and charge | Show all 12 pack voltages, currents and temperatures, lowest pack, active charging ID, queue, completed modules and faults. Distinguish measured values from estimates. |
| Diagnostics | Inspect servo feedback, sensor freshness and communication faults with the robot stationary. |

A recessed rear face is a candidate location. Check actual board, cable, connector, tool and touchscreen access with the charging plug inserted. Preserve a physical stop accessible independently of the screen. Decide whether continuous driving from the tail is required, which electronics power the screen when charging, and how to handle a depleted module. No screen size, waterproofing rating or display processor has been selected.

## Decisions before releasing CAD

Select the exact 850 mAh pack and capture its occupied volume including both leads, mount and protection. Confirm permissible diameter, screen envelope and operator access. Identify the lab charger and charging architecture. Validate a representative pitch–yaw pair at ±120° with harness and battery in place. Check full-body collisions, mass, lifting torque, heat, gait current and runtime. Agree terrain trials and the required localization environment. These are open verification items, not completed tests.
