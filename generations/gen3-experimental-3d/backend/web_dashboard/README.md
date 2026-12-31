# Gen 3 web dashboard

This Flask backend serves the Gen 3 page at `/` (and `/gen3`) and the phone controller at `/phone`. Robot control lives in the neighbouring `surge_control` package.

Use [setup](../../../../docs/START_HERE.md) for installation and startup, [operation](../../../../docs/operations/1_APP_USAGE_MANUAL.md) for physical connection, and [software](../../../../docs/SOFTWARE.md) for the runtime structure.

```powershell
conda run --no-capture-output -n surge python generations/gen3-experimental-3d/backend/web_dashboard/web_app.py
```

The default address is http://127.0.0.1:5000. Server startup does not connect serial hardware. Simulation and Hardware have separate controls. Gen 3 Hardware initially checks Dry run; Simulation uses PyBullet.

The maintained dashboard opens directly to controls. Public Stop remains available. The [joint map](../../joint_map.json) holds the current calibration and speed.

During a gait, committed waveform and speed edits blend within the active run's limits. Simulation physics sliders also blend while the gait is running. Calibration, ramp, duration, and the residual policy are selected before the run.

Drawn routes place the simulated head at the first waypoint and point it toward the next. Route following records measured progress and updates the learned gait scores when the run ends. The separate ML trainer runs between motion trials.

Use **Runs → Hardware** to find hardware run manifests and download telemetry JSON. New dashboard telemetry is stored under `runs/samples/` beside the run manifests in `runs/`. **ML Training → Train with hardware data** fits simulation dynamics from that telemetry and trains the selected curriculum in simulation.

The browser asset layout is described in [static/README.md](static/README.md). Native motion, tracking and connection rules belong in the Python runtime rather than in an unchecked browser-only control. See [the API reference](../../../../docs/architecture/API_DOCUMENTATION.md) before adding clients.

Start requests keep the latest 1,000 IDs for retry detection. A retry with an older evicted ID is treated as a new request.
