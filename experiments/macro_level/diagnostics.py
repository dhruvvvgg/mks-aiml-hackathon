"""Two pre-registered diagnostics on the macro level adjustment. ANALYSIS ONLY.

Run:  PYTHONPATH=src python3 experiments/macro_level/diagnostics.py
Writes only outputs/experiments/macro_level/{diagnostics.json, control_scores.parquet, history_yoy.parquet}.

DIAGNOSTIC 1  bias-only control
  Same procedure, origins, expanding window and 50/50 per-family / company blend as the chosen macro variant, but the
  fitted quantity is a CONSTANT: least squares on the log ratios r(o,t) = log(sum clean y / sum clean P50) with only an
  intercept, i.e. the mean log error of the earlier-origin pairs (target month <= current origin), per family and for
  the company; beta_family = 0.5 * mean_family + 0.5 * mean_company (a family with no pairs: the company mean);
  multiplier exp(1.0 * level) on every row of that family at that origin; the first origin gets 0.
  Nothing in the control is chosen (no indicator, lag, form, shrink or weight). Selection origins 2023-04, 2023-10,
  2024-04, confirmation 2024-10, 2025-03.
  Baseline = hybrid_pre_macro / q10_pre_macro / q90_pre_macro / p10_pre_macro / p90_pre_macro (reproduces the stored
  scorecard row 'sprint 3 final before macro level adjustment'). Macro variant = src/celeris/macro_level.py applied
  to hybrid_pre_macro (checked against the stored macro_multiplier column).
  Intervals: nested leave-one-origin-out recalibration with the repo functions (copied from run.py `recal`), plus the
  scaled variant (baseline stored p10/p90 x multiplier).
  Rule (confirmation origins): macro supported only if row WAPE beats the control by >= 0.002 AND company-total
  monthly WAPE beats the control.

DIAGNOSTIC 2  historical YoY check
  Company monthly totals of the shipped series (Units_Sold) and the reconstructed unconstrained demand series
  (`demand`, the series src/celeris/sanity.py uses), YoY = total(m)/total(m-12) - 1, flagged months, the
  lag-2 12-month change of Industrial_Util_Rate_Pct, and the forecast months 2026-11..2027-06 as sanity.py:59 computes them.
  Rule: the +-25% sanity threshold may be replaced only by a value derived from history.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)

from celeris import hybrid  # noqa: E402
from celeris import macro_level as ML  # noqa: E402
from celeris import metrics as M  # noqa: E402
from celeris import scorecard as SC  # noqa: E402

OUT = ROOT / "outputs"
EXPOUT = OUT / "experiments" / "macro_level"
ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
SEL, CONF = ORIGINS[:3], ORIGINS[3:]
SUBSETS = {**{o: [o] for o in ORIGINS}, "selection": SEL, "confirmation": CONF, "all": ORIGINS}
BLEND_W = 0.5
RULE1_ROW_GAIN = 0.002
FORECAST_MONTHS = ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06"]
PRE_FORECAST_COMMIT = "2557177^"   # the commit before the macro integration (96ea134): forecast_full without the multiplier


def mi(d: str) -> int:
    return int(d[:4]) * 12 + int(d[5:7]) - 1


def midx(i: int) -> str:
    return f"{i // 12}-{i % 12 + 1:02d}"


# =============================================================================== DIAGNOSTIC 1
pred = pd.read_parquet(OUT / "backtest_predictions.parquet")


def baseline_frame() -> pd.DataFrame:
    """Clean rows with the PRE-macro final model in the columns the experiment calls hybrid / q10 / q90 / p10 / p90."""
    b = pred[pred.clean].copy().reset_index(drop=True)
    b["hybrid"] = b["hybrid_pre_macro"]
    b["q10"], b["q90"] = b["q10_pre_macro"], b["q90_pre_macro"]
    b["p10"], b["p90"] = b["p10_pre_macro"], b["p90_pre_macro"]
    return b


bt = baseline_frame()
bt["tgt"] = bt.Date.map(mi)


def panel(keys: list[str]) -> pd.DataFrame:
    g = bt.groupby(["origin", "Date"] + keys)[["y", "hybrid"]].sum().reset_index()
    g = g[(g.y > 0) & (g.hybrid > 0)].copy()
    g["r"] = np.log(g.y / g.hybrid)
    g["o_i"] = g.origin.map({o: i for i, o in enumerate(ORIGINS)})
    g["t_i"] = g.Date.map(mi)
    return g


P_CO, P_FAM = panel([]), panel(["Family_Code"])


def control_multipliers() -> tuple[np.ndarray, dict]:
    """Expanding, leak-free, intercept-only (mean log error) level correction, blended 50/50 per family / company."""
    mult = np.ones(len(bt))
    info = {}
    for k, o in enumerate(ORIGINS):
        earlier = lambda P: (P.o_i.to_numpy() < k) & (P.t_i.to_numpy() <= mi(o))
        mc = earlier(P_CO)
        # least squares of r on a constant = the mean
        c = float(P_CO.r.to_numpy()[mc].mean()) if mc.any() else 0.0
        fam = {}
        for f in sorted(bt.Family_Code.unique()):
            mf = earlier(P_FAM) & (P_FAM.Family_Code.to_numpy() == f)
            n = int(mf.sum())
            ff = float(P_FAM.r.to_numpy()[mf].mean()) if n else 0.0
            fam[f] = {"level_ols": ff, "pairs": n, "level": BLEND_W * ff + (1 - BLEND_W) * c if n else c}
        sel = (bt.origin == o).to_numpy()
        lv = bt.loc[sel, "Family_Code"].map({f: v["level"] for f, v in fam.items()}).fillna(c).to_numpy()
        mult[sel] = np.exp(1.0 * lv)
        info[o] = {"company_level": c, "company_pairs": int(mc.sum()), "family": fam}
    return mult, info


def macro_multipliers() -> tuple[np.ndarray, dict]:
    """The integrated macro variant (src/celeris/macro_level.py) fitted on hybrid_pre_macro; clean rows, same order as bt."""
    m_all, coefs, _ = ML.backtest_multipliers(pred, p50="hybrid_pre_macro")
    pm = pd.Series(m_all, index=pred.index)[pred.clean.to_numpy()].to_numpy()
    return pm, coefs


def recal(train: pd.DataFrame, test: pd.DataFrame, mt, me):
    """Verbatim copy of run.py `recal`: repo calibration fitted on `train` (P50/q10/q90 scaled by mt), applied to `test` (me)."""
    p_tr, q10_tr, q90_tr = train.hybrid.to_numpy() * mt, train.q10.to_numpy() * mt, train.q90.to_numpy() * mt
    c = hybrid.fit_calibration_groups(train.y, p_tr, q10_tr, q90_tr, train.cyc_k)
    lo_tr, hi_tr = hybrid.apply_calibration_groups(p_tr, q10_tr, q90_tr, train.cyc_k, c)
    top = hybrid.fit_top_decile(train.y, p_tr, lo_tr, hi_tr)
    p_te, q10_te, q90_te = test.hybrid.to_numpy() * me, test.q10.to_numpy() * me, test.q90.to_numpy() * me
    lo, hi = hybrid.apply_calibration_groups(p_te, q10_te, q90_te, test.cyc_k, c)
    return hybrid.apply_top_decile(p_te, lo, hi, top)


def loo_interval(mult: np.ndarray):
    lo, hi = np.zeros(len(bt)), np.zeros(len(bt))
    for o in ORIGINS:
        te = (bt.origin == o).to_numpy()
        lo[te], hi[te] = recal(bt[~te], bt[te], mult[~te], mult[te])
    return lo, hi


def metrics(df: pd.DataFrame, p, lo, hi) -> dict:
    d = df.assign(_f=p, _lo=lo, _hi=hi)
    g = d.groupby(["origin", "Date"])[["y", "_f"]].sum()
    return {"row_wape": float(M.wape(d.y, d._f)), "wape_month_total": float(M.wape(g.y, g._f)),
            "bias": float(M.bias(d.y, d._f)), "coverage": float(((d.y >= d._lo) & (d.y <= d._hi)).mean()), "rows": int(len(d))}


def table(variant: str, mult: np.ndarray, lo, hi, method: str) -> list[dict]:
    p = bt.hybrid.to_numpy() * mult
    rows = []
    for name, origs in SUBSETS.items():
        s = bt.origin.isin(origs).to_numpy()
        rows.append({"variant": variant, "subset": name, "interval_method": method, **metrics(bt[s], p[s], lo[s], hi[s])})
    return rows


def diagnostic1() -> dict:
    # ---- baseline reproduces the stored scorecard
    sc = pd.read_parquet(OUT / "scorecard.parquet").set_index("candidate")
    s_pre = SC.score(pred, "hybrid_pre_macro", "p10_pre_macro", "p90_pre_macro", name="pre")
    s_adj = SC.score(pred, "hybrid", "p10", "p90", name="adj")
    keys = ["row_wape", "bias", "wape_month_total", "coverage_80"]
    chk = {}
    for nm, s, cand in [("baseline_pre_macro", s_pre, "sprint 3 final before macro level adjustment"),
                        ("macro_adjusted_stored", s_adj, "sprint 3 final (ensemble)")]:
        chk[nm] = {"recomputed": {k: float(s[k]) for k in keys}, "stored_scorecard": {k: float(sc.loc[cand, k]) for k in keys},
                   "reproduced_to_4dp": bool(all(round(float(s[k]), 4) == round(float(sc.loc[cand, k]), 4) for k in keys))}
    # ---- multipliers
    ones = np.ones(len(bt))
    m_mac, mac_coefs = macro_multipliers()
    m_ctl, ctl_info = control_multipliers()
    stored_mm = bt["macro_multiplier"].to_numpy()
    chk["macro_multiplier_vs_stored_max_abs_diff"] = float(np.abs(m_mac - stored_mm).max())
    chk["first_origin_multiplier_is_1"] = {"macro": bool(np.allclose(m_mac[(bt.origin == ORIGINS[0]).to_numpy()], 1.0)),
                                           "control": bool(np.allclose(m_ctl[(bt.origin == ORIGINS[0]).to_numpy()], 1.0))}

    # ---- scores
    rows = []
    rows += table("baseline", ones, bt.p10.to_numpy(), bt.p90.to_numpy(), "stored p10/p90")
    rows += table("baseline", ones, *loo_interval(ones), "loo recalibration (nested)")
    for nm, m in [("macro", m_mac), ("control", m_ctl)]:
        rows += table(nm, m, bt.p10.to_numpy() * m, bt.p90.to_numpy() * m, "scaled (stored p10/p90 x multiplier)")
        rows += table(nm, m, *loo_interval(m), "loo recalibration (nested)")
    res = pd.DataFrame(rows)
    # stored macro p10/p90 (as shipped in backtest_predictions) for the reference
    sub = pd.DataFrame(table("macro", m_mac, bt.p10.to_numpy() * 0 + pred[pred.clean].p10.to_numpy(),
                             pred[pred.clean].p90.to_numpy(), "stored shipped p10/p90 (all-origin recalibration)"))
    res = pd.concat([res, sub], ignore_index=True)
    # deltas against the baseline (point metrics are interval-independent)
    base = res[(res.variant == "baseline") & (res.interval_method == "stored p10/p90")].set_index("subset")
    res["d_row_wape_vs_baseline"] = res.row_wape - res.subset.map(base.row_wape)
    res["d_month_wape_vs_baseline"] = res.wape_month_total - res.subset.map(base.wape_month_total)
    res.to_parquet(EXPOUT / "control_scores.parquet", index=False)

    # ---- decision rule 1 on the confirmation origins
    def g(variant, subset, method):
        return res[(res.variant == variant) & (res.subset == subset) & (res.interval_method == method)].iloc[0]
    loo = "loo recalibration (nested)"
    mac_c, ctl_c, base_c = g("macro", "confirmation", loo), g("control", "confirmation", loo), g("baseline", "confirmation", "stored p10/p90")
    gain = float(ctl_c.row_wape - mac_c.row_wape)
    mgain = float(ctl_c.wape_month_total - mac_c.wape_month_total)
    rule1 = {
        "row_wape_beats_control_by_ge_0.002": {"macro": float(mac_c.row_wape), "control": float(ctl_c.row_wape), "baseline": float(base_c.row_wape),
                                               "gain_vs_control": gain, "pass": bool(gain >= RULE1_ROW_GAIN)},
        "month_total_wape_beats_control": {"macro": float(mac_c.wape_month_total), "control": float(ctl_c.wape_month_total),
                                           "baseline": float(base_c.wape_month_total), "gain_vs_control": mgain, "pass": bool(mgain > 0)},
    }
    rule1["macro_supported"] = bool(rule1["row_wape_beats_control_by_ge_0.002"]["pass"] and rule1["month_total_wape_beats_control"]["pass"])
    # per-origin gain vs control (context)
    rule1["per_origin_gain_vs_control"] = [
        {"origin": o, "role": "selection" if o in SEL else "confirmation",
         "d_row_wape": float(g("control", o, loo).row_wape - g("macro", o, loo).row_wape),
         "d_month_wape": float(g("control", o, loo).wape_month_total - g("macro", o, loo).wape_month_total)} for o in ORIGINS]
    rule1["control_gain_over_baseline_as_share_of_macro_gain_confirmation_(negative = control is worse than baseline)"] = {
        "row_wape": float((base_c.row_wape - ctl_c.row_wape) / (base_c.row_wape - mac_c.row_wape)) if base_c.row_wape != mac_c.row_wape else None,
        "month_wape": float((base_c.wape_month_total - ctl_c.wape_month_total) / (base_c.wape_month_total - mac_c.wape_month_total))}

    ctl_betas = {o: {"company_level": v["company_level"], "company_pairs": v["company_pairs"],
                     "family_level_blended": {f: x["level"] for f, x in v["family"].items()}} for o, v in ctl_info.items()}
    return {"checks": chk, "rule1": rule1, "control_levels": ctl_betas,
            "max_abs_log_multiplier": {"macro": float(np.abs(np.log(m_mac)).max()), "control": float(np.abs(np.log(m_ctl)).max())},
            "table_for_report": res[res.interval_method.isin(["stored p10/p90", loo, "scaled (stored p10/p90 x multiplier)"])]
            .round(5).to_dict(orient="records")}


# =============================================================================== DIAGNOSTIC 2
def known_events() -> pd.DataFrame:
    e = pd.read_parquet(ROOT / "data" / "clean" / "events_clean.parquet")
    keep = ["Disruption", "Supply Constraint", "Market Entry", "System", "Logistics", "Customer Event"]
    e = e[e.Event_Type.isin(keep)].copy()
    e["s"] = e.Start_Month.map(mi)
    e["e"] = e.End_Month.map(lambda v: mi(v) if isinstance(v, str) else mi("2030-12"))   # open-ended events run on
    return e


def tag(m: int, ev: pd.DataFrame) -> tuple[str, str, bool]:
    """(events active in month m, events active in the base month m-12, covid flag)."""
    def act(i):
        x = ev[(ev.s <= i) & (ev.e >= i)]
        return "; ".join(f"{r.Event_ID} {r.Event_Type}: {r.Scope_Value}" for r in x.itertuples())
    cur, base = act(m), act(m - 12)
    covid = any("COVID" in str(r.Description) and (r.s <= i <= r.e) for r in ev.itertuples() for i in (m, m - 12))
    return cur, base, covid


def pctiles(s: pd.Series) -> dict:
    return {"n": int(s.notna().sum()), "median": float(s.median()), "p90": float(s.quantile(.9)), "p95": float(s.quantile(.95)),
            "p99": float(s.quantile(.99)), "p01": float(s.quantile(.01)), "p05": float(s.quantile(.05)), "p10": float(s.quantile(.10)),
            "mean": float(s.mean()), "std": float(s.std())}


def diagnostic2() -> dict:
    p = pd.read_parquet(ROOT / "data" / "clean" / "demand_panel.parquet")
    mac = pd.read_parquet(ROOT / "data" / "clean" / "macro_clean.parquet")
    ind = dict(zip(mac.Date.map(mi), mac["Industrial_Util_Rate_Pct"].astype(float)))
    ev = known_events()
    series = {"shipped (Units_Sold)": p.groupby("Date").Units_Sold.sum(), "reconstructed demand (demand)": p.groupby("Date").demand.sum()}
    rows = []
    for name, tot in series.items():
        tot = tot.sort_index()
        for d in tot.index:
            i = mi(d)
            prev = tot.get(midx(i - 12))
            yoy = float(tot[d] / prev - 1) if prev is not None and prev > 0 else np.nan
            cur, base, covid = tag(i, ev)
            x_log = (np.log(ind[i - 2]) - np.log(ind[i - 14])) if (i - 14) in ind else np.nan
            x_pp = (ind[i - 2] - ind[i - 14]) if (i - 14) in ind else np.nan
            rows.append({"series": name, "Date": d, "total": float(tot[d]), "total_m12": float(prev) if prev is not None else np.nan, "yoy": yoy,
                         "gt_p25": bool(yoy > .25) if yoy == yoy else False, "lt_m25": bool(yoy < -.25) if yoy == yoy else False,
                         "covid_window": covid, "events_in_month": cur, "events_in_base_month": base,
                         "util_log_chg_12m_lag2": float(x_log), "util_pp_chg_12m_lag2": float(x_pp),
                         "util_level_lag2": float(ind.get(i - 2, np.nan))})
    h = pd.DataFrame(rows)
    h["flagged"] = h.gt_p25 | h.lt_m25
    h.to_parquet(EXPOUT / "history_yoy.parquet", index=False)

    out = {"series": {}, "correlation_yoy_vs_util_change_lag2": {}, "flagged_months": {}}
    for name in series:
        s = h[(h.series == name) & h.yoy.notna()]
        mx, mn = s.loc[s.yoy.idxmax()], s.loc[s.yoy.idxmin()]
        out["series"][name] = {
            "months_with_yoy": int(len(s)), "first_yoy_month": s.Date.min(), "last_yoy_month": s.Date.max(),
            "n_gt_plus25": int(s.gt_p25.sum()), "n_lt_minus25": int(s.lt_m25.sum()),
            "months_gt_plus25": s[s.gt_p25].Date.tolist(), "months_lt_minus25": s[s.lt_m25].Date.tolist(),
            "max_yoy": {"month": mx.Date, "yoy": float(mx.yoy)}, "min_yoy": {"month": mn.Date, "yoy": float(mn.yoy)},
            "distribution": pctiles(s.yoy), "distribution_abs": pctiles(s.yoy.abs()),
            "max_yoy_outside_covid_window": float(s[~s.covid_window].yoy.max()), "max_yoy_outside_covid_month": s[~s.covid_window].loc[s[~s.covid_window].yoy.idxmax()].Date,
            "min_yoy_outside_covid_window": float(s[~s.covid_window].yoy.min()),
            "n_gt_plus25_outside_covid_window": int((s.gt_p25 & ~s.covid_window).sum()),
            "n_lt_minus25_outside_covid_window": int((s.lt_m25 & ~s.covid_window).sum()),
            "context_since_2023_01_(post shortage, post COVID base effects; not used to set any threshold)": {
                "n": int((s.Date >= "2023-01").sum()), "max_yoy": float(s[s.Date >= "2023-01"].yoy.max()),
                "max_month": s[s.Date >= "2023-01"].loc[s[s.Date >= "2023-01"].yoy.idxmax()].Date,
                "min_yoy": float(s[s.Date >= "2023-01"].yoy.min()), "min_month": s[s.Date >= "2023-01"].loc[s[s.Date >= "2023-01"].yoy.idxmin()].Date,
                "p99": float(s[s.Date >= "2023-01"].yoy.quantile(.99)), "n_gt_plus25": int((s[s.Date >= "2023-01"].yoy > .25).sum())}}
        c = s.dropna(subset=["util_log_chg_12m_lag2"])
        out["correlation_yoy_vs_util_change_lag2"][name] = {
            "n_months": int(len(c)), "pearson_yoy_vs_log_change": float(c.yoy.corr(c.util_log_chg_12m_lag2)),
            "spearman_yoy_vs_log_change": float(c.yoy.corr(c.util_log_chg_12m_lag2, method="spearman")),
            "pearson_excl_covid_window_(context_only)": float(c[~c.covid_window].yoy.corr(c[~c.covid_window].util_log_chg_12m_lag2)),
            "n_excl_covid": int((~c.covid_window).sum()),
            "pearson_abs_yoy_vs_abs_change": float(c.yoy.abs().corr(c.util_log_chg_12m_lag2.abs())),
            "flagged_months_mean_abs_util_log_chg": float(c[c.flagged].util_log_chg_12m_lag2.abs().mean()) if c.flagged.any() else None,
            "other_months_mean_abs_util_log_chg": float(c[~c.flagged].util_log_chg_12m_lag2.abs().mean()),
            "util_log_chg_distribution_abs_p95_all_months": float(c.util_log_chg_12m_lag2.abs().quantile(.95))}
        f = s[s.flagged][["Date", "yoy", "util_log_chg_12m_lag2", "util_pp_chg_12m_lag2", "covid_window", "events_in_month", "events_in_base_month"]]
        out["flagged_months"][name] = f.round(5).to_dict(orient="records")
    out["util_log_chg_12m_lag2_range_over_history"] = {
        "min": float(h.util_log_chg_12m_lag2.min()), "max": float(h.util_log_chg_12m_lag2.max())}

    # ---------------- forecast months, exactly as sanity.py:59-69 computes them
    hist = p[p.demand.notna()]
    hm = hist.groupby("Date").demand.sum()

    def sanity_ratio(fc: pd.DataFrame) -> pd.DataFrame:
        mt = fc.groupby("Date").point_forecast.sum()
        r = []
        for d, v in mt.items():
            y, m = int(d[:4]), d[5:]
            refd = f"{y - 1}-{m}" if f"{y - 1}-{m}" in hm.index else f"{y - 2}-{m}"
            r.append({"Date": d, "forecast": float(v), "ref_month": refd, "ref": float(hm.get(refd)), "ratio": float(v / hm.get(refd))})
        return pd.DataFrame(r).set_index("Date")

    post = pd.read_parquet(OUT / "forecast_full.parquet")
    r_post = sanity_ratio(post)
    blob = subprocess.run(["git", "show", f"{PRE_FORECAST_COMMIT}:outputs/forecast_full.parquet"], capture_output=True, check=True, cwd=ROOT).stdout
    pre = pd.read_parquet(io.BytesIO(blob))
    r_pre = sanity_ratio(pre)
    mult = pd.read_parquet(OUT / "macro_level_multipliers.parquet")
    # derived pre-macro: stored forecast divided by the stored multiplier per family and month (p50 float and point_forecast)
    pm = post.merge(mult[["Family_Code", "Date", "multiplier"]], on=["Family_Code", "Date"], how="left")
    pm["point_forecast"] = pm.point_forecast / pm.multiplier.fillna(1.0)
    r_der = sanity_ratio(pm)
    pre_f = pre.groupby(["Family_Code", "Date"]).point_forecast.sum().rename("pre").reset_index().merge(mult[["Family_Code", "Date", "multiplier", "x"]], on=["Family_Code", "Date"])
    agg = pre_f.assign(w=pre_f.pre * pre_f.multiplier).groupby("Date").agg(pre=("pre", "sum"), w=("w", "sum"), x=("x", "mean"))
    agg["company_multiplier_pre_weights"] = agg.w / agg.pre
    pf = post.merge(mult[["Family_Code", "Date", "multiplier"]], on=["Family_Code", "Date"])
    agg["company_multiplier_post_weights"] = pf.assign(a=pf.point_forecast, b=pf.point_forecast / pf.multiplier).groupby("Date").apply(lambda g: g.a.sum() / g.b.sum())
    fc_rows = []
    hist_series_used = "reconstructed demand (demand)"
    for d in FORECAST_MONTHS:
        fc_rows.append({"Date": d, "ref_month": r_post.loc[d, "ref_month"], "ref_actual_demand": r_post.loc[d, "ref"],
                        "forecast_pre_macro": r_pre.loc[d, "forecast"], "yoy_pre_macro": r_pre.loc[d, "ratio"] - 1,
                        "yoy_pre_macro_derived_from_stored_multiplier": r_der.loc[d, "ratio"] - 1,
                        "forecast_post_macro": r_post.loc[d, "forecast"], "yoy_post_macro": r_post.loc[d, "ratio"] - 1,
                        "sanity_ratio_post": r_post.loc[d, "ratio"],
                        "company_multiplier_family_weighted": float(agg.loc[d, "company_multiplier_pre_weights"]),
                        "company_multiplier_from_totals": float(r_post.loc[d, "forecast"] / r_pre.loc[d, "forecast"]),
                        "util_feature_x_mean": float(agg.loc[d, "x"])})
    fc = pd.DataFrame(fc_rows)

    # ---------------- decision rule 2
    rec = out["series"]["reconstructed demand (demand)"]
    shp = out["series"]["shipped (Units_Sold)"]
    cand_rec, cand_shp = rec["max_yoy"]["yoy"], shp["max_yoy"]["yoy"]
    cand = cand_rec  # series used by sanity.py
    fmax = float(fc.yoy_post_macro.max())
    exceeded = {"reconstructed": rec["n_gt_plus25"] > 0, "shipped": shp["n_gt_plus25"] > 0}
    within = {m: bool(r <= cand) for m, r in zip(fc.Date, fc.yoy_post_macro)}
    out["forecast_months"] = fc.round(5).to_dict(orient="records")
    out["forecast_sanity_range_post_macro_all_19_months"] = {"min": float(r_post.ratio.min()), "max": float(r_post.ratio.max()),
                                                             "max_month": r_post.ratio.idxmax()}
    out["forecast_sanity_range_pre_macro_all_19_months"] = {"min": float(r_pre.ratio.min()), "max": float(r_pre.ratio.max()),
                                                            "max_month": r_pre.ratio.idxmax()}
    out["rule2"] = {
        "history_exceeded_plus25": exceeded,
        "series_sanity_uses": "reconstructed unconstrained demand (`demand`, rows with demand notna), same as src/celeris/sanity.py",
        "months_exceeding_plus25": {"reconstructed": rec["months_gt_plus25"], "shipped": shp["months_gt_plus25"]},
        "history_derived_candidate_threshold_max_yoy": {"reconstructed": cand_rec, "reconstructed_month": rec["max_yoy"]["month"],
                                                        "shipped": cand_shp, "shipped_month": shp["max_yoy"]["month"]},
        "candidate_if_history_exceeded": cand if exceeded["reconstructed"] else None,
        "forecast_max_yoy_post_macro": fmax, "forecast_max_month": fc.loc[fc.yoy_post_macro.idxmax(), "Date"],
        "every_forecast_month_within_candidate": bool(all(within.values())), "within_by_month": within,
        "rule_outcome": ("sanity rule +-25% stays; adjustment does not ship (history never exceeded +25%)"
                         if not exceeded["reconstructed"] else
                         "history exceeded +25%: a history-derived threshold is admissible (see candidate); whether the forecast fits is in every_forecast_month_within_candidate"),
        "note": "No threshold was chosen to make 2027-03 pass; the candidate is the historical maximum of the series the sanity check uses."}
    return out


def main():
    EXPOUT.mkdir(parents=True, exist_ok=True)
    d1 = diagnostic1()
    d2 = diagnostic2()
    # ensure the sanity ratio of the shipped macro forecast is what the stored json says
    stored = json.load(open(OUT / "forecast_sanity.json"))
    msv = [c for c in stored["checks"] if c["check"].startswith("monthly totals vs same month")][0]["value"]
    d2["stored_forecast_sanity_check_monthly_ratio"] = msv
    d2["reproduces_stored_sanity_range"] = bool(abs(msv["max"] - d2["forecast_sanity_range_post_macro_all_19_months"]["max"]) < 1e-9)
    summary = {"diagnostic1_bias_only_control": d1, "diagnostic2_history_yoy": d2,
               "conventions": {"origins": {"selection": SEL, "confirmation": CONF}, "estimator": "least squares on log ratios; macro: through the origin on x; control: intercept only (mean log error)",
                               "interval_primary": "nested leave-one-origin-out recalibration with repo functions", "scaled": "stored p10/p90 x multiplier"}}
    (EXPOUT / "diagnostics.json").write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps({"checks": d1["checks"], "rule1": d1["rule1"], "rule2": d2["rule2"]}, indent=1, default=float))


if __name__ == "__main__":
    main()
