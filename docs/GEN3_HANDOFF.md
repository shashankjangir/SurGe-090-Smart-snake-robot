# Gen 3 hardware handoff

I keep the servo geometry and calibration in the [joint map](../generations/gen3-experimental-3d/joint_map.json). It has 12 joints ordered head to tail. Odd IDs are pitch and even IDs are yaw. Pitch ID 1 and all yaw IDs use sign +1. Pitch IDs 3, 5, 7, 9 and 11 use sign −1.

The saved neutral is 2048 counts and the bounds are 796 to 3300 counts. The map currently saves speed at 3000 counts/s, a tracking error threshold of 492 counts and a 0.5 s tracking timeout. The calibration flag is set. The shared gait amplitude and bias cap is 90 degrees. A saved map does not establish travel clearance or validate every gait on hardware.

I last recorded a firmware installation on 3 November 2026, with the receiver on COM6 and transmitter on COM8. The current source expects 12 servos. Confirm board identity and effective travel limits before applying power to the servos. Verify feedback and torque-off on a supported robot before attempting movement. Support the pitch links when removing torque.

The browser’s 12-joint mesh is an approximation made by extending the earlier assembly. A new full assembly export and physical fit check are pending. Try new gait parameters in simulation first.

[ESP32 build instructions](../generations/gen2-st3215/firmware/README.md)

[Joint layout diagram](gen3/gen3-joint-map.svg) and [12-motor wiring diagram](hardware/wiring_split_bus_12_motors.svg).
