"""Lifecycle rules learned from history: launch ramps, successor levels, EOL run-down.

Evidence (docs/METHODS.md, outputs/lifecycle_params.json):
- launch curve: demand by month since launch relative to the series' steady state (months 6-17),
  pooled over every SKU launched since 2019-06;
- successor level: family x region median level of established series (age >= 24 months, last 12
  months). On the six past replacement pairs a family x region reference is closer to the
  successor's real level than the predecessor's own level, and established series beat young
  launches as that reference on the backtest cold starts;
- overlap: between a successor's launch and its predecessor's EOL the predecessor sells at a
  reduced share of its pre-launch level; zero after EOL (rule 5).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT

LAUNCH_FROM = "2019-06"
RAMP_MONTHS = 12


def _o(x) -> float:
    return pd.Period(x, "M").ordinal if isinstance(x, str) and x not in ("None", "NaT") else np.nan


def learn(panel: pd.DataFrame | None = None, master: pd.DataFrame | None = None, upto: str | None = None,
          level_stat: str = "median", recent_years: int | None = None) -> dict:
    p = panel if panel is not None else pd.read_parquet(CLEAN / "demand_panel.parquet")
    m = master if master is not None else pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    if upto is not None:
        p = p[p.Date <= upto]
    mm = m.set_index("SKU_ID")
    p = p[p.demand.notna()].copy()
    p["o"] = pd.PeriodIndex(p.Date, freq="M").astype("int64")
    p["L"] = p.SKU_ID.map(mm.Launch_Date).map(_o)
    p["age"] = p.o - p.L
    new = p[p.L >= _o(LAUNCH_FROM)]
    # level: mean of every month from age 6 on (launches keep growing after month 18, so a
    # 6-17 month window understates them; tested on backtest cold starts, docs/DECISIONS.md D22)
    ss = new[new.age >= 6].groupby(["SKU_ID", "Region"]).demand.agg(["mean", "count"])
    ss = ss[ss["count"] >= 6]["mean"].rename("ss")
    ss_shape = new[(new.age >= 6) & (new.age < 18)].groupby(["SKU_ID", "Region"]).demand.agg(["mean", "count"])
    ss_shape = ss_shape[ss_shape["count"] >= 6]["mean"].rename("ss")
    r = new.join(ss_shape, on=["SKU_ID", "Region"])
    r = r[r.ss > 0]
    curve = (r[(r.age >= 0) & (r.age < RAMP_MONTHS)].assign(rel=lambda x: x.demand / x.ss)
             .groupby("age").rel.mean())
    curve = {int(k): float(min(v, 1.0)) for k, v in curve.items()}
    # successor level reference: the typical established series (age >= 24 months) of the same
    # family and region over the last 12 months. Young launches are still ramping and understate
    # where a new SKU ends up (backtest cold starts: bias -23% vs -7%, docs/DECISIONS.md D26).
    end = p.o.max()
    est = p[(p.o > end - 12) & (p.age >= 24)].groupby(["SKU_ID", "Region"]).demand.mean().rename("ss")
    s = est.reset_index() if level_stat != "young" else ss.reset_index()
    s["Family_Code"] = s.SKU_ID.str[:3]
    if recent_years is not None:
        L0 = s.SKU_ID.map(mm.Launch_Date).map(_o)
        s = s[L0 >= L0.max() - 12 * recent_years]
    agg = {"median": "median", "mean": "mean", "young": "median",
           "trimmed": lambda x: x.sort_values().iloc[int(len(x) * 0.1): max(int(len(x) * 0.9), 1)].mean()}[level_stat]
    lvl = s.groupby(["Family_Code", "Region"]).ss.agg(agg)
    fam = s.groupby("Family_Code").ss.agg(agg)
    # dispersion of steady state around the family-region median (for launch intervals)
    s["ref"] = [lvl.get((f, rg)) for f, rg in zip(s.Family_Code, s.Region)]
    pos = (s.ss > 0) & (s.ref > 0)
    log_sd = float(np.std(np.log(s.ss[pos] / s.ref[pos])))
    # predecessor share during overlap
    shares = []
    for sku, row in mm[mm.Replaces_SKU.notna()].iterrows():
        pred = row.Replaces_SKU
        L, E = _o(row.Launch_Date), _o(mm.at[pred, "EOL_Date"]) if pred in mm.index else np.nan
        q = p[p.SKU_ID == pred]
        if np.isnan(E) or q.empty or q.o.max() < L:
            continue
        pre = q[(q.o >= L - 12) & (q.o < L)].groupby("Region").demand.mean()
        ov = q[(q.o >= L) & (q.o <= E)].groupby("Region").demand.mean()
        k = pre.index.intersection(ov.index)
        if len(k):
            shares.append(float(ov[k].sum() / pre[k].sum()))
    return {"launch_curve": curve, "level_family_region": {f"{a}|{b}": float(v) for (a, b), v in lvl.items()},
            "level_family": {k: float(v) for k, v in fam.items()}, "launch_log_sd": log_sd,
            "overlap_share": float(np.mean(shares)) if shares else 1.0, "overlap_pairs": len(shares),
            "overlap_shares": shares, "n_launch_series": int(len(ss)), "n_level_series": int(len(s))}


def launch_forecast(keys: pd.DataFrame, months: list[str], params: dict) -> pd.DataFrame:
    """P50/P10/P90 for series with no history: level x launch curve(age), 0 before launch.
    Interval = P50 x empirical actual/forecast quantiles of backtest cold starts when available
    (params['launch_ratio_q10'/'q90']), else a log-normal band from the level dispersion."""
    rows = []
    z10, z90 = -1.2816, 1.2816
    sd = params["launch_log_sd"]
    rq10, rq90 = params.get("launch_ratio_q10"), params.get("launch_ratio_q90")
    for r in keys.itertuples(index=False):
        lvl = params["level_family_region"].get(f"{r.Family_Code}|{r.Region}",
                                                params["level_family"].get(r.Family_Code, 0.0))
        L = _o(r.Launch_Date)
        for mth in months:
            age = _o(mth) - L
            if age < 0:
                f = lo = hi = 0.0
            else:
                c = params["launch_curve"].get(int(age), 1.0) if age < RAMP_MONTHS else 1.0
                f = lvl * c
                if rq10 is not None:
                    lo, hi = f * rq10, f * rq90
                else:
                    lo, hi = f * np.exp(z10 * sd), f * np.exp(z90 * sd)
            rows.append({"SKU_ID": r.SKU_ID, "Region": r.Region, "Date": mth, "p50": f, "p10": lo, "p90": hi})
    return pd.DataFrame(rows)


def save(params: dict):
    with open(OUT / "lifecycle_params.json", "w") as fh:
        json.dump(params, fh, indent=2)
