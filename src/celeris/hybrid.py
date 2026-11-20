"""Final forecast system: LightGBM shape anchored to the cycle model's family level.

point_raw = mean(lgb_l1, lgb_tweedie)                     per row
anchor    = sum(cycle) / sum(point_raw) per (origin, family) over the 19 forecast months
p50       = point_raw x anchor;  p10, p90 = quantile models x anchor, then calibrated

Why: the global model is best at row level (who orders when and how much relative to others)
but learned a level drift from its training years; the flat cycle level is close to unbiased
for 19-month family totals and no level model tried (macro path, momentum) beat it out of
sample (docs/METHODS.md, outputs/level_model_test.parquet).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ANCHOR_KEYS = ["origin_c", "Family_Code"]


def combine(frame: pd.DataFrame, preds: pd.DataFrame, cal: dict | None = None) -> pd.DataFrame:
    f = frame[["origin_c", "Family_Code", "sid", "h", "c", "scale", "cyc_f"]].copy()
    f["Family_Code"] = f["Family_Code"].astype(str)
    f["cycle"] = f.cyc_f * f.scale
    f["point_raw"] = (preds["lgb_l1"] + preds["lgb_tweedie"]) / 2
    # lost accounts: no series in history resumed after >= 6 zero months (docs/DECISIONS.md D15).
    # Zeroed before anchoring so family totals still match the cycle level (cycle is 0 there too).
    dorm = frame["dormant"].to_numpy() > 0
    f.loc[dorm, "point_raw"] = 0.0
    g = f.groupby(ANCHOR_KEYS)
    anchor = g.cycle.transform("sum") / g.point_raw.transform("sum").replace(0, np.nan)
    f["anchor"] = anchor.fillna(1.0)
    f["p50"] = f.point_raw * f.anchor
    q10 = preds["lgb_q10"] * f.anchor
    q90 = preds["lgb_q90"] * f.anchor
    f["q10"] = np.minimum(q10, f.p50)
    f["q90"] = np.maximum(q90, f.p50)
    f["p10"], f["p90"] = apply_calibration(f.p50, f.q10, f.q90, cal)
    for c in ["p50", "q10", "q90", "p10", "p90"]:
        f.loc[dorm, c] = 0.0
    for k in ["lgb_l1", "lgb_tweedie"]:
        f[k] = preds[k]
    return f


def apply_calibration(p50, q10, q90, cal: dict | None):
    a = cal["lower_mult"] if cal else 1.0
    b = cal["upper_mult"] if cal else 1.0
    lo = np.clip(p50 - a * (p50 - q10), 0, None)
    hi = p50 + b * (q90 - p50)
    return lo, hi


def fit_calibration(y, p50, q10, q90, target_lo=0.10, target_hi=0.90) -> dict:
    """Spread multipliers so that 10% of actuals fall below p10 and 10% above p90.
    Searched on a grid; the lower bound is capped at zero so it can only widen so far."""
    y, p50, q10, q90 = (np.asarray(v, float) for v in (y, p50, q10, q90))
    grid = np.round(np.arange(0.3, 4.01, 0.02), 2)
    lo_err = [abs(np.mean(y < np.clip(p50 - a * (p50 - q10), 0, None)) - target_lo) for a in grid]
    hi_err = [abs(np.mean(y > p50 + b * (q90 - p50)) - (1 - target_hi)) for b in grid]
    a = float(grid[int(np.argmin(lo_err))])
    b = float(grid[int(np.argmin(hi_err))])
    return {"lower_mult": a, "upper_mult": b,
            "raw_below_p10": float(np.mean(y < q10)), "raw_above_p90": float(np.mean(y > q90)),
            "cal_below_p10": float(np.mean(y < np.clip(p50 - a * (p50 - q10), 0, None))),
            "cal_above_p90": float(np.mean(y > p50 + b * (q90 - p50)))}


def apply_lifecycle(df: pd.DataFrame, keys: pd.DataFrame, params: dict, cols=("p10", "p50", "p90")) -> pd.DataFrame:
    """Rule 5 and the EOL run-down. df needs SKU_ID and Date. Adds `lifecycle_flag`.

    - after EOL or before launch: 0 (rule 5)
    - predecessor between its successor's launch and its own EOL: x overlap share
    """
    from .lifecycle import _o
    df = df.copy()
    mm = keys
    eol = df.SKU_ID.map(mm.set_index("SKU_ID").EOL_Date).map(_o)
    launch = df.SKU_ID.map(mm.set_index("SKU_ID").Launch_Date).map(_o)
    o = pd.PeriodIndex(df.Date, freq="M").astype("int64")
    succ = mm[mm.Replaces_SKU.notna()].set_index("Replaces_SKU").Launch_Date.map(_o)
    s_launch = df.SKU_ID.map(succ)
    after = (~eol.isna()) & (o > eol)
    before = (~launch.isna()) & (o < launch)
    overlap = (~s_launch.isna()) & (o >= s_launch) & ~after
    df["lifecycle_flag"] = np.select([after, before, overlap], ["eol_zero", "pre_launch_zero", "eol_rundown"], "")
    for c in cols:
        df.loc[after | before, c] = 0.0
        df.loc[overlap, c] = df.loc[overlap, c] * params["overlap_share"]
    return df
