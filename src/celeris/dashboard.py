"""Pre-aggregated history + forecast tables a dashboard can read and filter without computing.

Writes outputs/dashboard/*.parquet:
- monthly_{total,family,region,channel,customer,powertrain,family_region}.parquet
    one long table per grain: grain, key columns, Date, kind (history | forecast), demand, shipped_units, p10, p50, p90
- order_timing_family_region.parquet: expected order months per family x region x month
- backtest_accuracy.parquet: clean-subset WAPE and bias of the final model by family, region, h and h_bucket
  (read from backtest_segments.parquet, which already holds them)
- procurement_plan.parquet: family x region x month P10/P50/P90 from forecast_hierarchy plus P90 cost guidance
  (old name, kept for compatibility)
- p90_demand_exposure.parquet: the same content as procurement_plan.parquet plus a `note` column. It is a P90 demand
  exposure, not a procurement plan: a real plan also needs inventory, lead time, MOQ, open orders and a safety-stock policy
- data_health.parquet: data quality issues with audit-log row counts
- anomaly_summary.parquet: anomaly counts by type x family x year
- sku_profile.parquet: per SKU x region zero-month share, cycle, seasonality peak, lifecycle status, first/last month
- macro_leadlag_heatmap.parquet: family x indicator x lag correlation by period
- whatif_support.json: stable indicator-family pairs and a slope fitted on the first half, checked on the second

P50 is the sum of row P50 in forecast_full. Aggregate P10/P90 are read from forecast_hierarchy (never summed
from row quantiles); the powertrain grain is not in forecast_hierarchy, so its p10/p90 are empty.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT

DASH = OUT / "dashboard"
KEYS = ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application"]
# grain -> (key columns, forecast_hierarchy level or None)
GRAINS = {
    "total": ([], "total"),
    "family": (["Family_Code"], "family"),
    "region": (["Region"], "region"),
    "channel": (["Sales_Channel"], "channel"),
    "customer": (["Customer_Name"], "customer"),
    "powertrain": (["Powertrain_Application"], None),
    "family_region": (["Family_Code", "Region"], "family_region"),
}
COLS = ["grain"] + KEYS + ["Date", "kind", "demand", "shipped_units", "p10", "p50", "p90"]


def _grain(name: str, keys: list[str], level: str | None, hist: pd.DataFrame, fc: pd.DataFrame,
           hier: pd.DataFrame) -> pd.DataFrame:
    h = (hist.groupby(keys + ["Date"], as_index=False) if keys else hist.groupby("Date", as_index=False)).agg(
        demand=("demand", lambda x: x.sum(min_count=1)), shipped_units=("Units_Sold", lambda x: x.sum(min_count=1)))
    h["kind"] = "history"
    q = fc.groupby(keys + ["Date"], as_index=False).p50.sum() if keys else fc.groupby("Date", as_index=False).p50.sum()
    if level:
        x = hier[hier.level == level][["key", "Date", "p10", "p90"]].copy()
        if len(keys) == 2:
            x[keys] = x.key.str.split("|", expand=True)
        elif keys:
            x[keys[0]] = x.key
        q = q.merge(x.drop(columns="key"), on=keys + ["Date"], how="left", validate="1:1")
    else:
        q["p10"] = np.nan
        q["p90"] = np.nan
    q["kind"] = "forecast"
    # both EV switch versions at every grain, so the dashboard can show them side by side
    off = fc.groupby(keys + ["Date"], as_index=False)[["p50_ev_switch_off", "p50_ev_switch_on"]].sum() if keys else \
        fc.groupby(["Date"], as_index=False)[["p50_ev_switch_off", "p50_ev_switch_on"]].sum()
    q = q.merge(off, on=keys + ["Date"], how="left", validate="1:1")
    t = pd.concat([h, q], ignore_index=True)
    t["grain"] = name
    for k in KEYS:
        if k not in t:
            t[k] = pd.Series(pd.NA, index=t.index, dtype="string")
    cols = COLS + ["p50_ev_switch_off", "p50_ev_switch_on"]
    for c in ["demand", "shipped_units", "p10", "p50", "p90", "p50_ev_switch_off", "p50_ev_switch_on"]:
        if c not in t:
            t[c] = np.nan
    return t[cols].sort_values(KEYS + ["Date"]).reset_index(drop=True)


def order_timing(fc: pd.DataFrame) -> pd.DataFrame:
    g = fc.groupby(["Family_Code", "Region", "Date"])
    t = g.agg(series=("SKU_ID", "size"), expected_orders=("expected_order_month", "sum"),
              mean_p_order=("p_order", "mean")).reset_index()
    t["expected_orders"] = t.expected_orders.astype(int)
    t["expected_order_share"] = t.expected_orders / t.series
    return t


def backtest_accuracy() -> pd.DataFrame:
    seg = pd.read_parquet(OUT / "backtest_segments.parquet")
    x = seg[(seg.subset == "clean") & (seg.model == "hybrid") &
            seg.segment_type.isin(["Family_Code", "Region", "h", "h_bucket"])]
    return x[["segment_type", "segment", "rows", "actual_units", "wape", "bias"]].reset_index(drop=True)


def procurement_plan() -> pd.DataFrame:
    h = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    h = h[h.level == "family_region"].copy()
    h[["Family_Code", "Region"]] = h.key.str.split("|", expand=True)
    qc = pd.read_parquet(OUT / "quantile_choice.parquet")
    a = qc[qc.source.str.startswith("(a)") & (qc.subset == "all")].iloc[0]
    for c in ["cost_p90_r2", "cost_p90_r4", "cost_p90_r9", "coverage_80"]:
        h[c] = float(a[c])
    return h[["Family_Code", "Region", "Date", "h", "p10", "p50", "p90", "cost_p90_r2", "cost_p90_r4", "cost_p90_r9",
              "coverage_80"]].sort_values(["Family_Code", "Region", "Date"]).reset_index(drop=True)


EXPOSURE_NOTE = ("P90 demand exposure, not a procurement plan: high-case demand by family, region and month from forecast_hierarchy. "
                 "A real plan also needs inventory, lead time, MOQ, open orders and a safety-stock policy; P90s of different rows do not add.")


def p90_demand_exposure() -> pd.DataFrame:
    return procurement_plan().assign(note=EXPOSURE_NOTE)


def data_health() -> pd.DataFrame:
    rep = json.load(open(OUT / "data_quality_report.json"))
    iss = pd.DataFrame(rep["issues"])
    a = pd.read_parquet(OUT / "audit_log.parquet")
    cnt = a.groupby(["file", "rule"]).size().rename("audit_rows").reset_index()
    t = iss.merge(cnt, on=["file", "rule"], how="left")
    t["audit_rows"] = t.audit_rows.fillna(0).astype(int)
    return t[["file", "issue_type", "rule", "rows_affected", "action", "before", "after", "detail", "audit_rows"]].astype(
        {"before": "string", "after": "string"})


def anomaly_summary() -> pd.DataFrame:
    a = pd.read_parquet(OUT / "anomaly_register.parquet")
    a["Family_Code"] = a.SKU_ID.str[:3]
    a["Year"] = a.Date.str[:4]
    return (a.groupby(["type", "classification", "Family_Code", "Year"], dropna=False).size().rename("count")
            .reset_index())


def sku_profile(p: pd.DataFrame, fc: pd.DataFrame) -> pd.DataFrame:
    o = p[p.demand.notna()].copy()
    o["m"] = o.Date.str[5:].astype(int)
    g = o.groupby(["SKU_ID", "Region"])
    t = g.agg(observed_months=("demand", "size"), zero_months=("demand", lambda x: int((x == 0).sum())),
              first_month=("Date", "min"), last_month=("Date", "max")).reset_index()
    t["zero_month_share"] = t.zero_months / t.observed_months
    cm = o.groupby(["SKU_ID", "Region", "m"]).demand.mean().reset_index()
    cm["idx"] = cm.demand / cm.groupby(["SKU_ID", "Region"]).demand.transform("mean").replace(0, np.nan)
    pk = cm.loc[cm.groupby(["SKU_ID", "Region"]).idx.idxmax().dropna()][["SKU_ID", "Region", "m", "idx"]]
    t = t.merge(pk.rename(columns={"m": "peak_month", "idx": "peak_index"}), on=["SKU_ID", "Region"], how="left")
    cy = pd.read_parquet(OUT / "order_cycles.parquet").sort_values("start").groupby(["SKU_ID", "Region"]).last()
    t = t.merge(cy[["k"]].rename(columns={"k": "cycle_k"}).reset_index(), on=["SKU_ID", "Region"], how="left")
    keys = fc[["SKU_ID", "Region", "Family_Code"]].drop_duplicates()
    t = t.merge(keys, on=["SKU_ID", "Region"], how="outer")
    t["Family_Code"] = t.Family_Code.fillna(t.SKU_ID.str[:3])
    sm = pd.read_parquet(CLEAN / "sku_master_clean.parquet").set_index("SKU_ID")
    dm = pd.read_parquet(OUT / "dormant_series.parquet")[["SKU_ID", "Region"]].assign(dormant=True)
    t = t.merge(dm, on=["SKU_ID", "Region"], how="left")
    flag = fc.groupby(["SKU_ID", "Region"]).agg(eol_flag=("lifecycle_flag", lambda x: bool((x != "").any())),
                                                new_launch=("new_launch", "any")).reset_index()
    t = t.merge(flag, on=["SKU_ID", "Region"], how="left")
    last = p.Date.max()
    launch = pd.Period(last, freq="M") - 12
    st = t.SKU_ID.map(sm.Lifecycle_Status)
    ld = t.SKU_ID.map(sm.Launch_Date)
    new = t.new_launch.fillna(False).astype(bool) | st.eq("Planned Launch") | (ld.notna() & (ld > str(launch)))
    eol = t.eol_flag.fillna(False).astype(bool) | st.isin(["EOL Announced", "Discontinued"])
    t["lifecycle_status"] = np.select([t.dormant.fillna(False).astype(bool), eol, new], ["dormant", "eol", "launch"], "active")
    return t[["SKU_ID", "Region", "Family_Code", "observed_months", "zero_months", "zero_month_share", "cycle_k",
              "peak_month", "peak_index", "lifecycle_status", "first_month", "last_month"]].sort_values(
        ["SKU_ID", "Region"]).reset_index(drop=True)


def macro_heatmap() -> pd.DataFrame:
    ll = pd.read_parquet(OUT / "leadlag_long.parquet")
    st = pd.read_parquet(OUT / "leadlag_table.parquet")[["Family_Code", "indicator", "stable"]]
    best = ll.loc[ll.assign(a=ll["corr"].abs()).groupby(["Family_Code", "indicator", "period"]).a.idxmax().dropna()]
    ll["is_best_lag"] = False
    ll.loc[best.index, "is_best_lag"] = True
    return ll.merge(st, on=["Family_Code", "indicator"], how="left")


def whatif_support() -> dict:
    """Stable pairs and, for each, a slope fitted on the first half and checked on the second half.
    No stable pair, or a failed check, means no what-if for that pair."""
    from .drivers import INDICATORS, PERIODS, indicator_changes
    tab = pd.read_parquet(OUT / "leadlag_table.parquet")
    g = pd.read_parquet(OUT / "family_growth.parquet").set_index("Date")
    ind = indicator_changes(pd.read_parquet(CLEAN / "macro_clean.parquet"))
    pairs = []
    for r in tab[tab.stable].itertuples():
        lag = int(r.lag_first_half)
        x = ind[r.indicator].shift(lag).reindex(g.index)
        y = g[r.Family_Code]
        fit = {}
        for per in ("first_half", "second_half"):
            a, b = PERIODS[per]
            sel = x.notna() & y.notna() & (g.index >= a) & (g.index <= b)
            if sel.sum() > 8:
                slope, icpt = np.polyfit(x[sel], y[sel], 1)
                fit[per] = {"n": int(sel.sum()), "slope": float(slope), "intercept": float(icpt),
                            "corr": float(np.corrcoef(x[sel], y[sel])[0, 1]), "x": x[sel].to_numpy(), "y": y[sel].to_numpy()}
        d = {"Family_Code": r.Family_Code, "indicator": r.indicator, "lag_months": lag,
             "lag_first_half": int(r.lag_first_half), "lag_second_half": int(r.lag_second_half),
             "corr_first_half": float(r.corr_first_half), "corr_second_half": float(r.corr_second_half),
             "corr_full": float(r.corr_full)}
        if len(fit) == 2:
            f1, f2 = fit["first_half"], fit["second_half"]
            pred = f1["intercept"] + f1["slope"] * f2["x"]
            sse = float(((f2["y"] - pred) ** 2).sum())
            sst = float(((f2["y"] - f2["y"].mean()) ** 2).sum())
            d.update({"slope_first_half": f1["slope"], "slope_second_half": f2["slope"], "n_first_half": f1["n"],
                      "n_second_half": f2["n"], "second_half_out_of_sample_r2": 1 - sse / sst,
                      "same_sign_slopes": bool(np.sign(f1["slope"]) == np.sign(f2["slope"]))})
            d["validated"] = bool(d["same_sign_slopes"] and d["second_half_out_of_sample_r2"] > 0)
        else:
            d["validated"] = False
        pairs.append(d)
    return {"stable_pairs": pairs, "n_stable": len(pairs), "n_pairs": int(len(tab)),
            "slope_unit": "change in YoY log growth of the family per 1 unit of the indicator's 12-month change (growth-type indicators: per 1 point), at the stated lag",
            "statement": "A what-if is limited to the stable indicator-family pairs listed here; the other pairs have no lag that holds in both halves of the history, so no sensitivity is offered for them. "
                         "Slopes are fitted on the first half and checked on the second; overlapping 12-month windows mean the effective sample is much smaller than n."}


def run() -> dict:
    DASH.mkdir(parents=True, exist_ok=True)
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")
    hist = p[["Date", "Units_Sold", "demand"] + KEYS]
    fc = pd.read_parquet(OUT / "forecast_full.parquet")
    hier = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    rows = {}
    for name, (keys, level) in GRAINS.items():
        t = _grain(name, keys, level, hist, fc, hier)
        t.to_parquet(DASH / f"monthly_{name}.parquet", index=False)
        rows[name] = len(t)
    for name, t in {"backtest_accuracy": backtest_accuracy(), "procurement_plan": procurement_plan(),
                    "p90_demand_exposure": p90_demand_exposure(),
                    "data_health": data_health(), "anomaly_summary": anomaly_summary(),
                    "sku_profile": sku_profile(p, fc), "macro_leadlag_heatmap": macro_heatmap()}.items():
        t.to_parquet(DASH / f"{name}.parquet", index=False)
        rows[name] = len(t)
    w = whatif_support()
    json.dump(w, open(DASH / "whatif_support.json", "w"), indent=2)
    rows["whatif_pairs"] = w["n_stable"]
    ot = order_timing(fc)
    ot.to_parquet(DASH / "order_timing_family_region.parquet", index=False)
    rows["order_timing_family_region"] = len(ot)
    return rows


if __name__ == "__main__":
    print(run())
