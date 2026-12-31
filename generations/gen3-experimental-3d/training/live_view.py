"""Lets the dashboard watch a training run. Only pacing and poses live here; learning state is never touched.

The dashboard writes view.json and the trainer writes live.json, so modes can change at any time during a run.
"""
import json
import os
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from physics.scenes import make_scene
from physics.servo import CONTROL_S
from training.gait_bank import FLOOR_NAMES, GAITS

RUNS_DIR = Path(__file__).with_name("policy_runs")
MODES, SPEEDS = ("fast", "live", "preview"), (0, 1, 2, 4)  # speed 0 is as fast as possible
DEFAULT_VIEW = dict(mode="fast", speed=1, robot=0, place=None, difficulty=0.3)
FRAME_S, WRITE_S, KEPT = 1 / 30, 0.25, 45


def replace_json(path, value):
    """Windows refuses the swap while the other program has the file open, so try briefly."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    for _ in range(5):
        try:
            os.replace(temporary, path)
            return True
        except PermissionError:
            time.sleep(0.002)
    return False


def read_view(folder=RUNS_DIR):
    try:
        return DEFAULT_VIEW | json.loads((Path(folder) / "view.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULT_VIEW)


class Recorder:
    """Recent link poses of one robot, with the attempts they belong to."""

    def __init__(self, model):
        import mujoco
        self.mujoco, self.model, self.data = mujoco, model, mujoco.MjData(model)
        self.links = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, f"link{i}") for i in range(model.nu + 1)]
        self.lock = threading.Lock()
        self.count = 0
        self.clear()

    def clear(self):
        with self.lock:
            self.frames, self.attempts, self.robot = deque(maxlen=KEPT), deque(maxlen=6), None

    def record(self, env, robot, result=None):
        """Call after every environment step; result belongs to the attempt that just ended."""
        now = time.time()
        if result and self.attempts and self.robot == robot:
            self.attempts[-1]["result"] = {k: result[k] for k in ("reached", "broken", "seconds", "distance")}
        fresh = bool(result) or robot != self.robot
        if not fresh and self.frames and now - self.frames[-1]["t"] < FRAME_S:
            return
        self.data.qpos[:] = env.backend.qpos[robot]
        self.mujoco.mj_kinematics(self.model, self.data)
        self.mujoco.mj_comPos(self.model, self.data)
        place = self.data.xipos[self.links] - np.r_[env.origin[robot], 0]
        poses = np.hstack([place, np.roll(self.data.xquat[self.links], -1, axis=1)])  # x, y, z, w
        play = env.controller.player
        with self.lock:
            if fresh:
                scene = env.scenes[robot]
                self.count += 1
                self.robot = robot
                self.attempts.append(dict(id=self.count, robot=robot, result=None, level=scene["level"],
                                          **{k: scene[k] for k in ("name", "label", "difficulty", "seed")}))
            self.frames.append(dict(t=now, attempt=self.count, clock=round(float(env.clock[robot]), 2),
                                    distance=round(float(env.distance[robot]), 3), gait=GAITS[play.gait[robot]],
                                    floor=FLOOR_NAMES[play.floor[robot]], poses=np.round(poses, 4).tolist()))

    def snapshot(self):
        with self.lock:
            return dict(frames=list(self.frames), attempts=[dict(a) for a in self.attempts])


class Pace:
    """Holds a loop to a multiple of real time without trying to catch up after a pause."""

    def __init__(self):
        self.due = 0.0

    def wait(self, speed):
        if not speed:
            return
        now = time.perf_counter()
        self.due = max(self.due + CONTROL_S / speed, now)
        time.sleep(max(0.0, min(self.due - now, CONTROL_S)))


class LiveView:
    def __init__(self, env, folder=RUNS_DIR):
        self.env, self.folder = env, Path(folder)
        self.view, self.checked, self.written = read_view(folder), 0.0, 0.0
        self.recorder, self.pace = Recorder(env.model), Pace()
        self.actor, self.steps, self.phase, self.problem = None, 0, "attempting", None
        self.thread, self.closed = None, False

    # --- called by the trainer ----------------------------------------------
    def after_step(self, infos):
        now = time.monotonic()
        if now - self.checked > 0.2:
            self.checked = now
            self._switch(read_view(self.folder))
        self.phase = "attempting"
        if self.view["mode"] == "live":
            robot = self.view["robot"] % self.env.num_envs
            self.recorder.record(self.env, robot, infos[robot].get("result"))
            self._write()
            self.pace.wait(self.view["speed"])

    def learning(self):
        """The robots stand still while the network learns from the attempts just collected."""
        self.phase = "learning"
        if self.view["mode"] == "live":
            self._write(force=True)

    def new_network(self, policy, steps):
        import copy

        from training.goal_network import Actor
        self.actor, self.steps = copy.deepcopy(Actor(policy)).cpu().eval(), steps

    def close(self):
        self.closed = True
        if self.thread:
            self.thread.join(5)
        try:
            (self.folder / "live.json").unlink(missing_ok=True)
        except OSError:
            pass  # the dashboard ignores an old file

    # --- modes ----------------------------------------------------------------
    def _switch(self, view):
        changed, self.view = view["mode"] != self.view["mode"], view
        if view["mode"] == "preview" and not (self.thread and self.thread.is_alive()) and not self.problem:
            self.recorder.clear()
            self.thread = threading.Thread(target=self._preview, daemon=True)
            self.thread.start()
        elif changed:
            if self.thread:
                self.thread.join(5)
            self.recorder.clear()
            self.problem = None

    def _preview(self):
        """A separate robot on the newest network. A fault here must not end the training run."""
        import torch

        from training.goal_env import GoalEnv
        env = None
        try:
            env = GoalEnv(1, device="cpu", randomize=False, table=self.env.table)
            env.practice = 1.0
            place, pace, seen = None, Pace(), None
            while self.view["mode"] == "preview" and not self.closed:
                view, env.level, env.learned = self.view, self.env.level, self.env.learned
                wanted = (view["place"], view["difficulty"]) if view["place"] else None
                if seen is None or wanted != place:
                    place = wanted
                    env.fixed = [make_scene(place[0], float(place[1]), 0)] if place else None
                    seen, self.recorder.robot = env.reset(), None
                with torch.no_grad():
                    action = self.actor(torch.as_tensor(seen)).numpy()
                seen, _, _, infos = env.step(action)
                self.recorder.record(env, 0, infos[0].get("result"))
                self._write()
                pace.wait(1)
        except Exception as error:
            self.problem = f"Preview stopped: {error}"
            self._write(force=True)
        finally:
            if env:
                env.close()

    def _write(self, force=False):
        if not force and time.monotonic() - self.written < WRITE_S:
            return
        self.written = time.monotonic()
        try:
            replace_json(self.folder / "live.json", dict(
                time=time.time(), mode=self.view["mode"], phase=self.phase, steps=self.steps, robots=self.env.num_envs,
                problem=self.problem, **self.recorder.snapshot()))
        except OSError:
            pass  # a missed picture is not worth stopping a run
