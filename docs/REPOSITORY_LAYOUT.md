# Repository layout

Current work is Gen 3, under `generations/`. Gen 1 and Gen 2 are finished and locked in `legacy/`.

```text
generations/
  gen3-experimental-3d/     the current robot
    backend/                website and control code
    firmware/               ESP32 firmware for the robot
    cad/                    segments_v2/ (current body) and maker files
    physics/  training/     simulation and learned gaits
    tests/  tools/  runs/   checks, helper scripts and recorded runs
    joint_map.json          live calibration
    old one/                previous Ø57 mm body, its model, scores and policies
  gen3-dashboard-refined/   separate copy of the dashboard, port 5001
  rasp_pi/                  Raspberry Pi copy
docs/                       guides, research, plans and the archive
tests/  tools/              repository checks
portable/                   Python, packages and scripts that travel with the SSD
Start Dashboard.cmd         opens the dashboard on any Windows PC
start-pi.sh                 opens the dashboard on a 64-bit Raspberry Pi
Check This PC.cmd           tests a PC before training
Train.cmd                   trains without the dashboard
graphify-out/               knowledge graph of the project
legacy/                     Gen 1 and Gen 2, locked; AI agents stay out
platformio.ini              Gen 3 firmware targets
```

The Gen 3 website lives in `generations/gen3-experimental-3d/backend/`. Templates and scripts use `pages/` and `components/` folders. Browser data code lives in `static/data/` and server persistence in `surge_control/data/`. See [the asset guide](../generations/gen3-experimental-3d/backend/web_dashboard/static/README.md).

## Export the current runtime

Keep the complete `backend/` folder and these files together inside `generations/gen3-experimental-3d/`.

- `gait.py`
- `simulation.py`
- `test_3d_snake.py`, which the server imports
- `joint_map.json`

The backend includes local fonts, images, JavaScript vendors and browser meshes. Keep `runs/` if you want saved presets, poses and run history. Add the generation CAD and media folders and `docs/` for the project record. The segment CAD generator has its own [guide](../generations/gen3-experimental-3d/old%20one/cad/segments_v1/README.md).

Recreate Python dependencies on the destination. Keep private OTA credentials, transmitter-port hints, local environments, scratch work and build output outside Git. Firmware builds additionally need `platformio.ini` and `generations/gen3-experimental-3d/firmware/`. [Setup](START_HERE.md)

## Run checks

From the repository root, choose the checks for the code you changed. On a PC without the Conda environment, use `portable\python\python.exe` in place of `conda run --no-capture-output -n surge python`.

~~~powershell
python tools/verify_layout.py
python tools/verify_docs.py
conda run --no-capture-output -n surge python -B -m unittest discover -s tests
conda run --no-capture-output -n surge python -B -m unittest discover -s generations/gen3-experimental-3d/tests
Get-ChildItem generations/gen3-experimental-3d/tests/test_*.cjs | ForEach-Object { node $_.FullName }
pio run -e receiver_gen2_1 -e transmitter_gen2_1
~~~

Python and Node commands above use offline checks. Browser scripts may need Playwright and an installed browser. PlatformIO builds firmware without uploading. Native C++ instructions are in [the firmware guide](../generations/gen3-experimental-3d/firmware/README.md).

The layout checker makes sure Gen 1 and Gen 2 stay in `legacy/`. It checks historical move records for uniqueness and containment, without requiring private settings or caches from those records to be present. Runtime files and dashboard asset paths must exist. The documentation checker validates portable local Markdown links. [Current status](CURRENT_STATUS.md) records the passing publication-export checks and their environment. The [offline CI workflow](../.github/workflows/python-package.yml) runs the suites with Python 3.11 and Node 22.

## Firmware installation

`receiver_gen2_1` and `transmitter_gen2_1` are the maintained environments. They keep their old names because the installed boards use them.

The last confirmed installation used COM6 receiver and COM8 transmitter on 3 November 2026. Identify the boards again before installation, disconnect servo power and support the robot. Current receiver source expects 12 motors. Follow [the firmware guide](../generations/gen3-experimental-3d/firmware/README.md), [the OTA guide](operations/FIRMWARE_OTA.md) and [the handoff](GEN3_HANDOFF.md) for the physical procedure.
