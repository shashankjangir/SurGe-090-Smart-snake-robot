"""The old PyBullet simulation, on its own.

It knows nothing about the robot, the joint map, presets, routes, runs, the gamepad or the main (MuJoCo)
simulation, and none of them know about it. It keeps its state in memory and writes no files.
"""
import importlib.util
import math
import threading
import time

from flask import jsonify, request

from gait import JOINT_IDS, number, targets_at

STEP = 0.05
RAMP = 2
SPEED = 3000
LIMITS = {"yaw": (0, 90), "pitch": (0, 90), "frequency": (-0.6, 0.6), "lag": (-180, 180), "offset": (-180, 180),
          "friction": (0.1, 2), "duration": (5, 120)}
# A plain 12-joint snake. Deliberately not read from joint_map.json.
CONFIG = {"joints": [{"id": i, "axis": "pitch" if i % 2 else "yaw", "sign": 1, "zero": 2048, "min": 796, "max": 3300}
                     for i in JOINT_IDS]}


class OldPybullet:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.thread = None
        self.state = {"running": False, "elapsed": 0, "duration": 0, "distance_cm": 0, "poses": None, "error": None}

    def snapshot(self):
        with self.lock:
            return dict(self.state, available=importlib.util.find_spec("pybullet") is not None)

    def start(self, data):
        settings = {key: number(data.get(key), key, *limits) for key, limits in LIMITS.items()}
        with self.lock:
            if self.state["running"]:
                raise RuntimeError("The PyBullet simulation is already running")
            self.cancel = threading.Event()
            self.state.update(running=True, elapsed=0, duration=settings["duration"], distance_cm=0, poses=None, error=None)
            self.thread = threading.Thread(target=self._run, args=(settings, self.cancel), daemon=True)
            self.thread.start()

    def stop(self):
        self.cancel.set()

    def close(self):
        self.stop()
        if self.thread:
            self.thread.join(5)

    def _run(self, settings, cancel):
        sim = error = None
        try:
            from simulation import SimulationInterface
            sim = SimulationInterface(CONFIG, headless=True)
            sim.connect()
            sim.reset(lateral_friction=settings["friction"])
            sim.start()
            origin = sim.center_of_mass()
            wave = [math.radians(settings[key]) for key in ("lag", "offset")]
            began = time.monotonic()
            for step in range(round(settings["duration"] / STEP)):
                now = step * STEP
                sim.write_positions({k: round(v) for k, v in targets_at(
                    now, CONFIG, math.radians(settings["yaw"]), math.radians(settings["pitch"]), 0,
                    settings["frequency"], *wave, settings["duration"], RAMP).items()}, SPEED)
                sim.step(STEP)
                centre = sim.center_of_mass()
                with self.lock:
                    self.state.update(elapsed=round(now + STEP, 2), poses=sim.link_poses(),
                                      distance_cm=round(100 * math.dist(centre[:2], origin[:2]), 1))
                if cancel.wait(max(0, began + now + STEP - time.monotonic())):
                    break
        except ModuleNotFoundError:
            error = "PyBullet is not installed on this computer."
        except Exception as exc:
            error = f"The PyBullet simulation stopped: {exc}"
        finally:
            try:
                if sim:
                    sim.disconnect()
            finally:
                with self.lock:
                    self.state.update(running=False, error=error)


def register(app):
    old = app.config["OLD_PYBULLET"] = OldPybullet()

    @app.get("/api/old/pybullet")
    def old_pybullet_state():
        return jsonify(old.snapshot())

    @app.post("/api/old/pybullet/start")
    def old_pybullet_start():
        old.start(request.get_json(silent=True) or {})
        return jsonify(success=True), 202

    @app.post("/api/old/pybullet/stop")
    def old_pybullet_stop():
        old.stop()
        return jsonify(success=True)
