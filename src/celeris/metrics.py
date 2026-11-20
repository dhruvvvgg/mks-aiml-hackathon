"""Forecast accuracy measures.

- wape: sum |y - f| / sum y. Rewards getting volume right where it is; robust to zeros
  because the denominator is total volume, not per-row values.
- bias: (sum f - sum y) / sum y. Systematic over- or under-forecasting (procurement cost).
- agg_wape: WAPE after summing rows to a level (e.g. month x family). What a manager sees;
  timing errors inside a group cancel.
- mase: mean absolute error scaled by the series' in-sample mean absolute month-to-month change,
  averaged over series. Every series counts equally, so sparse series are not ignored.
- coverage: share of actuals inside [p10, p90] (target 0.80).
- pinball: quantile loss, normalised by total volume.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def wape(y, f) -> float:
    y, f = np.asarray(y, float), np.asarray(f, float)
    d = np.nansum(y)
    return float(np.nansum(np.abs(y - f)) / d) if d > 0 else np.nan


def bias(y, f) -> float:
    y, f = np.asarray(y, float), np.asarray(f, float)
    d = np.nansum(y)
    return float((np.nansum(f) - d) / d) if d > 0 else np.nan


def agg_wape(df: pd.DataFrame, by: list[str], y="y", f="f") -> float:
    g = df.groupby(by)[[y, f]].sum()
    return wape(g[y], g[f])


def mase(df: pd.DataFrame, scale_col="scale", y="y", f="f", key="sid") -> float:
    s = df.assign(ae=(df[y] - df[f]).abs()).groupby(key).agg(ae=("ae", "mean"), sc=(scale_col, "first"))
    s = s[s.sc > 0]
    return float((s.ae / s.sc).mean())


def coverage(y, lo, hi) -> float:
    y = np.asarray(y, float)
    return float(np.mean((y >= np.asarray(lo)) & (y <= np.asarray(hi))))


def pinball(y, q, tau) -> float:
    y, q = np.asarray(y, float), np.asarray(q, float)
    d = y - q
    return float(np.sum(np.maximum(tau * d, (tau - 1) * d)) / np.sum(y))


def summary(df: pd.DataFrame, f="f") -> dict:
    out = {"rows": int(len(df)), "actual_units": float(df.y.sum()),
           "wape": wape(df.y, df[f]), "bias": bias(df.y, df[f]),
           "wape_month_total": agg_wape(df, ["Date"], f=f),
           "wape_month_family": agg_wape(df, ["Date", "Family_Code"], f=f),
           "wape_month_family_region": agg_wape(df, ["Date", "Family_Code", "Region"], f=f),
           "wape_sku_19m_total": agg_wape(df, ["sid"], f=f),
           "mase": mase(df, f=f)}
    z = df.y == 0
    out["zero_rows_share"] = float(z.mean())
    out["zero_hit_rate"] = float((df.loc[z, f] < 0.5).mean()) if z.any() else np.nan
    return out
