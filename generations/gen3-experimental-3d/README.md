# Gen 3 motion and simulation

I generate joint angles from travelling pitch and yaw waves and use PyBullet to compare gaits before trying hardware. The inverse-kinematics solver uses damped least squares to turn a 3D head target into joint angles, with limits from the calibration map and an option to hold tail joints fixed.

I benchmarked nine gait families using the cross-entropy method. In the December 8 simulation run, mean forward displacement for lateral undulation increased from 0.79 m to 1.12 m over 10 s across eight held-out conditions. The conditions varied friction, slope, payload and actuator response. These are simulated distances.

The dashboard loads trained presets for comparison against the starting presets. Route-based gait selection and blending are experimental. The [Wokwi bench](wokwi/README.md) is a separate way to inspect 12-servo commands without a physical robot.

[Run the dashboard](../../README.md#run-a-simulation) · [Hardware handoff](../../docs/GEN3_HANDOFF.md)
