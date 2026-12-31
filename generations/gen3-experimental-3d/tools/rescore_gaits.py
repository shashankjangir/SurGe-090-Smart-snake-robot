"""Score every saved gait again after the robot model changes, and rebuild the route brain's gait table.

Training keeps a new gait only if it beats the saved score, so scores from another body must not stay.
    python tools/rescore_gaits.py [--workers 6]
The wave settings are kept as starting points; nothing is retuned here, so motions still count as untrained.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from training import snake_caterpillar  # noqa: E402
from training.domain_rand import benchmark_suite  # noqa: E402
from training.repertoire import REPERTOIRE_PATH, update_repertoire  # noqa: E402
from training.train_gait import _eval_worker, _init_worker, evaluate_benchmark, load_best_gaits, save_best_gaits  # noqa: E402,F401


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    store, now = load_best_gaits(), datetime.now(timezone.utc).isoformat()
    REPERTOIRE_PATH.unlink(missing_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker) as pool:
        for stage, record in store["stages"].items():
            old = record.get("bench_score", 0)
            params = record["params"]
            if stage == "closed_loop_residual":     # feedback gains, scored on top of the plain S-wave
                params = dict(params, _base_params=store["stages"]["lateral_undulation"]["params"])
            bench = evaluate_benchmark(params, stage=stage, duration=10.0, ramp=2.0, pool=pool)
            record.update(bench_score=bench["score"], bench_metrics=bench, baseline_metrics=bench, rescored_at=now)
            if stage == snake_caterpillar.STAGE:
                record["train_count"] = 0  # offered on hardware only after training on this body
            elif stage != "closed_loop_residual" and bench["valid"]:
                update_repertoire(stage, record["params"], bench, duration=10.0)
            print(f"{stage:34s} {old:8.2f} -> {bench['score']:8.2f}  forward {bench['forward_m']:+.2f} m  sideways {bench['lateral_m']:+.2f} m", flush=True)
    store["updated_at"] = now
    save_best_gaits(store)
    print("Saved", len(store["stages"]), "gaits,", len(json.loads(REPERTOIRE_PATH.read_text(encoding='utf-8'))["cells"]), "route cells,",
          len(benchmark_suite()), "conditions each")


if __name__ == "__main__":
    main()
