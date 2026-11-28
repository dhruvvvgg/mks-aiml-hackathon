"""Rolling-origin backtest at the 19-month horizon.

Origins: forecasts are made at the end of the origin month with data up to and including it,
for the next 19 months. The final origin, 2024-10, mimics the real task (forecast Nov to May of
the year after next, from an October origin). Evaluation rows are all months of known series
(first row on or before the origin) that exist in the window, scored against unconstrained
demand. Series that start after the origin (launches) are scored separately as cold starts.
"""
from __future__ import annotations

import json
from typing import Callable

import numpy as np
import pandas as pd

from . import metrics as M
from .data import HORIZON, Data, load, per, per_str
from .paths import CLEAN, OUT

MASTER_PATH = CLEAN / "sku_master_clean.parquet"

ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
FINAL_ORIGIN = "2024-10"


def eval_frame(D: Data, o: int, H: int = HORIZON) -> pd.DataFrame:
    """Long frame of (series, month) evaluation rows for origin column o."""
    known = (D.keys["first"].to_numpy() - D.t0) <= o
    rows = []
    for h in range(1, H + 1):
        c = o + h
        if c >= D.T:
            break
        ok = known & D.active[:, c] & ~np.isnan(D.Y[:, c])
        sid = np.flatnonzero(ok)
        rows.append(pd.DataFrame({"sid": sid, "h": h, "c": c, "y": D.Y[sid, c]}))
    df = pd.concat(rows, ignore_index=True)
    k = D.keys
    for col in ["SKU_ID", "Region", "Family_Code", "Sales_Channel", "Customer_Name", "Powertrain_Application"]:
        df[col] = k[col].to_numpy()[df.sid]
    df["Date"] = [per_str(D.t0 + c) for c in df.c]
    # MASE scale: in-sample mean absolute month-to-month change up to the origin
    from .models import history
    Z = history(D, o)
    d = np.abs(np.diff(Z, axis=1))
    scale = np.nanmean(d[:, -36:], axis=1)
    df["scale"] = scale[df.sid]
    return df


def intermittency_class(D: Data, o: int) -> np.ndarray:
    """Syntetos-Boylan class on the last 36 observed months: smooth, erratic, intermittent, lumpy
    (ADI cut 1.32, CV2 cut 0.49)."""
    from .models import history
    Z = history(D, o)
    out = []
    for row in Z:
        x = row[~np.isnan(row)][-36:]
        nz = x[x > 0]
        if len(nz) < 2:
            out.append("no demand")
            continue
        adi = len(x) / len(nz)
        cv2 = (nz.std() / nz.mean()) ** 2
        out.append(("smooth" if cv2 < 0.49 else "erratic") if adi < 1.32 else
                   ("intermittent" if cv2 < 0.49 else "lumpy"))
    return np.array(out)


def run_models(D: Data, models: dict[str, Callable], origins=ORIGINS, H: int = HORIZON) -> pd.DataFrame:
    frames = []
    for org in origins:
        o = D.col(org)
        ev = eval_frame(D, o, H)
        cls = intermittency_class(D, o)
        ev["intermittency"] = cls[ev.sid]
        ev["origin"] = org
        for name, fn in models.items():
            F = fn(D, o, H)
            ev[name] = np.clip(F[ev.sid.to_numpy(), ev.h.to_numpy() - 1], 0, None)
        frames.append(ev)
    return pd.concat(frames, ignore_index=True)


SUBSETS = {"all": None, "clean": "clean"}


def score(pred: pd.DataFrame, models: list[str]) -> pd.DataFrame:
    """Summary metrics per origin and pooled ('all'), for every row ('all' subset) and for target
    months read straight from the raw file with no reconstruction ('clean' subset)."""
    rows = []
    for sub, col in SUBSETS.items():
        P = pred if col is None else pred[pred[col]]
        for (org,), g in P.groupby(["origin"]):
            for m in models:
                rows.append({"subset": sub, "origin": org, "model": m, **M.summary(g, f=m)})
        for m in models:
            rows.append({"subset": sub, "origin": "all", "model": m,
                         **M.summary(P.assign(sid=P.sid.astype(str) + P.origin), f=m)})
    return pd.DataFrame(rows)


def segment_scores(pred: pd.DataFrame, models: list[str], seg: str) -> pd.DataFrame:
    rows = []
    for sub, col in SUBSETS.items():
        P = pred if col is None else pred[pred[col]]
        for key, g in P.groupby(seg):
            for m in models:
                rows.append({"subset": sub, "segment_type": seg, "segment": str(key), "model": m, "rows": len(g),
                             "actual_units": float(g.y.sum()), "wape": M.wape(g.y, g[m]), "bias": M.bias(g.y, g[m])})
    return pd.DataFrame(rows)


def baseline_models() -> dict[str, Callable]:
    from . import models as S
    return {
        "naive_ma12": lambda D, o, H: S.moving_average(D, o, H, 12),
        "naive_ma3": lambda D, o, H: S.moving_average(D, o, H, 3),
        "seasonal_naive": S.seasonal_naive,
        "croston": lambda D, o, H: S.croston(D, o, H, variant="croston"),
        "sba": lambda D, o, H: S.croston(D, o, H, variant="sba"),
        "tsb": lambda D, o, H: S.croston(D, o, H, variant="tsb"),
        "cycle": S.cycle_model,
    }


POINT_MODELS = ["seasonal_naive_shipped", "naive_ma12", "naive_ma3", "seasonal_naive", "croston", "sba", "tsb",
                "cycle", "lgb_l1", "lgb_tweedie", "lgb_ens_raw", "hybrid_lgb", "generative", "hybrid_pre_lifecycle", "hybrid_pre_macro", "hybrid"]
SEGMENTS = ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application", "h",
            "h_bucket", "intermittency", "cyc_k"]
AGG_LEVELS = {"total": [], "family": ["Family_Code"], "region": ["Region"], "channel": ["Sales_Channel"],
              "customer": ["Customer_Name"], "family_region": ["Family_Code", "Region"]}


def h_bucket(h):
    return np.select([h <= 3, h <= 6, h <= 12], ["01-03", "04-06", "07-12"], "13-19")


def frames_for(D: Data):
    from . import ml
    return ml.build_frames(D, "2026-09", extra=ORIGINS + [D.months()[-1]],
                           cache_name=f"frames_s{ml.ORIGIN_STEP}_{ml.data_signature()}")


COMPONENT_VERSION = "v2"   # bump when features, model specs or baselines change


def components(D: Data, frames: pd.DataFrame, org: str, use_cache: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Expensive part of one origin: the four LightGBM models and every baseline, for every
    evaluation row. Cached under outputs/cache keyed by data signature and component version, so
    post-processing experiments (combination, rescaling, lifecycle, dormant policy, intervals)
    reuse identical model outputs."""
    from . import ml
    cache = ml.CACHE / f"bt_{COMPONENT_VERSION}_{ml.data_signature()}_{org}.parquet"
    icache = cache.with_name(cache.stem + "_imp.parquet")
    if use_cache and cache.exists() and icache.exists():
        return pd.read_parquet(cache), pd.read_parquet(icache)
    O = D.col(org)
    te = frames[(frames.origin_c == O) & frames.valid.astype(bool)].copy()
    models = ml.train_all(frames, O)
    preds = ml.predict_all(models, te)
    out = te[["sid", "h", "c", "y", "cyc_k", "cyc_f", "cyc_size", "m12", "pos_med12", "scale", "dormant", "origin_c"]].rename(columns={"scale": "fscale"})
    out["Family_Code"] = te["Family_Code"].astype(str).to_numpy()
    for k in preds.columns:
        out[k] = preds[k].to_numpy()
    for name, fn in baseline_models().items():
        F = fn(D, O, HORIZON)
        out[name] = np.clip(F[out.sid.to_numpy(), out.h.to_numpy() - 1], 0, None)
    # seasonal naive on recorded shipments instead of unconstrained demand (ablation input)
    out["seasonal_naive_shipped"] = seasonal_naive_matrix(D.U, D, O)[out.sid.to_numpy(), out.h.to_numpy() - 1]
    imp = pd.DataFrame({m: ml.importance(models[m]) for m in ["lgb_l1", "lgb_tweedie"]}).reset_index(names="feature")
    imp["origin"] = org
    ml.CACHE.mkdir(parents=True, exist_ok=True)
    out.to_parquet(cache, index=False)
    imp.to_parquet(icache, index=False)
    return out, imp


def seasonal_naive_matrix(M_: np.ndarray, D: Data, o: int, H: int = HORIZON) -> np.ndarray:
    """Seasonal naive on an arbitrary history matrix (same rules as models.seasonal_naive)."""
    Z = M_[:, : o + 1]
    lv = [r[~np.isnan(r)][-12:] for r in Z]
    ma = np.array([v.mean() if len(v) else 0.0 for v in lv])
    f = np.empty((Z.shape[0], H))
    for h in range(1, H + 1):
        c = o + h - 12 * int(np.ceil(h / 12))
        v = Z[:, c] if c >= 0 else np.full(Z.shape[0], np.nan)
        f[:, h - 1] = np.where(np.isnan(v), ma, v)
    return np.clip(f, 0, None)


def assemble(comp: pd.DataFrame, D: Data, org: str, master: pd.DataFrame, policy: dict | None = None) -> pd.DataFrame:
    """Cheap part: combination, family rescaling, lifecycle and dormant rules, metadata."""
    from . import hybrid, lifecycle
    policy = policy or {}
    O = D.col(org)
    frame = comp.rename(columns={"fscale": "scale"})
    comb = hybrid.combine(frame, comp[["lgb_l1", "lgb_tweedie", "lgb_q10", "lgb_q90"]],
                          policy=policy, keys=D.keys)
    out = comp[["sid", "h", "c", "y", "cyc_k"]].copy()
    k = D.keys
    for col in ["SKU_ID", "Region", "Family_Code", "Sales_Channel", "Customer_Name", "Powertrain_Application"]:
        out[col] = k[col].to_numpy()[out.sid]
    out["Date"] = [per_str(D.t0 + c) for c in out.c]
    out["origin"] = org
    out["intermittency"] = intermittency_class(D, O)[out.sid]
    out["h_bucket"] = h_bucket(out.h.to_numpy())
    out["clean"] = D.clean[out.sid.to_numpy(), out.c.to_numpy()]
    out["dormant"] = comp.dormant.to_numpy() > 0
    for name in list(baseline_models()) + ["seasonal_naive_shipped"]:
        out[name] = comp[name].to_numpy()
    out["lgb_l1"] = comp.lgb_l1.to_numpy()
    out["lgb_tweedie"] = comp.lgb_tweedie.to_numpy()
    out["lgb_ens_raw"] = comb.point_raw.to_numpy()
    out["anchor"] = comb.anchor.to_numpy()
    from . import generative
    gen = generative.generate(D, O, HORIZON, sids=np.unique(comp.sid.to_numpy()))
    dorm = comp.dormant.to_numpy() > 0
    out["q10_lgb"], out["q90_lgb"] = comb.q10.to_numpy(), comb.q90.to_numpy()   # sprint 2 quantiles
    comb = hybrid.ensemble_with_generative(comb, gen, dorm)
    out["p_order"] = np.where(dorm, 0.0, comb[["sid", "h"]].merge(gen[["sid", "h", "p_order"]], on=["sid", "h"],
                                                                  how="left").p_order.fillna(0.0).to_numpy())
    ev_off = comb.p50.to_numpy()
    comb, ev_switch = hybrid.ev_plateau_rescale(comb, D.keys, float("nan"), dorm, fires=hybrid.ev_switch_fires(D, O)[0])
    out["hybrid_lgb"] = comb.hybrid_lgb.to_numpy()
    out["generative"] = comb.generative.to_numpy()
    out["ev_plateau_switch"] = ev_switch
    out["hybrid_ev_switch_off"] = ev_off
    out["hybrid_pre_lifecycle"] = comb.p50.to_numpy()
    out["hybrid"], out["q10"], out["q90"] = comb.p50.to_numpy(), comb.q10.to_numpy(), comb.q90.to_numpy()
    lp = lifecycle.learn(upto=org)
    out = hybrid.apply_lifecycle(out, master, lp, cols=("hybrid", "q10", "q90", "q10_lgb", "q90_lgb",
                                                         "hybrid_ev_switch_off"))
    out.loc[out.lifecycle_flag.isin(["eol_zero", "pre_launch_zero"]), "p_order"] = 0.0
    from .models import history
    Z = history(D, O)
    out["scale"] = np.nanmean(np.abs(np.diff(Z, axis=1))[:, -36:], axis=1)[out.sid]
    return out


def cold_starts(D: Data, org: str, lp: dict | None = None) -> pd.DataFrame | None:
    from . import lifecycle
    O = D.col(org)
    lp = lp or lifecycle.learn(upto=org)
    first = D.keys["first"].to_numpy() - D.t0
    cs = np.flatnonzero((first > O) & (first <= O + HORIZON))
    if not len(cs):
        return None
    kk = D.keys.iloc[cs].copy()
    months = [per_str(D.t0 + c) for c in range(O + 1, min(O + HORIZON, D.T - 1) + 1)]
    lf = lifecycle.launch_forecast(kk, months, lp)
    act = pd.DataFrame([(D.keys.SKU_ID[i], D.keys.Region[i], per_str(D.t0 + c), D.Y[i, c], bool(D.clean[i, c]))
                        for i in cs for c in range(O + 1, min(O + HORIZON, D.T - 1) + 1)
                        if D.active[i, c] and not np.isnan(D.Y[i, c])],
                       columns=["SKU_ID", "Region", "Date", "y", "clean"])
    cold = act.merge(lf, on=["SKU_ID", "Region", "Date"], how="left").assign(origin=org)
    cold = cold.merge(kk[["SKU_ID", "Region", "Launch_Date"]], on=["SKU_ID", "Region"])
    cold["launched_before_origin"] = cold.Launch_Date <= org
    return cold


def run_origin(D: Data, frames: pd.DataFrame, org: str, master: pd.DataFrame, policy: dict | None = None):
    comp, imp = components(D, frames, org)
    return assemble(comp, D, org, master, policy), imp, cold_starts(D, org)


def aggregate_errors(pred: pd.DataFrame, f="hybrid") -> pd.DataFrame:
    rows = []
    for lvl, keys in AGG_LEVELS.items():
        g = pred.groupby(["origin", "Date", "h"] + keys, observed=True)[["y", f, "q10", "q90"]].sum().reset_index()
        g["level"] = lvl
        g["key"] = g[keys].astype(str).agg("|".join, axis=1) if keys else "Total"
        rows.append(g[["origin", "Date", "h", "level", "key", "y", f]].rename(columns={f: "f"}))
    a = pd.concat(rows, ignore_index=True)
    a["ratio"] = a.y / a.f.replace(0, np.nan)
    a["h_bucket"] = h_bucket(a.h.to_numpy())
    return a


LEVEL_ERR_FROM = "2022-06"   # windows after the shortage and the MEA ramp
Z80 = 1.2816


def _robust_sd(x):
    x = np.asarray(x, float)
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def aggregate_sigmas(agg: pd.DataFrame, level_err: pd.DataFrame) -> pd.DataFrame:
    """Log-scale spread of aggregate errors = window level error (shared by every month of a
    window) + month noise around it.

    sigma_level: robust sd of log(actual / forecast) of 19-month totals over all monthly origins since
    LEVEL_ERR_FROM (outputs/level_error_by_aggregate.parquet). The forecast is the cycle model times the
    macro multiplier fitted leak-free at each origin (D87 rule, D91), because the final model's family
    totals equal the cycle model's only before the macro adjustment (D87-D90); so sigma_level measures the
    macro-adjusted level, the same model as sigma_month.
    sigma_month: sd of month log errors around their window mean, from the backtest.
    Five backtest origins alone are too few for the level part: their empirical ratio quantiles
    covered only 58-75% out of sample.
    """
    a = agg.dropna(subset=["ratio"])
    a = a[a.ratio > 0].copy()
    a["r"] = np.log(a.ratio)
    a["e"] = a.r - a.groupby(["origin", "level", "key"]).r.transform("mean")
    sm = a.groupby(["level", "h_bucket"]).e.std().rename("sigma_month").reset_index()
    lv = level_err[(level_err.H == 19) & (level_err.origin >= LEVEL_ERR_FROM)]
    sl = lv.groupby("level").logR.apply(_robust_sd).rename("sigma_level").reset_index()
    t = sm.merge(sl, on="level")
    t["sigma"] = np.sqrt(t.sigma_month ** 2 + t.sigma_level ** 2)
    t["ratio_q10"] = np.exp(-Z80 * t.sigma)
    t["ratio_q90"] = np.exp(Z80 * t.sigma)
    return t


def aggregate_coverage_loo(agg: pd.DataFrame, level_err: pd.DataFrame) -> pd.DataFrame:
    """Coverage of the aggregate intervals on each backtest origin with the month part fitted on
    the other origins."""
    rows = []
    for org in sorted(agg.origin.unique()):
        tab = aggregate_sigmas(agg[agg.origin != org], level_err).set_index(["level", "h_bucket"])
        g = agg[(agg.origin == org)].dropna(subset=["ratio"])
        g = g[g.ratio > 0]
        q = tab.loc[list(zip(g.level, g.h_bucket))]
        inside = (g.ratio.to_numpy() >= q.ratio_q10.to_numpy()) & (g.ratio.to_numpy() <= q.ratio_q90.to_numpy())
        rows.append(pd.DataFrame({"origin": org, "level": g.level.to_numpy(), "inside": inside}))
    r = pd.concat(rows)
    return r.groupby("level").inside.mean().rename("coverage_loo").reset_index()


def run() -> dict:
    from . import hybrid
    D = load()
    master = pd.read_parquet(MASTER_PATH)
    frames = frames_for(D)
    preds, imps, colds = [], [], []
    for org in ORIGINS:
        out, imp, cold = run_origin(D, frames, org, master)
        preds.append(out)
        imps.append(imp)
        if cold is not None:
            colds.append(cold)
    pred = pd.concat(preds, ignore_index=True)
    # macro level adjustment (D87, D88): the final P50 (and the uncalibrated quantiles) times a per-family,
    # per-month multiplier fitted leak-free (expanding window) on the pre-adjustment final model's errors;
    # the pre-adjustment columns are kept, and the intervals below are calibrated on the adjusted P50
    from . import macro_level
    for c in ["hybrid", "q10", "q90"]:
        pred[f"{c}_pre_macro"] = pred[c]
    mult, macro_coefs, macro_tab = macro_level.backtest_multipliers(pred, "hybrid_pre_macro")
    pred["macro_multiplier"] = mult
    for c in ["hybrid", "q10", "q90", "hybrid_ev_switch_off"]:
        pred[c] = pred[c] * mult
    macro_tab.to_parquet(OUT / "macro_level_multipliers_backtest.parquet", index=False)
    macro_level.write_coefficients(macro_coefs)
    # the same calibration on the pre-adjustment columns, for the scorecard's pre-macro row
    clp = pred[pred.clean]
    calp = hybrid.fit_calibration_groups(clp.y, clp.hybrid_pre_macro, clp.q10_pre_macro, clp.q90_pre_macro, clp.cyc_k)
    pred["p10_pre_macro"], pred["p90_pre_macro"] = hybrid.apply_calibration_groups(
        pred.hybrid_pre_macro, pred.q10_pre_macro, pred.q90_pre_macro, pred.cyc_k, calp)
    topp = hybrid.fit_top_decile(clp.y, clp.hybrid_pre_macro, pred.loc[clp.index, "p10_pre_macro"],
                                 pred.loc[clp.index, "p90_pre_macro"])
    pred["p10_pre_macro"], pred["p90_pre_macro"] = hybrid.apply_top_decile(
        pred.hybrid_pre_macro, pred.p10_pre_macro, pred.p90_pre_macro, topp)
    # interval calibration: leave-one-origin-out for honest coverage, then on all origins for use
    # interval calibration per cycle group, fitted on clean rows: leave-one-origin-out for honest
    # coverage, then on all origins for use in the forecast
    loo = []
    for org in ORIGINS:
        tr, te = pred[(pred.origin != org) & pred.clean], pred[(pred.origin == org) & pred.clean]
        c = hybrid.fit_calibration_groups(tr.y, tr.hybrid, tr.q10, tr.q90, tr.cyc_k)
        lo, hi = hybrid.apply_calibration_groups(te.hybrid, te.q10, te.q90, te.cyc_k, c)
        loo.append({"origin": org, "loo_coverage_80": float(np.mean((te.y >= lo) & (te.y <= hi))),
                    "loo_below_p10": float(np.mean(te.y < lo)), "loo_above_p90": float(np.mean(te.y > hi)),
                    **{f"{g}_{k}": v for g, d in c["groups"].items() for k, v in d.items() if k.endswith("mult")}})
    cl = pred[pred.clean]
    cal = hybrid.fit_calibration_groups(cl.y, cl.hybrid, cl.q10, cl.q90, cl.cyc_k)
    pred["p10"], pred["p90"] = hybrid.apply_calibration_groups(pred.hybrid, pred.q10, pred.q90, pred.cyc_k, cal)
    # top-P50-decile multipliers: leave-one-origin-out check, then fitted on all clean rows
    top_rows = []
    for org in ORIGINS:
        tr, te = pred[(pred.origin != org) & pred.clean], pred[(pred.origin == org) & pred.clean]
        tc = hybrid.fit_top_decile(tr.y, tr.hybrid, tr.p10, tr.p90)
        lo, hi = hybrid.apply_top_decile(te.hybrid, te.p10, te.p90, tc)
        m = te.hybrid.to_numpy() >= tc["threshold_p50"]
        for ver, L, H in [("before", te.p10.to_numpy(), te.p90.to_numpy()), ("after", lo, hi)]:
            for sub, mm in [("all", np.ones(len(te), bool)), ("top decile", m)]:
                yy = te.y.to_numpy()[mm]
                top_rows.append({"origin": org, "version": ver, "subset": sub, **{k: tc[k] for k in tc},
                                 "coverage_80": float(np.mean((yy >= L[mm]) & (yy <= H[mm]))),
                                 "width_rel": float((H[mm] - L[mm]).sum() / max(yy.sum(), 1e-9)),
                                 "pinball_p10": hybrid._pin(yy, L[mm], 0.1), "pinball_p90": hybrid._pin(yy, H[mm], 0.9)})
    pd.DataFrame(top_rows).to_parquet(OUT / "interval_top_decile.parquet", index=False)
    cal["top_decile"] = hybrid.fit_top_decile(cl.y, cl.hybrid, pred.loc[cl.index, "p10"], pred.loc[cl.index, "p90"])
    pred["p10"], pred["p90"] = hybrid.apply_top_decile(pred.hybrid, pred.p10, pred.p90, cal["top_decile"])
    # sprint 2 quantiles (LightGBM hybrid alone), calibrated the same way, for the scorecard
    cal_lgb = hybrid.fit_calibration_groups(cl.y, cl.hybrid_lgb, cl.q10_lgb, cl.q90_lgb, cl.cyc_k)
    pred["p10_lgb"], pred["p90_lgb"] = hybrid.apply_calibration_groups(pred.hybrid_lgb, pred.q10_lgb, pred.q90_lgb,
                                                                       pred.cyc_k, cal_lgb)
    g = hybrid.cycle_group(cl.cyc_k)
    ins = (cl.y >= pred.loc[cl.index, "p10"]) & (cl.y <= pred.loc[cl.index, "p90"])
    cal["coverage_by_group_in_sample"] = {k: float(ins[g == k].mean()) for k in np.unique(g)}
    single = hybrid.fit_calibration(cl.y, cl.hybrid, cl.q10, cl.q90)
    cal.update({k: single[k] for k in ["raw_below_p10", "raw_above_p90"]})
    cal["lower_mult"], cal["upper_mult"] = single["lower_mult"], single["upper_mult"]
    cal["loo"] = loo
    cal["coverage_80_in_sample"] = float(np.mean(ins))
    cal["pinball_p10"] = M.pinball(cl.y, pred.loc[cl.index, "p10"], 0.1)
    cal["pinball_p90"] = M.pinball(cl.y, pred.loc[cl.index, "p90"], 0.9)

    sc = score(pred, POINT_MODELS)
    seg = pd.concat([segment_scores(pred, POINT_MODELS, s) for s in SEGMENTS], ignore_index=True)
    agg = aggregate_errors(pred)
    from . import level_test
    level_test.origin_table(pred)   # writes level_error_by_aggregate.parquet from the macro-adjusted level
    level_err = pd.read_parquet(OUT / "level_error_by_aggregate.parquet")
    aggt = aggregate_sigmas(agg, level_err)
    aggc = aggregate_coverage_loo(agg, level_err)
    agg_scores = (agg.groupby(["level"]).apply(lambda g: pd.Series({
        "wape": M.wape(g.y, g.f), "bias": M.bias(g.y, g.f), "n": len(g)})).reset_index())
    imp = pd.concat(imps, ignore_index=True)
    pred.to_parquet(OUT / "backtest_predictions.parquet", index=False)
    sc.to_parquet(OUT / "backtest_metrics.parquet", index=False)
    seg.to_parquet(OUT / "backtest_segments.parquet", index=False)
    agg.to_parquet(OUT / "backtest_aggregates.parquet", index=False)
    aggt.merge(aggc, on="level").to_parquet(OUT / "aggregate_interval_ratios.parquet", index=False)
    agg_scores.to_parquet(OUT / "backtest_aggregate_scores.parquet", index=False)
    imp.to_parquet(OUT / "feature_importance.parquet", index=False)
    if colds:
        cold = pd.concat(colds, ignore_index=True)
        cold.to_parquet(OUT / "backtest_coldstart.parquet", index=False)
        r = (cold.y / cold.p50.replace(0, np.nan)).dropna()
        q10, q90 = float(r.quantile(0.10)), float(r.quantile(0.90))
        lo, hi = cold.p50 * q10, cold.p50 * q90
        cal["cold_start"] = {"rows": int(len(cold)), "series": int(cold.groupby(["SKU_ID", "Region"]).ngroups),
                             "wape": M.wape(cold.y, cold.p50), "bias": M.bias(cold.y, cold.p50),
                             "coverage_80_lognormal_band": float(np.mean((cold.y >= cold.p10) & (cold.y <= cold.p90))),
                             "ratio_q10": q10, "ratio_q90": q90,
                             "coverage_80_ratio_band_in_sample": float(np.mean((cold.y >= lo) & (cold.y <= hi)))}
    from . import lifecycle
    rep, rep_sum = lifecycle.replacement_backtest()
    rep.to_parquet(OUT / "launch_replacement_backtest.parquet", index=False)
    cal["replacement"] = rep_sum
    with open(OUT / "interval_calibration.json", "w") as fh:
        json.dump(cal, fh, indent=2)
    allrow = sc[(sc.origin == "all") & (sc.subset == "clean")].set_index("model")
    return {"rows": len(pred), "wape_hybrid": round(allrow.at["hybrid", "wape"], 4),
            "wape_seasonal_naive": round(allrow.at["seasonal_naive", "wape"], 4),
            "coverage_80": round(cal["coverage_80_in_sample"], 3)}
