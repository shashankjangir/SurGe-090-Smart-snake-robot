"""Export a standalone Gen 3 12-DOF URDF for Isaac Lab, MuJoCo, or Colab PPO training."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gait import load_map  # noqa: E402
from simulation import MODELS, robot_xml  # noqa: E402

DEFAULT_OUT = ROOT / "training" / "gen3_snake.urdf"


def export_urdf(out_path: Path = DEFAULT_OUT, *, mass: float = 0.25, relative_meshes: bool = True) -> Path:
    """Write the calibrated 12-DOF Gen 3 URDF to out_path and return the path."""
    config = load_map()
    xml = robot_xml(config, None, mass)
    if relative_meshes:
        abs_prefix = MODELS.as_posix().rstrip("/") + "/"
        rel_prefix = "../backend/web_dashboard/static/models/"
        xml = xml.replace(abs_prefix, rel_prefix)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(xml + "\n", encoding="utf-8")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Gen 3 12-DOF URDF for GPU RL")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--mass", type=float, default=0.25)
    parser.add_argument("--abs-meshes", action="store_true")
    args = parser.parse_args()
    path = export_urdf(args.out, mass=args.mass, relative_meshes=not args.abs_meshes)
    print(f"Exported {path}")


if __name__ == "__main__":
    main()
