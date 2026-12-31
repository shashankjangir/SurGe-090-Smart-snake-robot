# Gen 3 bench measurements

The MuJoCo model uses [robot_params.json](../../generations/gen3-experimental-3d/robot_params.json). Each value
there has a status: `measured`, `fitted`, `datasheet` or `estimate`. This page is for replacing the estimates.
After each one, change its `value`, set `status` to `measured` and describe how in `source`.

Changing any value makes old policies unusable, so take all measurements before a long training run.

## With the battery disconnected

| Measure | How | Result |
| --- | --- | --- |
| Head mass (kg) | Kitchen scale | |
| Mid segment mass (kg) | Weigh one with its servo and wires | |
| Tail mass (kg) | Include the controller board | |
| Whole robot (kg) | Check that the parts add up. The model assumes 2.67 kg | |
| Servo label | Must say ST3215, not the 7.4 V or HS version | |

**Floor friction.** Lay a straight, unpowered segment on a board covered with the floor material. Tilt the board
until the segment slides and note the angle. Friction is `tan(angle)`. Repeat three times lengthways and three
times sideways. The model needs one number, so tell the simulation work if the two differ by more than 20%.

| Surface | Angles lengthways | Angles sideways | tan(average) |
| --- | --- | --- | --- |
| Tile | | | |
| Wood | | | |
| Concrete | | | |
| Carpet | | | |

## With power

Read the [handoff](../GEN3_HANDOFF.md) first: all 12 servos must reply, joint signs must be confirmed, and the
receiver firmware must match 12 motors. No fuses are recorded as installed; fit them before loaded tests.

1. **Battery voltage under load:** record the lowest voltage during a run. This replaces `supply_voltage`.
2. **Travel:** film from above with a tape measure in view. Run each gait three times on two floors.

| Gait | Floor | Repeat | Travel (cm) | Direction | Heading change (°) | Tipped? | Run file |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sidewinding | | 1 | | | | | |
| Caterpillar | | 1 | | | | | |
| Lateral undulation | | 1 | | | | | |

The travel runs decide whether the simulator can be trusted. Joint tracking already passes: 2.1° RMS on 11 hidden
runs, from `tools/fit_servo.py`. Distance, heading and tipping have not been compared with the robot.
