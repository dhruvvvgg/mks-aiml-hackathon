"""Planner-facing outputs for the review round (critique items 4.1, 4.3-4.6, 5.1-5.3, 5.5 and the section 7 inputs).

Every number is computed here from outputs/forecast_full.parquet, outputs/*.parquet|json and data/clean/*.
Nothing is typed in by hand except scenario parameters (grids, thresholds), which are stated in the md.

run()    writes outputs/review/plan_*.parquet and outputs/review/plan_summary.json
render() writes docs/generated/PLANNING.md from those files

Files
- plan_ev_scenarios.parquet        4.1  decline / flat / recovery P50 for EV parts at SKU x region x month
- plan_ev_decline_drivers.parquet  4.1  top SKUs per scenario and the history decomposition of the 12-month EV fall
- plan_macro_interval_test.parquet 4.3  macro-based interval widening, fitted on early origins, scored on late
- plan_price_scenario.parquet       4.4  pull-forward scenario by channel (Date, channel, base, scenario)
- plan_price_2023_effects.parquet   4.4  the 2023 pull-forward by channel and customer
- plan_orion_whatif.parquet         4.5  Orion North America units in Jul / Aug 2027 by shutdown depth
- plan_dormant.parquet              4.6  lost vs dormant series, P90 units, reactivation bound
- plan_actions.parquet              5.1  action table, sorted by value at risk
- plan_money.parquet                5.2  revenue, value at risk and cost view (long format)
- plan_insights_detail.parquet      5.5  stockout corrections, cycle changes, launches, master data
- plan_filter_context.parquet       7    rows and history length per filter value
- plan_three_series.parquet         7    shipments, reconstructed demand and forecast as three columns
- plan_summary.json                 landing numbers, top 5 decisions, definitions, inputs a real plan needs
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, DOCS, OUT

REV = OUT / "review"
KEY = ["SKU_ID", "Region"]
EARLY = ["2023-04", "2023-10", "2024-04"]      # same split as quantile_choice / scorecard
LATE = ["2024-10", "2025-03"]
BASE_RISE_PCT = 9.0                           # size of the 2023 increase the channel effects were measured on
LOST_MONTHS = 12                              # operational line between dormant and lost (analyst choice, see md)
THIN_SERIES = 30                              # selections with fewer series are flagged thin
CONF_HIGH, CONF_MED = 0.25, 0.40              # confidence from backtest WAPE
MACRO_INDICATORS = ["ISM_Manufacturing_PMI", "New_Vehicle_Orders_Index"]
MACRO_WINDOW = 3                              # months of change before each origin
STOCKOUT_FLAGS = ["stockout_listed", "stockout_estimated", "backorder_adjusted"]
PRICE_OK_FLAGS = ["", "zero price on a zero or blank line"]   # benign price flags; the rest are anomalies


def _j(path):
    with open(path) as fh:
        return json.load(fh)


def _loads() -> dict:
    return {"fc": pd.read_parquet(OUT / "forecast_full.parquet"),
            "hier": pd.read_parquet(OUT / "forecast_hierarchy.parquet"),
            "panel": pd.read_parquet(CLEAN / "demand_panel.parquet"),
            "master": pd.read_parquet(CLEAN / "sku_master_clean.parquet"),
            "events": pd.read_parquet(CLEAN / "events_clean.parquet"),
            "ev": _j(OUT / "ev_switch.json"), "checks": _j(OUT / "forecast_checks.json")}


def _latest_customer(panel: pd.DataFrame) -> pd.Series:
    return panel.sort_values("Date").groupby(KEY).Customer_Name.last()


def _months_back(last: str, n: int) -> list[str]:
    return [str(p) for p in pd.period_range(end=pd.Period(last, "M"), periods=n, freq="M")]


def _top_share(d: pd.Series, k: int = 5) -> dict:
    """Share of the net change that the k largest falls make up; d = change by key (negative = fall)."""
    net, gross = float(d.sum()), float(d[d < 0].sum())
    top = d.nsmallest(k)
    return {"net_change": net, "gross_decline": gross, "n_keys": int(len(d)), "n_down": int((d < 0).sum()),
            f"top{k}_change": float(top.sum()), f"top{k}_share_of_net_fall": float(top.sum() / net) if net < 0 else None,
            f"top{k}_share_of_gross_decline": float(top.sum() / gross) if gross < 0 else None}


# ---------------------------------------------------------------------------------------------- 4.1
def ev_scenarios(L: dict) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    fc, panel, ev = L["fc"], L["panel"], L["ev"]
    g = {k: float(v) for k, v in ev["forecast_origin_growth_by_window"].items()}
    g12, g6 = g["12"], g["6"]
    months = sorted(panel.Date.unique())
    l12, p12 = months[-12:], months[-24:-12]
    e = fc[fc.Powertrain_Application == "EV"].copy()
    lvl = panel[(panel.Powertrain_Application == "EV") & panel.Date.isin(l12)].groupby(KEY).demand.mean().rename("level12")
    e = e.merge(lvl.reset_index(), on=KEY, how="left")
    e["customer"] = e.set_index(KEY).index.map(_latest_customer(panel).to_dict().get)
    live = (~e.dormant) & (~e.new_launch) & e.lifecycle_flag.eq("") & (e.level12 > 0)
    e["scenario_applies"] = live

    def scaled(rate: float) -> pd.Series:
        """Series level = mean of the last 12 months x (1+rate)^(h/12); the monthly shape of the
        switch-off forecast is kept by one factor per series that hits that level path."""
        target = e.level12 * (1 + rate) ** (e.h / 12)
        tsum = target.where(live).groupby([e.SKU_ID, e.Region]).transform("sum")
        ssum = e.p50_ev_switch_off.where(live).groupby([e.SKU_ID, e.Region]).transform("sum")
        c = (tsum / ssum.replace(0, np.nan))
        return pd.Series(np.where(live & c.notna(), e.p50_ev_switch_off * c, e.p50), index=e.index)

    e["p50_decline"] = scaled(g12)
    e["p50_flat"] = e.p50
    e["p50_recovery"] = scaled(g6)
    e["p50_level_flat_check"] = scaled(0.0)       # same method at 0% growth: reconciles the base to the trailing level
    cols = ["Date", "SKU_ID", "Region", "Family_Code", "customer", "h", "level12", "scenario_applies", "p10", "p50_decline",
            "p50_flat", "p50_recovery", "p90", "price_assumed"]
    sc = e[cols].rename(columns={"p10": "p10_row", "p90": "p90_row"}).reset_index(drop=True)

    tot = {k: float(e[c].sum()) for k, c in {"decline": "p50_decline", "flat": "p50_flat", "recovery": "p50_recovery"}.items()}
    drivers = []
    for name in ("decline", "recovery"):
        d = (e[f"p50_{name}"] - e.p50_flat).groupby(e.SKU_ID).sum().rename("diff_vs_base")
        d = d.reindex(d.abs().sort_values(ascending=False).index).head(10).reset_index()
        d["view"], d["scenario"], d["key_type"], d["rank"] = f"scenario_driver_{name}", name, "SKU_ID", range(1, len(d) + 1)
        d = d.rename(columns={"SKU_ID": "key"})
        d["base_units"] = d.key.map(e.groupby("SKU_ID").p50.sum())
        d["scenario_units"] = d.base_units + d.diff_vs_base
        drivers.append(d)

    # P90 cover of the recovery case: row P90 sum, and a total-level aggregate-ratio proxy (no powertrain level in forecast_hierarchy)
    ratios = pd.read_parquet(OUT / "aggregate_interval_ratios.parquet")
    r90 = ratios[ratios.level == "total"].set_index("h_bucket").ratio_q90
    from .backtest import h_bucket
    bucket = pd.Series(h_bucket(np.arange(1, 20)), index=np.arange(1, 20))
    m = e.groupby("h").agg(p50=("p50_flat", "sum"), recovery=("p50_recovery", "sum"), decline=("p50_decline", "sum"),
                           p90_row=("p90", "sum"))
    m["p90_proxy"] = m.p50 * bucket.map(r90).reindex(m.index).to_numpy()
    cover = {"ev_p90_row_sum": float(e.p90.sum()), "recovery_total": tot["recovery"],
             "row_p90_covers_recovery_total": bool(e.p90.sum() >= tot["recovery"]),
             "months_recovery_within_row_p90": int((m.recovery <= m.p90_row).sum()), "months": int(len(m)),
             "ev_p90_total_ratio_proxy": float(m.p90_proxy.sum()),
             "proxy_covers_recovery_total": bool(m.p90_proxy.sum() >= tot["recovery"]),
             "months_recovery_within_proxy_p90": int((m.recovery <= m.p90_proxy).sum()),
             "powertrain_level_in_forecast_hierarchy": bool((L["hier"].level == "powertrain").any()),
             "proxy_note": "forecast_hierarchy has no powertrain level; the proxy is EV P50 x the total-level aggregate P90 ratio "
                           "(aggregate_interval_ratios) by horizon bucket, so it is an aggregate-style P90, not a stored one"}

    # was the 12-month fall customer-specific or SKU-concentrated (demand_panel, EV parts)
    ep = panel[panel.Powertrain_Application == "EV"]
    a = ep[ep.Date.isin(l12)].groupby("SKU_ID").demand.sum()
    b = ep[ep.Date.isin(p12)].groupby("SKU_ID").demand.sum()
    sku = pd.concat([a.rename("units_last12"), b.rename("units_prior12")], axis=1).fillna(0)
    sku["change"] = sku.units_last12 - sku.units_prior12
    ca = ep[ep.Date.isin(l12)].groupby("Customer_Name").demand.sum()
    cb = ep[ep.Date.isin(p12)].groupby("Customer_Name").demand.sum()
    cus = pd.concat([ca.rename("units_last12"), cb.rename("units_prior12")], axis=1).fillna(0)
    cus["change"] = cus.units_last12 - cus.units_prior12
    ss_a = ep[ep.Date.isin(l12)].groupby(KEY).demand.sum()
    ss_b = ep[ep.Date.isin(p12)].groupby(KEY).demand.sum()
    ss = pd.concat([ss_a.rename("a"), ss_b.rename("b")], axis=1).fillna(0)
    ss = ss[(ss.a > 0) & (ss.b > 0)]
    sku_t, cus_t = _top_share(sku.change), _top_share(cus.change)
    # customers of the five biggest-falling SKUs
    top5 = sku.change.nsmallest(5).index
    t5 = ep[ep.SKU_ID.isin(top5)]
    t5c = (t5[t5.Date.isin(l12)].groupby("Customer_Name").demand.sum()
           .sub(t5[t5.Date.isin(p12)].groupby("Customer_Name").demand.sum(), fill_value=0))
    t5_top = t5c.nsmallest(3)
    for view, t, key in (("history_sku", sku, "SKU_ID"), ("history_customer", cus, "Customer_Name")):
        t = t.sort_values("change").reset_index().rename(columns={key: "key"})
        t["view"], t["key_type"], t["rank"] = view, key, range(1, len(t) + 1)
        t["share_of_net_fall"] = t.change / float(t.change.sum()) if t.change.sum() < 0 else np.nan
        drivers.append(t)
    dr = pd.concat(drivers, ignore_index=True)
    dr = dr[["view", "scenario", "key_type", "key", "rank", "units_last12", "units_prior12", "change", "share_of_net_fall",
             "base_units", "scenario_units", "diff_vs_base"]] if "scenario" in dr else dr
    conc = sku_t["top5_share_of_net_fall"] or 0
    cust_conc = float(cus.change.nsmallest(1).sum() / cus.change.sum()) if cus.change.sum() < 0 else 0.0
    verdict = ("SKU-concentrated and broad across customers" if conc >= 0.5 and cus_t["n_down"] >= max(3, cus_t["n_keys"] // 2)
               else "SKU-concentrated" if conc >= 0.5 else "customer-specific" if cust_conc >= 0.5 else "broad, not concentrated")
    summary = {
        "method": ("EV series level = mean of its last 12 months of demand (demand_panel) x (1+g)^(h/12), h = months ahead (1..19); "
                   "the monthly shape of the switch-off forecast (p50_ev_switch_off) is kept by one factor per series that makes "
                   "the series total equal that level path. decline: g = 12-month same-store growth; recovery: g = 6-month growth "
                   "(both from ev_switch.json forecast_origin_growth_by_window, read as annual rates); flat: the forecast P50, unchanged. "
                   "Dormant, new-launch and lifecycle-flagged EV rows keep the base in all three."),
        "growth": {"decline_12m": g12, "recovery_6m": g6, "also_3m": g["3"]},
        "ev_series": int(e.groupby(KEY).ngroups), "ev_series_scenario_applies": int(e[live].groupby(KEY).ngroups),
        "units": tot, "company_p50_total": float(fc.p50.sum()),
        "diff_vs_base": {"decline": tot["decline"] - tot["flat"], "recovery": tot["recovery"] - tot["flat"]},
        "share_of_company_p50": {k: v / float(fc.p50.sum()) for k, v in tot.items()},
        "flat_equals_forecast_p50": bool(abs(tot["flat"] - float(fc[fc.Powertrain_Application == "EV"].p50.sum())) < 1e-6),
        "level_path_at_zero_growth_total": float(e.p50_level_flat_check.sum()),
        "switch_off_total": float(e.p50_ev_switch_off.sum()),
        "top10_decline": dr[dr.view == "scenario_driver_decline"][["key", "diff_vs_base"]].to_dict("records"),
        "top10_recovery": dr[dr.view == "scenario_driver_recovery"][["key", "diff_vs_base"]].to_dict("records"),
        "p90_cover": cover,
        "decline_history": {"window_last12": [l12[0], l12[-1]], "window_prior12": [p12[0], p12[-1]],
                            "by_sku_all_ev": sku_t, "by_customer": cus_t,
                            "same_store_series_change": float((ss.a - ss.b).sum()), "same_store_series": int(len(ss)),
                            "same_store_growth": float(ss.a.sum() / ss.b.sum() - 1),
                            "largest_customer_share_of_net_fall": cust_conc,
                            "top5_sku_customer_changes": {k: float(v) for k, v in t5_top.items()},
                            "top5_sku_total_change": float(t5c.sum()),
                            "verdict": verdict,
                            "verdict_rule": "SKU-concentrated if the five largest falling SKUs are >= 50% of the net fall; "
                                            "broad across customers if at least half of the customers also fell"},
    }
    return sc, dr, summary


# ---------------------------------------------------------------------------------------------- 4.3
def _pin(y, q, tau):
    d = y - q
    return float(np.sum(np.maximum(tau * d, (tau - 1) * d)) / max(np.sum(y), 1e-9))


def macro_interval_test(macro: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    bp = pd.read_parquet(OUT / "backtest_predictions.parquet", columns=["origin", "y", "hybrid", "p10", "p90", "clean"])
    bp = bp[bp.clean]
    m = macro.set_index("Date")
    rows, verdicts = [], {}
    grid = np.round(np.arange(0.0, 2.0001, 0.1), 2)

    def score(df, k, sig, scale):
        f = 1 + k * df.origin.map(sig) / scale
        lo = np.clip(df.hybrid - (df.hybrid - df.p10) * f, 0, None)
        hi = df.hybrid + (df.p90 - df.hybrid) * f
        y = df.y.to_numpy(float)
        return (_pin(y, lo.to_numpy(), 0.1), _pin(y, hi.to_numpy(), 0.9), float(((y >= lo) & (y <= hi)).mean()))

    for ind in MACRO_INDICATORS:
        sig = {o: float(abs(m.loc[o, ind] - m.loc[str(pd.Period(o, "M") - MACRO_WINDOW), ind]))
               for o in EARLY + LATE}
        scale = float(np.mean([sig[o] for o in EARLY]))
        early, late = bp[bp.origin.isin(EARLY)], bp[bp.origin.isin(LATE)]
        fit = {k: score(early, k, sig, scale) for k in grid}
        kbest = min(fit, key=lambda k: fit[k][0] + fit[k][1])
        for o in EARLY + LATE:
            rows.append({"indicator": ind, "row_type": "origin_signal", "origin": o, "subset": "early" if o in EARLY else "late",
                         "signal_abs_change": sig[o], "widening_factor": 1 + kbest * sig[o] / scale})
        for sub, df in (("early", early), ("late", late)):
            cur, new = score(df, 0.0, sig, scale), score(df, kbest, sig, scale)
            rows.append({"indicator": ind, "row_type": "score", "subset": sub, "k_fitted_on_early": float(kbest),
                         "signal_scale": scale, "pinball_p10_current": cur[0], "pinball_p90_current": cur[1],
                         "pinball_p10_widened": new[0], "pinball_p90_widened": new[1],
                         "coverage_80_current": cur[2], "coverage_80_widened": new[2]})
        cur_l, new_l = score(late, 0.0, sig, scale), score(late, kbest, sig, scale)
        keep = bool(kbest > 0 and (new_l[0] + new_l[1]) < (cur_l[0] + cur_l[1]))
        verdicts[ind] = {"k_fitted_on_early": float(kbest), "late_pinball_sum_current": cur_l[0] + cur_l[1],
                         "late_pinball_sum_widened": new_l[0] + new_l[1], "keep": keep}
        for r in rows:
            if r["indicator"] == ind:
                r["verdict"] = "keep" if keep else "reject"
    t = pd.DataFrame(rows)
    return t, {"design": (f"Interval half-widths (P50-P10, P90-P50) are multiplied by f = 1 + k x |{MACRO_WINDOW}-month change in the indicator "
                          "up to the origin month| / mean of that change over the early origins. k is fitted on the early origins "
                          f"{EARLY} (grid 0..2, minimum pinball P10 + P90) and scored on the late origins {LATE}. Keep only if k > 0 and the late "
                          "pinball sum improves. Five origins in total, so this is thin evidence either way."),
                "results": verdicts, "kept_any": bool(any(v["keep"] for v in verdicts.values()))}


# ---------------------------------------------------------------------------------------------- 4.4
def price_scenarios(L: dict) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    seg = pd.read_parquet(OUT / "price_effects_segments.parquet")
    seg23 = seg[seg.increase_year == 2023]
    chan = seg23[seg23.segment_type == "Sales_Channel"].set_index("segment")
    cust = seg23[seg23.segment_type == "Customer_Name"]
    fc = L["fc"]
    rises = L["checks"]["price_increases_assumed"]
    rows = []
    for ym, pct in rises.items():
        jan = pd.Period(ym, "M")
        for role, month, col in (("december before", str(jan - 1), "dec_excess"), ("january of rise", str(jan), "jan_excess")):
            base = fc[fc.Date == month].groupby("Sales_Channel").p50.sum()
            for ch, b in base.items():
                raw = float(chan.at[ch, col]) if ch in chan.index else 0.0
                incl = bool(chan.at[ch, "outside_placebo_90"]) if ch in chan.index else False
                eff = float(np.expm1(raw)) if incl else 0.0   # log excess -> percent change
                scale = pct / BASE_RISE_PCT
                rows.append({"Date": month, "channel": ch, "month_role": role, "rise_month": ym, "rise_pct": float(pct), "scale": scale,
                             "effect_2023": eff, "effect_2023_measured": raw, "effect_outside_placebo_90": incl,
                             "included_in_scenario": incl,
                             "inclusion_reason": ("2023 effect outside the placebo 90% band: applied" if incl else
                                                  "2023 effect inside the placebo band (noise): no adjustment"),
                             "base": float(b), "scenario": float(b * (1 + eff * scale))})
    sc = pd.DataFrame(rows)
    sc["delta"] = sc.scenario - sc.base
    eff = seg23.assign(effect_column="2023 (9%)")[["segment_type", "segment", "n_series", "dec_excess", "jan_excess",
                                                    "outside_placebo_90", "placebo_sd", "dec_p_same_size_random"]]
    eff = eff[eff.segment_type.isin(["Sales_Channel", "Customer_Name", "Region", "Family_Code"])].reset_index(drop=True)
    by_rise = sc.groupby(["rise_month", "month_role"]).agg(base=("base", "sum"), scenario=("scenario", "sum")).reset_index()
    by_rise["delta"] = by_rise.scenario - by_rise.base
    net = sc.groupby("rise_month").agg(base=("base", "sum"), scenario=("scenario", "sum")).reset_index()
    net["delta"] = net.scenario - net.base
    sig = chan[chan.outside_placebo_90]
    return sc, eff, {
        "method": "scenario = base P50 x (1 + 2023 channel effect as a percent change, exp(log excess) - 1, x rise_size/9%), applied to the December before and the January of each rise",
        "rises_assumed_pct": {k: float(v) for k, v in rises.items()},
        "channel_effects_2023": chan[["dec_excess", "jan_excess", "outside_placebo_90", "n_series"]].reset_index().to_dict("records"),
        "channels_with_effect_outside_placebo": list(sig.index),
        "channels_included": list(sig.index), "channels_excluded_as_noise": [c for c in chan.index if c not in sig.index],
        "inclusion_rule": "a channel's 2023 effect is applied only if its 2023 effect is outside the placebo 90% band (price_effects_segments.outside_placebo_90); otherwise the scenario equals the base",
        "customers_with_effect_outside_placebo_2023": cust[cust.outside_placebo_90].segment.tolist(),
        "customers_without_signal_2023": cust[~cust.outside_placebo_90].segment.tolist(),
        "by_rise_and_month": by_rise.to_dict("records"), "net_by_rise": net.to_dict("records"),
        "base_assumption": ("The base forecast assumes no pull-forward: the placebo test found no effect in the 2020-22 and 2024-26 rises "
                            "(D32); only the announced 2023 rise of 9% moved December and January, mainly in distributors and aftermarket. "
                            "The scenario is a what-if, not a forecast."),
    }


# ---------------------------------------------------------------------------------------------- 4.5
def orion_whatif(L: dict) -> tuple[pd.DataFrame, dict]:
    fc, ch = L["fc"], L["checks"]
    mid, ana = float(ch["shutdown_effect_p50"]), float(ch["shutdown_effect_analogue"])
    r = fc[fc.event_adjusted != ""].copy()
    r["unadjusted_p50"] = r.p50 / mid
    grid = [("no effect", 1.0), ("three quarters of normal", 0.75), ("base P50 factor (geometric midpoint)", mid),
            ("analogue (EV-038 strike)", ana), ("no orders", 0.0)]
    out = []
    for label, share in grid:
        for date, g in list(r.groupby("Date")) + [("Jul+Aug 2027", r)]:
            out.append({"what_if": label, "retained_share_of_normal": float(share), "depth": float(1 - share), "Date": date,
                        "orion_na_units_p50": float(g.unadjusted_p50.sum() * share), "unadjusted_units": float(g.unadjusted_p50.sum()),
                        "stored_base_p50_units": float(g.p50.sum()), "stored_p10_units": float(g.p10.sum()),
                        "stored_p90_units": float(g.p90.sum()), "series": int(g.groupby(KEY).ngroups),
                        "effect_side": "customer-side (demand), not a supply constraint"})
    t = pd.DataFrame(out)
    t["change_vs_base_p50"] = t.orion_na_units_p50 - t.stored_base_p50_units
    return t, {"p50_factor": mid, "analogue_factor": ana, "months": sorted(r.Date.unique()), "series": int(r.groupby(KEY).ngroups),
               "customer": "Orion Driveline", "region": "North America",
               "how_applied": ("forecast.py multiplies P50 by sqrt(analogue effect), P10 by the analogue effect and leaves P90 unadjusted on "
                               "rows where cust_shutdown > 0 (event_adjusted); the unadjusted P50 here is stored P50 / factor"),
               "units_by_month": t[(t.Date != "Jul+Aug 2027")].pivot_table(index="Date", columns="what_if",
                                                                         values="orion_na_units_p50").to_dict("index"),
               "label": "customer-side (demand): Orion is the customer, so its orders fall"}


# ---------------------------------------------------------------------------------------------- 4.6
def dormant_view(L: dict) -> tuple[pd.DataFrame, dict]:
    fc, panel = L["fc"], L["panel"]
    d = pd.read_parquet(OUT / "dormant_series.parquet")
    st = pd.read_parquet(OUT / "experiments" / "discovery_stats.parquet")
    st = st[(st.approach == "lost accounts") & st.variant.str.startswith("the 16 lost-account")].set_index("metric").value
    n, resumed = int(st["origin_series_cases"]), int(st["cases_with_order_in_next_19_months"])
    ub = 1 - 0.05 ** (1 / n) if resumed == 0 else float("nan")
    f = fc[fc.dormant]
    g = f.groupby(KEY).agg(forecast_rows=("p50", "size"), p50_sum=("p50", "sum"), p90_sum=("p90", "sum"),
                           Family_Code=("Family_Code", "first")).reset_index()
    g["p90_revenue_usd"] = f.assign(v=f.p90 * f.price_assumed).groupby(KEY).v.sum().reindex(pd.MultiIndex.from_frame(g[KEY])).to_numpy()
    t = d.merge(g, on=KEY, how="left").rename(columns={"zero_months": "zero_months_at_origin"})
    t["Customer_Name"] = t.set_index(KEY).index.map(_latest_customer(panel).to_dict().get)
    t["status"] = np.where(t.zero_months_at_origin >= LOST_MONTHS, "lost", "dormant")
    t["reactivation_prob_upper95"], t["resumed_cases"], t["cases_n"] = ub, resumed, n
    t = t.sort_values("p90_sum", ascending=False).reset_index(drop=True)
    return t, {
        "definition": (f"dormant: no order in the last 6 or more observed months after a history of orders (the rule in anomalies.dormant_series, "
                       f"DORMANT_MONTHS = 6); lost: dormant for {LOST_MONTHS} or more months, i.e. a full year of silence, longer than any "
                       "ordering cycle in the data (cycles go up to 6 months). The line at 12 is an analyst choice for communication; the model "
                       "treats both the same (P50 = 0, P90 = pre-stop monthly level)."),
        "series": int(len(t)), "rows": int(len(f)), "lost": int((t.status == "lost").sum()), "dormant": int((t.status == "dormant").sum()),
        "p50_sum": float(f.p50.sum()), "p90_sum": float(f.p90.sum()), "p90_revenue_usd": float((f.p90 * f.price_assumed).sum()),
        "origin_series_cases": n, "cases_resumed": resumed, "series_that_resumed": int(st["series_that_resumed"]),
        "reactivation_upper_95": ub, "bound_formula": "1 - 0.05^(1/N), exact one-sided 95% bound for 0 events in N cases",
        "p90_meaning": "P90 is the account's average monthly level in its 12 months before it stopped: an explicit 'account returns' case, not a probability-weighted expectation",
        "stop_overlap_with_eol": "not tested here; sprint 2 found nothing in the data that explains the stops",
    }


# ---------------------------------------------------------------------------------------------- 5.1
REASON_RULES = {   # reason -> (risk type, suggested action, owner), listed in priority order
    "lost account": ("lost account / reactivation risk", "Confirm with the customer whether the account is lost; keep P50 at zero and do not buy cover for the P90 case unless sales confirms a restart", "sales"),
    "planned customer shutdown": ("planned customer shutdown (demand)", "Confirm shutdown dates and depth with the customer; plan Jul-Aug 2027 on the Orion what-if table and re-check when the notice firms up", "sales"),
    "EOL run-down": ("end of life", "Confirm the last-buy and end-of-life date; plan run-down quantities and the successor ramp together", "product management"),
    "new launch, no history": ("launch without history", "Confirm launch date and first-order timing; plan on the launch curve band and review monthly against first orders", "product management"),
    "EV part: growth regime uncertain": ("EV growth regime", "Plan on the base; keep the decline and recovery EV scenarios open; review EV order intake monthly", "demand planner"),
    "forecast far from last 19 months": ("forecast far from recent run-rate", "Review with the customer for a demand shift or a data problem before relying on the forecast", "demand planner"),
    "no clear ordering pattern": ("ordering timing uncertain", "Plan on a monthly average rather than on predicted order months; agree buffer timing", "procurement"),
    "wide forecast range": ("wide forecast range", "Agree staged cover with procurement: plan to P50, hold the P90 gap as flexible capacity", "procurement"),
}


def _confidence(w: float) -> str:
    return "high" if w < CONF_HIGH else "medium" if w < CONF_MED else "low"


def action_table(L: dict, ev_sc: pd.DataFrame, dorm: pd.DataFrame) -> tuple[pd.DataFrame, list, dict]:
    fc = L["fc"]
    h = pd.read_parquet(OUT / "exception_headline.parquet")
    seg = pd.read_parquet(OUT / "backtest_segments.parquet")
    seg = seg[(seg.subset == "clean") & (seg.model == "hybrid")]
    w = {(r.segment_type, r.segment): float(r.wape) for r in seg.itertuples()}
    bp = pd.read_parquet(OUT / "backtest_predictions.parquet", columns=KEY + ["intermittency", "origin"])
    inter = bp.sort_values("origin").groupby(KEY).intermittency.last()
    cold = pd.read_parquet(OUT / "backtest_coldstart.parquet")
    cold = cold[cold.clean]
    cold_wape = float((cold.y - cold.p50).abs().sum() / max(cold.y.sum(), 1e-9))
    s = fc.groupby(KEY).agg(p50=("p50", "sum"), p90=("p90", "sum"), price=("price_assumed", "mean"), Customer_Name=("Customer_Name", "first"),
                            Powertrain=("Powertrain_Application", "first")).reset_index()
    s = h.merge(s, on=KEY, how="left", suffixes=("", "_fc"))
    order = list(REASON_RULES)
    rows = []
    for r in s.itertuples():
        reasons = [x.strip() for x in r.reasons.split(";")]
        reasons = sorted(reasons, key=lambda x: order.index(x) if x in order else 99)
        primary = reasons[0]
        risk, action, owner = REASON_RULES.get(primary, (primary, "Review", "demand planner"))
        extra = [REASON_RULES[x][1] for x in reasons[1:] if x in REASON_RULES]
        parts = [("Family_Code", r.Family_Code)]
        it = inter.get((r.SKU_ID, r.Region))
        if isinstance(it, str):
            parts.append(("intermittency", it))
        if "EV part: growth regime uncertain" in reasons:
            parts.append(("Powertrain_Application", "EV"))
        ws = {f"{a}={b}": w[(a, b)] for a, b in parts if (a, b) in w}
        if "new launch, no history" in reasons:
            ws["launch backtest"] = cold_wape
        basis, wv = max(ws.items(), key=lambda kv: kv[1]) if ws else ("none", float("nan"))
        rows.append({"series": f"{r.SKU_ID} | {r.Region}", "row_type": "series", "customer": r.Customer_Name, "Family_Code": r.Family_Code,
                     "expected_demand_p50_19m": float(r.p50), "p90_19m_row_sum": float(r.p90), "risk_type": risk,
                     "reasons_all": r.reasons, "units_at_risk": float(r.units_at_risk), "value_at_risk_usd": float(r.units_at_risk * r.price),
                     "suggested_action": action + ("; also: " + "; ".join(extra) if extra else ""), "owner": owner,
                     "confidence": _confidence(wv), "confidence_basis": f"worst backtest WAPE {wv:.3f} ({basis})"})
    # groups: EV parts, new launches, lost accounts (overlap the series rows above; do not add them together)
    e = fc[fc.Powertrain_Application == "EV"]
    ev_units = ev_sc.p50_recovery.sum() - ev_sc.p50_decline.sum()
    ev_val = float(((ev_sc.p50_recovery - ev_sc.p50_decline) * ev_sc.price_assumed).sum())
    nl = fc[fc.new_launch]
    dm = fc[fc.dormant]

    def grp(name, g, risk, units, value, reason_key, wv, basis):
        _, action, owner = REASON_RULES[reason_key]
        rows.append({"series": name, "row_type": "group", "customer": "", "Family_Code": "", "expected_demand_p50_19m": float(g.p50.sum()),
                     "p90_19m_row_sum": float(g.p90.sum()), "risk_type": risk, "reasons_all": reason_key, "units_at_risk": float(units),
                     "value_at_risk_usd": float(value), "suggested_action": action, "owner": owner, "confidence": _confidence(wv),
                     "confidence_basis": f"backtest WAPE {wv:.3f} ({basis})"})
    grp(f"All EV parts ({e.groupby(KEY).ngroups} series)", e, "EV growth regime (recovery minus decline scenario)", ev_units, ev_val,
        "EV part: growth regime uncertain", w[("Powertrain_Application", "EV")], "EV parts")
    grp(f"All new launches ({nl.groupby(KEY).ngroups} series)", nl, "launch without history (P90 minus P50)", (nl.p90 - nl.p50).sum(),
        ((nl.p90 - nl.p50) * nl.price_assumed).sum(), "new launch, no history", cold_wape, "launch backtest")
    grp(f"All lost / dormant accounts ({dm.groupby(KEY).ngroups} series)", dm, "reactivation risk (P90 units, P50 = 0)", dm.p90.sum(),
        (dm.p90 * dm.price_assumed).sum(), "lost account", w.get(("intermittency", "no demand"), float("nan")), "no-demand series")
    t = pd.DataFrame(rows).sort_values("value_at_risk_usd", ascending=False).reset_index(drop=True)
    t["rank"] = np.arange(1, len(t) + 1)
    port = t[t.row_type == "group"][["rank", "series", "row_type", "risk_type", "units_at_risk", "value_at_risk_usd", "suggested_action", "owner", "confidence"]]
    sers = t[t.row_type == "series"]
    top5 = sers.head(5).assign(rank=range(1, 6))[["rank", "series", "row_type", "risk_type", "units_at_risk", "value_at_risk_usd", "suggested_action", "owner", "confidence"]]
    return t, top5.to_dict("records"), port.to_dict("records"), {
        "series_rows": int(len(sers)), "group_rows": int((t.row_type == "group").sum()),
        "value_at_risk_exception_headline_usd": float(sers.value_at_risk_usd.sum()),
        "units_at_risk_exception_headline": float(sers.units_at_risk.sum()),
        "by_owner_value_usd": sers.groupby("owner").value_at_risk_usd.sum().to_dict(),
        "by_risk_type_value_usd": sers.groupby("risk_type").value_at_risk_usd.sum().to_dict(),
        "confidence_counts": sers.confidence.value_counts().to_dict(),
        "rules": {"confidence": f"worst backtest WAPE (final model hybrid, clean) over the series' family, intermittency class and, where it applies, EV or the launch backtest: high < {CONF_HIGH}, medium < {CONF_MED}, else low",
                  "value_at_risk": "units_at_risk (exception_headline) x the series' mean price_assumed over the 19 months",
                  "note": "group rows overlap the series rows; never add the two together"}}


# ---------------------------------------------------------------------------------------------- 5.2
def money_view(L: dict, actions: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    fc, hier = L["fc"], L["hier"]
    rows = []

    def add(section, key, metric, value, unit, note=""):
        rows.append({"section": section, "key": key, "metric": metric, "value": float(value), "unit": unit, "note": note})

    def rev_block(level_key, name, g, hh):
        rev = float(g.revenue_p50_usd.sum())
        price = (hh.revenue_p50_usd / hh.p50.replace(0, np.nan))
        hier_gap = float(((hh.p90 - hh.p50) * price).sum())
        row_gap = float(((g.p90 - g.p50) * g.price_assumed).sum())
        add("revenue", name, "revenue_p50_usd", rev, "USD")
        add("revenue", name, "revenue_p90_minus_p50_hierarchy_usd", hier_gap, "USD",
            "sum over months of (hierarchy P90 - P50) x that month's average price; months are summed, which overstates a 19-month interval")
        add("revenue", name, "revenue_p90_minus_p50_row_sum_usd", row_gap, "USD",
            "sum of row (P90 - P50) x price_assumed; row P90s do not add, so this is an upper-bound caveat figure")
        add("revenue", name, "units_p50", float(hh.p50.sum()), "units")
        add("revenue", name, "units_p90_hierarchy_month_sum", float(hh.p90.sum()), "units", "monthly P90s summed")
    rev_block("total", "Total", fc, hier[hier.level == "total"])
    for fam, g in fc.groupby("Family_Code"):
        rev_block("family", fam, g, hier[(hier.level == "family") & (hier.key == fam)])
    ser = actions[actions.row_type == "series"]
    add("value_at_risk", "exception headline series", "value_at_risk_usd", ser.value_at_risk_usd.sum(), "USD",
        "units_at_risk x mean price_assumed, 56 headline series; not additive with the group rows")
    for _, r in actions[actions.row_type == "group"].iterrows():
        add("value_at_risk", r.series, "value_at_risk_usd", r.value_at_risk_usd, "USD", r.risk_type)
    # cost view
    qc = pd.read_parquet(OUT / "quantile_choice.parquet")
    a = qc[qc.source.str.startswith("(a)") & (qc.subset == "all")].iloc[0]
    sc = pd.read_parquet(OUT / "scorecard.parquet")
    fin = sc[sc.candidate == "sprint 3 final (ensemble)"].iloc[0]
    vol = float(fc.p50.sum())
    price = float(fc.revenue_p50_usd.sum() / fc.point_forecast.sum())
    bp = pd.read_parquet(OUT / "backtest_predictions.parquet", columns=["y", "hybrid", "p90", "clean"])
    bp = bp[bp.clean]
    y = bp.y.to_numpy(float)
    split = {}
    for plan, col in (("P50", "hybrid"), ("P90", "p90")):
        q = bp[col].to_numpy(float)
        split[plan] = (float(np.clip(q - y, 0, None).sum() / y.sum()), float(np.clip(y - q, 0, None).sum() / y.sum()))
    for plan in ("P50", "P90"):
        hs, ss = split[plan]
        add("cost_view", f"plan on {plan}", "holding_units_per_actual_unit", hs, "ratio", "backtest, clean rows, final model: units over actual")
        add("cost_view", f"plan on {plan}", "shortage_units_per_actual_unit", ss, "ratio", "backtest, clean rows: units under actual")
        add("cost_view", f"plan on {plan}", "holding_units_on_forecast_volume", hs * vol, "units", "ratio x forecast P50 volume")
        add("cost_view", f"plan on {plan}", "shortage_units_on_forecast_volume", ss * vol, "units", "ratio x forecast P50 volume")
        for k in (2, 4, 9):
            c = float(fin[f"cost_p50_r{k}"]) if plan == "P50" else float(a[f"cost_p90_r{k}"])
            src = "scorecard.parquet" if plan == "P50" else "quantile_choice.parquet"
            add("cost_view", f"plan on {plan}", f"cost_ratio_{k}", c, "cost units per actual unit",
                f"holding 1 per unit over, shortage {k} per unit under, from {src}")
            add("cost_view", f"plan on {plan}", f"cost_ratio_{k}_on_forecast_volume", c * vol, "cost units",
                "unit cost x forecast P50 volume; 1 cost unit = 1 unit of holding cost, no currency in the data")
            add("cost_view", f"plan on {plan}", f"cost_ratio_{k}_usd_equivalent", c * vol * price, "USD-equivalent",
                "cost units x average price_assumed: an order-of-magnitude scale only, true holding cost per unit is not in the data")
    t = pd.DataFrame(rows)
    fam = t[(t.section == "revenue") & (t.metric == "revenue_p90_minus_p50_hierarchy_usd") & (t.key != "Total")]
    return t, {
        "revenue_p50_usd": float(fc.revenue_p50_usd.sum()),
        "revenue_p90_minus_p50_hierarchy_total_usd": float(t[(t.key == "Total") & (t.metric == "revenue_p90_minus_p50_hierarchy_usd")].value.iloc[0]),
        "revenue_p90_minus_p50_row_sum_usd": float(t[(t.key == "Total") & (t.metric == "revenue_p90_minus_p50_row_sum_usd")].value.iloc[0]),
        "family_revenue_p90_minus_p50_hierarchy_sum_usd": float(fam.value.sum()),
        "value_at_risk_exceptions_usd": float(ser.value_at_risk_usd.sum()),
        "cost_view_unit_costs": {f"P90_r{k}": float(a[f"cost_p90_r{k}"]) for k in (2, 4, 9)} | {f"P50_r{k}": float(fin[f"cost_p50_r{k}"]) for k in (2, 4, 9)},
        "holding_shortage_ratios": {p: {"holding": v[0], "shortage": v[1]} for p, v in split.items()},
        "average_price_assumed": price}


# ---------------------------------------------------------------------------------------------- 5.5
def missing_insights(L: dict, dorm: pd.DataFrame, ev_sum: dict) -> tuple[pd.DataFrame, dict]:
    fc, panel, master = L["fc"], L["panel"], L["master"]
    months = sorted(panel.Date.unique())
    start = months[-24]
    cust = _latest_customer(panel)
    out = []

    def add(insight, df, **cols):
        d = df.copy()
        d["insight"] = insight
        for k, v in cols.items():
            d[k] = v
        out.append(d)

    p50 = fc.groupby(KEY).p50.sum().rename("forecast_p50_19m")
    # stockout corrections in the last 24 months
    s = panel[panel.demand_flag.isin(STOCKOUT_FLAGS) & (panel.Date >= start)].copy()
    s["added"] = s.demand - s.Units_Sold.fillna(0)
    g = s.groupby(KEY).agg(months=("Date", "size"), units_added=("added", "sum"),
                           units_added_gross=("added", lambda x: x[x > 0].sum())).reset_index()
    base24 = panel[panel.Date >= start].groupby(KEY).demand.sum().rename("demand_last24")
    g = g.merge(base24.reset_index(), on=KEY, how="left").merge(p50.reset_index(), on=KEY, how="left")
    g["added_share_of_last24"] = g.units_added / g.demand_last24.replace(0, np.nan)
    g["Customer_Name"] = g.set_index(KEY).index.map(cust.to_dict().get)
    g = g.sort_values("units_added", ascending=False)
    add("stockout correction in last 24 months", g.rename(columns={"months": "value", "units_added": "units"}).assign(unit="reconstructed months"))
    # ordering-cycle changes in the last 24 months
    a = pd.read_parquet(OUT / "anomaly_register.parquet")
    cy = a[(a.type == "ordering-cycle change") & (a.Date >= start)].copy()
    cy["Customer_Name"] = cy.set_index(KEY).index.map(cust.to_dict().get)
    cy = cy.merge(p50.reset_index(), on=KEY, how="left")
    add("ordering-cycle change in last 24 months", cy.rename(columns={"magnitude": "value", "reason": "detail"})[
        KEY + ["Date", "Customer_Name", "value", "magnitude_unit", "detail", "forecast_p50_19m"]])
    # reactivation risk
    add("reactivation risk (lost / dormant)", dorm.rename(columns={"p90_sum": "units", "zero_months_at_origin": "value"})[
        KEY + ["Customer_Name", "status", "value", "units", "last_order"]].assign(unit="months without order; units = P90 sum"))
    # launches and analogue quality
    nl = fc[fc.new_launch]
    lg = nl.groupby(KEY).agg(p50=("p50", "sum"), p90=("p90", "sum"), first_month=("Date", "min"), Customer_Name=("Customer_Name", "first")).reset_index()
    m = master.set_index("SKU_ID")
    lg["Replaces_SKU"] = lg.SKU_ID.map(m.Replaces_SKU)
    obs = panel[panel.demand.notna()].groupby(KEY).Date.nunique().rename("n")
    lg["predecessor_history_months_same_region"] = [int(obs.get((p, rg), 0)) if isinstance(p, str) else 0
                                                    for p, rg in zip(lg.Replaces_SKU, lg.Region)]
    cold = pd.read_parquet(OUT / "backtest_coldstart.parquet")
    cold = cold[cold.clean]
    cw = cold.groupby("launch_level_source").apply(lambda x: (x.y - x.p50).abs().sum() / max(x.y.sum(), 1e-9)).to_dict()
    lg["analogue"] = np.where(lg.predecessor_history_months_same_region >= 12, "predecessor in same region (blend)",
                              "no usable predecessor: family-region reference only")
    lg["backtest_wape_of_method"] = lg.analogue.map({"predecessor in same region (blend)": cw.get("blend with predecessor"),
                                                      "no usable predecessor: family-region reference only": cw.get("family-region reference")})
    add("launch and analogue quality", lg.rename(columns={"p50": "units", "predecessor_history_months_same_region": "value"}).assign(
        unit="months of predecessor history in region"))
    # P90 exposure by family (units)
    hh = L["hier"]
    fam = hh[hh.level == "family"].groupby("key").agg(p50=("p50", "sum"), p90=("p90", "sum")).reset_index()
    fam["units"] = fam.p90 - fam.p50
    add("P90 exposure by family", fam.rename(columns={"key": "Family_Code"})[["Family_Code", "units", "p50", "p90"]].assign(unit="hierarchy P90 - P50, months summed"))
    # master data reliability
    un = pd.read_parquet(CLEAN / "sales_unresolved.parquet")
    add("master data: unresolved region rows", un.rename(columns={"Units_Sold": "units", "region_flag": "detail", "Date": "Date"})[
        ["Date", "SKU_ID", "Customer_Name", "units", "detail", "Record_ID"]].assign(unit="units"))
    rf = panel[panel.region_flag.eq("recovered")].groupby(KEY).size().rename("value").reset_index()
    add("master data: region recovered rows", rf.assign(unit="rows", detail="region filled from rule, not in the source"))
    pa = panel[~panel.price_flag.isin(PRICE_OK_FLAGS) & panel.price_flag.notna()]
    pg = pa.groupby("SKU_ID").agg(value=("price_flag", "size"), detail=("price_flag", lambda x: "; ".join(sorted(set(x))))).reset_index()
    add("master data: SKUs with price anomalies", pg.assign(unit="rows"))
    ins = pd.concat(out, ignore_index=True)
    for c in ["Region", "Customer_Name", "SKU_ID", "Date", "detail", "unit", "magnitude_unit", "Family_Code", "status", "last_order", "analogue"]:
        if c not in ins:
            ins[c] = pd.NA
    summary = {
        "window_last24": [start, months[-1]],
        "stockout_corrections": {"series": int(len(g)), "months": int(g.months.sum()), "units_added_net": float(g.units_added.sum()),
                                 "units_added_gross": float(g.units_added_gross.sum()),
                                 "share_of_last24_demand": float(g.units_added.sum() / panel[panel.Date >= start].demand.sum()),
                                 "top5": g.head(5)[KEY + ["months", "units_added", "forecast_p50_19m"]].to_dict("records"),
                                 "reading": "units_added = reconstructed demand minus shipped units in months that fall in the last 24 months, where the cycle and level models learn from them"},
        "cycle_changes": {"series": int(cy.groupby(KEY).ngroups), "entries": int(len(cy)),
                          "customers": cy.Customer_Name.value_counts().head(5).to_dict(),
                          "forecast_p50_of_those_series": float(cy.drop_duplicates(KEY).forecast_p50_19m.sum())},
        "reactivation": {"series": int(len(dorm)), "p90_units": float(dorm.p90_sum.sum())},
        "launches": {"series": int(len(lg)), "without_usable_predecessor": int((lg.analogue.str.startswith("no usable")).sum()),
                     "backtest_wape_by_method": {k: float(v) for k, v in cw.items()},
                     "launch_units_p50": float(lg.p50.sum()), "launch_units_p90": float(lg.p90.sum())},
        "p90_exposure_by_family_units": fam.set_index("key").units.to_dict(),
        "master_data": {"unresolved_rows": int(len(un)), "unresolved_units": float(un.Units_Sold.sum()),
                        "region_recovered_rows": int(rf.value.sum()), "region_recovered_series": int(len(rf)),
                        "skus_with_price_anomalies": int(len(pg)), "price_anomaly_rows": int(pg.value.sum()),
                        "price_flags_counted_as_benign": PRICE_OK_FLAGS},
    }
    return ins, summary


# ---------------------------------------------------------------------------------------------- section 7
def filter_context(L: dict) -> pd.DataFrame:
    fc, panel = L["fc"], L["panel"]
    seg = pd.read_parquet(OUT / "backtest_segments.parquet")
    seg = seg[(seg.subset == "clean") & (seg.model == "hybrid")].set_index(["segment_type", "segment"]).wape
    last12 = _months_back(panel.Date.max(), 12)
    obs = panel[panel.demand.notna()]
    rows = []
    for dim in ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application"]:
        for key, g in fc.groupby(dim):
            h = obs[obs[dim] == key]
            wv = seg.get((dim, key), np.nan)
            n_series = int(g.groupby(KEY).ngroups)
            flag = "thin selection: few series, read intervals with care" if n_series < THIN_SERIES else "ok"
            rows.append({"dimension": dim, "key": key, "forecast_rows": int(len(g)), "series": n_series,
                         "history_rows": int(len(h)), "history_months": int(h.Date.nunique()), "history_first": h.Date.min(), "history_last": h.Date.max(),
                         "active_series_last12": int(h[h.Date.isin(last12) & (h.demand > 0)].groupby(KEY).ngroups),
                         "backtest_wape_clean": float(wv), "reliability": _confidence(wv) if wv == wv else "unknown",
                         "reliability_flag": flag, "interval_available": dim != "Powertrain_Application"})
    return pd.DataFrame(rows)


def three_series() -> tuple[pd.DataFrame, dict]:
    D = OUT / "dashboard"
    t = pd.concat([pd.read_parquet(D / "monthly_total.parquet"), pd.read_parquet(D / "monthly_family.parquet")], ignore_index=True)
    t = t.rename(columns={"shipped_units": "shipments_units", "demand": "reconstructed_demand_units", "p50": "forecast_p50_units",
                          "p10": "forecast_p10_units", "p90": "forecast_p90_units"})
    t["series_kind"] = np.where(t.kind == "history",
                                "history: shipments = units shipped; reconstructed demand = shipments corrected for stockouts, backorders and missing months",
                                "forecast: model P50 of reconstructed demand, not of shipments")
    cols = ["grain", "Family_Code", "Date", "kind", "shipments_units", "reconstructed_demand_units", "forecast_p50_units",
            "forecast_p10_units", "forecast_p90_units", "series_kind"]
    t = t[cols]
    h, f = t[t.kind == "history"], t[t.kind == "forecast"]
    tot = t[t.grain == "total"]
    return t, {"confirmed": bool(f.shipments_units.isna().all() and f.reconstructed_demand_units.isna().all()
                                 and h.forecast_p50_units.isna().all()),
               "history_shipments_total": float(tot[tot.kind == "history"].shipments_units.sum()),
               "history_reconstructed_demand_total": float(tot[tot.kind == "history"].reconstructed_demand_units.sum()),
               "history_reconstruction_gap_units": float(tot[tot.kind == "history"].reconstructed_demand_units.sum()
                                                         - tot[tot.kind == "history"].shipments_units.sum()),
               "months_history": int(tot[tot.kind == "history"].Date.nunique()), "months_forecast": int(tot[tot.kind == "forecast"].Date.nunique()),
               "note": "dashboard/monthly_* already hold shipped_units, demand and p50 as separate columns; history rows have no p50, forecast rows have no shipments or demand. "
                       "The forecast is a forecast of reconstructed demand, so its natural comparison in history is the demand column, not shipments."}


def landing(L: dict, tops: list, money: dict, ev_sum: dict) -> dict:
    hier, panel, master, events = L["hier"], L["panel"], L["master"], L["events"]
    tot = hier[hier.level == "total"].sort_values("Date")
    months = sorted(panel.Date.unique())
    f12 = tot.head(12)
    h12 = panel[panel.Date.isin(months[-12:])]
    h12p = panel[panel.Date.isin(months[-24:-12])]
    sc = pd.read_parquet(OUT / "scorecard.parquet")
    fin = sc[sc.candidate == "sprint 3 final (ensemble)"].iloc[0]
    qc = pd.read_parquet(OUT / "quantile_choice.parquet")
    qa = qc[qc.source.str.startswith("(a)") & (qc.subset == "all")].iloc[0]
    lab = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
    fut = events[events.Start_Month > months[-1]]
    ev_rows = fut[fut.Event_Type != "Price Change"][["Event_ID", "Event_Type", "Start_Date", "End_Date", "Scope_Value", "Description"]]
    pr = fut[fut.Event_Type == "Price Change"][["Event_ID", "Start_Date", "Pct", "Description"]]
    ln = master[master.Launch_Date > months[-1]][["SKU_ID", "Launch_Date", "Replaces_SKU", "Lifecycle_Status"]]
    eol = master[master.EOL_Date.notna() & (master.EOL_Date > months[-1])][["SKU_ID", "EOL_Date", "Lifecycle_Status"]]
    return {
        "forecast_window": [tot.Date.iloc[0], tot.Date.iloc[-1]],
        "forecast_p50_19m_units": float(tot.p50.sum()),
        "forecast_p50_first12m_units": float(f12.p50.sum()),
        "range_first12m_sum_of_monthly_p10_p90": [float(f12.p10.sum()), float(f12.p90.sum())],
        "range_19m_sum_of_monthly_p10_p90": [float(tot.p10.sum()), float(tot.p90.sum())],
        "range_note": "the range is the sum of the monthly total-level P10 and P90 from forecast_hierarchy; monthly errors partly offset, so a true 12 or 19 month interval is narrower",
        "next_month": {"Date": tot.Date.iloc[0], "p10": float(tot.p10.iloc[0]), "p50": float(tot.p50.iloc[0]), "p90": float(tot.p90.iloc[0])},
        "history_last12_demand_units": float(h12.demand.sum()), "history_last12_shipments_units": float(h12.Units_Sold.sum()),
        "history_prior12_demand_units": float(h12p.demand.sum()),
        "change_vs_last12_demand": float(f12.p50.sum() / h12.demand.sum() - 1),
        "change_last12_vs_prior12_demand": float(h12.demand.sum() / h12p.demand.sum() - 1),
        "backtest_reliability": {"model": "final ensemble (scorecard 'sprint 3 final (ensemble)')", "row_wape": lab(float(fin.row_wape)),
                                 "wape_month_total": lab(float(fin.wape_month_total)), "bias": lab(float(fin.bias)),
                                 "late_wape": lab(float(fin.late_wape)), "interval_coverage_80_all_origins": float(qa.coverage_80),
                                 "scope": "rolling-origin backtest, clean rows, 5 origins 2023-04..2025-03; this is past accuracy, not the future forecast"},
        "revenue_p50_usd": money["revenue_p50_usd"], "value_at_risk_exceptions_usd": money["value_at_risk_exceptions_usd"],
        "revenue_p90_minus_p50_hierarchy_total_usd": money["revenue_p90_minus_p50_hierarchy_total_usd"],
        "top_exceptions": tops,
        "upcoming": {"launches": ln.sort_values("Launch_Date").to_dict("records"), "eols": eol.sort_values("EOL_Date").to_dict("records"),
                     "price_rises": pr.to_dict("records"), "events": ev_rows.sort_values("Start_Date").to_dict("records")},
    }


def definitions(qa: pd.Series) -> dict:
    cov = float(qa.coverage_80)
    return {
        "P50": "The middle case: demand is as likely to come in above it as below it. Use it as the expected demand.",
        "P10": "The low case: demand should fall below it only about one time in ten.",
        "P90": "The high case: demand should rise above it only about one time in ten. Planning to P90 covers nine cases in ten but buys extra stock in most months.",
        "range": f"P10 to P90 is an 80% range. In the backtest the actual fell inside it {cov:.0%} of the time.",
        "adding": "Quantiles do not add up across rows or months. Totals and families use their own range from the hierarchy; the row P90 sum is a ceiling, not a P90.",
        "lost_accounts": "For accounts that stopped ordering, P50 is zero and P90 is the level they used to order: it shows what is at stake if they return, not a probability.",
    }


# ---------------------------------------------------------------------------------------------- run / render
def _save(df: pd.DataFrame, name: str) -> None:
    df.to_parquet(REV / name, index=False)


def run() -> dict:
    REV.mkdir(parents=True, exist_ok=True)
    L = _loads()
    macro = pd.read_parquet(CLEAN / "macro_clean.parquet")
    ev_sc, ev_dr, ev_sum = ev_scenarios(L)
    _save(ev_sc, "plan_ev_scenarios.parquet")
    _save(ev_dr, "plan_ev_decline_drivers.parquet")
    mt, mac_sum = macro_interval_test(macro)
    _save(mt, "plan_macro_interval_test.parquet")
    pr, pr_eff, pr_sum = price_scenarios(L)
    _save(pr, "plan_price_scenario.parquet")
    _save(pr_eff, "plan_price_2023_effects.parquet")
    orw, or_sum = orion_whatif(L)
    _save(orw, "plan_orion_whatif.parquet")
    dm, dm_sum = dormant_view(L)
    _save(dm, "plan_dormant.parquet")
    act, tops, port, act_sum = action_table(L, ev_sc, dm)
    _save(act, "plan_actions.parquet")
    money, money_sum = money_view(L, act)
    _save(money, "plan_money.parquet")
    ins, ins_sum = missing_insights(L, dm, ev_sum)
    ins_sum["price_pull_forward_by_channel"] = pr.groupby("channel").agg(base=("base", "sum"), scenario=("scenario", "sum")).assign(
        delta=lambda d: d.scenario - d.base).reset_index().to_dict("records")
    _save(ins, "plan_insights_detail.parquet")
    fcx = filter_context(L)
    _save(fcx, "plan_filter_context.parquet")
    ts, ts_sum = three_series()
    _save(ts, "plan_three_series.parquet")
    qa = pd.read_parquet(OUT / "quantile_choice.parquet")
    qa = qa[qa.source.str.startswith("(a)") & (qa.subset == "all")].iloc[0]
    summary = {
        "landing": landing(L, tops, money_sum, ev_sum),
        "top5_decisions_for_tomorrow": tops,
        "portfolio_decisions": port,
        "ev_scenarios": ev_sum, "macro_interval_test": mac_sum, "price_pull_forward": pr_sum, "orion_what_if": or_sum,
        "dormant": dm_sum, "actions": act_sum, "money": money_sum, "missing_insights": ins_sum,
        "filter_context": {"rows": int(len(fcx)), "thin_selections": fcx[fcx.reliability_flag != "ok"][["dimension", "key", "series"]].to_dict("records"),
                           "thin_rule": f"fewer than {THIN_SERIES} series",
                           "warnings": ["P10 and P90 exist for total, family, region, channel, customer and family x region; powertrain and other cross-cuts have P50 only",
                                        "row-level P90s do not add; aggregate P90 must come from forecast_hierarchy",
                                        "backtest accuracy is past performance and must not be shown as part of the forecast series"]},
        "three_series": ts_sum,
        "definitions": definitions(qa),
        "p90_demand_exposure": {
            "file": "outputs/dashboard/p90_demand_exposure.parquet (same content as procurement_plan.parquet, plus a note column; the old file is kept)",
            "meaning": "P90 demand exposure: the high-case demand by family, region and month. It is not a procurement plan.",
            "inputs_a_real_plan_needs": ["on-hand and in-transit inventory by SKU and site", "supplier lead times by SKU", "minimum order quantities and pack sizes",
                                         "open purchase orders and customer orders", "safety-stock or service-level policy by family",
                                         "unit holding and shortage cost (only the 2:4:9 ratios are assumed here)"]},
    }
    with open(REV / "plan_summary.json", "w") as fh:
        json.dump(summary, fh, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    return {"files": sorted(p.name for p in REV.glob("plan_*")), "action_rows": int(len(act)),
            "ev_units": ev_sum["units"], "dormant_rows": dm_sum["rows"], "macro_kept": mac_sum["kept_any"]}


def _fmt(v, c=""):
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (float, np.floating)):
        if v != v:
            return ""
        if abs(v) < 0.0005:
            return "0"
        if c == "change" or c.endswith("units") or c.startswith("units") or c.endswith("p50") or c.endswith("base") or c in ("scenario", "delta"):
            return f"{v:,.0f}"
        if "share" in c or "wape" in c or c.endswith("pct") or "prob" in c or "coverage" in c or "pinball" in c or c in ("effect_2023", "dec_excess", "jan_excess"):
            return f"{v:.3f}"
        return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.3f}"
    if isinstance(v, (int, np.integer)):
        return f"{v:,}"
    return str(v).replace("|", "/")


def _md(df: pd.DataFrame, cols: list[str] | None = None, n: int | None = None) -> str:
    d = df if cols is None else df[cols]
    d = d.head(n) if n else d
    head = "| " + " | ".join(d.columns) + " |\n|" + "|".join("---" for _ in d.columns) + "|\n"
    return head + "\n".join("| " + " | ".join(_fmt(v, c) for c, v in zip(d.columns, r)) + " |" for r in d.itertuples(index=False)) + "\n"


def render() -> str:
    S = _j(REV / "plan_summary.json")
    rd = lambda n: pd.read_parquet(REV / n)
    ev, mac, pr, orn, dm, act, mo, mi = (S[k] for k in ["ev_scenarios", "macro_interval_test", "price_pull_forward", "orion_what_if",
                                                          "dormant", "actions", "money", "missing_insights"])
    ld = S["landing"]
    L = []
    w = L.append
    w("# Planning view: scenarios, actions and money\n")
    w("Generated by `celeris.review_planning`. Every number below is read from the stored outputs in `outputs/review/`; "
      "none is typed by hand. Units are forecast units unless stated.\n")
    w("## Top 5 decisions for tomorrow\n")
    w("Series-level actions only, ranked by value at risk (units at risk x price assumed).\n")
    w(_md(pd.DataFrame(S["top5_decisions_for_tomorrow"]), ["rank", "series", "risk_type", "units_at_risk", "value_at_risk_usd", "owner", "confidence"]))
    w("\nPortfolio decisions (groups that overlap the series above; not part of the ranking):\n")
    w(_md(pd.DataFrame(S["portfolio_decisions"]), ["series", "risk_type", "units_at_risk", "value_at_risk_usd", "owner", "confidence"]))
    w("\n## Landing numbers\n")
    nm = ld["next_month"]
    w(f"- Forecast P50 {ld['forecast_window'][0]} to {ld['forecast_window'][1]}: {ld['forecast_p50_19m_units']:,.0f} units "
      f"({ld['forecast_p50_first12m_units']:,.0f} in the first 12 months); revenue P50 ${ld['revenue_p50_usd']:,.0f}.")
    w(f"- First 12 months against the last 12 months of reconstructed demand: {ld['change_vs_last12_demand']:+.1%} "
      f"(the last 12 months were {ld['change_last12_vs_prior12_demand']:+.1%} against the 12 before).")
    w(f"- Next month ({nm['Date']}): P10 {nm['p10']:,.0f}, P50 {nm['p50']:,.0f}, P90 {nm['p90']:,.0f}. "
      f"Sum of monthly P10 to P90 over 12 months: {ld['range_first12m_sum_of_monthly_p10_p90'][0]:,.0f} to {ld['range_first12m_sum_of_monthly_p10_p90'][1]:,.0f}. "
      f"Note: {ld['range_note']}.")
    b = ld["backtest_reliability"]
    w(f"- Backtest reliability (past accuracy, {b['scope']}): row WAPE {b['row_wape']:.3f}, monthly total WAPE {b['wape_month_total']:.3f}, "
      f"80% interval coverage {b['interval_coverage_80_all_origins']:.3f}.")
    w(f"- Value at risk on exception series: ${ld['value_at_risk_exceptions_usd']:,.0f}. Revenue P90 minus P50 (hierarchy total): "
      f"${ld['revenue_p90_minus_p50_hierarchy_total_usd']:,.0f}.\n")
    up = ld["upcoming"]
    w("Upcoming, with dates (from the SKU master and the event file):\n")
    w("- Launches: " + "; ".join(f"{x['SKU_ID']} {x['Launch_Date']} (replaces {x['Replaces_SKU']})" for x in up["launches"]) + ".")
    w("- End of life: " + "; ".join(f"{x['SKU_ID']} {x['EOL_Date']}" for x in up["eols"]) + ".")
    w("- Price rises: " + "; ".join(f"{x['Event_ID']} {x['Start_Date']} +{x['Pct']}%" for x in up["price_rises"]) + ".")
    w("- Events: " + "; ".join(f"{x['Event_ID']} {x['Start_Date']} to {x['End_Date']} ({x['Scope_Value']}: {x['Description']})" for x in up["events"]) + ".\n")

    w("## What P10, P50 and P90 mean\n")
    for k, v in S["definitions"].items():
        w(f"- **{k}**: {v}")
    w("\n## 4.1 EV scenarios\n")
    w(ev["method"] + "\n")
    g = ev["growth"]
    w(f"Growth rates read from `ev_switch.json`: 12 months {g['decline_12m']:+.3f}, 6 months {g['recovery_6m']:+.3f} (3 months {g['also_3m']:+.3f}). "
      f"{ev['ev_series']} EV series; the scenarios are applied to {ev['ev_series_scenario_applies']} of them.\n")
    u = ev["units"]
    w(_md(pd.DataFrame([{"scenario": k, "EV units": u[k], "vs flat": u[k] - u["flat"], "share of company P50": ev["share_of_company_p50"][k]}
                        for k in ("decline", "flat", "recovery")])))
    w(f"\nThe flat series is the stored forecast P50 (check: {ev['flat_equals_forecast_p50']}). The same level method at 0% growth gives "
      f"{ev['level_path_at_zero_growth_total']:,.0f} units, which is how far the base sits from a plain trailing-12-month level; the switch-off forecast is {ev['switch_off_total']:,.0f}.\n")
    for k in ("decline", "recovery"):
        w(f"Top 10 SKUs driving the {k} difference from base:\n")
        w(_md(pd.DataFrame(ev[f"top10_{k}"]).rename(columns={"key": "SKU", "diff_vs_base": "units vs base"})))
    c = ev["p90_cover"]
    w(f"\n**Does EV P90 cover the recovery case?** Row P90 sum for EV parts {c['ev_p90_row_sum']:,.0f} against recovery {c['recovery_total']:,.0f}: "
      f"{'yes' if c['row_p90_covers_recovery_total'] else 'no'} ({c['months_recovery_within_row_p90']} of {c['months']} months). "
      f"The row sum is a ceiling because row P90s do not add. {c['proxy_note']}: {c['ev_p90_total_ratio_proxy']:,.0f}, "
      f"{'covers' if c['proxy_covers_recovery_total'] else 'does not cover'} the recovery total ({c['months_recovery_within_proxy_p90']} of {c['months']} months). "
      f"forecast_hierarchy has a powertrain level: {c['powertrain_level_in_forecast_hierarchy']}.\n")
    dh = ev["decline_history"]
    sk, cu = dh["by_sku_all_ev"], dh["by_customer"]
    w(f"**Is the 12-month EV decline customer-specific or SKU-concentrated?** {dh['verdict']}. "
      f"{dh['window_last12'][0]} to {dh['window_last12'][1]} against {dh['window_prior12'][0]} to {dh['window_prior12'][1]}: EV demand changed by "
      f"{sk['net_change']:,.0f} units across {sk['n_keys']} SKUs, {sk['n_down']} down. The five largest falls total {sk['top5_change']:,.0f} "
      f"({sk['top5_share_of_net_fall']:.0%} of the net fall; {sk['top5_share_of_gross_decline']:.0%} of all declines). "
      f"By customer: {cu['n_down']} of {cu['n_keys']} customers fell, the largest customer fall is {dh['largest_customer_share_of_net_fall']:.0%} of the net fall; "
      f"the customers behind the five biggest SKUs changed by "
      + ", ".join(f"{k} {v:,.0f}" for k, v in dh["top5_sku_customer_changes"].items()) + f" (total {dh['top5_sku_total_change']:,.0f}). Same-store series only (both years active): "
      f"{dh['same_store_series']} series, {dh['same_store_growth']:+.3f}, {dh['same_store_series_change']:,.0f} units. Rule: {dh['verdict_rule']}.\n")
    dr = rd("plan_ev_decline_drivers.parquet")
    w(_md(dr[dr.view == "history_customer"], ["key", "units_last12", "units_prior12", "change"]))

    w("\n## 4.3 Macro as a monitoring signal\n")
    w(mac["design"] + "\n")
    mt = rd("plan_macro_interval_test.parquet")
    w(_md(mt[mt.row_type == "score"], ["indicator", "subset", "k_fitted_on_early", "pinball_p10_current", "pinball_p10_widened",
                                        "pinball_p90_current", "pinball_p90_widened", "coverage_80_current", "coverage_80_widened", "verdict"]))
    w("\nResult: " + ("; ".join(f"{k}: {'keep' if v['keep'] else 'reject'} (k = {v['k_fitted_on_early']:.2f}, late pinball sum {v['late_pinball_sum_current']:.4f} to {v['late_pinball_sum_widened']:.4f})"
                                for k, v in mac["results"].items())) +
      ". The lead-lag result stays a correlational monitoring signal; it does not enter the P50 or the stored intervals.\n")

    w("## 4.4 Price rises and pull-forward\n")
    w(pr["base_assumption"] + "\n")
    w("The 2023 pull-forward by channel and customer (December excess against a normal December, January excess likewise):\n")
    pe = rd("plan_price_2023_effects.parquet")
    w(_md(pe[pe.segment_type == "Sales_Channel"], ["segment", "n_series", "dec_excess", "jan_excess", "outside_placebo_90"]))
    w("")
    w(_md(pe[pe.segment_type == "Customer_Name"], ["segment", "n_series", "dec_excess", "jan_excess", "outside_placebo_90"]))
    w(f"\nCustomers without a measurable 2023 signal: {', '.join(pr['customers_without_signal_2023']) or 'none'}.\n")
    w(pr["method"] + f" (channels included: {', '.join(pr['channels_included'])}; excluded as noise: {', '.join(pr['channels_excluded_as_noise'])}). Rise sizes from forecast_checks.json: {pr['rises_assumed_pct']}.\n")
    sc = rd("plan_price_scenario.parquet")
    w(_md(sc, ["Date", "channel", "month_role", "rise_pct", "effect_2023", "base", "scenario", "delta"]))

    w("\n## 4.5 Orion shutdown depth (customer-side, demand)\n")
    w(f"{orn['label']}. {orn['how_applied']}. Base factor {orn['p50_factor']:.3f}, analogue {orn['analogue_factor']:.3f}; "
      f"{orn['series']} Orion North America series in {', '.join(orn['months'])}.\n")
    ot = rd("plan_orion_whatif.parquet")
    w(_md(ot, ["what_if", "retained_share_of_normal", "depth", "Date", "orion_na_units_p50", "change_vs_base_p50", "stored_p10_units", "stored_p90_units"]))

    w("\n## 4.6 Lost versus dormant accounts\n")
    w(dm["definition"] + "\n")
    w(f"{dm['series']} series ({dm['lost']} lost, {dm['dormant']} dormant), {dm['rows']} forecast rows, P50 {dm['p50_sum']:,.0f}, "
      f"P90 sum {dm['p90_sum']:,.0f} units (${dm['p90_revenue_usd']:,.0f} at price assumed). {dm['p90_meaning']}.\n")
    w(f"Reactivation: {dm['cases_resumed']} of {dm['origin_series_cases']} backtest origin-series cases resumed ({dm['series_that_resumed']} series). "
      f"Upper bound ({dm['bound_formula']}): {dm['reactivation_upper_95']:.4f} ({dm['reactivation_upper_95']:.1%}). Overlap with EOL or platform changes: {dm['stop_overlap_with_eol']}.\n")
    w(_md(rd("plan_dormant.parquet"), ["SKU_ID", "Region", "Customer_Name", "status", "zero_months_at_origin", "last_order", "p90_sum", "p90_revenue_usd"]))

    w("\n## 5.1 Action table\n")
    w("`plan_actions.parquet`: one row per exception-headline series, plus EV, launch and lost-account groups, sorted by value at risk. "
      f"Rules: confidence = {act['rules']['confidence']}. Value at risk = {act['rules']['value_at_risk']}. {act['rules']['note'].capitalize()}.\n")
    w(f"{act['series_rows']} series rows, value at risk ${act['value_at_risk_exception_headline_usd']:,.0f}; by owner: "
      + ", ".join(f"{k} ${v:,.0f}" for k, v in act["by_owner_value_usd"].items()) + ". Confidence: "
      + ", ".join(f"{k} {v}" for k, v in act["confidence_counts"].items()) + ".\n")
    w(_md(rd("plan_actions.parquet"), ["rank", "series", "row_type", "expected_demand_p50_19m", "p90_19m_row_sum", "risk_type", "units_at_risk",
                                        "value_at_risk_usd", "owner", "confidence"], 20))

    w("\n## 5.2 Money view\n")
    mn = rd("plan_money.parquet")
    rv = mn[(mn.section == "revenue") & mn.metric.isin(["revenue_p50_usd", "revenue_p90_minus_p50_hierarchy_usd", "revenue_p90_minus_p50_row_sum_usd"])]
    w(_md(rv.pivot(index="key", columns="metric", values="value").reset_index()))
    w("\nRevenue P90 minus P50 from the hierarchy multiplies the monthly (P90 - P50) by the month's average price and sums months; the row-sum column uses row "
      "P90s, which do not add, so treat it as an upper-bound caveat. Family figures also do not sum to the total (diversification).\n")
    w("Holding against shortage, backtest ratios applied to forecast volume (holding 1 per unit over, shortage r per unit under; r = 2, 4, 9). "
      f"Average price assumed ${mo['average_price_assumed']:,.2f}.\n")
    cv = mn[mn.section == "cost_view"]
    w(_md(cv[cv.metric.isin(["holding_units_per_actual_unit", "shortage_units_per_actual_unit", "cost_ratio_2", "cost_ratio_4", "cost_ratio_9",
                              "cost_ratio_4_on_forecast_volume", "cost_ratio_4_usd_equivalent"])].pivot(index="metric", columns="key", values="value").reset_index()))
    w("\nCost units have no currency in the data; the USD-equivalent row is an order-of-magnitude scale only.\n")

    w("## 5.3 P90 demand exposure (was: procurement plan)\n")
    p = S["p90_demand_exposure"]
    w(f"{p['meaning']} Written to {p['file']}. A real plan needs: " + "; ".join(p["inputs_a_real_plan_needs"]) + ".\n")

    w("## 5.5 Insights that were missing\n")
    so, cy, lau, md = mi["stockout_corrections"], mi["cycle_changes"], mi["launches"], mi["master_data"]
    w(f"- **Stockout corrections that change future demand** (window {mi['window_last24'][0]} to {mi['window_last24'][1]}): {so['series']} series, "
      f"{so['months']} reconstructed months, {so['units_added_net']:,.0f} units added net ({so['share_of_last24_demand']:.2%} of demand in the window). {so['reading']}.")
    w(f"- **Customers that changed ordering cycle** in the window: {cy['entries']} entries over {cy['series']} series; most affected: "
      + ", ".join(f"{k} ({v})" for k, v in cy["customers"].items()) + f". Their forecast P50 is {cy['forecast_p50_of_those_series']:,.0f} units.")
    w(f"- **Reactivation risk**: {mi['reactivation']['series']} series, {mi['reactivation']['p90_units']:,.0f} P90 units (section 4.6).")
    w(f"- **Launches without good analogues**: {lau['without_usable_predecessor']} of {lau['series']} launch series have no usable predecessor "
      f"(12+ months of the replaced SKU in the same region); the weak spot is method error, not a missing analogue: "
      f"launch backtest WAPE by method {lau['backtest_wape_by_method']}. Launch P50 {lau['launch_units_p50']:,.0f}, P90 {lau['launch_units_p90']:,.0f}.")
    w("- **P90 exposure by family** (hierarchy P90 minus P50, months summed): " + ", ".join(f"{k} {v:,.0f}" for k, v in mi["p90_exposure_by_family_units"].items()) + ".")
    w("- **Price rises that may pull demand forward** (scenario total over the four months, by channel): "
      + ", ".join(f"{x['channel']} {x['delta']:+,.0f}" for x in mi["price_pull_forward_by_channel"]) + ".")
    w(f"- **Master data still unreliable**: {md['unresolved_rows']} rows with unresolved region ({md['unresolved_units']:,.0f} units), "
      f"{md['region_recovered_rows']} rows with a recovered region over {md['region_recovered_series']} series, "
      f"{md['skus_with_price_anomalies']} SKUs with {md['price_anomaly_rows']:,} price-anomaly rows (zero price on a blank or zero line counted as benign).\n")

    w("## Filter context and the three series\n")
    fx = S["filter_context"]
    w(f"`plan_filter_context.parquet`: forecast rows, series, history length, backtest WAPE and a reliability flag per family, region, channel, customer and powertrain. "
      f"Thin rule: {fx['thin_rule']}; thin selections: {fx['thin_selections'] or 'none'}. Warnings: " + "; ".join(fx["warnings"]) + ".\n")
    ts = S["three_series"]
    w(f"`plan_three_series.parquet` (total and family, monthly): shipments, reconstructed demand and forecast P50 are separate columns "
      f"(confirmed: {ts['confirmed']}). Over {ts['months_history']} history months, reconstructed demand exceeds shipments by {ts['history_reconstruction_gap_units']:,.0f} units "
      f"({ts['history_shipments_total']:,.0f} shipped, {ts['history_reconstructed_demand_total']:,.0f} reconstructed). {ts['note']}\n")
    w("## Caveats\n")
    w("- Scenarios are what-ifs layered on the stored forecast; none replaces the P50 base.\n- Row-level P90 sums are ceilings; aggregate P90 comes from the hierarchy.\n"
      "- The macro interval test uses five backtest origins, three for fitting and two for scoring.\n")
    text = "\n".join(L) + "\n"
    out = DOCS / "generated" / "PLANNING.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    return str(out)


if __name__ == "__main__":
    print(run())
    print(render())
