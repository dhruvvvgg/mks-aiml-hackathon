"""Order timing and procurement quantiles on the clean backtest (sprint 4 gaps 2 and 3).

- order timing: balanced accuracy of "an order is due" (forecast >= 0.5 units, or the generative
  model's order probability >= 0.5) against "an order happened" (y > 0), for every candidate;
- reshape test: the blended P50 moved onto the best timing model's order months, each series'
  19-month total kept;
- quantile sources for procurement, each calibrated leave-one-origin-out per cycle group (the same
  method as the final intervals) so no source sees the origin it is scored on:
  (a) blended quantiles, (b) sprint 2 LightGBM hybrid quantiles, (c) blended quantiles recalibrated
  per cycle group x horizon bucket.
Writes outputs/order_timing.parquet and outputs/quantile_choice.parquet.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import hybrid
from . import scorecard as SC
from .paths import OUT

EARLY = ["2023-04", "2023-10", "2024-04"]
TIMING = {"final ensemble P50": "hybrid", "LightGBM hybrid": "hybrid_lgb", "generative mean": "generative",
          "order-cycle model": "cycle", "seasonal naive": "seasonal_naive",
          "generative order probability": "p_order"}


def balanced_acc(pred: np.ndarray, y: np.ndarray) -> float:
    act = y > 0
    return float(((pred & act).sum() / max(act.sum(), 1) + (~pred & ~act).sum() / max((~act).sum(), 1)) / 2)


def timing_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, col in TIMING.items():
        for sub, m in {"all": np.ones(len(df), bool), "early": df.origin.isin(EARLY).to_numpy(),
                       "late": df.origin.isin(SC.LATE).to_numpy(),
                       "non-monthly series": df.cyc_k.isin([2, 3, 4, 6]).to_numpy()}.items():
            x = df[m]
            pred = x[col].to_numpy() >= 0.5
            rows.append({"candidate": name, "column": col, "subset": sub,
                         "balanced_accuracy": balanced_acc(pred, x.y.to_numpy()),
                         "order_month_share_predicted": float(pred.mean()),
                         "order_month_share_actual": float((x.y > 0).mean())})
    return pd.DataFrame(rows)


def reshape(df: pd.DataFrame, p50: str, due: np.ndarray) -> np.ndarray:
    """Move each series' (origin x sid) P50 onto the months flagged `due`, keeping the 19-month total.
    Series with no due month keep their P50."""
    d = df[["origin", "sid"]].copy()
    d["v"] = df[p50].to_numpy()
    d["vd"] = np.where(due, d.v, 0.0)
    tot = d.groupby(["origin", "sid"]).v.transform("sum")
    totd = d.groupby(["origin", "sid"]).vd.transform("sum")
    return np.where(totd > 0, d.vd * tot / totd.where(totd > 0, 1.0), d.v).astype(float)


def _groups(df, by_h):
    g = hybrid.cycle_group(df.cyc_k)
    return np.char.add(np.asarray(g, str), np.asarray(df.h_bucket.astype(str), str)) if by_h else np.asarray(g)


def loo_quantiles(df: pd.DataFrame, p50: str, q10: str, q90: str, by_h: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Leave-one-origin-out calibrated P10 / P90 (fitted on the clean rows of the other origins)."""
    lo, hi = np.zeros(len(df)), np.zeros(len(df))
    grp = _groups(df, by_h)
    for org in df.origin.unique():
        te = (df.origin == org).to_numpy()
        tr = (~te) & df.clean.to_numpy()
        for gname in np.unique(grp):
            mtr, mte = tr & (grp == gname), te & (grp == gname)
            if not mte.any():
                continue
            if mtr.sum() < 200:
                mtr = tr
            c = hybrid.fit_calibration(df.y[mtr], df[p50][mtr], df[q10][mtr], df[q90][mtr])
            lo[mte], hi[mte] = hybrid.apply_calibration(df[p50][mte].to_numpy(), df[q10][mte].to_numpy(),
                                                        df[q90][mte].to_numpy(), c)
    p = df[p50].to_numpy()
    return np.minimum(np.clip(lo, 0, None), p), np.maximum(hi, p)


QUANTILE_SOURCES = {
    "(a) blended quantiles": ("hybrid", "q10", "q90", False),
    "(b) sprint 2 LightGBM hybrid quantiles": ("hybrid_lgb", "q10_lgb", "q90_lgb", False),
    "(c) blend recalibrated by cycle group x horizon": ("hybrid", "q10", "q90", True),
}


def quantile_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    d = df.copy()
    for name, (p50, q10, q90, by_h) in QUANTILE_SOURCES.items():
        d["lo"], d["hi"] = loo_quantiles(d, p50, q10, q90, by_h)
        for sub, m in {"all": np.ones(len(d), bool), "late": d.origin.isin(SC.LATE).to_numpy()}.items():
            x = d[m & d.clean.to_numpy()]
            y, lo, hi = x.y.to_numpy(), x.lo.to_numpy(), x.hi.to_numpy()
            inside = (y >= lo) & (y <= hi)
            r = {"source": name, "subset": sub, "pinball_p10": SC._pin(y, lo, 0.1), "pinball_p90": SC._pin(y, hi, 0.9),
                 "coverage_80": float(inside.mean())}
            for seg in ["Family_Code", "Region", "intermittency", "h_bucket", "Powertrain_Application"]:
                c = pd.Series(inside).groupby(x[seg].to_numpy()).mean()
                r[f"coverage_worst_{seg}"] = float((c - 0.8).abs().max())
            for k in SC.COST_RATIOS:
                r[f"cost_p90_r{k}"] = SC._cost(y, hi, k)
            rows.append(r)
    return pd.DataFrame(rows)


def run(pred: pd.DataFrame) -> dict:
    t = timing_table(pred[pred.clean])
    t.to_parquet(OUT / "order_timing.parquet", index=False)
    q = quantile_table(pred)
    q.to_parquet(OUT / "quantile_choice.parquet", index=False)
    return {"timing": t, "quantiles": q}
