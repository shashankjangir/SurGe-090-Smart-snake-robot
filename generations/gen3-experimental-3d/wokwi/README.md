# SURGE-090 Gen 3 in Wokwi

This project updates the [original five-servo demo](https://wokwi.com/projects/467623718124707841) for the 12-joint Gen 3 robot. Read the servos left to right in head-to-tail pairs. Orange cross horns are pitch (odd IDs). Blue single horns are yaw (even IDs). The sketch uses the saved joint signs, zeros and travel limits and validates each gait against the saved speed limit in counts/s.

## Run in Wokwi

In a [new ESP32 Wokwi project](https://wokwi.com/projects/new/esp32), replace `sketch.ino` and `diagram.json`, then add `gait_model.h`, `joint_map.h` and `libraries.txt` as project files. Start the simulation and enter a command in the serial monitor (115200 baud, newline). The sketch boots idle. [Wokwi library reference](https://docs.wokwi.com/guides/libraries)

For VS Code, open this folder with PlatformIO and the Wokwi extension. Run `pio run` in this folder, then use **Wokwi: Start Simulator**. The included `wokwi.toml` points at the local build. [Wokwi PlatformIO guide](https://docs.wokwi.com/vscode/platformio)

| Try | What to look for |
| --- | --- |
| `run` | The default 20 s gait ramps up and down over 2 s at each end. |
| `sidewind`, then `run` | The two axes follow a 96° lag and a 90° pitch offset. |
| `crawl`, then `run` | Only the pitch joints move. |
| `gait 30 15 -10 -0.4 90 90 12 2`, then `run` | A custom reverse-frequency waveform with −10° yaw bias. Edit only while idle. |
| `auto`, then lower the HC-SR04 distance to 15 cm | The OLED shows **OBSTACLE** and the joints return to center. Raise the distance to at least 25 cm, then send `reset` and `auto` to start again. |
| `stop` / `status` / `?` | Return to neutral, inspect all 12 commanded counts, or list commands. |

`gait` takes yaw and pitch amplitudes, signed yaw bias, frequency in Hz, lag, pitch offset, duration in seconds and ramp in seconds. Angles are in degrees. The console rejects invalid parameters, overlapping ramps, and gaits that would exceed travel or speed. `auto` requires both sensors and latches a stop on a close object or missing echo. An inverted IMU trips either run mode when the IMU is present. After a trip, motion requires a clear condition, an explicit `reset` and a new start command. The ultrasonic read can take up to 25 ms, so the nominal 20 ms update interval can slip.

## Refresh after calibration changes

From the repository root, regenerate the header and Wokwi wiring diagram after changing the maintained [joint map](../joint_map.json). Apply the updated files to your Wokwi project.

```powershell
python -B generations/gen3-experimental-3d/wokwi/sync_map.py
python -B generations/gen3-experimental-3d/wokwi/sync_map.py --check
python -B -m unittest discover -s generations/gen3-experimental-3d/tests -p test_wokwi_gait.py
```

The Wokwi servos are PWM animation proxies. Their 180° sweep represents the calibrated count range, so their displayed travel is scaled. The console and OLED exercise target generation and interlocks, and the count values are commands. Use the [Gen 3 PyBullet simulation](../../../docs/gen3/GEN3_SIMULATION.md) to study locomotion and ground contact. ST3215 bus feedback, tracking faults and physical clearances require separate verification. The diagram's power and signal wiring is for the simulator.
