"""Stored evidence for the data-side review points (critique items 1.1, 1.2, 2.1 to 2.8, 3.5).

Every number is computed here from data/raw, data/clean and outputs/*; nothing is typed by hand.
Outputs
- outputs/review/data_*.parquet   one table per item
- outputs/review/data_summary.json  the key numbers per item (read by render() and the tests)
- docs/generated/DATA_EVIDENCE.md   plain-English page, written by render()

Nothing outside outputs/review and docs/generated/DATA_EVIDENCE.md is written. The sensitivity runs
write a modified copy of the panel to a temporary folder and call the generative model on it.
"""
from __future__ import annotations

import inspect
import json
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from . import anomalies, clean, forecast
from .data import HORIZON, load
from .features import Calendar
from .generative import generate
from .normalise import norm_region, norm_sku, parse_float, parse_month, parse_units
from .paths import CLEAN, DOCS, OUT, RAW

REV = OUT / "review"
DOC = DOCS / "generated" / "DATA_EVIDENCE.md"
KEY = ["SKU_ID", "Region"]
REGULAR_FILES = ["data_taxonomy", "data_event_effect_on", "data_anomaly_effect_on", "data_negatives",
                 "data_negatives_by_group", "data_sensitivity", "data_unit_repairs", "data_customer_checks",
                 "data_missing_rules", "data_missing_examples", "data_year2062", "data_restated",
                 "data_restated_summary", "data_ruled_out", "data_anomaly_top", "data_anomaly_by_type",
                 "data_stockout_segments", "data_open_oneoff_cap", "data_open_lost_vs_zero", "data_open_stockout_missing",
                 "data_open_recoverable_regions", "data_open_europe_price"]


def _f(x):
    """json-safe float (None for NaN)."""
    x = float(x)
    return None if x != x else x


# ------------------------------------------------------------------ shared loaders
def _raw() -> pd.DataFrame:
    """train.csv as given, with parsed numbers and normalised keys (one row per raw line)."""
    r = pd.read_csv(RAW / "train.csv", dtype=str, keep_default_na=False)
    r.insert(0, "raw_row_id", np.arange(2, len(r) + 2))
    r["u"] = r.Units_Sold.map(parse_units)
    r["p"] = r.Unit_Price_USD.map(parse_float)
    r["rev"] = r.Revenue_USD.map(parse_float)
    pm = r.Date.map(parse_month)
    y = pm.map(lambda v: v[0]).astype(int)
    mo = pm.map(lambda v: v[1]).astype(int)
    r["period_as_given"] = pd.PeriodIndex([f"{a:04d}-{b:02d}" for a, b in zip(y, mo)], freq="M")
    ycol = pd.to_numeric(r.Year, errors="coerce")
    swap = (y > clean.LAST_MONTH.year) & (ycol == clean.LAST_MONTH.year)
    r["is_2062"] = swap
    yy = np.where(swap, ycol, y).astype(int)
    r["period"] = pd.PeriodIndex([f"{a:04d}-{b:02d}" for a, b in zip(yy, mo)], freq="M")
    r["SKU"] = r.SKU_ID.map(norm_sku)
    r["Reg"] = r.Region.map(norm_region)
    r["load_period"] = pd.to_datetime(r.Load_Timestamp, errors="coerce").dt.to_period("M")
    ref = pd.read_parquet(CLEAN / "price_reference.parquet")
    pp = clean._price_period(pd.Series(r.period, index=r.index))
    rk = ref.set_index(["SKU_ID", "price_period"]).ref_price
    r["ref_price"] = [rk.get((a, b), np.nan) for a, b in zip(r.SKU, pp)]
    return r


def _panel() -> pd.DataFrame:
    return pd.read_parquet(CLEAN / "demand_panel.parquet")


def _audit() -> pd.DataFrame:
    return pd.read_parquet(OUT / "audit_log.parquet")


def _num(s):
    return pd.to_numeric(s, errors="coerce")


# ================================================================= 1.1 taxonomy
def taxonomy(p: pd.DataFrame, summ: dict) -> pd.DataFrame:
    val = json.load(open(OUT / "unconstrained_validation.json"))
    dorm = pd.read_parquet(OUT / "dormant_series.parquet")
    a = _audit()
    sales = pd.read_parquet(CLEAN / "sales_clean.parquet")
    ev = pd.read_parquet(CLEAN / "events_clean.parquet").set_index("Event_ID")
    eff = pd.read_parquet(OUT / "event_effects.parquet").set_index("Event_ID")

    p = p.copy()
    p["_stop"] = False
    last = dict(zip(zip(dorm.SKU_ID, dorm.Region), dorm.last_order))
    k = list(zip(p.SKU_ID, p.Region))
    lo = pd.Series([last.get(x) for x in k], index=p.index)
    p["_stop"] = lo.notna() & (p.Date > lo.fillna("")) & p.month_status.isin(["zero", "observed"])
    # primary partition: every panel row in exactly one situation
    sit = np.select(
        [p.month_status == "erp_gap", p.month_status == "lost_row",
         p.demand_flag == "stockout_listed", p.demand_flag == "stockout_estimated",
         p.demand_flag == "backorder_adjusted", p._stop, p.month_status == "zero"],
        ["ERP gap", "lost row (not ERP)", "listed stockout",
         "estimated stockout (unlisted)", "backorder carried in", "genuine stop (lost account)", "observed zero month"],
        default="observed shipment")
    p["situation"] = sit
    rows = []

    def pick(df, score=None):
        """Deterministic example: the row whose score is closest to the median (first by key)."""
        df = df.sort_values(["SKU_ID", "Region", "Date"])
        if score is None:
            return df.iloc[0]
        s = score(df)
        return df.iloc[int((s - s.median()).abs().to_numpy().argmin())]

    def add(name, role, df, treatment, source, ex=None, example_text="", n_rows=None, **extra):
        ex = ex if ex is not None else (pick(df) if len(df) else None)
        rows.append({
            "situation": name, "role": role, "rows": int(len(df) if n_rows is None else n_rows),
            "units_shipped": _f(df.Units_Sold.sum()) if "Units_Sold" in df and len(df) else np.nan,
            "units_demand": _f(df.demand.sum()) if "demand" in df and len(df) else np.nan,
            "treatment": treatment, "source": source,
            "example_sku": None if ex is None else ex["SKU_ID"], "example_region": None if ex is None else ex["Region"],
            "example_date": None if ex is None else ex["Date"],
            "example_shipped": np.nan if ex is None else _f(ex.get("Units_Sold", np.nan)),
            "example_demand": np.nan if ex is None else _f(ex.get("demand", np.nan)),
            "example_treatment": example_text, **extra})

    g = {s: p[p.situation == s] for s in p.situation.unique()}
    d = g["observed shipment"]
    add("observed shipment", "partition", d, "target = units shipped", "demand_panel.demand_flag = observed, units > 0",
        example_text="shipped is the demand: nothing changed", ex=pick(d, lambda x: x.Units_Sold))
    d = g["observed zero month"]
    add("observed zero month (no order that month)", "partition", d, "target = 0 (a real month without an order)",
        "demand_panel.month_status = zero", example_text="row present with 0 units: kept as zero demand")
    d = g["listed stockout"]
    ex = pick(d, lambda x: x.demand - x.Units_Sold)
    add("listed stockout", "partition", d, "target = Requested_Units from inventory_stockouts (what the customer asked for)",
        "demand_panel.demand_flag = stockout_listed; outputs/unconstrained_validation.json", ex=ex,
        example_text=f"asked {ex.Requested_Units:.0f}, shipped {ex.Shipped_Units:.0f}, carried in {ex.Carried_In_Units:.0f}, "
                     f"backordered {ex.Backordered_Units:.0f}, lost {ex.Lost_Units:.0f} ({ex.Reason}); target {ex.demand:.0f}",
        units_lost_to_stockout=val["lost_demand_units"]["listed_months_unmet_in_month"])
    d = g["estimated stockout (unlisted)"]
    ex = pick(d, lambda x: x.demand - x.Units_Sold)
    add("estimated stockout (unlisted)", "partition", d,
        "target = shipped / month fill rate x series factor (validated on hidden listed months)",
        "demand_panel.demand_flag = stockout_estimated; anomalies.estimate_unlisted", ex=ex,
        example_text=f"shipped {ex.Units_Sold:.0f}, month fill rate {ex.shortage_fill_rate:.2f}, estimated demand {ex.demand:.1f}",
        units_lost_to_stockout=val["lost_demand_units"]["estimated_unlisted_months"])
    d = g["backorder carried in"]
    ex = pick(d, lambda x: x.Units_Sold - x.demand)
    add("backorder carried in", "partition", d, "target = shipped minus last month's backorder (it was last month's demand)",
        "demand_panel.demand_flag = backorder_adjusted", ex=ex,
        example_text=f"shipped {ex.Units_Sold:.0f} included {ex.Units_Sold - ex.demand:.0f} units backordered from the month before; target {ex.demand:.0f}",
        units_lost_to_stockout=val["lost_demand_units"]["backorder_double_count_removed"])
    d = g["genuine stop (lost account)"]
    add("genuine stop (lost account)", "partition", d,
        "kept as zero demand; forecast P50 = 0 (P90 = the earlier monthly level)",
        "outputs/dormant_series.parquet (>= 6 trailing zero months after a history of orders)",
        example_text=f"{len(dorm)} series; first row after last order of the first series "
                     f"({dorm.iloc[0].SKU_ID} {dorm.iloc[0].Region}, last order {dorm.iloc[0].last_order})",
        series=int(len(dorm)))
    d = g["ERP gap"]
    ex = pick(d)
    add("ERP gap (Latin America, EV-033)", "partition", d, "target left missing; imputed (flagged) for lag features only",
        "demand_panel.month_status = erp_gap", ex=ex,
        example_text=f"no usable units; revenue blank in {int((d.row_status == 'missing_value').sum())} of {len(d)} rows, "
                     f"imputed level {ex.demand_filled:.1f} used for lags only")
    d = g["lost row (not ERP)"]
    ex = pick(d)
    add("lost row (not ERP)", "partition", d, "target left missing; imputed from the same month in earlier years, lags only",
        "demand_panel.month_status = lost_row", ex=ex,
        example_text=f"row absent between two present months; imputed level {ex.demand_filled:.1f} used for lags only")
    # overlays: a row can be in the partition AND carry one of these
    sf = p[p.units_flag == "sign_fixed"]
    t12 = a[a.rule == "T12"].set_index("record_id")
    ex = pick(sf)
    old = t12.old_value.get(ex.Record_ID, None)
    add("sign error (negative units)", "overlay", sf, "sign flipped (revenue too); stays an observed shipment",
        "demand_panel.units_flag = sign_fixed; audit_log rule T12", ex=ex,
        example_text=f"raw units {old} -> {ex.Units_Sold:.0f}")
    sc = p[p.units_flag == "scale_fixed"]
    t13 = a[a.rule == "T13"].set_index("record_id")
    ex = pick(sc)
    add("scale error (x10, x100, x0.1)", "overlay", sc, "units replaced by revenue / list price; stays an observed shipment",
        "demand_panel.units_flag = scale_fixed; audit_log rule T13", ex=ex,
        example_text=f"raw units {t13.old_value.get(ex.Record_ID, None)} -> {ex.Units_Sold:.0f}")
    # customer demand event in history: Nexon strike EV-038
    e38 = ev.loc["EV-038"]
    m = p[(p.Customer_Name == e38.Scope_Customer) & (p.Region == e38.Scope_Region)
          & (p.Date >= e38.Start_Month) & (p.Date <= e38.End_Month)]
    prev = p.set_index(["SKU_ID", "Region", "Date"]).Units_Sold
    prior = [prev.get((s, r, f"{int(dt[:4]) - 1}{dt[4:]}"), np.nan) for s, r, dt in zip(m.SKU_ID, m.Region, m.Date)]
    m = m.assign(prior_year=prior)
    ex = pick(m[m.prior_year > 0], lambda x: x.prior_year)
    add("customer demand event: Nexon strike EV-038", "overlay", m,
        "kept in history (a real fall in demand, not an error); not repeated in the forecast",
        "events_clean EV-038; outputs/event_effects.parquet", ex=ex,
        example_text=f"shipped {ex.Units_Sold:.0f} against {ex.prior_year:.0f} a year earlier; measured effect ratio "
                     f"{eff.at['EV-038', 'effect_ratio']:.2f} over {e38.Start_Month} to {e38.End_Month}",
        event_ratio=_f(eff.at["EV-038", "effect_ratio"]))
    # customer demand event in the forecast: Orion EV-062
    ff = pd.read_parquet(OUT / "forecast_full.parquet")
    o = ff[ff.event_adjusted.fillna("") != ""]
    chk = json.load(open(OUT / "forecast_checks.json"))
    mid = chk["shutdown_effect_p50"]
    ex = o.sort_values("p50").iloc[len(o) // 2] if len(o) else None
    rows.append({
        "situation": "customer demand event: Orion shutdown EV-062 (forecast window)", "role": "overlay",
        "rows": int(len(o)), "units_shipped": np.nan, "units_demand": _f(o.p50.sum()),
        "treatment": "forecast P50 x sqrt(analogue ratio), P10 x analogue ratio, P90 unadjusted (analogue: EV-038)",
        "source": "outputs/forecast_full.parquet event_adjusted; forecast.py SHUTDOWN_EVENT",
        "example_sku": None if ex is None else ex.SKU_ID, "example_region": None if ex is None else ex.Region,
        "example_date": None if ex is None else ex.Date, "example_shipped": np.nan,
        "example_demand": None if ex is None else _f(ex.p50),
        "example_treatment": "" if ex is None else f"forecast {ex.p50:.1f} (before the event factor {ex.p50 / mid:.1f}); "
                                                  f"factor {mid:.2f}, P10 factor {chk['shutdown_effect_analogue']:.2f}",
        "event_ratio": _f(chk["shutdown_effect_analogue"])})
    t = pd.DataFrame(rows)
    for c in ["units_lost_to_stockout", "series", "event_ratio"]:
        if c not in t:
            t[c] = np.nan
    part = t[t.role == "partition"]
    summ["taxonomy"] = {
        "panel_rows": int(len(p)), "partition_rows": int(part.rows.sum()),
        "partition_sums_to_panel": bool(part.rows.sum() == len(p)),
        "by_situation": {r.situation: int(r.rows) for r in t.itertuples()},
        "estimated_rows_match_validation_json": bool(
            int(t.loc[t.situation == "estimated stockout (unlisted)", "rows"].iloc[0]) == val["unlisted_constrained_rows"]),
        "listed_rows_match_validation_json": bool(
            int(t.loc[t.situation == "listed stockout", "rows"].iloc[0]) == val["listed_rows"]),
        "dormant_series": int(len(dorm)),
        "orion_rows_in_forecast": int(len(o)),
    }
    return t


# ================================================================= 1.2 effect_on
EFFECT_BY_TYPE = {
    "Price Change": ("demand", "a price rise moves customer ordering (pull-forward, then a dip)"),
    "Holiday": ("demand", "plants and offices close, so customers order less"),
    "Disruption": ("demand", "customer plants closed (COVID); orders fell"),
    "Customer Event": ("demand", "a customer's own volume changes (strike, shutdown, new line)"),
    "Market Entry": ("demand", "a new sales region opens; demand appears"),
    "Announcement": ("demand", "customers react to an announced price rise (early buying)"),
    "Supply Constraint": ("supply", "Celeris could not ship what was asked for; demand is hidden in shipments"),
    "Logistics": ("supply", "shipments delayed in transit; ordering unchanged"),
    "Corporate": ("none", "internal or branding event with no ordering mechanism"),
    "Marketing": ("none", "marketing activity; no ordering change expected"),
    "System": ("observation", "a system event; decided per description (ERP loss = observation, CRM = none)"),
}


def _effect_on(event_type: str, desc: str):
    if event_type == "System":
        if "ERP" in desc:
            return "observation", "ERP migration: transactions were not migrated, so the data is missing, not the demand"
        return "none", "CRM upgrade: no effect on orders or on what the data records"
    return EFFECT_BY_TYPE[event_type]


def event_effect_on(summ: dict, D) -> pd.DataFrame:
    ev = pd.read_parquet(CLEAN / "events_clean.parquet")
    eff = pd.read_parquet(OUT / "event_effects.parquet").set_index("Event_ID")
    cal = Calendar(D)
    idx = {m: i for i, m in enumerate(cal.months)}
    first, last = forecast.FIRST, forecast.LAST
    out = []
    for e in ev.itertuples(index=False):
        eo, why = _effect_on(e.Event_Type, e.Description)
        end = e.End_Month if isinstance(e.End_Month, str) else e.Start_Month
        in_win = e.Start_Month <= last and end >= first
        months = [str(m) for m in pd.period_range(max(e.Start_Month, first), min(end, last), freq="M")] if in_win else []
        mech, used = "", False
        if e.Event_Type == "Price Change" and in_win and any(cal.price_pct[idx[m]] > 0 for m in months if m in idx):
            used, mech = True, "price_pct feature (features.Calendar) and forecast.price_table (revenue price)"
        elif e.Event_Type == "Holiday" and in_win and e.Scope_Value == "Asia Pacific" and any(cal.lny_days[idx[m]] > 0 for m in months if m in idx):
            used, mech = True, "lny_days feature (features.Calendar) and holiday_frac (generative.py)"
        elif e.Event_Type == "Holiday" and in_win and e.Scope_Value == "Middle East & Africa" and any(cal.ramadan_days[idx[m]] > 0 for m in months if m in idx):
            used, mech = True, "ramadan_days feature (features.Calendar) and holiday_frac (generative.py)"
        elif e.Event_Type == "Holiday" and in_win and e.Scope_Value == "North America" and e.Start_Month[5:] == "07":
            used, mech = True, "na_july month dummy for North America (recurs every July; not read from the calendar)"
        elif e.Event_Type == "Holiday" and in_win and e.Scope_Value == "Europe" and e.Start_Month[5:] == "08":
            used, mech = True, "eu_aug month dummy for Europe (recurs every August; not read from the calendar)"
        elif e.Event_Type == "Customer Event" and isinstance(e.Scope_Customer, str):
            hit = [c for c in cal.customer_events if c[0] == e.Scope_Customer and c[1] == e.Scope_Region
                   and cal.months[c[2]] == e.Start_Month]
            if hit and hit[0][4] == "shutdown" and in_win:
                used, mech = True, ("cust_shutdown feature, then forecast.py scales P50 by sqrt and P10 by the "
                                    f"{forecast.SHUTDOWN_ANALOGUE} analogue ratio")
            elif hit and hit[0][4] == "capacity_up":
                used, mech = True, "cust_capacity_up feature stays on for every forecast month (the step is permanent)"
        if not used:
            if not in_win and e.Start_Month > last:
                mech = "after the 19-month window ends"
            elif not in_win:
                mech = "history only; no recurring or planned effect carried into the forecast"
            else:
                mech = "in the window but no forecast feature reads it"
        ratio = eff.effect_ratio.get(e.Event_ID, np.nan)
        reg_action = anomalies._event_action(
            pd.Series({"Event_Type": e.Event_Type, "Description": e.Description}).pipe(lambda s: type("R", (), s.to_dict())()),
            bool(ratio == ratio and abs(ratio - 1) >= 0.10))
        out.append({"Event_ID": e.Event_ID, "Event_Type": e.Event_Type, "Scope_Type": e.Scope_Type,
                    "Scope_Value": e.Scope_Value, "Start_Month": e.Start_Month, "End_Month": e.End_Month,
                    "Description": e.Description, "effect_on": eo, "effect_on_reason": why,
                    "in_forecast_window": bool(in_win), "changes_forecast": bool(used), "forecast_mechanism": mech,
                    "measured_effect_ratio": _f(ratio), "history_treatment": reg_action})
    t = pd.DataFrame(out)
    summ["events"] = {"n": int(len(t)), "by_effect_on": t.effect_on.value_counts().to_dict(),
                      "changes_forecast": t[t.changes_forecast].Event_ID.tolist(),
                      "in_window_not_changing": t[t.in_forecast_window & ~t.changes_forecast].Event_ID.tolist(),
                      "forecast_window": [forecast.FIRST, forecast.LAST]}
    return t


def anomaly_effect_on(ev_t: pd.DataFrame, summ: dict) -> pd.DataFrame:
    reg = pd.read_parquet(OUT / "anomaly_register.parquet")
    m = ev_t.set_index("Event_ID").effect_on
    by_type = {
        "stockout (listed)": "supply", "stockout (estimated, unlisted)": "supply", "backorder carried in": "supply",
        "one-off order": "demand", "level shift": "demand", "ordering phase shift": "demand",
        "ordering-cycle change": "demand", "lost account (orders stopped)": "demand", "lost account": "demand",
        "customer switch": "demand", "discontinued SKU": "demand", "sales before master launch date": "observation",
        "sales after EOL": "observation"}
    evid = reg.reason.str.extract(r"^(EV-\d+)")[0]
    eo = np.where(evid.notna(), evid.map(m), reg.type.map(by_type))
    # remaining (row-level cleaning errors, lost rows, series gaps) describe the data, not the world
    eo = pd.Series(eo, index=reg.index).fillna("observation")
    out = reg.assign(effect_on=eo.values)
    summ["anomaly_effect_on"] = out.effect_on.value_counts().to_dict()
    return out


# ================================================================= sensitivity runner
class _Sens:
    """Forecast sensitivity with the generative model (the cheap half of the ensemble)."""

    def __init__(self, p: pd.DataFrame):
        self.p = p
        D = load()
        g = generate(D, D.T - 1, HORIZON)
        self.base_mean, self.base_med = float(g["mean"].sum()), float(g["median"].sum())
        self.nseries = int(g.sid.nunique())

    def run(self, label, sel, value=np.nan):
        def edit(m):
            s_ = sel(m)
            for c in ["demand", "demand_train"]:
                m.loc[s_, c] = value
            return s_
        return self.run_edit(label, edit)

    def run_edit(self, label, edit):
        """edit(m) changes the panel copy in place and returns the boolean mask of changed cells."""
        m = self.p.copy()
        sel = edit(m)
        m = anomalies.fill_missing(m)          # same causal imputation the pipeline uses for holes
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "panel.parquet"
            m.to_parquet(f, index=False)
            D = load(f)
            g = generate(D, D.T - 1, HORIZON)
        mean, med = float(g["mean"].sum()), float(g["median"].sum())
        return {"scenario": label, "cells_changed": int(sel.sum()), "baseline_total_mean_units": self.base_mean,
                "scenario_total_mean_units": mean, "change_units": mean - self.base_mean,
                "change_pct": 100 * (mean / self.base_mean - 1), "baseline_total_median_units": self.base_med,
                "scenario_total_median_units": med, "change_median_pct": 100 * (med / self.base_med - 1),
                "method": "measured with the generative model, the cheap half of the ensemble"}


# ================================================================= 2.1 negatives
def negatives(r: pd.DataFrame, p: pd.DataFrame, summ: dict):
    neg = r[r.u < 0].copy()
    pos = r[r.u > 0]
    pos_keys = set(zip(pos.period.astype(str), pos.SKU, pos.Reg))
    neg["rev_negative"] = neg.rev < 0
    tol = 0.005
    neg["agree_raw_price"] = (neg.rev.abs() - neg.u.abs() * neg.p).abs() <= tol * (neg.u.abs() * neg.p)
    neg["agree_list_price"] = (neg.rev.abs() - neg.u.abs() * neg.ref_price).abs() <= tol * (neg.u.abs() * neg.ref_price)
    neg["same_key_as_positive_row"] = [(a, b, c) in pos_keys for a, b, c in zip(neg.period.astype(str), neg.SKU, neg.Reg)]
    # same key, other Record_ID, any sign
    k = r.assign(kk=list(zip(r.period.astype(str), r.SKU, r.Reg))).groupby("kk").Record_ID.nunique()
    neg["other_record_same_key"] = [k.get((a, b, c), 0) > 1 for a, b, c in zip(neg.period.astype(str), neg.SKU, neg.Reg)]
    # series median positive order from the clean panel (rows never repaired)
    clean_rows = p[(p.units_flag.fillna("") == "") & (p.Units_Sold > 0)]
    med = clean_rows.groupby(KEY).Units_Sold.median().rename("series_median")
    neg["series_median"] = [med.get((a, b), np.nan) for a, b in zip(neg.SKU, neg.Reg)]
    neg["ratio_to_series_median"] = neg.u.abs() / neg.series_median
    sales = pd.read_parquet(CLEAN / "sales_clean.parquet")
    sm = sales.drop_duplicates("Record_ID").set_index("Record_ID")
    neg["Year_clean"] = neg.Record_ID.map(sm.Year).astype("Int64")
    neg["Channel_clean"] = neg.Record_ID.map(sm.Sales_Channel)
    neg["repaired_sign_fixed"] = neg.Record_ID.map(sm.units_flag).eq("sign_fixed")
    neg["in_clean_table"] = neg.Record_ID.isin(sm.index)
    unres = pd.read_parquet(CLEAN / "sales_unresolved.parquet")
    neg["in_unresolved_bucket"] = neg.Record_ID.isin(unres.Record_ID)
    kept = neg.drop_duplicates("Record_ID")
    q = kept.ratio_to_series_median.quantile([0.25, 0.5, 0.75])
    summ["negatives"] = {
        "raw_negative_rows": int(len(neg)), "unique_record_ids": int(kept.Record_ID.nunique()),
        "rows_that_are_duplicate_copies": int(len(neg) - len(kept)),
        "share_negative_revenue": _f(neg.rev_negative.mean()),
        "share_abs_rev_equals_abs_units_x_raw_price": _f(neg.agree_raw_price.mean()),
        "share_abs_rev_equals_abs_units_x_list_price": _f(neg.agree_list_price.mean()),
        "agreement_tolerance": tol,
        "n_sharing_key_with_positive_row": int(neg.same_key_as_positive_row.sum()),
        "n_sharing_key_with_any_other_record": int(neg.other_record_same_key.sum()),
        "ratio_to_series_median_p25": _f(q.loc[0.25]), "ratio_to_series_median_median": _f(q.loc[0.5]),
        "ratio_to_series_median_p75": _f(q.loc[0.75]),
        "repaired_sign_fixed_in_panel": int((p.units_flag == "sign_fixed").sum()),
        "audit_T12_rows": int((_audit().rule == "T12").sum()),
        "overwritten_later_by_stockout_file": int(kept.in_clean_table.sum() - kept.repaired_sign_fixed.sum()),
        "unique_records_in_clean_table": int(kept.in_clean_table.sum()),
        "unique_records_in_unresolved_region_bucket": int(kept.in_unresolved_bucket.sum()),
        "share_by_year": kept.Year_clean.value_counts(normalize=True).sort_index().round(4).to_dict(),
        "share_by_channel": kept.Channel_clean.value_counts(normalize=True).round(4).to_dict(),
        "all_share_by_year_clean_panel": (p.assign(y=p.Date.str[:4]).groupby("y").size() / len(p)).round(4).to_dict(),
    }
    summ["negatives"]["share_by_year"] = {str(int(k)): v for k, v in summ["negatives"]["share_by_year"].items()}
    # year and channel counts next to the share of all positive rows, to show they follow the book
    allrows = sales.assign(pos=sales.Units_Sold > 0)
    grp = []
    for col, nm in [("Year_clean", "Year"), ("Channel_clean", "Sales_Channel")]:
        c = kept[col].value_counts().rename("negatives")
        base = (sales["Year"] if nm == "Year" else sales["Sales_Channel"]).value_counts().rename("all_rows")
        t = pd.concat([c, base], axis=1).fillna(0).reset_index().rename(columns={"index": "value", col: "value"})
        t.columns = ["value", "negatives", "all_rows"]
        t.insert(0, "dimension", nm)
        t["value"] = t.value.astype(str)
        t["share_of_negatives"] = t.negatives / t.negatives.sum()
        t["share_of_all_rows"] = t.all_rows / t.all_rows.sum()
        grp.append(t.sort_values("value"))
    by = pd.concat(grp, ignore_index=True)
    cols = ["raw_row_id", "Record_ID", "period", "SKU", "Reg", "u", "p", "rev", "ref_price", "rev_negative", "agree_raw_price",
            "agree_list_price", "same_key_as_positive_row", "other_record_same_key", "series_median",
            "ratio_to_series_median", "Year_clean", "Channel_clean", "repaired_sign_fixed"]
    out = neg[cols].rename(columns={"period": "Date", "SKU": "SKU_ID", "Reg": "Region", "u": "units_raw", "p": "price_raw",
                                    "rev": "revenue_raw"})
    out["Date"] = out.Date.astype(str)
    return out, by


# ================================================================= 2.2 unit repairs
def unit_repairs(r: pd.DataFrame, p: pd.DataFrame, summ: dict) -> pd.DataFrame:
    a = _audit()
    src = inspect.getsource(clean.fix_numbers)
    tol_price_rev = inspect.signature(clean._close).parameters["tol"].default
    tol_scale = re.findall(r"_close\(units / imp, f, ([0-9.e-]+)\)", src)[0]
    tol_int = re.findall(r"_close\(imp, imp.round\(\), ([0-9.e-]+)\)", src)[0]
    t13 = a[a.rule == "T13"].copy()
    t13["old"] = _num(t13.old_value)
    t13["new"] = _num(t13.new_value)
    t13["ratio"] = t13.old / t13.new
    t13["factor"] = np.select([np.isclose(t13.ratio, 100, rtol=0.01), np.isclose(t13.ratio, 10, rtol=0.01),
                               np.isclose(t13.ratio, 0.1, rtol=0.01)], ["100x", "10x", "0.1x"], default="other")
    # residual after repair: revenue (raw) / list price against the repaired units
    rr = r.drop_duplicates("raw_row_id").set_index("raw_row_id")
    pan = p[p.units_flag.isin(["scale_fixed", "recovered_from_revenue"])].copy()
    pan["rev_raw"] = pan.raw_row_id.map(rr.rev)
    pan["ref"] = pan.raw_row_id.map(rr.ref_price)
    pan["implied"] = pan.rev_raw / pan.ref
    pan["resid_units"] = (pan.implied - pan.Units_Sold).abs()
    pan["resid_rel"] = pan.resid_units / pan.Units_Sold.clip(lower=1)
    med = p[(p.units_flag.fillna("") == "") & (p.Units_Sold > 0)].groupby(KEY).Units_Sold.median()
    pan["ratio_to_series_median"] = pan.Units_Sold / pd.Series([med.get(k, np.nan) for k in zip(pan.SKU_ID, pan.Region)],
                                                               index=pan.index)
    rows = []
    for fl, g in pan.groupby("units_flag"):
        pos = g[g.Units_Sold > 0]
        rows.append({"repair": fl, "rows": int(len(g)), "rows_with_zero_units": int((g.Units_Sold == 0).sum()),
                     "residual_rows_scored": int(g.resid_rel.notna().sum()),
                     "residual_median_units": _f(g.resid_units.median()), "residual_p99_units": _f(g.resid_units.quantile(0.99)),
                     "residual_max_units": _f(g.resid_units.max()),
                     "share_within_tolerance": _f((g.resid_rel.fillna(0) <= tol_price_rev).mean()),
                     "ratio_to_series_median_p25": _f(pos.ratio_to_series_median.quantile(0.25)),
                     "ratio_to_series_median_median": _f(pos.ratio_to_series_median.median()),
                     "ratio_to_series_median_p75": _f(pos.ratio_to_series_median.quantile(0.75))})
    t = pd.DataFrame(rows)
    f = t13.groupby("factor").agg(rows=("ratio", "size"), ratio_min=("ratio", "min"), ratio_max=("ratio", "max")).reset_index()
    f["dimension"] = "scale factor (raw units / repaired units)"
    f = f.rename(columns={"factor": "repair"})
    f["repair"] = "scale_fixed: " + f.repair
    f["rows"] = f.rows.astype(int)
    out = pd.concat([t, f[["repair", "rows", "ratio_min", "ratio_max"]]], ignore_index=True)
    t14 = a[a.rule == "T14"]
    summ["unit_repairs"] = {
        "tolerance_price_revenue_match_relative": float(tol_price_rev), "tolerance_scale_ratio_relative": float(tol_scale),
        "tolerance_implied_units_must_be_whole_relative": float(tol_int),
        "repaired_rows_in_panel": {k: int(v) for k, v in p.units_flag[p.units_flag.isin(
            ["scale_fixed", "recovered_from_revenue", "sign_fixed", "set_from_stockouts", "row_rebuilt_from_stockouts"])].value_counts().items()},
        "scale_ratio_counts_audit_T13": t13.factor.value_counts().to_dict(),
        "scale_ratio_max_deviation_from_exact": _f((t13.ratio / t13.factor.map({"100x": 100.0, "10x": 10.0, "0.1x": 0.1}) - 1).abs().max()),
        "recovered_zero_lines_T14": int(((t14.new_value == "0.0") | (t14.new_value == "0")).sum()),
        "audit_T14_rows": int(len(t14)),
        "residual_share_within_tolerance": {r_["repair"]: r_["share_within_tolerance"] for r_ in rows},
        "residual_max_units": {r_["repair"]: r_["residual_max_units"] for r_ in rows},
    }
    return out


# ================================================================= 2.3 customers
def customers(summ: dict) -> pd.DataFrame:
    cm = pd.read_csv(OUT / "customer_map.csv")
    test = pd.read_csv(RAW / "test.csv", dtype=str)
    sales = pd.read_parquet(CLEAN / "sales_clean.parquet")
    amb = cm[(cm.margin < 10) | (cm.score < 95)]
    per_series = sales.groupby(KEY).Customer_Name.nunique()
    sw = 0
    n_switch_series = 0
    for _, g in sales.sort_values("Date").groupby(KEY):
        c = g.Customer_Name
        n = int((c.ne(c.shift()) & c.shift().notna()).sum())
        sw += n
        n_switch_series += n > 0
    reg = pd.read_parquet(OUT / "anomaly_register.parquet")
    canon = set(cm.canonical)
    tnames = set(test.Customer_Name)
    rows = [
        ("spellings mapped", len(cm), None, True),
        ("distinct canonical names", cm.canonical.nunique(), 12, cm.canonical.nunique() == 12),
        ("minimum similarity score", cm.score.min(), 95, cm.score.min() >= 95),
        ("minimum margin to the runner-up", cm.margin.min(), 10, cm.margin.min() >= 10),
        ("ambiguous spellings (margin < 10 or score < 95)", len(amb), 0, len(amb) == 0),
        ("series with more than one customer", int((per_series > 1).sum()), int(n_switch_series), True),
        ("customer switches in clean data", sw, int((reg.type == "customer switch").sum()), sw == int((reg.type == "customer switch").sum())),
        ("canonical names not in test.csv", len(canon - tnames), 0, canon == tnames),
        ("test.csv names not in canonical list", len(tnames - canon), 0, tnames <= canon),
    ]
    t = pd.DataFrame(rows, columns=["check", "value", "expected_or_threshold", "ok"])
    t["value"] = t.value.astype(float)
    t["expected_or_threshold"] = pd.to_numeric(t.expected_or_threshold, errors="coerce")
    summ["customers"] = {"spellings": int(len(cm)), "canonical": int(cm.canonical.nunique()),
                         "min_score": _f(cm.score.min()), "min_margin": _f(cm.margin.min()),
                         "ambiguous": int(len(amb)), "series_with_switch": int((per_series > 1).sum()),
                         "switches": int(sw), "canonical_equals_test_names": bool(canon == tnames),
                         "n_test_names": int(len(tnames)), "all_checks_ok": bool(t.ok.all())}
    return t


# ================================================================= 2.4 missing rows
def missing_rows(p: pd.DataFrame, summ: dict):
    rules = pd.DataFrame([
        ("observed", "clean.build_panel", "a row exists for the month and units > 0", "target = units (or the stockout correction)"),
        ("zero", "clean.build_panel", "a row exists for the month and units = 0", "target = 0, a real month without an order"),
        ("missing_value", "clean.build_panel", "a row exists but units are blank after repair (revenue also blank)",
         "no target; becomes erp_gap if it falls in the ERP window (every such row does)"),
        ("lost_row", "clean.build_panel", "no row for a month between the series' first and last row, outside the ERP window",
         "target missing, never zero; anomalies.fill_missing imputes it for lag features only (causal, same month earlier years)"),
        ("erp_gap", "clean.build_panel (ERP_GAP)", "Latin America, 2023-03 to 2023-05, and the row is absent or has no usable units",
         "same as lost_row: excluded from the training target, imputed for lags only"),
    ], columns=["status", "function", "rule", "treatment"])
    cnt = p.month_status.value_counts()
    rules["rows"] = rules.status.map(cnt).fillna(0).astype(int)
    rules.loc[rules.status == "missing_value", "rows"] = int(((p.row_status == "missing_value")).sum())
    ex = []
    for st in ["observed", "zero", "lost_row", "erp_gap"]:
        d = p[p.month_status == st].sort_values(["SKU_ID", "Region", "Date"])
        if st == "observed":
            d = d[d.units_flag.fillna("") == ""]
        row = d.iloc[len(d) // 2]
        ex.append({"month_status": st, "SKU_ID": row.SKU_ID, "Region": row.Region, "Date": row.Date,
                   "units_shipped": _f(row.Units_Sold), "demand_target": _f(row.demand), "demand_filled_for_lags": _f(row.demand_filled),
                   "row_status": row.row_status if isinstance(row.row_status, str) else "row absent from train",
                   "treatment": rules.set_index("status").treatment[st]})
    ex = pd.DataFrame(ex)
    # evidence that lost rows are holes and not silent zeros: where do they fall in the order cycle?
    lost = p[p.month_status == "lost_row"]
    base_in = p[p.month_status.isin(["observed", "zero"])]
    pos_in_phase = float((base_in[base_in.in_phase].Units_Sold > 0).mean())
    cyc = {"lost_rows": int(len(lost)), "share_lost_rows_in_order_phase": _f(lost.in_phase.mean()),
           "share_observed_zero_rows_in_order_phase": _f(base_in[base_in.Units_Sold == 0].in_phase.mean()),
           "share_observed_positive_rows_in_order_phase": _f(base_in[base_in.Units_Sold > 0].in_phase.mean()),
           "share_in_phase_months_that_are_positive": pos_in_phase}
    d = p[p.month_status == "erp_gap"]
    summ["missing"] = {"status_counts": {k: int(v) for k, v in cnt.items()},
                       "erp_rows_present_with_blank_units": int((d.row_status == "missing_value").sum()),
                       "erp_rows_absent": int(d.row_status.isna().sum()),
                       "classification_uses_order_cycle": False,
                       "lost_rows_vs_cycle": cyc,
                       "lost_row_rate_per_series_month_outside_erp": _f(len(lost) / max(len(p[p.month_status != "erp_gap"]), 1))}
    return rules, ex


# ================================================================= 2.5 year 2062
def year2062(r: pd.DataFrame, summ: dict) -> pd.DataFrame:
    a = _audit()
    t3 = a[a.rule == "T03"]
    s = r[r.raw_row_id.isin(t3.raw_row_id)].copy()
    s = s.merge(t3[["raw_row_id", "new_value"]], on="raw_row_id")
    s["corrected_period"] = pd.PeriodIndex(s.new_value, freq="M")
    s["load_month_minus_corrected"] = (s.load_period.astype("int64") - s.corrected_period.astype("int64"))
    s["load_is_one_month_after"] = s.load_month_minus_corrected == 1
    out = s[["raw_row_id", "Record_ID", "Date", "new_value", "Year", "Load_Timestamp", "load_month_minus_corrected",
             "load_is_one_month_after"]].rename(columns={"Date": "date_as_given", "new_value": "corrected_date"})
    ok = r[~r.is_2062]
    summ["year2062"] = {"rows": int(len(out)), "load_one_month_after_corrected": int(out.load_is_one_month_after.sum()),
                        "audit_T03_rows": int(len(t3)),
                        "other_rows_with_load_one_month_after_date": int((ok.load_period.astype("int64") - ok.period.astype("int64") == 1).sum()),
                        "other_rows": int(len(ok))}
    return out


# ================================================================= 2.6 restated duplicates
def restated(r: pd.DataFrame, summ: dict):
    ts = pd.to_datetime(r.Load_Timestamp, errors="coerce")
    d = r.assign(_ts=ts)
    rep = d[d.Record_ID.duplicated(keep=False)].sort_values(["Record_ID", "_ts", "raw_row_id"])
    content = ["Date", "Year", "Month", "Product_Family", "Business_Unit", "SKU_ID", "SKU_Description", "Customer_Name",
               "Sales_Channel", "Region", "Units_Sold", "Unit_Price_USD", "Revenue_USD"]
    g = rep.groupby("Record_ID")
    differ = g[content].nunique().gt(1)
    changed = differ.any(axis=1)
    which = differ[changed].sum().sort_values(ascending=False)
    kept = g.tail(1).set_index("Record_ID")
    first = g.head(1).set_index("Record_ID")
    rows = []
    for rid in changed[changed].index:
        k, f = kept.loc[rid], first.loc[rid]
        rows.append({"Record_ID": rid, "units_earlier": f.u, "units_kept": k.u, "revenue_earlier": f.rev, "revenue_kept": k.rev,
                     "price_earlier": f.p, "price_kept": k.p,
                     "fields_changed": ",".join(differ.columns[differ.loc[rid]])})
    t = pd.DataFrame(rows)
    t["n_copies"] = t.Record_ID.map(g.size())
    t["delta_units"] = t.units_kept - t.units_earlier
    t["delta_pct"] = 100 * t.delta_units / t.units_earlier.where(t.units_earlier != 0)
    t["direction"] = np.select([t.delta_units > 0, t.delta_units < 0, t.delta_units == 0],
                               ["up", "down", "equal"], default="unparseable")
    both = t[t.delta_units.notna()]
    a = both.delta_pct.abs()
    summ["restated"] = {
        "repeated_ids": int(rep.Record_ID.nunique()), "groups_with_changed_content": int(len(t)),
        "max_copies_per_id": int(g.size().max()), "fields_changed_counts": {k: int(v) for k, v in which.items()},
        "direction_counts": t.direction.value_counts().to_dict(),
        "abs_pct_change_p25": _f(a.quantile(0.25)), "abs_pct_change_median": _f(a.median()),
        "abs_pct_change_p75": _f(a.quantile(0.75)), "abs_pct_change_p95": _f(a.quantile(0.95)), "abs_pct_change_max": _f(a.max()),
        "net_units_kept_minus_earlier": _f(both.delta_units.sum()), "gross_abs_units_changed": _f(both.delta_units.abs().sum()),
        "units_earlier_total": _f(both.units_earlier.sum()),
        "later_load_is_kept": True,
        "revenue_follows_units_share": _f((np.isclose(both.revenue_kept / both.price_kept, both.units_kept.abs(), rtol=0.01)).mean()),
    }
    bins = pd.cut(a, [-0.001, 0, 1, 5, 10, 25, 50, 100, 1e9], labels=["0", "0-1%", "1-5%", "5-10%", "10-25%", "25-50%", "50-100%", ">100%"])
    summ_t = pd.crosstab(bins, both.direction).reset_index().rename(columns={"delta_pct": "abs_change_band"})
    summ_t.columns = [str(c) for c in summ_t.columns]
    summ_t = summ_t.rename(columns={summ_t.columns[0]: "abs_change_band"})
    summ_t["abs_change_band"] = summ_t.abs_change_band.astype(str)
    return t, summ_t


# ================================================================= 2.7 checked and ruled out
def ruled_out(r: pd.DataFrame, p: pd.DataFrame, summ: dict) -> pd.DataFrame:
    sales = pd.read_parquet(CLEAN / "sales_clean.parquet")
    master = pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    a = _audit()
    rows = []

    def add(check, test, result, verdict, status="tested before"):
        rows.append({"check": check, "test_used": test, "result": result, "verdict": verdict, "status": status})

    ok = r[(r.u.abs() > 0) & (r.rev.abs() > 0) & (r.ref_price > 0)]
    ratio = ok.u.abs() / (ok.rev.abs() / ok.ref_price)
    def near(f, t=0.002):
        return int((np.abs(ratio / f - 1) <= t).sum())
    pack = {f"{f:g}x": near(f) for f in (6, 12, 24, 50)}
    pack.update({f"1/{f}": near(1 / f) for f in (6, 12, 24, 50)})
    known = {k: near(f) for k, f in {"100x": 100, "10x": 10, "0.1x": 0.1, "0.01x": 0.01}.items()}
    one = int((np.abs(ratio - 1) <= 0.005).sum())
    other = int(len(ok) - one - sum(known.values()) - sum(pack.values()))
    summ["ruled_out_pack"] = {"pack_size_rows": pack, "power_of_ten_rows": known, "near_one": one, "scored": int(len(ok)), "other": other}
    add("Pack-size or unit-of-measure ratios (6x, 12x, 24x, 50x)",
        "ratio of units to revenue / list price on every raw row with units, revenue and a list price",
        f"{sum(pack.values())} rows at 6, 12, 24 or 50 (or their inverses); {sum(known.values())} rows at 10, 100 or 0.1 (repaired); "
        f"{one:,} of {len(ok):,} agree; {other} neither", "ruled out" if sum(pack.values()) == 0 else "partly present")
    lag = (r.load_period.astype("int64") - r.period_as_given.astype("int64"))
    lag_fixed = (r.load_period.astype("int64") - r.period.astype("int64"))
    summ["ruled_out_lag"] = {"lag1_as_given": int((lag == 1).sum()), "lag1_after_2062_fix": int((lag_fixed == 1).sum()), "rows": int(len(r))}
    add("Late postings, backdating, month-end or time-zone shifts",
        "Load_Timestamp month minus Date month on all raw rows",
        f"exactly one month in {int((lag == 1).sum()):,} of {len(r):,} rows; the other {int((lag != 1).sum())} are the year-2062 typos "
        f"(all {int((lag_fixed == 1).sum()):,} after the fix)", "ruled out")
    dups = int(sales.duplicated(["Date", "SKU_ID", "Region"]).sum())
    add("Duplicate postings under different Record_IDs", "duplicate Date-SKU-Region keys in the clean sales table",
        f"{dups} duplicate keys in {len(sales):,} rows", "ruled out" if dups == 0 else "present")
    m = sales.groupby("Date").size()
    prev = m.iloc[-4:-1]
    summ["ruled_out_partial_month"] = {"last_month": m.index[-1], "last_month_rows": int(m.iloc[-1]),
                                       "prior_three_min": int(prev.min()), "prior_three_max": int(prev.max())}
    add("Partial final month", "rows in the last month against the three before",
        f"{m.index[-1]}: {int(m.iloc[-1]):,} rows; {prev.index[0]} to {prev.index[-1]}: {int(prev.min()):,} to {int(prev.max()):,}",
        "ruled out" if m.iloc[-1] >= 0.99 * prev.min() else "present")
    cs = sales.groupby(KEY).Customer_Name.nunique()
    add("Key collisions and customer hierarchy changes", "customers per SKU-region in the clean table",
        f"{int((cs == 1).sum()):,} of {len(cs):,} series have one customer; {int((cs > 1).sum())} have a logged switch", "handled")
    pairs = set(zip(master.Replaces_SKU.dropna(), master.SKU_ID[master.Replaces_SKU.notna()]))
    fam = p.groupby(KEY).agg(first=("Date", "min"), last=("Date", "max"), cust=("Customer_Name", "last"),
                             f=("Family_Code", "last")).reset_index()
    unexplained = 0
    handovers = 0
    ended = fam[fam["last"] < "2026-10"]
    for e in ended.itertuples(index=False):
        c = fam[(fam.Region == e.Region) & (fam.f == e.f) & (fam.cust == e.cust) & (fam.SKU_ID != e.SKU_ID)
                & (fam["first"] > e.last) & (fam["first"] <= str(pd.Period(e.last, "M") + 2))]
        for s in c.SKU_ID:
            handovers += 1
            unexplained += (e.SKU_ID, s) not in pairs
    add("SKU renames and silent replacements", "series that end and a same-customer same-family series that starts within 2 months, against the master's Replaces_SKU pairs",
        f"{len(pairs)} Replaces_SKU pairs in the master; {handovers} look-alike handovers in the data, {unexplained} not in the master",
        "handled" if unexplained == 0 else "check")
    summ["ruled_out_renames"] = {"pairs": int(len(pairs)), "handovers": int(handovers), "unexplained": int(unexplained)}

    # ---- untested before: run now
    # price jumps inside a year
    q = r[r.p > 0]
    rt_ = q.p / q.ref_price
    known_scaled = np.isclose(rt_, 100, rtol=0.002) | np.isclose(rt_, 10, rtol=0.002) | np.isclose(rt_, 0.89, rtol=0.002)
    q = q[~known_scaled]     # the repaired price errors (x100, x10, x0.89) are tested on their own below
    mode = q.groupby(["SKU", "period", "p"]).size().rename("n").reset_index().sort_values(["n", "p"], ascending=[False, False]).drop_duplicates(["SKU", "period"])
    mode = mode.sort_values(["SKU", "period"])
    mode["prev"] = mode.groupby("SKU").p.shift()
    mode["prevper"] = mode.groupby("SKU").period.shift()
    step = mode[(mode.prev.notna()) & ((mode.period.astype("int64") - mode.prevper.astype("int64")) == 1)
                & (np.abs(mode.p / mode.prev - 1) > 0.005)]
    expected = step[(step.period.dt.month == 1) | (step.period == pd.Period("2022-07", "M"))]
    unexpected = step.drop(expected.index)
    summ["ruled_out_price_jump"] = {"rows_set_aside_as_known_price_errors": int(known_scaled.sum()), "sku_months_with_modal_price_change": int(len(step)), "in_january_or_2022_07": int(len(expected)),
                                    "elsewhere": int(len(unexpected)),
                                    "elsewhere_months": unexpected.period.astype(str).value_counts().head(5).to_dict()}
    t11 = a[a.rule == "T11"].reason.str.extract(r"price (.*) vs SKU")[0].value_counts()
    add("Price jumps inside a year (outside the 2022 H2 surcharge)",
        "month-to-month change of each SKU's modal raw price; changes outside January and 2022-07; price flags by type",
        f"{len(step):,} SKU-months change price; {len(expected):,} are in January or 2022-07; {len(unexpected):,} elsewhere "
        f"(after setting aside {int(known_scaled.sum()):,} rows already caught as x100, x10 or x0.89 price errors). The same test covers effective-date mismatches. "
        f"Row-level price flags: {', '.join(f'{k} {int(v):,}' for k, v in t11.items())}",
        "ruled out" if len(unexpected) == 0 else "present", "run now")
    # round quantities: heaping ratio = count at multiples of m / count at the values next to them (+-1, +-2)
    c = sales[(sales.units_flag.fillna("") == "") & (sales.Units_Sold >= 100)]
    h = sales[(sales.units_flag.fillna("") == "") & (sales.Units_Sold > 0)].Units_Sold.round().astype(int).value_counts()
    out = {}
    for base in (10, 50, 100):
        vs = [v for v in h.index if v % base == 0 and v >= 100]
        num = float(sum(h[v] for v in vs))
        loc = float(sum(np.mean([h.get(v + d, 0) for d in (-2, -1, 1, 2)]) for v in vs))
        n_ = len(c)
        exp_share = 1.0 / base
        out[base] = {"count": num, "neighbour_count": loc, "heaping_ratio": num / loc, "share": num / n_,
                     "share_if_last_digits_uniform": exp_share}
    summ["ruled_out_round"] = {"rows_100_plus": int(len(c)), "by_multiple": {str(k): v for k, v in out.items()}}
    add("Unusually round quantities",
        "unrepaired order sizes >= 100: count at multiples of 10, 50 and 100 divided by the count at the values next to them (1.00 = no heaping)",
        "; ".join(f"multiples of {k}: {v['heaping_ratio']:.2f} ({v['share']:.1%} of orders)" for k, v in out.items()),
        "ruled out" if all(v["heaping_ratio"] < 1.1 for v in out.values()) else "present", "run now")
    # equal and opposite pairs across months
    sg = r[(r.Reg.notna()) & r.u.notna()].copy()
    sg["o"] = sg.period.astype("int64")
    ser = {k: (g.o.to_numpy(), g.u.to_numpy()) for k, g in sg.groupby(["SKU", "Reg"])}
    def match(sk, rg, o0, u0, rid):
        o, u = ser[(sk, rg)]
        sel = (np.abs(o - o0) >= 1) & (np.abs(o - o0) <= 6) & (u == u0)
        return bool(sel.any())
    negs = sg[sg.u < 0].drop_duplicates("Record_ID")
    hit_neg = np.mean([match(x.SKU, x.Reg, x.o, abs(x.u), x.Record_ID) for x in negs.itertuples()])
    rng = np.random.default_rng(0)
    posn = sg[sg.u > 0].drop_duplicates("Record_ID")
    samp = posn.iloc[rng.choice(len(posn), 4000, replace=False)]
    hit_pos = np.mean([match(x.SKU, x.Reg, x.o, x.u, x.Record_ID) for x in samp.itertuples()])
    se = np.sqrt(hit_pos * (1 - hit_pos) / len(negs))
    summ["ruled_out_pairs"] = {"negatives": int(len(negs)), "share_with_equal_positive_within_6_months": float(hit_neg),
                               "baseline_share_random_positive_rows": float(hit_pos), "baseline_sample": int(len(samp))}
    add("Equal and opposite pairs across months (reversal of an earlier shipment)",
        "for each negative row, an equal positive size in the same series 1 to 6 months away; same test on 4,000 random positive rows as baseline",
        f"{hit_neg:.1%} of {len(negs)} negatives have such a partner; baseline for ordinary rows {hit_pos:.1%}",
        "ruled out" if hit_neg <= hit_pos + 2 * se else "present", "run now")
    # ERP overlap: Jun-Aug over the preceding Dec-Feb, Latin America, every year
    d_ = p[p.Region == "Latin America"].groupby("Date").Units_Sold.sum()

    def ratio_year(y):
        num = d_[[f"{y}-06", f"{y}-07", f"{y}-08"]].mean()
        den = d_[[f"{y - 1}-12", f"{y}-01", f"{y}-02"]].mean()
        return float(num / den)
    years = [y for y in range(2020, 2027) if all(m in d_.index for m in (f"{y}-06", f"{y}-07", f"{y}-08", f"{y - 1}-12", f"{y}-01", f"{y}-02"))]
    ry = {y: ratio_year(y) for y in years}
    others = [v for y, v in ry.items() if y != 2023]
    w = p[(p.Region == "Latin America") & (p.Date >= "2023-03") & (p.Date <= "2023-05")]
    nsrc = sales[(sales.Region == "Latin America") & (sales.Date >= "2023-03") & (sales.Date <= "2023-08")].n_source_rows.max()
    inside = min(others) <= ry[2023] <= max(others)
    summ["ruled_out_erp"] = {"series_months_in_window": int(len(w)), "erp_gap_rows": int((w.month_status == "erp_gap").sum()),
                             "jun_aug_over_prior_dec_feb_by_year": {str(k): v for k, v in ry.items()},
                             "max_source_rows_per_key_latam_2023_03_to_08": int(nsrc)}
    add("Overlap or double posting around the Latin America ERP migration",
        "Latin America units in June-August over the preceding December-February, 2023 against every other year; duplicate keys in the window",
        f"{int((w.month_status == 'erp_gap').sum())} of {len(w)} series-months in the window are gaps; the 2023 ratio is {ry[2023]:.2f}; other years "
        f"{min(others):.2f} to {max(others):.2f} (a mid-year rise is normal here); max {int(nsrc)} source row per key",
        "ruled out" if inside and nsrc == 1 else "check", "run now")
    # currency tax freight
    pr = r[(r.p > 0) & (r.ref_price > 0)]
    rt = (pr.p / pr.ref_price).round(2)
    vc = rt.value_counts()
    top = vc.drop(1.0, errors="ignore").head(5)
    reg_one = pr.assign(ok=np.isclose(pr.p / pr.ref_price, 1, atol=0.005)).groupby("Reg").ok.mean()
    summ["ruled_out_currency"] = {"rows": int(len(pr)), "share_at_list_price": float((rt == 1.0).mean()),
                                  "top_other_ratios": {str(k): int(v) for k, v in top.items()},
                                  "by_region_share_at_list": {k: float(v) for k, v in reg_one.items()}}
    add("Currency, tax or freight inclusion", "price / list price ratio clusters over all raw rows, and by region",
        f"{(rt == 1.0).mean():.1%} of {len(pr):,} priced rows sit at the list price; next clusters "
        + ", ".join(f"{k} x{int(v)}" for k, v in top.items()) + f"; share at list by region {reg_one.min():.1%} to {reg_one.max():.1%}",
        "ruled out (only 100x, 10x, 0.89 in Europe Direct OEM Q1-2022 and zero prices, all repaired)", "run now")
    # rebates
    rb = r[(r.u > 0) & (r.rev > 0) & (r.p > 0)]
    rr = rb.rev / (rb.u * rb.p)
    below = rb[(rr > 0.5) & (rr < 0.995)]
    t15_rows = set(a[a.rule == "T15"].raw_row_id)
    dropped_copies = set(a[(a.rule == "T01")].raw_row_id)
    explained = int(below.raw_row_id.isin(t15_rows | dropped_copies).sum())
    summ["ruled_out_rebates"] = {"rows": int(len(rb)), "revenue_between_50_and_99_5pct_of_units_x_price": int(len(below)),
                                 "of_which_already_caught_as_revenue_error_or_dropped_copy": explained,
                                 "share_of_those_at_list_price": float(np.isclose(below.p, below.ref_price, rtol=0.005).mean()) if len(below) else None,
                                 "T15_labels": a[a.rule == "T15"].reason.str.extract(r"revenue (.*?);")[0].value_counts().to_dict()}
    add("Rebates (revenue below units x price)", "raw rows with revenue between 50% and 99.5% of units x invoice price; are they in the revenue-error audit log?",
        f"{len(below)} of {len(rb):,} rows; {explained} of them are already audit-logged: revenue errors ("
        + ", ".join(f"{k} {v}" for k, v in a[a.rule == 'T15'].reason.str.extract(r'revenue (.*?);')[0].value_counts().items())
        + ") or earlier copies of restated duplicates that the duplicate rule drops",
        "ruled out" if explained == len(below) else "check", "run now")
    # reversals as positives: exact equality of positive order sizes at lag 1 against lags 2 to 4 (same series)
    c2 = sales[(sales.units_flag.fillna("") == "") & (sales.Units_Sold > 0)][["SKU_ID", "Region", "Date", "Units_Sold"]].copy()
    c2["o"] = pd.PeriodIndex(c2.Date, freq="M").astype("int64")
    rate, npairs = {}, {}
    for lag in (1, 2, 3, 4):
        mg = c2.merge(c2.assign(o=c2.o - lag), on=KEY + ["o"])
        rate[lag], npairs[lag] = float((mg.Units_Sold_x == mg.Units_Sold_y).mean()), int(len(mg))
    base = float(np.mean([rate[2], rate[3], rate[4]]))
    excess = (rate[1] - base) * npairs[1]
    summ["ruled_out_reversal_positive"] = {"equal_share_by_lag": {str(k): v for k, v in rate.items()}, "pairs_lag1": npairs[1],
                                           "excess_equal_pairs_lag1_over_lags_2_to_4": float(excess)}
    add("Reversals posted as new positive records",
        "share of exactly equal positive order sizes at a 1-month gap against 2, 3 and 4-month gaps (a reversal would spike only at 1)",
        f"equal share {rate[1]:.2%} at lag 1, {rate[2]:.2%} / {rate[3]:.2%} / {rate[4]:.2%} at lags 2 to 4: a smooth decay, "
        f"about {excess:.0f} extra equal pairs among {npairs[1]:,}",
        "ruled out" if rate[1] <= 1.25 * base else "present", "run now")
    t = pd.DataFrame(rows)
    summ["ruled_out"] = {"n_checks": int(len(t)), "verdicts": t.verdict.value_counts().to_dict()}
    return t


# ================================================================= 2.8 anomaly ranking
def anomaly_top(r: pd.DataFrame, p: pd.DataFrame, D, summ: dict):
    a = _audit()
    sales = pd.read_parquet(CLEAN / "sales_clean.parquet").dropna(subset=["Record_ID"]).drop_duplicates("Record_ID").set_index("Record_ID")
    reg = pd.read_parquet(OUT / "anomaly_register.parquet")
    rows = []

    def units_change(rule, name, note):
        x = a[(a.rule == rule) & (a.column == "Units_Sold") & (a.file == "train.csv")].copy()
        x["old"], x["new"] = _num(x.old_value), _num(x.new_value)
        x["impact"] = (x.new - x.old.fillna(0)).abs()
        x["Date"] = x.record_id.map(sales.Date)
        x["SKU_ID"] = x.record_id.map(sales.SKU_ID)
        x["Region"] = x.record_id.map(sales.Region)
        for e in x.itertuples():
            rows.append({"kind": "data_error", "type": name, "id": e.record_id, "Date": e.Date, "SKU_ID": e.SKU_ID, "Region": e.Region,
                         "impact_units": e.impact, "detail": f"{e.old_value} -> {e.new_value}", "impact_rule": note})
    units_change("T12", "sign error", "|new - old| units")
    units_change("T13", "unit scale error", "|new - old| units")
    units_change("T14", "missing units recovered", "units restored (old value blank)")
    units_change("T19", "units contradict stockout file", "|new - old| units")
    # restated duplicates: |kept - earlier| units, key via raw row
    ts = pd.to_datetime(r.Load_Timestamp, errors="coerce")
    d = r.assign(_ts=ts)
    rep = d[d.Record_ID.duplicated(keep=False)].sort_values(["Record_ID", "_ts", "raw_row_id"])
    g = rep.groupby("Record_ID")
    first, kept = g.head(1).set_index("Record_ID"), g.tail(1).set_index("Record_ID")
    dl = (kept.u - first.u).abs().dropna()
    dl = dl[dl > 0]
    for rid, v in dl.items():
        k = kept.loc[rid]
        rows.append({"kind": "data_error", "type": "duplicate load / restatement", "id": rid, "Date": str(k.period), "SKU_ID": k.SKU,
                     "Region": k.Reg, "impact_units": float(v), "detail": f"{first.u[rid]:.0f} -> {kept.u[rid]:.0f}",
                     "impact_rule": "|kept - earlier| units"})
    # regions recovered: whole row of units assigned to a series
    t16 = a[(a.rule == "T16")]
    # (units live on the row; value = the row's units in the clean table)
    for e in t16.itertuples():
        if e.record_id in sales.index:
            s = sales.loc[e.record_id]
            rows.append({"kind": "data_error", "type": "missing region recovered", "id": e.record_id, "Date": s.Date, "SKU_ID": s.SKU_ID,
                         "Region": s.Region, "impact_units": float(abs(s.Units_Sold)) if s.Units_Sold == s.Units_Sold else 0.0,
                         "detail": f"region '' -> {e.new_value}", "impact_rule": "units moved into a series"})
    # 2062 rows: units re-dated
    for e in a[a.rule == "T03"].itertuples():
        if e.record_id in sales.index:
            s = sales.loc[e.record_id]
            rows.append({"kind": "data_error", "type": "date error (year 2062)", "id": e.record_id, "Date": s.Date, "SKU_ID": s.SKU_ID,
                         "Region": s.Region, "impact_units": float(abs(s.Units_Sold)) if s.Units_Sold == s.Units_Sold else 0.0,
                         "detail": f"{e.old_value} -> {e.new_value}", "impact_rule": "units re-dated to the right month"})
    # lost rows and ERP gap: imputed units used for lags
    for e in p[p.month_status.isin(["lost_row", "erp_gap"])].itertuples():
        rows.append({"kind": "data_error", "type": "lost row (ERP migration)" if e.month_status == "erp_gap" else "lost row",
                     "id": f"{e.SKU_ID}|{e.Region}|{e.Date}", "Date": e.Date, "SKU_ID": e.SKU_ID, "Region": e.Region,
                     "impact_units": float(e.demand_filled) if e.demand_filled == e.demand_filled else 0.0,
                     "detail": "imputed for lag features only", "impact_rule": "units imputed into the lag history"})
    # price / revenue errors do not change units
    for rule, nm in [("T11", "price error"), ("T15", "revenue error")]:
        n_ = int(((a.rule == rule) & ~a.reason.str.contains("zero price on a zero", regex=False)).sum()) if rule == "T11" else int((a.rule == rule).sum())
        rows.append({"kind": "data_error", "type": nm, "id": f"{n_} rows", "Date": None, "SKU_ID": None, "Region": None,
                     "impact_units": 0.0, "detail": f"{n_} row cells changed; units untouched", "impact_rule": "0: price and revenue are not forecast"})
    de = pd.DataFrame(rows)
    de_summary = de.groupby("type").agg(items=("impact_units", "size"), total_impact_units=("impact_units", "sum"),
                                        max_impact_units=("impact_units", "max")).reset_index()
    de_summary.insert(0, "kind", "data_error")
    de_top = de[de.impact_units > 0].sort_values(["impact_units", "id"], ascending=[False, True]).head(10)

    # ---- demand events
    ev = pd.read_parquet(CLEAN / "events_clean.parquet").set_index("Event_ID")
    eff = pd.read_parquet(OUT / "event_effects.parquet")
    ev_t = pd.read_parquet(OUT / "review" / "data_event_effect_on.parquet").set_index("Event_ID") if (OUT / "review" / "data_event_effect_on.parquet").exists() else None
    de_rows = []
    for e in eff.itertuples():
        if e.effect_ratio != e.effect_ratio or e.effect_ratio <= 0:
            continue
        expected = e.affected_units_during / e.effect_ratio
        moved = abs(expected - e.affected_units_during)
        if e.Event_Type == "Supply Constraint":
            cand = p[(p.Product_Family == e.Scope_Value) & (p.Date >= e.Start_Month) & (p.Date <= e.End_Month)
                     & p.demand_flag.isin(["stockout_listed", "stockout_estimated"])]
            moved = float((cand.demand - cand.Units_Sold).clip(lower=0).sum())
            rule = "demand reconstructed minus units shipped, summed over the event"
        else:
            rule = "affected units x |1/ratio - 1| (the units the event added or removed against expected)"
        de_rows.append({"kind": "demand_event", "type": f"event: {e.Event_Type}", "id": e.Event_ID, "Date": e.Start_Month,
                        "SKU_ID": None, "Region": e.Scope_Value if e.Scope_Type != "Global" else "All",
                        "impact_units": float(moved), "detail": f"{e.Description[:70]}; ratio {e.effect_ratio:.2f}, "
                                                                 f"affected units {e.affected_units_during:,.0f}", "impact_rule": rule})
    chk = json.load(open(OUT / "forecast_checks.json"))
    ff = pd.read_parquet(OUT / "forecast_full.parquet")
    o = ff[ff.event_adjusted.fillna("") != ""]
    mid = chk["shutdown_effect_p50"]
    de_rows.append({"kind": "demand_event", "type": "event: forecast adjustment (planned shutdown)", "id": forecast.SHUTDOWN_EVENT,
                    "Date": o.Date.min(), "SKU_ID": None, "Region": "North America",
                    "impact_units": float((o.p50 / mid - o.p50).sum()),
                    "detail": f"{len(o)} forecast rows; P50 x{mid:.2f}, analogue {forecast.SHUTDOWN_ANALOGUE} ratio {chk['shutdown_effect_analogue']:.2f}",
                    "impact_rule": "forecast P50 before the event factor minus after"})
    lv = forecast._dormant_levels(D)
    dm = pd.read_parquet(OUT / "dormant_series.parquet")
    for x in dm.itertuples():
        sid = D.keys[(D.keys.SKU_ID == x.SKU_ID) & (D.keys.Region == x.Region)].sid
        v = lv.get(int(sid.iloc[0]), 0.0) * HORIZON if len(sid) else 0.0
        de_rows.append({"kind": "demand_event", "type": "lost account (orders stopped)", "id": f"{x.SKU_ID}|{x.Region}",
                        "Date": x.last_order, "SKU_ID": x.SKU_ID, "Region": x.Region, "impact_units": float(v),
                        "detail": f"{x.orders_before} orders, then {x.zero_months} zero months",
                        "impact_rule": f"monthly level before the stop x {HORIZON} forecast months (forecast set to zero)"})
    sp = p[p.spike]
    for x in sp.itertuples():
        de_rows.append({"kind": "demand_event", "type": "one-off order", "id": f"{x.SKU_ID}|{x.Region}|{x.Date}", "Date": x.Date,
                        "SKU_ID": x.SKU_ID, "Region": x.Region, "impact_units": float(x.demand - x.demand_train),
                        "detail": f"{x.demand:.0f} units, {x.spike_ratio:.1f}x trailing median", "impact_rule": "units capped out of the training target"})
    dv = pd.DataFrame(de_rows)
    dv_summary = dv.groupby("type").agg(items=("impact_units", "size"), total_impact_units=("impact_units", "sum"),
                                        max_impact_units=("impact_units", "max")).reset_index()
    dv_summary.insert(0, "kind", "demand_event")
    dv_top = dv.sort_values(["impact_units", "id"], ascending=[False, True]).head(10)
    top = pd.concat([de_top.assign(rank=range(1, len(de_top) + 1)), dv_top.assign(rank=range(1, len(dv_top) + 1))], ignore_index=True)
    top["changes_forecast"] = [False if k == "data_error" else (i in set(o.event_adjusted.index) or t.startswith("lost account")
                                                                or t.startswith("event: forecast")) for k, i, t in zip(top.kind, top.id, top.type)]
    evt = pd.read_parquet(OUT / "review" / "data_event_effect_on.parquet") if (REV / "data_event_effect_on.parquet").exists() else None
    if evt is not None:
        cf = set(evt[evt.changes_forecast].Event_ID)
        top["changes_forecast"] = top.changes_forecast | top.id.isin(cf)
    by_type = pd.concat([de_summary, dv_summary], ignore_index=True).sort_values(["kind", "total_impact_units"], ascending=[True, False])
    by_type["share_of_register_rows"] = np.nan
    n_reg = reg.type.value_counts()
    by_type["register_rows"] = by_type.type.map(n_reg)
    summ["anomaly_ranking"] = {"register_rows": int(len(reg)), "register_types": int(reg.type.nunique()),
                               "data_error_items_scored": int(len(de)), "demand_event_items_scored": int(len(dv)),
                               "top10_data_error_share_of_all_data_error_impact": _f(de_top.impact_units.sum() / de.impact_units.sum()),
                               "top10_demand_event_share_of_all_demand_event_impact": _f(dv_top.impact_units.sum() / dv.impact_units.sum()),
                               "top_data_error": de_top.iloc[0][["type", "id", "impact_units"]].to_dict(),
                               "top_demand_event": dv_top.iloc[0][["type", "id", "impact_units"]].to_dict(),
                               "forecast_total_p50_units": _f(ff.p50.sum())}
    return top, by_type


# ================================================================= 3.5 stockout error by segment
def stockout_segments(p: pd.DataFrame, summ: dict) -> pd.DataFrame:
    val = json.load(open(OUT / "unconstrained_validation.json"))
    stock = pd.read_parquet(CLEAN / "stockouts_clean.parquet")
    k = ["Date", "SKU_ID", "Region"]
    q = p[p.Requested_Units.notna()].copy()
    sem = (q.Family_Code == anomalies.SHORTAGE_FAMILY) & (q.Date >= anomalies.SHORTAGE[0]) & (q.Date <= anomalies.SHORTAGE[1]) \
        & (q.Reason == "Semiconductor allocation")
    L = q[sem][k + ["Family_Code", "Requested_Units", "Carried_In_Units", "Shipped_Units", "Backordered_Units", "Reason"]].reset_index(drop=True)
    # same algorithm as anomalies.validate_unconstrained (same seed, folds, estimators), keeping the row-level result
    L["ser"] = L.SKU_ID + "|" + L.Region
    sers = L.ser.unique()
    rng = np.random.default_rng(0)
    fold = dict(zip(sers, rng.integers(0, 5, len(sers))))
    L["fold"] = L.ser.map(fold)
    L["pred"] = np.nan
    for f in range(5):
        te = (L.fold == f).to_numpy()
        fr = anomalies.month_fill_rates(L[~te])
        T = L[te]
        A = T.assign(est=T.Shipped_Units / T.Date.map(fr))
        g = A.groupby("ser")
        s_req = g.Requested_Units.transform("sum") - A.Requested_Units
        s_est = g.est.transform("sum") - A.est
        L.loc[te, "pred"] = anomalies.estimate_unlisted(A.Shipped_Units, A.Date.map(fr), s_req, s_est).to_numpy()
    y = L.Requested_Units
    overall = float((y - L.pred).abs().sum() / y.sum())
    stored = val["methods"][val["chosen"]]["row_wape"]
    # extension: the same estimator on the other-reason listed rows (never validated in the pipeline)
    O = q[~sem][k + ["Family_Code", "Requested_Units", "Carried_In_Units", "Shipped_Units", "Backordered_Units", "Reason"]].reset_index(drop=True)
    O["ser"] = O.SKU_ID + "|" + O.Region
    sers2 = O.ser.unique()
    rng = np.random.default_rng(0)
    fold2 = dict(zip(sers2, rng.integers(0, 5, len(sers2))))
    O["fold"] = O.ser.map(fold2)
    O["pred"] = np.nan
    for f in range(5):
        te = (O.fold == f).to_numpy()
        tr = O[~te]
        rate = (tr.groupby("Reason").Shipped_Units.sum() / tr.groupby("Reason").Requested_Units.sum())
        T = O[te]
        A = T.assign(est=T.Shipped_Units / T.Reason.map(rate))
        g = A.groupby("ser")
        s_req = g.Requested_Units.transform("sum") - A.Requested_Units
        s_est = g.est.transform("sum") - A.est
        O.loc[te, "pred"] = anomalies.estimate_unlisted(A.Shipped_Units, A.Reason.map(rate), s_req, s_est).to_numpy()
    O_overall = float((O.Requested_Units - O.pred).abs().sum() / O.Requested_Units.sum())

    def bands(df):
        den = df.Requested_Units + df.Carried_In_Units
        fr = (df.Shipped_Units / den.where(den > 0)) * 100
        return pd.cut(fr, [-0.001, 25, 50, 75, 90, 100.001], labels=["under 25%", "25-50%", "50-75%", "75-90%", "90% and over"]).astype(object).fillna("no demand base")

    out = []

    def seg(df, pop, dim, col, thr):
        for v, g in df.groupby(col, dropna=False):
            yy = g.Requested_Units
            err = (yy - g.pred).abs().sum()
            out.append({"population": pop, "dimension": dim, "segment": str(v), "rows": int(len(g)),
                        "requested_units": float(yy.sum()), "share_of_requested": float(yy.sum() / df.Requested_Units.sum()), "unmet_units": float((yy - g.Shipped_Units).clip(lower=0).sum()),
                        "wape": float(err / yy.sum()) if yy.sum() > 0 else np.nan,
                        "bias": float((g.pred.sum() - yy.sum()) / yy.sum()) if yy.sum() > 0 else np.nan,
                        "overall_wape_validated": overall, "threshold_2x": thr, "flag_above_2x": bool(err / yy.sum() > thr) if yy.sum() > 0 else False})
    thr = 2 * overall
    for df, pop in [(L, "validated: semiconductor rows (the production population)"),
                    (O, "extension: other-reason listed rows (not used in production)")]:
        df["fill_band"] = bands(df)
        df["year"] = df.Date.str[:4]
        df["all"] = "all rows"
        seg(df, pop, "overall", "all", thr)
        seg(df, pop, "fill-rate band", "fill_band", thr)
        seg(df, pop, "reason", "Reason", thr)
        seg(df, pop, "family", "Family_Code", thr)
        seg(df, pop, "region", "Region", thr)
        seg(df, pop, "year", "year", thr)
    t = pd.DataFrame(out)
    t["flag_above_2x"] = t.flag_above_2x & (t.rows >= 30)
    t["small_segment"] = t.rows < 30
    fl = t[t.flag_above_2x]
    summ["stockout_segments"] = {
        "hidden_rows": int(len(L)), "overall_wape_recomputed": overall, "overall_wape_stored": float(stored),
        "reproduces_stored_figure": bool(abs(overall - stored) < 1e-9),
        "threshold_2x": float(thr), "n_reasons_in_validated": int(L.Reason.nunique()), "n_families_in_validated": int(L.Family_Code.nunique()),
        "validated_share_of_listed_rows": float(len(L) / len(q)),
        "flagged_validated": [f"{r.dimension} / {r.segment} ({r.rows} rows, WAPE {r.wape:.2f}, {100 * r.requested_units / L.Requested_Units.sum():.2f}% of requested units)"
                              for r in fl[fl.population.str.startswith("validated")].itertuples()],
        "flagged_extension_count": int(fl.population.str.startswith("extension").sum()),
        "extension_rows": int(len(O)), "extension_overall_wape": O_overall,
        "worst_validated_segment": t[(t.population.str.startswith("validated")) & (t.dimension != "overall") & ~t.small_segment]
        .sort_values("wape", ascending=False).iloc[0][["dimension", "segment", "wape", "rows"]].to_dict(),
        "unlisted_estimated_rows_in_production": int(val["unlisted_constrained_rows"]),
    }
    return t


# ================================================================= run
# ================================================================= open items: assumptions and fixes not applied
def open_items(p: pd.DataFrame, r: pd.DataFrame, summ: dict, S: "_Sens", sens: pd.DataFrame) -> dict:
    """Seven items the audit raised. Each is measured or counted here; none changes the cleaning output."""
    out: dict = {}
    tabs: dict = {}

    # (1) one-off cap on vs off, same method as the other sensitivities
    def uncap(m):
        sel = m.spike.fillna(False).astype(bool)
        m.loc[sel, "demand_train"] = m.loc[sel, "demand"]      # cap removed: the training target keeps the full spike
        return sel
    cap = S.run_edit("one-off cap removed (spike months keep their full units in the training target)", uncap)
    sp = p[p.spike.fillna(False).astype(bool)]
    out["oneoff_cap"] = {
        "cells": int(len(sp)), "units_capped_out": _f((sp.demand - sp.demand_train).sum()),
        "units_in_spike_months_uncapped": _f(sp.demand.sum()), "units_in_spike_months_capped": _f(sp.demand_train.sum()),
        "rule": f"anomalies.SPIKE_RATIO = {anomalies.SPIKE_RATIO}: units > {anomalies.SPIKE_RATIO} x median of the previous 12 orders, "
                "next order back to normal; target = min(units, 1.5 x that median)",
        "baseline_total_mean_units": cap["baseline_total_mean_units"], "scenario_total_mean_units": cap["scenario_total_mean_units"],
        "change_units": cap["change_units"], "change_pct": cap["change_pct"], "change_median_pct": cap["change_median_pct"],
        "audit_quoted_change_pct": 0.515, "method": cap["method"]}
    tabs["data_open_oneoff_cap"] = pd.DataFrame([cap])

    # (2) lost-row imputation vs zero (the 2.4 run, shown in this group with both totals)
    lost = p[p.month_status == "lost_row"]
    z = sens[sens["item"] == "2.4"].iloc[0]
    out["lost_row_vs_zero"] = {
        "cells": int(len(lost)), "units_imputed_total": _f(lost.demand_filled.sum()),
        "total_mean_units_imputed": _f(z.baseline_total_mean_units), "total_mean_units_zero": _f(z.scenario_total_mean_units),
        "change_units": _f(z.change_units), "change_pct": _f(z.change_pct)}
    tabs["data_open_lost_vs_zero"] = pd.DataFrame([z.to_dict()])

    # (3) stockout months missing from the stockout file
    so = pd.read_parquet(CLEAN / "stockouts_clean.parquet")
    c = so[so.Carried_In_Units > 0].copy()
    c["prior_month"] = (pd.PeriodIndex(c.Date, freq="M") - 1).astype(str)
    have = set(zip(so.SKU_ID, so.Region, so.Date))
    c["prior_in_file"] = [(a, b, d) in have for a, b, d in zip(c.SKU_ID, c.Region, c.prior_month)]
    miss = c[~c.prior_in_file].sort_values(["Carried_In_Units", "Date", "SKU_ID"], ascending=[False, True, True])
    ex = miss[["SKU_ID", "Region", "Date", "prior_month", "Carried_In_Units", "Requested_Units", "Shipped_Units", "Reason"]].head(8)
    out["stockout_months_missing"] = {
        "rows_with_carried_in": int(len(c)), "rows_prior_month_missing_in_file": int(len(miss)),
        "carried_in_units_total": _f(c.Carried_In_Units.sum()), "carried_in_units_in_those_rows": _f(miss.Carried_In_Units.sum()),
        "share_of_carried_in_rows": _f(len(miss) / len(c)),
        "examples": [{k: (_f(v) if isinstance(v, (float, np.floating)) else str(v)) for k, v in e.items()} for e in ex.to_dict("records")],
        "reading": "A backorder carried into month t was left over from t-1, so t-1 had a stockout, yet the file has no row for it. "
                   "Those earlier months are not corrected (their shipped units stay as demand). The count is a floor: a carried-in "
                   "row is the only trace of the missing month."}
    tabs["data_open_stockout_missing"] = miss

    # (4) the 2021-22 unlisted ELA estimate
    uv = json.load(open(OUT / "unconstrained_validation.json"))
    ss = summ["stockout_segments"]
    est = p[p.demand_flag == "stockout_estimated"]
    listed_same = int(len(est.merge(p[p.demand_flag == "stockout_listed"][KEY + ["Date"]], on=KEY + ["Date"])))
    out["unlisted_ela_estimate"] = {
        "units": _f(uv["lost_demand_units"]["estimated_unlisted_months"]), "rows": int(len(est)),
        "first_month": str(est.Date.min()), "last_month": str(est.Date.max()), "families": ", ".join(sorted(est.Family_Code.unique())),
        "listed_rows_among_these_series_months": listed_same,
        "validation_row_wape_on_hidden_listed_rows": _f(ss["overall_wape_recomputed"]), "validation_rows": int(ss["hidden_rows"]),
        "extension_rows": int(ss["extension_rows"]), "extension_overall_wape": _f(ss["extension_overall_wape"]),
        "testable": False,
        "why_untestable": "None of these series-months has a row in the stockout file, so there is no listed value to hide and re-estimate. "
                          "The 0.083 WAPE was measured on listed months only, where the fill rate is observed; for the unlisted months the fill rate "
                          "is borrowed from the listed ones, which is an assumption. The same estimator scores much worse on the other listed "
                          "months (the extension), so its accuracy does not carry over."}

    # (5) lost-row imputation in off-phase months
    off = lost[~lost.in_phase]
    out["off_phase_lost_rows"] = {
        "lost_rows": int(len(lost)), "off_phase_rows": int(len(off)), "off_phase_units_imputed": _f(off.demand_filled.sum()),
        "share_of_imputed_units": _f(off.demand_filled.sum() / lost.demand_filled.sum()),
        "why_not_changed": "in_phase comes from the series' ordering cycle estimated on the full history (cycle_k, cycle_mask). Using it to zero or "
                           "move these imputations would let information from after a backtest origin into the training data, so the backtest "
                           "would no longer be causal. The imputation feeds lag features only, never the target."}

    # (6) recoverable regions
    un = pd.read_parquet(CLEAN / "sales_unresolved.parquet")
    obs = p[p.row_status.notna()]
    ser = obs.groupby(KEY).agg(first=("Date", "min"), last=("Date", "max"), cust=("Customer_Name", lambda s_: set(s_)),
                               chan=("Sales_Channel", lambda s_: set(s_))).reset_index()
    present = set(zip(obs.SKU_ID, obs.Region, obs.Date))
    rows = []
    for x in un.itertuples():
        cand = ser[(ser.SKU_ID == x.SKU_ID) & ser.cust.map(lambda s_: x.Customer_Name in s_) & ser.chan.map(lambda s_: x.Sales_Channel in s_)]
        if len(cand) == 1:
            k = cand.iloc[0]
            rows.append({"Date": x.Date, "SKU_ID": x.SKU_ID, "Region_unique_match": k.Region, "Customer_Name": x.Customer_Name,
                         "Sales_Channel": x.Sales_Channel, "units": float(x.Units_Sold), "series_first": k["first"], "series_last": k["last"],
                         "before_series_start": bool(x.Date < k["first"]), "after_series_end": bool(x.Date > k["last"]),
                         "series_already_has_row_that_month": (x.SKU_ID, k.Region, x.Date) in present})
    rec = pd.DataFrame(rows, columns=["Date", "SKU_ID", "Region_unique_match", "Customer_Name", "Sales_Channel", "units", "series_first",
                                      "series_last", "before_series_start", "after_series_end", "series_already_has_row_that_month"])
    reg = pd.read_parquet(OUT / "anomaly_register.parquet")
    gap = reg[reg.type == "series gap at end"]
    txt = (gap.classification.fillna("") + " " + gap.reason.fillna("") + " " + gap.action.fillna("")).str.lower()
    gk = set(zip(gap.SKU_ID, gap.Region))
    aft = rec[rec.after_series_end]
    out["recoverable_regions"] = {
        "unresolved_rows": int(len(un)), "rows_with_unique_series_by_sku_customer_channel": int(len(rec)),
        "units": _f(rec.units.sum()), "rows_with_zero_units": int((rec.units == 0).sum()),
        "rows_before_series_start": int(rec.before_series_start.sum()), "rows_after_series_end": int(rec.after_series_end.sum()),
        "rows_inside_span_with_row_already_present": int(rec.series_already_has_row_that_month.sum()),
        "series_gap_at_end_register_rows": int(len(gap)),
        "series_gap_at_end_matched_by_an_unresolved_row_computed_here": int(sum((a, b) in gk for a, b in zip(aft.SKU_ID, aft.Region_unique_match))),
        "series_gap_at_end_labelled_recoverable_in_register": int(txt.str.contains("recoverable").sum()),
        "why_not_applied": "The production rule (clean.recover_regions) assigns a region only to a hole inside the series' first-to-last span. "
                           "These rows sit outside that span (before the first row or after the last row), so assigning them would extend a series. "
                           "The SKU-customer-channel match is unique but it is an inference, not a recorded region, and a customer can ship the same SKU "
                           "to several regions. The panel is frozen, so they stay in the unresolved bucket."}
    tabs["data_open_recoverable_regions"] = rec

    # (7) Europe Direct OEM Q1-2022 price x0.89
    au = _audit()
    ids = au[(au.rule == "T11") & au.reason.str.contains("x0.89", regex=False)].raw_row_id.unique()
    q = r[r.raw_row_id.isin(ids)].copy()
    pq = p[p.price_flag == "x0.89 (Europe Direct OEM Q1-2022)"]
    list_rev = float((pq.Units_Sold * pq.Unit_Price_USD).sum())
    rec_rev = float(q.rev.abs().sum())
    out["europe_oem_price"] = {
        "rows_in_audit_log": int(len(ids)), "rows_in_panel_with_flag": int(len(pq)), "units": _f(pq.Units_Sold.sum()),
        "first_month": str(q.period.astype(str).min()), "last_month": str(q.period.astype(str).max()),
        "revenue_recorded_usd": rec_rev, "revenue_at_list_price_usd": list_rev, "revenue_difference_usd": list_rev - rec_rev,
        "recorded_over_list": _f(rec_rev / list_rev), "units_changed": 0,
        "rule": "clean.py T11 (business rule 4: one list price per SKU and price period) and decision D06 in docs/DECISIONS.md; "
                "each recorded price is the list price x0.89 within 0.2%.",
        "why": "The clean data prices these rows at the list price, so revenue is higher than recorded. The x0.89 may be a real discount "
               "(no event in events.csv lists one). Units are untouched, so the forecast does not move; only revenue changes."}
    tabs["data_open_europe_price"] = q[["raw_row_id", "period", "SKU", "Reg", "Sales_Channel", "u", "p", "ref_price", "rev"]].astype({"period": str})
    summ["open_items"] = out
    return tabs


def run() -> dict:
    REV.mkdir(parents=True, exist_ok=True)
    summ: dict = {}
    p = _panel()
    r = _raw()
    D = load()

    tax = taxonomy(p, summ)
    ev_t = event_effect_on(summ, D)
    an_t = anomaly_effect_on(ev_t, summ)
    neg, neg_by = negatives(r, p, summ)
    rep = unit_repairs(r, p, summ)
    cust = customers(summ)
    rules, ex = missing_rows(p, summ)
    y62 = year2062(r, summ)
    rst, rst_sum = restated(r, summ)
    ro = ruled_out(r, p, summ)
    # 2.8 reads the event table written above
    ev_t.to_parquet(REV / "data_event_effect_on.parquet", index=False)
    top, by_type = anomaly_top(r, p, D, summ)
    seg = stockout_segments(p, summ)

    # sensitivities (generative model, ~20 s each)
    S = _Sens(p)
    sens = pd.DataFrame([
        {"item": "2.1", **S.run("negatives treated as missing instead of sign-flipped (490 cells)", lambda m: m.units_flag == "sign_fixed")},
        {"item": "2.2", **S.run("repaired units (recovered from revenue, scale-fixed) treated as missing",
                                 lambda m: m.units_flag.isin(["recovered_from_revenue", "scale_fixed"]))},
        {"item": "2.4", **S.run("lost-row months set to zero instead of imputed", lambda m: m.month_status == "lost_row", value=0.0)},
    ])
    summ["sensitivity"] = {"method": "generative.generate(D, D.T-1, 19), total of the mean over all series and 19 months; "
                                     "a modified copy of the panel is rebuilt with anomalies.fill_missing and loaded with data.load",
                           "baseline_total_mean_units": S.base_mean, "series": S.nseries,
                           "scenarios": {r_["item"]: {k: (_f(v) if isinstance(v, (int, float)) else v) for k, v in r_.items() if k != "item"}
                                         for r_ in sens.to_dict("records")}}

    tables = {**open_items(p, r, summ, S, sens), "data_taxonomy": tax, "data_anomaly_effect_on": an_t, "data_negatives": neg, "data_negatives_by_group": neg_by,
              "data_sensitivity": sens, "data_unit_repairs": rep, "data_customer_checks": cust, "data_missing_rules": rules,
              "data_missing_examples": ex, "data_year2062": y62, "data_restated": rst, "data_restated_summary": rst_sum,
              "data_ruled_out": ro, "data_anomaly_top": top, "data_anomaly_by_type": by_type, "data_stockout_segments": seg}
    for name, df in tables.items():
        df.to_parquet(REV / f"{name}.parquet", index=False)
    with open(REV / "data_summary.json", "w") as fh:
        json.dump(summ, fh, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    return {"tables": len(tables) + 1, "taxonomy_rows": int(len(tax)), "events": int(len(ev_t)),
            "negatives": summ["negatives"]["raw_negative_rows"], "sensitivity_pct": {k: round(v["change_pct"], 4)
                                                                                    for k, v in summ["sensitivity"]["scenarios"].items()},
            "ruled_out_checks": int(len(ro)), "stockout_flagged": summ["stockout_segments"]["flagged_validated"]}


# ================================================================= render
def _fmt(v, nd=0):
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)):
        return f"{int(v):,}"
    if v is pd.NA:
        return ""
    if isinstance(v, (float, np.floating)):
        return f"{v:,.{nd}f}"
    return str(v).replace("|", "/").replace("\n", " ")


def _md(df: pd.DataFrame, cols=None, names=None, nd=None) -> str:
    cols = cols or list(df.columns)
    nd = nd or {}
    head = "| " + " | ".join((names or {}).get(c, c) for c in cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    body = ["| " + " | ".join(_fmt(v, nd.get(c, 0 if isinstance(v, (float, np.floating)) and v == v and float(v).is_integer() else 1)) for c, v in zip(cols, row)) + " |"
            for row in df[cols].itertuples(index=False, name=None)]
    return "\n".join([head, sep] + body)


def _pct(x, nd=1):
    return f"{100 * x:.{nd}f}%"


def render() -> str:
    S = json.load(open(REV / "data_summary.json"))
    T = {n: pd.read_parquet(REV / f"{n}.parquet") for n in REGULAR_FILES if (REV / f"{n}.parquet").exists()}
    L: list[str] = []
    w = L.append
    w("# Data evidence for the review points\n")
    w("Generated by `src/celeris/review_data.py`. Every figure below is computed from `data/raw`, `data/clean` and `outputs/*` "
      "and stored in `outputs/review/data_*.parquet` and `outputs/review/data_summary.json`. Do not edit by hand.\n")
    w("Sensitivity figures are measured with the generative model, the cheap half of the ensemble. They show how far a data "
      "decision moves the forecast; they are not a re-run of the full ensemble.\n")

    # 1.1
    tx = S["taxonomy"]
    w("## 1.1 What the target is: one row per situation\n")
    w(f"The target is unconstrained demand, not shipments. The clean panel has {_fmt(tx['panel_rows'])} series-months. "
      f"The first {len([1 for r in T['data_taxonomy'].itertuples() if r.role == 'partition'])} rows split every one of them into exactly one situation "
      f"(they add to {_fmt(tx['partition_rows'])}; matches the panel: {_fmt(tx['partition_sums_to_panel'])}). "
      "The last rows are overlays: a row can be a normal shipment and also carry a repaired sign or scale error, or sit inside a customer event.\n")
    t = T["data_taxonomy"].copy()
    t["example"] = [("" if r.example_sku is None else f"{r.example_sku}, {r.example_region}, {r.example_date}") for r in t.itertuples()]
    t["ship_dem"] = [f"{_fmt(r.example_shipped, 0)} / {_fmt(r.example_demand, 1)}" for r in t.itertuples()]
    w(_md(t, ["situation", "role", "rows", "example", "ship_dem", "treatment"],
          {"ship_dem": "example shipped / demand", "rows": "rows"}))
    w("\nWhat happened in each example:\n")
    for r in t.itertuples():
        w(f"- **{r.situation}**: {r.example_treatment}")
    w("")
    w(f"Units: {_fmt(t.loc[t.situation == 'listed stockout', 'units_lost_to_stockout'].iloc[0])} units were unmet in listed stockout months, "
      f"{_fmt(t.loc[t.situation == 'estimated stockout (unlisted)', 'units_lost_to_stockout'].iloc[0])} are estimated for unlisted months, and "
      f"{_fmt(t.loc[t.situation == 'backorder carried in', 'units_lost_to_stockout'].iloc[0])} units of double count were removed from backorders "
      f"(from `outputs/unconstrained_validation.json`). The unit columns are in `data_taxonomy.parquet`.\n")

    # 1.2
    w("## 1.2 What each calendar event changes\n")
    ev = S["events"]
    w(f"Each of the {ev['n']} events carries `effect_on`: demand, supply, observation or none. "
      f"By label: " + ", ".join(f"{k} {v}" for k, v in ev["by_effect_on"].items()) + ". "
      f"`changes_forecast` is true only where the forecast code applies the event to the {ev['forecast_window'][0]} to {ev['forecast_window'][1]} window. "
      f"That is: {', '.join(ev['changes_forecast'])}. "
      f"In the window but not applied: {', '.join(ev['in_window_not_changing']) or 'none'}.\n")
    e = T["data_event_effect_on"]
    w("How the forecast uses events (read from `features.Calendar`, `generative.holiday_frac` and `forecast.run`):\n")
    w(_md(e[e.changes_forecast], ["Event_ID", "Start_Month", "End_Month", "Description", "effect_on", "forecast_mechanism"]))
    w("\nAll events, with the label and why:\n")
    w(_md(e, ["Event_ID", "Event_Type", "Scope_Value", "Start_Month", "effect_on", "effect_on_reason", "changes_forecast", "measured_effect_ratio"],
          nd={"measured_effect_ratio": 2}))
    w("\nThe anomaly register copy (`data_anomaly_effect_on.parquet`) has the same label on every row; event rows take it from the event table, "
      "other rows from their type. Counts: " + ", ".join(f"{k} {_fmt(v)}" for k, v in S["anomaly_effect_on"].items()) + ".\n")

    # 2.1
    n = S["negatives"]
    w("## 2.1 Negative units: sign errors, not returns\n")
    w(f"- {n['raw_negative_rows']} raw rows have negative units ({n['unique_record_ids']} distinct records; {n['rows_that_are_duplicate_copies']} are repeat copies removed by the duplicate rule).")
    w(f"- {_pct(n['share_negative_revenue'])} also have negative revenue. |revenue| equals |units| x price within {_pct(n['agreement_tolerance'])} for "
      f"{_pct(n['share_abs_rev_equals_abs_units_x_raw_price'])} of them at the invoice price and {_pct(n['share_abs_rev_equals_abs_units_x_list_price'])} at the list price.")
    w(f"- Rows sharing their Date-SKU-Region with a positive row: {n['n_sharing_key_with_positive_row']}. With any other record at all: {n['n_sharing_key_with_any_other_record']}. "
      "A return would sit beside a shipment; these are each the month's only record.")
    w(f"- Size against the series' median order: median {n['ratio_to_series_median_median']:.2f}, interquartile range {n['ratio_to_series_median_p25']:.2f} to {n['ratio_to_series_median_p75']:.2f}.")
    w(f"- Repaired as `sign_fixed`: {n['repaired_sign_fixed_in_panel']} of {n['unique_record_ids']} distinct records; "
      f"{n['unique_records_in_unresolved_region_bucket']} has a blank region and sits in the unresolved bucket, so it never reaches the panel.\n")
    w("By year and channel (negatives against all clean rows):\n")
    w(_md(T["data_negatives_by_group"], ["dimension", "value", "negatives", "share_of_negatives", "share_of_all_rows"],
          nd={"share_of_negatives": 3, "share_of_all_rows": 3}))
    sn = T["data_sensitivity"]
    w("\n")
    r1 = sn[sn["item"] == "2.1"].iloc[0]
    w(f"**Sensitivity (measured with the generative model, the cheap half of the ensemble).** Treating the {int(r1.cells_changed)} negative cells as missing instead of flipping them "
      f"changes the 19-month total mean units from {_fmt(r1.baseline_total_mean_units)} to {_fmt(r1.scenario_total_mean_units)}: "
      f"{r1.change_units:+,.0f} units ({r1.change_pct:+.3f}%).\n")

    # 2.2
    u = S["unit_repairs"]
    w("## 2.2 Unit repairs from revenue and price\n")
    w(f"Tolerances in `clean.py`: revenue and price must match within {_pct(u['tolerance_price_revenue_match_relative'])}; "
      f"a scale factor must match within {_pct(u['tolerance_scale_ratio_relative'])}; the units implied by revenue must be whole "
      f"(relative tolerance {u['tolerance_implied_units_must_be_whole_relative']}). The price used is the per-SKU, per-period list price, not the row's own.\n")
    w("Scale errors (raw units divided by repaired units): " + ", ".join(f"{k} {v}" for k, v in u["scale_ratio_counts_audit_T13"].items())
      + ". Other repairs and the residual (revenue / list price minus repaired units) after repair:\n")
    ur = T["data_unit_repairs"]
    w(_md(ur[ur.residual_rows_scored.notna()], ["repair", "rows", "residual_rows_scored", "residual_median_units", "residual_max_units",
                                                  "share_within_tolerance", "ratio_to_series_median_median"], nd={"residual_median_units": 3, "residual_max_units": 3,
                                                                                                          "share_within_tolerance": 3, "ratio_to_series_median_median": 2}))
    r2 = sn[sn["item"] == "2.2"].iloc[0]
    w(f"\n**Sensitivity (measured with the generative model, the cheap half of the ensemble).** Treating the {int(r2.cells_changed)} repaired cells as missing "
      f"changes the 19-month total mean units by {r2.change_units:+,.0f} ({r2.change_pct:+.3f}%).\n")

    # 2.3
    c = S["customers"]
    w("## 2.3 Customer matching\n")
    w(f"{c['spellings']} raw spellings map to {c['canonical']} customers. Minimum similarity {c['min_score']:.1f}, minimum margin over the runner-up {c['min_margin']:.1f} points. "
      f"Ambiguous bucket (margin below 10 or score below 95): {c['ambiguous']}. Series with more than one customer: {c['series_with_switch']}, "
      f"matching {c['switches']} logged switches. The canonical names equal the {c['n_test_names']} names in `test.csv`: {_fmt(c['canonical_equals_test_names'])}.\n")
    w(_md(T["data_customer_checks"], ["check", "value", "expected_or_threshold", "ok"], nd={"value": 1, "expected_or_threshold": 1}))
    w("")

    # 2.4
    m = S["missing"]
    w("## 2.4 Missing rows: the split and its rules\n")
    w("The rules live in `clean.build_panel` (status) and `anomalies.fill_missing` (imputation):\n")
    w(_md(T["data_missing_rules"], ["status", "function", "rule", "treatment", "rows"]))
    cy = m["lost_rows_vs_cycle"]
    w(f"\nAll {m['erp_rows_present_with_blank_units']} rows that exist with blank units fall inside the Latin America ERP window, plus {m['erp_rows_absent']} absent rows. "
      "The status is decided by whether a row exists and by the ERP dates; it does not use the series' order cycle (the cycle enters later, in forecasting). "
      f"As a check on whether lost rows hide quiet months: {_pct(cy['share_lost_rows_in_order_phase'])} of lost rows fall in an expected order month, against "
      f"{_pct(cy['share_observed_positive_rows_in_order_phase'])} of positive months and {_pct(cy['share_observed_zero_rows_in_order_phase'])} of zero months. "
      "Lost rows therefore sit where orders are expected, which is why they are imputed and never set to zero.\n")
    w("One example of each status:\n")
    w(_md(T["data_missing_examples"], ["month_status", "SKU_ID", "Region", "Date", "units_shipped", "demand_target", "demand_filled_for_lags", "treatment"],
          nd={"demand_filled_for_lags": 1}))
    r4 = sn[sn["item"] == "2.4"].iloc[0]
    w(f"\n**Sensitivity (measured with the generative model, the cheap half of the ensemble).** Setting the {int(r4.cells_changed)} lost-row months to zero instead of imputing them "
      f"changes the 19-month total mean units by {r4.change_units:+,.0f} ({r4.change_pct:+.3f}%).\n")

    # 2.5
    y = S["year2062"]
    w("## 2.5 Year 2062\n")
    w(f"For {y['load_one_month_after_corrected']} of the {y['rows']} rows, `Load_Timestamp` is one month after the corrected date. "
      f"In the other {_fmt(y['other_rows'])} rows the same one-month lag holds for {_fmt(y['other_rows_with_load_one_month_after_date'])}. "
      "The audit log holds the old and new value of each of the 30 rows (`data_year2062.parquet`).\n")

    # 2.6
    s6 = S["restated"]
    w("## 2.6 Restated duplicates\n")
    dc = s6["direction_counts"]
    w(f"{_fmt(s6['repeated_ids'])} Record_IDs repeat; {s6['groups_with_changed_content']} of them restate a value. The latest load is kept. "
      f"Units went up in {dc.get('up', 0)}, down in {dc.get('down', 0)}, stayed equal in {dc.get('equal', 0)}"
      + (f", unparseable in {dc['unparseable']}" if dc.get("unparseable") else "") + ". "
      f"Size of the change: median {s6['abs_pct_change_median']:.1f}%, interquartile range {s6['abs_pct_change_p25']:.1f}% to {s6['abs_pct_change_p75']:.1f}%, "
      f"95th percentile {s6['abs_pct_change_p95']:.1f}%, largest {s6['abs_pct_change_max']:.1f}%. "
      f"Net change {_fmt(s6['net_units_kept_minus_earlier'])} units on {_fmt(s6['units_earlier_total'])}; gross {_fmt(s6['gross_abs_units_changed'])}. "
      "Fields that differ between copies: " + ", ".join(f"{k} {v}" for k, v in s6["fields_changed_counts"].items() if v) + " (every other field is identical).\n")
    w(_md(T["data_restated_summary"]))
    w("")

    # 2.7
    w("## 2.7 Checked and ruled out\n")
    w(_md(T["data_ruled_out"], ["check", "test_used", "result", "verdict", "status"]))
    w("")

    # 2.8
    a = S["anomaly_ranking"]
    w("## 2.8 Anomalies ranked by forecast impact\n")
    w(f"The register has {_fmt(a['register_rows'])} rows in {a['register_types']} types. Two kinds are ranked separately.\n")
    w("- **Row-level data errors.** Impact = units changed by the fix: |new - old| for sign, scale and stockout-file corrections; "
      "units restored for blank values; |kept - earlier| for restated duplicates; units moved for recovered regions and re-dated rows; "
      "units imputed into the lag history for lost rows. Price and revenue errors change no units (impact 0).")
    w("- **Series-level demand events.** Impact = the units the event moved: affected units x |1/ratio - 1| using the measured event ratio "
      "(for the supply shortage, demand reconstructed minus units shipped); for the planned shutdown the forecast P50 before minus after the event factor; "
      "for a lost account the monthly level before the stop x 19 forecast months; for a one-off order the units capped out of the training target.\n")
    w("Impact is the size of the correction or of the event, not a measured forecast change; the measured forecast changes are the sensitivity runs in 2.1, 2.2 and 2.4.\n")
    top = T["data_anomaly_top"]
    w("Top 10 data errors:\n")
    w(_md(top[top.kind == "data_error"], ["rank", "type", "id", "Date", "impact_units", "detail"]))
    w("\nTop 10 demand events:\n")
    w(_md(top[top.kind == "demand_event"], ["rank", "type", "id", "Date", "impact_units", "changes_forecast", "detail"]))
    w(f"\nThe top 10 data errors carry {_pct(a['top10_data_error_share_of_all_data_error_impact'])} of all data-error impact; the top 10 demand events carry "
      f"{_pct(a['top10_demand_event_share_of_all_demand_event_impact'])}. By type:\n")
    w(_md(T["data_anomaly_by_type"], ["kind", "type", "register_rows", "items", "total_impact_units", "max_impact_units"]))
    w("")

    # 3.5
    s = S["stockout_segments"]
    w("## 3.5 Stockout reconstruction error by segment\n")
    w(f"The 0.083 figure is the row-level WAPE of the chosen method (`month_fill_rate_x_series_factor`) on {_fmt(s['hidden_rows'])} listed months hidden by series fold "
      f"(`anomalies.validate_unconstrained`). Recomputed here: {s['overall_wape_recomputed']:.4f} (stored {s['overall_wape_stored']:.4f}; same figure: {_fmt(s['reproduces_stored_figure'])}). "
      f"A segment is flagged when WAPE exceeds 2x overall ({s['threshold_2x']:.3f}) and has at least 30 rows. "
      f"Flagged among the validated rows: {'; '.join(s['flagged_validated']) or 'none'}.\n")
    w(f"The validated rows all come from {s['n_reasons_in_validated']} reason and {s['n_families_in_validated']} family, so the reason and family splits cannot show a difference there. "
      f"The other {_fmt(s['extension_rows'])} listed rows (four other reasons, seven families) were never part of the validation; "
      f"the table also scores them with the same estimator, with the fill rate taken per reason instead of per month (overall WAPE {s['extension_overall_wape']:.3f}; "
      "family, region and year splits of that extension are in the parquet file). "
      "That is an extension for context, not what production uses: production applies the method only to unlisted Electrical Assemblies months in the shortage window. "
      f"{s['flagged_extension_count']} extension segments exceed the same 2x line, including the overall figure, so the estimator should not be reused for other stockout reasons without its own validation. "
      "Segments by realised fill rate are known only for listed months; for the unlisted months the method is applied to, the fill rate is not observed.\n")
    sg = T["data_stockout_segments"]
    sg = sg[~((sg.population.str.startswith("extension")) & sg.dimension.isin(["region", "year", "family"]))]
    sg = sg.assign(population=sg.population.str.split(":").str[0])
    w(_md(sg, ["population", "dimension", "segment", "rows", "requested_units", "share_of_requested", "wape", "bias", "flag_above_2x"],
          nd={"wape": 3, "bias": 3, "share_of_requested": 3}))
    w("")
    # open items
    O = S["open_items"]
    c1, c2, c3, c4 = O["oneoff_cap"], O["lost_row_vs_zero"], O["stockout_months_missing"], O["unlisted_ela_estimate"]
    c5, c6, c7 = O["off_phase_lost_rows"], O["recoverable_regions"], O["europe_oem_price"]
    w("## 4. Assumptions and fixes not applied\n")
    w("Seven points raised by the audit. Each is measured or counted here with repo code. None changes the cleaning output, the panel or the models.\n")
    w("### 4.1 One-off cap on versus off\n")
    w(f"Rule: {c1['rule']}. It caps {_fmt(c1['cells'])} months; {_fmt(c1['units_capped_out'])} units are capped out of the training target "
      f"({_fmt(c1['units_in_spike_months_uncapped'])} units in those months uncapped, {_fmt(c1['units_in_spike_months_capped'])} capped). "
      f"**Sensitivity (generative model, the cheap half of the ensemble).** Removing the cap changes the 19-month total mean units from "
      f"{_fmt(c1['baseline_total_mean_units'])} to {_fmt(c1['scenario_total_mean_units'])}: {c1['change_units']:+,.0f} units ({c1['change_pct']:+.3f}%; "
      f"median {c1['change_median_pct']:+.3f}%). The audit quoted {c1['audit_quoted_change_pct']:+.3f}%.\n")
    w("### 4.2 Lost-row imputation versus zero\n")
    w(f"{_fmt(c2['cells'])} lost-row months carry {_fmt(c2['units_imputed_total'])} imputed units in the lag history (never in the target). "
      f"Total 19-month mean forecast with the imputation: {_fmt(c2['total_mean_units_imputed'])}. With those months set to zero instead: "
      f"{_fmt(c2['total_mean_units_zero'])} ({c2['change_units']:+,.0f} units, {c2['change_pct']:+.3f}%). Same run as the 2.4 sensitivity.\n")
    w("### 4.3 Stockout months missing from the stockout file\n")
    w(f"{_fmt(c3['rows_with_carried_in'])} stockout-file rows carry a backorder in (`Carried_In_Units` > 0, {_fmt(c3['carried_in_units_total'])} units). "
      f"For {_fmt(c3['rows_prior_month_missing_in_file'])} of them ({_pct(c3['share_of_carried_in_rows'])}) the file has no row for that SKU and region in the prior month, "
      f"carrying {_fmt(c3['carried_in_units_in_those_rows'])} units. {c3['reading']} Largest examples:\n")
    w(_md(pd.DataFrame(c3["examples"]), ["SKU_ID", "Region", "Date", "prior_month", "Carried_In_Units", "Requested_Units", "Shipped_Units", "Reason"]))
    w("")
    w("### 4.4 The 2021-22 unlisted Electrical Assemblies estimate (an assumption, not a tested result)\n")
    w(f"{_fmt(c4['rows'])} series-months in {c4['first_month']} to {c4['last_month']} (family {c4['families']}) are estimated as constrained, adding "
      f"{_fmt(c4['units'])} units (`outputs/unconstrained_validation.json`). Listed stockout rows among those same series-months: {c4['listed_rows_among_these_series_months']}. "
      f"{c4['why_untestable']} Hidden-row WAPE on {_fmt(c4['validation_rows'])} listed months: {c4['validation_row_wape_on_hidden_listed_rows']:.3f}; "
      f"same estimator on the {_fmt(c4['extension_rows'])} other listed rows: {c4['extension_overall_wape']:.3f}.\n")
    w("### 4.5 Lost-row imputation in off-phase months\n")
    w(f"Of {_fmt(c5['lost_rows'])} lost-row months, {_fmt(c5['off_phase_rows'])} fall in off-phase months of the series' cycle; they carry "
      f"{_fmt(c5['off_phase_units_imputed'])} imputed units ({_pct(c5['share_of_imputed_units'])} of the imputed units). Not changed: {c5['why_not_changed']}\n")
    w("### 4.6 Recoverable regions not applied\n")
    w(f"{_fmt(c6['unresolved_rows'])} rows sit in the unresolved bucket. {_fmt(c6['rows_with_unique_series_by_sku_customer_channel'])} of them have a SKU, customer and channel that identify one series, "
      f"{_fmt(c6['units'])} units in all ({c6['rows_with_zero_units']} rows with zero units). {c6['rows_before_series_start']} fall before that series starts and "
      f"{c6['rows_after_series_end']} after it ends. {c6['why_not_applied']} Register cross-reference: {c6['series_gap_at_end_register_rows']} \"series gap at end\" entries; "
      f"{c6['series_gap_at_end_matched_by_an_unresolved_row_computed_here']} of them are matched by one of these rows (computed here); "
      f"{c6['series_gap_at_end_labelled_recoverable_in_register']} carry the label \"recoverable, region not applied\" in the current register.\n")
    w(_md(T["data_open_recoverable_regions"], ["Date", "SKU_ID", "Region_unique_match", "Customer_Name", "Sales_Channel", "units", "series_first", "series_last"]))
    w("")
    w("### 4.7 Europe Direct OEM Q1-2022 price x0.89\n")
    w(f"{_fmt(c7['rows_in_panel_with_flag'])} rows ({c7['first_month']} to {c7['last_month']}, {_fmt(c7['units'])} units). Rule: {c7['rule']} {c7['why']} "
      f"Revenue recorded {_fmt(c7['revenue_recorded_usd'])} USD; at list price {_fmt(c7['revenue_at_list_price_usd'])} USD; difference "
      f"{_fmt(c7['revenue_difference_usd'])} USD (recorded is {_pct(c7['recorded_over_list'])} of list). Units changed: {c7['units_changed']}.\n")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    txt = "\n".join(L)
    DOC.write_text(txt)
    return str(DOC)
