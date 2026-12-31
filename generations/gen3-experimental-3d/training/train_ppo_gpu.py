"""GPU/Cloud PPO CPG-RL trainer for SurGe-090 Gen 3 (exports residual_policy.onnx).

Run on Google Colab or an NVIDIA RTX machine:
    pip install mujoco gymnasium stable-baselines3 torch onnx
    python -m training.train_ppo_gpu --timesteps 500000 --envs 16

The trained actor is exported to `training/residual_policy.onnx` and automatically
loaded by `Gen3Control` when `closed_loop=True`.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gait import COUNTS_PER_RADIAN, NUM_JOINTS, load_map, targets_at  # noqa: E402
from tools.export_urdf import export_urdf  # noqa: E402

ONNX_OUT = Path(__file__).with_name("residual_policy.onnx")
MAX_RESIDUAL_RAD = math.radians(15.0)


def build_mujoco_xml(config: dict) -> str:
    """Build a self-contained MuJoCo MJCF with floor plane, freejoint, 12 alternating joints, and position servos."""
    import json
    from simulation import MODELS

    cad_path = MODELS / "gen3-cad.json"
    assembly = json.loads(cad_path.read_text(encoding="utf-8")) if cad_path.exists() else None

    bodies_xml = []
    actuators_xml = []

    def link_geom(idx: int) -> str:
        span = 0.058 if assembly is None else abs(assembly["bodies"][max(idx, 1)]["origin"][0] - assembly["bodies"][max(idx, 1) - 1]["origin"][0])
        h = 0.04 if assembly is None or "size" not in assembly["bodies"][idx] else min(assembly["bodies"][idx]["size"][1:])
        r = h / 2.0
        cx = -span / 2.0 if assembly is None else float(assembly["bodies"][idx]["center"][0])
        return f'<geom name="g{idx}" type="capsule" fromto="{cx - span*0.42:.4f} 0 0 {cx + span*0.42:.4f} 0 0" size="{r:.4f}" mass="0.25"/>'

    # Recursively nest child links head-to-tail
    inner = ""
    for idx in range(NUM_JOINTS, 0, -1):
        j = config["joints"][idx - 1]
        axis = "0 0 1" if j["axis"] == "yaw" else "0 1 0"
        lo_hi = [(j[k] - j["zero"]) / (j["sign"] * COUNTS_PER_RADIAN) for k in ("min", "max")]
        lo, hi = min(lo_hi), max(lo_hi)
        dx = -0.058 if assembly is None else float(assembly["bodies"][idx]["origin"][0] - assembly["bodies"][idx - 1]["origin"][0])
        jname = f"servo{j['id']}"
        inner = (
            f'<body name="link{idx}" pos="{dx:.5f} 0 0">'
            f'<joint name="{jname}" type="hinge" axis="{axis}" range="{lo:.4f} {hi:.4f}" damping="0.35"/>'
            f'{link_geom(idx)}{inner}</body>'
        )
        actuators_xml.append(
            f'<position name="act{j["id"]}" joint="{jname}" kp="18.0" ctrlrange="{lo:.4f} {hi:.4f}" forcerange="-2.72 2.72"/>'
        )

    return f"""<mujoco model="gen3_snake">
  <compiler angle="radian"/>
  <option timestep="0.004" gravity="0 0 -9.81"/>
  <worldbody>
    <geom name="floor" type="plane" size="10 10 0.1" friction="0.8 0.005 0.0001"/>
    <body name="link0" pos="0 0 0.06">
      <freejoint name="root"/>
      {link_geom(0)}
      {inner}
    </body>
  </worldbody>
  <actuator>
    {''.join(reversed(actuators_xml))}
  </actuator>
</mujoco>"""


def make_snake_env(urdf_path: Path, config: dict):
    """Build a Gymnasium 20 Hz CPG-RL environment backed by MuJoCo."""
    import gymnasium as gym
    import mujoco
    from gymnasium import spaces

    mjcf_xml = build_mujoco_xml(config)

    class Gen3SnakeCPGEnv(gym.Env):
        def __init__(self):
            super().__init__()
            self.model = mujoco.MjModel.from_xml_string(mjcf_xml)
            self.data = mujoco.MjData(self.model)
            self.dt = 0.05
            self.substeps = max(1, round(self.dt / self.model.opt.timestep))
            self.rng = np.random.default_rng()
            # obs: 12 pos_err + 12 joint_vel + roll + pitch + yaw_rate + prev_action (12) = 39
            self.observation_space = spaces.Box(-10.0, 10.0, shape=(39,), dtype=np.float32)
            self.action_space = spaces.Box(-1.0, 1.0, shape=(NUM_JOINTS,), dtype=np.float32)
            self.prev_action = np.zeros(NUM_JOINTS, dtype=np.float32)
            self.t = 0.0

        def _obs(self, target_rad: np.ndarray) -> np.ndarray:
            q = self.data.qpos[7 : 7 + NUM_JOINTS]
            qd = self.data.qvel[6 : 6 + NUM_JOINTS]
            qw, qx, qy, qz = self.data.qpos[3:7]
            roll = math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy))
            pitch = math.asin(max(-1.0, min(1.0, 2 * (qw * qy - qz * qx))))
            yaw_rate = float(self.data.qvel[5])
            err = np.clip((target_rad - q) / 0.5, -5.0, 5.0)
            vel = np.clip(qd / 5.0, -5.0, 5.0)
            return np.concatenate([err, vel, [roll, pitch, yaw_rate], self.prev_action]).astype(np.float32)

        def _base_rad(self, t: float) -> np.ndarray:
            targets = targets_at(
                t, config, math.radians(38.0), math.radians(18.0), 0.0,
                0.35, math.radians(65.0), math.radians(-90.0), 20.0, 2.0, pitch_freq_ratio=2.0,
            )
            return np.array(
                [(targets[j["id"]] - j["zero"]) / (j["sign"] * COUNTS_PER_RADIAN) for j in config["joints"]],
                dtype=np.float64,
            )

        def reset(self, *, seed=None, options=None):
            super().reset(seed=seed)
            if seed is not None:
                self.rng = np.random.default_rng(seed)
            mujoco.mj_resetData(self.model, self.data)
            # Randomize surface friction from anisotropic (0.1) to 1:1 isotropic (1.0)
            mu = float(self.rng.uniform(0.30, 1.25))
            self.model.geom_friction[:, 0] = mu
            self.prev_action.fill(0.0)
            self.t = 0.0
            return self._obs(self._base_rad(0.0)), {}

        def step(self, action):
            action = np.clip(action, -1.0, 1.0).astype(np.float32)
            x0 = float(self.data.qpos[0])
            y0 = float(self.data.qpos[1])
            base_rad = self._base_rad(self.t)
            cmd_rad = np.clip(base_rad + action * MAX_RESIDUAL_RAD, -math.radians(110.0), math.radians(110.0))
            self.data.ctrl[:NUM_JOINTS] = cmd_rad
            for _ in range(self.substeps):
                mujoco.mj_step(self.model, self.data)
            self.t += self.dt

            dx = float(self.data.qpos[0]) - x0
            dy = float(self.data.qpos[1]) - y0
            qw, qx, qy, qz = self.data.qpos[3:7]
            roll = abs(math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy)))
            power = float(np.sum(np.abs(self.data.qfrc_actuator[6 : 6 + NUM_JOINTS] * self.data.qvel[6 : 6 + NUM_JOINTS])))
            smooth = float(np.sum((action - self.prev_action) ** 2))
            sideways_pen = 1.25 * abs(dy / self.dt) + 0.50 * max(0.0, abs(float(self.data.qpos[1])) - 0.10)
            reward = (dx / self.dt) - sideways_pen - 0.8 * max(0.0, roll - 0.35) - 0.01 * power - 0.05 * smooth
            self.prev_action = action
            terminated = bool(roll > 1.35)
            truncated = bool(self.t >= 10.0)
            return self._obs(self._base_rad(self.t)), float(reward), terminated, truncated, {}

    return Gen3SnakeCPGEnv


def make_selector_env(urdf_path: Path, config: dict, repertoire_path: Path | None = None):
    """Phase 3: MuJoCo 20 Hz path-following env outputting gait-selection weights + 12-D residuals."""
    import gymnasium as gym
    import mujoco
    from gymnasium import spaces
    from training.autonomous_brain import FALLBACK_GAITS
    from training.repertoire import REPERTOIRE_PATH, load_repertoire

    mjcf_xml = build_mujoco_xml(config)
    cells = load_repertoire(repertoire_path or REPERTOIRE_PATH).get("cells", {})
    basis: list[dict[str, float]] = []
    seen: set[str] = set()
    for cell in sorted(cells.values(), key=lambda c: float(c.get("score", 0.0)), reverse=True):
        st = str(cell.get("stage", ""))
        p = cell.get("params") or {}
        if st and st not in seen and all(k in p for k in ("yaw", "pitch", "frequency", "lag", "offset")):
            basis.append({
                "yaw": float(p["yaw"]), "pitch": float(p["pitch"]), "bias": float(p.get("bias", 0.0)),
                "frequency": float(p["frequency"]), "lag": float(p["lag"]), "offset": float(p["offset"]),
                "pitch_freq_ratio": float(p.get("pitch_freq_ratio", 1.0)),
            })
            seen.add(st)
        if len(basis) >= 6:
            break
    for st, p in FALLBACK_GAITS.items():
        if len(basis) >= 6:
            break
        if st not in seen:
            basis.append(dict(p))
            seen.add(st)
    n_gaits = len(basis)

    class Gen3PathSelectorEnv(gym.Env):
        def __init__(self):
            super().__init__()
            self.model = mujoco.MjModel.from_xml_string(mjcf_xml)
            self.data = mujoco.MjData(self.model)
            self.dt = 0.05
            self.substeps = max(1, round(self.dt / self.model.opt.timestep))
            self.rng = np.random.default_rng()
            # 39 base + 6 path/traction: [heading_err, dist_wp, fwd_mps, yaw_dps, stall_norm, slick_flag]
            self.observation_space = spaces.Box(-10.0, 10.0, shape=(45,), dtype=np.float32)
            self.action_space = spaces.Box(-1.0, 1.0, shape=(n_gaits + NUM_JOINTS,), dtype=np.float32)
            self.prev_res = np.zeros(NUM_JOINTS, dtype=np.float32)
            self.t = 0.0
            self.phase = 0.0
            self.wp = np.array([1.5, 0.0], dtype=np.float64)
            self.prev_pos = np.zeros(2, dtype=np.float64)
            self.prev_yaw = 0.0
            self.stall_s = 0.0
            self.slick_flag = 0.0

        def _head_yaw(self) -> float:
            qw, qx, qy, qz = self.data.qpos[3:7]
            return math.atan2(2.0 * (qw * qz + qx * qy), 1.0 - 2.0 * (qy * qy + qz * qz))

        def _blend_targets(self, weights: np.ndarray) -> np.ndarray:
            exps = np.exp(weights - np.max(weights))
            w = exps / np.sum(exps)
            blend = {k: sum(float(w[i]) * basis[i][k] for i in range(n_gaits))
                     for k in ("yaw", "pitch", "bias", "frequency", "lag", "offset", "pitch_freq_ratio")}
            self.phase += 2.0 * math.pi * blend["frequency"] * self.dt
            targets = targets_at(
                self.t, config, math.radians(blend["yaw"]), math.radians(blend["pitch"]),
                math.radians(blend["bias"]), blend["frequency"], math.radians(blend["lag"]),
                math.radians(blend["offset"]), 20.0, 1.5, pitch_freq_ratio=blend["pitch_freq_ratio"],
            )
            return np.array(
                [(targets[j["id"]] - j["zero"]) / (j["sign"] * COUNTS_PER_RADIAN) for j in config["joints"]],
                dtype=np.float64,
            )

        def _obs(self, target_rad: np.ndarray, fwd_mps: float, yaw_dps: float) -> np.ndarray:
            q = self.data.qpos[7 : 7 + NUM_JOINTS]
            qd = self.data.qvel[6 : 6 + NUM_JOINTS]
            qw, qx, qy, qz = self.data.qpos[3:7]
            roll = math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy))
            pitch = math.asin(max(-1.0, min(1.0, 2 * (qw * qy - qz * qx))))
            yaw_rate = float(self.data.qvel[5])
            dx = float(self.wp[0] - self.data.qpos[0])
            dy = float(self.wp[1] - self.data.qpos[1])
            dist = math.hypot(dx, dy)
            h_err = (math.atan2(dy, dx) - self._head_yaw() + math.pi) % (2 * math.pi) - math.pi
            err = np.clip((target_rad - q) / 0.5, -5.0, 5.0)
            vel = np.clip(qd / 5.0, -5.0, 5.0)
            path_ctx = np.array([h_err, min(dist, 5.0), fwd_mps, yaw_dps / 30.0, min(self.stall_s / 5.0, 1.0), self.slick_flag], dtype=np.float32)
            return np.concatenate([err, vel, [roll, pitch, yaw_rate], self.prev_res, path_ctx]).astype(np.float32)

        def reset(self, *, seed=None, options=None):
            super().reset(seed=seed)
            if seed is not None:
                self.rng = np.random.default_rng(seed)
            mujoco.mj_resetData(self.model, self.data)
            mu = float(self.rng.uniform(0.25, 1.25))
            self.model.geom_friction[:, 0] = mu
            self.slick_flag = 1.0 if mu < 0.45 else 0.0
            angle = float(self.rng.uniform(-1.2, 1.2))
            dist = float(self.rng.uniform(1.0, 2.5))
            self.wp = np.array([dist * math.cos(angle), dist * math.sin(angle)], dtype=np.float64)
            self.prev_res.fill(0.0)
            self.t = 0.0
            self.phase = 0.0
            self.stall_s = 0.0
            self.prev_pos = np.array(self.data.qpos[:2], dtype=np.float64)
            self.prev_yaw = self._head_yaw()
            return self._obs(self._blend_targets(np.zeros(n_gaits)), 0.0, 0.0), {}

        def step(self, action):
            action = np.clip(action, -1.0, 1.0).astype(np.float32)
            gait_logits = action[:n_gaits]
            res_act = action[n_gaits:]
            d0 = math.hypot(self.wp[0] - self.data.qpos[0], self.wp[1] - self.data.qpos[1])
            base_rad = self._blend_targets(gait_logits)
            cmd_rad = np.clip(base_rad + res_act * MAX_RESIDUAL_RAD, -math.radians(110.0), math.radians(110.0))
            self.data.ctrl[:NUM_JOINTS] = cmd_rad
            for _ in range(self.substeps):
                mujoco.mj_step(self.model, self.data)
            self.t += self.dt
            pos_now = np.array(self.data.qpos[:2], dtype=np.float64)
            fwd_mps = float(np.linalg.norm(pos_now - self.prev_pos)) / self.dt
            yaw_now = self._head_yaw()
            yaw_dps = math.degrees(((yaw_now - self.prev_yaw + math.pi) % (2 * math.pi)) - math.pi) / self.dt
            self.stall_s = 0.0 if fwd_mps > 0.02 else (self.stall_s + self.dt)
            self.prev_pos, self.prev_yaw = pos_now, yaw_now

            d1 = math.hypot(self.wp[0] - pos_now[0], self.wp[1] - pos_now[1])
            progress = (d0 - d1) / self.dt
            qw, qx, qy, qz = self.data.qpos[3:7]
            roll = abs(math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy)))
            smooth = float(np.sum((res_act - self.prev_res) ** 2))
            reward = progress - 0.6 * max(0.0, roll - 0.35) - 0.04 * smooth + (3.0 if d1 < 0.15 else 0.0)
            self.prev_res = res_act
            terminated = bool(roll > 1.35 or d1 < 0.15)
            truncated = bool(self.t >= 12.0)
            return self._obs(base_rad, fwd_mps, yaw_dps), float(reward), terminated, truncated, {}

    return Gen3PathSelectorEnv


def export_sb3_to_onnx(model, out_path: Path = ONNX_OUT, obs_dim: int = 39) -> None:
    """Export Stable-Baselines3 PPO actor MLP to ONNX."""
    import torch

    class ActorWrapper(torch.nn.Module):
        def __init__(self, policy):
            super().__init__()
            self.extractor = policy.mlp_extractor.policy_net
            self.action_net = policy.action_net

        def forward(self, obs):
            return torch.clamp(self.action_net(self.extractor(obs)), -1.0, 1.0)  # PPO trained with clipped, not squashed, actions

    actor = ActorWrapper(model.policy).eval().cpu()
    dummy = torch.zeros(1, obs_dim, dtype=torch.float32)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(actor, dummy, str(out_path), input_names=["obs"], output_names=["action"], opset_version=14, dynamo=False)
    print(f"Exported ONNX policy -> {out_path}")


def _make_vec_env(urdf_path: Path, config: dict, mode: str = "residual"):
    if mode == "selector":
        return make_selector_env(urdf_path, config)()
    return make_snake_env(urdf_path, config)()


def main() -> None:
    parser = argparse.ArgumentParser(description="Train SurGe-090 Gen 3 PPO CPG-RL policy on GPU/Colab")
    parser.add_argument("--mode", choices=("residual", "selector"), default="residual")
    parser.add_argument("--timesteps", type=int, default=300_000)
    parser.add_argument("--envs", type=int, default=8)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out_path = args.out or (Path(__file__).with_name("selector_policy.onnx") if args.mode == "selector" else ONNX_OUT)
    obs_dim = 45 if args.mode == "selector" else 39

    from stable_baselines3 import PPO
    from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv

    urdf_path = export_urdf(relative_meshes=True)
    config = load_map()
    n_envs = max(1, args.envs)
    if n_envs == 1:
        vec_env = DummyVecEnv([lambda: _make_vec_env(urdf_path, config, args.mode)])
    else:
        vec_env = SubprocVecEnv([(lambda p=urdf_path, c=config, m=args.mode: _make_vec_env(p, c, m)) for _ in range(n_envs)])
    try:
        model = PPO("MlpPolicy", vec_env, verbose=1, n_steps=512, batch_size=256, learning_rate=3e-4)
        model.learn(total_timesteps=args.timesteps)
        export_sb3_to_onnx(model, out_path, obs_dim=obs_dim)
    finally:
        vec_env.close()


if __name__ == "__main__":
    main()
