"""Customer-level generative model: variants, ensemble with the hybrid, and the parameter grid.

Port of the sprint 3 B_gen / B_port experiments onto celeris.generative (the production module).
Writes two tables:
  generative_variants  no-trend / trend / 36-month-window variants with the scratch interval settings
                       (seed 11, sig 0.05 / 0.08), and the chosen production settings (seed 7), each as
                       median or mean, raw or rescaled per family to the cycle total, plus the 50/50
                       average with the sprint 2 hybrid. Lifecycle factor applied as in the pipeline.
  generative_grid      11 parameter combinations scored on the three early origins only
                       (origin = "early": 2023-04, 2023-10, 2024-04), the way the parameters were chosen.
Usage: python -m experiments.generative_study   (about 3 minutes)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from experiments import common as C
from celeris import generative as G, scorecard as SC
from celeris.data import load

EARLY = C.ORIGINS[:3]
D = load()
E = C.eval_rows()
HAS_HQ = "p10_lgb" in E and "p90_lgb" in E
BASE = E[["origin", "sid", "h", "Family_Code", "cycle", "dormant", "lc", "sprint2_hybrid"]].copy()
if HAS_HQ:
    BASE["hp10"], BASE["hp90"] = E.p10_lgb, E.p90_lgb


def gen(origins, seed=7, **kw) -> pd.DataFrame:
    fr = []
    for o in origins:
        f = G.generate(D, D.col(o), seed=seed, **kw)
        f["origin"] = o
        fr.append(f[["origin", "sid", "h", "mean", "median", "p10", "p90"]])
    return pd.concat(fr, ignore_index=True)


def prep(f: pd.DataFrame, origins, rescale: bool) -> pd.DataFrame:
    x = BASE[BASE.origin.isin(origins)].merge(f, on=["origin", "sid", "h"], how="left")
    x = x.fillna({"mean": 0, "median": 0, "p10": 0, "p90": 0})
    if rescale:
        live = ~x.dormant
        num = (x.cycle * live).groupby([x.origin, x.Family_Code]).transform("sum")
        den = (x["mean"] * live).groupby([x.origin, x.Family_Code]).transform("sum")
        a = (num / den.replace(0, np.nan)).fillna(1.0)
        for c in ["mean", "median", "p10", "p90"]:
            x[c] = x[c] * a
    for c in ["mean", "median", "p10", "p90"]:
        x[c] = x[c] * x.lc
    return x


def score(x: pd.DataFrame, point: str, name: str, origins, avg: bool = False) -> dict:
    m = E[E.origin.isin(origins)].drop(columns=["p10", "p90", "p50"], errors="ignore").merge(
        x[["origin", "sid", "h", "mean", "median", "p10", "p90"] + (["hp10", "hp90"] if HAS_HQ else [])], on=["origin", "sid", "h"])
    if avg:
        m["p50"] = 0.5 * m[point] + 0.5 * m.sprint2_hybrid
        if HAS_HQ:
            m["q10"], m["q90"] = 0.5 * m.p10 + 0.5 * m.hp10, 0.5 * m.p90 + 0.5 * m.hp90
            return SC.score(m, "p50", "q10", "q90", name=name)
        return SC.score(m, "p50", name=name)
    m["p50"] = m[point]
    return SC.score(m, "p50", "p10", "p90", name=name)


def variants_table() -> pd.DataFrame:
    NAME = "generative_variants"
    parts = [C.tidy(NAME, "reference", k, sc) for k, sc in C.baseline_rows().items()]
    cfgs = {
        "no_trend_seed11": dict(seed=11, sig0=0.05, sig1=0.08, trend_damp=0.0),
        "trend_seed11": dict(seed=11, sig0=0.05, sig1=0.08),
        "trend_w36_seed11": dict(seed=11, sig0=0.05, sig1=0.08, level_window=36),
        "chosen_seed7": dict(seed=7),
    }
    for cn, kw in cfgs.items():
        f = gen(C.ORIGINS, **kw)
        for rs in (False, True):
            x = prep(f, C.ORIGINS, rs)
            for pt in ("mean", "median"):
                v = f"{cn}|{pt}{'_rs' if rs else '_raw'}"
                parts.append(C.tidy(NAME, "generative model", v, score(x, pt, v, C.ORIGINS)))
                if rs:
                    v = f"{cn}|avg_hybrid({pt}_rs)"
                    parts.append(C.tidy(NAME, "ensemble with hybrid", v, score(x, pt, v, C.ORIGINS, avg=True)))
    return C.write_table(NAME, parts)


def grid_table() -> pd.DataFrame:
    NAME = "generative_grid"
    parts = []
    combos = []
    for d in (0.25, 0.5):
        for W in (24, 36):
            for cr, cm in ((0.6, 2), (0.5, 3)):
                combos.append(dict(trend_damp=d, level_window=W, clos_rate=cr, clos_min=cm))
    best = None
    for kw in combos:
        f = gen(EARLY, **kw)
        r = score(prep(f, EARLY, True), "mean", "t", EARLY)
        if best is None or r["row_wape"] < best[0]:
            best = (r["row_wape"], kw)
        parts.append((kw, r, score(prep(f, EARLY, False), "median", "t", EARLY)))
    out = []
    for kw, r, rm in parts:
        v = "damp{trend_damp}_W{level_window}_closure{clos_rate}/{clos_min}".format(**kw)
        out.append(_grid_rows(NAME, "stage A", v, r, rm))
    for s0, s1 in ((0.03, 0.05), (0.08, 0.15), (0.05, 0.15)):
        kw = dict(best[1], sig0=s0, sig1=s1)
        f = gen(EARLY, **kw)
        r = score(prep(f, EARLY, True), "mean", "t", EARLY)
        rm = score(prep(f, EARLY, False), "median", "t", EARLY)
        out.append(_grid_rows(NAME, "stage B", "damp{trend_damp}_W{level_window}_sig{sig0}/{sig1}".format(**kw), r, rm))
    return C.write_table(NAME, out)


def _grid_rows(name, stage, v, r, rm) -> pd.DataFrame:
    t = []
    for metric, val in [("row_wape_mean_rs", r["row_wape"]), ("bias_mean_rs", r["bias"]),
                        ("row_wape_median_raw", rm["row_wape"]), ("pinball_p10", r["pinball_p10"]),
                        ("pinball_p90", r["pinball_p90"]), ("coverage_80", r["coverage_80"]),
                        ("ev_bias_mean_rs", r["ev_bias"])]:
        t.append(C.long(name, stage, v, "early", metric, val))
    return pd.DataFrame(t)


if __name__ == "__main__":
    variants_table()
    grid_table()
