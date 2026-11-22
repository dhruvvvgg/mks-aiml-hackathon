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


def apply_lifecycle(df: pd.DataFrame, keys: pd.DataFrame, params: dict, cols=("p10", "p50", "p90"),
                    successors_with_rows=None) -> pd.DataFrame:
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
    sm = mm[mm.Replaces_SKU.notna()]
    if successors_with_rows is not None:   # run-down only where the successor is actually forecast
        sm = sm[sm.SKU_ID.isin(set(successors_with_rows))]
    succ = sm.set_index("Replaces_SKU").Launch_Date.map(_o)
    s_launch = df.SKU_ID.map(succ)
    after = (~eol.isna()) & (o > eol)
    before = (~launch.isna()) & (o < launch)
    overlap = (~s_launch.isna()) & (o >= s_launch) & ~after
    df["lifecycle_flag"] = np.select([after, before, overlap], ["eol_zero", "pre_launch_zero", "eol_rundown"], "")
    for c in cols:
        df.loc[after | before, c] = 0.0
        df.loc[overlap, c] = df.loc[overlap, c] * params["overlap_share"]
    return df


# ------------------------------------------------------------- ensemble ------
GEN_WEIGHT = 0.5          # equal weights: untuned (docs/DECISIONS.md D45)
EV_PLATEAU_GROWTH = 0.10  # EV same-store 12-month growth below this = plateau regime (D46)


def _rescale(val: pd.Series, cyc: pd.Series, live: np.ndarray, keys: list[pd.Series]) -> np.ndarray:
    num = cyc.where(live, 0.0).groupby(keys).transform("sum")
    den = val.where(live, 0.0).groupby(keys).transform("sum").replace(0, np.nan)
    return np.where(live, (val * num / den).fillna(val), 0.0)


def ensemble_with_generative(comb: pd.DataFrame, gen: pd.DataFrame, dormant: np.ndarray) -> pd.DataFrame:
    """Final P50 = (1 - w) x hybrid + w x generative mean, the generative mean first rescaled per
    origin x family to the cycle model's total (same anchor as the hybrid). Quantiles are averaged the
    same way (generative p10 / p90 scaled by the same factor). comb: output of combine()."""
    f = comb.copy()
    g = f[["sid", "h"]].merge(gen[["sid", "h", "mean", "p10", "p90"]], on=["sid", "h"], how="left")
    live = ~dormant
    keys = [f.origin_c, f.Family_Code]
    gm = g["mean"].fillna(0.0).set_axis(f.index)
    fac = pd.Series(_rescale(gm, f.cycle, live, keys), index=f.index) / gm.replace(0, np.nan)
    fac = fac.fillna(1.0)
    f["generative"] = np.where(live, gm * fac, 0.0)
    gp10 = (g["p10"].fillna(0.0).set_axis(f.index) * fac).where(live, 0.0)
    gp90 = (g["p90"].fillna(0.0).set_axis(f.index) * fac).where(live, 0.0)
    f["hybrid_lgb"] = f.p50
    w = GEN_WEIGHT
    f["p50"] = (1 - w) * f.p50 + w * f.generative
    f["q10"] = np.minimum((1 - w) * f.q10 + w * gp10, f.p50)
    f["q90"] = np.maximum((1 - w) * f.q90 + w * gp90, f.p50)
    f.loc[dormant, ["p50", "q10", "q90"]] = 0.0
    return f


EV_SWITCH_WINDOWS = (3, 6, 12)   # all must agree before the hold fires (D64)


def ev_same_store_growth(D, o: int, window: int = 12) -> float:
    """EV same-store demand growth: last `window` months vs the same months a year earlier, series with
    demand in both (window 12 = last 12 months vs the 12 before)."""
    from .models import history
    Z = history(D, o)
    ev = (D.keys.Powertrain_Application == "EV").to_numpy()
    a, b = np.nansum(Z[ev, -window:], axis=1), np.nansum(Z[ev, -12 - window:-12], axis=1)
    both = (a > 0) & (b > 0)
    return float(a[both].sum() / b[both].sum() - 1) if both.any() else float("nan")


def ev_switch_fires(D, o: int) -> tuple[bool, dict]:
    """The EV hold fires only when same-store EV growth over 3, 6 and 12 months (each against the same
    months a year earlier) is below EV_PLATEAU_GROWTH in every window (D64)."""
    g = {w: ev_same_store_growth(D, o, w) for w in EV_SWITCH_WINDOWS}
    return bool(all(v == v and v < EV_PLATEAU_GROWTH for v in g.values())), g


def ev_plateau_rescale(f: pd.DataFrame, keys_df: pd.DataFrame, growth: float, dormant: np.ndarray,
                       ev_only: bool = True, fires: bool | None = None) -> tuple[pd.DataFrame, bool]:
    """If EV demand has stopped growing (same-store 12-month growth < EV_PLATEAU_GROWTH at the origin),
    rescale EV parts per origin x family to the cycle model's flat EV level, so the forecast does not
    carry the growth the model learned in the 2021-23 ramp; other parts and the rest of the family
    are unchanged, so the family total falls by the EV reduction. Otherwise unchanged. Columns p50, q10,
    q90 are scaled by the same factor."""
    if fires is None:
        fires = (growth == growth) and growth < EV_PLATEAU_GROWTH
    if not fires:
        return f, False
    f = f.copy()
    evg = pd.Series(np.where(keys_df.Powertrain_Application.to_numpy()[f.sid.to_numpy()] == "EV", "EV", "other"),
                    index=f.index)
    live = ~dormant
    new = pd.Series(_rescale(f.p50, f.cycle, live, [f.origin_c, f.Family_Code, evg]), index=f.index)
    fac = (new / f.p50.replace(0, np.nan)).fillna(1.0)
    # EV parts only (D57): rescaling the other parts to their flat level as well would move the EV
    # reduction onto ICE / Universal parts and keep family totals fixed; on the backtest that
    # rescaling makes non-EV parts worse at every origin, so the family total falls instead
    if ev_only:
        fac = fac.where(evg == "EV", 1.0)
    for c in ["p50", "q10", "q90"]:
        f[c] = f[c] * fac
    return f, True


# --------------------------------------------- top-P50-decile interval multipliers (critique item) --
TOP_Q = 0.9
TOP_GRID = np.round(np.arange(0.8, 2.01, 0.05), 2)


def _pin(y, q, t):
    d = y - q
    return float(np.sum(np.maximum(t * d, (t - 1) * d)) / max(np.sum(y), 1e-9))


def fit_top_decile(y, p50, lo, hi) -> dict:
    """Extra spread multipliers for rows whose P50 is in the top decile (P50 >= the 90th percentile of P50
    on the fitting rows), chosen on a grid to minimise pinball P10 + P90 on those rows. The group
    calibration left this decile at about 75% coverage."""
    y, p50, lo, hi = (np.asarray(v, float) for v in (y, p50, lo, hi))
    thr = float(np.quantile(p50, TOP_Q))
    m = p50 >= thr
    best = None
    for a in TOP_GRID:
        for b in TOP_GRID:
            s = _pin(y[m], np.clip(p50[m] - a * (p50[m] - lo[m]), 0, None), 0.1) + _pin(y[m], p50[m] + b * (hi[m] - p50[m]), 0.9)
            if best is None or s < best[0]:
                best = (s, float(a), float(b))
    return {"threshold_p50": thr, "lower_mult": best[1], "upper_mult": best[2]}


def apply_top_decile(p50, lo, hi, cal: dict | None):
    p50, lo, hi = (np.asarray(v, float).copy() for v in (p50, lo, hi))
    if not cal:
        return lo, hi
    m = p50 >= cal["threshold_p50"]
    lo[m] = np.clip(p50[m] - cal["lower_mult"] * (p50[m] - lo[m]), 0, None)
    hi[m] = p50[m] + cal["upper_mult"] * (hi[m] - p50[m])
    return np.minimum(lo, p50), np.maximum(hi, p50)
