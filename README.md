# SURGE-090 smart snake robot

I worked on SURGE-090 during SuRGE 2026 at IIT Delhi under Prof. Amartansh Dubey. I use this repository to develop the robot’s control software, run locomotion experiments in simulation, and track the mechanical design.

The Gen 3 runtime models 12 ST3215 servo joints with alternating pitch and yaw. The Flask dashboard runs a PyBullet simulation, accepts gamepad input and records telemetry. I added head-position inverse kinematics and a simulation workflow for training and comparing gaits under different friction, slopes and actuator conditions. Route-based automatic gait selection is experimental.

## Run a simulation

Use Python 3.11. From the repository root, run:

```powershell
python -m pip install -r generations/gen3-experimental-3d/backend/web_dashboard/requirements.txt
python generations/gen3-experimental-3d/backend/web_dashboard/web_app.py
```

Open [Gen 3](http://127.0.0.1:5000/gen3), select **Simulation**, and try a short built-in gait. The root page has the planar Gen 2.1 controls. Simulation needs no serial port or robot.

## Design and verification

- [Gen 3 development notes](generations/gen3-experimental-3d/README.md) cover gait training and inverse kinematics.
- [CAD notes](gen3-experimental-3d/cad/segments_v1/README.md) point to the SolidWorks assembly and parametric generator.
- [Firmware notes](generations/gen2-st3215/firmware/README.md) list the maintained ESP32 build targets.
- [Hardware handoff](docs/GEN3_HANDOFF.md) records the calibration and commissioning limits. The current 12-motor receiver build requires a physical check before use.
- [Repository layout and checks](docs/REPOSITORY_LAYOUT.md) lists the source folders and offline commands.

Shashank Jangir, Bhavesh Bansiwal and Mahima Chotiya are named in the project’s dashboard.
