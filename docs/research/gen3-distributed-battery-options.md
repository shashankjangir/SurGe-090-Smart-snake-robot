# Gen 3 onboard battery options

The current baseline is an external 3S 2200 mAh LiPo on long leads. The owner last reported that fuses were absent, and the all-joint diagnostic following the wiring repair is outstanding. The existing split-bus proposal distributes one source to joint pairs. Six independently powered pairs would be a different circuit. [Hardware record](../hardware/README.md) · [12-motor upgrade](../hardware/12_MOTOR_UPGRADE.md)

## Electrical limits

Waveshare lists the 12 V ST3215 (SKU 22414) at 6–12.6 V, with 0.20 A no-load, 0.90 A rated and 2.7 A stall current. At 12 V, rated load is 10 kgf·cm and stall torque is 30 kgf·cm. Twelve times rated current gives 10.8 A and twelve simultaneous stalls give 32.4 A by arithmetic. Measure actual gait current and peaks before sizing a pack or predicting runtime. [Servo specifications](https://docs.waveshare.com/ST3215_Servo)

The Servo Driver with ESP32 overview specifies 6–12 V at VIN. The servo web guide permits up to 12.6 V at the jack and gives the board a 5 A maximum. A fully charged conventional 3S LiPo reaches 12.6 V. Use the lower published VIN ceiling pending revision-specific confirmation, and keep aggregate motor current out of the board's power path in any candidate distributed design. [Board specification](https://docs.waveshare.com/Servo_Driver_with_ESP32) · [Waveshare wiring guide](https://docs.waveshare.com/ST3215_Servo/Web-Use)

## Packaging choices

| Architecture | Consequence for this robot |
|---|---|
| External pack and tether | Retains the lightest moving body for clearance and current measurements. Lead drag affects gait comparisons, and long leads add voltage drop. |
| Individual cells distributed as one series pack | A conventional single lithium-polymer cell cannot directly drive this servo. A distributed 3S string needs full pack current through each inter-cell link and cell-level balance monitoring across moving joints. A damaged interconnect disables the string. |
| Complete packs feeding separate zones | A pack can serve neighboring joints where space permits. Keep zone positives separate, including the servo-cable positive and board power feed. The single-ended TTL data path needs a common ground reference. Each pack needs fault protection, charge access and a way to disconnect it. A whole-body stop must account for every powered zone. |

COBRA demonstrates the third architecture at one actuator per body module. Its builders report an 850 mAh 4S pack, a regulator and a Dynamixel actuator in each representative module. This establishes that local power can work in an articulated snake. Its pack size and rail voltage apply to its own mechanism. [COBRA hardware design, §2 and Fig. 3](https://doi.org/10.1002/aisy.202500352)

## Measurements that decide the choice

Preserve the round shell and require ±120° mechanical clearance at each joint, including compounded adjacent pitch and yaw. The saved Gen 3 map is approximately ±110° and the shared gait cap is 90°. Use CAD sweeps and unpowered fit checks for the new envelope. Include pack retention, connector removal and cable bending in those sweeps. [Current handoff](../GEN3_HANDOFF.md) · [Joint map](../../generations/gen3-experimental-3d/joint_map.json)

Record usable cavity dimensions, installed pack mass and position, peak current, mean power and minimum voltage at the farthest servo. Compare manual and autonomous duty cycles, including onboard compute and sensors for autonomy. Runtime depends on usable watt-hours divided by measured mean watts. For independent zones, the first zone to reach cutoff limits the mission. Pack count, cell format, runtime and hardware fit remain open.
