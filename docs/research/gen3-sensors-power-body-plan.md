# Gen 3: sensors, a battery in every segment, new body and new training

Researched 26 December 2026. Nothing was bought, built, flashed or moved. This builds on the
[sensor plan](../ideas/gen3-sensor-plan.md) (7 November), the
[body decisions](../gen3/BODY_DECISIONS_2026-11-23.md) (23 November),
[battery options](gen3-distributed-battery-options.md), [CAD packaging](gen3-sensor-cad-packaging.md)
and [sensing research](snake-autonomy-sensing.md).

Labels: **[est]** my estimate or calculation from assumed values. **[snippet]** price or fact seen only in a
search result, not on the page itself. **[unverified]** not checked.

Battery and sensor choices were settled later on 26 December. The [body plan](../ideas/gen3-body-plan.md) has the
current decisions and parts list, and wins where the two differ.

## Summary

- **The body has 13 segments and 12 motors:** a head with no motor, 11 identical mid bodies and a tail
  ([CAD model](../../generations/gen3-experimental-3d/backend/web_dashboard/static/models/gen3-cad.json)).
  "A battery in every segment" is 12 motor packs (23 November decision) or 13 if the head gets its own.
- **Do not finish all the sensors before all other work.** Only the final, sensor-using training needs the sensors.
  CAD, mass measurement, the simulator and a three-node bench test can run at the same time.
- **The biggest risk is weight, not sensors.** With a 3S 850 mAh pack in every motor segment, the pitch motors
  can lift only about 3 segments at their rated load, against about 5 today **[est]**.
- **Ø57 mm cannot take the pack beside the servo.** The new body must be wider (about Ø76 mm) or much longer
  **[est]**. Choose this before drawing anything.
- **Use one small controller and one IMU per segment, joined by CAN.** This keeps the existing plan.

## Decisions needed from the owner

1. **Packs:** 12 (one per motor, the 23 November choice), 6 (one per pitch + yaw pair) or 4? I recommend deciding
   after weighing one finished segment. 6 halves the battery weight.
2. **Head:** its own small pack, or fed from the first mid segment's pack?
3. **Body shape:** wider or longer? What is the largest diameter and total length you accept?
4. **IMUs:** board space in all 13 segments, but fit 3 first (recommended), or buy all 13 now?
5. **Charging:** start by unplugging packs and charging them on a balance charger (recommended), and add the
   single tail charging socket later?
6. **Custom circuit boards or ready-made modules** for the full build?

## 1. The existing sensor plan, and where it differs

The 7 November plan: an LSM6DSV16X IMU and two belly force sensors in all 13 bodies; a VL53L5CX (8×8 distance
grid) and a VL53L4CD (edge/drop) in the head; one segment board per body (ESP32-C3) on a CAN bus; a tail hub
(ESP32-S3) sending to the PC; an overhead camera with AprilTags; optional head camera.

| Topic | Older position | Today's request / newer decision | What to do |
| --- | --- | --- | --- |
| Battery | 7 Nov: one external 3S 2200 mAh | 23 Nov: one 850 mAh 3S per motor. Today: every segment | 23 Nov and today agree. Drop the 7 Nov power section |
| 12 V line through joints, fuses on 6 boards | 7 Nov | Not needed with local packs | Each module gets its own fuse, switch and monitor |
| Tail INA228 and pack thermistor | 7 Nov | Cannot see 12 separate packs | Voltage, current and temperature per module |
| Head camera | "Don't buy it in the first order" | Camera wanted | Plan it now, buy after the sensor bus works |
| Force pads (26) | All bodies | Not mentioned today | Keep the pockets; fit two on one segment first |
| Tail touchscreen, sequential tail charging | 23 Nov | Not mentioned today | Still open; reserve space |
| Body | 7 Nov: ±120° around Ø57 mm | Current body cannot hold the parts | Diameter and length are open |
| CAD generator | [segments_v1](../../generations/gen3-experimental-3d/old%20one/cad/segments_v1/README.md): 10 joints, ±90° | 12 joints, ±120° | New design; reuse only the servo and fork geometry |

The 7 November cost estimate and the parts availability in it were not price-checked. Section 8 replaces only the
rows it has evidence for.

## 2. IMU in every segment

**Is one needed in every segment?** Not for control at first. Each servo already reports its angle
(4096 counts per turn, [Waveshare](https://www.waveshare.com/st3215-servo.htm)), so one IMU plus the joint angles
gives every segment's tilt by calculation. Errors add up along the chain: gear backlash is up to 0.5° per joint
([Waveshare](https://docs.waveshare.com/ST3215_Servo)), plus flex in printed parts. **[est]** Three IMUs (head,
middle, tail) cover control and checking. Thirteen add direct detection of bumps, twisting and lost contact. Your
request is all 13; design all boards for it and fill them in stages.

**Which chip**

| Part | Why / why not | Price seen |
| --- | --- | --- |
| LSM6DSV16X (recommended) | 6-axis; computes orientation on the chip (SFLP, 15–480 Hz [snippet, [Zephyr binding](https://docs.zephyrproject.org/latest/build/dts/api/bindings/sensor/st,lsm6dsv16x-i2c.html)]); 0.65 mA ([datasheet](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf)) | ₹749 to ₹2,838 |
| BNO086 | Also computes orientation; dearer | ₹2,354 |
| MPU6050 | Already used in [`sensor_gen2_1.cpp`](../../generations/gen3-experimental-3d/firmware/sensor_gen2_1/sensor_gen2_1.cpp); fine for a bench test only. The code itself notes clone parts | owned? [unverified] |

**Wiring**

| Method | Verdict |
| --- | --- |
| All IMUs on one I2C bus | No. The LSM6DSV16X has only two addresses, 0x6A and 0x6B ([datasheet](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf)). Multiplexers would fix that, but I2C is limited to 400 pF of wiring ([NXP UM10204](https://www.nxp.com/documents/user_manual/UM10204.pdf)) and this is about 1 m of cable through motor noise |
| SPI to one controller | No. A select wire per IMU through every joint |
| **Microcontroller per segment + CAN** | **Yes.** Two signal wires for any number of segments. The ESP32-C3 has a CAN (TWAI) controller and needs an external transceiver ([Espressif](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/twai.html)). Put 120 Ω at both ends only |

**Sample rate [est].** Read each IMU at 100 to 200 Hz on its board; send to the hub at 100 Hz and to the PC at
50 Hz. With 13 nodes sending two 8-byte CAN frames at 100 Hz, a 1 Mbit/s bus is about 34 % used (17 % at 50 Hz).

**Radio fit**

- ESP-NOW carries 250 bytes per packet (version 2.0: 1470, but older devices are limited)
  ([Espressif](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/network/esp_now.html)).
- 13 × (orientation 6 B + gyro 6 B + status 4 B) + 8 B header = 216 bytes **[est]**. One packet, if binary.
- The current [receiver](../../generations/gen3-experimental-3d/firmware/receiver_gen2_1/receiver_gen2_1.cpp) and
  [transmitter](../../generations/gen3-experimental-3d/firmware/transmitter_gen2_1/transmitter_gen2_1.cpp) drop
  non-printable bytes, and the 12-joint telemetry line already uses up to about 230 of the 250 bytes **[est]**.
  So sensor data needs its **own sender and packet** and a binary path on the laptop side.
- At the default 1 Mbit/s ESP-NOW rate, a full packet takes about 3 ms, so 50 per second is about 15 % of air
  time **[est]**. Measure command and STOP delay with it running.

**Calibration.** (1) Once per board on the bench: accelerometer in six positions. (2) Every power-on: keep still
2 s and record gyro bias. (3) After assembly: lay the snake straight and flat, then rolled 90°, and store each
board's mounting rotation (mid bodies repeat at 90° steps). There is no magnetometer, so heading drifts; get
absolute heading from the overhead camera.

## 3. Distance sensor and camera

| Need | Choice | Notes |
| --- | --- | --- |
| Obstacles ahead | VL53L5CX in the nose | Up to 4 m; 8×8 zones at up to 15 Hz ([ST guide](https://www.st.com/resource/en/user_manual/um2884-a-guide-to-using-the-vl53l5cx-multizone-timeofflight-ranging-sensor-with-a-wide-field-of-view-ultra-lite-driver-uld-stmicroelectronics.pdf), [snippet]). 2 to 400 cm ([datasheet](https://www.st.com/resource/en/datasheet/vl53l5cx.pdf)) |
| Edge or step | VL53L4CD on the chin, angled down | Follows the existing plan |
| Live view | XIAO ESP32-S3 Sense in the head | 21 × 17.8 × 15 mm; about 140 mA average and 347 mA peak at 5 V in a capture demo ([Seeed](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/), [snippet]). Camera chip varies by batch |
| Position and travel | USB webcam above the floor + AprilTags | No added weight or radio. The current trained policy needs this |

**Keeping video away from control.** The head camera is a separate radio. Do not send video through the servo
receiver or over ESP-NOW. Stream it over Wi-Fi to the laptop on a different channel (control is on channel 1;
use 6 or 11), with the USB transmitter still handling commands. Both are still 2.4 GHz, so **test STOP delay with
video on and off** before trusting it. A USB webcam overhead has none of this problem. Start there.

## 4. A battery in every segment

### Safety first

- Hobby LiPo packs have **no protection circuit**. Each module needs a fuse, a way to switch off, and voltage,
  current and temperature monitoring with cut-off.
- **Never join packs in series across joints.** One broken link or one weak pack affects all, and balance wires
  would have to cross every joint.
- **Do not wire unequal packs in parallel.** Keep each pack's positive wire separate. Only ground, the servo signal
  and CAN are shared.
- Charge at 1C or less (0.85 A), balanced, supervised, outside the printed body at first
  ([Gens Ace/Tattu manual](https://www.genstattu.com/content/instock/Lipo-Manual.pdf), [snippet]). Retire swollen
  or damaged packs. Keep pouches in rigid space where no joint can pinch them.
- Unbranded or relabelled cells may not meet their printed capacity or current rating. Buy named packs, then weigh
  and capacity-test each one.
- 12 packs hold about **113 Wh**, against 24 Wh today. That is much more energy in a fire.

### Electrical limits

ST3215 12 V: 6 to 12.6 V; 0.2 A no load, 0.9 A rated, **2.7 A stall**; 10 kg·cm rated, 30 kg·cm stall
([Waveshare](https://docs.waveshare.com/ST3215_Servo)). A full 3S pack is exactly 12.6 V, so there is no margin
for voltage pushed back by a braking motor **[unverified]**. Check the label: the 7.4 V variant must not get 3S.
The driver board takes only 6 to 12 V ([Waveshare](https://docs.waveshare.com/Servo_Driver_with_ESP32)); feed it
through a regulator.

### Layouts

| Layout | Battery weight at 71 g each | Capacity | Runtime at 0.5 A per servo **[est]** | Comment |
| --- | --- | --- | --- | --- |
| 1 pack, 2200 mAh (today) | about 180 g | 24 Wh | about 18 min | Lightest; long leads |
| 4 packs, 3 servos each | 284 g | 38 Wh | about 27 min | Least even; feeds cross joints |
| 6 packs, pitch + yaw pair | 426 g | 57 Wh | about 41 min | **Good compromise**; other 6 segments hold electronics |
| **12 packs** (owner choice) | 852 g | 113 Wh | about 82 min | Most even, heaviest, 12 to charge |

Runtime assumes 80 % of 850 mAh and ignores losses. Real gait current has not been measured.

### Per module

```
3S pack + balance lead ─ fuse (about 5 A) ─ switch (MOSFET) ─ current/voltage monitor ─ servo +V
                                                                   └ small 3.3 V regulator ─ segment board
Between segments: servo signal, GND, CAN-H, CAN-L, and one "enable" wire
```

- **Break the +V wire** in the servo chain lead between modules, or packs will be tied together.
- **Fail-safe stop [proposal]:** every module's switch stays on only while the enable wire is held by the tail.
  A stop button, a broken wire or lost controller turns all modules off. Software STOP stays as it is.
- A segment board drawing about 30 mA **[est]** would empty an 850 mAh pack in about a day. The switch must also
  cut the board, or the pack must be unplugged.
- **Wire and connectors:** 22 AWG or thicker is enough for one servo **[est]**. The servo plug is a 5264-3P
  ([FAQ](https://docs.waveshare.com/ST3215_Servo/FAQ)); a Molex Mini-SPOX sheet that lists the 5264
  housing gives 3 A per pin at 22 AWG
  [snippet, [Molex](https://www.molex.com/content/dam/molex/molex-dot-com/zh_cn/pdf/datasheets/987651-9177.pdf)],
  and the fitted plug may be a copy. Two servos stalled (5.4 A) exceed it, so a shared pack must feed each servo
  by its own lead. XT30 is rated 15 A ([Pimoroni](https://shop.pimoroni.com/products/amass-xt30-connector)).
- A 25C 850 mAh pack is rated about 21 A, ample for one servo if the label is honest.
- **Charging:** 23 November asked for one tail socket charging pack 12, then 11, and so on. That means switching
  three balance connections plus power per pack, or a charger in every module. It is a circuit design job of its
  own. At 1C, twelve packs take at least 9.6 hours. Start with removable packs.

## 5. Added weight against motor torque

Method: hold the front of the snake straight out from pitch joint *n*, nothing else touching. Torque is
9.81 × (sum of each mass × its distance from the joint). Head mass at 16 mm + 58 mm × (n−1) from the joint; mid
bodies at 29 mm + 58 mm × k (scaled for longer bodies). Friction and acceleration are ignored, so real torque is
higher.

| Case | Head / mid mass, joint spacing | Robot mass, length | Joint 3 | Joint 5 | Joint 7 |
| --- | --- | --- | --- | --- | --- |
| Current model | 80 / 120 g, 58 mm | 1.57 kg, 0.77 m | 0.24 N·m | 0.74 | 1.52 |
| Wide body | 150 / 300 g, 65 mm | 3.8 kg, 0.84 m | 0.59 | 1.93 | 4.03 |
| Longer body | 150 / 260 g, 90 mm | 3.3 kg, 1.12 m | 0.74 | 2.38 | 4.94 |
| Longest body | 150 / 280 g, 128 mm | 3.6 kg, 1.54 m | 1.10 | 3.58 | 7.46 |

Limits: rated 0.98 N·m, stall 2.94 N·m at 12 V, about 2.7 N·m at 11.1 V. **[est]** A mid body is about 69 g servo
+ 71 g pack + 90 to 120 g shell + 30 g electronics and wiring.

- Rated load: today the motors can hold about 5 segments; with batteries about 3.
- Gaits that lift short waves may still work. Caterpillar and sidewinding with large lift need re-testing in
  simulation before the CAD is final. A servo near stall heats and draws 2.7 A.
- The 69 g servo figure comes from [`robot_params.json`](../../generations/gen3-experimental-3d/robot_params.json)
  (mid-body source note); Waveshare's pages I read give no weight, and DFRobot lists 55 g for its ST3215
  [snippet]. That file's 120 g mid mass is also less than its own parts (69 g servo + 71.5 cm³ of solid PETG =
  160 g). **Weigh a real segment first.**

## 6. CAD requirements for the new segment

**Parts to model** (outline sizes; add plugs and wire bends)

| Part | Size | Source |
| --- | --- | --- |
| ST3215 | 45.22 × 24.72 × 35 mm (37.25 mm across the horns) | [Waveshare wiki](https://www.waveshare.com/wiki/ST3215_Servo), [params.py](../../generations/gen3-experimental-3d/old%20one/cad/segments_v1/params.py) |
| 3S 850 mAh pack (example) | 65 × 20 × 30 mm, 71 g, plus XT30 and balance leads | [Indian Robo Store](https://indianrobostore.com/product/ovonic-850mah-25c-3s1p-lipo-battery-with-xt30u-plug-for-uav-drones) |
| Segment board | 22 × 30 mm proposed | [sensor plan](../ideas/gen3-sensor-plan.md) |
| LSM6DSV16X chip | 2.5 × 3.0 × 0.83 mm; SparkFun micro board 19.05 × 7.62 mm | [datasheet](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf), [SparkFun](https://sparkfun.com/products/21336) |
| VL53L5CX | chip 6.4 × 3.0 × 1.5 mm; Pololu board 13 × 18 × 2 mm | [ST](https://www.st.com/en/imaging-and-photonics-solutions/vl53l5cx.html), [Fabtolab](https://www.fabtolab.com/pololu-3417-vl53l5cx-time-flight-8-zone-distance-sensor-carrier-voltage-regulator-400cm-max) |
| Camera board | 21 × 17.8 × 15 mm | [Seeed](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) |

**Requirements**

1. 12 joints, odd pitch and even yaw; ±120° mechanical travel, including neighbouring joints bent together.
2. Pack in a rigid closed bay, padded, removable without unscrewing the servo, away from pinch points and screw
   tips, with vent path. Do not glue pouches.
3. **Fit choice [est]:** beside the servo, a 20 × 30 mm pack needs about Ø76 mm outside. Behind the servo it fits
   Ø57 mm but adds about 65 to 70 mm per segment. Smaller packs reduce both, and runtime.
4. Balance lead and main plug reachable from outside; service hatch; keyed connectors.
5. IMU on a rigid screwed seat near the body axis, axes marked, not on a lid.
6. Nose insert with separate openings for VL53L5CX, VL53L4CD and camera.
7. Belly force-pad pockets keyed to "down" in the straight pose.
8. Cable path for 5 to 6 wires per joint with a service loop, clipped both sides.
9. Room for fuse, switch and regulator, with airflow near the servo and regulator.
10. Tail: driver board, hub, stop button, space for touchscreen and charge socket.
11. Fix the old 0.55 mm rear-boss interference
    ([feasibility](../../generations/gen3-experimental-3d/old%20one/cad/segments_v1/reports/feasibility.md)).
12. Export head, mid and tail masses and joint offsets for the simulator.

Build one pitch + yaw pair first, with real pack and wires.

## 7. Training redesign

**What the current policy assumes** ([`goal_policy.py`](../../generations/gen3-experimental-3d/training/goal_policy.py),
[`goal_env.py`](../../generations/gen3-experimental-3d/training/goal_env.py))

| 71 inputs | Count |
| --- | --- |
| Joint angle, target minus angle, velocity, load, last correction (12 each) | 60 |
| Gait phase (sine, cosine) and 5 gait settings | 7 |
| Goal direction (2), distance, head-to-tail length | 4 |

17 outputs, 20 times a second. It assumes exact head and tail positions (overhead camera), all 12 servo readings
fresh every step, no sensor noise, and no IMU. Randomisation covers mass (0.8 to 1.25×), motor strength and delay.
Learned policies are currently refused on hardware.

**Changes**

1. **Body first:** new masses, spacing, radius and joint stops in `robot_params.json` and a new `gen3-cad.json`.
   Model the battery's off-centre position. [`model.py`](../../generations/gen3-experimental-3d/physics/model.py)
   uses one capsule per body. Any value change makes old policies unusable by design.
2. **New inputs [proposal]:** gravity direction and gyro for 3 IMUs (18 numbers) first, not all 13 (78). Add
   roll of the body to the reward. Later: a few pooled distance values, then pad contacts. Keep a switch per
   sensor so training can compare with and without.
3. **Sensor realism:** simulate at the real rates with noise, bias, drift, mounting error, 20 to 60 ms delay and
   dropped packets. Start the ranges as estimates; replace them with bench logs.
4. **Hide what hardware cannot measure** (world velocity, exact contacts). Keep the overhead-camera inputs only
   while the camera is used, with its noise and dropouts.
5. **Power:** lower available torque with pack voltage; penalise sustained torque above rated.
6. Bump the policy `VERSION` and retrain from zero; the lab PC's GPU path has not run on real NVIDIA hardware yet
   ([handoff](../GEN3_HANDOFF.md)).

**Sensors first, or training first?**

| Can start now | Needs sensor hardware first |
| --- | --- |
| Weighing, friction tilt tests ([bench list](../gen3/BENCH_MEASUREMENTS.md)) | Final noise and delay values |
| Torque study with heavier model; new CAD layout | Policy that reads IMUs on the real robot |
| Simulated IMU and distance inputs | Roll-stop threshold (from logs) |
| 3-node CAN bench test, firmware, dashboard logging | Contact-pad inputs |
| Gait tuning on the current body as a baseline | |

Long training runs should wait for measured masses of the new body, or they will be thrown away.

## 8. Bill of materials

Accessed 26 December 2026. Prices change. Shipping was not shown unless noted. Buy one of each and check it
before the full quantity.

| Item | Qty (with spares) | Unit ₹ | GST | Stock | Seller and evidence |
| --- | --- | --- | --- | --- | --- |
| 7Semi LSM6DSV16X board | 15 | 749 | incl. | 1 or 25, pages disagree | [Evelta](https://evelta.com/7semi-lsm6dsv16x-6-axis-imu-accelerometer-gyroscope-qwiic/), ₹635 ex. GST and 35 in stock on the site's search page |
| Alternative: SparkFun SEN-21325 | — | 2,838 | incl. | sold out | [Evelta](https://evelta.com/sparkfun-6dof-imu-breakout-lsm6dsv16x-qwiic/) |
| XIAO ESP32-C3 | 15 | 879 | incl. | in stock | [Robu](https://robu.in/product/seeed-studio-xiao-esp32c3-tiny-mcu-board-with-wi-fi-and-ble-battery-charge-supported-power-efficiency-and-rich-interface/) [snippet] |
| SN65HVD230 CAN module | 15 | 139 | incl. | in stock | [Probots](https://probots.co.in/sn65hvd230-can-bus-transceiver-communication-module-for-arduino-3c.html) |
| VL53L5CX-SATEL (ST) | 1 | 2,124 | not shown | 590 | [DigiKey India](https://www.digikey.in/en/products/detail/stmicroelectronics/VL53L5CX-SATEL/14552430) |
| Alternative: Pololu 3417 | — | 1,942 | not shown | in stock | [Fabtolab](https://www.fabtolab.com/pololu-3417-vl53l5cx-time-flight-8-zone-distance-sensor-carrier-voltage-regulator-400cm-max) |
| Pololu 3692 VL53L4CD | 1 | 1,354 | unknown | unknown | [Fabtolab](https://www.fabtolab.com/pololu-3692-vl53l4cd-time-of-flight) [snippet] |
| XIAO ESP32-S3 Sense | 1 | 3,259 | incl. | **out of stock** | [Probots](https://probots.co.in/seeed-studio-xiao-esp32s3-sense-development-board-ov2640-camera-mic-for-arduino-tinyml.html) |
| Ovonic 3S 850 mAh 25C XT30 | 14 | 1,300 | incl. | **pre-order** | [Indian Robo Store](https://indianrobostore.com/product/ovonic-850mah-25c-3s1p-lipo-battery-with-xt30u-plug-for-uav-drones) |
| INA226 module | 14 | 499 | incl. | in stock | [Probots](https://probots.co.in/ina226-power-monitoring-sensor-dc-voltage-and-current-module.html) [snippet] |
| IMAX B6AC balance charger | 1 | 3,499 | incl. | unknown | [Probots](https://probots.co.in/imax-b6ac-battery-charger.html) [snippet]; SkyRC V2 ₹5,310 on [Robu](https://robu.in/product/imax-b6ac-v2-professional-balance-chargerdischarger/) [snippet] |
| Force pads, FSR402 (optional) | 30 | 199 | unknown | unknown | [Robu](https://robu.in/product/soushine-fsr402-short-tail-14-7-mm-force-sensing-shunt-resistor-20g10kg/) [snippet] |

- **Total of the rows used (alternatives and pads excluded): about ₹62,000.** Pads add about ₹6,000. Hub board,
  regulators, MOSFET switches, fuses, XT30 leads, wire and hardware were **not priced**; allow ₹8,000 to ₹15,000
  **[est]**. Custom boards, printing and shipping are extra.
- **Bench kit first: about ₹12,500** (3 IMUs, 3 C3, 4 CAN, 2 packs, 2 monitors, 1 charger).
- Monitor modules have their own shunt and screw terminals and may be too bulky for the body **[unverified]**.
- **Sellers:** Robu's operator, Macfos Ltd, is listed on BSE SME
  ([BSE](https://bseindia.com/stock-share-price/macfos-ltd/robu/543787/corp-announcements)) [snippet]. DigiKey is
  an established distributor. The GSTIN and authorisation of Evelta, Probots, Fabtolab and Indian Robo Store were
  **not checked**. Ask for a GST invoice and check the return policy.
- **Clone risk:** cheap MPU6050, INA2xx, CAN and charger boards may carry copied chips; iMax B6 chargers are widely
  copied. Prefer ST, TI, SkyRC parts from named sellers, and read the chip ID on arrival.

## 9. Phases and tests

| Phase | Work | Pass when |
| --- | --- | --- |
| 0 | Fit fuses on the present robot; weigh head, mid, tail; read servo label; measure gait current | Numbers recorded |
| 1 | Simulate the heavier body and 3 layouts (12, 6, 4 packs) | A gait moves with torque mostly under rated |
| 2 | Bench: 3 nodes on CAN, IMUs, hub to PC, servos running nearby | 1 hour, under 1 % lost frames; no change in STOP delay |
| 3 | One power module on the bench: fuse, switch, cut-off, stall briefly | Cuts off correctly; no overheating; bus voltage within 12.6 V |
| 4 | CAD and print one pitch + yaw pair with packs and wires | ±120° by hand, no pinching; torque and temperature acceptable |
| 5 | Head: distance sensors, then camera | Readings match a tape measure; STOP delay unchanged with video |
| 6 | Full build, powered in pairs, supported | All 12 servos and nodes reply; stop wire drops all power |
| 7 | Log trials, set sensor noise and roll stop, retrain | Simulation and logs agree within a limit set beforehand |

Do not reflash the receiver for 12 motors or add stop inputs without the checks in the
[upgrade note](../hardware/12_MOTOR_UPGRADE.md).

## Not verified

- Servo weight, variant, gait current, and behaviour near 12.6 V.
- Exact pack to be used, its true size, mass, capacity and availability (13+ units).
- Most Robu prices: the site refused automated reading, so they come from search results. No Mouser or element14
  India price was confirmed on the page.
- Seller GSTIN and authorisation; shipping charges.
- Every mass, torque, runtime, air-time and CAD-size figure marked **[est]**. No hardware was tested and no
  simulation was run for this note.
