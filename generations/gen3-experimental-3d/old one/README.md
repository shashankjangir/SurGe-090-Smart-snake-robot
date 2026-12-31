# Old one: the first Gen 3 body

Everything here belongs to the Ø57 mm body that was in use until 27 December 2026. Nothing in the project loads it.
Folders match the main project, so each file shows where it came from.

| Folder | Contents |
| --- | --- |
| `cad/` | `segments_v1`, `3D_motion_parts` and the first segment |
| `backend/web_dashboard/static/models/` | Dashboard and simulation model |
| `robot_params.json`, `physics/` | Weights, sizes and practice scenes |
| `training/` | Tuned gaits, their scores, and the policies and runs `laptop-first`, `mylaptop` and `ssd1` |
| `joint_map.json` | Copy of the calibration at the time of the change |
| `tools/`, `tests/` | Exporters and the test for the old model |

**To go back**, stop the dashboard and any training, then copy the contents of this folder, except this file, over
`generations/gen3-experimental-3d/`. The old policies work again once `robot_params.json` is back. Do not copy
`joint_map.json` back if the robot has been calibrated since.
