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
    with open(OUT / "insights.json", "w") as fh:
        json.dump(out, fh, indent=2, default=float)
    return {"exceptions": out["exceptions"]["series"]}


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
