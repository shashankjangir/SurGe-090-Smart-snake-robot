"""Check what this computer can run. Each test reports on its own, so one failure does not hide another."""
import json
import os
import platform
import shutil
import sys
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent
PROJECT = KIT.parent / "generations/gen3-experimental-3d"
sys.path.insert(0, str(PROJECT))
OUT = PROJECT / "training/lab_check.json"


def computer():
    return dict(system=platform.platform(), python=platform.python_version(), cpu_threads=os.cpu_count(),
                ssd_free_gb=round(shutil.disk_usage(KIT).free / 1e9, 1))


def pytorch_gpu():
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("PyTorch cannot see an NVIDIA GPU. It needs NVIDIA driver 580 or newer.")
    x = torch.randn(2048, 2048, device="cuda")
    (x @ x).sum().item()
    card = torch.cuda.get_device_properties(0)
    return dict(gpu=card.name, memory_gb=round(card.total_memory / 1e9, 1), torch=torch.__version__)


def speed(robots, device, seconds=5):
    """Robot control steps per second, including resets."""
    import numpy as np
    from training.goal_env import GoalEnv
    env = GoalEnv(robots, device=device, seed=1, level=4)
    try:
        env.reset()
        actions = env.rng.uniform(-1, 1, (robots, env.action_space.shape[0]))
        for _ in range(3):  # the first steps compile the GPU code
            env.step(actions)
        start, steps = time.perf_counter(), 0
        while time.perf_counter() - start < seconds:
            seen, *_ = env.step(actions)
            steps += robots
        if not np.isfinite(seen).all():
            raise RuntimeError(f"Physics became unstable with {robots} robots")
        return round(steps / (time.perf_counter() - start))
    finally:
        env.close()


def processor_physics():
    robots = 2 * (os.cpu_count() or 4)
    return dict(robots=robots, steps_per_second=speed(robots, "cpu"))


def gpu_physics():
    from training.backends import nvidia_available
    if not nvidia_available():
        raise RuntimeError("Warp cannot see an NVIDIA GPU. It needs NVIDIA driver 580 or newer.")
    speeds, stopped = {}, None
    for robots in (256, 512, 1024, 2048, 4096):
        try:
            speeds[robots] = speed(robots, "gpu")
            print(f"  {robots} robots: {speeds[robots]:,} steps/s", flush=True)
        except Exception as error:  # usually out of graphics memory
            if not speeds:
                raise
            stopped = f"{robots} robots failed: {error}"[:200]
            break
    # Fewer robots learn from the same steps with fresher data, so take the smallest near the best speed.
    best = next(r for r, s in speeds.items() if s >= 0.85 * max(speeds.values()))
    return dict(steps_per_second=speeds, recommended_robots=best, **({"stopped": stopped} if stopped else {}))


def main():
    report = {}
    for name, test in (("computer", computer), ("processor_physics", processor_physics), ("pytorch_gpu", pytorch_gpu), ("gpu_physics", gpu_physics)):
        print(f"Testing {name.replace('_', ' ')}", flush=True)
        try:
            report[name] = dict(ok=True, **test())
        except Exception as error:
            report[name] = dict(ok=False, error=f"{type(error).__name__}: {error}")
        print("  " + ("PASS " if report[name]["ok"] else "FAIL ") + str({k: v for k, v in report[name].items() if k != "ok"}), flush=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["gpu_physics"]["ok"] and report["pytorch_gpu"]["ok"]:
        print(f"\nGPU training is ready: {report['gpu_physics']['recommended_robots']} robots at once.")
        return 0
    if report["processor_physics"]["ok"]:
        print("\nTraining will run on the processor. That works, but it is slower than a GPU.")
        return 0
    print("\nTraining cannot run on this computer yet. See the FAIL lines above.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
