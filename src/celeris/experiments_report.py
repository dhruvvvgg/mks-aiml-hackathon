"""docs/generated/EXPERIMENTS.md from the experiment tables in outputs/experiments/.

Each table is written by one script in experiments/ (tidy long form: experiment, approach, variant,
origin, metric, value, source). This module only reads them: every number in the generated file is a
value from a table or a difference of two values. Run `python -m celeris.experiments_report` (or
experiments/run_all.py) after the experiments.
"""
from __future__ import annotations

import pandas as pd

from .paths import DOCS, OUT

EXP = OUT / "experiments"
ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]


# ------------------------------------------------------------------ helpers ---
def _w(x) -> str:
    return "" if x is None or x != x else f"{x:.4f}"


def _p(x) -> str:
    return "" if x is None or x != x else f"{x * 100:+.1f}%"


def _n(x) -> str:
    return "" if x is None or x != x else f"{x:,.0f}"


def _c(x) -> str:
    return "" if x is None or x != x else f"{x:.3f}"


def _b(x) -> str:
    return "" if x is None or x != x else ("yes" if x else "no")


FMT = {"w": _w, "p": _p, "n": _n, "c": _c, "b": _b}


def get(df, variant, metric, origin="all", approach=None):
    m = (df.variant == variant) & (df.metric == metric) & (df.origin == origin)
    if approach is not None:
        m &= df.approach == approach
    x = df.value[m]
    return float(x.iloc[0]) if len(x) else float("nan")


def md_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def metric_table(df, cols, variants=None, approach=None, first="variant") -> str:
    """cols: (header, metric, origin, fmt[, approach]). One row per variant."""
    d = df if approach is None else df[df.approach == approach]
    variants = variants or list(dict.fromkeys(d.variant))
    rows = []
    for v in variants:
        r = [v]
        for c in cols:
            ap = c[4] if len(c) > 4 else approach
            r.append(FMT[c[3]](get(df, v, c[1], c[2], ap)))
        rows.append(r)
    return md_table([first] + [c[0] for c in cols], rows)


def sources(df) -> str:
    s = df.groupby("source").variant.nunique()
    return "; ".join(f"{k}: {v} variants" for k, v in s.items())


def _best(df, approach, metric="row_wape", origin="all", variants=None):
    d = df[(df.approach == approach) & (df.metric == metric) & (df.origin == origin)]
    if variants is not None:
        d = d[d.variant.isin(variants)]
    r = d.loc[d.value.idxmin()]
    return r.variant, float(r.value)


# ------------------------------------------------------------------ sections ---
def sec_twopart(df) -> str:
    cols = [("row WAPE", "row_wape", "all", "w"), ("late WAPE", "row_wape", "late", "w"), ("bias", "bias", "all", "p"),
            ("month-total WAPE", "wape_month_total", "all", "w"), ("SKU 19m WAPE", "wape_sku_19m", "all", "w"),
            ("order balanced acc.", "order_balanced_acc", "all", "c"), ("coverage 80", "coverage_80", "all", "c")]
    vs = [v for v in dict.fromkeys(df.variant) if v != "training_seconds"]
    bv, bw = _best(df, "two-part model")
    h = get(df, "hybrid", "row_wape")
    med = [v for v in vs if v.startswith("med_") and v.endswith("_rs")]
    acc = max(get(df, v, "order_balanced_acc") for v in med)
    raw_ms = [get(df, v, "wape_month_total") for v in vs if v.startswith(("ev_", "med_")) and not v.endswith(("_rs", "_lc"))]
    rs_ms = [get(df, v, "wape_month_total") for v in med]
    cov = [get(df, v, "coverage_80") for v in vs if v.endswith("_rs") and v.startswith("ev_")]
    txt = f"""A classifier (LightGBM, binary) predicts whether the series orders in the month; a size model (gamma on
size / scale, or L1 on log size) predicts the order size. `ev` = probability x size, `med` = size when the
probability is at least 0.5, `_rs` = rescaled per origin x family to the cycle total, `_lc` = also zeroed after EOL / before launch.
Quantiles of `ev_*_rs` come from 200 simulated draws (Bernoulli x size x in-sample residual ratio).

{metric_table(df, cols, vs)}

Result: the best two-part variant is `{bv}` with row WAPE {_w(bw)} against {_w(h)} for the hybrid (difference {bw - h:+.4f});
none beats the hybrid on row WAPE. The classifier times orders better (balanced accuracy up to {_c(acc)} against {_c(get(df, 'hybrid', 'order_balanced_acc'))}),
which does not carry into volume accuracy. Without the per-family rescale month-total WAPE is {_w(min(raw_ms))}-{_w(max(raw_ms))}; with it {_w(min(rs_ms))}-{_w(max(rs_ms))}.
Simulated [P10, P90] coverage is {_c(min(cov))}-{_c(max(cov))} (target 0.80)."""
    return txt


def sec_gen_variants(df) -> str:
    cols = [("row WAPE", "row_wape", "all", "w"), ("late WAPE", "row_wape", "late", "w"), ("bias", "bias", "all", "p"),
            ("month-total WAPE", "wape_month_total", "all", "w"), ("SKU 19m WAPE", "wape_sku_19m", "all", "w"),
            ("order balanced acc.", "order_balanced_acc", "all", "c"), ("EV late bias", "ev_bias", "late", "p"),
            ("coverage 80", "coverage_80", "all", "c")] + [(f"WAPE {o}", "row_wape", o, "w") for o in ORIGINS]
    a, g = "chosen_seed7|avg_hybrid(mean_rs)", "chosen_seed7|mean_rs"
    better = sum(get(df, a, "row_wape", o) < get(df, "hybrid", "row_wape", o) for o in ORIGINS)
    return f"""The customer-level generative model (celeris.generative) simulates order slots, closure months, order size and
a damped powertrain trend, 300 draws per series. Variants: no trend, trend, 36-month level window (scratch interval
settings, seed 11) and the chosen production settings (seed 7); point forecast = median or mean of the draws;
`raw` or `rs` (rescaled per origin x family to the cycle total); `avg_hybrid` = 0.5 x generative + 0.5 x the sprint 2 LightGBM hybrid.
Lifecycle factor applied as in the pipeline.

{metric_table(df, cols)}

Result: the chosen generative model (mean, rescaled) has row WAPE {_w(get(df, g, 'row_wape'))} against {_w(get(df, 'hybrid', 'row_wape'))} for the hybrid;
the 50/50 average has {_w(get(df, a, 'row_wape'))} and is lower than the hybrid at {better} of 5 origins (the final ensemble row WAPE in the pipeline is {_w(get(df, 'final_ensemble', 'row_wape'))}).
The median variant has lower row WAPE ({_w(get(df, 'chosen_seed7|median_raw', 'row_wape'))}) but a bias of {_p(get(df, 'chosen_seed7|median_raw', 'bias'))}."""


def sec_gen_grid(df) -> str:
    cols = [("row WAPE, mean rs", "row_wape_mean_rs", "early", "w"), ("row WAPE, median raw", "row_wape_median_raw", "early", "w"),
            ("bias", "bias_mean_rs", "early", "p"), ("pinball P10", "pinball_p10", "early", "w"),
            ("pinball P90", "pinball_p90", "early", "w"), ("coverage 80", "coverage_80", "early", "c")]
    a = df[df.approach == "stage A"]
    b = df[(df.approach == "stage A") & (df.metric == "row_wape_mean_rs")]
    bv = b.loc[b.value.idxmin()]
    worst = b.loc[b.value.idxmax()]
    return f"""Eleven parameter combinations of the generative model scored on the three early origins only (2023-04, 2023-10, 2024-04, shown as `early`),
the way the production parameters were chosen. Stage A: trend damping {{0.25, 0.5}} x level window {{24, 36}} x closure rule (zero share and minimum expected slots).
Stage B: three interval widths (sig0 / sig1) at the stage A winner.

{metric_table(df, cols)}

Result: lowest stage A row WAPE is `{bv.variant}` ({_w(bv.value)}); highest `{worst.variant}` ({_w(worst.value)}). The closure rule changes row WAPE by at most
{_w(abs(get(df, 'damp0.5_W24_closure0.6/2', 'row_wape_mean_rs', 'early') - get(df, 'damp0.5_W24_closure0.5/3', 'row_wape_mean_rs', 'early')))}; the interval widths do not move the point forecast ({_w(min(get(df, v, 'row_wape_mean_rs', 'early') for v in df[df.approach == 'stage B'].variant.unique()))}-{_w(max(get(df, v, 'row_wape_mean_rs', 'early') for v in df[df.approach == 'stage B'].variant.unique()))})."""


def sec_tagg(df) -> str:
    cols = [("row WAPE", "row_wape", "all", "w"), ("late WAPE", "row_wape", "late", "w"), ("bias", "bias", "all", "p"),
            ("month-total WAPE", "wape_month_total", "all", "w"), ("SKU 19m WAPE", "wape_sku_19m", "all", "w"),
            ("order balanced acc.", "order_balanced_acc", "all", "c"), ("EV late bias", "ev_bias", "late", "p")]
    ad = [v for v in df[df.approach == "ADIDA"].variant.unique()]
    ad_raw = [v for v in ad if not v.endswith("_resc")]
    bv, bw = _best(df, "ADIDA", variants=ad_raw)
    mask = [get(df, v, "row_wape") for v in ad_raw if "_mask_" in v and "rfsi" not in v]
    si = [get(df, v, "row_wape") for v in ad_raw if "_si_" in v]
    return f"""Temporal aggregation and intermittent-demand classics on history up to each origin: ADIDA (aggregate to the order-cycle length `k` or to
quarters `q`, then split over the expected order months `mask`, a family seasonal index `si`, or mask x region x family index `rfsi`; level = mean of the last four
aggregates or SES), tuned TSB, IMAPA. `_resc` = rescaled per origin x family to the cycle total.

{metric_table(df, cols)}

Result: the best raw ADIDA variant is `{bv}` with row WAPE {_w(bw)}, against {_w(get(df, 'cycle', 'row_wape'))} for the cycle model and {_w(get(df, 'hybrid', 'row_wape'))} for the hybrid.
Tuned TSB has {_w(get(df, 'tsb_tuned', 'row_wape'))} and IMAPA {_w(get(df, 'imapa', 'row_wape'))}: flat or seasonal-split forecasts put volume in every month (balanced order accuracy
{_c(get(df, 'tsb_tuned', 'order_balanced_acc'))}). Slot-mask ADIDA variants range {_w(min(mask))}-{_w(max(mask))}; seasonal-split variants {_w(min(si))}-{_w(max(si))}."""


def sec_segens(df) -> str:
    cols = [("late row WAPE", "row_wape", "late", "w"), ("bias", "bias", "late", "p"), ("month-total WAPE", "wape_month_total", "late", "w"),
            ("WAPE 2024-10", "row_wape", "2024-10", "w"), ("WAPE 2025-03", "row_wape", "2025-03", "w"),
            ("early WAPE (fitted on)", "row_wape_in_sample", "early", "w"),
            ("beats equal weights on both", "beats_equal_weights_on_both_origins", "late", "b")]
    vs = ["equal2_final", "equal4", "global", "seg_cyc_k", "seg_intermittency", "seg_Region", "seg_Powertrain"]
    seg = vs[2:]
    n_beat = int(sum(get(df, v, "beats_equal_weights_on_both_origins", "late") for v in seg))
    lo, hi = min(get(df, v, "row_wape", "late") for v in seg), max(get(df, v, "row_wape", "late") for v in seg)
    w = df[(df.approach == "weights") & (df.variant == "global=all")]
    gw = ", ".join(f"{m} {w[w.metric == 'weight_' + m].value.iloc[0]:.1f}" for m in ["hybrid_lgb", "generative", "cycle", "adida"])
    return f"""Ensemble weights for four members (LightGBM hybrid, generative, cycle, quarterly ADIDA) from a simplex grid (step 0.1), fitted on the clean rows of
2023-04, 2023-10 and 2024-04, globally and per segment (cycle type, intermittency, region, powertrain; segments with fewer than 200 early rows use the global weights).
Scored on the two late origins only, against the equal-weight final ensemble (`equal2_final`) and an equal four-way average (`equal4`).

{metric_table(df, cols, vs)}

Global weights fitted: {gw}. Result: {n_beat} of {len(seg)} fitted variants beat equal weights on both late origins; their late row WAPE is {_w(lo)}-{_w(hi)} against {_w(get(df, 'equal2_final', 'row_wape', 'late'))} for equal weights.
The fitted weights per segment are in the table (approach `weights`)."""


def sec_features(df) -> str:
    A, B = "LightGBM alone (sprint 2 path)", "inside the final ensemble"
    vs = [v for v in dict.fromkeys(df.variant) if not v.startswith("unchanged") and v != "baseline_repro"]
    rows = []
    for v in vs:
        o = "all" if not pd.isna(get(df, v, "d_row_wape", "all", A)) else "screen"
        lab = "all 5 origins" if o == "all" else "3 origins (2024-04, 2024-10, 2025-03)"
        rows.append([v, lab, _w(get(df, v, "d_row_wape", o, A)), _w(get(df, v, "d_row_wape", o, B)),
                     _w(get(df, v, "d_wape_month_total", o, A)), _w(get(df, v, "d_wape_month_total", o, B)),
                     _w(get(df, v, "d_row_wape", "late", A)), ", ".join(sorted(df[df.variant == v].source.unique()))])
    t = md_table(["variant", "origins", "change in row WAPE, alone", "change in row WAPE, in ensemble",
                  "change in month-total WAPE, alone", "change in month-total WAPE, in ensemble",
                  "change in late row WAPE, alone", "source"], rows)
    feat = [v for v in vs if v in ("phase", "ordstats", "hier", "maclag", "oneoff", "poisson")]

    def d(v, ap):
        o = "all" if not pd.isna(get(df, v, "d_row_wape", "all", ap)) else "screen"
        return get(df, v, "d_row_wape", o, ap)

    best_alone = min(feat, key=lambda v: d(v, A))
    best_ens = min(feat, key=lambda v: d(v, B))
    return f"""Retraining the LightGBM point models (L1 and Tweedie, production parameters, 300 rounds) with one change each and scoring through the
production assembly. Scored alone (the sprint 2 hybrid path) and inside the final ensemble (0.5 x variant + 0.5 x rescaled generative mean), as the change
in WAPE against the unchanged model on the same origins (negative = better). `phase`: months since the last order mod cycle length and distance to the next slot;
`ordstats`: order size and gap statistics; `hier`: yoy / momentum / level ratios of family x region, region and total; `maclag`: macro indicators at lag 2-3;
`noprice`: price features dropped; `oneoff`: spike months weighted 0.3; `poisson`: Poisson objective; `q50`: quantile 0.5 (same optimisation as L1);
`ev`: separate EV-only models without trend features; `seed8`: LightGBM seed 8, the noise reference.

{t}

Full scorecards for every variant are in the table (`outputs/experiments/feature_ablations.parquet`).

Result: among the feature additions the largest gain alone is `{best_alone}` ({d(best_alone, A):+.4f}); inside the ensemble the largest is `{best_ens}` ({d(best_ens, B):+.4f}).
The seed noise reference is {d('seed8', A):+.4f} alone ({d('seed8', B):+.4f} in the ensemble). `ev` (EV-only models without trend features) changes row WAPE by {d('ev', A):+.4f}; `noprice` by {d('noprice', A):+.4f}."""


def sec_recon(df) -> str:
    cols = [("row WAPE", "row_wape", "all", "w"), ("bias", "bias", "all", "p"), ("month total", "wape_month_total", "all", "w"),
            ("month family", "wape_month_family", "all", "w"), ("month region", "wape_month_region", "all", "w"),
            ("month family x region", "wape_month_family_region", "all", "w"), ("rows clipped at 0", "rows_clipped", "all", "n")]
    parts, res = [], []
    for base, lab in [("final_ensemble", "Bottom-up forecast = final ensemble"), ("hybrid", "Bottom-up forecast = sprint 2 LightGBM hybrid")]:
        vs = [v for v in dict.fromkeys(df.variant) if v.startswith(base + "|")]
        parts.append(f"{lab}\n\n" + metric_table(df, cols, vs))
        bu = f"{base}|bottom_up"
        rec = [v for v in vs if v != bu]
        best = min(rec, key=lambda v: get(df, v, "row_wape"))
        gain = max(get(df, bu, m) - get(df, v, m) for v in rec for m in ["wape_month_total", "wape_month_family", "wape_month_region", "wape_month_family_region"])
        clip = [get(df, v, "rows_clipped") for v in rec]
        res.append(f"{lab.split('= ')[1][0].upper() + lab.split('= ')[1][1:]}: best reconciled row WAPE {_w(get(df, best, 'row_wape'))} (`{best.split('|', 1)[1]}`) against {_w(get(df, bu, 'row_wape'))} bottom-up; "
                   f"largest gain on any monthly aggregate {_w(gain)}; {_n(min(clip))}-{_n(max(clip))} rows clipped at zero.")
    return f"""Weighted-least-squares reconciliation of the bottom-up forecast over 56 nodes (total, 6 families, 5 regions, 30 family x region), month by month within each origin.
Aggregate base forecasts: cycle model (`cyc`) or seasonal naive (`sn`) summed to the level (`all` four levels, or only `total`, `family`, `region`, `fr`);
weights: node size (`struct`) or leave-one-origin-out error variance (`var`). Negative reconciled values are clipped to zero and counted.

""" + "\n\n".join(parts) + "\n\nResult: " + " ".join(res)


def sec_ev(df) -> str:
    cols = [("row WAPE", "row_wape", "all", "w"), ("month-total WAPE", "wape_month_total", "all", "w"), ("SKU 19m WAPE", "wape_sku_19m", "all", "w"),
            ("EV bias", "ev_bias", "all", "p")] + [(f"EV bias {o}", "ev_bias", o, "p") for o in ORIGINS]
    L, E = "LightGBM alone (sprint 2 path)", "inside the final ensemble"
    d_l = get(df, "lgb|family_x_evgroup", "row_wape") - get(df, "lgb|family", "row_wape")
    d_e = get(df, "ensemble|family_x_evgroup", "row_wape") - get(df, "ensemble|family", "row_wape")
    return f"""Where the EV level is anchored. The LightGBM hybrid is rescaled per origin x anchor group to the cycle model's total: `family` (production), `family_x_evgroup`
(family x EV / non-EV), `evgroup_only`, and `ev_rows_evgroup` (EV rows from family x EV, others from family). Each is scored on the sprint 2 path (`lgb|...`) and inside the final ensemble
(`ensemble|...`). `cycle` is the flat cycle level. EV bias is also given per origin.

{metric_table(df, cols)}

Result: re-anchoring EV to the cycle level changes row WAPE by {d_l:+.4f} on the LightGBM path and {d_e:+.4f} inside the ensemble. EV bias of the flat cycle level runs from
{_p(get(df, 'cycle', 'ev_bias', ORIGINS[0]))} (2023-04) to {_p(get(df, 'cycle', 'ev_bias', ORIGINS[-1]))} (2025-03); the LightGBM hybrid's from {_p(get(df, 'lgb|family', 'ev_bias', ORIGINS[0]))} to {_p(get(df, 'lgb|family', 'ev_bias', ORIGINS[-1]))}."""


def sec_level(df) -> str:
    out = []
    for g in dict.fromkeys(df.approach):
        d = df[df.approach == g]
        cols = [("WAPE, chosen on 2021-04..2023-06", "wape", "choose", "w"), ("WAPE, test 2023-07..2025-03", "wape", "test", "w"),
                ("WAPE, late 2024-10..2025-03", "wape", "late", "w"), ("bias, test", "bias", "test", "p")]
        out.append(f"Level of {g}\n\n" + metric_table(d, cols, approach=g))
    fr = df[df.approach == "family x region"]
    ch = fr[(fr.metric == "wape") & (fr.origin == "choose")]
    best = ch.loc[ch.value.idxmin()].variant
    return f"""The overall level as its own problem: for every monthly origin 2021-04 to 2025-03 the 19-month actual total of a group of series against candidate level forecasts from the
group's same-store history. `cycle` = production level; `snaive` = the same 19 months a year earlier; `*_growth{{phi}}` = damped 12-month growth (6-month for `growth6`); `avg_*` = equal-weight averages.
Candidates were ranked on the origins 2021-04..2023-06 and checked on 2023-07..2025-03.

""" + "\n\n".join(out) + f"""

Result: at family x region the best candidate on the first period is `{best}` (WAPE {_w(get(fr, best, 'wape', 'choose'))} against {_w(get(fr, 'cycle', 'wape', 'choose'))} for `cycle`);
on the test period it has {_w(get(fr, best, 'wape', 'test'))} against {_w(get(fr, 'cycle', 'wape', 'test'))} for `cycle`."""


def sec_launch(df) -> str:
    pooled = df[df.approach == "pooled, six pairs"]
    t1 = md_table(["level choice", "WAPE", "bias"], [[v, _w(get(pooled, v, "wape")), _p(get(pooled, v, "bias"))] for v in dict.fromkeys(pooled.variant)])
    pp = df[df.approach == "per pair"]
    pairs = sorted({v.split(" ")[0] for v in pp.variant if v[0].isalpha() and " " in v and v.split(" ")[1] in ("blend", "reference_level", "predecessor_level")})
    t2 = md_table(["successor", "WAPE blend", "bias blend", "bias reference level", "bias predecessor level"],
                  [[s, _w(get(pp, f"{s} blend", "wape")), _p(get(pp, f"{s} blend", "bias")), _p(get(pp, f"{s} reference_level", "bias")),
                    _p(get(pp, f"{s} predecessor_level", "bias"))] for s in pairs])
    lo = df[df.approach == "leave-one-pair-out"]
    f = get(lo, "selected level", "folds_choosing_blend")
    n = get(lo, "selected level", "folds")
    return f"""Level choice for the six past replacement launches (successor SKUs forecast for their first 19 months with only pre-launch information): family x region reference
level, predecessor's level, or their geometric mean (`blend`, production). Leave-one-pair-out: each held-out successor is forecast with the level choice that has the lowest WAPE on the other five.

{t1}

{t2}

Result: the leave-one-pair-out selection picks `blend` in {f:.0f} of {n:.0f} folds; pooled WAPE {_w(get(lo, 'selected level', 'wape'))}, bias {_p(get(lo, 'selected level', 'bias'))} ({get(lo, 'selected level', 'rows'):.0f} rows).
The blend's bias per successor runs from {_p(get(pp, 'blend range', 'bias_min'))} to {_p(get(pp, 'blend range', 'bias_max'))}."""


def sec_discovery(df) -> str:
    out = []
    for ap in dict.fromkeys(df.approach):
        d = df[df.approach == ap]
        rows = []
        for r in d.itertuples():
            f = _w if "rate" in r.metric or "ratio" in r.metric or "share" in r.metric or r.metric in ("ev_change", "min_growth", "ev_plateau_growth", "ev_same_store_growth_12m") or "excess" in r.metric else _n
            if "excess" in r.metric and r.metric.endswith("pct") or r.metric in ("ev_change", "min_growth", "ev_same_store_growth_12m"):
                f = _p
            rows.append([r.variant, r.origin, r.metric, f(r.value)])
        out.append(f"**{ap}**\n\n" + md_table(["variant", "origin", "metric", "value"], rows))
    return ("Counts and rates computed directly from the cleaned demand panel and repo outputs (`experiments/discovery_stats.py`). Origin is `all` unless the fact is per origin.\n\n"
            + "\n\n".join(out))


SECTIONS = [
    ("discovery_stats", "Data facts quoted in the docs", sec_discovery, "experiments/discovery_stats.py"),
    ("launch_loo", "Launch levels, leave-one-pair-out (D33, D44)", sec_launch, "experiments/launch_loo.py"),
    ("level_models", "Overall level models (D43)", sec_level, "experiments/level_models.py"),
    ("generative_variants", "Generative model and ensemble (D45)", sec_gen_variants, "experiments/generative_study.py"),
    ("generative_grid", "Generative model parameter grid", sec_gen_grid, "experiments/generative_study.py"),
    ("twopart", "Two-part model (D48)", sec_twopart, "experiments/twopart.py"),
    ("temporal_aggregation", "Temporal aggregation, TSB, IMAPA (D49)", sec_tagg, "experiments/temporal_aggregation.py"),
    ("segment_ensembles", "Segment-weighted ensembles (D50)", sec_segens, "experiments/segment_ensembles.py"),
    ("feature_ablations", "Feature and training ablations (D46, D51)", sec_features, "experiments/feature_ablations.py"),
    ("reconciliation", "WLS reconciliation (D37, D52)", sec_recon, "experiments/reconciliation.py"),
    ("ev_variants", "EV level anchoring (D46)", sec_ev, "experiments/ev_variants.py"),
]


def render(out_path=None):
    """Read every outputs/experiments/*.parquet and write docs/generated/EXPERIMENTS.md."""
    out_path = out_path or DOCS / "generated" / "EXPERIMENTS.md"
    tables = {p.stem: pd.read_parquet(p) for p in sorted(EXP.glob("*.parquet"))}
    lines = ["# Experiments", "",
             "Generated by `python -m celeris.experiments_report` from outputs/experiments/*.parquet. Each table is written by one script in",
             "experiments/ (tidy long form: experiment, approach, variant, origin, metric, value, source); the numbers below are read from those tables.",
             "Scorecard metrics are those of celeris.scorecard on the clean rolling-origin backtest (5 origins x 19 months); WAPE is lower-is-better,",
             "bias is (forecast - actual) / actual. Origin `late` = 2024-10 and 2025-03 pooled. `source` = `rerun` (computed by the script) or",
             "`converted from sprint 3 run` (stored sprint 3 forecasts scored by the script).", "",
             "| table | script | rows | variants | source |", "|---|---|---|---|---|"]
    for name, title, _, script in SECTIONS:
        if name in tables:
            t = tables[name]
            lines.append(f"| {name} | `{script}` | {len(t):,} | {t.variant.nunique()} | {', '.join(sorted(t.source.unique()))} |")
    lines.append("")
    for name, title, fn, script in SECTIONS:
        if name not in tables:
            continue
        df = tables[name]
        lines += [f"## {title}", "", f"Table `outputs/experiments/{name}.parquet`, script `{script}`. Source of rows: {sources(df)}.", "", fn(df), ""]
    path = out_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


if __name__ == "__main__":
    print(render())
