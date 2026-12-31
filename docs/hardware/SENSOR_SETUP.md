# Head board and Raspberry Pi

30 December 2026. The robot is now as simple as it can be. The motors report the shape of the body, and one board in the
head adds what they cannot know. The programs compile and the computer side is tested with made-up data.
**No real board has run them yet.**

| Question | Answered by |
| --- | --- |
| How is the body bent? | The 12 motor angles |
| Which way is it tilted or rolled? | One IMU in the head, plus the motor angles |
| How hard is each joint working? | Motor load |
| Battery voltage and motor temperature | The motors, also while moving |
| What is in front of the head? | Forward and downward distance sensors, head camera |
| Where is the snake in the room? | Overhead camera on the Raspberry Pi (**tracking program not written yet**) |

## Wiring

One XIAO ESP32-S3 Sense, its own 3.7 V battery and three sensors. The [power plan](new_body_power_plan.svg) shows the whole robot.

| Pin | Goes to |
| --- | --- |
| D4 (SDA), D5 (SCL) | IMU, VL53L5CX and VL53L4CD, all on the same two wires |
| D6 | XSHUT of the VL53L4CD |
| 3V3, GND | All three sensors |
| BAT pads | Head battery, after its fuse, protection board and switch |

The X arrow on the IMU points forward, out of the snake's nose. No wire goes from the head to the body.

## Wi-Fi

The Raspberry Pi makes its own hotspot, so no university network is needed. Run this once on the Pi, with your own password:

```bash
sudo nmcli device wifi hotspot ifname wlan0 con-name surge ssid SURGE band bg channel 6 password "choose-a-password"
```

Channel 6 keeps it apart from the motor radio, which uses channel 1.

Copy `firmware/common/head_config.h.example` to `head_config.h` and enter that name and password. Git ignores the copy. On
a normal router, also set `SURGE_HEAD_SEND_TO` to the computer's address.

## First test, on a desk

1. Load the program over USB, without the battery connected:

   ```powershell
   pio run -e head_board -t upload
   ```

2. Start the dashboard, open **Sensors**, choose the board's COM port and select **Connect sensors**.
3. Tilt the board, then hold a hand in front of each distance sensor. Check which way round the 16 forward zones are:
   the simulation numbers them from the top left.
4. Unplug USB, connect the battery, choose **Head over Wi-Fi** and connect again. Windows may ask to allow the dashboard
   on the network. **Show camera** should now show the picture.
5. In the finished robot, lay it straight and flat and select **Set straight**.

The page can also show the **Simulation** or **Demo data** without any hardware.

## Battery voltage while moving

The motor board now sends one motor's voltage and temperature with every reply, so all twelve are seen about twice a second.
The battery sign at the top shows the weakest battery. This needs the current `receiver_gen2_1` program on the robot; the old
one still works but reports voltage only while stopped. Nothing stops the robot at a low voltage yet: stop it yourself at
about 10.2 V.

## Limits

- Yaw comes from the gyro only and drifts slowly. The overhead camera has to correct it.
- Without belly pads, touch is only guessed from motor load.
- The motors report their own temperature, not the battery's. Do not leave a pack unattended while charging.
- Learned policies still run in simulation only.
