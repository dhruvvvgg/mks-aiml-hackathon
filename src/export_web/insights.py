"""Insight sentences, rendered at export time from templates. Every number is read from a frozen file or derived from
one by the arithmetic shown; nothing is typed in. Each insight is stored as
{id, view, text, numbers, source}, so the front end only displays it.

Views: today, executive, data_health, demand_explorer, anomaly_monitor, forecast_accuracy, lifecycle, stockouts,
p90_exposure, whatif, macro, exceptions, download."""
import re
import string
from decimal import ROUND_HALF_UP, Decimal

import numpy as np

from .core import clean

SUMMARY = "outputs/review/plan_summary.json"
DATA_SUMMARY = "outputs/review/data_summary.json"


def _change_note(note):
    """Format the numbers in 'old -> new' pairs of a stored note: '16300.0 -> 163.0' -> '16,300 to 163'."""
    import re
    fmt = lambda m: f"{float(m):,.2f}".rstrip("0").rstrip(".")
    return re.sub(r"(-?\d+(?:\.\d+)?) -> (-?\d+(?:\.\d+)?)", lambda m: f"{fmt(m.group(1))} to {fmt(m.group(2))}", str(note))


class _HalfUpFormatter(string.Formatter):
    """str.format, except that '%' fields round half up on the value as emitted (the rounded number stored in
    `numbers`), the way the web formatter (Intl.NumberFormat, formatPct) rounds it. Python's own format rounds the
    binary float, so 0.0365 gave 3.6% where the dashboard tile shows 3.7%."""

    def format_field(self, value, format_spec):
        m = re.fullmatch(r"\.(\d+)%", format_spec)
        if m and isinstance(value, (int, float)) and not isinstance(value, bool):
            q = Decimal(1).scaleb(-int(m.group(1)))
            return f"{(Decimal(repr(float(value))) * 100).quantize(q, rounding=ROUND_HALF_UP)}%"
        return super().format_field(value, format_spec)


_FMT = _HalfUpFormatter()


def _ins(id, view, tpl, numbers, source):
    n = clean(numbers)
    return {"id": id, "view": view, "text": _FMT.vformat(tpl, (), n), "numbers": n, "source": source}


def build_insights(R) -> list:
    S = R.json(SUMMARY)
    L = S["landing"]
    DS = R.json(DATA_SUMMARY)
    out = []
    add = lambda *a: out.append(_ins(*a))  # noqa: E731

    # ---------------------------------------------------------------------------------------- today
    nm = L["next_month"]
    add("today.next_month", "today",
        "The middle-case forecast for {month} is {p50:,.0f} units. The low case (P10) is {p10:,.0f} and the high case (P90) is {p90:,.0f}: "
        "demand should land between them about 8 times in 10.",
        {"month": nm["Date"], "p10": nm["p10"], "p50": nm["p50"], "p90": nm["p90"]}, SUMMARY + " (landing.next_month)")
    first12 = L["forecast_p50_first12m_units"]; last12 = L["history_last12_demand_units"]
    assert abs(first12 / last12 - 1 - L["change_vs_last12_demand"]) < 1e-6
    add("today.twelve_months", "today",
        "Over the next 12 months the forecast adds up to {first12:,.0f} units, {chg:+.1%} against the {last12:,.0f} units of demand in the last 12 months. "
        "Over all 19 months it is {p19:,.0f} units.",
        {"first12": first12, "chg": L["change_vs_last12_demand"], "last12": last12, "p19": L["forecast_p50_19m_units"]},
        SUMMARY + " (landing)")

    # ---------------------------------------------------------------------------------------- executive
    mo = S["money"]
    add("executive.revenue", "executive",
        "At the prices the forecast assumes (about {avg_price:,.0f} USD per unit on average) the middle-case forecast is worth about {rev_bn:.2f} billion USD over the 19 months. "
        "The assumed prices are the latest list prices carried forward, not a price forecast.",
        {"avg_price": mo["average_price_assumed"], "rev_usd": mo["revenue_p50_usd"], "rev_bn": mo["revenue_p50_usd"] / 1e9},
        SUMMARY + " (money); outputs/forecast_full.parquet price_assumed")
    h = R.parquet("outputs/forecast_hierarchy.parquet")
    fam = h[h.level == "family"].groupby("key").p50.sum().sort_values(ascending=False)
    tot = float(h[h.level == "total"].p50.sum())
    add("executive.families", "executive",
        "{top} is the largest family: {top_units:,.0f} of the {total:,.0f} forecast units ({top_share:.1%}). The smallest is {low} at {low_share:.1%}.",
        {"top": fam.index[0], "top_units": fam.iloc[0], "total": tot, "top_share": fam.iloc[0] / tot, "low": fam.index[-1], "low_share": fam.iloc[-1] / tot},
        "outputs/forecast_hierarchy.parquet (levels family, total)")

    # ---------------------------------------------------------------------------------------- data health
    tx = R.parquet("outputs/review/data_taxonomy.parquet")
    part = tx[tx.role == "partition"].set_index("situation").rows
    n_all = int(part.sum())
    plain = int(part["observed shipment"] + part["observed zero month (no order that month)"])
    add("data_health.partition", "data_health",
        "Of {n_all:,} product-region-months in the history, {plain:,} are plain shipments or months with no order. The other {rest:,} needed a decision: "
        "a stockout, a backorder, a lost account, a missing row or a gap in the source system.",
        {"n_all": n_all, "plain": plain, "rest": n_all - plain}, "outputs/review/data_taxonomy.parquet")
    rep = DS["unit_repairs"]["repaired_rows_in_panel"]
    ro = R.parquet("outputs/review/data_ruled_out.parquet")
    n_ruled = int(ro.verdict.str.startswith("ruled out").sum()); n_handled = int((ro.verdict == "handled").sum())
    n_regions = len(R.parquet("outputs/review/data_open_recoverable_regions.parquet"))
    n_so = len(R.parquet("outputs/review/data_open_stockout_missing.parquet"))
    n_eu = len(R.parquet("outputs/review/data_open_europe_price.parquet"))
    add("data_health.repairs_open", "data_health",
        "{recovered:,} blank unit counts were recovered from revenue, {scale:,} unit-scale slips (x10, x100, x0.1) and {sign:,} sign errors were repaired. "
        "{n_checks} further checks were run: {n_ruled} ruled out and {n_handled} already handled. Three items stay open: {n_regions} rows whose region could be recovered, "
        "{n_so} stockout months missing from the stockout file, and {n_eu:,} Europe Direct OEM rows with a price gap.",
        {"recovered": rep["recovered_from_revenue"], "scale": rep["scale_fixed"], "sign": rep["sign_fixed"], "n_checks": len(ro), "n_ruled": n_ruled,
         "n_handled": n_handled, "n_regions": n_regions, "n_so": n_so, "n_eu": n_eu},
        "outputs/review/data_summary.json (unit_repairs); outputs/review/data_ruled_out.parquet; outputs/review/data_open_*.parquet")

    # ---------------------------------------------------------------------------------------- demand explorer
    sp = R.parquet("outputs/dashboard/sku_profile.parquet")
    add("demand_explorer.zero_months", "demand_explorer",
        "A typical series has no order in {median:.1%} of its months (a zero month). {n_lumpy:,} of {n:,} series with a zero-month share on record ({lumpy_share:.0%}) have no order in more than {cut:.0%} of their months, "
        "so a zero month is normal ordering, not an error.",
        {"median": float(sp.zero_month_share.median()), "n_lumpy": int((sp.zero_month_share > 0.2).sum()), "n": int(sp.zero_month_share.notna().sum()),
         "lumpy_share": float((sp.zero_month_share.dropna() > 0.2).mean()), "cut": 0.2}, "outputs/dashboard/sku_profile.parquet")
    ts = S["three_series"]
    add("demand_explorer.three_series", "demand_explorer",
        "Recorded shipments over the history total {ship:,.0f} units. Reconstructed demand, which adds back what stockouts and backorders hid, is {dem:,.0f} units: "
        "{gap:,.0f} more ({gap_share:.1%}).",
        {"ship": ts["history_shipments_total"], "dem": ts["history_reconstructed_demand_total"], "gap": ts["history_reconstruction_gap_units"],
         "gap_share": ts["history_reconstruction_gap_units"] / ts["history_shipments_total"]}, SUMMARY + " (three_series)")

    # ---------------------------------------------------------------------------------------- anomaly monitor
    eo = DS["anomaly_effect_on"]; tot_a = sum(eo.values())
    add("anomaly_monitor.effect_on", "anomaly_monitor",
        "The register flags {total:,} points. {obs:,} describe the data (a recording problem or a missing row), {sup:,} are supply events such as stockouts, "
        "and only {dem:,} are real swings in what customers ordered. {none} have no effect.",
        {"total": tot_a, "obs": eo["observation"], "sup": eo["supply"], "dem": eo["demand"], "none": eo.get("none", 0)}, DATA_SUMMARY + " (anomaly_effect_on)")
    top = R.parquet("outputs/review/data_anomaly_top.parquet").sort_values("rank").iloc[0]
    add("anomaly_monitor.top", "anomaly_monitor",
        "Ranked by effect on units, not by count, the largest flagged point is a {type} on {sku} in {region} ({date}): {impact:,.0f} units ({detail}).",
        {"type": top["type"], "sku": top.SKU_ID, "region": top.Region, "date": top.Date, "impact": top.impact_units, "detail": _change_note(top.detail)},
        "outputs/review/data_anomaly_top.parquet")

    # ---------------------------------------------------------------------------------------- forecast accuracy
    sc = R.parquet("outputs/scorecard.parquet").set_index("candidate")
    fin, sn = sc.loc["sprint 3 final (ensemble)"], sc.loc["seasonal naive"]
    add("forecast_accuracy.wape", "forecast_accuracy",
        "In the backtest (past forecasts scored against what happened) the final model's error was {wape:.1%} of units per product-region-month (WAPE), "
        "against {sn:.1%} for a seasonal naive forecast that repeats last year. At company-total level by month the error is {tot:.1%}.",
        {"wape": fin.row_wape, "sn": sn.row_wape, "tot": fin.wape_month_total}, "outputs/scorecard.parquet")
    lh = R.parquet("outputs/review/val_launch_headline.parquet").set_index("headline")
    cold = lh.loc["cold-start launches inside a backtest window (all origins)"]
    add("forecast_accuracy.coverage_launch", "forecast_accuracy",
        "The 80% range (P10 to P90) held the actual in {cov:.1%} of backtest rows. New launches with no history are the weakest area: error {cold:.1%} across {n:,} launches.",
        {"cov": fin.coverage_80, "cold": cold.wape_recomputed, "n": cold.series_or_pairs},
        "outputs/scorecard.parquet; outputs/review/val_launch_headline.parquet")

    # ---------------------------------------------------------------------------------------- lifecycle
    fc = R.parquet("outputs/forecast_full.parquet", columns=["SKU_ID", "Region", "series_status"])
    ser = fc.drop_duplicates(["SKU_ID", "Region", "series_status"]).series_status.value_counts()
    n_series = fc.groupby(["SKU_ID", "Region"]).ngroups
    n_eol = fc[fc.series_status.isin(["EOL", "EOL run-down"])].groupby(["SKU_ID", "Region"]).ngroups
    add("lifecycle.status", "lifecycle",
        "Of {n:,} forecast series, {eol} reach an announced end of life inside the window, {launch} are new launches and {lost} are lost accounts "
        "(no order for 6 months or more; P50 is zero).",
        {"n": n_series, "eol": n_eol, "launch": int(ser.get("new launch", 0)), "lost": int(ser.get("lost account", 0))},
        "outputs/forecast_full.parquet (series_status)")
    lc = R.parquet("outputs/review/val_launch_curve.parquet").sort_values("age_months")
    first, last = lc.iloc[0], lc.iloc[-1]
    add("lifecycle.launch_curve", "lifecycle",
        "A new launch is modelled as reaching {m0:.0%} of its steady monthly level in its first month and {m_last:.0%} by month {age}. "
        "The realised level stayed inside the P10 to P90 band in {inside:.0%} of backtest launch-months.",
        {"m0": first.curve, "m_last": last.curve, "age": int(last.age_months) + 1, "inside": float(np.average(lc.share_inside_band, weights=lc.rows_in_backtest))},
        "outputs/review/val_launch_curve.parquet")

    # ---------------------------------------------------------------------------------------- stockouts
    uv = R.json("outputs/unconstrained_validation.json")
    ld = uv["lost_demand_units"]
    bo = float(R.parquet("data/clean/stockouts_clean.parquet").Backordered_Units.sum())
    add("stockouts.lost_demand", "stockouts",
        "The stockout file records {never:,.0f} units that were never shipped (lost sales), and a further {est:,.0f} units are estimated for stockout months missing from the file. "
        "At list prices, demand left unmet in its own month is worth about {usd_m:,.0f} million USD, an estimate: {unmet:,.0f} units in listed stockout months plus the {est:,.0f} estimated units. "
        "That basis includes backordered units ({bo:,.0f}) that were shipped later, so it is larger than the value of lost sales alone.",
        {"never": ld["listed_months_never_shipped"], "est": ld["estimated_unlisted_months"], "unmet": ld["listed_months_unmet_in_month"],
         "usd_m": uv["lost_demand_revenue_usd_at_list_price"] / 1e6, "bo": bo},
        "outputs/unconstrained_validation.json; data/clean/stockouts_clean.parquet")
    m = uv["methods"]
    add("stockouts.method_check", "stockouts",
        "The reconstruction was tested by hiding {n:,} listed stockout rows: the chosen method's error was {wape:.1%}, against {raw:.1%} if shipments were used as demand.",
        {"n": uv["n_hidden_rows"], "wape": m[uv["chosen"]]["row_wape"], "raw": m["no_correction"]["row_wape"]}, "outputs/unconstrained_validation.json")

    # ---------------------------------------------------------------------------------------- p90 exposure
    mn = R.parquet("outputs/review/plan_money.parquet").set_index(["section", "key", "metric"]).value
    p50u, p90u = mn[("revenue", "Total", "units_p50")], mn[("revenue", "Total", "units_p90_hierarchy_month_sum")]
    add("p90_exposure.gap", "p90_exposure",
        "Planning every month at the high case (P90) would cover {p90:,.0f} units against {p50:,.0f} at the middle case: {extra:,.0f} more, or {pct:.1%}. "
        "This is demand exposure, not a procurement plan.",
        {"p90": p90u, "p50": p50u, "extra": p90u - p50u, "pct": p90u / p50u - 1}, "outputs/review/plan_money.parquet")
    hs = S["money"]["holding_shortage_ratios"]
    need = S["p90_demand_exposure"]["inputs_a_real_plan_needs"]
    add("p90_exposure.cost", "p90_exposure",
        "In the backtest, planning at P50 left {s50:.1%} of actual units short and {h50:.1%} over; planning at P90 left {s90:.1%} short and {h90:.1%} over. "
        "A real purchasing plan also needs {n_inputs} inputs that are not in this data (inventory, lead times, minimum order quantities).",
        {"s50": hs["P50"]["shortage"], "h50": hs["P50"]["holding"], "s90": hs["P90"]["shortage"], "h90": hs["P90"]["holding"], "n_inputs": len(need)},
        SUMMARY + " (money.holding_shortage_ratios, p90_demand_exposure)")

    # ---------------------------------------------------------------------------------------- what-if
    ev = S["ev_scenarios"]
    add("whatif.ev", "whatif",
        "If EV parts keep shrinking at their 12-month rate ({dg:.1%} a year), the 19-month forecast is {dd:,.0f} units below base; if they grow at their recent 6-month rate ({rg:.1%} a year) it is {rd:,.0f} units above. "
        "That is {dshare:.1%} and {rshare:.1%} of the company total. The base forecast is unchanged.",
        {"dg": -ev["growth"]["decline_12m"], "dd": -ev["diff_vs_base"]["decline"], "rg": ev["growth"]["recovery_6m"], "rd": ev["diff_vs_base"]["recovery"],
         "dshare": -ev["diff_vs_base"]["decline"] / ev["company_p50_total"], "rshare": ev["diff_vs_base"]["recovery"] / ev["company_p50_total"]},
        SUMMARY + " (ev_scenarios)")
    up = S["upswing_persists"]
    add("whatif.upswing", "whatif",
        "If the recent upswing persists and fades with a half-life of {half:.0f} months, months 1 to 6 add {delta:,.0f} units ({pct:.2%} of the 19-month total). "
        "The backtest of this rule was {verdict}, so it is shown as a scenario only.",
        {"half": up["half_life_months"], "delta": up["units"]["delta"], "pct": up["units"]["delta_pct"], "verdict": up["backtest_record"]["verdict"]},
        SUMMARY + " (upswing_persists)")

    # ---------------------------------------------------------------------------------------- macro
    wf = R.json("outputs/dashboard/whatif_support.json")
    add("macro.stability", "macro",
        "Only {n_stable} of {n_pairs} family and indicator pairs keep a stable lead-lag between the first and second half of the history. "
        "The relationship is correlational, used for monitoring, and is not part of the forecast level.",
        {"n_stable": wf["n_stable"], "n_pairs": wf["n_pairs"]}, "outputs/dashboard/whatif_support.json")

    # ---------------------------------------------------------------------------------------- exceptions
    ac = S["actions"]
    top_owner = max(ac["by_owner_value_usd"].items(), key=lambda kv: kv[1])
    top_risk = max(ac["by_risk_type_value_usd"].items(), key=lambda kv: kv[1])
    add("exceptions.value", "exceptions",
        "{n} series are flagged for action, with about {v_m:,.1f} million USD of value at risk (units at risk x assumed price). "
        "The largest owner is {owner} ({owner_m:,.1f} million) and the largest risk type is {risk} ({risk_m:,.1f} million).",
        {"n": ac["series_rows"], "v_m": ac["value_at_risk_exception_headline_usd"] / 1e6, "owner": top_owner[0], "owner_m": top_owner[1] / 1e6,
         "risk": top_risk[0], "risk_m": top_risk[1] / 1e6}, SUMMARY + " (actions)")
    dm = S["dormant"]
    add("exceptions.dormant", "exceptions",
        "{series} accounts have stopped ordering. Their middle-case forecast is zero; if they all returned, the high case would add {p90:,.0f} units "
        "(about {rev_m:,.1f} million USD). In {cases} comparable past cases, {resumed} resumed.",
        {"series": dm["series"], "p90": dm["p90_sum"], "rev_m": dm["p90_revenue_usd"] / 1e6, "cases": dm["origin_series_cases"], "resumed": dm["cases_resumed"]},
        SUMMARY + " (dormant)")

    # ---------------------------------------------------------------------------------------- download
    sub = R.bytes("submission.csv").count(b"\n") - 1
    reg = len(R.parquet("outputs/anomaly_register.parquet", columns=["anomaly_id"]))
    add("download.files", "download",
        "The forecast file has {fc:,} rows (one per product, region and month, with P10, P50 and P90), the anomaly register has {reg:,} rows and submission.csv has {sub:,} rows.",
        {"fc": len(fc), "reg": reg, "sub": sub}, "outputs/forecast_full.parquet; outputs/anomaly_register.parquet; submission.csv")
    return sorted(out, key=lambda d: d["id"])
