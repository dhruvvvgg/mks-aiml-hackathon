"""Computed findings for docs/INSIGHTS.md and the planner exception list.

Outputs
- outputs/insights.json        : every number quoted in docs/INSIGHTS.md
- outputs/exception_list.parquet: series that need a planner's review, with the reasons
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT


def _f(x):
    return float(x) if x == x else None


def run() -> dict:
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")
    s = pd.read_parquet(CLEAN / "sales_clean.parquet")
    f = pd.read_parquet(OUT / "forecast_full.parquet")
    stock = pd.read_parquet(CLEAN / "stockouts_clean.parquet")
    val = json.load(open(OUT / "unconstrained_validation.json"))
    eff = pd.read_parquet(OUT / "event_effects.parquet").set_index("Event_ID")
    pe_ov = pd.read_parquet(OUT / "price_effects_overall.parquet")
    pe = json.load(open(OUT / "price_effects.json"))
    drv = json.load(open(OUT / "drivers_summary.json"))
    seg = pd.read_parquet(OUT / "backtest_segments.parquet")
    met = pd.read_parquet(OUT / "backtest_metrics.parquet")
    seg = seg[seg.subset == "clean"] if "subset" in seg else seg     # headline: clean target months
    met = met[met.subset == "clean"] if "subset" in met else met
    cyc = pd.read_parquet(OUT / "order_cycles.parquet")
    dorm = pd.read_parquet(OUT / "dormant_series.parquet")
    hier = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    life = json.load(open(OUT / "lifecycle_params.json"))
    cal = json.load(open(OUT / "interval_calibration.json"))
    obs = p[p.demand.notna()].copy()
    obs["Year"] = obs.Date.str[:4]
    out = {}

    # 1. history
    yr = obs.groupby("Year").agg(demand=("demand", "sum"), shipped=("Units_Sold", "sum"))
    out["yearly_units"] = {k: {"unconstrained": float(v.demand), "shipped": float(v.shipped)} for k, v in yr.iterrows()}
    rev = s.groupby(s.Date.str[:4]).Revenue_USD.sum()
    out["yearly_revenue_usd"] = {k: float(v) for k, v in rev.items()}
    out["covid_2020_vs_2019"] = float(yr.demand["2020"] / yr.demand["2019"] - 1)
    out["growth_2025_vs_2019"] = float(yr.demand["2025"] / yr.demand["2019"] - 1)
    jan_oct = obs[obs.Date.str[5:] <= "10"].groupby("Year").demand.sum()
    out["jan_oct_2026_vs_2025"] = float(jan_oct["2026"] / jan_oct["2025"] - 1)
    reg = obs.groupby(["Year", "Region"]).demand.sum().unstack()
    out["mea_share_2025"] = float(reg.loc["2025", "Middle East & Africa"] / reg.loc["2025"].sum())

    # 2. order timing
    last = cyc.sort_values("start").groupby(["SKU_ID", "Region"]).last()
    vol = obs[obs.Date >= "2025-11"].groupby(["SKU_ID", "Region"]).demand.sum()
    lk = last.join(vol.rename("v"))
    out["cycle_series"] = {str(k): int(v) for k, v in last.k.value_counts().items()}
    out["volume_share_non_monthly_last12m"] = float(lk[lk.k.isin([2, 3, 4, 6])].v.sum() / lk.v.sum())
    out["zero_month_share"] = float((obs.demand == 0).mean())
    out["series_with_cycle_change"] = int((cyc.groupby(["SKU_ID", "Region"]).k.nunique() > 1).sum())

    # 3. shortage
    lost = val["lost_demand_units"]
    out["shortage"] = {
        "never_shipped_units_listed": lost["listed_months_never_shipped"],
        "unmet_units_estimated_unlisted": lost["estimated_unlisted_months"],
        "lowest_month_fill_rate": min(val["fill_rate_by_month"].values()),
        "lowest_month": min(val["fill_rate_by_month"], key=val["fill_rate_by_month"].get),
        "validation_row_wape": val["methods"]["month_fill_rate_x_series_factor"]["row_wape"],
    }
    sem = p[(p.Family_Code == "ELA") & (p.Date >= "2021-03") & (p.Date <= "2022-09")]
    unmet = (sem.demand - sem.Units_Sold).clip(lower=0)
    out["shortage"]["ela_demand_window"] = float(sem.demand.sum())
    out["shortage"]["ela_shipped_window"] = float(sem.Units_Sold.sum())
    out["shortage"]["ela_unmet_units_window"] = float(unmet.sum())
    out["shortage"]["ela_unmet_share"] = float(unmet.sum() / sem.demand.sum())
    out["shortage"]["ela_unmet_revenue_usd_list_price"] = float((unmet * sem.Unit_Price_USD).sum())
    ns = stock[stock.Reason != "Semiconductor allocation"]
    out["other_stockouts"] = {"rows": int(len(ns)), "lost_units": float(ns.Lost_Units.sum()),
                              "reasons": ns.Reason.value_counts().to_dict()}

    # 4. events and price
    def e(i):
        r = eff.loc[i]
        return {"effect": _f(r.effect_ratio), "before": _f(r.month_before_ratio), "after": _f(r.month_after_ratio)}
    out["events"] = {k: e(k) for k in eff.index}
    na = eff[eff.Description.str.contains("North American summer")]
    eu = eff[eff.Description.str.contains("European summer")]
    lny = eff[eff.Description.str.contains("Lunar New Year")]
    out["summer"] = {"na_july_range": [float(na.effect_ratio.min()), float(na.effect_ratio.max())],
                     "na_august_catchup_range": [float(na.month_after_ratio.min()), float(na.month_after_ratio.max())],
                     "eu_august_range": [float(eu.effect_ratio.min()), float(eu.effect_ratio.max())],
                     "eu_july_prebuild_range": [float(eu.month_before_ratio.min()), float(eu.month_before_ratio.max())],
                     "lny_range": [float(lny.effect_ratio.min()), float(lny.effect_ratio.max())]}
    # price-rise effect: single source is price_effects.py (never the generic event table EV-031)
    from .price_effects import pullforward_view
    out["price_pullforward"] = pullforward_view(pe_ov)[
        ["increase_year", "increase_pct", "announced_early", "dec_excess_vs_typical",
         "jan_excess_vs_typical", "dec_excess_pct", "jan_excess_pct"]].to_dict(orient="records")
    out["price_effect_conclusion"] = pe["conclusion"]

    # 5. EV
    out["ev"] = drv["ev"]
    fpt = f.groupby("Powertrain_Application").point_forecast.sum()
    prior = obs[(obs.Date >= "2024-11") & (obs.Date <= "2026-05")].groupby("Powertrain_Application").demand.sum()
    out["forecast_vs_prior_window_by_powertrain"] = {k: float(fpt[k] / prior[k] - 1) for k in fpt.index}
    out["forecast_ev_share"] = float(fpt["EV"] / fpt.sum())

    # 6. lost accounts
    # monthly demand of the dormant series in the 12 months up to their last order
    mon = 0.0
    for r in dorm.itertuples(index=False):
        x = obs[(obs.SKU_ID == r.SKU_ID) & (obs.Region == r.Region) & (obs.Date <= r.last_order)].sort_values("Date")
        mon += float(x.demand.tail(12).mean())
    out["lost_accounts"] = {"series": int(len(dorm)), "monthly_units_last12m_before_stop": mon,
                            "units_not_forecast_19m": mon * 19}

    # 7. trust
    def segw(st, m="hybrid"):
        x = seg[(seg.segment_type == st) & (seg.model == m)].set_index("segment")
        return {k: {"wape": float(v.wape), "bias": float(v.bias)} for k, v in x.iterrows()}
    out["backtest_by_region"] = segw("Region")
    out["backtest_by_powertrain"] = segw("Powertrain_Application")
    out["backtest_by_family"] = segw("Family_Code")
    allm = met[met.origin == "all"].set_index("model")
    out["backtest_pooled"] = {m: {k: float(allm.at[m, k]) for k in ["wape", "bias", "wape_month_total",
                                                                    "wape_month_family_region", "wape_sku_19m_total"]}
                              for m in ["seasonal_naive", "cycle", "hybrid"]}
    out["interval_coverage"] = cal["coverage_80_in_sample"]
    out["cold_start"] = cal.get("cold_start")

    # 8. forecast window
    tot = hier[hier.level == "total"].sort_values("Date")
    out["forecast_total_units"] = float(tot.p50.sum())
    out["forecast_total_p10_p90_first_12m"] = [float(tot.p10.iloc[:12].sum()), float(tot.p90.iloc[:12].sum())]
    out["forecast_revenue_usd"] = float(f.revenue_p50_usd.sum())
    out["forecast_by_year"] = {k: float(v) for k, v in f.groupby(f.Date.str[:4]).point_forecast.sum().items()}
    orion = f[f.event_adjusted != ""]
    out["orion_shutdown"] = {"rows": int(len(orion)), "units_forecast": float(orion.point_forecast.sum()),
                             "units_without_shutdown": float((orion.p50 / np.sqrt(eff.at["EV-038", "effect_ratio"])).sum()),
                             "p50_factor": float(np.sqrt(eff.at["EV-038", "effect_ratio"])),
                             "effect": float(eff.at["EV-038", "effect_ratio"])}
    out["orion_shutdown"]["units_lost"] = out["orion_shutdown"]["units_without_shutdown"] - float(orion.p50.sum())
    eol = f[f.lifecycle_flag.isin(["eol_zero", "eol_rundown"])]
    out["eol"] = {"rows_zeroed": int((f.lifecycle_flag == "eol_zero").sum()),
                  "rundown_rows": int((f.lifecycle_flag == "eol_rundown").sum()), "overlap_share": life["overlap_share"]}
    nl = f[f.new_launch]
    out["launches"] = {s_: float(v) for s_, v in nl.groupby("SKU_ID").point_forecast.sum().items()}
    out["launch_curve_month6"] = life["launch_curve"].get("6")

    # exception list
    ex = exceptions(f, p, last)
    ex.to_parquet(OUT / "exception_list.parquet", index=False)
    hl = exception_headline(ex)
    hl.to_parquet(OUT / "exception_headline.parquet", index=False)
    out["exception_headline"] = {"series": int(len(hl)), "units_at_risk": float(hl.units_at_risk.sum()),
                                 "units_at_risk_all": float(ex.groupby(["SKU_ID", "Region"]).units_at_risk.max().sum()),
                                 "by_reason": ex.groupby("reason").agg(series=("SKU_ID", "size"),
                                                                       units_at_risk=("units_at_risk", "sum")).round(0).to_dict("index")}
    out["exceptions"] = {"series": int(ex[["SKU_ID", "Region"]].drop_duplicates().shape[0]),
                         "by_reason": ex.reason.value_counts().to_dict()}
    out.update(dashboard_sections(f, p, stock, val, drv, life, hl))
    out["views"] = views_section(out, f)
    with open(OUT / "insights.json", "w") as fh:
        json.dump(out, fh, indent=2, default=float)
    return {"exceptions": out["exceptions"]["series"]}


def dashboard_sections(f, p, stock, val, drv, life, hl) -> dict:
    """Planner-ready findings for the dashboard views; every number is read or computed from outputs."""
    o = {}
    # EV switch (the plateau rescale): units on/off, change vs the prior window, growth by window, flags
    ev = json.load(open(OUT / "ev_switch.json"))
    o["ev_switch"] = {**ev, "units_off_minus_on": ev["ev_units_switch_off"] - ev["ev_units_switch_on"],
                      "sensitivity_total_difference": float(
                          pd.read_parquet(OUT / "ev_switch_sensitivity.parquet").difference.sum()),
                      "versions": pd.read_parquet(OUT / "ev_switch_versions.parquet").to_dict(orient="records"),
                      "family_test": pd.read_parquet(OUT / "ev_switch_family_test.parquet").to_dict(orient="records")}
    # dormant accounts: P50 is zero, P90 holds the pre-stop level
    d = f[f.dormant]
    g = d.groupby(["SKU_ID", "Region", "Customer_Name"]).agg(
        units_at_stake_p90=("p90", "sum"), monthly_p90=("p90", "max"), months=("p90", "size")).reset_index()
    last = pd.read_parquet(OUT / "dormant_series.parquet")[["SKU_ID", "Region", "last_order"]]
    g = g.merge(last, on=["SKU_ID", "Region"], how="left").sort_values("units_at_stake_p90", ascending=False)
    o["dormant_accounts"] = {"count": int(len(g)), "units_at_stake_p90": float(g.units_at_stake_p90.sum()),
                             "series": g.to_dict("records")}
    # grouped exceptions from the headline table
    hl = hl.copy()
    rs = hl.assign(reason=hl.reasons.str.split("; ")).explode("reason")
    o["exception_groups"] = {
        "series": int(len(hl)),
        "by_reason": {r: {"series": int(len(x)), "units_at_risk": float(x.units_at_risk.sum()),
                          "top": x.sort_values("units_at_risk", ascending=False).head(3)[
                              ["SKU_ID", "Region", "Customer_Name", "units_at_risk"]].to_dict("records")}
                      for r, x in rs.groupby("reason")}}
    # stockout and lost-sales totals
    lost = val["lost_demand_units"]
    byr = stock.groupby("Reason").agg(rows=("Lost_Units", "size"), lost_units=("Lost_Units", "sum"))
    o["stockout_lost_sales"] = {
        "listed_never_shipped_units": lost["listed_months_never_shipped"],
        "estimated_unlisted_units": lost["estimated_unlisted_months"],
        "total_lost_units": lost["listed_months_never_shipped"] + lost["estimated_unlisted_months"],
        "stockout_rows": int(len(stock)), "stockout_lost_units_listed": float(stock.Lost_Units.sum()),
        "by_reason": {k: {"rows": int(v.rows), "lost_units": float(v.lost_units)} for k, v in byr.iterrows()}}
    # lifecycle transitions inside the forecast window
    sm = pd.read_parquet(CLEAN / "sku_master_clean.parquet").set_index("SKU_ID")
    tot = f.groupby("SKU_ID").point_forecast.sum()
    def sku_rows(ids):
        return [{"SKU_ID": i, "forecast_units": float(tot.get(i, 0.0)), "Launch_Date": sm.Launch_Date.get(i),
                 "EOL_Date": sm.EOL_Date.get(i), "Replaces_SKU": sm.Replaces_SKU.get(i)} for i in ids]
    zero = sorted(f[f.lifecycle_flag == "eol_zero"].SKU_ID.unique())
    run_ = sorted(f[f.lifecycle_flag == "eol_rundown"].SKU_ID.unique())
    new = sorted(f[f.new_launch].SKU_ID.unique())
    o["lifecycle_transitions"] = {
        "eol": sku_rows(zero), "eol_rundown_predecessors": sku_rows(run_), "launches": sku_rows(new),
        "replacements": [{"new": i, "replaces": sm.Replaces_SKU.get(i)} for i in new if sm.Replaces_SKU.get(i)],
        "rows_eol_zero": int((f.lifecycle_flag == "eol_zero").sum()),
        "rows_eol_rundown": int((f.lifecycle_flag == "eol_rundown").sum()),
        "overlap_share": life["overlap_share"], "launch_curve": life["launch_curve"]}
    # macro lead-lag, text built from the stored numbers
    top = pd.DataFrame(drv["top_indicator_by_family"])
    nvo = top[(top.indicator == "New_Vehicle_Orders_Index") & top.Family_Code.isin(["ELA", "HYD"])]
    o["macro_lead_lag"] = {
        "stable_pairs": drv["stable_pairs"], "pairs": drv["pairs"],
        "tracked": nvo[["Family_Code", "indicator", "lag_full", "corr_full", "lag_first_half", "lag_second_half"]].to_dict("records"),
        "text": (f"{nvo.indicator.iloc[0].replace('_', ' ')} tracks " + " and ".join(nvo.Family_Code) + " at a "
                 + "/".join(sorted({str(int(x)) for x in nvo.lag_full})) + "-month lag over the full history (correlation "
                 + ", ".join(f"{c:.2f}" for c in nvo.corr_full) + "), but the best lag does not hold in the second half "
                 + "(" + ", ".join(f"{a}: {int(b)} months" for a, b in zip(nvo.Family_Code, nvo.lag_second_half))
                 + f"). Only {drv['stable_pairs']} of {drv['pairs']} family x indicator pairs keep a significant, same-sign correlation with a best lag within 2 months "
                 + "across both halves, so use the indicators as context, not as a lead-time rule.")}
    # order timing
    ot = pd.read_parquet(OUT / "order_timing.parquet")
    o["order_timing"] = {
        "forecast_expected_order_share": float(f.expected_order_month.mean()),
        "forecast_mean_p_order": float(f.p_order.mean()),
        "series_months": int(len(f)), "expected_order_months": int(f.expected_order_month.sum()),
        "backtest": ot[ot.subset == "all"].to_dict("records")}
    # quantile source decision: (a) blended quantiles chosen, compared with (b)
    qc = pd.read_parquet(OUT / "quantile_choice.parquet")
    qa = qc[(qc.source.str.startswith("(a)")) & (qc.subset == "all")].iloc[0]
    qb = qc[(qc.source.str.startswith("(b)")) & (qc.subset == "all")].iloc[0]
    o["quantile_source"] = {
        "chosen": qa.source, "compared_with": qb.source,
        "pinball_p10": float(qa.pinball_p10), "pinball_p90": float(qa.pinball_p90),
        "pinball_p10_vs_b": float(qa.pinball_p10 - qb.pinball_p10), "pinball_p90_vs_b": float(qa.pinball_p90 - qb.pinball_p90),
        "coverage_80": float(qa.coverage_80), "coverage_80_b": float(qb.coverage_80),
        "cost_p90_r2": float(qa.cost_p90_r2), "cost_p90_r4": float(qa.cost_p90_r4), "cost_p90_r9": float(qa.cost_p90_r9),
        "cost_p90_r4_vs_b": float(qa.cost_p90_r4 - qb.cost_p90_r4), "cost_p90_r9_vs_b": float(qa.cost_p90_r9 - qb.cost_p90_r9)}
    return o


def views_section(o: dict, f: pd.DataFrame) -> dict:
    """One entry per dashboard view: inputs, a short planner insight, and the numbers behind it."""
    D = OUT / "dashboard"
    pct = lambda x: f"{100 * x:.1f}%"
    n0 = lambda x: f"{x:,.0f}"
    v = {}
    # executive overview
    ba = pd.read_parquet(D / "backtest_accuracy.parquet")
    met = pd.read_parquet(OUT / "backtest_metrics.parquet")
    hy = met[(met.subset == "clean") & (met.origin == "all") & (met.model == "hybrid")].iloc[0]
    n = {"forecast_total_units": o["forecast_total_units"], "forecast_revenue_usd": o["forecast_revenue_usd"],
         "jan_oct_2026_vs_2025": o["jan_oct_2026_vs_2025"], "forecast_ev_share": o["forecast_ev_share"],
         "wape_row": float(hy.wape), "wape_month_total": float(hy.wape_month_total),
         "exception_series": o["exception_groups"]["series"]}
    v["executive_overview"] = {"inputs": ["outputs/forecast_hierarchy.parquet", "outputs/forecast_full.parquet",
                                          "outputs/backtest_metrics.parquet", "outputs/insights.json"], "numbers": n,
        "insight": (f"The 19-month forecast totals {n0(n['forecast_total_units'])} units (about ${n['forecast_revenue_usd'] / 1e6:,.0f}M at the assumed prices); "
                    f"January-October 2026 demand is {pct(abs(n['jan_oct_2026_vs_2025']))} {'above' if n['jan_oct_2026_vs_2025'] >= 0 else 'below'} the same months of 2025. "
                    f"Individual series are hard to call (row WAPE {pct(n['wape_row'])}) but monthly company totals are close (WAPE {pct(n['wape_month_total'])}), "
                    f"so plan volumes at total level and review the {n['exception_series']} flagged series one by one. "
                    "Some later months fall below the same month a year earlier, mainly because of end of life, the Orion shutdown, and P50 not carrying the 2026 high forward (a tested flat-level choice).")}
    # data health
    dh = pd.read_parquet(D / "data_health.parquet")
    act = dh[(dh.rows_affected > 0) & ~dh.rule.isin(["T00", "T17", "T18"])]   # load / table counts, not repairs
    top = act.sort_values("rows_affected", ascending=False).iloc[0]
    n = {"issue_types_with_rows": int(len(act)), "issue_types_checked": int(len(dh)), "rows_affected_total": int(act.rows_affected.sum()),
         "audit_rows": int(dh.audit_rows.sum()), "largest_issue": top.issue_type, "largest_issue_rows": int(top.rows_affected),
         "unresolved_rows": None}
    rep = json.load(open(OUT / "data_quality_report.json"))["summary"]
    n.update({"unresolved_rows": rep["unresolved_rows"], "train_raw_rows": rep["train_raw_rows"], "sales_clean_rows": rep["sales_clean_rows"]})
    v["data_health"] = {"inputs": ["outputs/data_quality_report.json", "outputs/audit_log.parquet", "outputs/dashboard/data_health.parquet"], "numbers": n,
        "insight": (f"{n['issue_types_with_rows']} of {n['issue_types_checked']} checks found something to repair, with {n0(n['rows_affected_total'])} rows affected in total "
                    f"(largest: {n['largest_issue']}, {n0(n['largest_issue_rows'])} rows). Of {n0(n['train_raw_rows'])} raw rows, {n0(n['sales_clean_rows'])} remain as clean series-months "
                    f"and {n['unresolved_rows']} could not be placed in a region; every change is in the audit log.")}
    # demand explorer
    sp = pd.read_parquet(D / "sku_profile.parquet")
    pm = sp.peak_month.dropna().astype(int).value_counts()
    n = {"zero_month_share": o["zero_month_share"], "series_with_cycle_change": o["series_with_cycle_change"],
         "volume_share_non_monthly_last12m": o["volume_share_non_monthly_last12m"], "series": int(len(sp)),
         "most_common_peak_month": int(pm.index[0]), "peak_month_series": int(pm.iloc[0]),
         "series_by_status": sp.lifecycle_status.value_counts().to_dict(), "covid_2020_vs_2019": o["covid_2020_vs_2019"]}
    v["demand_explorer"] = {"inputs": ["data/clean/demand_panel.parquet", "outputs/order_cycles.parquet", "outputs/dashboard/sku_profile.parquet"], "numbers": n,
        "insight": (f"{pct(n['zero_month_share'])} of observed series-months are zero, so many parts order in cycles, not every month; "
                    f"{pct(n['volume_share_non_monthly_last12m'])} of last-12-month volume sits in series ordering every 2-6 months. "
                    f"Month {n['most_common_peak_month']} is the most common seasonal peak ({n['peak_month_series']} of {n['series']} series), "
                    f"and 2020 demand fell {pct(-n['covid_2020_vs_2019'])} against 2019.")}
    # anomaly monitor
    an = pd.read_parquet(D / "anomaly_summary.parquet")
    bt = an.groupby("type")["count"].sum().sort_values(ascending=False)
    bc = an.groupby("classification", dropna=False)["count"].sum()
    n = {"anomalies": int(an["count"].sum()), "top_type": bt.index[0], "top_type_count": int(bt.iloc[0]),
         "by_classification": {str(k): int(x) for k, x in bc.items()}}
    v["anomaly_monitor"] = {"inputs": ["outputs/anomaly_register.parquet", "outputs/dashboard/anomaly_summary.parquet"], "numbers": n,
        "insight": (f"{n0(n['anomalies'])} anomalies are registered; the most common is '{n['top_type']}' ({n0(n['top_type_count'])}). "
                    f"Each is classified as an error (repaired) or a real event (kept), so a spike on the chart is a data fix or a business event, not both.")}
    # forecast and accuracy
    fam = ba[ba.segment_type == "Family_Code"].sort_values("wape")
    reg = ba[ba.segment_type == "Region"].sort_values("wape")
    hb = ba[ba.segment_type == "h_bucket"]
    n = {"wape_row": float(hy.wape), "bias": float(hy.bias), "best_family": fam.segment.iloc[0], "best_family_wape": float(fam.wape.iloc[0]),
         "worst_family": fam.segment.iloc[-1], "worst_family_wape": float(fam.wape.iloc[-1]),
         "best_region": reg.segment.iloc[0], "best_region_wape": float(reg.wape.iloc[0]),
         "worst_region": reg.segment.iloc[-1], "worst_region_wape": float(reg.wape.iloc[-1]),
         "wape_by_h_bucket": {r.segment: float(r.wape) for r in hb.itertuples()}, "interval_coverage": o["interval_coverage"]}
    v["forecast_accuracy"] = {"inputs": ["outputs/backtest_segments.parquet", "outputs/backtest_metrics.parquet", "outputs/dashboard/backtest_accuracy.parquet", "outputs/interval_calibration.json"], "numbers": n,
        "insight": (f"On the clean backtest the final model has row WAPE {pct(n['wape_row'])} and bias {pct(n['bias'])}. It is most accurate for {n['best_family']} ({pct(n['best_family_wape'])}) "
                    f"and least for {n['worst_family']} ({pct(n['worst_family_wape'])}); by region the range is {n['best_region']} {pct(n['best_region_wape'])} to {n['worst_region']} {pct(n['worst_region_wape'])}. "
                    f"Treat {n['worst_family']} and {n['worst_region']} forecasts as weaker; the P10-P90 range covers {pct(n['interval_coverage'])} of actuals.")}
    # macro lead-lag
    ml = o["macro_lead_lag"]
    n = {"stable_pairs": ml["stable_pairs"], "pairs": ml["pairs"]}
    v["macro_lead_lag"] = {"inputs": ["outputs/leadlag_long.parquet", "outputs/leadlag_table.parquet", "outputs/drivers_summary.json", "outputs/dashboard/macro_leadlag_heatmap.parquet"], "numbers": n,
        "insight": ml["text"] + " Evidence is weak for any lead-time rule."}
    # what-if
    w = json.load(open(D / "whatif_support.json"))
    ok = [d for d in w["stable_pairs"] if d["validated"]]
    n = {"stable_pairs": w["n_stable"], "pairs": w["n_pairs"], "validated_pairs": len(ok),
         "pairs_detail": [{k: d[k] for k in ["Family_Code", "indicator", "lag_months", "slope_first_half", "slope_second_half",
                                             "second_half_out_of_sample_r2"] if k in d} for d in w["stable_pairs"]]}
    weak = min(w["stable_pairs"], key=lambda d: d.get("second_half_out_of_sample_r2", -1)) if w["stable_pairs"] else None
    v["what_if"] = {"inputs": ["outputs/dashboard/whatif_support.json", "outputs/leadlag_table.parquet", "outputs/family_growth.parquet", "data/clean/macro_clean.parquet"], "numbers": n,
        "insight": (f"Only {n['stable_pairs']} of {n['pairs']} family-indicator pairs are stable, so a what-if is limited to them; {n['validated_pairs']} have a slope fitted on the first half "
                    f"that keeps its sign and predicts the second half better than its mean."
                    + (f" The weakest is {weak['Family_Code']} on {weak['indicator'].replace('_', ' ')} (second-half out-of-sample R2 {weak['second_half_out_of_sample_r2']:.2f}); use it with care." if weak else ""))}
    # procurement plan
    pp = pd.read_parquet(D / "procurement_plan.parquet")
    tp = pp.groupby("Date")[["p10", "p50", "p90"]].sum()
    n = {"p50_first_12m": float(pp.sort_values("Date").groupby(["Family_Code", "Region"]).head(12).p50.sum()),
         "p90_first_12m": float(pp.sort_values("Date").groupby(["Family_Code", "Region"]).head(12).p90.sum()),
         "cost_p90_r4": float(pp.cost_p90_r4.iloc[0]), "cost_p90_r9": float(pp.cost_p90_r9.iloc[0]), "coverage_80": float(pp.coverage_80.iloc[0])}
    n["p90_uplift_first_12m"] = n["p90_first_12m"] / n["p50_first_12m"] - 1
    v["procurement_plan"] = {"inputs": ["outputs/forecast_hierarchy.parquet", "outputs/quantile_choice.parquet", "outputs/dashboard/procurement_plan.parquet"], "numbers": n,
        "insight": (f"Ordering to P90 adds {pct(n['p90_uplift_first_12m'])} over P50 for the next 12 months at family x region level. In the backtest, planning on P90 cost {n['cost_p90_r4']:.2f} of volume "
                    f"when a shortage costs 4x a held unit and {n['cost_p90_r9']:.2f} at 9x; choose the cover level from your own shortage-to-holding ratio. "
                    f"Family x region P90s are not additive to a company P90.")}
    # lifecycle
    lt = o["lifecycle_transitions"]
    life_pairs = json.load(open(OUT / "lifecycle_params.json"))["overlap_pairs"]
    n = {"eol_skus": len(lt["eol"]), "eol_rundown_skus": len(lt["eol_rundown_predecessors"]), "launch_skus": len(lt["launches"]),
         "replacement_pairs": len(lt["replacements"]), "overlap_share": lt["overlap_share"],
         "launch_forecast_units": float(sum(x["forecast_units"] for x in lt["launches"]))}
    n["past_replacement_pairs"] = life_pairs
    v["lifecycle"] = {"inputs": ["outputs/lifecycle_params.json", "outputs/forecast_full.parquet", "data/clean/sku_master_clean.parquet"], "numbers": n,
        "insight": (f"{n['eol_skus']} SKUs go to zero at end of life and {n['eol_rundown_skus']} run down while {n['launch_skus']} launches ramp up ({n['replacement_pairs']} replace an existing part). "
                    f"Predecessors are forecast at {pct(n['overlap_share'])} of their level during the overlap. Launch forecasts rest on only {n['past_replacement_pairs']} past replacement pairs, so treat them as weak.")}
    # stockouts
    sl = o["stockout_lost_sales"]
    n = {"total_lost_units": sl["total_lost_units"], "listed_never_shipped_units": sl["listed_never_shipped_units"],
         "estimated_unlisted_units": sl["estimated_unlisted_units"], "ela_unmet_share": o["shortage"]["ela_unmet_share"],
         "ela_unmet_revenue_usd_list_price": o["shortage"]["ela_unmet_revenue_usd_list_price"]}
    v["stockouts_lost_sales"] = {"inputs": ["data/clean/stockouts_clean.parquet", "outputs/unconstrained_validation.json"], "numbers": n,
        "insight": (f"About {n0(n['total_lost_units'])} units of demand were never shipped ({n0(n['listed_never_shipped_units'])} listed plus {n0(n['estimated_unlisted_units'])} estimated in months not in the stockout file). "
                    f"In the semiconductor window, {pct(n['ela_unmet_share'])} of ELA demand went unmet, about ${n['ela_unmet_revenue_usd_list_price'] / 1e6:,.1f}M at list price. Demand history is reconstructed from these shortfalls, so the forecast is not trained on shipments alone.")}
    # exception list
    eg = o["exception_groups"]
    big = max(eg["by_reason"].items(), key=lambda kv: kv[1]["units_at_risk"])
    n = {"series": eg["series"], "reasons": len(eg["by_reason"]), "largest_reason": big[0], "largest_reason_series": big[1]["series"],
         "largest_reason_units_at_risk": big[1]["units_at_risk"], "dormant_series": o["dormant_accounts"]["count"],
         "dormant_units_at_stake_p90": o["dormant_accounts"]["units_at_stake_p90"]}
    v["exception_list"] = {"inputs": ["outputs/exception_headline.parquet", "outputs/exception_list.parquet", "outputs/dormant_series.parquet"], "numbers": n,
        "insight": (f"{n['series']} series need a planner's eye across {n['reasons']} reasons; '{n['largest_reason']}' carries the most units at risk ({n0(n['largest_reason_units_at_risk'])} over {n['largest_reason_series']} series). "
                    f"{n['dormant_series']} lost accounts are forecast at zero with {n0(n['dormant_units_at_stake_p90'])} units at P90 if they return; confirm with sales.")}
    # data download
    files = sorted(x.name for x in D.glob("*.parquet"))
    n = {"dashboard_tables": len(files), "forecast_rows": int(len(f)), "tables": files}
    v["data_download"] = {"inputs": ["outputs/forecast_full.parquet", "submission.csv", "outputs/dashboard/"], "numbers": n,
        "insight": (f"The row-level forecast ({n0(n['forecast_rows'])} rows, with P10/P50/P90 and flags) and {n['dashboard_tables']} pre-aggregated tables can be downloaded as filtered. "
                    f"Aggregates from the row table should use the aggregate P10/P90 in the dashboard tables, not sums of row quantiles.")}
    return v


def exceptions(f: pd.DataFrame, p: pd.DataFrame, last_cycles: pd.DataFrame) -> pd.DataFrame:
    """Series a planner should look at, one row per (series, reason), with the number behind it."""
    rows = []
    g = f.groupby(["SKU_ID", "Region"])
    tot = g.point_forecast.sum()
    width = (g.p90.sum() - g.p10.sum()) / tot.replace(0, np.nan)
    obs = p[p.demand.notna()]
    prev = obs[(obs.Date >= "2025-04")].groupby(["SKU_ID", "Region"]).demand.sum()
    run_rate = obs[(obs.Date >= "2025-11")].groupby(["SKU_ID", "Region"]).demand.mean()   # last 12 months
    for (sku, reg), v in tot.items():
        x = g.get_group((sku, reg))
        def add(reason, value, detail):
            rows.append({"SKU_ID": sku, "Region": reg, "Family_Code": sku[:3], "Customer_Name": x.Customer_Name.iloc[0],
                         "reason": reason, "value": float(value) if value == value else None, "detail": detail,
                         "forecast_19m_units": float(v), "p90_minus_p50_units": float(x.p90.sum() - x.p50.sum()),
                         "change_vs_run_rate_units": float(v - run_rate.get((sku, reg), 0.0) * len(x))})
        if x.new_launch.any():
            add("new launch, no history", v, "level from family-region launches; backtest WAPE about 0.65")
        if x.dormant.any():
            add("lost account", float(x.p90.max()), "no order for 6+ months; P50 zero, P90 = pre-stop monthly level; confirm with sales")
        if (x.Powertrain_Application == "EV").all() and not x.new_launch.any():
            add("EV part: growth regime uncertain", v, "EV backtest bias swung from under to over by origin as EV demand "
                "plateaued (docs/DECISIONS.md D34); check the level against current orders")
        if (x.lifecycle_flag == "eol_rundown").any():
            add("EOL run-down", v, "predecessor at 0.58x during successor overlap, zero after EOL")
        if (x.event_adjusted != "").any():
            add("planned customer shutdown", v, x.event_adjusted[x.event_adjusted != ""].iloc[0])
        k = last_cycles.k.get((sku, reg), np.nan)
        if k == 0:
            add("no clear ordering pattern", v, "timing uncertain; consider monthly average planning")
        w = width.get((sku, reg), np.nan)
        if w == w and w > 2.0 and v > 50:
            add("wide forecast range", w, "(P90 - P10) / P50 over the window > 2")
        pv = prev.get((sku, reg), np.nan)
        if pv == pv and pv > 100 and not x.new_launch.any() and not x.dormant.any() and \
                not (x.lifecycle_flag != "").any():
            ratio = v / pv
            if ratio > 1.5 or ratio < 0.6:
                add("forecast far from last 19 months", ratio, "forecast / actual of Apr-2025..Oct-2026")
    ex = pd.DataFrame(rows)
    # units at risk: the larger of the upside range and the gap to the recent run rate
    ex["units_at_risk"] = np.maximum(ex.p90_minus_p50_units.abs(), ex.change_vs_run_rate_units.abs())
    ex["rank"] = ex.groupby(["SKU_ID", "Region"]).units_at_risk.transform("max").rank(ascending=False, method="dense").astype(int)
    return ex.sort_values(["rank", "reason"]).reset_index(drop=True)


HEADLINE_SERIES = 50   # what one planner can review in a week (about 10 a day)


def exception_headline(ex: pd.DataFrame) -> pd.DataFrame:
    """One row per series (reasons joined), the top HEADLINE_SERIES by units at risk, with at least the
    top 3 of every reason so no category disappears behind the large EV group."""
    per = (ex.groupby(["SKU_ID", "Region", "Family_Code", "Customer_Name"])
           .agg(reasons=("reason", lambda r: "; ".join(sorted(set(r)))), units_at_risk=("units_at_risk", "max"),
                forecast_19m_units=("forecast_19m_units", "first"), rank=("rank", "first")).reset_index()
           .sort_values("units_at_risk", ascending=False))
    must = ex.sort_values("units_at_risk", ascending=False).groupby("reason").head(3)[["SKU_ID", "Region"]]
    top = per.head(HEADLINE_SERIES)
    extra = per.merge(must.drop_duplicates(), on=["SKU_ID", "Region"])
    return pd.concat([top, extra]).drop_duplicates(["SKU_ID", "Region"]).sort_values("units_at_risk", ascending=False)
