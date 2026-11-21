"""Launch levels for replacement SKUs, leave-one-pair-out (docs/DECISIONS.md D33 and D44).

Input: outputs/launch_replacement_backtest.parquet (written by the backtest): each of the six past
successors forecast for its first 19 months with only pre-launch information, under three level choices:
reference_level (family x region level of established series), predecessor_level, and blend (geometric
mean of the two, the production choice).
Leave-one-pair-out: for each held-out successor the level choice with the lowest WAPE on the other five
successors is picked and scored on the held-out one; the pooled LOO result is the score of those picks.
Also the pooled score of each choice and the blend's WAPE / bias per pair.
Usage: python -m experiments.launch_loo   (seconds)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from experiments import common as C

NAME = "launch_loo"
CHOICES = ["reference_level", "predecessor_level", "blend"]


def wape(g, c):
    return float(np.abs(g.y - g[c]).sum() / g.y.sum())


def bias(g, c):
    return float(g[c].sum() / g.y.sum() - 1)


def main():
    R = pd.read_parquet(C.OUT / "launch_replacement_backtest.parquet")
    parts = []
    for c in CHOICES:
        parts += [C.long(NAME, "pooled, six pairs", c, "all", "wape", wape(R, c)),
                  C.long(NAME, "pooled, six pairs", c, "all", "bias", bias(R, c))]
    picks, chosen = [], {}
    for sku in sorted(R.SKU_ID.unique()):
        rest, held = R[R.SKU_ID != sku], R[R.SKU_ID == sku]
        best = min(CHOICES, key=lambda c: wape(rest, c))
        chosen[sku] = best
        picks.append(held.assign(f=held[best]))
        parts.append(C.long(NAME, "fold", f"held out {sku}", "all", "chose_blend", float(best == "blend")))
    P = pd.concat(picks)
    parts += [C.long(NAME, "leave-one-pair-out", "selected level", "all", "wape", wape(P, "f")),
              C.long(NAME, "leave-one-pair-out", "selected level", "all", "bias", bias(P, "f")),
              C.long(NAME, "leave-one-pair-out", "selected level", "all", "folds_choosing_blend",
                     float(sum(v == "blend" for v in chosen.values()))),
              C.long(NAME, "leave-one-pair-out", "selected level", "all", "folds", float(len(chosen))),
              C.long(NAME, "leave-one-pair-out", "selected level", "all", "rows", float(len(P)))]
    for sku, g in R.groupby("SKU_ID"):
        for c in CHOICES:
            parts += [C.long(NAME, "per pair", f"{sku} {c}", "all", "wape", wape(g, c)),
                      C.long(NAME, "per pair", f"{sku} {c}", "all", "bias", bias(g, c))]
    pb = [bias(g, "blend") for _, g in R.groupby("SKU_ID")]
    parts += [C.long(NAME, "per pair", "blend range", "all", "bias_min", min(pb)),
              C.long(NAME, "per pair", "blend range", "all", "bias_max", max(pb))]
    C.write_table(NAME, parts)


if __name__ == "__main__":
    main()
