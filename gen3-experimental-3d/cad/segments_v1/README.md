# Gen 3 CAD

I use the [SolidWorks V2 folder](../../../generations/gen3-experimental-3d/cad/3D_motion_parts/V2/) for the latest native assembly and parts. The dashboard’s separate mesh has been extended to match the 12-joint simulation. Its geometry still needs a fit check against the physical build.

This directory is the parametric design for the original 10-joint prototype. It generates the head, mid and tail shells. The geometry uses the [ST3215 reference](../../../generations/gen3-experimental-3d/cad/ST3215.step) and [ESP32 driver-board reference](../../../generations/gen3-experimental-3d/cad/Servo%20Driver%20with%20ESP32.step). To regenerate the prototype geometry, install build123d, trimesh and NumPy, then run this from the repository root:

```powershell
python gen3-experimental-3d/cad/segments_v1/export.py
```

Check fits, cable clearance and loads before fabrication.
