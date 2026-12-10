# 12-servo Wokwi bench

I use this bench to see how the pitch and yaw commands travel from head to tail. Wokwi shows the commanded servo motion. Use PyBullet to study movement and ground contact.

Open this folder with the Wokwi VS Code extension and build its PlatformIO project, then start the simulation. If the joint map changes, regenerate the bench’s headers:

```powershell
python generations/gen3-experimental-3d/wokwi/sync_map.py
```

For the browser editor, start with the [original demo](https://wokwi.com/projects/467623718124707841) or create a new ESP32 Wokwi project. Copy the sketch, diagram, both headers and the library list. The serial monitor runs at 115200 baud. Send `run` for the default gait or `?` for the command list.
