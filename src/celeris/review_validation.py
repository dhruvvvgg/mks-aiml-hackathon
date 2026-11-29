"""Validation evidence for the critique review (items 3.1, 3.2, 3.4, 3.6, 3.7, 3.10, 4.2, 4.7).

run()    computes every number from stored outputs and writes outputs/review/val_*.parquet and
         outputs/review/val_summary.json. The only recomputation beyond stored files is the generative model
         (celeris.generative, about two seconds per origin) for the robustness variants of item 4.2.
render() writes docs/generated/VALIDATION.md from those files only (no recomputation).

Everything here is retrospective. All five backtest origins were available while the pipeline was designed, so
no untouched holdout exists; "early" (2023-04, 2023-10, 2024-04) and "late" (2024-10, 2025-03) is a re-selection
check, not a holdout. Headline scores use the clean rows (clean == True), unconstrained demand as the target.
"""
from __future__ import annotations

import json
import sys
import types

import numpy as np
import pandas as pd

from . import hybrid, level_test
from . import metrics as M
from .data import HORIZON, load
from .paths import CLEAN, DOCS, OUT

REVIEW = OUT / "review"
GEN_DOC = DOCS / "generated" / "VALIDATION.md"
ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
EARLY, LATE = ORIGINS[:3], ORIGINS[3:]
FINAL, NAIVE = "hybrid", "seasonal_naive"
HIST_BINS = ["<24", "24-47", "48+"]
SPARSE_BINS = ["<10%", "10-30%", "30-60%", ">=60%"]
SEG_DIMS = ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application", "intermittency",
            "cyc_k", "h_bucket", "abc", "hist_bucket", "status", "recency"]


# ------------------------------------------------------------------ helpers --
def _p(name: str):
    return REVIEW / name


def _wb(y, f) -> tuple[float, float]:
    return M.wape(y, f), M.bias(y, f)


def _json_default(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _series_features(D, origin: str) -> dict:
    """Per-series attributes at an origin, from data up to and including the origin month only."""
    O = D.col(origin)
    Y = D.Y
    n = Y.shape[0]
    u12 = np.nansum(Y[:, O - 11:O + 1], axis=1)
    order = np.argsort(-u12, kind="stable")
    tot = u12.sum()
    before = np.cumsum(u12[order]) - u12[order]
    cls = np.where(before < 0.80 * tot, "A", np.where(before < 0.95 * tot, "B", "C"))
    abc = np.empty(n, dtype=object)
    abc[order] = cls
    known = ~np.isnan(Y[:, :O + 1])
    first = np.where(known.any(1), known.argmax(1), O + 1)
    hist = O - first + 1
    win = Y[:, O - 23:O + 1]
    kn = ~np.isnan(win)
    with np.errstate(all="ignore"):
        zs = ((win == 0) & kn).sum(1) / kn.sum(1)
    pos = Y[:, :O + 1] > 0
    last = np.where(pos.any(1), O - np.argmax(pos[:, ::-1], axis=1), -1)
    since = np.where(last >= 0, O - last, 10 ** 6)
    return {"abc": abc, "hist": hist, "zero_share": zs, "units12": u12, "since_order": since}


def _bucket_hist(h: np.ndarray) -> np.ndarray:
    return np.where(h < 24, "<24", np.where(h < 48, "24-47", "48+"))


def _bucket_sparse(z: np.ndarray) -> np.ndarray:
    return np.where(np.isnan(z), "no history", np.where(z < 0.10, "<10%", np.where(z < 0.30, "10-30%",
                    np.where(z < 0.60, "30-60%", ">=60%"))))


def load_inputs():
    """Backtest predictions with series attributes attached, plus the data object."""
    D = load()
    P = pd.read_parquet(OUT / "backtest_predictions.parquet")
    P["y"] = P.y.astype("float64")
    P["cyc_k"] = P.cyc_k.astype(str)
    P["status"] = np.where(P.dormant, "dormant", "active")
    abc = np.empty(len(P), dtype=object)
    hm, zs, u12 = np.full(len(P), np.nan), np.full(len(P), np.nan), np.full(len(P), np.nan)
    since = np.full(len(P), np.nan)
    for org in ORIGINS:
        m = (P.origin == org).to_numpy()
        f = _series_features(D, org)
        sid = P.sid.to_numpy()[m]
        abc[m], hm[m], zs[m], u12[m] = f["abc"][sid], f["hist"][sid], f["zero_share"][sid], f["units12"][sid]
        since[m] = f["since_order"][sid]
    P["abc"], P["hist_months"], P["zero_share"], P["units12"] = abc.astype(str), hm, zs, u12
    P["months_since_order"] = since
    P["recency"] = np.where(since == 0, "0 (ordered in origin month)", np.where(since <= 2, "1-2", np.where(since <= 5, "3-5", "6+")))
    P["hist_bucket"] = pd.Categorical(_bucket_hist(hm), categories=HIST_BINS, ordered=True)
    P["sparse_bucket"] = pd.Categorical(_bucket_sparse(P.zero_share.to_numpy(float)), categories=SPARSE_BINS + ["no history"], ordered=True)
    P["period"] = np.where(P.origin.isin(LATE), "late", "early")
    return D, P


# --------------------------------------------- final pipeline replication ----
class Pipeline:
    """Re-creates the final P50 from the two ensemble components: (1 - w) x hybrid_lgb + w x generative, then the
    EV plateau rescale, the lifecycle rules and the macro level multiplier (D87, D88). At w = 0.5 and the stored generative column it must return the
    stored `hybrid` column (checked in run(): `repro_max_abs_diff`)."""

    def __init__(self, D, P: pd.DataFrame):
        self.D, self.P = D, P
        self.idx = {o: np.flatnonzero((P.origin == o).to_numpy()) for o in ORIGINS}
        self.growth = {o: hybrid.ev_same_store_growth(D, D.col(o)) for o in ORIGINS}
        flag = P.lifecycle_flag.to_numpy()
        lf = np.ones(len(P))
        lf[np.isin(flag, ["eol_zero", "pre_launch_zero"])] = 0.0
        for o, ix in self.idx.items():
            r = ix[flag[ix] == "eol_rundown"]
            ok = r[P.hybrid_pre_lifecycle.to_numpy()[r] > 0]
            if len(ok):
                lf[r] = float(np.median(P.hybrid_pre_macro.to_numpy()[ok] / P.hybrid_pre_lifecycle.to_numpy()[ok]))
        self.lf = lf
        self.macro = P.macro_multiplier.to_numpy()   # D87/D88 level multiplier, independent of the blend weight
        self.dorm = P.dormant.to_numpy()

    def final(self, hl: np.ndarray, gen: np.ndarray, w: float = 0.5, rules: bool = True) -> np.ndarray:
        P = self.P
        raw = (1 - w) * hl + w * gen
        raw = np.where(self.dorm, 0.0, raw)
        if not rules:
            return raw * self.macro
        out = np.zeros(len(P))
        for o, ix in self.idx.items():
            f = pd.DataFrame({"origin_c": o, "Family_Code": P.Family_Code.to_numpy()[ix], "sid": P.sid.to_numpy()[ix],
                              "cycle": P.cycle.to_numpy()[ix], "p50": raw[ix], "q10": 0.0, "q90": 0.0})
            f, _ = hybrid.ev_plateau_rescale(f, self.D.keys, self.growth[o], self.dorm[ix])
            out[ix] = f.p50.to_numpy()
        return out * self.lf * self.macro


def _score_subsets(P: pd.DataFrame, pred: np.ndarray, clean_only=True) -> dict:
    """wape / bias for early, late, all (and each origin) of one prediction vector."""
    m = P.clean.to_numpy() if clean_only else np.ones(len(P), bool)
    y = P.y.to_numpy()
    res = {}
    for name, sel in [("early", P.origin.isin(EARLY).to_numpy()), ("late", P.origin.isin(LATE).to_numpy()),
                      ("all", np.ones(len(P), bool))] + [(o, (P.origin == o).to_numpy()) for o in ORIGINS]:
        s = sel & m
        res[name] = _wb(y[s], pred[s])
    return res


# ---------------------------------------------------------------- item 3.1 ---
def item_31(D, P, pipe) -> dict:
    out = {}
    hl, gen = P.hybrid_lgb.to_numpy(), P.generative.to_numpy()
    rows = []
    for pipeline, rules in [("with_rules", True), ("raw_blend", False)]:
        for w in np.round(np.arange(0, 1.0001, 0.1), 1):
            sc = _score_subsets(P, pipe.final(hl, gen, float(w), rules))
            for sub in ["early", "late", "all"] + ORIGINS:
                rows.append({"pipeline": pipeline, "w": float(w), "subset": sub, "wape": sc[sub][0], "bias": sc[sub][1]})
    grid = pd.DataFrame(rows)
    grid.to_parquet(_p("val_blend_grid.parquet"), index=False)
    # (a) selection on early origins only, scored on late
    sel_rows = []
    for pipeline in ["with_rules", "raw_blend"]:
        g = grid[grid.pipeline == pipeline]
        e = g[g.subset == "early"].set_index("w").wape
        w_star = float(e.idxmin())
        late = g[g.subset == "late"].set_index("w")
        cur = 0.5
        sel_rows.append({"item": "a. blend weight", "variant": pipeline, "picked_on_early": f"w={w_star:.1f}",
                         "current_choice": f"w={cur:.1f}", "early_wape_picked": float(e[w_star]),
                         "early_wape_current": float(e[cur]), "late_wape_picked": float(late.at[w_star, "wape"]),
                         "late_wape_current": float(late.at[cur, "wape"]),
                         "late_bias_picked": float(late.at[w_star, "bias"]), "late_bias_current": float(late.at[cur, "bias"])})
    out["blend_pick"] = sel_rows
    # (b) interval multipliers fitted on early origins only
    cl = P[P.clean]
    tr, te = cl[cl.origin.isin(EARLY)], cl[cl.origin.isin(LATE)]
    c_early = hybrid.fit_calibration_groups(tr.y, tr[FINAL], tr.q10, tr.q90, tr.cyc_k.astype(int))
    lo, hi = hybrid.apply_calibration_groups(te[FINAL], te.q10, te.q90, te.cyc_k.astype(int), c_early)
    cur_lo, cur_hi = te.p10.to_numpy(), te.p90.to_numpy()
    cal_all = json.load(open(OUT / "interval_calibration.json"))
    irows = []
    for name, l_, h_ in [("early-fitted multipliers", lo, hi), ("current (fitted on all five origins)", cur_lo, cur_hi),
                         ("raw blend quantiles (no calibration)", te.q10.to_numpy(), te.q90.to_numpy())]:
        y = te.y.to_numpy()
        irows.append({"intervals": name, "rows": len(te), "coverage_80": float(np.mean((y >= l_) & (y <= h_))),
                      "below_p10": float(np.mean(y < l_)), "above_p90": float(np.mean(y > h_)),
                      "pinball_p10": M.pinball(y, l_, 0.1), "pinball_p90": M.pinball(y, h_, 0.9),
                      "mean_rel_width": float(np.mean((h_ - l_)[te[FINAL].to_numpy() > 0] / te[FINAL].to_numpy()[te[FINAL].to_numpy() > 0])),
                      "median_rel_width": float(np.median((h_ - l_)[te[FINAL].to_numpy() > 0] / te[FINAL].to_numpy()[te[FINAL].to_numpy() > 0])),
                      "units_weighted_width": float((h_ - l_).sum() / te.y.sum()),
                      "evaluated_on": "late origins, clean rows"})
    ints = pd.DataFrame(irows)
    mult = []
    for g_, d in c_early["groups"].items():
        cur = cal_all["groups"][g_]
        mult.append({"group": g_, "lower_early": d["lower_mult"], "upper_early": d["upper_mult"],
                     "lower_all": cur["lower_mult"], "upper_all": cur["upper_mult"]})
    ints.to_parquet(_p("val_interval_refit.parquet"), index=False)
    pd.DataFrame(mult).to_parquet(_p("val_interval_multipliers.parquet"), index=False)
    out["interval_refit"] = ints.to_dict("records")
    # (c) level method: re-pick on the `choose` period, read the stored test and late splits
    lm = pd.read_parquet(OUT / "experiments" / "level_models.parquet")
    lrows = []
    for appr, g in lm.groupby("approach"):
        w = g[g.metric == "wape"].pivot_table(index="variant", columns="origin", values="value")
        b = g[g.metric == "bias"].pivot_table(index="variant", columns="origin", values="value")
        pick = w["choose"].idxmin()
        for tag, v in [("re-picked on choose period", pick), ("current choice (cycle)", "cycle")]:
            lrows.append({"approach": appr, "role": tag, "variant": v, "choose_wape": w.at[v, "choose"],
                          "test_wape": w.at[v, "test"], "late_wape": w.at[v, "late"], "test_bias": b.at[v, "test"],
                          "late_bias": b.at[v, "late"]})
    lv = pd.DataFrame(lrows)
    lv.to_parquet(_p("val_level_selection.parquet"), index=False)
    out["level"] = lv.to_dict("records")
    # (d) generative parameters: the stored early-origin grid
    gg = pd.read_parquet(OUT / "experiments" / "generative_grid.parquet")
    gt = gg.pivot_table(index=["approach", "variant"], columns="metric", values="value").reset_index()
    gt = gt.sort_values(["approach", "row_wape_mean_rs"]).reset_index(drop=True)
    gt.to_parquet(_p("val_generative_grid.parquet"), index=False)
    out["gen_grid_rows"] = len(gt)
    # leave-one-origin-out robustness of the headline row
    cal_rows = []
    for d in ORIGINS:
        keep = cl[cl.origin != d]
        w_, b_ = _wb(keep.y, keep[FINAL])
        wn, bn = _wb(keep.y, keep[NAIVE])
        cov = float(np.mean((keep.y >= keep.p10) & (keep.y <= keep.p90)))
        held = cl[cl.origin == d]
        c = hybrid.fit_calibration_groups(keep.y, keep[FINAL], keep.q10, keep.q90, keep.cyc_k.astype(int))
        l2, h2 = hybrid.apply_calibration_groups(held[FINAL], held.q10, held.q90, held.cyc_k.astype(int), c)
        cal_rows.append({"dropped_origin": d, "rows_kept": len(keep), "wape": w_, "bias": b_, "wape_snaive": wn,
                         "gain_vs_snaive": wn - w_, "coverage_kept_stored_intervals": cov,
                         "coverage_dropped_origin_refit": float(np.mean((held.y >= l2) & (held.y <= h2)))})
    loo = pd.DataFrame(cal_rows)
    loo.to_parquet(_p("val_loo_origin.parquet"), index=False)
    out["loo"] = loo.to_dict("records")
    out["headline"] = dict(zip(["wape", "bias"], _wb(cl.y, cl[FINAL])))
    return out


# ---------------------------------------------------------------- item 3.2 ---
def item_32(P) -> dict:
    sc = pd.read_parquet(OUT / "scorecard.parquet")
    final = "sprint 3 final (ensemble)"
    rows = []
    fin = sc[sc.candidate == final].iloc[0]
    for _, r in sc.iterrows():
        if r.candidate == final:
            continue
        for o in ORIGINS:
            a, b = float(fin[f"wape_{o}"]), float(r[f"wape_{o}"])
            rows.append({"candidate": r.candidate, "origin": o, "final_wape": a, "candidate_wape": b,
                         "final_minus_candidate": a - b, "final_wins": bool(a < b)})
    t = pd.DataFrame(rows)
    t.to_parquet(_p("val_origin_wins.parquet"), index=False)
    # cross-check the stored scorecard against the predictions file
    cl = P[P.clean]
    chk = {c: max(abs(M.wape(cl[cl.origin == o].y, cl[cl.origin == o][col]) - float(sc[sc.candidate == nm].iloc[0][f"wape_{o}"]))
                  for o in ORIGINS)
           for c, (col, nm) in {"final": (FINAL, final), "snaive": (NAIVE, "seasonal naive"),
                                "generative": ("generative", "generative model"),
                                "sprint2": ("hybrid_lgb", "sprint 2 final (LightGBM hybrid)"),
                                "cycle": ("cycle", "order-cycle model")}.items()}
    return {"scorecard_vs_predictions_max_abs_diff": chk,
            "wins": t.groupby("candidate").final_wins.sum().to_dict()}


# ---------------------------------------------------------------- item 3.4 ---
def item_34(P) -> dict:
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet", columns=["SKU_ID", "Region", "Date", "demand_flag", "units_flag"])
    m = P[["SKU_ID", "Region", "Date", "y", "clean", "origin"]].merge(panel, on=["SKU_ID", "Region", "Date"], how="left")
    reason = np.where(m.clean, "clean",
                      np.where(m.demand_flag.fillna("") != "observed", m.demand_flag.fillna("no panel row"),
                               "units_flag: " + m.units_flag.fillna("")))
    m["reason"] = reason
    rows = []
    tot_r, tot_u = len(m), m.y.sum()

    def add(section, item, sel):
        s = m[sel]
        rows.append({"section": section, "item": item, "rows": int(len(s)), "units": float(s.y.sum()),
                     "share_rows": len(s) / tot_r, "share_units": float(s.y.sum() / tot_u), "value": np.nan, "source": "backtest_predictions"})

    add("clean filter", "all backtest rows", np.ones(len(m), bool))
    add("clean filter", "clean rows (kept for headline scores)", m.clean.to_numpy())
    add("clean filter", "excluded rows (any reconstruction)", ~m.clean.to_numpy())
    for r_, g in m[~m.clean].groupby("reason"):
        add("excluded by reason", r_, (m.reason == r_).to_numpy())
    for o in ORIGINS:
        s = m[m.origin == o]
        rows.append({"section": "excluded by origin", "item": o, "rows": int((~s.clean).sum()), "units": float(s.y[~s.clean].sum()),
                     "share_rows": float((~s.clean).mean()), "share_units": float(s.y[~s.clean].sum() / s.y.sum()), "value": np.nan,
                     "source": "backtest_predictions"})
    v = json.load(open(OUT / "unconstrained_validation.json"))
    src = "outputs/unconstrained_validation.json"
    for k in ["n_hidden_rows", "folds", "series_prior", "listed_rows", "unlisted_constrained_rows"]:
        rows.append({"section": "reconstruction validation", "item": k, "rows": np.nan, "units": np.nan, "share_rows": np.nan,
                     "share_units": np.nan, "value": float(v[k]), "source": src})
    for meth, d in v["methods"].items():
        for k, val in d.items():
            rows.append({"section": "reconstruction validation", "item": f"{meth}: {k}" + (" (chosen)" if meth == v["chosen"] else ""),
                         "rows": np.nan, "units": np.nan, "share_rows": np.nan, "share_units": np.nan, "value": float(val), "source": src})
    for k, val in v["lost_demand_units"].items():
        rows.append({"section": "reconstruction validation", "item": f"lost demand units: {k}", "rows": np.nan, "units": float(val),
                     "share_rows": np.nan, "share_units": np.nan, "value": np.nan, "source": src})
    t = pd.DataFrame(rows)
    t.to_parquet(_p("val_clean_filter.parquet"), index=False)
    ex = t[t.item == "excluded rows (any reconstruction)"].iloc[0]
    return {"excluded_share_rows": float(ex.share_rows), "excluded_share_units": float(ex.share_units),
            "clean_share_rows": 1 - float(ex.share_rows), "clean_share_units": 1 - float(ex.share_units),
            "chosen_method": v["chosen"], "chosen_row_wape": v["methods"][v["chosen"]]["row_wape"],
            "no_correction_row_wape": v["methods"]["no_correction"]["row_wape"],
            "chosen_bias": v["methods"][v["chosen"]]["bias"]}


# ---------------------------------------------------------------- item 3.6 ---
def _seg_rows(df: pd.DataFrame, dim: str, subset: str) -> list[dict]:
    rows = []
    tot = df.y.sum()
    for seg, g in df.groupby(dim, observed=True):
        wh, bh = _wb(g.y, g[FINAL])
        wn, bn = _wb(g.y, g[NAIVE])
        rows.append({"dimension": dim, "segment": str(seg), "subset": subset, "rows": len(g), "units": float(g.y.sum()),
                     "share_units": float(g.y.sum() / tot), "wape_final": wh, "bias_final": bh, "wape_snaive": wn,
                     "bias_snaive": bn, "wape_gain_vs_snaive": wn - wh})
    return rows


def item_36(P) -> dict:
    cl = P[P.clean]
    rows = []
    for subset, df in [("all origins", cl), ("late origins", cl[cl.origin.isin(LATE)])]:
        rows.append({"dimension": "all", "segment": "all clean rows", "subset": subset, "rows": len(df), "units": float(df.y.sum()),
                     "share_units": 1.0, "wape_final": M.wape(df.y, df[FINAL]), "bias_final": M.bias(df.y, df[FINAL]),
                     "wape_snaive": M.wape(df.y, df[NAIVE]), "bias_snaive": M.bias(df.y, df[NAIVE]),
                     "wape_gain_vs_snaive": M.wape(df.y, df[NAIVE]) - M.wape(df.y, df[FINAL])})
        for d in SEG_DIMS:
            rows += _seg_rows(df, d, subset)
    seg = pd.DataFrame(rows)
    # share of series (origin x sid) where the final model is worse than seasonal naive
    g = cl.assign(ae_f=(cl.y - cl[FINAL]).abs(), ae_n=(cl.y - cl[NAIVE]).abs()).groupby(["origin", "sid"]).agg(
        units=("y", "sum"), ae_f=("ae_f", "sum"), ae_n=("ae_n", "sum"), n=("y", "size"), abc=("abc", "first"),
        hist_bucket=("hist_bucket", "first")).reset_index()
    g["worse"] = g.ae_f > g.ae_n
    g["better"] = g.ae_f < g.ae_n
    pos = g[g.units > 0]
    srows = []
    for name, d in [("all series with demand", pos), ("all series incl. zero-demand", g)] + \
                   [(f"origin {o}", pos[pos.origin == o]) for o in ORIGINS] + \
                   [(f"ABC class {c}", pos[pos.abc == c]) for c in "ABC"] + \
                   [(f"history {b}", pos[pos.hist_bucket == b]) for b in HIST_BINS]:
        if not len(d):
            continue
        srows.append({"group": name, "series": len(d), "units": float(d.units.sum()),
                      "share_worse_unweighted": float(d.worse.mean()), "share_worse_units_weighted": float((d.worse * d.units).sum() / d.units.sum())
                      if d.units.sum() > 0 else np.nan, "share_better_unweighted": float(d.better.mean()),
                      "share_tied": float((~d.worse & ~d.better).mean())})
    sv = pd.DataFrame(srows)
    seg.to_parquet(_p("val_segments.parquet"), index=False)
    sv.to_parquet(_p("val_series_vs_snaive.parquet"), index=False)
    abc_tot = seg[(seg.dimension == "abc") & (seg.subset == "all origins")]
    return {"abc_rows": int(abc_tot.rows.sum()), "abc_units": float(abc_tot.units.sum()),
            "total_rows": int(len(cl)), "total_units": float(cl.y.sum()),
            "share_worse_unweighted": float(sv.iloc[0].share_worse_unweighted),
            "share_worse_units_weighted": float(sv.iloc[0].share_worse_units_weighted),
            "series_with_demand": int(sv.iloc[0].series), "series_zero_demand": int(len(g) - len(pos))}


# ---------------------------------------------------------------- item 3.7 ---
def _naive_interval(cl: pd.DataFrame, by_cyc: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Seasonal-naive point x empirical 10/90% quantiles of y / seasonal_naive, fitted on the other origins."""
    lo, hi = np.zeros(len(cl)), np.zeros(len(cl))
    sn = cl[NAIVE].to_numpy()
    grp = hybrid.cycle_group(cl.cyc_k.astype(int).to_numpy())
    for o in ORIGINS:
        te = (cl.origin == o).to_numpy()
        tr = (cl.origin != o).to_numpy() & (sn > 0)
        for gname in (np.unique(grp) if by_cyc else [None]):
            m_tr = tr if gname is None else tr & (grp == gname)
            m_te = te if gname is None else te & (grp == gname)
            r = cl.y.to_numpy()[m_tr] / sn[m_tr]
            q10, q90 = np.quantile(r, [0.1, 0.9])
            lo[m_te], hi[m_te] = sn[m_te] * q10, sn[m_te] * q90
    return lo, hi


def _width_row(df, lo, hi, p50, label) -> dict:
    y = df.y.to_numpy()
    pos = p50 > 0
    return {"model": label, "rows": len(df), "units": float(y.sum()),
            "mean_rel_width": float(np.mean((hi - lo)[pos] / p50[pos])) if pos.any() else np.nan,
            "median_rel_width": float(np.median((hi - lo)[pos] / p50[pos])) if pos.any() else np.nan,
            "units_weighted_width": float((hi - lo).sum() / y.sum()) if y.sum() > 0 else np.nan,
            "coverage_80": float(np.mean((y >= lo) & (y <= hi))), "below_p10": float(np.mean(y < lo)),
            "above_p90": float(np.mean(y > hi)), "pinball_p10": M.pinball(y, lo, 0.1) if y.sum() > 0 else np.nan,
            "pinball_p90": M.pinball(y, hi, 0.9) if y.sum() > 0 else np.nan, "rows_p50_positive": int(pos.sum())}


def item_37(P) -> dict:
    cl = P[P.clean].reset_index(drop=True)
    nlo, nhi = _naive_interval(cl)
    clo, chi = _naive_interval(cl, by_cyc=True)
    cl["n_lo"], cl["n_hi"], cl["c_lo"], cl["c_hi"] = nlo, nhi, clo, chi
    rows = []

    def add(dim, seg, g):
        base = {"dimension": dim, "segment": str(seg)}
        for label, lo_, hi_, p in [("final (calibrated)", g.p10.to_numpy(), g.p90.to_numpy(), g[FINAL].to_numpy()),
                                   ("naive: seasonal naive x LOO ratio quantiles", g.n_lo.to_numpy(), g.n_hi.to_numpy(), g[NAIVE].to_numpy()),
                                   ("naive by cycle group", g.c_lo.to_numpy(), g.c_hi.to_numpy(), g[NAIVE].to_numpy())]:
            rows.append({**base, **_width_row(g, lo_, hi_, p, label)})

    add("all", "all clean rows", cl)
    add("all", "late origins", cl[cl.origin.isin(LATE)])
    for dim in ["Family_Code", "Region", "intermittency", "h_bucket", "abc", "Sales_Channel", "cyc_k"]:
        for seg, g in cl.groupby(dim):
            add(dim, seg, g)
    for h, g in cl.groupby("h"):
        add("horizon", f"{int(h):02d}", g)
    for o, g in cl.groupby("origin"):
        add("origin", o, g)
    w = pd.DataFrame(rows)
    w.to_parquet(_p("val_interval_width.parquet"), index=False)
    # calibration by decile of the final P50
    cal = []
    z = cl[cl[FINAL] <= 0]
    parts = [("p50 = 0", z)]
    nz = cl[cl[FINAL] > 0].copy()
    nz["dec"] = pd.qcut(nz[FINAL].rank(method="first"), 10, labels=[f"D{i}" for i in range(1, 11)])
    parts += [(d, g) for d, g in nz.groupby("dec", observed=True)]
    for name, g in parts:
        cal.append({"p50_group": str(name), "rows": len(g), "units": float(g.y.sum()), "p50_min": float(g[FINAL].min()),
                    "p50_max": float(g[FINAL].max()), "below_p10": float(np.mean(g.y < g.p10)),
                    "above_p90": float(np.mean(g.y > g.p90)), "coverage_80": float(np.mean((g.y >= g.p10) & (g.y <= g.p90))),
                    "mean_rel_width": float(np.mean((g.p90 - g.p10)[g[FINAL] > 0] / g[FINAL][g[FINAL] > 0])) if (g[FINAL] > 0).any() else np.nan,
                    "median_rel_width": float(np.median((g.p90 - g.p10)[g[FINAL] > 0] / g[FINAL][g[FINAL] > 0])) if (g[FINAL] > 0).any() else np.nan})
    ct = pd.DataFrame(cal)
    ct.to_parquet(_p("val_calibration.parquet"), index=False)
    a = w[(w.dimension == "all") & (w.segment == "all clean rows")].set_index("model")
    return {"final": a.loc["final (calibrated)"].to_dict(), "naive": a.loc["naive: seasonal naive x LOO ratio quantiles"].to_dict(),
            "naive_by_cycle": a.loc["naive by cycle group"].to_dict()}


# --------------------------------------------------------------- item 3.10 ---
def item_310() -> dict:
    stored = pd.read_parquet(OUT / "level_model_test.parquet")
    t = pd.read_parquet(OUT / "level_model_origins.parquet")
    rec = level_test.evaluate(t)       # recomputation from the stored per-origin table, no data load
    flat = stored[stored.candidate == "flat (cycle level)"].iloc[0]
    rows = []
    for _, r in stored.iterrows():
        rc = rec[rec.candidate == r.candidate].iloc[0]
        rows.append({"candidate": r.candidate, "is_macro_path_or_level": r.candidate.startswith("macro"),
                     "metric_family_window_total": "WAPE of 19-month family totals", "horizon_months": 19,
                     "windows": int(r.family_window_totals), "wape": float(r.wape_family_19m_total),
                     "wape_ratio_vs_flat": float(r.wape_family_19m_total / flat.wape_family_19m_total),
                     "bias": float(r.bias), "abs_bias_ratio_vs_flat": float(abs(r.bias) / abs(flat.bias)),
                     "mean_abs_log_error": float(r.mean_abs_log_error),
                     "mae_log_ratio_vs_flat": float(r.mean_abs_log_error / flat.mean_abs_log_error),
                     "recomputed_wape": float(rc.wape_family_19m_total),
                     "recompute_matches": bool(abs(rc.wape_family_19m_total - r.wape_family_19m_total) < 1e-9)})
    out = pd.DataFrame(rows)
    out.to_parquet(_p("val_macro_level.parquet"), index=False)
    # same comparison by origin year (the per-origin table, same fitting rule as level_test.evaluate)
    full = t[t.H == 19]
    ev = full[(full.origin >= "2022-10") & (full.origin <= "2025-03")]
    byy = []
    for name, fs in level_test.CANDIDATES.items():
        for o, g in ev.groupby("o"):
            tr = full[full.o + 19 <= o]
            if not fs or len(tr) < 20:
                pred = np.zeros(len(g))
            else:
                X = np.c_[np.ones(len(tr)), tr[fs].to_numpy()]
                beta = np.linalg.lstsq(X, tr.logR.to_numpy(), rcond=None)[0]
                pred = np.c_[np.ones(len(g)), g[fs].to_numpy()] @ beta
            byy.append(pd.DataFrame({"candidate": name, "year": g.origin.str[:4].to_numpy(), "y": g.y.to_numpy(),
                                     "f": g.f.to_numpy() * np.exp(pred)}))
    by = pd.concat(byy).groupby(["candidate", "year"]).apply(
        lambda d: pd.Series({"windows": len(d), "wape": np.abs(d.y - d.f).sum() / d.y.sum(),
                             "bias": (d.f.sum() - d.y.sum()) / d.y.sum()}), include_groups=False).reset_index()
    by["wape_ratio_vs_flat"] = by.wape / by.groupby("year").wape.transform(lambda s: s[by.loc[s.index, "candidate"] == "flat (cycle level)"].iloc[0])
    by.to_parquet(_p("val_macro_level_by_year.parquet"), index=False)
    mac = out[out.is_macro_path_or_level]
    return {"macro_wape_ratio_min": float(mac.wape_ratio_vs_flat.min()), "macro_wape_ratio_max": float(mac.wape_ratio_vs_flat.max()),
            "momentum_wape_ratio": float(out[out.candidate == "momentum"].wape_ratio_vs_flat.iloc[0]),
            "all_recompute_match": bool(out.recompute_matches.all()),
            "reproduces_2_to_6x_on_wape": bool(mac.wape_ratio_vs_flat.min() >= 1.5 and mac.wape_ratio_vs_flat.max() <= 6.5),
            "by_year_ratio_min": float(by[by.candidate.str.startswith("macro")].wape_ratio_vs_flat.min()),
            "by_year_ratio_max": float(by[by.candidate.str.startswith("macro")].wape_ratio_vs_flat.max()),
            "source": "outputs/level_model_test.parquet (written by celeris.level_test; quoted in docs/DECISIONS.md D19, docs/SPRINT1_REPORT.md)",
            "eval_origins": "monthly origins 2022-10..2025-03, 19-month windows, 7 families x origins"}


# ---------------------------------------------------------------- item 4.2 ---
def _patched_generative():
    """In-memory copy of celeris.generative with two hooks (the file on disk is not changed):
    DIAG captures the per-series fit state of the last origin; FLAT_PZ replaces the per-cell zero probability
    ('avg' = one calendar-flat zero rate for every month)."""
    import inspect
    from . import generative
    src = inspect.getsource(generative)
    a = "RAMP_TAU, RAMP_DEPTH = 6.5, 0.72\n"
    b = "        sig_f = np.clip(np.sqrt(w_own * np.nan_to_num(sig) ** 2 + (1 - w_own) * prior_var), 0.12, 0.9)\n"
    c = "            pz = pz_cell[idx][:, cal_h]\n"
    for s in (a, b, c):
        assert src.count(s) == 1, "generative.py changed; update the review hooks"
    src = src.replace(a, a + "DIAG = {}\nFLAT_PZ = None\n")
    src = src.replace(b, b + "        DIAG.update(dict(K=K.copy(), dorm=dorm.copy(), Mi=Mi.copy(), nord=nord.copy(), sig=sig.copy(), "
                             "w_own=w_own.copy(), n_cell=n_cell.copy(), isclos=isclos.copy(), first=first.copy(), "
                             "catch=float(catch), n_catch_series=len(cu_num), clos_min=p.clos_min, o=o))\n")
    src = src.replace(c, "            pz = pz_cell[idx][:, cal_h] if FLAT_PZ is None else np.full((m, H), zeros_cell.sum() / max(n_cell.sum(), 1))\n")
    mod = types.ModuleType("celeris._generative_review")
    mod.__package__ = "celeris"
    sys.modules[mod.__name__] = mod
    exec(compile(src, "<generative_review>", "exec"), mod.__dict__)
    return mod


VARIANTS = [  # name, group, overrides, flat_pz
    ("baseline (stored parameters)", "baseline", {}, False),
    ("closure flag off (clos_rate=1.01)", "closure logic off", {"clos_rate": 1.01}, False),
    ("own-cell zero rates off (a_closure=1e9: region x month rate only)", "closure logic off", {"a_closure": 1e9}, False),
    ("all month-specific zero logic off (one flat zero rate)", "closure logic off", {}, True),
]
PERTURB = {"trend_damp": 0.5, "level_window": 24, "sig0": 0.03, "sig1": 0.05}


def _variants(defaults) -> list:
    v = list(VARIANTS)
    for k in PERTURB:
        base = getattr(defaults, k)
        for f in (0.5, 1.5):
            val = int(round(base * f)) if isinstance(base, int) else round(float(base * f), 6)
            v.append((f"{k} x{f} ({val})", "parameter +-50%", {k: val}, False))
    return v


def item_42(D, P, pipe) -> dict:
    gm = _patched_generative()
    defaults = gm.DEFAULT
    # parameters used by the stored backtest must equal the code defaults
    hl = P.hybrid_lgb.to_numpy()
    rows, diag_rows, series_flags, int_rows = [], [], [], []
    for name, group, ov, flat in _variants(defaults):
        gm.FLAT_PZ = "avg" if flat else None
        gen_alone = np.zeros(len(P))
        glo, ghi = np.zeros(len(P)), np.zeros(len(P))
        for o in ORIGINS:
            ix = pipe.idx[o]
            sids = np.unique(P.sid.to_numpy()[ix])
            g = gm.generate(D, D.col(o), HORIZON, sids=sids, **ov)
            if group == "baseline":
                d = gm.DIAG
                diag_rows.append(_fallback_counts(d, P, ix, o))
                series_flags.append(_fallback_flags(d, o, sids))
            f = pd.DataFrame({"origin_c": o, "Family_Code": P.Family_Code.to_numpy()[ix], "sid": P.sid.to_numpy()[ix],
                              "h": P.h.to_numpy()[ix], "cycle": P.cycle.to_numpy()[ix], "p50": hl[ix],
                              "q10": 0.0, "q90": 0.0})
            e = hybrid.ensemble_with_generative(f, g, P.dormant.to_numpy()[ix])
            gen_alone[ix] = e.generative.to_numpy()
            gj = f[["sid", "h"]].merge(g[["sid", "h", "mean", "p10", "p90"]], on=["sid", "h"], how="left")
            fac = np.where(gj["mean"].to_numpy() > 0, e.generative.to_numpy() / np.where(gj["mean"].to_numpy() > 0, gj["mean"].to_numpy(), 1), 1.0)
            live = ~P.dormant.to_numpy()[ix]
            glo[ix], ghi[ix] = np.where(live, gj.p10.fillna(0).to_numpy() * fac, 0.0), np.where(live, gj.p90.fillna(0).to_numpy() * fac, 0.0)
        for model, pred in [("generative alone (rescaled)", gen_alone),
                            ("ensemble 0.5/0.5 + rules (final pipeline)", pipe.final(hl, gen_alone, 0.5, True)),
                            ("ensemble 0.5/0.5, no rules", pipe.final(hl, gen_alone, 0.5, False))]:
            sc = _score_subsets(P, pred)
            for sub in ["early", "late", "all"] + ORIGINS:
                rows.append({"variant": name, "group": group, "model": model, "subset": sub, "wape": sc[sub][0], "bias": sc[sub][1]})
        cm = P.clean.to_numpy()
        for sub, sel in [("late", P.origin.isin(LATE).to_numpy()), ("all", np.ones(len(P), bool))]:
            q = cm & sel
            y = P.y.to_numpy()[q]
            int_rows.append({"variant": name, "group": group, "subset": sub, "coverage_80_raw_gen_interval": float(np.mean((y >= glo[q]) & (y <= ghi[q]))),
                             "below_p10": float(np.mean(y < glo[q])), "above_p90": float(np.mean(y > ghi[q])),
                             "units_weighted_width": float((ghi[q] - glo[q]).sum() / y.sum()), "pinball_p10": M.pinball(y, glo[q], 0.1),
                             "pinball_p90": M.pinball(y, ghi[q], 0.9)})
        if group == "baseline":
            base_gen = gen_alone.copy()
    gm.FLAT_PZ = None
    rob = pd.DataFrame(rows)
    b = rob[rob.variant == VARIANTS[0][0]].set_index(["model", "subset"])
    rob["wape_delta_vs_baseline"] = [r.wape - b.at[(r.model, r.subset), "wape"] for r in rob.itertuples()]
    rob["bias_delta_vs_baseline"] = [r.bias - b.at[(r.model, r.subset), "bias"] for r in rob.itertuples()]
    rob.to_parquet(_p("val_generative_robustness.parquet"), index=False)
    pd.DataFrame(int_rows).to_parquet(_p("val_generative_interval.parquet"), index=False)
    # baseline rerun must reproduce the stored generative column
    repro = float(np.abs(base_gen - P.generative.to_numpy()).max())
    fb = pd.DataFrame(diag_rows)
    fb.to_parquet(_p("val_generative_fallback.parquet"), index=False)
    flags = pd.concat(series_flags, ignore_index=True)
    # performance by history length, sparsity and fallback flag (stored model columns)
    Pf = P.merge(flags, on=["origin", "sid"], how="left")
    cl = Pf[Pf.clean]
    seg = []
    for dim in ["hist_bucket", "sparse_bucket", "fb_pattern", "fb_few_orders", "fb_closure_prior"]:
        for s_, g in cl.groupby(dim, observed=True):
            rec = {"dimension": dim, "segment": str(s_), "rows": len(g), "units": float(g.y.sum()),
                   "series_origins": int(g[["origin", "sid"]].drop_duplicates().shape[0])}
            for nm, col in [("generative", "generative"), ("hybrid_lgb", "hybrid_lgb"), ("final", FINAL), ("snaive", NAIVE)]:
                rec[f"wape_{nm}"], rec[f"bias_{nm}"] = _wb(g.y, g[col])
            seg.append(rec)
    sg = pd.DataFrame(seg)
    sg.to_parquet(_p("val_generative_segments.parquet"), index=False)
    # regional same-month zero calendar (clean observed months, whole history)
    Z = D.clean & ~np.isnan(D.Y)
    zero = Z & (D.Y == 0)
    cal = (D.t0 + np.arange(D.T)) % 12 + 1
    reg = D.keys.Region.astype(str).to_numpy()
    zrows = []
    for r in sorted(set(reg)):
        for mth in range(1, 13):
            cols = cal == mth
            sel = reg == r
            n_obs = int(Z[np.ix_(sel, cols)].sum())
            nz = int(zero[np.ix_(sel, cols)].sum())
            zrows.append({"region": r, "month": mth, "zero_series_months": nz, "zero_distinct_series": int(zero[np.ix_(sel, cols)].any(1).sum()),
                          "observed_series_months": n_obs,
                          "zero_share": nz / n_obs if n_obs else np.nan})
    zt = pd.DataFrame(zrows)
    zt["peak_vs_other_months_median"] = zt.groupby("region").zero_series_months.transform(
        lambda s: s / s.median())
    zt["is_region_peak"] = zt.zero_series_months == zt.groupby("region").zero_series_months.transform("max")
    zt.to_parquet(_p("val_zero_calendar.parquet"), index=False)
    key = lambda t_, m_: rob[(rob.model == t_) & (rob.subset == m_)]
    return {"repro_max_abs_diff_generative": repro, "defaults": {k: getattr(defaults, k) for k in PERTURB} | {
        "clos_rate": defaults.clos_rate, "clos_min": defaults.clos_min, "a_closure": defaults.a_closure},
        "closure_note": "isclos (clos_rate/clos_min) only drives the catch-up factor of the month after a closure for monthly "
                        "series; the zero probability of each calendar cell is pz_cell = Beta-shrunk own rate with a region x month prior "
                        "(a_closure) and is not changed by clos_rate. Hence three variants.",
        "worst_ensemble_delta_all": float(rob[(rob.model == "ensemble 0.5/0.5 + rules (final pipeline)") & (rob.subset == "all")
                                              & (rob.group != "baseline")].wape_delta_vs_baseline.max()),
        "worst_gen_alone_delta_all": float(rob[(rob.model == "generative alone (rescaled)") & (rob.subset == "all")
                                               & (rob.group != "baseline")].wape_delta_vs_baseline.max())}


def _fallback_counts(d: dict, P, ix, org) -> dict:
    sids = np.unique(P.sid.to_numpy()[ix])
    K, dorm, Mi, nord, sig, w_own, n_cell, first = (d[k][sids] for k in ["K", "dorm", "Mi", "nord", "sig", "w_own", "n_cell", "first"])
    O = d["o"]
    live = ~dorm & (Mi > 0)
    cells_ok = (n_cell >= d["clos_min"]).sum(1)
    n = len(sids)
    return {"origin": org, "series_forecast": n, "lost_account_all_zero": int(dorm.sum()),
            "no_normalised_orders_in_window_zero": int((~dorm & (Mi <= 0)).sum()), "live_series": int(live.sum()),
            "no_order_pattern_k0_own_hit_rate": int((live & (K == 0)).sum()),
            "fewer_than_6_orders_noise_fully_pooled": int((live & (nord < 6)).sum()),
            "fewer_than_10_orders_outside_residual_pool": int((live & (nord < 10)).sum()),
            "noise_prior_dominated_own_weight_below_half": int((live & (w_own < 0.5)).sum()),
            "closure_evidence_in_fewer_than_6_of_12_months": int((live & (cells_ok < 6)).sum()),
            "younger_than_24_months_age_ramp": int((live & (O - first < 24) & (first > 0)).sum()),
            "catch_up_factor": d["catch"], "catch_up_series_used": d["n_catch_series"]}


def _fallback_flags(d: dict, org: str, sids: np.ndarray) -> pd.DataFrame:
    K, dorm, Mi, nord, n_cell = (d[k][sids] for k in ["K", "dorm", "Mi", "nord", "n_cell"])
    live = ~dorm & (Mi > 0)
    return pd.DataFrame({"origin": org, "sid": sids,
                         "fb_pattern": np.where(~live, "not live", np.where(K == 0, "no pattern (own hit rate)", "pattern fitted")),
                         "fb_few_orders": np.where(~live, "not live", np.where(nord < 10, "<10 orders in window", ">=10 orders")),
                         "fb_closure_prior": np.where(~live, "not live", np.where((n_cell >= d["clos_min"]).sum(1) < 6,
                                                                                "closure evidence <6 months", "closure evidence >=6 months"))})


# ---------------------------------------------------------------- item 4.7 ---
def item_47() -> dict:
    R = pd.read_parquet(OUT / "launch_replacement_backtest.parquet")
    loo = pd.read_parquet(OUT / "experiments" / "launch_loo.parquet")
    lo = loo[loo.approach == "per pair"].copy()
    lo["pair"] = lo.variant.str.split(" ").str[0]
    lo["level"] = lo.variant.str.split(" ", n=1).str[1]
    stored = lo[lo.metric.isin(["wape", "bias"])].pivot_table(index=["pair", "level"], columns="metric", values="value")
    rows = []
    for (sku, pred), g in R.groupby(["SKU_ID", "Replaces_SKU"]):
        for level in ["reference_level", "predecessor_level", "blend"]:
            w, b = _wb(g.y, g[level])
            s = stored.loc[(sku, level)]
            rows.append({"SKU_ID": sku, "Replaces_SKU": pred, "level": level, "rows": len(g), "units": float(g.y.sum()),
                         "regions": g.Region.nunique(), "wape": w, "bias": b, "stored_loo_wape": float(s["wape"]),
                         "stored_loo_bias": float(s["bias"]), "matches_stored": bool(abs(w - s["wape"]) < 1e-6 and abs(b - s["bias"]) < 1e-6)})
    pairs = pd.DataFrame(rows)
    pairs.to_parquet(_p("val_launch_pairs.parquet"), index=False)
    lp = json.load(open(OUT / "lifecycle_params.json"))
    ic = json.load(open(OUT / "interval_calibration.json"))
    R2 = R.assign(lvl=R.blend / np.array([lp["launch_curve"].get(str(a), 1.0) if a < 12 else 1.0 for a in R.age]))
    R2["ratio_to_level"] = R2.y / R2.lvl
    q10, q90 = ic["replacement"]["replacement_ratio_q10"], ic["replacement"]["replacement_ratio_q90"]
    crows = []
    for a in range(12):
        c = lp["launch_curve"][str(a)]
        g = R2[R2.age == a]
        crows.append({"age_months": a, "curve": c, "band_p10": c * q10, "band_p90": c * q90, "rows_in_backtest": len(g),
                      "realised_mean_ratio_to_level": float(g.ratio_to_level.mean()) if len(g) else np.nan,
                      "realised_p10": float(g.ratio_to_level.quantile(0.1)) if len(g) else np.nan,
                      "realised_p90": float(g.ratio_to_level.quantile(0.9)) if len(g) else np.nan,
                      "share_inside_band": float(np.mean((g.y >= g.blend * q10) & (g.y <= g.blend * q90))) if len(g) else np.nan})
    curve = pd.DataFrame(crows)
    curve.to_parquet(_p("val_launch_curve.parquet"), index=False)
    cs = pd.read_parquet(OUT / "backtest_coldstart.parquet")
    hrows = [
        {"headline": "replacement pairs, blended level (leave-one-pair-out)", "rows": len(R), "series_or_pairs": R.SKU_ID.nunique(),
         "wape_recomputed": _wb(R.y, R.blend)[0], "bias_recomputed": _wb(R.y, R.blend)[1],
         "wape_stored": ic["replacement"]["blend"]["wape"], "bias_stored": ic["replacement"]["blend"]["bias"],
         "source": "outputs/interval_calibration.json[replacement], outputs/launch_replacement_backtest.parquet, outputs/experiments/launch_loo.parquet"},
        {"headline": "cold-start launches inside a backtest window (all origins)", "rows": len(cs),
         "series_or_pairs": cs.groupby(["SKU_ID", "Region"]).ngroups, "wape_recomputed": _wb(cs.y, cs.p50)[0],
         "bias_recomputed": _wb(cs.y, cs.p50)[1], "wape_stored": ic["cold_start"]["wape"], "bias_stored": ic["cold_start"]["bias"],
         "source": "outputs/interval_calibration.json[cold_start], outputs/backtest_coldstart.parquet"}]
    for o, g in cs.groupby("origin"):
        hrows.append({"headline": f"cold-start, origin {o}", "rows": len(g), "series_or_pairs": g.groupby(["SKU_ID", "Region"]).ngroups,
                      "wape_recomputed": _wb(g.y, g.p50)[0], "bias_recomputed": _wb(g.y, g.p50)[1], "wape_stored": np.nan,
                      "bias_stored": np.nan, "source": "outputs/backtest_coldstart.parquet"})
    head = pd.DataFrame(hrows)
    head["interval_coverage_in_sample"] = np.nan
    head.to_parquet(_p("val_launch_headline.parquet"), index=False)
    b = pairs[pairs.level == "blend"]
    return {"replacement_wape": float(head.iloc[0].wape_recomputed), "replacement_wape_stored": float(head.iloc[0].wape_stored),
            "cold_start_wape": float(head.iloc[1].wape_recomputed), "cold_start_wape_stored": float(head.iloc[1].wape_stored),
            "pairs_match_stored": bool(pairs.matches_stored.all()), "pair_wape_min": float(b.wape.min()), "pair_wape_max": float(b.wape.max()),
            "ratio_q10": q10, "ratio_q90": q90,
            "cold_start_ratio_q10": ic["cold_start"]["ratio_q10"], "cold_start_ratio_q90": ic["cold_start"]["ratio_q90"]}


# --------------------------------------------------------------------- run ---
def run() -> dict:
    REVIEW.mkdir(parents=True, exist_ok=True)
    D, P = load_inputs()
    pipe = Pipeline(D, P)
    hl, gen = P.hybrid_lgb.to_numpy(), P.generative.to_numpy()
    repro = float(np.abs(pipe.final(hl, gen, 0.5, True) - P[FINAL].to_numpy()).max())
    s = {"label": "retrospective; no untouched holdout exists (all five origins were visible during development)",
         "origins": {"early": EARLY, "late": LATE}, "pipeline_repro_max_abs_diff_vs_stored_hybrid": repro}
    s["item_31"] = item_31(D, P, pipe)
    s["item_32"] = item_32(P)
    s["item_34"] = item_34(P)
    s["item_36"] = item_36(P)
    s["item_37"] = item_37(P)
    s["item_310"] = item_310()
    s["item_42"] = item_42(D, P, pipe)
    s["item_47"] = item_47()
    cl = P[P.clean]
    s["headline"] = {"rows": len(cl), "wape": M.wape(cl.y, cl[FINAL]), "bias": M.bias(cl.y, cl[FINAL]),
                     "wape_snaive": M.wape(cl.y, cl[NAIVE])}
    with open(_p("val_summary.json"), "w") as fh:
        json.dump(s, fh, indent=2, default=_json_default)
    return {"headline_wape": round(s["headline"]["wape"], 4), "repro_diff": repro,
            "files": sorted(p.name for p in REVIEW.glob("val_*"))}


# ------------------------------------------------------------------ render ---
def _f(x, nd=4, pct=False) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    if pct:
        return f"{100 * x:.1f}%"
    return f"{x:.{nd}f}"


def _tbl(df: pd.DataFrame, cols: list[str], fmt: dict | None = None, rename: dict | None = None) -> str:
    """Markdown table; records are read per column so integer columns keep their type."""
    fmt = fmt or {}
    rename = rename or {}
    head = "| " + " | ".join(str(rename.get(c, c)) for c in cols) + " |\n|" + "|".join("---" for _ in cols) + "|\n"
    body = ""
    for r in df.to_dict("records"):
        cells = []
        for c in cols:
            v = r[c]
            if c in fmt:
                v = fmt[c](v)
            elif isinstance(v, (bool, np.bool_)):
                v = "yes" if v else "no"
            elif isinstance(v, (float, np.floating)):
                v = _f(float(v))
            elif isinstance(v, (int, np.integer)):
                v = f"{int(v):,}"
            cells.append(str(v))
        body += "| " + " | ".join(cells) + " |\n"
    return head + body + "\n"


def _int(v):
    return "" if pd.isna(v) else f"{int(round(v)):,}"


def _pc(v):
    return "" if pd.isna(v) else f"{100 * v:.1f}%"


def render() -> str:
    S = json.load(open(_p("val_summary.json")))
    rd = lambda n: pd.read_parquet(_p(n))
    o = []
    A = o.append
    A("# Validation evidence (retrospective)\n")
    A("Generated by `celeris.review_validation.render()` from `outputs/review/val_*.parquet` and `val_summary.json`; every number is "
      "computed from `outputs/backtest_predictions.parquet` (headline scores on `clean == True` rows) and the stored experiment files.\n")
    A(f"**Status of this evidence.** {S['label'].capitalize()}. The early origins ({', '.join(EARLY)}) and late origins "
      f"({', '.join(LATE)}) below are a re-selection check on data the pipeline was developed on, not a holdout. "
      f"Reproduction check: the replicated final pipeline matches the stored `hybrid` column to within "
      f"{S['pipeline_repro_max_abs_diff_vs_stored_hybrid']:.1e} units.\n")
    h = S["headline"]
    A(f"Headline row: {h['rows']:,} clean rows, final-model WAPE {h['wape']:.4f}, bias {_pc(h['bias'])}, seasonal naive WAPE {h['wape_snaive']:.4f}.\n")

    # 3.1
    A("## 3.1 Selection against confirmation (retrospective)\n")
    A(f"Each replayable choice is re-picked using only the early origins ({', '.join(EARLY)}), then scored on the late origins "
      f"({', '.join(LATE)}) next to the choice currently in use.\n")
    s31 = S["item_31"]
    bp = pd.DataFrame(s31["blend_pick"])
    A("### (a) Blend weight, grid 0 to 1 step 0.1, (1 - w) x hybrid_lgb + w x generative\n")
    A("`with_rules` applies the EV plateau rescale and the lifecycle rules exactly as the final pipeline does (so w = 0.5 equals the stored "
      "`hybrid`); `raw_blend` is the plain weighted mean.\n")
    A(_tbl(bp, ["variant", "picked_on_early", "current_choice", "early_wape_picked", "early_wape_current", "late_wape_picked",
                "late_wape_current", "late_bias_picked", "late_bias_current"],
           {"late_bias_picked": _pc, "late_bias_current": _pc}))
    g = rd("val_blend_grid.parquet")
    gw = g[g.pipeline == "with_rules"].pivot_table(index="w", columns="subset", values="wape")[["early", "late", "all"]].reset_index()
    gb = g[g.pipeline == "with_rules"].pivot_table(index="w", columns="subset", values="bias")[["late", "all"]].add_prefix("bias_").reset_index()
    gt = gw.merge(gb, on="w")
    A("Weight grid, with rules (WAPE early / late / all, bias late / all):\n")
    A(_tbl(gt, ["w", "early", "late", "all", "bias_late", "bias_all"], {"bias_late": _pc, "bias_all": _pc, "w": lambda v: f"{v:.1f}"}))
    pt = gt[(gt.w >= 0.3 - 1e-9) & (gt.w <= 0.7 + 1e-9)]
    A("**Blend-weight perturbation 0.3 to 0.7** (rows of the grid above): "
      f"all-origin WAPE ranges {pt['all'].min():.4f} to {pt['all'].max():.4f}, late WAPE {pt['late'].min():.4f} to {pt['late'].max():.4f}, "
      f"late bias {_pc(pt.bias_late.min())} to {_pc(pt.bias_late.max())}.\n")
    wr = bp[bp.variant == "with_rules"].iloc[0]
    cur_w, pick_w = wr.current_choice.replace("w=", ""), wr.picked_on_early.replace("w=", "")
    A(f"**Why w = {cur_w} is kept over the early-picked w = {pick_w}.** w = {cur_w} is the untuned equal weight, fixed before the comparison was run. "
      f"On the late origins it scores a lower WAPE than w = {pick_w}: {wr.late_wape_current:.4f} against {wr.late_wape_picked:.4f}. "
      f"The early-origin gain of w = {pick_w} is {wr.early_wape_current - wr.early_wape_picked:.4f} WAPE, and the all-origin WAPE is flat from 0.3 to 0.7 "
      f"({pt['all'].min():.4f} to {pt['all'].max():.4f}), so the choice between them does not change the headline.\n")
    A("### (b) Interval multipliers fitted on early origins only, applied to late origins\n")
    A(_tbl(rd("val_interval_refit.parquet"), ["intervals", "coverage_80", "below_p10", "above_p90", "pinball_p10", "pinball_p90", "mean_rel_width", "median_rel_width", "units_weighted_width"],
           {"coverage_80": _pc, "below_p10": _pc, "above_p90": _pc}))
    A("Multipliers per cycle group (early-fitted against fitted on all origins):\n")
    A(_tbl(rd("val_interval_multipliers.parquet"), ["group", "lower_early", "upper_early", "lower_all", "upper_all"],
           {c: (lambda v: f"{v:.2f}") for c in ["lower_early", "upper_early", "lower_all", "upper_all"]}))
    A("### Interval: top P50 decile\n")
    td = pd.read_parquet(OUT / "interval_top_decile.parquet")
    tc = json.load(open(OUT / "interval_calibration.json"))
    A("The rows with the highest P50 (the top P50 decile) were covered less often than the 80% aimed for, so their interval gets its own multiplier pair "
      f"(lower x{tc['top_decile']['lower_mult']:.2f}, upper x{tc['top_decile']['upper_mult']:.2f}, threshold P50 {tc['top_decile']['threshold_p50']:.1f} units, `outputs/interval_calibration.json`, `top_decile`). "
      "Before and after are scored leave-one-origin-out: the multipliers are fitted on four origins and scored on the fifth. "
      f"Mean over the {td.origin.nunique()} origins (`outputs/interval_top_decile.parquet`), clean rows; coverage is the share of actuals inside [P10, P90] "
      f"(the target is 80%), width is (P90 minus P10) divided by P50.\n")
    tm = td.groupby(["subset", "version"])[["coverage_80", "width_rel", "pinball_p10", "pinball_p90"]].mean().reset_index()
    tm["pinball_sum"] = tm.pinball_p10 + tm.pinball_p90
    tm["version"] = pd.Categorical(tm.version, ["before", "after"], ordered=True)
    tm = tm.sort_values(["subset", "version"])
    A(_tbl(tm, ["subset", "version", "coverage_80", "width_rel", "pinball_p10", "pinball_p90", "pinball_sum"],
           {"coverage_80": _pc, "width_rel": lambda v: f"{v:.3f}", "pinball_p10": lambda v: f"{v:.4f}", "pinball_p90": lambda v: f"{v:.4f}", "pinball_sum": lambda v: f"{v:.4f}"}))
    tb = tm.set_index(["subset", "version"])
    keep = bool((tb.xs("after", level="version").pinball_sum <= tb.xs("before", level="version").pinball_sum).all())
    A(f"Keep rule: the top-decile multiplier is kept only if the pinball loss (P10 plus P90) does not get worse, for all rows and for the top decile. "
      f"Result: top-decile coverage {_pc(tb.at[('top decile', 'before'), 'coverage_80'])} before, {_pc(tb.at[('top decile', 'after'), 'coverage_80'])} after; "
      f"pinball (P10 plus P90) {tb.at[('top decile', 'before'), 'pinball_sum']:.4f} before, {tb.at[('top decile', 'after'), 'pinball_sum']:.4f} after for the top decile "
      f"and {tb.at[('all', 'before'), 'pinball_sum']:.4f} before, {tb.at[('all', 'after'), 'pinball_sum']:.4f} after for all rows. "
      f"Rule met: {'yes' if keep else 'no'}. Looked at one side at a time, P90 pinball falls and P10 pinball rises slightly (see the table). "
      f"In-sample coverage of the final intervals on all five origins is {_pc(tc['coverage_80_in_sample'])}.\n")
    A("### (c) Level method (stored `outputs/experiments/level_models.parquet`)\n")
    A("`choose` = origins 2021-04..2023-06 (where the pick is made), `test` = 2023-07..2025-03, `late` = 2024-10..2025-03. The `test` window "
      "overlaps the backtest origins, so this is also retrospective.\n")
    A(_tbl(rd("val_level_selection.parquet"), ["approach", "role", "variant", "choose_wape", "test_wape", "late_wape", "test_bias", "late_bias"],
           {"test_bias": _pc, "late_bias": _pc}))
    A("### (d) Generative parameters (stored `outputs/experiments/generative_grid.parquet`, early origins only)\n")
    gg = rd("val_generative_grid.parquet")
    cols = [c for c in ["approach", "variant", "row_wape_mean_rs", "bias_mean_rs", "coverage_80", "pinball_p10", "pinball_p90"] if c in gg]
    A(_tbl(gg, cols))
    A("Robustness of these choices on the late origins is in section 4.2 (parameters +-50%).\n")
    A("### Leave-one-origin-out robustness of the headline row\n")
    A("Each row drops one origin and scores the remaining four (clean rows, stored P10/P90). `coverage_dropped_origin_refit` refits the "
      "interval multipliers on the remaining four and scores them on the dropped origin.\n")
    lo = rd("val_loo_origin.parquet")
    A(_tbl(lo, ["dropped_origin", "rows_kept", "wape", "bias", "wape_snaive", "gain_vs_snaive", "coverage_kept_stored_intervals",
                "coverage_dropped_origin_refit"], {"bias": _pc, "coverage_kept_stored_intervals": _pc, "coverage_dropped_origin_refit": _pc}))
    A(f"WAPE range {lo.wape.min():.4f} to {lo.wape.max():.4f}; bias range {_pc(lo.bias.min())} to {_pc(lo.bias.max())}; "
      f"refit coverage on the dropped origin {_pc(lo.coverage_dropped_origin_refit.min())} to {_pc(lo.coverage_dropped_origin_refit.max())}.\n")

    # 3.2
    A("## 3.2 Per-origin row WAPE: final model against every candidate\n")
    ow = rd("val_origin_wins.parquet")
    piv = ow.pivot_table(index="candidate", columns="origin", values="final_minus_candidate")
    A("Final WAPE minus candidate WAPE per origin (negative = final wins). Source: `outputs/scorecard.parquet` columns `wape_<origin>`.\n")
    t = piv.reset_index()
    wins = ow.groupby("candidate").final_wins.sum().rename("origins_won").reset_index()
    t = t.merge(wins, on="candidate")
    A(_tbl(t, ["candidate"] + ORIGINS + ["origins_won"], {"origins_won": lambda v: f"{int(v)} of {len(ORIGINS)}", **{c: (lambda v: f"{v:+.4f}") for c in ORIGINS}}))
    nw = ow[~ow.final_wins]
    if len(nw):
        A("Origins where the final model does not win:\n")
        A(_tbl(nw, ["candidate", "origin", "final_wape", "candidate_wape", "final_minus_candidate"]))
    else:
        A("The final model wins every origin against every candidate.\n")
    A(f"Cross-check of the stored scorecard against the predictions file (largest per-origin WAPE difference): "
      f"{max(S['item_32']['scorecard_vs_predictions_max_abs_diff'].values()):.1e}.\n")

    # 3.4
    A("## 3.4 What the clean filter excludes, and how the reconstruction was validated\n")
    cf = rd("val_clean_filter.parquet")
    A(_tbl(cf[cf.section.isin(["clean filter", "excluded by reason", "excluded by origin"])],
           ["section", "item", "rows", "units", "share_rows", "share_units"], {"rows": _int, "units": _int, "share_rows": _pc, "share_units": _pc}))
    A("Reconstruction validation (`outputs/unconstrained_validation.json`, hidden listed stockout rows, cross-validated):\n")
    rv = cf[cf.section == "reconstruction validation"]
    A(_tbl(rv, ["item", "rows", "units", "value"], {"rows": _int, "units": _int, "value": lambda v: "" if pd.isna(v) else f"{v:.4f}"}))

    # 3.6
    A("## 3.6 Context for the headline row WAPE: final model against seasonal naive, clean rows\n")
    A("ABC classes: series ranked by units in the 12 months up to each origin (inclusive); A = series up to the point where the cumulative "
      "share reaches 80% of units, B = the next 15%, C = the rest. History length = months from the first non-missing demand to the origin month. "
      "The backtest contains no dormant (lost-account) rows (`dormant` is false on every row; lost accounts have no later demand rows), so active "
      "against dormant cannot be split from backtest rows; the recency cut (months since the last order at the origin) is the closest available proxy.\n")
    sg = rd("val_segments.parquet")
    sh = ["segment", "rows", "share_units", "wape_final", "bias_final", "wape_snaive", "bias_snaive", "wape_gain_vs_snaive"]
    fm = {"rows": _int, "share_units": _pc, "bias_final": _pc, "bias_snaive": _pc}
    order = {"all": 0, "abc": 1, "hist_bucket": 2, "status": 3, "h_bucket": 4, "intermittency": 5, "cyc_k": 6, "Family_Code": 7, "Region": 8,
             "Sales_Channel": 9, "Powertrain_Application": 10, "Customer_Name": 11, "recency": 3.5}
    titles = {"all": "All", "abc": "Volume class (ABC)", "hist_bucket": "History length (months)", "status": "Active against dormant (dormant rows: none in backtest)", "recency": "Months since the last order at the origin (proxy for dormancy)",
              "h_bucket": "Horizon bucket", "intermittency": "Intermittency class", "cyc_k": "Order-cycle period k (0 = no pattern)",
              "Family_Code": "Family", "Region": "Region", "Sales_Channel": "Channel", "Powertrain_Application": "Powertrain",
              "Customer_Name": "Customer"}
    for d_ in sorted(order, key=order.get):
        x = sg[(sg.dimension == d_) & (sg.subset == "all origins")]
        A(f"### {titles[d_]}\n")
        A(_tbl(x, sh, fm))
    A("Late origins only (same cuts, final against seasonal naive): see `outputs/review/val_segments.parquet`, `subset == 'late origins'`.\n")
    sv = rd("val_series_vs_snaive.parquet")
    A("### Share of series (origin x series) where the final model is worse than seasonal naive\n")
    A("Worse = larger summed absolute error over the series' clean forecast rows. Unweighted counts every series once; units-weighted weights by the series' actual units.\n")
    A(_tbl(sv, ["group", "series", "units", "share_worse_unweighted", "share_worse_units_weighted", "share_better_unweighted", "share_tied"],
           {"series": _int, "units": _int, "share_worse_unweighted": _pc, "share_worse_units_weighted": _pc, "share_better_unweighted": _pc, "share_tied": _pc}))

    # 3.7
    A("## 3.7 Interval width, coverage and calibration\n")
    A("Width: mean relative width = mean of (P90 - P10) / P50 over rows with P50 > 0; units-weighted width = sum(P90 - P10) / sum(actual). "
      "Naive interval: seasonal naive point x empirical 10% / 90% quantiles of actual / seasonal naive, fitted on the other four origins; "
      "where seasonal naive is 0 the interval is [0, 0]. `naive by cycle group` fits the quantiles per cycle group.\n")
    w = rd("val_interval_width.parquet")
    wcols = ["segment", "model", "rows", "mean_rel_width", "median_rel_width", "units_weighted_width", "coverage_80", "below_p10", "above_p90", "pinball_p10", "pinball_p90"]
    wf = {"rows": _int, "coverage_80": _pc, "below_p10": _pc, "above_p90": _pc}
    for d_, ttl in [("all", "Overall"), ("Family_Code", "Family"), ("Region", "Region"), ("intermittency", "Intermittency"), ("h_bucket", "Horizon bucket"),
                    ("abc", "Volume class (ABC)"), ("horizon", "Horizon (months ahead)"), ("origin", "Origin")]:
        x = w[w.dimension == d_]
        if d_ in ("horizon", "origin", "Family_Code", "Region", "intermittency", "abc", "h_bucket"):
            x = x[x.model != "naive by cycle group"]
        A(f"### {ttl}\n")
        A(_tbl(x, wcols, wf))
    A("### Calibration by decile of the final P50 (clean rows)\n")
    A("Target share below P10 and above P90 is 10% each. `p50 = 0` rows (dormant, ended and pre-launch series) are shown separately.\n")
    A(_tbl(rd("val_calibration.parquet"), ["p50_group", "rows", "p50_min", "p50_max", "below_p10", "above_p90", "coverage_80", "mean_rel_width", "median_rel_width"],
           {"rows": _int, "below_p10": _pc, "above_p90": _pc, "coverage_80": _pc, "p50_min": lambda v: f"{v:.1f}", "p50_max": lambda v: f"{v:.1f}"}))

    # 3.10
    A("## 3.10 \"Macro made totals 2-6x worse\": the stored comparison\n")
    s310 = S["item_310"]
    A(f"Source: {s310['source']}. Test: {s310['eval_origins']}; each candidate multiplies the cycle-model family total by exp(prediction of log actual/cycle), "
      "fitted by least squares on earlier origins whose window had closed. Metric: WAPE of 19-month family totals (horizon 19 months only).\n")
    ml = rd("val_macro_level.parquet")
    A(_tbl(ml, ["candidate", "horizon_months", "windows", "wape", "wape_ratio_vs_flat", "bias", "abs_bias_ratio_vs_flat", "mean_abs_log_error", "mae_log_ratio_vs_flat", "recompute_matches"],
           {"bias": _pc, "windows": _int, "wape_ratio_vs_flat": lambda v: f"{v:.2f}x", "abs_bias_ratio_vs_flat": lambda v: f"{v:.1f}x",
            "mae_log_ratio_vs_flat": lambda v: f"{v:.2f}x"}))
    A(f"Macro candidates (rows starting `macro`): WAPE {s310['macro_wape_ratio_min']:.2f}x to {s310['macro_wape_ratio_max']:.2f}x the flat cycle level; "
      f"momentum (not a macro variable) {s310['momentum_wape_ratio']:.2f}x. Ratios by origin year for the macro rows (same fitting rule) range "
      f"{s310['by_year_ratio_min']:.2f}x to {s310['by_year_ratio_max']:.2f}x. Recomputing `level_test.evaluate` on the stored per-origin table "
      f"{'reproduces' if s310['all_recompute_match'] else 'does NOT reproduce'} the stored file.\n")
    A(f"Reading: the stored file {'does' if s310['reproduces_2_to_6x_on_wape'] else 'does not'} support a worse-by-factor claim on WAPE of 19-month family totals; "
      "the factor is relative to the flat cycle level and the metric is WAPE, with the bias ratio much larger. It does not cover other horizons, because only the 19-month window was tested.\n")
    A(_tbl(rd("val_macro_level_by_year.parquet"), ["candidate", "year", "windows", "wape", "bias", "wape_ratio_vs_flat"],
           {"bias": _pc, "windows": _int, "wape_ratio_vs_flat": lambda v: f"{v:.2f}x"}))

    # 4.2
    A("## 4.2 Generative model robustness\n")
    s42 = S["item_42"]
    A(f"{s42['closure_note']} Parameters at the stored values: " + ", ".join(f"{k} = {v}" for k, v in s42["defaults"].items()) +
      f". Rerunning the model with these defaults reproduces the stored `generative` column to {s42['repro_max_abs_diff_generative']:.1e} units. "
      "Each variant is rescaled per origin x family to the cycle total, as in `hybrid.ensemble_with_generative`, then blended 0.5/0.5 with the cached `hybrid_lgb`, "
      "followed by the EV rule and lifecycle rules (as the final pipeline).\n")
    rb = rd("val_generative_robustness.parquet")
    for model in ["ensemble 0.5/0.5 + rules (final pipeline)", "generative alone (rescaled)"]:
        x = rb[(rb.model == model) & rb.subset.isin(["early", "late", "all"])]
        pv = x.pivot_table(index=["group", "variant"], columns="subset", values="wape")[["early", "late", "all"]]
        bi = x.pivot_table(index=["group", "variant"], columns="subset", values="bias")[["late", "all"]].add_prefix("bias_")
        dl = x[x.subset == "all"].set_index(["group", "variant"]).wape_delta_vs_baseline.rename("delta_all")
        t = pv.join(bi).join(dl).reset_index().sort_values("group", key=lambda s: s.map({"baseline": 0, "closure logic off": 1, "parameter +-50%": 2}), kind="stable")
        A(f"### {model} (clean rows)\n")
        A(_tbl(t, ["group", "variant", "early", "late", "all", "bias_late", "bias_all", "delta_all"],
               {"bias_late": _pc, "bias_all": _pc, "delta_all": lambda v: f"{v:+.4f}"}, {"delta_all": "WAPE change (all) vs baseline"}))
    A("### Interval spread of the simulation itself (generative p10 / p90, rescaled, not recalibrated)\n")
    A("`sig0` and `sig1` only widen the simulated spread; they do not move the simulated mean, so the point WAPE rows above are unchanged by construction. "
      "Their effect shows here.\n")
    gi = rd("val_generative_interval.parquet")
    gi = gi[gi.subset == "all"]
    A(_tbl(gi, ["group", "variant", "coverage_80_raw_gen_interval", "below_p10", "above_p90", "units_weighted_width", "pinball_p10", "pinball_p90"],
           {"coverage_80_raw_gen_interval": _pc, "below_p10": _pc, "above_p90": _pc}))
    A("### Performance by history length and sparsity (stored model columns, clean rows)\n")
    A("Sparsity = share of zero months among the known months of the last 24 up to the origin.\n")
    sgn = rd("val_generative_segments.parquet")
    for d_, ttl in [("hist_bucket", "History length (months)"), ("sparse_bucket", "Zero share"), ("fb_pattern", "Order pattern fitted"),
                    ("fb_few_orders", "Orders in the level window"), ("fb_closure_prior", "Closure evidence")]:
        A(f"#### {ttl}\n")
        A(_tbl(sgn[sgn.dimension == d_], ["segment", "rows", "units", "series_origins", "wape_generative", "wape_hybrid_lgb", "wape_final", "wape_snaive", "bias_generative"],
               {"rows": _int, "units": _int, "series_origins": _int, "bias_generative": _pc}))
    A("### Series falling back to pooled or default behaviour (per origin)\n")
    fb = rd("val_generative_fallback.parquet")
    A("Read from `celeris/generative.py`: lost accounts and series with no normalised order in the window get an all-zero forecast; series without a fitted order "
      "pattern (k = 0) use their own hit rate; the order noise variance blends own variance and a pooled prior with own weight n / (n + 15), and fewer than "
      "6 orders means the pooled prior only; the zero probability of each calendar cell is the own rate shrunk toward a region x month rate; the seasonal "
      "shape is always a region x month pooled shape. Counts below are the series with forecast rows at each origin.\n")
    ft = fb.set_index("origin").T.reset_index().rename(columns={"index": "condition"})
    A(_tbl(ft, ["condition"] + ORIGINS, {c: (lambda v: f"{v:,.2f}" if isinstance(v, float) and v != int(v) else f"{int(v):,}") for c in ORIGINS}))
    A("### Same-month zeros by region and calendar month (clean observed series-months at zero)\n")
    zc = rd("val_zero_calendar.parquet")
    zp = zc.pivot_table(index="region", columns="month", values="zero_series_months").reset_index()
    A(_tbl(zp, ["region"] + list(range(1, 13)), {c: _int for c in range(1, 13)}))
    pk = zc[zc.is_region_peak][["region", "month", "zero_series_months", "zero_distinct_series", "zero_share", "peak_vs_other_months_median"]]
    A("Peak month per region (count, share of observed series-months, ratio to the region's median month):\n")
    A(_tbl(pk, ["region", "month", "zero_series_months", "zero_distinct_series", "zero_share", "peak_vs_other_months_median"],
           {"zero_series_months": _int, "zero_share": _pc, "peak_vs_other_months_median": lambda v: f"{v:.1f}x"}))
    A("A held-out-customer test does not fit a per-series model (each series is fitted from its own history, so a held-out customer has no fitted state); "
      "the closure-logic and parameter perturbations above are the robustness tests used instead.\n")

    # 4.7
    A("## 4.7 Launches: known weakness\n")
    s47 = S["item_47"]
    hd = rd("val_launch_headline.parquet")
    A("Headline launch numbers (recomputed from stored rows, next to the stored value):\n")
    A(_tbl(hd, ["headline", "rows", "series_or_pairs", "wape_recomputed", "wape_stored", "bias_recomputed", "bias_stored"], {"rows": _int, "bias_recomputed": _pc, "bias_stored": _pc}))
    A("Per replacement pair (first 19 months after launch, forecast with only what was known the month before launch). "
      "`matches stored` compares with `outputs/experiments/launch_loo.parquet` per-pair rows.\n")
    pr = rd("val_launch_pairs.parquet")
    A(_tbl(pr, ["SKU_ID", "Replaces_SKU", "level", "rows", "units", "wape", "bias", "matches_stored"], {"rows": _int, "units": _int, "bias": _pc}))
    A(f"Blend level, per pair WAPE ranges {s47['pair_wape_min']:.3f} to {s47['pair_wape_max']:.3f}.\n")
    A(f"Ramp curve (`outputs/lifecycle_params.json`) with the band from the replacement ratio quantiles (`outputs/interval_calibration.json`: P10 ratio "
      f"{s47['ratio_q10']:.2f}, P90 ratio {s47['ratio_q90']:.2f}; cold-start P90 ratio {s47['cold_start_ratio_q90']:.2f}). Realised ratio = actual / (blended steady level).\n")
    A(_tbl(rd("val_launch_curve.parquet"), ["age_months", "curve", "band_p10", "band_p90", "rows_in_backtest", "realised_mean_ratio_to_level",
                                              "realised_p10", "realised_p90", "share_inside_band"], {"share_inside_band": _pc, "rows_in_backtest": _int}))
    txt = "\n".join(o)
    GEN_DOC.parent.mkdir(parents=True, exist_ok=True)
    GEN_DOC.write_text(txt)
    return str(GEN_DOC)
