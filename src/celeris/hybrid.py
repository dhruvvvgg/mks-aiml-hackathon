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


DEFAULT_POLICY = {"anchor_keys": ["Family_Code"], "weights": (0.5, 0.5), "dormant": "zero"}


def combine(frame: pd.DataFrame, preds: pd.DataFrame, cal: dict | None = None, policy: dict | None = None,
            keys: pd.DataFrame | None = None) -> pd.DataFrame:
    """Combine model outputs into P10/P50/P90.

    policy: anchor_keys - columns defining the rescaling groups (any series attribute in `keys`);
            weights     - (w_l1, w_tweedie) for the point model;
            dormant     - how lost-account series are treated (see dormant_policy).
    """
    pol = dict(DEFAULT_POLICY)
    pol.update(policy or {})
    f = frame[["origin_c", "Family_Code", "sid", "h", "c", "scale", "cyc_f"]].copy()
    f["Family_Code"] = f["Family_Code"].astype(str)
    if keys is not None:
        for col in pol["anchor_keys"]:
            if col not in f.columns:
                f[col] = keys[col].astype(str).to_numpy()[f.sid.to_numpy()]
    f["cycle"] = f.cyc_f * f.scale
    w1, w2 = pol["weights"]
    f["point_raw"] = w1 * preds["lgb_l1"].to_numpy() + w2 * preds["lgb_tweedie"].to_numpy()
    # lost accounts: excluded from the rescaling; treated by dormant_policy afterwards
    dorm = frame["dormant"].to_numpy() > 0
    live_raw = f.point_raw.where(~dorm, 0.0)
    live_cyc = f.cycle.where(~dorm, 0.0)
    g = ["origin_c"] + list(pol["anchor_keys"])
    anchor = (live_cyc.groupby([f[c] for c in g]).transform("sum")
              / live_raw.groupby([f[c] for c in g]).transform("sum").replace(0, np.nan))
    f["anchor"] = anchor.fillna(1.0).to_numpy()
    f["p50"] = f.point_raw * f.anchor
    f["p50_pre_rules"] = f.p50.copy()
    q10 = preds["lgb_q10"].to_numpy() * f.anchor
    q90 = preds["lgb_q90"].to_numpy() * f.anchor
    f["q10"] = np.minimum(q10, f.p50)
    f["q90"] = np.maximum(q90, f.p50)
    kk = frame["cyc_k"].to_numpy() if "cyc_k" in frame else np.ones(len(f), int)
    f["p10"], f["p90"] = apply_calibration_groups(f.p50, f.q10, f.q90, kk, cal)
    f = dormant_policy(f, frame, dorm, pol["dormant"])
    for k in ["lgb_l1", "lgb_tweedie"]:
        f[k] = preds[k].to_numpy()
    return f


def dormant_policy(f: pd.DataFrame, frame: pd.DataFrame, dorm: np.ndarray, how) -> pd.DataFrame:
    """Lost accounts (>= 6 trailing zero months). 'zero': P50 0 with a non-zero P90 equal to the
    series' recent order level times the resumption probability band (set in forecast.py);
    in the backtest the P50 is what is scored."""
    if how == "zero":
        for c in ["p50", "q10", "q90", "p10", "p90"]:
            f.loc[dorm, c] = 0.0
    elif isinstance(how, (int, float)):
        # probability-weighted level: P(resume) x pre-dormancy level from the cycle model's size
        lvl = (frame["cyc_size"] * frame["scale"]).to_numpy() if "cyc_size" in frame else f.cycle.to_numpy()
        for c in ["p50", "q10", "q90", "p10", "p90"]:
            f.loc[dorm, c] = 0.0
        f.loc[dorm, "p50"] = float(how) * lvl[dorm]
        f.loc[dorm, "p90"] = lvl[dorm]
    return f


def cycle_group(k) -> np.ndarray:
    """Calibration group by order pattern: monthly, every 2nd / 3rd month, other (no pattern, 4, 6)."""
    k = np.asarray(k)
    return np.where(k == 1, "monthly", np.where(np.isin(k, [2, 3]), "k2_3", "other"))


def fit_calibration_groups(y, p50, q10, q90, k) -> dict:
    """Separate spread multipliers per cycle group (Mondrian-style calibration). A single global pair
    left monthly series at 0.77 coverage and bimonthly / quarterly series at 0.88."""
    g = cycle_group(k)
    y, p50, q10, q90 = (np.asarray(v, float) for v in (y, p50, q10, q90))
    out = {"groups": {}}
    for name in ["monthly", "k2_3", "other"]:
        m = g == name
        if m.sum() < 200:
            m = np.ones_like(m, bool)
        out["groups"][name] = fit_calibration(y[m], p50[m], q10[m], q90[m])
    return out


def apply_calibration_groups(p50, q10, q90, k, cal: dict | None):
    if not cal or "groups" not in cal:
        return apply_calibration(p50, q10, q90, cal)
    g = cycle_group(k)
    p50, q10, q90 = (np.asarray(v, float) for v in (p50, q10, q90))
    lo, hi = np.zeros(len(p50)), np.zeros(len(p50))
    for name, c in cal["groups"].items():
        m = g == name
        lo[m], hi[m] = apply_calibration(p50[m], q10[m], q90[m], c)
    return lo, hi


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
