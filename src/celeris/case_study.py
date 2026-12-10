"""Worked case study (critique item 6.2) and the ten-minute walkthrough (item 8.5).

run()               picks one SKU x Region by a fixed rule and writes outputs/review/case_study.json
render()            writes docs/CASE_STUDY.md from that json (nothing else is read); two cases
render_walkthrough() writes docs/WALKTHROUGH.md from stored outputs (every number is read from a file named next to it)

Case 1 (the selection rule below) is about the data: demand reconstruction fixes the shipment-based error.
Case 2 (CASE2_RULE) is about the model: the series nearest the median ensemble gain over seasonal naive.

Selection rule (deterministic, set before looking at any forecast error):
  1. the series has history up to the last month and orders on a cycle of 2 or 3 months (latest cycle_k in the demand panel);
  2. at least one month in the last 36 months is a listed or estimated stockout (demand_flag stockout_listed / stockout_estimated);
  3. unconstrained demand over those 36 months is at least MIN_UNITS;
  4. the series is active in the forecast window and has rows at all five backtest origins.
  Among the series that pass, the winner has the most units not shipped in the 36 months (reconstructed demand minus shipments,
  summed over every month of the window, so units that ship late as backorders are netted off); ties go to more stockout months,
  then more demand, then SKU_ID, Region.
The backtest origin shown is the one where the most target months have a stockout-flagged month as their seasonal naive
source month; ties go to the latest origin. The other origins are shown in a table so the choice is visible.
"""
from __future__ import annotations

import json
import math
import re

import numpy as np
import pandas as pd

from .paths import CLEAN, DOCS, OUT

REV = OUT / "review"
CASE_JSON = REV / "case_study.json"
CASE_DOC = DOCS / "CASE_STUDY.md"
WALK_DOC = DOCS / "WALKTHROUGH.md"

WINDOW = 36
MIN_UNITS = 1000
CYCLE_KS = [2, 3]
STOCKOUT = ["stockout_listed", "stockout_estimated"]
MODELS = ["seasonal_naive_shipped", "seasonal_naive", "cycle", "generative", "hybrid"]
MODEL_NAME = {"seasonal_naive_shipped": "seasonal naive on recorded shipments",
              "seasonal_naive": "seasonal naive on reconstructed demand",
              "cycle": "order-cycle model", "generative": "generative model",
              "hybrid": "final ensemble"}
ORDER_THRESHOLD = 0.5
NOMINAL_COVERAGE = 0.8
CASE2_RULE = ("Among series that have clean backtest rows at all backtest origins, take the gain of the final ensemble over seasonal naive "
              "(seasonal naive WAPE minus final WAPE, both pooled over the origins' clean rows). Pick the series whose gain is nearest the median gain; "
              "ties go to the larger volume (clean actual units), then SKU_ID, then Region.")


# ------------------------------------------------------------------ helpers
def _f(x):
    """json-safe float (None for NaN / None)."""
    if x is None:
        return None
    x = float(x)
    return None if x != x else x


def _wape(y: pd.Series, f: pd.Series) -> float | None:
    d = float(y.sum())
    return None if d <= 0 else float((f - y).abs().sum() / d)


def _bias(y: pd.Series, f: pd.Series) -> float | None:
    d = float(y.sum())
    return None if d <= 0 else float((f.sum() - d) / d)


def _shift(date: str, months: int) -> str:
    return str(pd.Period(date, freq="M") - months)


def _months_back(last: str, n: int) -> list[str]:
    p = pd.Period(last, freq="M")
    return [str(p - i) for i in range(n - 1, -1, -1)]


def _records(df: pd.DataFrame) -> list[dict]:
    out = []
    for r in df.to_dict("records"):
        out.append({k: (None if (isinstance(v, float) and v != v) else (bool(v) if isinstance(v, (np.bool_,)) else
                                                                        (int(v) if isinstance(v, np.integer) else
                                                                         (float(v) if isinstance(v, np.floating) else v))))
                    for k, v in r.items()})
    return out


# ------------------------------------------------------------------ selection
def select(panel: pd.DataFrame, fc: pd.DataFrame, bt: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Returns (ranked candidates, funnel counts, all series stats)."""
    last = panel.Date.max()
    months = _months_back(last, WINDOW)
    w = panel[panel.Date.isin(months)].copy()
    w["st"] = w.demand_flag.isin(STOCKOUT)
    w["lost"] = (w.demand - w.Units_Sold).where(w.demand.notna() & w.Units_Sold.notna(), 0.0)
    g = w.groupby(["SKU_ID", "Region"]).agg(
        stockout_months=("st", "sum"), unshipped_units=("lost", "sum"), window_demand=("demand", "sum"),
        window_shipments=("Units_Sold", "sum"), last_month=("Date", "max"))
    k = panel.sort_values("Date").groupby(["SKU_ID", "Region"]).cycle_k.last().rename("cycle_k")
    g = g.join(k)
    act = fc.groupby(["SKU_ID", "Region"]).series_status.agg(lambda s: bool((s == "active").all())).rename("active_in_forecast")
    g = g.join(act)
    n_org = bt.groupby(["SKU_ID", "Region"]).origin.nunique().rename("backtest_origins")
    g = g.join(n_org)
    g["backtest_origins"] = g.backtest_origins.fillna(0).astype(int)
    all_org = bt.origin.nunique()
    s1 = g[g.last_month == last]
    s2 = s1[s1.cycle_k.isin(CYCLE_KS)]
    s3 = s2[s2.stockout_months > 0]
    s4 = s3[s3.window_demand >= MIN_UNITS]
    s5 = s4[(s4.active_in_forecast == True) & (s4.backtest_origins == all_org)]  # noqa: E712
    funnel = {"series_in_panel": int(len(g)), "history_to_last_month": int(len(s1)), "cycle_2_or_3": int(len(s2)),
              "with_stockout_in_window": int(len(s3)), "with_min_units": int(len(s4)), "active_and_all_origins": int(len(s5))}
    ranked = s5.reset_index().sort_values(["unshipped_units", "stockout_months", "window_demand", "SKU_ID", "Region"],
                                          ascending=[False, False, False, True, True]).reset_index(drop=True)
    return ranked, funnel, g


def select_case2(bt: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Case 2: the series nearest the median ensemble gain over seasonal naive. Returns (ranked series, counts)."""
    c = bt[bt.clean]
    all_org = int(bt.origin.nunique())
    g = c.groupby(["SKU_ID", "Region"]).agg(origins=("origin", "nunique"), units=("y", "sum"))
    w = c.groupby(["SKU_ID", "Region"]).apply(
        lambda d: pd.Series({"wape_seasonal_naive": _wape(d.y, d.seasonal_naive), "wape_final": _wape(d.y, d.hybrid)}), include_groups=False)
    g = g.join(w)
    pool = g[(g.origins == all_org) & (g.units > 0)].copy()
    pool["gain"] = pool.wape_seasonal_naive - pool.wape_final
    med = float(pool.gain.median())
    pool["distance_to_median"] = (pool.gain - med).abs()
    ranked = pool.reset_index().sort_values(["distance_to_median", "units", "SKU_ID", "Region"],
                                            ascending=[True, False, True, True]).reset_index(drop=True)
    counts = {"series_with_clean_rows": int(len(g)), "series_at_all_origins": int(len(pool)), "median_gain": med,
              "series_final_beats_snaive": int((pool.gain > 0).sum())}
    return ranked, counts


# ------------------------------------------------------------------ run
def run() -> dict:
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    fc = pd.read_parquet(OUT / "forecast_full.parquet")
    bt = pd.read_parquet(OUT / "backtest_predictions.parquet")
    ranked, funnel, _ = select(panel, fc, bt)
    top = ranked.iloc[0]
    sku, reg = top.SKU_ID, top.Region
    last = panel.Date.max()
    months = _months_back(last, WINDOW)
    ps = panel[(panel.SKU_ID == sku) & (panel.Region == reg)].sort_values("Date")
    meta = ps.iloc[-1]

    # ---- history table
    hist = ps[ps.Date.isin(months)].copy()
    hist["difference"] = np.where(hist.demand.notna() & hist.Units_Sold.notna(), hist.demand - hist.Units_Sold, np.nan)
    h_cols = hist[["Date", "Units_Sold", "demand", "difference", "demand_flag", "month_status", "Reason", "in_phase"]].rename(
        columns={"Units_Sold": "shipments", "month_status": "status", "Reason": "reason", "in_phase": "order_month"})
    h_cols["reason"] = h_cols.reason.where(h_cols.reason.notna(), None)
    stock = hist[hist.demand_flag.isin(STOCKOUT)]
    stock_rows = stock[["Date", "demand_flag", "Requested_Units", "Shipped_Units", "Backordered_Units", "Units_Sold", "demand", "Reason"]].rename(
        columns={"Units_Sold": "shipments", "Reason": "reason", "demand_flag": "flag"})
    diff = hist.demand - hist.Units_Sold
    sf = float(diff[hist.demand_flag.isin(STOCKOUT) & (diff > 0)].sum())
    late = float(-diff[diff < 0].sum())
    zero_months = int((hist.month_status == "zero").sum())
    order_months = int((hist.Units_Sold > 0).sum())
    last_cycle = ps[ps.Date >= months[0]]
    problem = {
        "stockout_months": int(len(stock)), "listed_months": int((stock.demand_flag == "stockout_listed").sum()),
        "estimated_months": int((stock.demand_flag == "stockout_estimated").sum()),
        "unshipped_units_in_window": _f(top.unshipped_units), "stockout_month_shortfall": _f(sf), "shipped_late_as_backorders": _f(late),
        "window_shipments": _f(hist.Units_Sold.sum()), "window_demand": _f(hist.demand.sum()),
        "unshipped_share_of_shipments": _f(top.unshipped_units / hist.Units_Sold.sum()) if hist.Units_Sold.sum() else None,
        "cycle_k": int(meta.cycle_k), "cycle_mask": int(meta.cycle_mask),
        "order_months_in_window": order_months, "zero_months_in_window": zero_months,
        "months_in_window": int(len(hist)),
        "stockouts_in_all_history": int(ps.demand_flag.isin(STOCKOUT).sum()),
        "first_month": str(ps.Date.min()), "last_month": str(ps.Date.max()),
        "unit_repairs_in_window": int((hist.units_flag.fillna("") != "").sum()),
    }

    # ---- backtest
    b = bt[(bt.SKU_ID == sku) & (bt.Region == reg)].copy()
    b["source_month"] = [_shift(d, 12 * int(math.ceil(h / 12))) for d, h in zip(b.Date, b.h)]
    flag_by_month = ps.set_index("Date").demand_flag
    b["source_flag"] = b.source_month.map(flag_by_month).fillna("no history")
    b["source_stockout"] = b.source_flag.isin(STOCKOUT)
    per_origin = []
    for o, g in b.groupby("origin"):
        gc = g[g.clean]
        row = {"origin": o, "rows": int(len(g)), "clean_rows": int(len(gc)), "target_months_with_stockout_source": int(g.source_stockout.sum())}
        for m in MODELS:
            row[f"wape_{m}"] = _f(_wape(gc.y, gc[m])) if len(gc) else None
        per_origin.append(row)
    po = pd.DataFrame(per_origin)
    best = po.sort_values(["target_months_with_stockout_source", "origin"], ascending=[False, False]).iloc[0]
    origin = str(best.origin)
    bo = b[b.origin == origin].sort_values("h")
    cl = bo[bo.clean]
    pooled = b[b.clean]
    models_tbl = []
    for m in MODELS:
        models_tbl.append({"model": m, "label": MODEL_NAME[m],
                           "wape_origin": _f(_wape(cl.y, cl[m])), "bias_origin": _f(_bias(cl.y, cl[m])),
                           "wape_all_origins": _f(_wape(pooled.y, pooled[m])), "bias_all_origins": _f(_bias(pooled.y, pooled[m]))})
    inside = ((cl.y >= cl.p10) & (cl.y <= cl.p90)) if len(cl) else pd.Series(dtype=bool)
    bt_rows = bo[["Date", "h", "source_month", "source_flag", "y", "clean", "seasonal_naive_shipped", "seasonal_naive", "cycle",
                  "generative", "hybrid", "p10", "p90", "p_order"]]
    mi = (cl.y - cl.seasonal_naive_shipped).abs().idxmax() if len(cl) else None
    miss = None
    if mi is not None:
        r_ = cl.loc[mi]
        miss = {"Date": r_.Date, "h": int(r_.h), "source_month": r_.source_month, "source_flag": r_.source_flag, "actual": _f(r_.y),
                "naive_shipments": _f(r_.seasonal_naive_shipped), "naive_demand": _f(r_.seasonal_naive), "final": _f(r_.hybrid),
                "error_naive_shipments": _f(abs(r_.y - r_.seasonal_naive_shipped)), "error_naive_demand": _f(abs(r_.y - r_.seasonal_naive)),
                "error_final": _f(abs(r_.y - r_.hybrid))}
    # ---- context: all candidates before the final ranking filter (cycle 2/3, stockout in window, volume)
    pool_keys = ranked[["SKU_ID", "Region"]]
    pb = bt.merge(pool_keys, on=["SKU_ID", "Region"]).query("clean")
    ser = pb.groupby(["SKU_ID", "Region"]).apply(
        lambda g: pd.Series({"final": _wape(g.y, g.hybrid), "snaive": _wape(g.y, g.seasonal_naive)}), include_groups=False).dropna()
    context = {
        "pool_series": int(len(ranked)),
        "pool_clean_rows": int(len(pb)),
        "pool_wape": {m: _f(_wape(pb.y, pb[m])) for m in MODELS},
        "pool_series_final_beats_snaive": int((ser.final < ser.snaive).sum()),
        "pool_series_scored": int(len(ser)),
    }
    # ---- forecast
    ff = fc[(fc.SKU_ID == sku) & (fc.Region == reg)].sort_values("Date")
    f_tbl = ff[["Date", "h", "p10", "p50", "p90", "point_forecast", "p_order", "expected_order_month", "series_status"]]
    hist12 = hist.tail(12)
    forecast = {
        "rows": int(len(ff)), "p50_sum_19m": _f(ff.p50.sum()), "point_sum_19m": _f(ff.point_forecast.sum()),
        "p50_sum_first12": _f(ff.p50.head(12).sum()), "history_demand_last12": _f(hist12.demand.sum()),
        "expected_order_months": int(ff.expected_order_month.sum()), "series_status": sorted(ff.series_status.unique().tolist()),
        "max_p90": _f(ff.p90.max()),
    }
    forecast["change_vs_last12"] = _f(forecast["p50_sum_first12"] / forecast["history_demand_last12"] - 1) if forecast["history_demand_last12"] else None
    # ---- planner action
    action = _action(sku, reg, meta.Family_Code, ff)

    out = {
        "label": "worked case study; one series chosen by a fixed rule, not by forecast error",
        "constants": {"window_months": WINDOW, "min_units": MIN_UNITS, "cycle_ks": CYCLE_KS, "nominal_coverage": NOMINAL_COVERAGE,
                      "order_threshold": ORDER_THRESHOLD, "first_months": 12, "shortage_ratio": 4,
                      "naive_lag_months": 12, "naive_lag_months_long": 24, "naive_long_from_h": 13, "horizon_months": int(bt.h.max()), "backtest_origins": int(bt.origin.nunique())},
        "rule": {"text": __doc__.split("Selection rule")[1].split('"""')[0].strip(), "funnel": funnel,
                 "ranked_top": _records(ranked.head(5)[["SKU_ID", "Region", "unshipped_units", "stockout_months", "window_demand", "cycle_k"]])},
        "series": {"sku": sku, "region": reg, "family": meta.Family_Code, "description": meta.SKU_Description,
                   "customer": meta.Customer_Name, "channel": meta.Sales_Channel, "powertrain": meta.Powertrain_Application,
                   "sid": int(b.sid.iloc[0]), "last_history_month": last, "window": [months[0], months[-1]]},
        "history": _records(h_cols), "stockouts": _records(stock_rows), "problem": problem,
        "origin_choice": _records(po), "origin": origin,
        "backtest": {"origin": origin, "rows": _records(bt_rows), "clean_rows": int(len(cl)), "models": models_tbl,
                     "inside_p10_p90": int(inside.sum()) if len(cl) else 0,
                     "coverage_in_origin": _f(inside.mean()) if len(cl) else None, "largest_naive_miss": miss,
                     "seasonal_naive_rule": "same calendar month of the latest year available at the origin"},
        "case_2": _case2(panel, fc, bt),
        "context": context, "forecast": forecast, "forecast_rows": _records(f_tbl), "action": action,
        "sources": {"history": "data/clean/demand_panel.parquet", "backtest": "outputs/backtest_predictions.parquet",
                    "forecast": "outputs/forecast_full.parquet", "action": action["source"]},
    }
    REV.mkdir(parents=True, exist_ok=True)
    CASE_JSON.write_text(json.dumps(out, indent=1, default=str))
    return out


def _case2(panel: pd.DataFrame, fc: pd.DataFrame, bt: pd.DataFrame) -> dict:
    ranked, counts = select_case2(bt)
    top = ranked.iloc[0]
    sku, reg = top.SKU_ID, top.Region
    last = panel.Date.max()
    months = _months_back(last, WINDOW)
    ps = panel[(panel.SKU_ID == sku) & (panel.Region == reg)].sort_values("Date")
    meta = ps.iloc[-1]
    hist = ps[ps.Date.isin(months)].copy()
    hist["difference"] = np.where(hist.demand.notna() & hist.Units_Sold.notna(), hist.demand - hist.Units_Sold, np.nan)
    h_cols = hist[["Date", "Units_Sold", "demand", "difference", "demand_flag"]].rename(columns={"Units_Sold": "shipments"})
    last12 = hist.tail(12)
    history_stats = {
        "first_month": str(ps.Date.min()), "last_month": str(ps.Date.max()), "months_in_window": int(len(hist)),
        "cycle_k": int(meta.cycle_k), "order_months_in_window": int((hist.Units_Sold > 0).sum()),
        "zero_months_in_window": int((hist.month_status == "zero").sum()),
        "stockout_months_in_window": int(hist.demand_flag.isin(STOCKOUT).sum()),
        "window_shipments": _f(hist.Units_Sold.sum()), "window_demand": _f(hist.demand.sum()),
        "monthly_mean_last12": _f(last12.demand.mean()), "monthly_min_last12": _f(last12.demand.min()), "monthly_max_last12": _f(last12.demand.max()),
    }
    # ---- backtest at the most recent origin
    b = bt[(bt.SKU_ID == sku) & (bt.Region == reg)].copy()
    b["source_month"] = [_shift(d, 12 * int(math.ceil(h / 12))) for d, h in zip(b.Date, b.h)]
    origin = str(b.origin.max())
    bo = b[b.origin == origin].sort_values("h")
    cl = bo[bo.clean]
    pooled = b[b.clean]
    m4 = ["seasonal_naive", "cycle", "generative", "hybrid"]
    models = [{"model": m, "label": MODEL_NAME[m], "wape_origin": _f(_wape(cl.y, cl[m])), "bias_origin": _f(_bias(cl.y, cl[m])),
               "wape_all_origins": _f(_wape(pooled.y, pooled[m])), "bias_all_origins": _f(_bias(pooled.y, pooled[m]))} for m in m4]
    inside = (cl.y >= cl.p10) & (cl.y <= cl.p90)
    bt_rows = bo[["Date", "h", "source_month", "y", "clean", "seasonal_naive", "cycle", "generative", "hybrid", "p10", "p90", "p_order"]]
    # ---- what the model added, from the clean rows of this origin
    err_n, err_f = (cl.seasonal_naive - cl.y).abs(), (cl.hybrid - cl.y).abs()
    gain_row = (err_n - err_f)
    k = gain_row.idxmax()
    r_ = cl.loc[k]
    rest = cl.drop(index=k)
    units = float(cl.y.sum())
    no_order = cl[cl.y == 0]
    expl = {
        "clean_months": int(len(cl)), "months_final_closer": int((gain_row > 0).sum()), "months_naive_closer": int((gain_row < 0).sum()),
        "largest_gain_month": {"Date": r_.Date, "source_month": r_.source_month, "actual": _f(r_.y), "naive": _f(r_.seasonal_naive), "final": _f(r_.hybrid),
                               "error_naive": _f(err_n[k]), "error_final": _f(err_f[k]),
                               "share_of_naive_error": _f(err_n[k] / err_n.sum()) if err_n.sum() else None},
        "wape_without_that_month": {"seasonal_naive": _f(_wape(rest.y, rest.seasonal_naive)), "final": _f(_wape(rest.y, rest.hybrid))},
        "naive_range": [_f(cl.seasonal_naive.min()), _f(cl.seasonal_naive.max())],
        "final_range": [_f(cl.hybrid.min()), _f(cl.hybrid.max())],
        "actual_range": [_f(cl.y.min()), _f(cl.y.max())],
        "actual_units": _f(units), "naive_units": _f(cl.seasonal_naive.sum()), "final_units": _f(cl.hybrid.sum()),
        "months_with_no_actual_order": int(len(no_order)),
        "naive_units_in_no_order_months": _f(no_order.seasonal_naive.sum()), "final_units_in_no_order_months": _f(no_order.hybrid.sum()),
        "largest_final_miss": None,
    }
    j = err_f.idxmax()
    rj = cl.loc[j]
    expl["largest_final_miss"] = {"Date": rj.Date, "actual": _f(rj.y), "naive": _f(rj.seasonal_naive), "final": _f(rj.hybrid),
                                  "error_naive": _f(err_n[j]), "error_final": _f(err_f[j])}
    # ---- forecast
    ff = fc[(fc.SKU_ID == sku) & (fc.Region == reg)].sort_values("Date")
    f_tbl = ff[["Date", "h", "p10", "p50", "p90", "point_forecast", "p_order", "expected_order_month", "series_status"]]
    hist12 = hist.tail(12)
    forecast = {"rows": int(len(ff)), "p50_sum_19m": _f(ff.p50.sum()), "p50_sum_first12": _f(ff.p50.head(12).sum()),
                "history_demand_last12": _f(hist12.demand.sum()), "expected_order_months": int(ff.expected_order_month.sum()),
                "min_p_order": _f(ff.p_order.min()), "series_status": sorted(ff.series_status.unique().tolist())}
    forecast["change_vs_last12"] = _f(forecast["p50_sum_first12"] / forecast["history_demand_last12"] - 1) if forecast["history_demand_last12"] else None
    action = _action(sku, reg, meta.Family_Code, ff, int(meta.cycle_k))
    near = ranked.head(5)[["SKU_ID", "Region", "gain", "distance_to_median", "units"]]
    return {
        "rule": {"text": CASE2_RULE, **counts, "ranked_top": _records(near)},
        "series": {"sku": sku, "region": reg, "family": meta.Family_Code, "description": meta.SKU_Description, "customer": meta.Customer_Name,
                   "channel": meta.Sales_Channel, "powertrain": meta.Powertrain_Application, "window": [months[0], months[-1]],
                   "gain": _f(top.gain), "wape_seasonal_naive_all_origins": _f(top.wape_seasonal_naive), "wape_final_all_origins": _f(top.wape_final),
                   "clean_units_all_origins": _f(top.units)},
        "history": _records(h_cols), "history_stats": history_stats, "origin": origin,
        "backtest": {"origin": origin, "rows": _records(bt_rows), "clean_rows": int(len(cl)), "models": models,
                     "inside_p10_p90": int(inside.sum()), "coverage_in_origin": _f(inside.mean()) if len(cl) else None},
        "explanation": expl, "forecast": forecast, "forecast_rows": _records(f_tbl), "action": action,
    }


def _action(sku: str, reg: str, fam: str, ff: pd.DataFrame, cycle_k: int | None = None) -> dict:
    """Planner action: the stored plan_actions row when the series is in it, otherwise a rule on the forecast."""
    key = f"{sku} | {reg}"
    pa = pd.read_parquet(REV / "plan_actions.parquet") if (REV / "plan_actions.parquet").exists() else pd.DataFrame()
    stored = pa[pa.series == key] if len(pa) and "series" in pa else pd.DataFrame()
    ctx = pd.read_parquet(REV / "plan_filter_context.parquet") if (REV / "plan_filter_context.parquet").exists() else pd.DataFrame()
    fam_rel = ctx[(ctx.dimension == "Family_Code") & (ctx.key == fam)]
    reg_rel = ctx[(ctx.dimension == "Region") & (ctx.key == reg)]
    sc = pd.read_parquet(OUT / "scorecard.parquet").set_index("candidate").loc["sprint 3 final (ensemble)"]
    o = ff[ff.expected_order_month].head(3)
    nxt = [{"Date": r.Date, "p10": _f(r.p10), "p50": _f(r.p50), "p90": _f(r.p90), "gap_p90_minus_p50": _f(r.p90 - r.p50),
            "p_order": _f(r.p_order)} for r in o.itertuples()]
    quiet = ff[~ff.expected_order_month]
    a = {
        "source": "outputs/review/plan_actions.parquet" if len(stored) else "rule on outputs/forecast_full.parquet (the series is not in plan_actions.parquet)",
        "in_plan_actions": bool(len(stored)),
        "stored": _records(stored)[0] if len(stored) else None,
        "next_order_months": nxt,
        "months_without_expected_order": int(len(quiet)),
        "max_p_order_in_those_months": _f(quiet.p_order.max()) if len(quiet) else None,
        "family_backtest_wape": _f(fam_rel.backtest_wape_clean.iloc[0]) if len(fam_rel) else None,
        "family_reliability": fam_rel.reliability.iloc[0] if len(fam_rel) else None,
        "region_backtest_wape": _f(reg_rel.backtest_wape_clean.iloc[0]) if len(reg_rel) else None,
        "region_reliability": reg_rel.reliability.iloc[0] if len(reg_rel) else None,
        "cost_p50_r4": _f(sc.cost_p50_r4), "cost_p90_r4": _f(sc.cost_p90_r4),
        "rule_text": ("Rule: plan to P50 in every month, because an order is expected in every month (p_order is at or above the threshold throughout); "
                      "hold the gap between P90 and P50 of the next three months as flexible cover, and when a month's actual lands outside P10 to P90, review the level before the next planning run."
                      if cycle_k == 1 else
                      "Rule: plan to P50 in each month where an order is expected (p_order at or above the threshold); plan nothing in the other months; "
                      "hold the gap between P90 and P50 of the next order month as flexible cover, to be released when the customer's order arrives."),
    }
    return a


# ------------------------------------------------------------------ render
def _u(v, nd=0) -> str:
    return "" if v is None else f"{v:,.{nd}f}"


def _p(v, nd=1) -> str:
    return "" if v is None else f"{100 * v:.{nd}f}%"


def _w(v) -> str:
    return "" if v is None else f"{v:.3f}"


def _t(df: pd.DataFrame, cols: list[str], names: dict | None = None) -> str:
    names = names or {}
    lines = ["| " + " | ".join(names.get(c, c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for r in df[cols].itertuples(index=False):
        lines.append("| " + " | ".join("" if (v is None or (isinstance(v, float) and v != v)) else str(v).replace("|", "/") for v in r) + " |")
    return "\n".join(lines)


def render() -> str:
    d = json.load(open(CASE_JSON))
    c, s, pr = d["constants"], d["series"], d["problem"]
    key = f"{s['sku']} | {s['region']}"
    lines: list[str] = []
    w = lines.append
    w("# Worked case studies: two series from raw shipments to a planner action")
    w("")
    w("Generated by `celeris.case_study.render()` from `outputs/review/case_study.json`; do not edit by hand. "
      "Every number below comes from that file, which `celeris.case_study.run()` computes from "
      "`data/clean/demand_panel.parquet`, `outputs/backtest_predictions.parquet`, `outputs/forecast_full.parquet` and "
      "`outputs/review/plan_actions.parquet`.")
    w("")
    w("Terms used here. **Unconstrained demand** is what the customer asked for, whether or not we could ship it. "
      "A **stockout month** is a month where we shipped less than was asked. The **order cycle** is how often the customer places "
      "orders (every month, every second month, or every third month). **Seasonal naive** forecasts a month with the same month "
      "from the latest year available. **WAPE** is the total absolute error divided by the total actual units, so large months count more. "
      "**P10, P50 and P90** are the low, middle and high cases: demand should fall below P10 about one month in ten and above P90 about one month in ten. "
      "A **backtest origin** is a past month from which we forecast the next "
      f"{c['horizon_months']} months using only data up to that month, then compare with what happened. "
      "**p_order** is the model's probability that the customer orders in a month.")
    w("")
    mdl1 = {m_["model"]: m_ for m_ in d["backtest"]["models"]}
    n_s, n_d, n_f = mdl1["seasonal_naive_shipped"], mdl1["seasonal_naive"], mdl1["hybrid"]
    w("Two series are used. Case 1 is about the data: demand reconstruction fixes the shipment-based error. Case 2 is about the model: what the ensemble adds "
      "on a typical series. Each is picked by a fixed rule stated before any forecast was looked at.")
    w("")
    w(f"## Case 1: {key}, demand reconstruction fixes the shipment-based error")
    w("")
    w(f"Lead result. Seasonal naive on recorded shipments scores WAPE {_w(n_s['wape_origin'])} for this series at origin {d['origin']}; the same method on reconstructed demand scores {_w(n_d['wape_origin'])} "
      f"(over all {c['backtest_origins']} origins: {_w(n_s['wape_all_origins'])} on shipments, {_w(n_d['wape_all_origins'])} on demand). The only change is the input: the stockout months are no longer read as low demand. "
      + (f"On this series the final ensemble ({_w(n_f['wape_origin'])} at origin {d['origin']}, {_w(n_f['wape_all_origins'])} over all origins) does not beat seasonal naive on reconstructed demand. "
         f"Its gain is over many series, not on this one (see Case 2 and the pooled figures below)."
         if n_f["wape_origin"] >= n_d["wape_origin"] else
         f"The final ensemble ({_w(n_f['wape_origin'])}) is lower again."))
    w("")
    w("### Why this series")
    w("")
    r = d["rule"]
    w(f"The series is picked by a fixed rule, not by how well or badly any model did on it. The rule keeps series that order every second or third month "
      f"(cycle {c['cycle_ks'][0]} or {c['cycle_ks'][1]}), have at least one stockout month in the last {c['window_months']} months, "
      f"have at least {c['min_units']:,} units of demand in those {c['window_months']} months, are active in the forecast and have rows at all "
      f"{c['backtest_origins']} backtest origins. Of those, it takes the one with the most units not shipped in the window (reconstructed demand minus shipments).")
    w("")
    f = r["funnel"]
    fun = pd.DataFrame([
        {"step": f"series with panel rows in the last {c['window_months']} months", "series": f["series_in_panel"]},
        {"step": "history up to the last month", "series": f["history_to_last_month"]},
        {"step": f"order cycle {c['cycle_ks'][0]} or {c['cycle_ks'][1]}", "series": f["cycle_2_or_3"]},
        {"step": "a stockout month in the window", "series": f["with_stockout_in_window"]},
        {"step": f"at least {c['min_units']:,} units of demand in the window", "series": f["with_min_units"]},
        {"step": f"active in the forecast, rows at all {c['backtest_origins']} origins", "series": f["active_and_all_origins"]}])
    fun["series"] = fun.series.map(_u)
    w(_t(fun, ["step", "series"]))
    w("")
    top = pd.DataFrame(r["ranked_top"])
    top["series"] = top.SKU_ID + " | " + top.Region
    top["unshipped_units"] = top.unshipped_units.map(_u)
    top["window_demand"] = top.window_demand.map(_u)
    w("The five series at the top of the ranking (the first is the one used):")
    w("")
    w(_t(top, ["series", "unshipped_units", "stockout_months", "window_demand", "cycle_k"],
         {"unshipped_units": "units not shipped, window", "stockout_months": "stockout months", "window_demand": "demand, window", "cycle_k": "order cycle (months)"}))
    w("")
    w(f"Series: **{key}**, {s['description']} (family {s['family']}, {s['powertrain']} powertrain, {s['channel']} channel), "
      f"customer {s['customer']}. History runs from {pr['first_month']} to {pr['last_month']}.")
    w("")
    w("### Step 1: raw shipments by month")
    w("")
    w(f"Last {c['window_months']} months ({s['window'][0]} to {s['window'][1]}). `shipments` is the units shipped after the data repairs "
      f"(`Units_Sold` in the demand panel); `demand` is the reconstructed unconstrained demand; `difference` is demand minus shipments; "
      f"`flag` is `demand_flag`; `order month` says whether the month falls on the customer's order pattern.")
    w("")
    h = pd.DataFrame(d["history"])
    h["shipments"] = h.shipments.map(_u)
    h["demand"] = h.demand.map(_u)
    h["difference"] = h.difference.map(lambda v: _u(v) if v else "")
    h["order_month"] = h.order_month.map(lambda v: "yes" if v else "no")
    w(_t(h, ["Date", "shipments", "demand", "difference", "demand_flag", "order_month"],
         {"demand_flag": "flag", "order_month": "order month"}))
    w("")
    w("### Step 2: the problem")
    w("")
    w(f"- Order cycle: the series orders every {pr['cycle_k']} months. In the window, {pr['order_months_in_window']} of {pr['months_in_window']} months had shipments "
      f"and {pr['zero_months_in_window']} months were real zero months (no order, not missing data).")
    w(f"- Stockouts: {pr['stockout_months']} months in the window are stockout months ({pr['listed_months']} listed in the stockout file, "
      f"{pr['estimated_months']} estimated by the reconstruction). Over the whole history the series has {pr['stockouts_in_all_history']} such months.")
    w(f"- Over the window we shipped {_u(pr['window_shipments'])} units against {_u(pr['window_demand'])} units of demand, so {_u(pr['unshipped_units_in_window'])} units "
      f"({_p(pr['unshipped_share_of_shipments'])} of shipments) were never shipped. In the stockout months we shipped {_u(pr['stockout_month_shortfall'])} units less than was asked; "
      f"{_u(pr['shipped_late_as_backorders'])} units of that shipped later as backorders, in months where the file shows a shipment but no new request.")
    w(f"- Unit repairs inside the window: {pr['unit_repairs_in_window']} months.")
    w("")
    w("The stockout months, with the stockout file's own numbers where it lists them:")
    w("")
    so = pd.DataFrame(d["stockouts"])
    for c_ in ["Requested_Units", "Shipped_Units", "Backordered_Units", "shipments", "demand"]:
        so[c_] = so[c_].map(lambda v: _u(v) if v is not None else "")
    w(_t(so, ["Date", "flag", "Requested_Units", "Shipped_Units", "Backordered_Units", "shipments", "demand", "reason"],
         {"Requested_Units": "requested", "Shipped_Units": "shipped (file)", "Backordered_Units": "backordered", "shipments": "shipments (panel)", "demand": "reconstructed demand"}))
    w("")
    w("### Step 3: the reconstructed demand")
    w("")
    w("In a listed month the reconstruction uses the requested units from the stockout file. Units that were backordered and shipped in a later month "
      "are counted as demand only in the month they were requested, so the later shipment adds nothing and is not counted twice (a negative `difference`). "
      "In an unlisted month it estimates demand from the shipments and the month's fill rate. The `demand` and `difference` columns of the first table are the result: "
      "the difference is empty in every month that was neither a stockout nor a backorder shipment.")
    w("")
    w("### Step 4: what seasonal naive forecasts, against the actual")
    w("")
    oc = pd.DataFrame(d["origin_choice"])
    best = oc[oc.origin == d["origin"]].iloc[0]
    w(f"Seasonal naive copies the {d['backtest']['seasonal_naive_rule']} ({c['naive_lag_months']} months back, or {c['naive_lag_months_long']} months back for forecast months {c['naive_long_from_h']} to {c['horizon_months']}). The origin shown is {d['origin']}: "
      f"it has the most target months ({int(best.target_months_with_stockout_source)}) whose source month was a stockout month, among the {c['backtest_origins']} origins (ties go to the latest). "
      f"All origins, so the choice can be checked:")
    w("")
    oc2 = oc.copy()
    for m in MODELS:
        oc2[f"wape_{m}"] = oc2[f"wape_{m}"].map(_w)
    w(_t(oc2, ["origin", "clean_rows", "target_months_with_stockout_source"] + [f"wape_{m}" for m in MODELS],
         {"clean_rows": "clean rows", "target_months_with_stockout_source": "target months with a stockout source month",
          **{f"wape_{m}": f"WAPE {MODEL_NAME[m]}" for m in MODELS}}))
    w("")
    w(f"Forecasts made at origin {d['origin']} against the actual (`y`, unconstrained demand). `clean` means the target month was read straight from the raw file "
      f"with no reconstruction; scores use clean rows only. `source month` is the month seasonal naive copied.")
    w("")
    b = pd.DataFrame(d["backtest"]["rows"])
    for m in ["y", "seasonal_naive_shipped", "seasonal_naive", "cycle", "generative", "hybrid", "p10", "p90"]:
        b[m] = b[m].map(_u)
    b["p_order"] = b.p_order.map(_w)
    b["clean"] = b.clean.map(lambda v: "yes" if v else "no")
    w(_t(b, ["Date", "h", "source_month", "source_flag", "y", "seasonal_naive_shipped", "seasonal_naive", "cycle", "generative", "hybrid", "p10", "p90", "p_order", "clean"],
         {"h": "months ahead", "source_month": "source month", "source_flag": "source month flag", "y": "actual",
          "seasonal_naive_shipped": "naive (shipments)", "seasonal_naive": "naive (demand)", "cycle": "order-cycle", "generative": "generative", "hybrid": "final"}))
    w("")
    w(f"Row WAPE on this series, clean rows ({d['backtest']['clean_rows']} rows at origin {d['origin']}; all {c['backtest_origins']} origins pooled in the last two columns). Bias is (forecast minus actual) divided by actual.")
    w("")
    mt = pd.DataFrame(d["backtest"]["models"])
    for m_ in ["wape_origin", "bias_origin", "wape_all_origins", "bias_all_origins"]:
        mt[m_] = mt[m_].map(_w)
    w(_t(mt, ["label", "wape_origin", "bias_origin", "wape_all_origins", "bias_all_origins"],
         {"label": "model", "wape_origin": f"WAPE, origin {d['origin']}", "bias_origin": f"bias, origin {d['origin']}",
          "wape_all_origins": "WAPE, all origins", "bias_all_origins": "bias, all origins"}))
    w("")
    ms = d["backtest"]["largest_naive_miss"]
    mdl = {m_["model"]: m_ for m_ in d["backtest"]["models"]}
    w(f"The largest miss of seasonal naive on recorded shipments at this origin is {ms['Date']}: it copied {ms['source_month']} (a {ms['source_flag'].replace('_', ' ')} month, {_u(ms['naive_shipments'])} units shipped) "
      f"and forecast {_u(ms['naive_shipments'])}; the actual was {_u(ms['actual'])}, an error of {_u(ms['error_naive_shipments'])} units. Seasonal naive on reconstructed demand forecast {_u(ms['naive_demand'])} "
      f"(error {_u(ms['error_naive_demand'])}) and the final ensemble {_u(ms['final'])} (error {_u(ms['error_final'])}).")
    w("")
    fin, sn = mdl["hybrid"]["wape_origin"], mdl["seasonal_naive"]["wape_origin"]
    w("Reading the table: the reconstruction removes the shipments-based miss above. " +
      (f"On this series at this origin the final ensemble (WAPE {_w(fin)}) does not beat seasonal naive on reconstructed demand (WAPE {_w(sn)}); the ensemble's gains show over many series, not on every one."
       if fin >= sn else
       f"The final ensemble (WAPE {_w(fin)}) also beats seasonal naive on reconstructed demand (WAPE {_w(sn)}) at this origin."))
    w("")
    cx = d["context"]
    w(f"Coverage: {d['backtest']['inside_p10_p90']} of the {d['backtest']['clean_rows']} clean months at this origin fell inside [P10, P90] "
      f"({_p(d['backtest']['coverage_in_origin'])}; the target for a P10 to P90 range is {_p(c['nominal_coverage'], 0)}). One series cannot confirm calibration; the pooled figures are in `docs/generated/VALIDATION.md`.")
    w("")
    w(f"How typical is this series? Across the {cx['pool_series']} series that pass the selection rules (all clean backtest rows, {cx['pool_clean_rows']:,} rows), "
      f"row WAPE is " + ", ".join(f"{MODEL_NAME[m]} {_w(cx['pool_wape'][m])}" for m in MODELS) +
      f". The final ensemble has the lower WAPE than seasonal naive on {cx['pool_series_final_beats_snaive']} of {cx['pool_series_scored']} of those series. "
      "This is a worked example, not evidence of accuracy.")
    w("")
    w("### Step 5: the forecast with its range")
    w("")
    fr = pd.DataFrame(d["forecast_rows"])
    for m in ["p10", "p50", "p90"]:
        fr[m] = fr[m].map(lambda v: _u(v, 1))
    fr["p_order"] = fr.p_order.map(_w)
    fr["expected_order_month"] = fr.expected_order_month.map(lambda v: "yes" if v else "no")
    w(_t(fr, ["Date", "h", "p10", "p50", "p90", "point_forecast", "p_order", "expected_order_month", "series_status"],
         {"h": "months ahead", "point_forecast": "submitted units", "expected_order_month": "order expected", "series_status": "status"}))
    w("")
    fo = d["forecast"]
    w(f"Over the {fo['rows']} forecast months the P50 adds to {_u(fo['p50_sum_19m'], 1)} units ({_u(fo['point_sum_19m'])} submitted, rounded per month); "
      f"an order is expected in {fo['expected_order_months']} of them. P10 and P90 are per-month cases and do not add across months. "
      f"The first {c['first_months']} forecast months total {_u(fo['p50_sum_first12'], 1)} units at P50 against {_u(fo['history_demand_last12'])} units of reconstructed demand in the last {c['first_months']} months ({fo['change_vs_last12']:+.1%}).")
    w("")
    a = d["action"]
    w("### Step 6: the planner action")
    w("")
    if a["in_plan_actions"]:
        st = a["stored"]
        w(f"This series is in `outputs/review/plan_actions.parquet`: risk type {st['risk_type']}, owner {st['owner']}, confidence {st['confidence']} ({st['confidence_basis']}). "
          f"Suggested action: {st['suggested_action']}.")
        w("")
    else:
        w(f"This series is not in `outputs/review/plan_actions.parquet`, which lists only exceptions, so the action comes from a rule on the forecast. {a['rule_text']}")
        w("")
    nx = pd.DataFrame(a["next_order_months"])
    for m in ["p10", "p50", "p90", "gap_p90_minus_p50"]:
        nx[m] = nx[m].map(lambda v: _u(v, 1))
    nx["p_order"] = nx.p_order.map(_w)
    w("The next expected order months:")
    w("")
    w(_t(nx, ["Date", "p10", "p50", "p90", "gap_p90_minus_p50", "p_order"], {"gap_p90_minus_p50": "P90 minus P50 (flexible cover)"}))
    w("")
    w(f"In the other {a['months_without_expected_order']} forecast months the order probability is at most {_w(a['max_p_order_in_those_months'])}, "
      f"below the {c['order_threshold']} threshold, so no cover is planned for them. A planner who used recorded shipments would have read the stockout months as lower demand: "
      f"over the window that is {_u(pr['unshipped_units_in_window'])} units, {_p(pr['unshipped_share_of_shipments'])} of shipments, and it would have copied the shipped figure into the next year.")
    w("")
    w(f"How far to trust it: family {s['family']} backtest WAPE {_w(a['family_backtest_wape'])} ({a['family_reliability']}), region {s['region']} {_w(a['region_backtest_wape'])} ({a['region_reliability']}) "
      f"(`outputs/review/plan_filter_context.parquet`). On the whole backtest, planning to P90 instead of P50 costs {_w(a['cost_p90_r4'])} against {_w(a['cost_p50_r4'])} per unit of demand "
      f"when a missing unit costs {c['shortage_ratio']} times a surplus unit (`outputs/scorecard.parquet`, columns cost_p90_r4 and cost_p50_r4), "
      "but that is a portfolio figure, not a result for this series.")
    w("")
    w(_render_case2(d))
    CASE_DOC.write_text("\n".join(lines))
    return str(CASE_DOC)


def _render_case2(d: dict) -> str:
    c = d["constants"]
    k = d["case_2"]
    s, hs, r, bt, ex, fo, a = k["series"], k["history_stats"], k["rule"], k["backtest"], k["explanation"], k["forecast"], k["action"]
    key = f"{s['sku']} | {s['region']}"
    mdl = {m_["model"]: m_ for m_ in bt["models"]}
    lines: list[str] = []
    w = lines.append
    w(f"## Case 2: {key}, what the model adds on a typical series")
    w("")
    w("### Why this series")
    w("")
    w(f"The rule: {r['text'][0].lower()}{r['text'][1:]} Of the {r['series_with_clean_rows']:,} series with clean backtest rows, {r['series_at_all_origins']:,} have them at all {c['backtest_origins']} origins. "
      f"The final ensemble has the lower WAPE than seasonal naive on {r['series_final_beats_snaive']:,} of those. The median gain is {_w(r['median_gain'])}. "
      "The five series nearest the median (the first is the one used):")
    w("")
    top = pd.DataFrame(r["ranked_top"])
    top["series"] = top.SKU_ID + " | " + top.Region
    top["gain"] = top.gain.map(_w)
    top["distance_to_median"] = top.distance_to_median.map(lambda v: f"{v:.5f}")
    top["units"] = top.units.map(_u)
    w(_t(top, ["series", "gain", "distance_to_median", "units"], {"gain": "gain over seasonal naive (WAPE points)", "distance_to_median": "distance to median gain", "units": "clean units, all origins"}))
    w("")
    w(f"Series: **{key}**, {s['description']} (family {s['family']}, {s['powertrain']} powertrain, {s['channel']} channel), customer {s['customer']}. "
      f"History runs from {hs['first_month']} to {hs['last_month']}. Over all {c['backtest_origins']} origins its WAPE is {_w(s['wape_seasonal_naive_all_origins'])} for seasonal naive and "
      f"{_w(s['wape_final_all_origins'])} for the final ensemble, a gain of {_w(s['gain'])}.")
    w("")
    w("### History")
    w("")
    w(f"The series orders every {'month' if hs['cycle_k'] == 1 else str(hs['cycle_k']) + ' months'}; in the last {hs['months_in_window']} months, {hs['order_months_in_window']} months had shipments, "
      f"{hs['zero_months_in_window']} were zero months and {hs['stockout_months_in_window']} were stockout months, so shipments and reconstructed demand are the same numbers. "
      f"Over the last {c['first_months']} months demand averaged {_u(hs['monthly_mean_last12'], 1)} units a month, between {_u(hs['monthly_min_last12'])} and {_u(hs['monthly_max_last12'])}.")
    w("")
    h = pd.DataFrame(k["history"])
    h["shipments"] = h.shipments.map(_u)
    h["demand"] = h.demand.map(_u)
    h["difference"] = h.difference.map(lambda v: _u(v) if v else "")
    w(_t(h, ["Date", "shipments", "demand", "difference", "demand_flag"], {"demand_flag": "flag"}))
    w("")
    w(f"### Backtest at the most recent origin ({bt['origin']})")
    w("")
    w(f"Forecasts made at origin {bt['origin']} against the actual (`y`). Scores use clean rows ({bt['clean_rows']} of the {c['horizon_months']} months). `source month` is the month seasonal naive copied.")
    w("")
    b = pd.DataFrame(bt["rows"])
    for m in ["y", "seasonal_naive", "cycle", "generative", "hybrid", "p10", "p90"]:
        b[m] = b[m].map(_u)
    b["p_order"] = b.p_order.map(_w)
    b["clean"] = b.clean.map(lambda v: "yes" if v else "no")
    w(_t(b, ["Date", "h", "source_month", "y", "seasonal_naive", "cycle", "generative", "hybrid", "p10", "p90", "p_order", "clean"],
         {"h": "months ahead", "source_month": "source month", "y": "actual", "seasonal_naive": "seasonal naive", "cycle": "order-cycle", "generative": "generative", "hybrid": "final"}))
    w("")
    mt = pd.DataFrame(bt["models"])
    for m_ in ["wape_origin", "bias_origin", "wape_all_origins", "bias_all_origins"]:
        mt[m_] = mt[m_].map(_w)
    w(_t(mt, ["label", "wape_origin", "bias_origin", "wape_all_origins", "bias_all_origins"],
         {"label": "model", "wape_origin": f"WAPE, origin {bt['origin']}", "bias_origin": f"bias, origin {bt['origin']}",
          "wape_all_origins": "WAPE, all origins", "bias_all_origins": "bias, all origins"}))
    w("")
    w(f"{bt['inside_p10_p90']} of the {bt['clean_rows']} clean months fell inside [P10, P90] ({_p(bt['coverage_in_origin'])}; the target is {_p(c['nominal_coverage'], 0)}).")
    w("")
    g = ex["largest_gain_month"]
    f_, n_ = mdl["hybrid"], mdl["seasonal_naive"]
    w("### What the model added")
    w("")
    w(f"At origin {bt['origin']} the final ensemble has WAPE {_w(f_['wape_origin'])} against {_w(n_['wape_origin'])} for seasonal naive, and it is closer to the actual in "
      f"{ex['months_final_closer']} of the {ex['clean_months']} clean months (seasonal naive is closer in {ex['months_naive_closer']}).")
    w("")
    w(f"- **It does not repeat a one-off month.** For {g['Date']}, seasonal naive copied {g['source_month']}, a month with {_u(g['naive'])} units; the actual was {_u(g['actual'])} and the ensemble forecast {_u(g['final'])}. "
      f"That one month is {_p(g['share_of_naive_error'])} of seasonal naive's total error at this origin (error {_u(g['error_naive'])} units against {_u(g['error_final'])} for the ensemble). "
      f"Without that month the two WAPEs are {_w(ex['wape_without_that_month']['seasonal_naive'])} for seasonal naive and {_w(ex['wape_without_that_month']['final'])} for the ensemble"
      + (", so the gain does not rest on that month alone." if ex["wape_without_that_month"]["final"] < ex["wape_without_that_month"]["seasonal_naive"] else ", so the gain rests on that month.") )
    w(f"- **It gets the level right.** Over the {ex['clean_months']} clean months the actual total is {_u(ex['actual_units'])} units; the ensemble forecast {_u(ex['final_units'])} and seasonal naive {_u(ex['naive_units'])} "
      f"(bias {_p(mdl['hybrid']['bias_origin'])} against {_p(mdl['seasonal_naive']['bias_origin'])}). Seasonal naive moves between {_u(ex['naive_range'][0])} and {_u(ex['naive_range'][1])} units a month, "
      f"the ensemble between {_u(ex['final_range'][0])} and {_u(ex['final_range'][1])}, while the actual ranged from {_u(ex['actual_range'][0])} to {_u(ex['actual_range'][1])}.")
    if hs["cycle_k"] == 1:
        w(f"- **Order timing is not the issue here.** The series orders every month and the actual was zero in {ex['months_with_no_actual_order']} of the {ex['clean_months']} months, "
          f"so there was no timing to get wrong; the ensemble keeps p_order near 1 in every month.")
    else:
        w(f"- **Order timing.** The actual was zero in {ex['months_with_no_actual_order']} of the {ex['clean_months']} months; seasonal naive put {_u(ex['naive_units_in_no_order_months'])} units into them and the ensemble {_u(ex['final_units_in_no_order_months'])}.")
    m_ = ex["largest_final_miss"]
    w(f"- **What it does not do.** It cannot predict the swings. Its largest miss is {m_['Date']}: actual {_u(m_['actual'])}, ensemble {_u(m_['final'])} (error {_u(m_['error_final'])} units), "
      f"where seasonal naive forecast {_u(m_['naive'])} (error {_u(m_['error_naive'])}). The ensemble stays close to the series level and the P10 to P90 range carries the swings.")
    w("")
    w("### The forecast with its range")
    w("")
    fr = pd.DataFrame(k["forecast_rows"])
    for m in ["p10", "p50", "p90"]:
        fr[m] = fr[m].map(lambda v: _u(v, 1))
    fr["p_order"] = fr.p_order.map(_w)
    fr["expected_order_month"] = fr.expected_order_month.map(lambda v: "yes" if v else "no")
    w(_t(fr, ["Date", "h", "p10", "p50", "p90", "point_forecast", "p_order", "expected_order_month", "series_status"],
         {"h": "months ahead", "point_forecast": "submitted units", "expected_order_month": "order expected", "series_status": "status"}))
    w("")
    w(f"Over the {fo['rows']} forecast months the P50 adds to {_u(fo['p50_sum_19m'], 1)} units; an order is expected in {fo['expected_order_months']} of them (p_order is at least {_w(fo['min_p_order'])} in every month). "
      f"The first {c['first_months']} months total {_u(fo['p50_sum_first12'], 1)} units at P50 against {_u(fo['history_demand_last12'])} units of demand in the last {c['first_months']} months ({fo['change_vs_last12']:+.1%}).")
    w("")
    w("### The planner action")
    w("")
    w(f"This series is not in `outputs/review/plan_actions.parquet`, which lists only exceptions, so the action comes from a rule on the forecast. {a['rule_text']}")
    w("")
    nx = pd.DataFrame(a["next_order_months"])
    for m in ["p10", "p50", "p90", "gap_p90_minus_p50"]:
        nx[m] = nx[m].map(lambda v: _u(v, 1))
    nx["p_order"] = nx.p_order.map(_w)
    w(_t(nx, ["Date", "p10", "p50", "p90", "gap_p90_minus_p50", "p_order"], {"gap_p90_minus_p50": "P90 minus P50 (flexible cover)"}))
    w("")
    w(f"How far to trust it: family {s['family']} backtest WAPE {_w(a['family_backtest_wape'])} ({a['family_reliability']}), region {s['region']} {_w(a['region_backtest_wape'])} ({a['region_reliability']}) "
      "(`outputs/review/plan_filter_context.parquet`). One series is a worked example, not evidence of accuracy; the pooled figures are in `docs/generated/VALIDATION.md`.")
    w("")
    return "\n".join(lines)


#WALK#

# ------------------------------------------------------------------ walkthrough
# Minutes per section: the plan in critique item 8.5 (a time budget, not a result). The total is computed.
WALK_PLAN = [("The business problem, with the case study's raw-shipment failure", 1.0),
             ("Data fixes and the target taxonomy", 1.5),
             ("Reconstructed demand and customer order cycles", 1.5),
             ("The model, explained through the same example", 2.0),
             ("Validation: baseline, horizon, bias, ranges", 1.5),
             ("Live dashboard: from outlook to an exception action", 2.0),
             ("Business impact and open assumptions", 0.5)]


COST_COL = "cost_p50_r4"


def _j(rel: str):
    return json.load(open(OUT / rel))


def _pq(rel: str) -> pd.DataFrame:
    return pd.read_parquet(OUT / rel)


def _md_table(df: pd.DataFrame) -> str:
    return _t(df, list(df.columns))


SPOKEN_HEAD = "## Spoken part"
APPENDIX_HEAD = "## Appendix"
SPOKEN_WORDS = (1300, 1500)


def spoken_word_count(text: str) -> int:
    """Words a presenter reads aloud: the text between the spoken-part and appendix headings, without headings,
    table rows and blockquote notes (sources, generation note)."""
    body = text.split(SPOKEN_HEAD, 1)[1].split(APPENDIX_HEAD, 1)[0]
    n = 0
    for line in body.splitlines():
        t = line.strip()
        if not t or t.startswith(("#", "|", ">")):
            continue
        n += len(re.sub(r"[*`]", "", t).split())
    return n


def render_walkthrough() -> str:
    """docs/WALKTHROUGH.md: a spoken part (about ten minutes) followed by an appendix. Every number is read from the stored file named beside it."""
    cs = json.load(open(CASE_JSON))
    c2 = cs["case_2"]
    fchk, plan, val, dq = _j("forecast_checks.json"), _j("review/plan_summary.json"), _j("review/val_summary.json"), _j("data_quality_report.json")
    dat = _j("review/data_summary.json")
    land = plan["landing"]
    sc = _pq("scorecard.parquet").set_index("candidate")
    fin, nai, cyc = sc.loc["sprint 3 final (ensemble)"], sc.loc["seasonal naive"], sc.loc["order-cycle model"]
    hd = val["headline"]
    ratio = int(COST_COL.split("_r")[1])
    ff = _pq("forecast_full.parquet")
    k = cs["constants"]
    sk, so, ms = cs["series"], cs["stockouts"][0], cs["backtest"]["largest_naive_miss"]
    m1 = {m_["model"]: m_ for m_ in cs["backtest"]["models"]}
    s2, ex, b2, f2, a2 = c2["series"], c2["explanation"], c2["backtest"], c2["forecast"], c2["action"]
    m2 = {m_["model"]: m_ for m_ in b2["models"]}
    g2 = ex["largest_gain_month"]
    miss2 = ex["largest_final_miss"]
    nm = land["next_month"]
    f1 = cs["rule"]["funnel"]
    dm = lambda v: f"${v:,.0f}"
    # data
    neg, rep, cu, rs = dat["negatives"], dat["unit_repairs"], dat["customers"], dat["restated"]
    sm = dq["summary"]
    uv = _j("unconstrained_validation.json")
    prof = _pq("dashboard/sku_profile.parquet")
    kc = prof.cycle_k.value_counts()
    reg = _pq("anomaly_register.parquet")
    # validation
    sg = _pq("review/val_segments.parquet")
    hb = sg[(sg.dimension == "h_bucket") & (sg.subset == "all origins")][["segment", "wape_final", "wape_snaive", "bias_final"]].copy()
    below = bool((hb.wape_final < hb.wape_snaive).all())
    abc = sg[(sg.dimension == "abc") & (sg.subset == "all origins")][["segment", "share_units", "wape_final", "wape_snaive"]].copy()
    loo = _pq("review/val_loo_origin.parquet")
    iw = _pq("review/val_interval_width.parquet")
    iw = iw[(iw.dimension == "all") & (iw.segment == "all clean rows")].set_index("model")
    fi, nv = iw.iloc[0], iw[iw.index.str.startswith("naive: seasonal")].iloc[0]
    sv = _pq("review/val_series_vs_snaive.parquet").iloc[0]
    rg = _pq("backtest_segments.parquet")
    rg = rg[(rg.subset == "clean") & (rg.model == "hybrid") & (rg.segment_type == "Region")].sort_values("wape")
    worst = rg.iloc[-1]
    bp = [r for r in val["item_31"]["blend_pick"] if r["variant"] == "with_rules"][0]
    grid = _pq("review/val_blend_grid.parquet")
    grid = grid[(grid.pipeline == "with_rules") & (grid.subset == "all") & (grid.w >= 0.3 - 1e-9) & (grid.w <= 0.7 + 1e-9)]
    td = _pq("interval_top_decile.parquet").groupby(["subset", "version"])[["coverage_80", "width_rel", "pinball_p10", "pinball_p90"]].mean()
    td["pinball_sum"] = td.pinball_p10 + td.pinball_p90
    tcal = _j("interval_calibration.json")
    # launches and EV
    lp = _pq("review/val_launch_pairs.parquet")
    lp = lp[lp.level == "blend"]
    lh = _pq("review/val_launch_headline.parquet").set_index("headline")
    repl = lh.loc["replacement pairs, blended level (leave-one-pair-out)"]
    cold = lh.loc["cold-start launches inside a backtest window (all origins)"]
    evs = _j("ev_switch.json")
    evp = plan["ev_scenarios"]["p90_cover"]
    pi = fchk["price_increases_assumed"]
    tx1 = land["top_exceptions"][0]
    br = land["backtest_reliability"]
    fcx = plan["filter_context"]
    tx0 = _pq("review/data_taxonomy.parquet").set_index("situation")
    t_zero = tx0.loc["observed zero month (no order that month)"]
    t_list = tx0.loc["listed stockout"]
    lost = uv["lost_demand_units"]
    nx1 = cs["action"]["next_order_months"][0]
    nx2 = a2["next_order_months"][0]

    S: list[str] = []
    s_ = S.append
    # ------------------------------------------------------------ spoken part
    sec_no = [0]

    def sec(title_i: int, paras: list[str], sources: str):
        n, m = WALK_PLAN[title_i]
        s_(f"### {title_i + 1}. {n} ({m:g} min)")
        s_("")
        for p_ in paras:
            s_(p_)
            s_("")
        s_(f"> Sources: {sources}")
        s_("")

    sec(0, [
        f"We forecast {fchk['rows']:,} SKU-region-month rows for the next {k['horizon_months']} months, {land['forecast_window'][0]} to {land['forecast_window'][1]}. "
        f"That is {fchk['units_total_p50']:,.0f} units as rounded point forecasts ({ff.p50.sum():,.0f} as a P50 sum). Three numbers tell you whether to trust it, and each comes with the simplest baseline next to it. "
        "The baseline is seasonal naive: repeat the same month from last year.",
        f"First, bias: total forecast minus total actual, as a share of the actual. It is {fin.bias:+.2%} for us and {nai.bias:+.2%} for the baseline. "
        f"Second, row WAPE: the absolute error on every series and month, added up, divided by the actual units. It is {hd['wape']:.3f} against {hd['wape_snaive']:.3f}. "
        f"Third, planning cost: a surplus unit costs 1 and a missing unit costs {ratio}. It is {fin[COST_COL]:.3f} against {nai[COST_COL]:.3f}. "
        f"All three are measured on past forecasts from {k['backtest_origins']} origins, against what customers asked for, not what we shipped. "
        "I will use two series: one for the data, one for the model.",
        f"One more point before the series. We quote demand, never shipments. The last 12 months of demand were {land['history_last12_demand_units']:,.0f} units; shipments were {land['history_last12_shipments_units']:,.0f}. "
        f"The first 12 forecast months are {land['forecast_p50_first12m_units']:,.0f} units, {land['change_vs_last12_demand']:+.1%} against that demand. "
        f"The forecast is not flat: November to January is {plan['forecast_yoy_nov_jan']['total']['yoy']:+.1%} on the same three months a year earlier. "
        "Some later months fall below the same month a year earlier, mainly because of end of life, the Orion shutdown, and P50 not carrying the 2026 high forward (a tested flat-level choice)."],
        "outputs/forecast_checks.json; outputs/scorecard.parquet; outputs/review/val_summary.json (headline); outputs/review/plan_summary.json (landing, forecast_yoy_nov_jan)")
    sec(1, [
        f"The raw file has {sm['train_raw_rows']:,} rows. After the fixes there are {sm['sales_clean_rows']:,} clean rows, one per date, SKU and region. "
        f"We fix errors: {neg['repaired_sign_fixed_in_panel']:,} negative rows, which were sign errors because the revenue was negative too; "
        f"{rep['repaired_rows_in_panel']['scale_fixed']:,} rows off by a factor of ten or a hundred; {rep['repaired_rows_in_panel']['recovered_from_revenue']:,} rows with missing units "
        f"recovered from revenue and price; and {rs['groups_with_changed_content']:,} restated duplicate groups, where we keep the latest load. "
        "Real events we do not fix. We model them. Each kind of month has its own treatment. "
        f"A month with no order is a true zero, not missing data: there are {t_zero.rows:,.0f} of them. A listed stockout month, {t_list.rows:,.0f} of them, shipped {t_list.units_shipped:,.0f} units "
        f"against {t_list.units_demand:,.0f} asked for. Those we reconstruct, not drop.",
        f"Case 1 is {sk['sku']} in {sk['region']}. In {so['Date']} the customer asked for {so['Requested_Units']:,.0f} units and we shipped {so['Shipped_Units']:,.0f}. "
        f"The shipment file says {so['Shipped_Units']:,.0f}. The customer's need was {so['Requested_Units']:,.0f}. "
        "If we treat the shipment as demand, we teach the forecast that this customer wants almost nothing."],
        "outputs/data_quality_report.json (summary); outputs/review/data_summary.json; outputs/review/data_taxonomy.parquet; outputs/review/case_study.json (stockouts)")
    sec(2, [
        f"So we rebuild demand. To test the rebuild, we hid {uv['n_hidden_rows']:,} stockout months where the request is known, rebuilt them, and compared. "
        f"Row error is {uv['methods'][uv['chosen']]['row_wape']:.3f} with the rebuild and {uv['methods']['no_correction']['row_wape']:.3f} with no correction. "
        f"Across the whole history, the rebuild finds {lost['listed_months_unmet_in_month']:,.0f} units unmet in listed stockout months and {lost['estimated_unlisted_months']:,.0f} in unlisted months, "
        f"after removing {lost['backorder_double_count_removed']:,.0f} units that would be counted twice.",
        f"Back to Case 1. Seasonal naive copied last year's month. For {ms['Date']} it copied {ms['source_month']}, a {ms['source_flag'].replace('_', ' ')} month, and forecast {ms['naive_shipments']:,.0f}. The actual was {ms['actual']:,.0f}. "
        f"Over the backtest at origin {cs['origin']}, seasonal naive on shipments has an error of {m1['seasonal_naive_shipped']['wape_origin']:.3f}. On rebuilt demand, the same method has {m1['seasonal_naive']['wape_origin']:.3f}. "
        "Same method, only the input changed. Rebuilding demand fixes the shipment error.",
        f"Now the honest part. On this series the full ensemble scores {m1['hybrid']['wape_origin']:.3f}, which does not beat seasonal naive on demand. "
        f"Its gain is over many series, not on every one: it has the lower error on {cs['context']['pool_series_final_beats_snaive']} of {cs['context']['pool_series_scored']} series that pass the Case 1 rules.",
        f"This customer also orders every {cs['problem']['cycle_k']} months. {f1['cycle_2_or_3']:,} of {f1['history_to_last_month']:,} series with current history order every second or third month, "
        f"so the model has to know when an order is due, not only how big it is."],
        "outputs/unconstrained_validation.json; outputs/review/case_study.json (backtest.models, rule.funnel, context)")
    sec(3, [
        f"Case 2 is the model story. We picked it by a rule, not by looking at results. For every series with clean rows at all {k['backtest_origins']} origins, take seasonal naive error minus ensemble error. "
        f"The median gain is {c2['rule']['median_gain']:.3f}. The ensemble beats seasonal naive on {c2['rule']['series_final_beats_snaive']:,} of {c2['rule']['series_at_all_origins']:,} such series. We pick the series nearest the median.",
        f"That is {s2['sku']} in {s2['region']}, {s2['description']}. It orders every month, around {c2['history_stats']['monthly_mean_last12']:.0f} units. "
        f"At the latest origin, {b2['origin']}, the error is {m2['seasonal_naive']['wape_origin']:.3f} for seasonal naive, {m2['cycle']['wape_origin']:.3f} for the order-cycle model, "
        f"{m2['generative']['wape_origin']:.3f} for the generative model, and {m2['hybrid']['wape_origin']:.3f} for the final ensemble. "
        "The generative model simulates how a customer orders many times and reads the middle and spread. The final forecast averages it with a tree model, half and half. "
        f"The gain over seasonal naive is {m2['seasonal_naive']['wape_origin'] - m2['hybrid']['wape_origin']:.3f} at this origin and {s2['gain']:.3f} over all {k['backtest_origins']} origins.",
        f"What did the ensemble add? In {g2['Date']} seasonal naive copied {g2['source_month']}, a month with {g2['naive']:.0f} units. The actual was {g2['actual']:.0f}; the ensemble said {g2['final']:.0f}. "
        f"That one month is {g2['share_of_naive_error']:.1%} of seasonal naive's error. It also holds the level: {ex['final_units']:.0f} units forecast against {ex['actual_units']:.0f} actual over {ex['clean_months']} months. "
        f"It does not predict swings. Its worst miss is {miss2['Date']}: actual {miss2['actual']:.0f}, forecast {miss2['final']:.0f}. "
        f"The range carries the swings: {b2['inside_p10_p90']} of {b2['clean_rows']} months landed inside P10 to P90.",
        f"Scores use only the {b2['clean_rows']} months read straight from the raw file. Next month: P10 {nx2['p10']:.1f}, P50 {nx2['p50']:.1f}, P90 {nx2['p90']:.1f}. "
        f"One choice to defend: the blend weight is {bp['current_choice'].replace('w=', '')}, the equal split. Picking on early origins would give {bp['picked_on_early'].replace('w=', '')}, "
        f"but {bp['current_choice'].replace('w=', '')} scores {bp['late_wape_current']:.4f} on the late origins against {bp['late_wape_picked']:.4f}, and the all-origin error stays between {grid['wape'].min():.4f} and {grid['wape'].max():.4f} from 0.3 to 0.7."],
        "outputs/review/case_study.json (case_2); outputs/review/val_summary.json (item_31); outputs/review/val_blend_grid.parquet")
    sec(4, [
        f"Drop any one origin and the row error stays between {loo.wape.min():.3f} and {loo.wape.max():.3f}, always {loo.gain_vs_snaive.min():.3f} to {loo.gain_vs_snaive.max():.3f} below seasonal naive. "
        f"By horizon it moves from {hb.iloc[0].wape_final:.3f} in months {hb.iloc[0].segment} to {hb.iloc[-1].wape_final:.3f} in months {hb.iloc[-1].segment}"
        + (", below seasonal naive in every bucket." if below else ", and is not below seasonal naive in every bucket.")
        + f" Bias by horizon runs from {hb.bias_final.min():+.2%} to {hb.bias_final.max():+.2%}.",
        f"At company level, the error on monthly totals is {fin.wape_month_total:.3f} against {nai.wape_month_total:.3f} for seasonal naive. "
        f"Ranges: {fi.coverage_80:.1%} of actuals fall inside P10 to P90, against {k['nominal_coverage']:.0%} aimed for, with a width of {fi.units_weighted_width:.2f} of the P50 against {nv.units_weighted_width:.2f} for a naive range. "
        f"We found one weak spot. The top tenth of rows by P50 was covered only {td.at[('top decile', 'before'), 'coverage_80']:.1%} of the time, scored by leaving one origin out. "
        f"A separate multiplier for those rows lifts it to {td.at[('top decile', 'after'), 'coverage_80']:.1%}. Pinball loss, the score for a quantile forecast, did not get worse: "
        f"{td.at[('top decile', 'before'), 'pinball_sum']:.4f} before and {td.at[('top decile', 'after'), 'pinball_sum']:.4f} after for those rows.",
        f"Where it loses: the ensemble is worse than seasonal naive on {sv.share_worse_unweighted:.1%} of series-origin pairs. Error rises as volume falls, and the weakest region is {worst.segment} at {worst.wape:.3f}."],
        "outputs/review/val_loo_origin.parquet; outputs/review/val_segments.parquet; outputs/review/val_interval_width.parquet; outputs/interval_top_decile.parquet; outputs/interval_calibration.json; outputs/review/val_series_vs_snaive.parquet")
    sec(5, [
        f"The app is live at https://celeris-demand-dashboard.vercel.app, so I show this on its Today and Exceptions pages. The landing page opens on next month, {nm['Date']}: P10 {nm['p10']:,.0f}, P50 {nm['p50']:,.0f}, P90 {nm['p90']:,.0f} units. "
        f"The first 12 months total {land['forecast_p50_first12m_units']:,.0f} units, {land['change_vs_last12_demand']:+.1%} against the last 12 months of demand. "
        f"Beside it sits past accuracy, labelled as such: row error {br['row_wape']:.3f}, coverage {br['interval_coverage_80_all_origins']:.1%}.",
        f"From the outlook a planner goes to an exception. Rank 1 is {tx1['series']}, {tx1['risk_type']}: {tx1['units_at_risk']:,.0f} units and {dm(tx1['value_at_risk_usd'])} at risk. "
        f"The suggested action is to {tx1['suggested_action'][0].lower()}{tx1['suggested_action'][1:]}. The owner is {tx1['owner']}, confidence {tx1['confidence']}.",
        f"Series get rules too. For Case 2, which orders every month: plan to P50 every month and hold the gap between P90 and P50 as flexible cover, {nx2['gap_p90_minus_p50']:.1f} units next month. "
        f"For Case 1, which orders every {cs['problem']['cycle_k']} months: plan only in order months, the next being {nx1['Date']} at P50 {nx1['p50']:.0f}, and hold {nx1['gap_p90_minus_p50']:.0f} units of cover.",
        f"Every filter shows how much history sits behind it; {len(fcx['thin_selections'])} of {fcx['rows']} filter values are flagged thin. The P90 table is a demand exposure, not a purchase plan.",
        f"The forecasts add up. Family, region, channel and customer totals each match the company total; the largest gap at any level is {max(v['max_abs_diff_vs_total'] for v in fchk['levels'].values()):.1f} units."],
        "outputs/review/plan_summary.json (landing, filter_context); outputs/review/plan_actions.parquet; outputs/review/case_study.json (action, case_2.action)")
    sec(6, [
        f"Revenue at P50 is {dm(land['revenue_p50_usd'])}, using list prices plus the January increases of {pi['2027-01']}% and {pi['2028-01']}%. Exceptions put {dm(land['value_at_risk_exceptions_usd'])} at risk. "
        f"The gap from P50 to P90 at company level is {dm(land['revenue_p90_minus_p50_hierarchy_total_usd'])}, taken from the company-level interval, not from adding row-level P90s.",
        f"Open assumption: electric-vehicle parts. The plateau hold cannot be backtested and the short windows contradict it, so the forecast does not apply it: {evs['ev_units_switch_off']:,.0f} EV units in the forecast, {evs['ev_units_switch_on']:,.0f} under the hold scenario. "
        f"The aggregate P90 for these parts is {evp['ev_p90_aggregate']:,.0f} units; the recovery case of {evp['recovery_total']:,.0f} sits inside it in {evp['months_recovery_within_aggregate_p90']} of {evp['months']} months.",
        f"Known limit: launches. Per pair, the error runs from {lp.wape.min():.2f} to {lp.wape.max():.2f}. Replacement pairs score {repl.wape_recomputed:.3f} and cold starts {cold.wape_recomputed:.3f}. Treat launch numbers as rough.",
        "Last, the rule for overrides. We change the model only for a structural break backed by a full year of evidence or a dated business event, and every override is shown as a scenario, never as the forecast."],
        "outputs/review/plan_summary.json (landing, ev_scenarios.p90_cover); outputs/ev_switch.json; outputs/forecast_checks.json; outputs/review/val_launch_pairs.parquet; outputs/review/val_launch_headline.parquet; docs/DECISIONS.md (override rule)")

    # ------------------------------------------------------------ appendix
    A: list[str] = []
    a_ = A.append
    mins = sum(m for _, m in WALK_PLAN)
    a_(APPENDIX_HEAD)
    a_("")
    a_("Reference material for questions. None of it is read aloud.")
    a_("")
    a_("### The three numbers, with files")
    a_("")
    t = pd.DataFrame([
        {"metric": "1. Aggregate bias", "final model": f"{fin.bias:+.2%}", "seasonal naive": f"{nai.bias:+.2%}", "file": "outputs/scorecard.parquet (bias)"},
        {"metric": "   WAPE of monthly company totals", "final model": f"{fin.wape_month_total:.3f}", "seasonal naive": f"{nai.wape_month_total:.3f}", "file": "outputs/scorecard.parquet (wape_month_total)"},
        {"metric": "2. Row WAPE", "final model": f"{hd['wape']:.4f}", "seasonal naive": f"{hd['wape_snaive']:.4f}", "file": f"outputs/review/val_summary.json (headline, {hd['rows']:,} rows)"},
        {"metric": "   Row WAPE, late origins only", "final model": f"{fin.late_wape:.3f}", "seasonal naive": f"{nai.late_wape:.3f}", "file": "outputs/scorecard.parquet (late_wape)"},
        {"metric": f"3. Planning cost, planning to P50 (missing unit = {ratio} x surplus unit)", "final model": f"{fin[COST_COL]:.3f}", "seasonal naive": f"{nai[COST_COL]:.3f}", "file": f"outputs/scorecard.parquet ({COST_COL})"},
        {"metric": "   Planning cost, planning to P90", "final model": f"{fin.cost_p90_r4:.3f}", "seasonal naive": "not defined (no P90)", "file": "outputs/scorecard.parquet (cost_p90_r4)"}])
    a_(_md_table(t))
    a_("")
    a_("### The ten minutes")
    a_("")
    a_("Order and minutes are a presentation choice taken from the walkthrough plan in the critique evaluation (item 8.5), not a result.")
    a_("")
    tl = pd.DataFrame([{"#": i + 1, "section": n, "minutes": f"{m:g}"} for i, (n, m) in enumerate(WALK_PLAN)] + [{"#": "", "section": "total", "minutes": f"{mins:g}"}])
    a_(_md_table(tl))
    a_("")
    a_("### Case 1 and Case 2 at the latest origin")
    a_("")
    cm = pd.DataFrame([{"series": f"Case 1: {sk['sku']} | {sk['region']}", "model": m_["label"], "WAPE": f"{m_['wape_origin']:.3f}", "WAPE, all origins": f"{m_['wape_all_origins']:.3f}"}
                       for m_ in cs["backtest"]["models"]] +
                      [{"series": f"Case 2: {s2['sku']} | {s2['region']}", "model": m_["label"], "WAPE": f"{m_['wape_origin']:.3f}", "WAPE, all origins": f"{m_['wape_all_origins']:.3f}"}
                       for m_ in b2["models"]])
    a_(_md_table(cm))
    a_("")
    a_(f"Case 1 is at origin {cs['origin']} and Case 2 at origin {b2['origin']}; clean rows only. Source: `outputs/review/case_study.json`. Full tables: `docs/CASE_STUDY.md`.")
    a_("")
    a_("### Target taxonomy")
    a_("")
    tx = _pq("review/data_taxonomy.parquet")
    tx_t = tx[["situation", "role", "rows", "units_shipped", "units_demand"]].copy()
    for c_ in ["rows", "units_shipped", "units_demand"]:
        tx_t[c_] = tx_t[c_].map(lambda v: "" if v != v else f"{v:,.0f}")
    a_(_md_table(tx_t.rename(columns={"units_shipped": "units shipped", "units_demand": "units of demand"})))
    a_("")
    a_(f"Source: `outputs/review/data_taxonomy.parquet`. Headline scores use the clean subset, which keeps {val['item_34']['clean_share_rows']:.2%} of rows and {val['item_34']['clean_share_units']:.2%} of units (`outputs/review/val_summary.json`, item_34). "
       f"Order cycles: {kc.get(1.0, 0):,} series order monthly, {kc.get(2.0, 0):,} every second month, {kc.get(3.0, 0):,} every third month; the register holds {int((reg.type == 'ordering-cycle change').sum())} cycle changes "
       f"and {int((reg.type == 'ordering phase shift').sum())} phase shifts. The order-cycle model alone has row WAPE {cyc.row_wape:.3f} against {nai.row_wape:.3f} for seasonal naive.")
    a_("")
    a_("### Contribution of each modelling step (clean subset, retrospective)")
    a_("")
    ab = _pq("ablation.parquet")
    ab = ab[ab.subset == "clean"][["step", "row_wape", "bias"]].copy()
    ab["row_wape"] = ab.row_wape.map(lambda v: f"{v:.4f}")
    ab["bias"] = ab.bias.map(lambda v: f"{v:+.2%}")
    a_(_md_table(ab))
    a_("")
    a_("Each step adds one piece; the steps were chosen with these windows in view. Source: `outputs/ablation.parquet`.")
    a_("")
    a_("### Validation tables")
    a_("")
    hb2 = hb.copy()
    hb2.columns = ["months ahead", "final row WAPE", "seasonal naive row WAPE", "final bias"]
    for c_ in ["final row WAPE", "seasonal naive row WAPE"]:
        hb2[c_] = hb2[c_].map(lambda v: f"{v:.3f}")
    hb2["final bias"] = hb2["final bias"].map(lambda v: f"{v:+.2%}")
    a_(_md_table(hb2))
    a_("")
    abc.columns = ["ABC class", "share of units", "final row WAPE", "seasonal naive row WAPE"]
    abc["share of units"] = abc["share of units"].map(lambda v: f"{v:.1%}")
    for c_ in ["final row WAPE", "seasonal naive row WAPE"]:
        abc[c_] = abc[c_].map(lambda v: f"{v:.3f}")
    a_(_md_table(abc))
    a_("")
    a_("Source: `outputs/review/val_segments.parquet`. ABC class: A is the high-volume series that make most of the units, then B, then C.")
    a_("")
    a_("### Interval: top P50 decile, before and after (mean over origins, leave-one-origin-out)")
    a_("")
    tdt = td.reset_index()
    tdt["version"] = pd.Categorical(tdt.version, ["before", "after"], ordered=True)
    tdt = tdt.sort_values(["subset", "version"])
    for c_, f_ in [("coverage_80", lambda v: f"{v:.1%}"), ("width_rel", lambda v: f"{v:.3f}"), ("pinball_p10", lambda v: f"{v:.4f}"), ("pinball_p90", lambda v: f"{v:.4f}"), ("pinball_sum", lambda v: f"{v:.4f}")]:
        tdt[c_] = tdt[c_].map(f_)
    tdt["version"] = tdt.version.astype(str)
    a_(_md_table(tdt))
    a_("")
    a_(f"Source: `outputs/interval_top_decile.parquet`. The multipliers for the top decile are lower x{tcal['top_decile']['lower_mult']:.2f} and upper x{tcal['top_decile']['upper_mult']:.2f} above a P50 of {tcal['top_decile']['threshold_p50']:.1f} units "
       f"(`outputs/interval_calibration.json`); coverage of the final intervals on all five origins is {tcal['coverage_80_in_sample']:.1%}. "
       "Pinball sum is the P10 loss plus the P90 loss. Looked at one side at a time, the P90 loss falls and the P10 loss rises slightly.")
    a_("")
    a_("### Launch accuracy per replacement pair (blended level, leave-one-pair-out)")
    a_("")
    lt_ = lp[["SKU_ID", "Replaces_SKU", "rows", "units", "wape", "bias"]].copy()
    lt_["rows"] = lt_.rows.map(lambda v: f"{v:,.0f}")
    lt_["units"] = lt_.units.map(lambda v: f"{v:,.0f}")
    lt_["wape"] = lt_.wape.map(lambda v: f"{v:.3f}")
    lt_["bias"] = lt_.bias.map(lambda v: f"{v:+.1%}")
    a_(_md_table(lt_))
    a_("")
    a_("Source: `outputs/review/val_launch_pairs.parquet` (matches `outputs/experiments/launch_loo.parquet`).")
    a_("")
    a_("### Hierarchy coherence")
    a_("")
    a_("**Hierarchy coherence** means the forecasts add up: the family, region, channel and customer totals each equal the company total. The table shows the largest gap between each level's total and the company total, in units, over all months.")
    a_("")
    co = pd.DataFrame([{"level": k_, "max abs difference vs total (units)": f"{v['max_abs_diff_vs_total']:.1f}"} for k_, v in fchk["levels"].items()]
                      + [{"level": "sum of all rows", "max abs difference vs total (units)": f"{fchk['rows_vs_total_diff']:.1f}"}])
    a_(_md_table(co))
    a_("")
    ai = _pq("aggregate_interval_ratios.parquet")
    a_(f"Coherent: {fchk['coherent']}. *(outputs/forecast_checks.json)* Aggregate P10 and P90 are not sums of row quantiles: each level has its own interval from past error ratios, with leave-one-origin-out coverage between {ai.coverage_loo.min():.3f} and {ai.coverage_loo.max():.3f}. "
       f"The row-level P90 sum is a ceiling, not a P90: for revenue it is ${plan['money']['revenue_p90_minus_p50_row_sum_usd']:,.0f} above P50 against ${plan['money']['revenue_p90_minus_p50_hierarchy_total_usd']:,.0f} for the company-level P90 (the same gap, P90 minus P50). "
       "*(outputs/aggregate_interval_ratios.parquet; outputs/review/plan_summary.json, money)*")
    a_("")
    a_("### Expert tier: each item and its evidence")
    a_("")
    a_("The tier table is in section 4 of `data/raw/problem_statement.pdf`. Each Expert item is tied to the file that shows it.")
    a_("")
    lt = _pq("leadlag_table.parquet")
    ev = _pq("review/data_event_effect_on.parquet")
    fb = ff.groupby("series_status").size()
    opt = {"macro lead/lag heatmap": "dashboard/macro_leadlag_heatmap.parquet", "what-if": "dashboard/whatif_support.json",
           "P90 demand exposure": "dashboard/p90_demand_exposure.parquet", "lifecycle": "dashboard/sku_profile.parquet",
           "stockouts and lost sales": "review/data_stockout_segments.parquet", "exception list": "exception_headline.parquet",
           "data download": "forecast_full.parquet"}
    n_opt = sum((OUT / v).exists() for v in opt.values())
    rows = [
        ("1 Cleaning", "Tested, one-command pipeline", "Makefile (`make all`); tests/; outputs/verify_report.json", "`make verify` rebuilds everything on a fresh clone and compares outputs byte for byte; its latest result is in outputs/verify_report.json and docs/PROGRESS.md"),
        ("1 Cleaning", "Machine-readable data-quality report", "outputs/data_quality_report.json; docs/DATA_QUALITY.md; outputs/audit_log.parquet", f"{len(dq['issues'])} issue entries"),
        ("2 Anomalies", "Ordering-cycle changes", "outputs/anomaly_register.parquet; outputs/order_cycles.parquet", f"{int((reg.type == 'ordering-cycle change').sum())} cycle changes, {int((reg.type == 'ordering phase shift').sum())} phase shifts"),
        ("2 Anomalies", "Customer switches", "outputs/anomaly_register.parquet; outputs/review/data_customer_checks.parquet", f"{int((reg.type == 'customer switch').sum())} switches"),
        ("2 Anomalies", "Lost accounts", "outputs/dormant_series.parquet; outputs/review/plan_dormant.parquet", f"{len(_pq('dormant_series.parquet'))} series"),
        ("2 Anomalies", "Master data against transactions", "outputs/anomaly_register.parquet (classification error (master data))", f"{int((reg.classification == 'error (master data)').sum())} sale before launch date; {int((reg.type == 'discontinued SKU').sum())} discontinued SKUs"),
        ("3 Features and drivers", "Is the lag structure stable over time?", "outputs/leadlag_table.parquet; outputs/leadlag_long.parquet", f"{int(lt.stable.sum())} of {len(lt)} family-indicator pairs have a stable best lag"),
        ("3 Features and drivers", "The shift to electric vehicles", "outputs/ev_shift.parquet; outputs/ev_switch.json; outputs/review/plan_ev_scenarios.parquet", f"EV units {evs['ev_units_switch_off']:,.0f} in the forecast ({evs['ev_units_switch_on']:,.0f} under the EV hold scenario)"),
        ("4 Forecasting", "New launches with no history (via Replaces_SKU)", "outputs/forecast_full.parquet (series_status); outputs/review/val_launch_headline.parquet", f"{int(ff.new_launch.sum())} new-launch forecast rows; cold-start backtest row WAPE {cold.wape_recomputed:.3f}"),
        ("4 Forecasting", "EOL", "outputs/forecast_full.parquet (series_status)", f"{int(fb.get('EOL', 0))} rows zero after EOL; {int(fb.get('EOL run-down', 0))} rows in run-down"),
        ("4 Forecasting", "Events in the forecast window", "outputs/review/data_event_effect_on.parquet; outputs/event_effects.parquet", f"{int(ev.in_forecast_window.sum())} events in the window; {int(ev.changes_forecast.sum())} change the forecast"),
        ("4 Forecasting", "P10/P50/P90 ranges", "outputs/interval_calibration.json; outputs/review/val_interval_width.parquet; outputs/interval_top_decile.parquet", f"coverage {fi.coverage_80:.1%}"),
        ("4 Forecasting", "Forecasts that add up across the hierarchy", "outputs/forecast_checks.json; outputs/forecast_hierarchy.parquet", f"coherent: {fchk['coherent']}"),
        ("5 Dashboard", "4 more optional views, deployed or polished", "outputs/dashboard/*.parquet; outputs/review/plan_*.parquet; docs/SCHEMAS.md", f"pages in the live app (https://celeris-demand-dashboard.vercel.app): {', '.join(opt)}; the input file of each is checked by name"),
    ]
    a_(_md_table(pd.DataFrame(rows, columns=["workstream", "Expert item (problem statement)", "evidence file", "what it shows"])))
    a_("")
    a_("### Glossary")
    a_("")
    gl = [("WAPE", "Weighted absolute percentage error: total absolute error divided by total actual units, so big months count more."),
          ("Bias", "Total forecast minus total actual, divided by total actual; negative means under-forecasting."),
          ("P10/P50/P90", "The low, middle and high cases: demand falls below P10 about one month in ten, is above or below P50 equally often, and exceeds P90 about one month in ten."),
          ("Coverage", "The share of actual values that fall inside the P10 to P90 range; an 80% range should cover about 80%."),
          ("Backtest origin", "A past month from which we forecast ahead using only earlier data, then compare with what happened."),
          ("Clean subset", "The target months read straight from the raw file with no reconstruction; headline scores use only these."),
          ("Unconstrained demand", "What customers asked for in a month, whether or not we could ship it."),
          ("Order cycle", "How often a customer orders: every month, every second month or every third month."),
          ("Generative model", "A model that simulates a customer's ordering many times (cycle, shutdown months, order sizes) and reads the forecast and its spread from the simulations."),
          ("Ensemble", "An average of several models' forecasts."),
          ("Hierarchy coherence", "The forecasts for families, regions, channels and customers add up to the company total."),
          ("MEA", "Middle East & Africa, one of the six sales regions."),
          ("ABC class", "A grouping of series by volume: A is the high-volume series that make most of the units, B the middle, C the low-volume tail."),
          ("Pinball loss", "A score for a quantile forecast: it penalises a miss on the wrong side of the quantile in proportion to the size of the miss, with different weights for P10 and P90."),
          ("Top P50 decile", "The tenth of forecast rows with the highest P50; their interval has its own multiplier."),
          ("Seasonal naive", "A baseline that forecasts a month with the same month of the latest year available.")]
    a_(_md_table(pd.DataFrame(gl, columns=["term", "meaning"])))
    a_("")

    # ------------------------------------------------------------ assemble
    head = ["# Ten-minute walkthrough", "",
            "> Generated by `celeris.case_study.render_walkthrough()` from stored outputs; do not edit by hand. "
            f"{val['label'].capitalize()}. Each section ends with the files its numbers come from.",
            "", SPOKEN_HEAD, "", "> @@COUNT@@", ""]
    text = "\n".join(head + S + A)
    n = spoken_word_count(text)
    text = text.replace("@@COUNT@@", f"The sections below are the spoken part: {n:,} words, about {mins:g} minutes. Tables, the glossary and the Expert-tier mapping are in the appendix.")
    WALK_DOC.write_text(text)
    return str(WALK_DOC)


if __name__ == "__main__":
    run()
    render()
    render_walkthrough()
