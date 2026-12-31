# Gen 3 segments v2: head, middle and tail

**Prototype. Measure the real parts and test one printed joint before printing the set.** The reasons behind the sizes
are in the [segment design](../../../../docs/ideas/gen3-segment-design.md).

| File | Print | Part |
| --- | --- | --- |
| `STEP/middle.step` | 11 | Servo, battery and boards, with a fork for the next servo |
| `STEP/head.step` | 1 | Fork for servo 1, cell, boards, open front for the sensor nose |
| `STEP/tail.step` | 1 | Servo 12, battery and driver board, open rear for a cap |

`segments.py` makes all three. The battery doors, board cover, sensor nose, tail cap and charging socket are not drawn.

## Full snake with moving joints

`STEP/full_snake.step` is the whole straight robot: head, 11 middles, tail, 12 servos, the driver board, the camera board
and both distance sensors. STEP files cannot store moving joints.

**To get moving joints in SolidWorks**, with the licence working:

1. Close any open SolidWorks files.
2. Double-click `assembly/Build_in_SolidWorks.cmd` and leave the mouse alone until it says DONE.
3. Open `assembly/solidworks/FULL_SNAKE.SLDASM` and drag any segment. The head is fixed. Each joint stops at 120 degrees
   either way.

The mates are named by servo: `ID01_PITCH_axis`, `ID01_PITCH_centre` and `ID01_PITCH_stop_120`, up to `ID12_YAW`. To see
clashes while dragging, use **Move Component > Collision Detection**. The builder was compiled against SolidWorks 2026
but has **not been run yet**, because the licence was not available.

**If the builder fails**, open `full_snake.step`. Treat each `link_...` as one rigid sub-assembly and fix `link_head`. For
each joint, add a **concentric** mate between a horn disc and the next link's servo output, and a **coincident** mate
between one horn face and the matching servo face. Keep the distance the parts already have.

| Bought part | Source of its shape |
| --- | --- |
| ST3215 and driver board | Waveshare files already in `cad/` |
| VL53L5CX and VL53L4CD boards | [Pololu 3417](https://www.pololu.com/product/3417/resources), [Pololu 3692](https://www.pololu.com/product/3692/resources) |
| Camera board | [Seeed XIAO ESP32-S3 Sense](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) |

Left out because no maker's 3D file was found: XIAO ESP32-C3, IMU, pressure pads, CAN module, regulator, protection board
and batteries. Screws are also left out. The sensors stand at their planned places, but the nose that holds them is not
drawn.

**Joint directions:** at every pitch joint, the servo now faces the same way, ID 1 included. Check every joint sign in
`joint_map.json` again before powering this body.

## Servo screws

Positions come from Waveshare's `ST3215.step`, not from a real servo.

| Where | Screw | Position |
| --- | --- | --- |
| Servo case, 4 per servo | 2 × 4 mm self-tapping, about 1.4 mm into the case | 8.3 and 29.0 mm behind the horn axis, 10.25 mm either side |
| Each horn, 4 per side | M3 × 8, about 2.1 mm into the horn | 14 mm circle, in line with and across the body |

- A longer M3 screw would hit the servo case. The rear horn is only 2.2 mm thick there.
- The case holes are only 1.6 mm deep in Waveshare's file. Check the real depth; a longer screw may be possible.
- Set the servo to centre (2048) before fitting the fork, so the horn holes line up.
- Slide the servo in from the front, far end first, with both plugs already fitted.
- Leave out the rear horn screws if the rear disc does not turn freely on the real servo.

## Printing

PETG, standing on the front end with the fork arms up. All three need supports, mainly under the widening neck and the
closed end of the battery bay.

## Rebuild and check

```powershell
cad run segments.py
```

`checks/fit.py` tests the STEP files against the real servo model: `servo`, `boards`, `fault`, or
`sweep middle middle 1`. `checks/shell.py` looks for unplanned holes. Both need a Python with build123d.
