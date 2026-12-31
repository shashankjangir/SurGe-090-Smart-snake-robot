# Gen 3 segment design: head, middle and tail

26 December 2026. The three main parts now exist as [CAD and STEP files](../../generations/gen3-experimental-3d/cad/segments_v2/README.md).
Where this note and the CAD differ, use the CAD. Nothing has been printed or tested. Parts and sellers are in the [body plan](gen3-body-plan.md).

**[calc]** was calculated for this note. **[est]** is an estimate. **[measure]** must be measured on the real part
before the CAD is released.

## Result

| | Value |
| --- | --- |
| Outside | Round, Ø64 mm |
| Distance between joints | 106 mm |
| Joint travel | ±120° in the shape, about 2 mm clear between neighbours at 120° [calc] |
| Main printed parts | 3 types: 1 head, 11 identical middles, 1 tail |
| Small printed parts | Battery doors, board covers, the sensor nose and one twist-off tail cap |
| Weight | about 2.4 kg with light infill, up to 2.7 kg printed solid [est] |
| Length | about 1.36 m [calc] |

**What ±120° costs.** The same contents need 77 mm between joints at ±90° and 106 mm at ±120° [calc]. That makes the
robot about 0.32 m longer and every lift harder.

**What it can lift** (motor rated 0.98 N·m, stall 2.94 N·m) [calc]:

| Lifted off the floor | Torque |
| --- | --- |
| Head and 2 middles | 0.66 N·m, fine |
| Head and 4 middles | 2.06 N·m, about twice the rating: short moments only |
| Head and 6 middles | 4.25 N·m, impossible |

## 1. Why the segment has this shape

At 120°, only 60° is left between two neighbouring bodies. So at every distance from the joint, the two bodies must
share 60°. Two full Ø64 cylinders could only do that if each started about 55 mm from the joint. Instead, both ends are
narrowed, and only in the direction that joint swings.

This forces two choices:

- **The battery goes behind the servo, lying across the body.** Beside the servo it would hit the next segment before
  120°. Lying across, it adds only 18 mm of length and slides out sideways.
- **The body is not a plain tube.** It is round from outside, with a flattened neck at the front and a wedge at the
  back.

The shape below is drawn for 123°, so that 120° keeps its clearance.

### Directions

`x` runs backward from the front joint (x = 0) to the rear joint (x = 106). The front joint turns about `y`; the rear
joint turns about `z`. All sizes are in mm. `e` is the distance in front of the rear joint, so e = 106 − x.

### Largest allowed outside shape [calc]

Stay inside Ø64 **and** inside this table. "Centre" is on the body axis. "Side" is 25 mm out along the joint axis,
where the fork arms are.

| Front neck, x | Half-width in z, centre | Half-width in z, side |
| --- | --- | --- |
| 0 | 16.1 (rounded nose) | nothing: fork arm passes here |
| 10 to 45 | 14.6 | 0.8 at x 16, 6.5 at 20, 13.9 at 25, then full |
| 50 | 16.0 | full |
| 55 | 23.6 | full |
| 60 | 31.2 | full |
| 65 and over | 32 | full |

| Rear wedge, e | Half-width in y, centre | Half-width in y, side (fork arms) |
| --- | --- | --- |
| 0 to 18 | nothing: next servo turns here | 12 |
| 22 | 5.0 | 12 |
| 25 | 9.4 | 12 |
| 30 | 16.9 | 12 |
| 35 | 24.5 | 14.9 |
| 40 and over | 32 | full |

Blend between points with smooth curves that never go outside the table. `env.py` in `.scratch/gen3-body-calcs/` gives
the exact limit at any point.

## 2. Middle segment (11 identical)

```
 front joint                                                         rear joint
   x=0        35  37      55  60                     84             106
    |  SERVO   |wall| PACK |3S|   boards and plugs   |  fork arms    |
    |  neck, 29 wide |across body|     full round    |  wedge between|
```

| Space | x | y | z | Contents |
| --- | --- | --- | --- | --- |
| Servo cradle | −4 to 35.4 | −18.15 to 16.8 | ±12.6 | ST3215, 0.25 clearance per side |
| Servo plug space | 10 to 34 | −26 to −15 | ±9.2 | Open side for the plugs and wire bend [measure] |
| Front wall | 35.4 to 37 | full | full | Separates servo and battery |
| Battery bay | 37 to 55 | −26.5 to 29 | ±9.5 | Bonka 50 × 17 × 18; last 5 mm in +y is for its leads |
| 3S board slot | 55 to 58.5 | ±25.5 | ±8.5 | Protection board, flat against the bay's back wall |
| Rear wall | 58.6 to 60.2 | full | full | Open in places for wires |
| Board space | 60 to 84 | wedge | ±28 | Controller, CAN, regulator, fuse, switch, plugs, IMU |
| Fork | 72 to 118 | ±12 | 18.6 to 32, both sides | Holds the next servo |

The servo box and battery box must be separate closed compartments, so a rubbing servo wire can never reach the pack.

**One set of positions that fits in the board space** [calc]. Sizes marked * are assumed until the parts arrive.

| Part | x | y | z |
| --- | --- | --- | --- |
| XIAO ESP32-C3, 21 × 17.8 × 6 | 60 to 66 | −10.5 to 10.5 | −25.5 to −7.7 |
| XT30 pair, 26 × 11 × 6 * | 60 to 66 | −13 to 13 | 11 to 22 |
| Balance plug, 16 × 10 × 7 * | 60 to 67 | 9 to 25 | −5 to 5 |
| Fuse and switch, 20 × 10 × 5 * | 60 to 65 | −15 to 5 | −5 to 5 |
| CAN module, 27 × 14 × 5 * | 68 to 73 | −13.5 to 13.5 | −7 to 7 |
| Regulator, 22 × 17 × 5 * | 73 to 78 | −8.5 to 8.5 | −19 to 3 |

The boards go in through a service opening in the +y side (x 61 to 74, z ±19), closed by a small screwed cover. The
battery door is separate, so changing a pack never touches it.

Solder wires directly to the boards. Upright header pins will not fit.

### Keeping the sensors level

Middles alternate by 90°. In a **pitch** segment the floor side is −z. In a **yaw** segment it is −y. The one part
therefore has both positions built in, and you use the pair that faces the floor:

| | Pitch segment | Yaw segment |
| --- | --- | --- |
| Floor side | −z | −y |
| IMU seat (13 × 7 board, lies level) | x 60 to 67, y −7 to 6, z 23 to 28 | x 60 to 67, y −25 to −20, z −11 to 2 |
| Two pressure pads, turned 17° left and right of straight down | centred at x = 67 | centred at x = 40 |
| Battery door (+y) faces | sideways | up |

- Each IMU seat has two screws, a locating pin and a raised arrow pointing to the head.
- Each pad sits on a flat Ø18.5 land, 1.3 mm deep, with a 1.5 mm slot for its tail. Rubber 0.8 mm thick covers it.
- Keep at least 1.2 mm of solid material behind each pad.
- The pitch position fits only within about 1 mm of x = 67. Do not move it. The outer rim of each pad is
  slightly clipped there, but its 12.7 mm sensing area is fully supported.

Level means level when the robot lies straight and is not rolled. Store each board's small leftover tilt in software.

### Battery door

- Window in the +y side: 19 × 21 mm, centred at x = 46. The pack slides straight out sideways along `y`.
- To change a pack: press the latch, open the door, pull the ribbon, unplug. No screw is touched, and neighbours stay
  connected.
- Latch: one bending tab 14 long × 1.2 thick, moving 1.0 mm. Strain is 0.9 % [calc], low enough for repeated use in PETG
  **[est]**.
- A 3 × 4 mm rib runs around the window to replace the cut shell. Stress in it is about 5 MPa [calc].
- Fit 1 mm foam at the closed end. No screw tip may point into the bay.

### Charging and vents

- **Charge port:** a 4-pin balance socket in the door side, 14 × 8 mm opening with a rubber plug. A 300 mAh pack
  charges at 0.3 A, which the balance leads can carry, so the charger needs only this one plug. It must be a charger
  made to charge through the balance plug.
- Until that is proven, take packs out and charge them outside the body. Never charge unattended.
- **Battery vent:** four slots of 2 × 12 mm through the door, so gas leaves outward and not into the electronics. The
  area is a sensible starting point, not a tested value.
- **Cooling vents:** ten slots of 2 × 15 mm low on the servo zone and ten high on the board zone, 300 mm² each way.
  Put them on the +z, +y and diagonal faces, never on the two floor sides.
- At 0.5 A a servo turns about 5.5 W mostly into heat. The shell sheds about 4 W and the vents about 1 W for each 20 °C,
  so expect inside air about 20 °C above the room [calc, rough]. Stop and cool above 60 °C.

### Wires between segments

Six light wires cross each joint: servo signal, ground, CAN-H, CAN-L, enable, and one spare. **No battery positive
crosses a joint.**

1. From the board space, along the 5 mm deep channel on the outside of the fork arm.
2. To the centre of the joint, clipped there. At the centre the distance does not change as the joint turns; the wires
   only twist.
3. Then 17 mm forward into the next segment, through a 9 × 6 mm mouth beside its servo.

Leave 30 mm free between the two clips, and use soft silicone wire, 28 AWG for signals and 24 AWG for ground. Bend it no
tighter than 7 mm radius. Test on one joint for 1,000 cycles.

## 3. Head

`e` is the distance in front of joint 1. The head has the same rear wedge and fork as a middle. Joint 1 is pitch, so
the wedge narrows vertically. Overall about 82 mm from joint 1 to the nose tip, plus the fork ends.

| e | Contents | Position |
| --- | --- | --- |
| 0 to 28 | Fork for servo 1 | Same as a middle |
| 30 to 36 | XIAO ESP32-C3 | Upright, centred |
| 37 to 42 | CAN module | Upright, centred |
| 43.5 to 52 | 600 mAh cell, 40 × 25 × 8 | Upright across the body, slides out sideways through a 10 × 27 mm door |
| 43.5 to 57 | IMU | Level, below centre |
| 48 or more | Two pressure pads | Floor side, 10 mm left and right |
| 55 to 69 | Camera board, 24 × 18 × 14 | Upper half, lens forward |
| 62 to 74 | VL53L4CD, looking down | Lower half, tilted |
| 74 to 77 | VL53L5CX, looking ahead | Just below centre, level, clear of the camera's view |
| 77 to 82 | Rounded nose | Removable sensor nose, quarter-turn lock |

All of these were checked to fit together with the wedge shape [calc].

- **Forward sensor:** its view is about 45° tall. From 32 mm above the floor it starts seeing the floor about 75 mm
  ahead [calc]. Software should ignore those lower rows on flat ground.
- **Down sensor:** tilt it 24° below level. Its centre meets the floor about 40 mm ahead, and its 18° beam covers about
  28 to 67 mm [calc].
- Give every sensor its own opening. Do not put one shared window over both distance sensors.
- Keep the camera board's antenna at least 15 mm from the cell and wires.

## 4. Tail

`d` is the distance behind joint 12. The front neck and servo cradle are the same as a middle. Joint 12 is yaw. Overall
about 114 mm.

| d | Contents | Position |
| --- | --- | --- |
| −4 to 35.4 | Servo 12 | Same cradle |
| 38 to 103 | Waveshare driver board, 65 × 30 | Lengthwise, one side of centre |
| 56 to 111 | Bonka pack and leads | Lengthwise, other side; slides out backward |
| 56 to 106 | 3S protection board | Outside the pack |
| 63 to 90 | XIAO ESP32-C3 and CAN module | Beside the driver board |
| 84 to 106 | Regulator | Beside the driver board |
| 87 to 100 | IMU | Level, floor side |
| 75 | Two pressure pads | Floor side |
| 111 to 114 | Twist-off cap | Quarter turn, no screws |

- Turn the cap to take out the pack and to reach the driver's USB port.
- The cap holds the stop button and the charge port. The driver must get a regulated supply, because a full 3S pack
  (12.6 V) is above its 12 V limit.
- A touchscreen does not fit in this tail. It would need about 15 mm more length **[est]**.
- Keep the driver board's antenna end clear of the pack by 15 mm. If it cannot be, turn the board round.

## 5. Where the load goes

The load path is: motor horn → 4 screws → one fork arm → ring at the arm roots → shell → cradle → next motor.

Stress along a middle segment when a motor stalls at 3.1 N·m, with a 1.2 mm shell [calc]:

```
stress, MPa
 3 |
 2 |  ###                                              ##############
 1 |  ########   ####  ###########   ###    ####  ####################
 0 +--servo------wall--battery-------wall---boards---fork arms-------
   x=0          36     40            60      64      80           106
```

| Zone | Stress | What to do |
| --- | --- | --- |
| Servo cradle, x 0 to 32 | 0.7 to 2.1 | 2.0 walls, open windows where the servo side is flat |
| Front and rear walls | under 0.5 | 1.6 thick, cut round lightening holes |
| Battery zone, x 40 to 56 | 0.8 to 1.6 | 1.2 shell plus the door rib |
| Board zone, x 60 to 76 | 0.4 to 0.9 | 1.2 shell, vents go here |
| **Fork arms, x 78 to 106** | **1.4 to 2.1 on both arms together** | **Most material** |

**The fork arm is the critical part**, because only the driven side carries the motor's torque:

| Load on one arm | Stress |
| --- | --- |
| Full motor stall | 4.3 MPa |
| Twist from the neighbouring motor at stall | 3.1 MPa |
| Both together | 7.5 MPa |
| Same, doubled for the inside corner | **15 MPa** |

Printed PETG pulled across its layers holds roughly 25 to 30 MPa **[est]**, so the safety factor is only about 1.7 to
2. Break test pieces from your own printer before trusting it.

### Wall thickness

| Place | Thickness |
| --- | --- |
| General shell | 1.2 mm (three 0.4 mm lines) |
| Floor sides, under pads and rubber | 1.6 mm |
| Servo cradle | 2.0 mm |
| Front and rear walls | 1.6 mm with holes |
| Fork arm | 5 mm plate, 24 wide, with two 3 mm lips out to the round surface |
| Fork arm root | 6 mm, blended with a radius of 4 mm or more |
| Screw posts | 2 mm around every hole, tied to a wall |
| Door frame | 3 × 4 mm rib |

A fully hollowed middle is about 52 g of PETG [calc]. The simpler straight-cut version below is about 75 g if printed
solid [calc]; 25 % infill brings it down. The lifting table uses 60 g, so it is about 10 % optimistic for solid prints. Do not go below 1.2 mm: stress allows it, but knocks and printing do not.

### Other checks

| Check | Result |
| --- | --- |
| Horn screws at stall | 111 N each on a 14 mm circle; about 9 MPa on the plastic [calc] |
| Robot lifted at two points, a quarter in from each end | 1.0 N·m peak [calc]: fine |
| Robot held up by one end | 16 N·m [calc]: shell about 8 MPa, but it overloads the pitch motors. **Do not do this** |
| Neighbour but one, every angle pair in 15° steps | No contact [calc] |

Dropping the robot was not calculated. Expect a fork arm to break first.

## 6. Printing

- PETG, 0.4 mm nozzle, 0.2 mm layers, 5 walls in the fork arms, 3 elsewhere, 25 % infill.
- Stand each part on its front end with the fork arms upward. A middle is about 122 mm tall and needs supports under
  the neck flare and the closed end of the battery bay.
- That puts the fork arms across the layers, their weak direction, which is why they are thick. If test pieces fail,
  use nylon or carbon-fibre nylon for the middles before adding thickness.
- Clearances: servo 0.25 per side, battery 0.5, doors 0.3, moving bodies 1.5.
- All three main types must be single connected solids with no loose pieces.

## 7. Putting it together

1. Fit boards, pads and IMU into the segment and test it alone.
2. Plug in the servo leads, slide the servo in from the front, fit its four 2 × 4 mm case screws from the +y side.
3. Set the servo to centre (2048) without load.
4. Slide the previous segment's fork over the horn, then fit four M3 × 8 screws into each horn.
5. Clip the joint wires and turn the joint slowly by hand to both ends.
6. Slide the battery in last.

**Known problem:** a small boss on the servo's back stands 0.55 mm proud and blocks step 4. Both fork
bosses have a groove 7.2 mm wide and 0.8 mm deep as a lead-in, because the servo faces the other way at pitch joints.

Whether the servo's rear disc turns freely is still unknown. If it is fixed to the case, leave out the rear screws and
use a plain bearing there; one arm then carries everything, as assumed above.

## 8. Before printing

Measure these. The CAD depends on them:

1. Servo with both plugs fitted, its screw holes, and whether the rear disc turns.
2. One Bonka pack with leads folded. **If it is over 52 mm long or 18.5 mm thick, the size must be recalculated.**
3. XT30 pair, balance plug, CAN module, regulator, 3S board and both distance sensors.
4. Weight of one servo.

Then build in this order, stopping if a step fails:

| Step | Pass when |
| --- | --- |
| 1. Print a servo cradle and a fork only | Servo fits; ±120° by hand |
| 2. Print one arm as a test piece and load it | Holds 6 N·m, twice stall, without cracking |
| 3. Print one pitch and one yaw middle with everything inside | ±120° with wires; pack changes in under 30 seconds |
| 4. Run that pair for an hour | Inside stays below 60 °C; no rubbing |
| 5. Print head, tail and the other nine middles | — |

Before powered use past ±110°, the saved joint limits and the receiver firmware must also change; both are set
narrower today.

## Straight-cut version

The curved limits above can be replaced by straight cuts that are easier to draw. `simple.py` and `detail.py` hold that
version. It gives one solid for each part, about 2 mm clear at 120°, no part clashes and full backing behind every
pad's sensing area [calc]. The Zoo prompts use it.

## How this was checked

The scripts are in `.scratch/gen3-body-calcs/`. They compare simple boxes against the shape above and use a rough
0.5 mm grid model, so clearances are good to about ±0.5 mm. Stress is standard beam calculation with a factor of two at
corners. It is **not** a full stress simulation; run one on the real CAD, on the fork root and door frame first.
