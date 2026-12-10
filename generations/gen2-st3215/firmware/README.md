# ESP32 firmware

The transmitter forwards commands from USB serial to the receiver over ESP-NOW. The receiver writes servo targets and reads feedback over the ST3215 UART bus. A separate sensor build handles the IMU and barometer.

From the repository root, use PlatformIO to build the maintained targets:

```powershell
pio run -e receiver_gen2_1 -e transmitter_gen2_1 -e sensor_gen2_1
```

The receiver source is configured for 12 motors. Check the [hardware handoff](../../../docs/GEN3_HANDOFF.md) before flashing. If you need OTA, use [the example configuration](common/ota_config.h.example) as a starting point and keep the real credentials local.
