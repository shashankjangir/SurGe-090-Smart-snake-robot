# Gen 3 robot firmware

The ESP32 firmware for the 12-motor robot. The `gen2_1` names stay because the dashboard, the build targets and the boards already use them. This is the only firmware to edit; the copy under `legacy/` is frozen.

| Target | Role |
| --- | --- |
| `receiver_gen2_1` | On the robot: validates targets, drives the servo bus, stops on lost commands |
| `transmitter_gen2_1` | USB to ESP-NOW link on the laptop |
| `head_board` | New body: IMU, two distance sensors and camera in the head, over Wi-Fi |
| `sensor_gen2_1` | Older separate IMU, pressure and distance node; not used by the new body |
| `get_mac_oled` | Shows a board's MAC address for pairing |
| `assign_ids` | Sets one servo's ID with a single motor connected |
| `spin_all` | First sweep of the servo bus; starts stopped |

## Build

Build without uploading, from the repository root:

```powershell
pio run -e receiver_gen2_1 -e transmitter_gen2_1
```

For Wi-Fi maintenance updates, copy `common/ota_config.h.example` to `common/ota_config.h` and set private passwords. Keep that file out of Git. Read the [OTA guide](../../../docs/operations/FIRMWARE_OTA.md) and the [handoff](../../../docs/GEN3_HANDOFF.md) before installing. The current source has not been installed on the boards; the last recorded pair is the 3 November build.

## Test

The C++ tests use stand-ins for the hardware:

```powershell
g++ -std=c++17 -I generations/gen3-experimental-3d/firmware/tests/firmware_stubs generations/gen3-experimental-3d/firmware/tests/test_receiver.cpp -o "$env:TEMP/surge-receiver-test.exe"
& "$env:TEMP/surge-receiver-test.exe"
```

Repeat for `test_head_protocol.cpp`, `test_transmitter.cpp`, `test_ota_credentials.cpp` and `test_sweep.cpp`.
