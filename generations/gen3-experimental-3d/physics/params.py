"""Physical values of the robot, each with a status and a source."""
import functools
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP_PATH = ROOT / "joint_map.json"
PARAMS_PATH = ROOT / "robot_params.json"
CAD = ROOT / "backend/web_dashboard/static/models/gen3-cad.json"


def load_params(path=PARAMS_PATH):
    """Return {group: {name: value}} without the provenance."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {group: {name: row["value"] for name, row in rows.items()}
            for group, rows in raw.items() if not group.startswith("_")}


@functools.lru_cache(maxsize=1)
def body_lengths():
    """Lengths of the straight robot in metres, read from the CAD model.

    tail_m: last joint to the end of the tail. head_x: head reference ahead of the body's middle. half: half the length.
    """
    bodies = json.loads(CAD.read_text(encoding="utf-8"))["bodies"]
    first, last = bodies[0], bodies[-1]
    front = first["center"][0] + first["size"][0] / 2
    tail = last["size"][0] / 2 - last["center"][0]
    back = last["origin"][0] - tail
    return dict(tail_m=tail, head_x=-(front + back) / 2, half=(front - back) / 2)


def body_id():
    """Changes with the weights, motors, skin, body shape or joint travel, so calibration for another body is not reused."""
    cad = json.loads(CAD.read_text(encoding="utf-8"))["bodies"]
    joints = json.loads(MAP_PATH.read_text(encoding="utf-8"))["joints"]
    values = [load_params(), [[b.get(k) for k in ("origin", "center", "size")] for b in cad],
              [[j["axis"], sorted((j["min"] - j["zero"], j["max"] - j["zero"]) if j["sign"] > 0 else (j["zero"] - j["max"], j["zero"] - j["min"]))]
               for j in joints]]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:12]


def estimates(path=PARAMS_PATH):
    """Names of values that are still guesses."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [f"{group}.{name}" for group, rows in raw.items() if not group.startswith("_")
            for name, row in rows.items() if row["status"] == "estimate"]
