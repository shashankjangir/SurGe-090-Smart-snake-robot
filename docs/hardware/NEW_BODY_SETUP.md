# Setting up the new Ø64 mm body on the real robot

27 December 2026. The simulation, training and dashboard now use this body. The real robot has not been built, and no
firmware or calibration was changed.

**Stop first: `joint_map.json` still holds the old body's calibration, marked `calibrated: true`.** The dashboard will
therefore allow hardware runs with directions that are probably wrong for the new body. Set it to `false` before the
first power-up, and back to `true` only after step 5.

The [power plan drawing](new_body_power_plan.svg) shows how every battery, servo, board and sensor connects. It is a draft.
The [head and Raspberry Pi guide](SENSOR_SETUP.md) covers the head board, its program and the dashboard's Sensors page.

## Joint directions to expect

The motors are mounted differently. If the old robot was built as its CAD shows, these signs change:

| IDs | Saved now | Expected on the new body |
| --- | --- | --- |
| 1 | +1 | **−1** |
| 3, 5, 7, 9, 11 | −1 | −1 |
| 2, 4, 6, 8, 10, 12 | +1 | **−1** |

This comes from the drawings only. The jog test in step 5 decides.

## Order of work

1. **Print one middle and one tail**, then follow the checks in the
   [CAD guide](../../generations/gen3-experimental-3d/cad/segments_v2/README.md). Turn that one joint by hand to both ends.
2. **Weigh** the head, one middle and the tail with their parts inside. Put the weights in `robot_params.json`; see the
   [bench sheet](../gen3/BENCH_MEASUREMENTS.md). Do this before a long training run, because it makes earlier policies
   unusable.
3. **Fit fuses.** None are recorded on the present robot.
4. **Install the 12-motor receiver firmware** if it is not on the board yet, following the
   [upgrade note](12_MOTOR_UPGRADE.md). Check that all 12 servos reply with torque off.
5. **Set the calibration again**, with the robot held up and `calibrated: false`: set each servo to 2048 before fitting its
   fork, check the straight shape, then jog each ID by a few counts. Positive pitch and yaw must match the simulation.
   Correct the sign where they do not.
6. **Dry run, then 5°**, supported and with Stop in reach. Raise the angle slowly.

## Limits

- Software, joint map and firmware source now stop at **±120°**, exactly what the body clears in CAD, so there is no margin.
  Turn one printed joint by hand to both ends before powering it. If it touches earlier, lower that joint's limits in the map.
- The motors can hold up the head and two middles for long. Do not lift more in the first tests.
- Never hold the robot by one end.
