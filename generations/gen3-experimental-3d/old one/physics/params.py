"""Physical values of the robot, each with a status and a source."""
import json
from pathlib import Path

PARAMS_PATH = Path(__file__).resolve().parents[1] / "robot_params.json"


def load_params(path=PARAMS_PATH):
    """Return {group: {name: value}} without the provenance."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {group: {name: row["value"] for name, row in rows.items()}
            for group, rows in raw.items() if not group.startswith("_")}


def estimates(path=PARAMS_PATH):
    """Names of values that are still guesses."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [f"{group}.{name}" for group, rows in raw.items() if not group.startswith("_")
            for name, row in rows.items() if row["status"] == "estimate"]
