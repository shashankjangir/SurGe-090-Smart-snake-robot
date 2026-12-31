"""Autonomous path-to-niche gait selector & floor traction adaptation (Phases 1 & 2)."""
import json
import hashlib
import math
from collections import deque
from pathlib import Path
from typing import Any

from gait import validate_gait
from backend.surge_control.data.atomic_json import atomic_json
from training.repertoire import REPERTOIRE_PATH, load_repertoire

YAW_ONLY_STAGES = {
    "lateral_undulation",
    "escape_undulation",
    "reverse_undulation",
    "lateral_undulation_curve",
}
ISOTROPIC_STAGES = {
    "sinus_lift_2_1",
    "sinus_lift_2_1_turn",
    "tripod_caterpillar",
    "isotropic_tripod_arch",
    "lateral_rolling",
    "rolling_mirror",
    "rectilinear_creep",
    "rectilinear_high_arch",
}
TURNING_STAGES = {
    "turning_yaw",
    "lateral_undulation_curve",
    "sinus_lift_2_1_turn",
    "diagonal_sidewind_right",
    "diagonal_sidewind_left",
}
UNSTICK_STAGES = {
    "rectilinear_creep",
    "channel_concertina",
    "sidewinding_right",
    "sidewinding_left",
    "diagonal_sidewind_right",
    "diagonal_sidewind_left",
}

# Fallback gaits when repertoire.json has no entry for a needed regime yet.
FALLBACK_GAITS: dict[str, dict[str, Any]] = {
    "lateral_undulation": {"yaw": 44.7, "pitch": 0.0, "bias": 0.0, "frequency": 0.47, "lag": 75.7, "offset": 0.0, "pitch_freq_ratio": 1.0},
    "sinus_lift_2_1": {"yaw": 38.0, "pitch": 18.0, "bias": 0.0, "frequency": 0.35, "lag": 65.0, "offset": -90.0, "pitch_freq_ratio": 2.0},
    "sinus_lift_2_1_turn": {"yaw": 36.0, "pitch": 16.0, "bias": 12.0, "frequency": 0.32, "lag": 65.0, "offset": -90.0, "pitch_freq_ratio": 2.0},
    "turning_yaw": {"yaw": 28.0, "pitch": 10.7, "bias": 38.7, "frequency": 0.42, "lag": 79.2, "offset": 90.0, "pitch_freq_ratio": 1.0},
    "rectilinear_creep": {"yaw": 0.0, "pitch": 12.0, "bias": 5.0, "frequency": 0.20, "lag": 60.0, "offset": 0.0, "pitch_freq_ratio": 1.0},
    "isotropic_tripod_arch": {"yaw": 18.0, "pitch": 26.0, "bias": 0.0, "frequency": 0.25, "lag": 90.0, "offset": 45.0, "pitch_freq_ratio": 1.0},
}


def _wrap_angle(rad: float) -> float:
    return (rad + math.pi) % (2.0 * math.pi) - math.pi


class PathGaitBrain:
    """Selects and cross-fades repertoire gaits from route geometry and measured traction."""

    def __init__(
        self,
        repertoire_path: Path = REPERTOIRE_PATH,
        *,
        window_s: float = 2.5,
        min_switch_s: float = 1.2,
        transition_s: float = 0.75,
    ) -> None:
        self.repertoire_path = repertoire_path
        self.window_s = window_s
        self.min_switch_s = min_switch_s
        self.transition_s = transition_s
        self.cells = load_repertoire(repertoire_path).get("cells", {})
        self.history: deque[tuple[float, float, float]] = deque()
        self.last_attempt_t: float = -1e9
        self.active_stage: str | None = None
        self.active_params: dict[str, Any] = {}
        self.active_expected_mps: float = 0.08
        self.slick_floor: bool = False
        self.slick_until_t: float = -1e9
        self.last_reason: str = "init"
        self.actual_mps: float = 0.0
        self.progress_target: list[float] | None = None
        self.best_target_distance: float = math.inf
        self.last_progress_t: float = 0.0
        self.observations: dict[str, dict[str, Any]] = {}
        self.starting_stage = None
        self.starting_params = None
        self.last_observation = None
        self.tried_without_progress: set[str] = set()
        self.route_scores = {}
        try:
            self.route_scores = json.loads(repertoire_path.with_name("route_gaits.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def _candidates(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for cell in self.cells.values():
            p = cell.get("params") or {}
            if not all(k in p for k in ("yaw", "pitch", "frequency", "lag", "offset")):
                continue
            stage = str(cell.get("stage", "unknown"))
            m = cell.get("metrics") or {}
            dur = max(1.0, float(p.get("duration", 10.0)))
            out.append({
                "stage": stage,
                "params": dict(p),
                "score": float(cell.get("score", 0.0)),
                "fwd_mps": float(m.get("forward_m", 0.0)) / dur,
                "yaw_dps": float(m.get("delta_yaw_deg", 0.0)) / dur,
            })
        for stage, p in FALLBACK_GAITS.items():
            out.append({
                "stage": stage,
                "params": dict(p),
                "score": 0.0,
                "fwd_mps": 0.08 if stage != "rectilinear_creep" else 0.03,
                "yaw_dps": 8.0 if stage in TURNING_STAGES else 0.0,
            })
        for key, learned in self.route_scores.items():
            regime, _, stage = key.partition(":")
            if regime == "straight" and learned.get("params") and learned.get("seconds", 0) >= 2:
                speed = learned["progress_m"] / learned["seconds"]
                if speed > 0:
                    out.append({"stage": stage, "params": learned["params"], "score": 0.0,
                                "fwd_mps": speed, "yaw_dps": 0.0})
        return out

    def update_traction(self, head_pose: dict[str, Any], t: float) -> float:
        """Estimate sliding-window forward speed and detect slick 1:1 floor slip."""
        pos = head_pose["position"]
        self.history.append((float(t), float(pos[0]), float(pos[1])))
        while len(self.history) > 2 and (t - self.history[0][0]) > self.window_s:
            self.history.popleft()
        if len(self.history) < 2 or (self.history[-1][0] - self.history[0][0]) < 1.0:
            return self.actual_mps

        dt = self.history[-1][0] - self.history[0][0]
        dist = math.hypot(self.history[-1][1] - self.history[0][1], self.history[-1][2] - self.history[0][2])
        self.actual_mps = dist / max(1e-3, dt)

        if self.active_stage in YAW_ONLY_STAGES and self.active_expected_mps >= 0.04:
            if self.actual_mps < 0.35 * self.active_expected_mps:
                self.slick_floor = True
                self.slick_until_t = t + 8.0
        elif t > self.slick_until_t:
            self.slick_floor = False
        return self.actual_mps

    def select_gait(
        self,
        route_snapshot: dict[str, Any],
        head_pose: dict[str, Any],
        t: float,
        config: dict[str, Any],
        *,
        stall_time_s: float = 0.0,
        duration: float = 10.0,
        ramp: float = 2.0,
    ) -> tuple[str | None, dict[str, Any], str]:
        """Choose the highest-scoring safe repertoire gait for the current path segment."""
        self.update_traction(head_pose, t)
        target = route_snapshot.get("target")
        pos = head_pose["position"]
        if target is not None:
            dx = float(target[0]) - float(pos[0])
            dy = float(target[1]) - float(pos[1])
            dist = math.hypot(dx, dy)
            heading_err_deg = math.degrees(_wrap_angle(math.atan2(dy, dx) - float(head_pose["yaw"])))
        else:
            dist = 0.0
            heading_err_deg = 0.0

        if stall_time_s >= 3.0:
            regime = "stalled"
            desired_mps, desired_dps = 0.04, (6.0 if heading_err_deg >= 0 else -6.0)
        elif abs(heading_err_deg) >= 22.0:
            regime = "corner"
            desired_mps = 0.05 if dist < 0.4 else 0.09
            desired_dps = max(-15.0, min(15.0, heading_err_deg * 0.35))
        else:
            regime = "straight"
            desired_mps = 0.14 if dist > 0.6 else 0.08
            desired_dps = 0.0

        best_cand = None
        best_rank = (False, False, -math.inf)
        preferred = TURNING_STAGES if regime == "corner" else UNSTICK_STAGES if regime == "stalled" else None
        for cand in self._candidates():
            stage = cand["stage"]
            p = dict(cand["params"])
            # Flip bias/offset sign for turning gaits when the target is to the opposite side.
            if regime == "corner" and stage in TURNING_STAGES and heading_err_deg != 0.0:
                sign = 1.0 if heading_err_deg > 0 else -1.0
                if abs(float(p.get("bias", 0.0))) > 0.5:
                    p["bias"] = abs(float(p["bias"])) * sign
                elif stage.startswith("diagonal_sidewind"):
                    p["offset"] = abs(float(p["offset"])) * sign

            try:
                validate_gait(
                    config,
                    math.radians(float(p["yaw"])),
                    math.radians(float(p["pitch"])),
                    math.radians(float(p.get("bias", 0.0))),
                    float(p["frequency"]),
                    math.radians(float(p["lag"])),
                    math.radians(float(p["offset"])),
                    duration,
                    ramp,
                    speed=int(config.get("speed", 2144)),
                    pitch_freq_ratio=float(p.get("pitch_freq_ratio", 1.0)),
                )
            except ValueError:
                continue

            speed_err = abs(cand["fwd_mps"] - desired_mps)
            yaw_err = abs(cand["yaw_dps"] - desired_dps) / 10.0
            utility = 0.35 * cand["score"] - 2.0 * speed_err - 0.8 * yaw_err
            observed = self.route_scores.get(f"{regime}:{stage}", {})
            if observed.get("seconds", 0) >= 2:
                utility += max(-1.0, min(1.0, 5 * observed["progress_m"] / observed["seconds"]))
            if regime == "straight" and cand["fwd_mps"] > 0.06:
                utility += 0.6
            if self.slick_floor:
                if stage in YAW_ONLY_STAGES:
                    utility -= 2.5
                elif stage in ISOTROPIC_STAGES:
                    utility += 1.4

            rank = (stage not in self.tried_without_progress, preferred is not None and stage in preferred, utility)
            if rank > best_rank:
                best_rank = rank
                best_cand = (stage, p, cand["fwd_mps"])

        if best_cand is None:
            return None, {}, f"{regime}:no_gait_within_limits"

        stage, params, exp_mps = best_cand
        reason = f"{regime}{'+slick' if self.slick_floor else ''}"
        params = dict(params, expected_mps=max(0.03, exp_mps))
        return stage, params, reason

    def step(
        self,
        route,
        head_pose: dict[str, Any],
        t: float,
        config: dict[str, Any],
        generator,
    ) -> dict[str, Any]:
        """Evaluate path + traction and smoothly cross-fade generator parameters when needed."""
        target = route.target()
        if self.starting_params is None:
            angles = ("yaw", "pitch", "bias", "lag", "offset")
            self.starting_params = {key: math.degrees(generator.applied_settings[key]) for key in angles}
            self.starting_params.update(frequency=generator.applied_settings["frequency"],
                                        pitch_freq_ratio=generator.pitch_freq_ratio)
            signature = json.dumps(self.starting_params, sort_keys=True).encode()
            self.starting_stage = "route_" + hashlib.sha256(signature).hexdigest()[:12]
        if target is not None:
            distance = math.dist(head_pose["position"][:2], target)
            if target != self.progress_target or distance <= self.best_target_distance - .02:
                self.progress_target = target
                self.best_target_distance = distance
                self.last_progress_t = t
                self.tried_without_progress.clear()
        stall_time = max(0.0, t - self.last_progress_t)
        transition = generator.transition
        transitioning = transition and transition['state'] == 'transitioning'
        progress = self.last_observation
        self.last_observation = (target, distance, t) if target is not None else None
        if progress and target == progress[0] and not transitioning:
            dt = t - progress[2]
            if 0 < dt <= .3:
                regime = self.last_reason.split("+")[0].split(":")[0]
                key = f"{regime}:{self.active_stage or self.starting_stage}"
                result = self.observations.setdefault(key, {"seconds": 0., "progress_m": 0.})
                if self.active_stage is None:
                    result["params"] = self.starting_params
                result["seconds"] += dt
                result["progress_m"] += progress[1] - distance
        if not transitioning and t - self.last_attempt_t >= self.min_switch_s:
            self.last_attempt_t = t
            if stall_time >= 6 and self.active_stage:
                self.tried_without_progress.add(self.active_stage)
            stage, params, reason = self.select_gait(
                {"target": target}, head_pose, t, config, stall_time_s=stall_time,
                duration=generator.duration, ramp=generator.ramp,
            )
            if stage is None:
                self.last_reason = reason
            elif (self.active_stage is None and not reason.startswith("corner") and stall_time < 8
                  and not stage.startswith("route_")):
                # Let the selected starting waveform establish actual traction before replacing it.
                self.last_reason = "straight:starting_gait"
            elif stage != self.active_stage or params != self.active_params:
                settings = {k: float(params.get(k, 0.0)) for k in ("yaw", "pitch", "bias", "frequency", "lag", "offset")}
                try:
                    generator.request_update(
                        f"autonomous-{stage}-{t:.9f}", generator.current_revision, settings, t,
                        next_pitch_ratio=float(params.get("pitch_freq_ratio", 1.0)), minimum_transition=self.transition_s,
                    )
                except ValueError as exc:
                    self.last_reason = str(exc)
                    self.tried_without_progress.add(stage)
                else:
                    self.active_stage = stage
                    self.active_params = params
                    self.last_reason = reason
                    self.active_expected_mps = params["expected_mps"]
        else:
            self.update_traction(head_pose, t)

        return {
            "active_stage": self.active_stage,
            "reason": self.last_reason,
            "slick_floor": self.slick_floor,
            "actual_mps": round(self.actual_mps, 3),
            "expected_mps": round(self.active_expected_mps, 3),
        }

    def sync_observations(self):
        """Publish lightweight route learning only after the motion loop exits."""
        if not self.observations:
            return
        for key, sample in self.observations.items():
            previous = self.route_scores.setdefault(key, {"seconds": 0., "progress_m": 0.})
            previous["seconds"] += sample["seconds"]
            previous["progress_m"] += sample["progress_m"]
            if "params" in sample:
                previous["params"] = sample["params"]
        atomic_json(self.repertoire_path.with_name("route_gaits.json"), self.route_scores)
