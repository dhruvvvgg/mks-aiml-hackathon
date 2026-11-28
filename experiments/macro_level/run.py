"""Macro-indicator level adjustment of the final P50: leak-free rolling-origin experiment.

Run:  PYTHONPATH=src python3 experiments/macro_level/run.py
Writes only outputs/experiments/macro_level/{results.parquet, summary.json}. The pipeline is not touched.

PRE-REGISTERED DESIGN (fixed before any number was looked at)
  origins            2023-04 2023-10 2024-04 | 2024-10 2025-03  (selection | confirmation), H = 19, clean rows
  final model        backtest_predictions columns hybrid (P50), p10, p90 (scorecard 'sprint 3 final (ensemble)')
                     [after integration these are the *_pre_macro columns and the scorecard row
                      'sprint 3 final before macro level adjustment'; see pre_macro_frame]
  target             r(o,t) = log( sum_clean y / sum_clean hybrid ), company total, origin o, target month t
  features x(o,t)    per indicator I, lag L in 0..3, form in {level, mom, yoy}; F = log(I) (I/100 for
                     Auto_Production_YoY_Pct, which can be negative)
                       level: F[t-L] - F[o]      mom: F[t-L] - F[t-L-1]      yoy: F[t-L] - F[t-L-12]
  model              r = beta * x  (no intercept, OLS through the origin), multiplier exp(shrink * beta * x)
                     on every row's P50 for that (o,t); shrink in {1.0, 0.5}
  leak-free fit      at origin o_k beta is fitted on the final model's own errors r(o_j,t) from EARLIER
                     backtest origins j<k only, with target month t <= o_k (expanding window; x for a
                     training pair is built relative to its own origin o_j). The first origin has no prior
                     errors -> beta = 0 -> adjustment 0 (identical to baseline). Same scheme everywhere.
  macro values       data/clean/macro_clean.parquet = macro_indicators.csv after the repo's documented
                     M09/M10/M11 repairs and single-blank interpolation (no outside data). Backtest target
                     months use these values as given (realised values up to 2026-10; the csv path from
                     2026-11 is the 'future path' of the final forecast).
  selection rule     only selection origins: a candidate is eligible if BOTH row WAPE and company-total
                     monthly WAPE beat baseline on the pooled selection origins; the eligible candidate with
                     the lowest selection row WAPE is chosen. Nothing on confirmation origins is used.
  step 3 (only if step 2 has an eligible candidate): per-cycle-group and per-family variants with the
                     indicator/lag/form/shrink fixed from step 2, blend weight w in {0.5, 1.0} between the
                     group beta and the company beta. Per-SKU only if a group variant is eligible and beats
                     the company version on both selection metrics (w = 0.25).
  intervals          for the single chosen variant: leave-one-origin-out recalibration with the repo's
                     functions (cycle-group spread multipliers + top-decile multipliers), refitted on the
                     adjusted P50 / q10 / q90 of the other origins. Grid variants report 'scaled' coverage
                     (stored p10/p90 times the same multiplier).
  gate (confirmation) row WAPE better by >= 0.003, month-total WAPE better, |bias| <= 1%, coverage in [78%,85%]
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)

from celeris import hybrid  # noqa: E402
from celeris import metrics as M  # noqa: E402
from celeris import scorecard as SC  # noqa: E402

OUT = ROOT / "outputs"
EXPOUT = OUT / "experiments" / "macro_level"
ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
SEL = ORIGINS[:3]
CONF = ORIGINS[3:]
LAGS = [0, 1, 2, 3]
FORMS = ["level", "mom", "yoy"]
SHRINK = [1.0, 0.5]
GROUP_W = [0.5, 1.0]
SKU_W = 0.25
IND = ["ISM_Manufacturing_PMI", "Auto_Production_YoY_Pct", "Vehicle_Inventory_Days", "Raw_Material_Cost_Index",
       "New_Vehicle_Orders_Index", "Industrial_Util_Rate_Pct", "Fuel_Price_Index", "EV_Adoption_Index"]
STORED = {"row_wape": 0.275766, "bias": -0.0023, "wape_month_total": 0.0543, "coverage_80": 0.8179}
GATE = {"row_wape_gain": 0.003, "bias_abs": 0.01, "cov_lo": 0.78, "cov_hi": 0.85}


def mi(d: str) -> int:
    return int(d[:4]) * 12 + int(d[5:7]) - 1


# ----------------------------------------------------------------------------- data
PRE = {"hybrid": "hybrid_pre_macro", "q10": "q10_pre_macro", "q90": "q90_pre_macro", "p10": "p10_pre_macro", "p90": "p90_pre_macro"}


def pre_macro_frame(pred: pd.DataFrame) -> pd.DataFrame:
    """The experiment baseline is the PRE-macro final model. Once the macro adjustment is integrated, the
    backtest's hybrid / q10 / q90 / p10 / p90 are already macro-adjusted, so building panels from them would
    fit a second macro adjustment on top of the first. Use the *_pre_macro columns when they exist."""
    b = pred.copy()
    if "hybrid_pre_macro" in b:
        for k, v in PRE.items():
            b[k] = b[v]
    return b


pred = pre_macro_frame(pd.read_parquet(OUT / "backtest_predictions.parquet"))
bt = pred[pred.clean].reset_index(drop=True)
mac = pd.read_parquet(ROOT / "data" / "clean" / "macro_clean.parquet")
raw = pd.read_csv(ROOT / "data" / "raw" / "macro_indicators.csv")
MAC = {c: dict(zip(mac.Date.map(mi), mac[c].astype(float))) for c in IND}


def F(ind: str, m: int) -> float:
    v = MAC[ind][m]
    return v / 100.0 if ind == "Auto_Production_YoY_Pct" else float(np.log(v))


def feat(ind, form, lag, o, t) -> float:
    a = mi(t) - lag
    if form == "level":
        return F(ind, a) - F(ind, mi(o))
    if form == "mom":
        return F(ind, a) - F(ind, a - 1)
    return F(ind, a) - F(ind, a - 12)


# ----------------------------------------------------------------------------- metrics
def baseline_check() -> dict:
    s = SC.score(pred, "hybrid", "p10", "p90", name="final")
    card = pd.read_parquet(OUT / "scorecard.parquet").set_index("candidate")
    pre = "sprint 3 final before macro level adjustment"
    sc = card.loc[pre if pre in card.index else "sprint 3 final (ensemble)"]
    mine = {k: float(s[k]) for k in ["row_wape", "bias", "wape_month_total", "coverage_80"]}
    st = {k: float(sc[k]) for k in mine}
    ok = all(round(mine[k], 4) == round(st[k], 4) for k in mine)
    return {"recomputed": mine, "stored_scorecard": st, "quoted": STORED, "reproduced_to_4dp": bool(ok)}


def metrics(df: pd.DataFrame, p50, lo, hi) -> dict:
    d = df.assign(_f=p50, _lo=lo, _hi=hi)
    g = d.groupby(["origin", "Date"])[["y", "_f"]].sum()
    return {"row_wape": M.wape(d.y, d._f), "bias": M.bias(d.y, d._f), "wape_month_total": M.wape(g.y, g._f),
            "coverage": float(((d.y >= d._lo) & (d.y <= d._hi)).mean())}


class Fast:
    """Vectorised row WAPE / bias / month-total WAPE per subset for many multiplier vectors."""

    def __init__(self, df):
        self.y = df.y.to_numpy(float)
        self.p = df.hybrid.to_numpy(float)
        self.lo = df.p10.to_numpy(float)
        self.hi = df.p90.to_numpy(float)
        key = df.origin + "|" + df.Date
        self.gid, self.gnames = pd.factorize(key)
        self.gorig = np.array([k.split("|")[0] for k in self.gnames])
        self.gy = np.bincount(self.gid, self.y)
        self.o = df.origin.to_numpy()
        self.subsets = {"selection": SEL, "confirmation": CONF, "all": ORIGINS, **{o: [o] for o in ORIGINS}}
        self.rmask = {k: np.isin(self.o, v) for k, v in self.subsets.items()}
        self.gmask = {k: np.isin(self.gorig, v) for k, v in self.subsets.items()}

    def run(self, m: np.ndarray) -> dict:
        p = self.p * m
        gp = np.bincount(self.gid, p)
        ins = (self.y >= self.lo * m) & (self.y <= self.hi * m)
        out = {}
        for k in self.subsets:
            r, g = self.rmask[k], self.gmask[k]
            yy = self.y[r].sum()
            out[k] = {"row_wape": float(np.abs(self.y[r] - p[r]).sum() / yy), "bias": float((p[r].sum() - yy) / yy),
                      "wape_month_total": float(np.abs(self.gy[g] - gp[g]).sum() / self.gy[g].sum()),
                      "coverage": float(ins[r].mean())}
        return out


# ----------------------------------------------------------------------------- residual panels
bt["grp"] = hybrid.cycle_group(bt.cyc_k)
bt["tgt"] = bt.Date.map(mi)


def panel(keys: list[str]) -> pd.DataFrame:
    g = bt.groupby(["origin", "Date"] + keys)[["y", "hybrid"]].sum().reset_index()
    g = g[(g.y > 0) & (g.hybrid > 0)].copy()
    g["r"] = np.log(g.y / g.hybrid)
    g["o_i"] = g.origin.map({o: i for i, o in enumerate(ORIGINS)})
    g["t_i"] = g.Date.map(mi)
    g["n_i"] = g.origin.map(mi)
    return g


P_CO = panel([])
P_GRP = panel(["grp"])
P_FAM = panel(["Family_Code"])
P_SKU = panel(["sid"])


def xcol(P, ind, form, lag):
    return np.array([feat(ind, form, lag, o, t) for o, t in zip(P.origin, P.Date)])


def beta_at(P, x, k, mask=None):
    """OLS-through-origin beta for origin index k: pairs from earlier origins, target month <= o_k."""
    m = (P.o_i.to_numpy() < k) & (P.t_i.to_numpy() <= mi(ORIGINS[k]))
    if mask is not None:
        m &= mask
    if m.sum() == 0:
        return 0.0, 0
    xx, rr = x[m], P.r.to_numpy()[m]
    den = float((xx ** 2).sum())
    return (float((xx * rr).sum() / den) if den > 0 else 0.0), int(m.sum())


def company_mult(ind, form, lag, shrink) -> tuple[np.ndarray, dict]:
    x = xcol(P_CO, ind, form, lag)
    betas, ns = {}, {}
    m = np.ones(len(bt))
    for k, o in enumerate(ORIGINS):
        b, n = beta_at(P_CO, x, k)
        betas[o], ns[o] = b, n
        sel = (bt.origin == o).to_numpy()
        xr = np.array([feat(ind, form, lag, o, t) for t in bt.Date[sel]])
        m[sel] = np.exp(shrink * b * xr)
    return m, {"beta": betas, "n_pairs": ns}


def keyed_mult(P, keys, ind, form, lag, shrink, w, base_betas) -> tuple[np.ndarray, dict]:
    """Per-key beta blended with the company beta: beta_key = w * beta_key_ols + (1-w) * beta_company."""
    x = xcol(P, ind, form, lag)
    m = np.ones(len(bt))
    info = {}
    for k, o in enumerate(ORIGINS):
        sel_o = (bt.origin == o).to_numpy()
        xr_month = {t: feat(ind, form, lag, o, t) for t in bt.Date[sel_o].unique()}
        keyvals = bt.loc[sel_o, keys[0]].to_numpy() if keys else None
        bk = {}
        for kv in pd.unique(keyvals):
            msk = (P[keys[0]] == kv).to_numpy()
            b, n = beta_at(P, x, k, msk)
            bk[kv] = w * b + (1 - w) * base_betas[o] if n > 0 else base_betas[o]
        bser = pd.Series(bk)
        bb = bser.reindex(keyvals).to_numpy()
        xr = bt.loc[sel_o, "Date"].map(xr_month).to_numpy()
        m[sel_o] = np.exp(shrink * bb * xr)
        info[o] = {"mean_abs_beta": float(np.abs(bser).mean())}
    return m, info


# ----------------------------------------------------------------------------- interval recalibration
def recal(train: pd.DataFrame, test: pd.DataFrame, mt, me):
    """Repo calibration (cycle-group multipliers, then top-decile multipliers) fitted on `train`
    (adjusted by its multiplier mt) and applied to `test` (multiplier me)."""
    p_tr, q10_tr, q90_tr = train.hybrid.to_numpy() * mt, train.q10.to_numpy() * mt, train.q90.to_numpy() * mt
    c = hybrid.fit_calibration_groups(train.y, p_tr, q10_tr, q90_tr, train.cyc_k)
    lo_tr, hi_tr = hybrid.apply_calibration_groups(p_tr, q10_tr, q90_tr, train.cyc_k, c)
    top = hybrid.fit_top_decile(train.y, p_tr, lo_tr, hi_tr)
    p_te, q10_te, q90_te = test.hybrid.to_numpy() * me, test.q10.to_numpy() * me, test.q90.to_numpy() * me
    lo, hi = hybrid.apply_calibration_groups(p_te, q10_te, q90_te, test.cyc_k, c)
    return hybrid.apply_top_decile(p_te, lo, hi, top)


def interval_variants(mult: np.ndarray) -> dict:
    """Coverage-bearing metric tables per subset for: scaled, LOO-recalibrated, and recalibrated-on-selection-only."""
    n = len(bt)
    loo_lo, loo_hi = np.zeros(n), np.zeros(n)
    for o in ORIGINS:
        te = (bt.origin == o).to_numpy()
        lo, hi = recal(bt[~te], bt[te], mult[~te], mult[te])
        loo_lo[te], loo_hi[te] = lo, hi
    sel_lo, sel_hi = bt.p10.to_numpy() * mult, bt.p90.to_numpy() * mult  # filled for confirmation below
    trs = bt.origin.isin(SEL).to_numpy()
    tec = ~trs
    lo, hi = recal(bt[trs], bt[tec], mult[trs], mult[tec])
    sel_lo = sel_lo.copy()
    sel_hi = sel_hi.copy()
    sel_lo[tec], sel_hi[tec] = lo, hi
    return {"loo": (loo_lo, loo_hi), "selfit": (sel_lo, sel_hi),
            "scaled": (bt.p10.to_numpy() * mult, bt.p90.to_numpy() * mult)}


def table_for(mult: np.ndarray, lo, hi, variant, coverage_method) -> list[dict]:
    rows = []
    p = bt.hybrid.to_numpy() * mult
    for name, origs in {"selection": SEL, "confirmation": CONF, "all": ORIGINS, **{o: [o] for o in ORIGINS}}.items():
        sub = bt.origin.isin(origs).to_numpy()
        r = metrics(bt[sub], p[sub], lo[sub], hi[sub])
        rows.append({"variant": variant, "subset": name, "coverage_method": coverage_method, **r})
    return rows


# ----------------------------------------------------------------------------- main
def compute():
    """Rerun the whole selection and gate; returns (summary, results frame) without writing anything."""
    base = baseline_check()
    print("baseline", base)
    if not base["reproduced_to_4dp"]:
        return {"baseline": base, "stopped": "baseline did not reproduce"}, None

    fast = Fast(bt)
    ones = np.ones(len(bt))
    b0 = fast.run(ones)

    # ---- step 2: company-total grid (selection decides)
    grid, mults = [], {}
    for ind, form, lag, sh in itertools.product(IND, FORMS, LAGS, SHRINK):
        m, info = company_mult(ind, form, lag, sh)
        name = f"co|{ind}|{form}|lag{lag}|s{sh}"
        res = fast.run(m)
        mults[name] = m
        grid.append({"variant": name, "level": "company", "indicator": ind, "form": form, "lag": lag, "shrink": sh,
                     "beta_by_origin": info["beta"], "max_abs_log_mult": float(np.abs(np.log(m)).max()), "res": res})
    n_company = len(grid)

    def sel_ok(r):
        return (r["selection"]["row_wape"] < b0["selection"]["row_wape"]
                and r["selection"]["wape_month_total"] < b0["selection"]["wape_month_total"])

    elig = [g for g in grid if sel_ok(g["res"])]
    print("company grid", n_company, "eligible", len(elig))
    chosen = min(elig, key=lambda g: g["res"]["selection"]["row_wape"]) if elig else None

    # ---- step 3: only if company version helps on selection
    step3 = []
    n_step3 = 0
    if chosen is not None:
        ind, form, lag, sh = chosen["indicator"], chosen["form"], chosen["lag"], chosen["shrink"]
        mco, info = company_mult(ind, form, lag, sh)
        for lvl, P, keys in [("group", P_GRP, ["grp"]), ("family", P_FAM, ["Family_Code"])]:
            for w in GROUP_W:
                m, inf = keyed_mult(P, keys, ind, form, lag, sh, w, info["beta"])
                name = f"{lvl}|{ind}|{form}|lag{lag}|s{sh}|w{w}"
                mults[name] = m
                step3.append({"variant": name, "level": lvl, "indicator": ind, "form": form, "lag": lag, "shrink": sh,
                              "w": w, "max_abs_log_mult": float(np.abs(np.log(m)).max()), "res": fast.run(m)})
        n_step3 = len(step3)
        helpers = [s for s in step3 if s["level"] == "group" and sel_ok(s["res"])
                   and s["res"]["selection"]["row_wape"] < chosen["res"]["selection"]["row_wape"]
                   and s["res"]["selection"]["wape_month_total"] < chosen["res"]["selection"]["wape_month_total"]]
        if helpers:  # per-SKU, strong shrinkage
            m, inf = keyed_mult(P_SKU, ["sid"], ind, form, lag, sh, SKU_W, info["beta"])
            name = f"sku|{ind}|{form}|lag{lag}|s{sh}|w{SKU_W}"
            mults[name] = m
            step3.append({"variant": name, "level": "sku", "indicator": ind, "form": form, "lag": lag, "shrink": sh,
                          "w": SKU_W, "max_abs_log_mult": float(np.abs(np.log(m)).max()), "res": fast.run(m)})
            n_step3 += 1

    # final pre-specified variant: the best eligible among company choice and step-3 variants that beat it on
    # both selection metrics; else the company choice.
    final = chosen
    if chosen is not None:
        better = [s for s in step3 if s["res"]["selection"]["row_wape"] < chosen["res"]["selection"]["row_wape"]
                  and s["res"]["selection"]["wape_month_total"] < chosen["res"]["selection"]["wape_month_total"]]
        if better:
            final = min(better, key=lambda s: s["res"]["selection"]["row_wape"])

    # ---- results table
    rows = []
    rows += table_for(ones, bt.p10.to_numpy(), bt.p90.to_numpy(), "baseline", "stored p10/p90 (in-sample calibration)")
    iv_base = interval_variants(ones)
    rows += table_for(ones, *iv_base["loo"], "baseline", "loo recalibration (nested)")
    rows += table_for(ones, *iv_base["selfit"], "baseline", "recalibrated on selection origins only (confirmation rows)")
    for g in grid + step3:
        m = mults[g["variant"]]
        rows += table_for(m, bt.p10.to_numpy() * m, bt.p90.to_numpy() * m, g["variant"], "scaled (stored p10/p90 x multiplier)")
    iv_final = None
    if final is not None:
        m = mults[final["variant"]]
        iv_final = interval_variants(m)
        rows += table_for(m, *iv_final["loo"], final["variant"], "loo recalibration (nested)")
        rows += table_for(m, *iv_final["selfit"], final["variant"], "recalibrated on selection origins only (confirmation rows)")
    res = pd.DataFrame(rows)
    res["chosen"] = res.variant.eq(final["variant"]) if final is not None else False
    res["is_baseline"] = res.variant.eq("baseline")
    bsub = res[(res.variant == "baseline") & (res.coverage_method.str.startswith("stored"))].set_index("subset")
    res["d_row_wape"] = res.row_wape - res.subset.map(bsub.row_wape)
    res["d_wape_month_total"] = res.wape_month_total - res.subset.map(bsub.wape_month_total)

    # ---- gate on confirmation, chosen variant (primary coverage: loo recalibration)
    summary = {
        "baseline": base,
        "scheme": {
            "target": "log(sum clean y / sum clean hybrid) per (origin, target month), company total",
            "fit": "OLS through origin on final-model errors of EARLIER origins, target months <= current origin (expanding); first origin adjustment 0",
            "apply": "exp(shrink*beta*x) on every row's P50 of that origin and month; x built from macro at t-lag (csv path for target months)",
            "macro_source": "data/clean/macro_clean.parquet = macro_indicators.csv + repo repairs M09/M10/M11 and single-blank interpolation; no outside data",
            "macro_future_assumption": "backtest target months use the realised csv values (<= 2026-10); the final forecast uses the csv path from 2026-11, which is a projection",
            "selection_rule": "eligible if selection row WAPE and month-total WAPE both beat baseline; lowest selection row WAPE chosen",
            "interval": "primary: nested leave-one-origin-out recalibration with repo functions (group multipliers + top decile) on adjusted P50/q10/q90; grid variants: scaled p10/p90",
        },
        "grid": {"company_variants": n_company, "step3_variants": n_step3, "total_evaluated_on_selection": n_company + n_step3,
                 "company_eligible": len(elig)},
        "baseline_selection": b0["selection"], "baseline_confirmation": b0["confirmation"],
        "macro_repairs": {"cells_differing_from_raw_csv": int(mac.repair_flags.ne("").sum()), "raw_blank_cells": int(raw.isna().sum().sum()),
                          "raw_rows": int(len(raw)), "clean_rows": int(len(mac))},
    }
    if final is None:
        summary["chosen"] = None
        summary["note"] = "no company-total candidate beat baseline on both selection metrics; steps 3-6 not run"
        summary["best_company_on_selection"] = min(grid, key=lambda g: g["res"]["selection"]["row_wape"])["variant"]
    else:
        keys = ["variant", "level", "indicator", "form", "lag", "shrink"] + (["w"] if "w" in final else [])
        summary["chosen"] = {**{k: final[k] for k in keys}, "company_choice": chosen["variant"],
                             "selection_metrics": final["res"]["selection"], "baseline_selection": b0["selection"],
                             "beta_by_origin_company_choice": chosen["beta_by_origin"], "max_abs_log_mult": final["max_abs_log_mult"]}
        cm = res[(res.variant == final["variant"]) & (res.subset == "confirmation") & res.coverage_method.str.startswith("loo")].iloc[0]
        bc = res[(res.variant == "baseline") & (res.subset == "confirmation") & res.coverage_method.str.startswith("loo")].iloc[0]
        bcs = res[(res.variant == "baseline") & (res.subset == "confirmation") & res.coverage_method.str.startswith("stored")].iloc[0]
        sf = res[(res.variant == final["variant"]) & (res.subset == "confirmation") & res.coverage_method.str.startswith("recalibrated")].iloc[0]
        sc_ = res[(res.variant == final["variant"]) & (res.subset == "confirmation") & res.coverage_method.str.startswith("scaled")].iloc[0]
        gain = float(bcs.row_wape - cm.row_wape)
        gate = {
            "row_wape_improves_ge_0.003": {"baseline": float(bcs.row_wape), "variant": float(cm.row_wape), "gain": gain, "pass": bool(gain >= GATE["row_wape_gain"])},
            "month_total_wape_improves": {"baseline": float(bcs.wape_month_total), "variant": float(cm.wape_month_total),
                                          "gain": float(bcs.wape_month_total - cm.wape_month_total), "pass": bool(cm.wape_month_total < bcs.wape_month_total)},
            "abs_bias_le_1pct": {"baseline": float(bcs.bias), "variant": float(cm.bias), "pass": bool(abs(cm.bias) <= GATE["bias_abs"])},
            "coverage_in_78_85": {"variant_loo_recal": float(cm.coverage), "variant_scaled": float(sc_.coverage), "variant_selection_fit": float(sf.coverage),
                                  "baseline_stored": float(bcs.coverage), "baseline_loo_recal": float(bc.coverage),
                                  "pass": bool(GATE["cov_lo"] <= cm.coverage <= GATE["cov_hi"])},
        }
        gate["overall_pass"] = bool(all(v["pass"] for v in gate.values()))
        summary["gate_confirmation"] = gate
        # per-origin deltas for the chosen variant
        po = []
        for o in ORIGINS:
            v = res[(res.variant == final["variant"]) & (res.subset == o) & res.coverage_method.str.startswith("loo")].iloc[0]
            b = res[(res.variant == "baseline") & (res.subset == o) & res.coverage_method.str.startswith("stored")].iloc[0]
            po.append({"origin": o, "role": "selection" if o in SEL else "confirmation",
                       "d_row_wape": float(v.row_wape - b.row_wape), "d_wape_month_total": float(v.wape_month_total - b.wape_month_total),
                       "bias_base": float(b.bias), "bias_var": float(v.bias), "cov_base_stored": float(b.coverage), "cov_var_loo": float(v.coverage)})
        summary["per_origin_deltas_chosen"] = po
    # ---- context only (nothing here feeds a choice): company-version gate, grid-wide confirmation pass count,
    # and what the chosen company-level setting would imply on the final forecast path
    if chosen is not None:
        mc = mults[chosen["variant"]]
        ivc = interval_variants(mc)
        pc = bt.hybrid.to_numpy() * mc
        cs = bt.origin.isin(CONF).to_numpy()
        mm = metrics(bt[cs], pc[cs], *[a[cs] for a in ivc["loo"]])
        bb = res[(res.variant == "baseline") & (res.subset == "confirmation") & res.coverage_method.str.startswith("stored")].iloc[0]
        summary["context_company_version_gate_confirmation"] = {
            "variant": chosen["variant"], "row_wape": mm["row_wape"], "gain": float(bb.row_wape - mm["row_wape"]),
            "wape_month_total": mm["wape_month_total"], "bias": mm["bias"], "coverage_loo_recal": mm["coverage"]}
        cg = pd.DataFrame([{"variant": g["variant"], "sel_ok": sel_ok(g["res"]),
                            "conf_pass_ex_coverage": bool(b0["confirmation"]["row_wape"] - g["res"]["confirmation"]["row_wape"] >= 0.003
                                                          and g["res"]["confirmation"]["wape_month_total"] < b0["confirmation"]["wape_month_total"]
                                                          and abs(g["res"]["confirmation"]["bias"]) <= 0.01)} for g in grid])
        summary["context_grid_confirmation_pass_ex_coverage"] = {
            "of_192": int(cg.conf_pass_ex_coverage.sum()), "of_selection_eligible": int((cg.conf_pass_ex_coverage & cg.sel_ok).sum()),
            "selection_eligible": int(cg.sel_ok.sum())}
        ind, form, lag, sh = chosen["indicator"], chosen["form"], chosen["lag"], chosen["shrink"]
        x = xcol(P_CO, ind, form, lag)  # beta on all five origins' errors, target month <= 2026-10 (final-forecast origin)
        mk = (P_CO.t_i.to_numpy() <= mi("2026-10"))
        bfin = float((x[mk] * P_CO.r.to_numpy()[mk]).sum() / (x[mk] ** 2).sum())
        months = [f"{2026 + (10 + i) // 12}-{(10 + i) % 12 + 1:02d}" for i in range(19)]
        mult_f = [float(np.exp(sh * bfin * feat(ind, form, lag, "2026-10", t))) for t in months]
        summary["context_final_forecast_implied_multiplier_company_version"] = {
            "beta_all_origins": bfin, "months": months, "multiplier": mult_f,
            "note": "indicative only: months whose macro value at t-lag is after 2026-10 use the csv projected path"}
    summary["selection_top10_company"] = [
        {"variant": g["variant"], **{f"sel_{k}": v for k, v in g["res"]["selection"].items()},
         **{f"conf_{k}": v for k, v in g["res"]["confirmation"].items()}}
        for g in sorted(grid, key=lambda g: g["res"]["selection"]["row_wape"])[:10]]
    return summary, res


def main():
    EXPOUT.mkdir(parents=True, exist_ok=True)
    summary, res = compute()
    (EXPOUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    if res is None:
        raise SystemExit("baseline did not reproduce; stopped")
    res.to_parquet(EXPOUT / "results.parquet", index=False)
    print(json.dumps({k: summary[k] for k in ["grid", "chosen", "gate_confirmation"] if k in summary}, indent=1, default=float))


if __name__ == "__main__":
    main()
