# Gen 3 new body: decisions and parts

26 December 2026. This is a plan. Nothing has been bought, drawn, built or flashed. It replaces the open battery and
sensor choices in the [research note](../research/gen3-sensors-power-body-plan.md); the reasoning is still there.

**[est]** marks an estimate. **[check]** marks something to confirm before ordering.

## Decided by the owner

| Item | Decision |
| --- | --- |
| Motor batteries | 12 × Bonka 3S 11.1 V 300 mAh 75C, one in each motor segment |
| Head battery | A smaller one, because the head has no motor |
| Sensors | Simple version, 30 December 2026: one IMU, two distance sensors and the camera in the head. The motors give the rest |
| Computer | Raspberry Pi runs the robot by ESP-NOW; the lab PC trains |
| Head camera | Yes, ESP32-compatible |
| Overhead camera | The Raspberry Pi camera already owned, on its own Raspberry Pi outside the snake |
| Budget | The lab buys the parts, so cost is not the main limit |
| Joint travel | ±120° |

The [segment design](gen3-segment-design.md) gives the sizes: Ø64 mm and 106 mm between joints. Still open: tail
touchscreen and one-socket tail charging.

## What goes in each segment

| Segment | Contents |
| --- | --- |
| Head | 1S battery, fuse, protection and switch; XIAO ESP32-S3 Sense with camera, IMU, VL53L5CX, VL53L4CD |
| 11 middle segments | Servo, Bonka pack, fuse, 3S protection, cut-off switch |
| Tail | Same as a middle segment, plus the servo driver, its 8 V converter and the STOP button |

The [power plan](../hardware/new_body_power_plan.svg) shows the wiring. The body still has seats for the pads, IMUs and
boards of the first plan; they can stay empty.

## Head battery

One 1S 3.7 V 600 mAh 25C LiPo: 40 × 25 × 8 mm, 18 g, against 50 × 17 × 18 mm and 30 g for the Bonka. The XIAO boards
run directly from a single cell, so the head needs no 5 V regulator.

- Head load about 1.5 W **[est]**, so about 70 minutes at 80 % use **[est]**. The motor packs give about 29 minutes at
  0.5 A per motor **[est]**.
- The listing shows no protection circuit. Add a 1S protection board and a fuse.
- Charge the cell on a charger, not through the board's USB socket.
- This only suits the XIAO camera board. An ESP32-CAM needs a steady 5 V, so it would also need a boost converter.

## Shopping list

Shop pages were read on 26 December 2026 unless marked. Stock labels can be wrong.

| Part | Buy | Unit ₹ | Stock shown | Seller |
| --- | --- | --- | --- | --- |
| Bonka 3S 300 mAh 75C | 14 | 999 | In stock | [Nanocomponent](https://nanocomponent.in/product/bonka-11-1v-300mah-75c-3s-lipo-battery/) |
| Head cell, 1S 600 mAh 25C | 2 | 587 | In stock | [Fab.to.Lab](https://www.fabtolab.com/lipo-3.7v-1S), choose 600 mAh |
| 7Semi LSM6DSV16X IMU, 13 × 7 × 4.5 mm | 2 | 749 | 35 | [Evelta](https://evelta.com/7semi-lsm6dsv16x-6-axis-imu-accelerometer-gyroscope-qwiic/) |
| Pololu 3417 VL53L5CX, forward distance | 1 | 1,942 | In stock | [Fab.to.Lab](https://www.fabtolab.com/pololu-3417-vl53l5cx-time-flight-8-zone-distance-sensor-carrier-voltage-regulator-400cm-max) |
| Pololu 3692 VL53L4CD, downward distance | 1 | 1,320 | In stock | [Fab.to.Lab](https://www.fabtolab.com/pololu-3692-vl53l4cd-time-of-flight) |
| XIAO ESP32-S3 Sense camera board | 1 | 7,049 | In stock | [CRAZE](https://thecraze.in/products/seeed-studio-xiao-esp32-s3-sense-development-board-for-aiot-projects) |
| 3S protection board | 14 | 58 | 1,428 | [QuartzComponents](https://quartzcomponents.com/collections/all/products/3s-10amps-battery-protection-module) |

Total about **₹27,800** instead of ₹56,000, without shipping. Two spare packs, one spare IMU and one spare head cell are
included.

Not sourced yet: an adjustable converter set to 8 V for the driver board, fuses, 12 cut-off switches, STOP button, 1S protection board, wire, connectors and a LiPo balance charger.

### Notes on the parts

- **Camera board:** Robu, element14, Probots, Hubtronics and Compo India had none. CRAZE's price is far above
  element14's usual ₹1,295, so ask element14 for a restock date first. A search result also showed Amazon.in at about
  ₹4,808. Fallback: [ESP32-CAM with OV5640](https://probots.co.in/esp32-cam-development-board-wifi-bluetooth-ov5640-camera.html),
  ₹1,199, in stock, 27 × 40 mm and 5 V only.
- **3S protection boards** are made for 18650 cells and usually cut off at about 2.5 to 2.7 V per cell, which is too
  low for LiPo. Software must stop the robot earlier, at about 3.4 V per cell (10.2 V per pack).
- **Bonka packs:** buy two, measure and load-test them, then buy the rest from one batch.

## Sizes for the CAD

| Part | Size to model |
| --- | --- |
| ST3215 servo | 45.22 × 24.72 × 35 mm, 37.25 mm across the horns |
| Bonka pack | 50 × 17 × 18 mm plus XT30 and balance leads |
| Head cell | 40 × 25 × 8 mm plus leads |
| IMU board | 13 × 7 × 4.5 mm |
| XIAO ESP32-C3 | 21 × 17.8 mm; height **[check]** |
| Camera board | 21 × 17.8 × 15 mm |
| VL53L5CX board | 13 × 18 × 2 mm plus pins |
| Pressure pad | 18 mm circle, 12.7 mm active, 60 mm total length |
| 3S protection board | about 50 × 16 × 2 mm, from a similar board **[check]** |
| CAN module, regulator, VL53L4CD board | Measure on arrival **[check]** |

Loose modules take more room than one custom board. Draw the first pair around modules; a single custom board per
segment can follow once the wiring works.

Points the CAD must respect:

- The old middle bodies alternate by 90° turns. The pads must always face the floor, so the pad seat needs two
  positions, or pitch and yaw segments need their own shells.
- The IMU sits on a rigid screwed seat, with its direction marked.
- Every pack must come out without removing the servo, with nothing sharp near it.
