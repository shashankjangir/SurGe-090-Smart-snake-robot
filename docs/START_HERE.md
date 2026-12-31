# Run the dashboard

On any Windows PC, double-click `Start Dashboard.cmd` in the project folder. It uses the Python stored on the SSD, so there is nothing to install. The [portable guide](../portable/GUIDE.md) covers new PCs and training. The Conda steps below are for development on the laptop.

Run the following commands from the repository root. Gen 3 and Gen 2.1 are separate websites with separate start commands. Neither uses the other's code.

## Install dependencies

The development environment uses Python 3.11 and Conda.

~~~powershell
conda create -n surge python=3.11
conda run -n surge python -m pip install -r generations/gen3-experimental-3d/backend/web_dashboard/requirements.txt
~~~

To train learned policies on this computer as well, add the pinned packages:

~~~powershell
uv pip install --python "$env:USERPROFILE\miniconda3\envs\surge\python.exe" --torch-backend cpu torch==2.11.0 stable-baselines3==2.9.2 onnx==1.24.0 onnxruntime
~~~

If the environment already exists, run only the installation command. The requirements install Flask, PySerial, psutil and PyBullet.

## Start Gen 3

~~~powershell
conda run --no-capture-output -n surge python generations/gen3-experimental-3d/backend/web_dashboard/web_app.py
~~~

Open [Gen 3](http://127.0.0.1:5000/). Add `--port 5002` to use another port. Server startup leaves serial hardware disconnected. The maintained dashboard opens directly to controls. The default address is local to this computer. If you bind the server to a LAN address, other devices can view, pair as a controller and press Stop; commands still come only from this computer.

## Start Gen 2.1

~~~powershell
conda run --no-capture-output -n surge python legacy/gen2-st3215/backend/web_dashboard/web_app.py
~~~

Open [Gen 2.1](http://127.0.0.1:5003/). It is a planar simulation. Both sites can run at the same time, but use only one program to control physical motors.

## First simulation

For a first simulation, open Gen 3 **Simulation**, connect PyBullet, and run a short finite gait. Watch joint feedback and the head trail, then press Stop. Read the [simulation guide](gen3/GEN3_SIMULATION.md) for the model's assumptions.

A mathematical preview is also available.

~~~powershell
conda run -n surge python generations/gen3-experimental-3d/test_3d_snake.py --help
conda run -n surge python generations/gen3-experimental-3d/test_3d_snake.py --yaw 0 --pitch 5 --frequency 0.1 --ramp 8 --duration 20
~~~

Without `--hardware`, this CLI prints calculated targets.

The [Pi package](../generations/rasp_pi/README.md) is an independent distribution. Keep code and maps together when copying it.

For physical operation, read [hardware](hardware/README.md), [the handoff](GEN3_HANDOFF.md) and [the operating guide](operations/1_APP_USAGE_MANUAL.md). The last confirmed setup used COM6 for the receiver and COM8 for the transmitter on 3 November 2026. Identify the boards again when the USB setup changes. Use one server for physical control at a time.

Verification commands and runtime export files are listed in [the repository guide](REPOSITORY_LAYOUT.md).
