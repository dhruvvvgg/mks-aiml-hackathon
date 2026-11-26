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
    # predecessor level for successors: mean monthly demand of the predecessor per region over the
    # 12 months before the successor's launch (or before `upto` if the launch is later), averaged
    end_o = p.o.max()
    pred_lvl = {}
    for sku, row in mm[mm.Replaces_SKU.notna()].iterrows():
        q = p[p.SKU_ID == row.Replaces_SKU]
        stop = min(_o(row.Launch_Date), end_o + 1)
        w = q[(q.o >= stop - 12) & (q.o < stop)]
        if len(w):
            pred_lvl[sku] = float(w.groupby("Region").demand.mean().mean())
    return {"launch_curve": curve, "predecessor_level": pred_lvl, "level_family_region": {f"{a}|{b}": float(v) for (a, b), v in lvl.items()},
            "level_family": {k: float(v) for k, v in fam.items()}, "launch_log_sd": log_sd,
            "overlap_share": float(np.mean(shares)) if shares else 1.0, "overlap_pairs": len(shares),
            "overlap_shares": shares, "n_launch_series": int(len(ss)), "n_level_series": int(len(s))}


def launch_forecast(keys: pd.DataFrame, months: list[str], params: dict) -> pd.DataFrame:
    """P50/P10/P90 for series with no history: level x launch curve(age), 0 before launch.

    Level: family x region reference level; for a successor of an existing SKU, the geometric
    mean of that reference and the predecessor's average regional level (equal weights; on the
    six past replacements this beat either level alone, docs/DECISIONS.md D33).
    Interval: P50 x empirical actual/forecast quantiles (replacement backtest for successors,
    cold-start backtest otherwise), else a log-normal band from the level dispersion."""
    rows = []
    z10, z90 = -1.2816, 1.2816
    sd = params["launch_log_sd"]
    rq10, rq90 = params.get("launch_ratio_q10"), params.get("launch_ratio_q90")
    sq10, sq90 = params.get("replacement_ratio_q10"), params.get("replacement_ratio_q90")
    pred = params.get("predecessor_level", {})
    curve = {int(k): v for k, v in params["launch_curve"].items()}
    for r in keys.itertuples(index=False):
        lvl = params["level_family_region"].get(f"{r.Family_Code}|{r.Region}",
                                                params["level_family"].get(r.Family_Code, 0.0))
        succ = r.SKU_ID in pred and pred[r.SKU_ID] > 0 and lvl > 0
        if succ:
            lvl = float(np.sqrt(lvl * pred[r.SKU_ID]))
        q10, q90 = (sq10, sq90) if (succ and sq10 is not None) else (rq10, rq90)
        L = _o(r.Launch_Date)
        for mth in months:
            age = _o(mth) - L
            if age < 0:
                f = lo = hi = 0.0
            else:
                c = curve.get(int(age), 1.0) if age < RAMP_MONTHS else 1.0
                f = lvl * c
                if q10 is not None:
                    lo, hi = f * q10, f * q90
                else:
                    lo, hi = f * np.exp(z10 * sd), f * np.exp(z90 * sd)
            rows.append({"SKU_ID": r.SKU_ID, "Region": r.Region, "Date": mth, "p50": f, "p10": lo, "p90": hi,
                         "launch_level_source": "blend with predecessor" if succ else "family-region reference"})
    return pd.DataFrame(rows)


def replacement_backtest(panel: pd.DataFrame | None = None, master: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Forecast each past successor (first 19 months after launch) with only what was known the
    month before its launch, under three level choices. Returns rows and the ratio quantiles of the
    chosen (blended) level used for successor intervals."""
    p = panel if panel is not None else pd.read_parquet(CLEAN / "demand_panel.parquet")
    m = master if master is not None else pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    mm = m.set_index("SKU_ID")
    p = p[p.demand.notna()].copy()
    p["o"] = pd.PeriodIndex(p.Date, freq="M").astype("int64")
    rows = []
    for sku, row in mm[mm.Replaces_SKU.notna() & (mm.Lifecycle_Status == "Active")].iterrows():
        Ls = pd.Period(row.Launch_Date, "M")
        if sku not in set(p.SKU_ID):
            continue
        lp = learn(p.drop(columns="o"), m, upto=str(Ls - 1))
        curve = {int(k): v for k, v in lp["launch_curve"].items()}
        pred = lp["predecessor_level"].get(sku, np.nan)
        s = p[(p.SKU_ID == sku) & (p.o >= Ls.ordinal) & (p.o < Ls.ordinal + 19)]
        for r in s.itertuples(index=False):
            ref = lp["level_family_region"].get(f"{sku[:3]}|{r.Region}", lp["level_family"][sku[:3]])
            age = r.o - Ls.ordinal
            c = curve.get(int(age), 1.0) if age < RAMP_MONTHS else 1.0
            rows.append({"SKU_ID": sku, "Replaces_SKU": row.Replaces_SKU, "Region": r.Region, "Date": r.Date,
                         "age": int(age), "y": r.demand, "reference_level": ref * c, "predecessor_level": pred * c,
                         "blend": float(np.sqrt(ref * pred)) * c})
    R = pd.DataFrame(rows)
    out = {}
    for col in ["reference_level", "predecessor_level", "blend"]:
        out[col] = {"wape": float(np.abs(R.y - R[col]).sum() / R.y.sum()), "bias": float(R[col].sum() / R.y.sum() - 1)}
    ratio = (R.y / R.blend.replace(0, np.nan)).dropna()
    out["replacement_ratio_q10"] = float(ratio.quantile(0.10))
    out["replacement_ratio_q90"] = float(ratio.quantile(0.90))
    out["rows"] = int(len(R))
    out["pairs"] = int(R.SKU_ID.nunique())
    return R, out


def save(params: dict):
    with open(OUT / "lifecycle_params.json", "w") as fh:
        json.dump(params, fh, indent=2)
