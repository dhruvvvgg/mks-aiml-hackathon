"""Run every experiment script and render docs/generated/EXPERIMENTS.md.

    PYTHONPATH=src python -m experiments.run_all [--fast] [--only name ...] [--features-convert DIR]

Not part of `make all`: the full set takes about an hour (feature_ablations retrains LightGBM about 40 times).
Needs outputs/ from `make all` (backtest_predictions, order_cycles, ..., outputs/cache).
  --fast               skip the slow scripts (feature_ablations retrain, twopart, temporal_aggregation)
  --only a b           run only these scripts
  --features-convert D score stored sprint 3 forecasts (D/preds/*.parquet) instead of retraining the
                       feature ablations; rows are then tagged "converted from sprint 3 run"
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

SCRIPTS = ["discovery_stats", "launch_loo", "level_models", "generative_study", "reconciliation", "ev_variants",
           "segment_ensembles", "temporal_aggregation", "twopart", "feature_ablations"]
SLOW = {"temporal_aggregation", "twopart", "feature_ablations"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--features-convert", default=None)
    a = ap.parse_args()
    env = dict(os.environ, PYTHONPATH=os.environ.get("PYTHONPATH", "src") or "src")
    todo = a.only or [s for s in SCRIPTS if not (a.fast and s in SLOW)]
    for s in todo:
        cmd = [sys.executable, "-m", f"experiments.{s}"]
        if s == "feature_ablations":
            cmd += ["--convert", a.features_convert] if a.features_convert else ["--rerun"]
        t0 = time.time()
        print("==", " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True, env=env)
        print(f"== {s} done in {time.time() - t0:.0f}s", flush=True)
    from celeris import experiments_report
    print("wrote", experiments_report.render())


if __name__ == "__main__":
    sys.path.insert(0, "src")
    main()
