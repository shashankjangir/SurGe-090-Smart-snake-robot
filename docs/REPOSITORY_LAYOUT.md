# Repository layout and checks

| Location | What I keep there |
| --- | --- |
| `generations/gen3-experimental-3d/` | Joint map, motion code, PyBullet, Flask dashboard, training code, Wokwi bench and tests |
| `generations/gen2-st3215/` | Planar control code and shared ESP32 firmware |
| `gen3-experimental-3d/cad/segments_v1/` | Parametric head, mid and tail geometry |
| `generations/gen3-experimental-3d/cad/` | SolidWorks V2 and vendor STEP references |
| `tests/` and `tools/` | Checks that span source directories |

Run these from the repository root after installing the dashboard dependencies. Browser tests also use Playwright and Chromium.

```powershell
python -m pip install playwright
python -m playwright install chromium
python -B tools/verify_layout.py
python -B tools/verify_docs.py
python -B -m unittest discover -s tests
python -B -m unittest discover -s generations/gen3-experimental-3d/tests
python -B -m unittest discover -s generations/gen2-st3215/tests -p test_offline.py
Get-ChildItem generations/gen3-experimental-3d/tests/test_*.cjs | ForEach-Object { node $_.FullName }
pio run -e receiver_gen2_1 -e transmitter_gen2_1 -e sensor_gen2_1
```
