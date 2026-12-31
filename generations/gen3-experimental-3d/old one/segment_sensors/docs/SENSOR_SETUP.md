# Sensor boards of the new body

27 December 2026. The programs compile and the laptop side is tested with made-up data. **No real board has run them yet.**

## What runs where

| Program | Board | Job |
| --- | --- | --- |
| `segment_board` | XIAO ESP32-C3 in the head, 11 segments and tail | Reads the IMU, two belly pads and battery temperature 20 times a second and sends them over CAN. The head adds its two distance sensors. The tail sends everything to the laptop by radio |
| `sensor_receiver` | Spare XIAO ESP32-C3 on the laptop's USB | Receives the radio and passes it to the dashboard |
| `head_camera` | XIAO ESP32-S3 Sense in the head | Live picture over Wi-Fi |

These programs only read. They are not connected to the motor commands: a sensor fault cannot move or stop a motor, and a
hot battery only shows a warning. The sensor radio uses channel 11 and the motor radio channel 1.

## Wiring of one XIAO ESP32-C3

The [power plan](power_plan_with_segment_boards.svg) shows the whole snake.

| Pin | Goes to |
| --- | --- |
| D0 | Battery thermistor (not in the head) |
| D1, D2 | Left and right belly pad |
| D3, D10 | CAN module: D3 to its TX (or D) pin, D10 to its RX (or R) pin |
| D4, D5 | SDA and SCL of the IMU, and of both distance sensors in the head |
| D6 | XSHUT of the VL53L4CD (head only) |
| 3V3, GND | All sensors and the CAN module |

- **Belly pad:** 3.3 V → pad → pin, and 10 kΩ from the pin to ground.
- **Thermistor, the other way round:** 3.3 V → 10 kΩ → pin, and the thermistor from the pin to ground. Otherwise the board
  cannot measure above about 50 °C. The program assumes B = 3950; check the part's sheet.
- **IMU:** the raised arrow on the seat, and the X arrow on the board, point to the head.

## First test: one board on the desk

No CAN, radio or battery is needed. Connect one XIAO with its sensors by USB.

1. From the project folder, load the program:

   ```powershell
   pio run -e segment_board -t upload
   ```

2. Open its text window, type `ID,5` and press Enter. The board restarts as segment 5. Close the window afterwards,
   because only one program can use the port.

   ```powershell
   pio device monitor -e segment_board
   ```

3. Start the dashboard, open **Sensors**, choose the board and select **Connect sensors**. Only the row of that segment
   becomes live. "CAN fault" is normal here, because no other board is connected.
4. Press each pad, tilt the board, and warm the thermistor with a finger. Check that left and right are not swapped.

## Then the snake

1. Give every board its own number: `ID,0` head, `ID,1` to `ID,11` from front to back, `ID,12` tail. Label them.
2. Join two boards by CAN with a shared ground and a 120 Ω resistor at both ends. Then add the others one at a time.
3. Load the receiver on the spare XIAO and leave it on the laptop:

   ```powershell
   pio run -e sensor_receiver -t upload
   ```

4. In **Sensors**, connect to the receiver. All 13 rows should be live.
5. Lay the snake straight and flat and select **Set straight**. Bend one joint by hand and check the direction.

**Record** saves every reading to `runs/sensors/`. **Demo data** shows the page without hardware.

## Simulated sensors

Choose **Simulation** in **Sensors** and connect the simulation: the page then shows simulated boards, in the same units and
text as the real ones. They are in `physics/sensors.py`:

- **IMU:** exact direction and turning speed of each segment. Each one has its own north, like the real ones.
- **Belly pads:** MuJoCo's contact force under the belly, averaged over 0.05 s. A pad feels up to 34° from straight down, so
  a snake that rolls further shows nothing. The curve from force to millivolts is a typical FSR402 value, not a measurement.
- **Distances:** one ray per zone. The snake does not see its own body.
- Battery temperature and the camera are not simulated.

The learned policy (ML Training) uses the head, middle and tail IMU, all pads and all distances. In training every robot gets
its own sensor errors. Gait tuning does not use sensors. Measure a real pad and update `PAD_OHMS_1N` and `PAD_POWER` before
trusting a policy on the robot.

## Head camera

Copy `firmware/common/camera_config.h.example` to `camera_config.h` and enter the laptop's 2.4 GHz Wi-Fi name and password.
Git ignores that copy. Then load the program and select **Show camera** in the dashboard:

```powershell
pio run -e head_camera -t upload
```

Anyone on that Wi-Fi can open the picture. University networks that ask for a user name will not work; use a phone hotspot
or a router.

## Limits

- Yaw comes from the gyro only and drifts slowly. Select Set straight again before a test.
- Pads show millivolts, not newtons. They saturate at a firm press, around 2.5 V.
- Check on the desk which way round the 16 forward zones are. The simulation numbers them from the top left.
