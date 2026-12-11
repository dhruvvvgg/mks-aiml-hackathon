"""Builds every file under web/public/data/. Reads frozen files only (see core.Reader)."""
import io
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .core import Reader, clean, dumps, months, numlist, sha256_bytes, table

OUT = "outputs/"
DASH = "outputs/dashboard/"
REV = "outputs/review/"
PANEL = "data/clean/demand_panel.parquet"
FORECAST = OUT + "forecast_full.parquet"
SKU_MASTER = "data/clean/sku_master_clean.parquet"
SUMMARY = REV + "plan_summary.json"

HIST_MONTHS = months("2019-01", C.LAST_HISTORY)
FC_MONTHS = months(C.FIRST_FORECAST, "2028-05")
MONTHLY_FIELDS = ["demand", "shipped_units", "p10", "p50", "p90", "p50_ev_switch_off", "p50_ev_switch_on", "revenue_usd"]
GRAINS = {  # grain -> (file, key column or None)
    "total": ("total", None), "family": ("family", "Family_Code"), "region": ("region", "Region"),
    "channel": ("channel", "Sales_Channel"), "customer": ("customer", "Customer_Name"),
    "powertrain": ("powertrain", "Powertrain_Application"), "family_region": ("family_region", None),
}
STATUS_PRECEDENCE = ["lost account", "new launch", "EOL", "EOL run-down", "active"]
HIER_FIELDS = ["p10", "p50", "p90", "p50_raw", "revenue_p50_usd", "row_p10_sum", "row_p90_sum"]


class Emitter:
    def __init__(self, out: Path, R: Reader):
        self.out, self.R, self.entries = Path(out), R, []

    def raw(self, rel: str, data: bytes, rows: int, used):
        p = self.out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        self.entries.append({"path": rel, "rows": int(rows), "bytes": len(data), "sha256": sha256_bytes(data),
                             "sources": self.R.sources(used)})

    def json(self, rel: str, obj, rows: int, used):
        self.raw(rel, dumps(obj), rows, used)

    def csv(self, rel: str, df: pd.DataFrame, used):
        buf = io.StringIO()
        df.to_csv(buf, index=False, lineterminator="\n")
        self.raw(rel, buf.getvalue().encode("utf-8"), len(df), used)


def _pivot(df, key, fields, idx, idx_values):
    """key -> {field: [values aligned to idx_values]} ; duplicate (key, idx) rows are an error."""
    out = {}
    for k, g in df.groupby(key, sort=True):
        assert not g[idx].duplicated().any(), f"duplicate rows for {k}"
        g = g.set_index(idx).reindex(idx_values)
        out[str(k)] = {f: numlist(g[f]) for f in fields}
    return out


# ------------------------------------------------------------------------------------------------ monthly
def b_monthly(R, E):
    for grain, (fn, kc) in GRAINS.items():
        with R.track() as used:
            df = R.parquet(f"{DASH}monthly_{fn}.parquet")
            assert (df.grain == grain).all(), grain
            if grain == "total":
                df["key"] = "Total"
            elif grain == "family_region":
                df["key"] = df.Family_Code + "|" + df.Region
            else:
                df["key"] = df[kc]
            ms = sorted(df.Date.unique())
            assert ms == HIST_MONTHS + FC_MONTHS, grain
            # revenue: recorded revenue of the cleaned sales rows for history, forecast revenue (P50 x assumed price) after
            sa = R.parquet("data/clean/sales_clean.parquet")
            fc = R.parquet(OUT + "forecast_full.parquet")
            rev = []
            for src, col in ((sa, "Revenue_USD"), (fc, "revenue_p50_usd")):
                x = src.copy()
                x["key"] = "Total" if grain == "total" else (x.Family_Code + "|" + x.Region if grain == "family_region" else x[kc])
                rev.append(x.groupby(["key", "Date"], as_index=False)[col].sum().rename(columns={col: "revenue_usd"}))
            rev = pd.concat(rev, ignore_index=True)
            df = df.merge(rev, on=["key", "Date"], how="left")
            groups = _pivot(df, "key", MONTHLY_FIELDS, "Date", ms)
            E.json(f"monthly/{fn}.json", {
                "grain": grain, "key_column": kc or ("Family_Code|Region" if grain == "family_region" else None),
                "months": ms, "n_history": len(HIST_MONTHS), "fields": MONTHLY_FIELDS, "groups": groups,
                "note": "history months carry demand (reconstructed), shipped_units and revenue_usd (recorded revenue of the cleaned sales rows); forecast months carry p10/p50/p90, the EV switch variants and revenue_usd (P50 x assumed price); "
                        "p10/p90 are the file's own interval for that level (they do not add up across groups)"}, len(df), used)


def b_hierarchy(R, E):
    with R.track() as used:
        h = R.parquet(OUT + "forecast_hierarchy.parquet")
        levels = {}
        for lv, g in h.groupby("level", sort=True):
            levels[lv] = _pivot(g, "key", HIER_FIELDS, "Date", FC_MONTHS)
        E.json("hierarchy.json", {"months": FC_MONTHS, "fields": HIER_FIELDS, "levels": levels,
                                  "note": "p50 is the file's whole-unit figure (sum of the rounded row forecasts); p50_raw is the unrounded sum"}, len(h), used)


# ------------------------------------------------------------------------------------------------ accuracy
def b_accuracy(R, E):
    with R.track() as used:
        o = {
            "scorecard": table(R.parquet(OUT + "scorecard.parquet")),
            "backtest_accuracy": table(R.parquet(DASH + "backtest_accuracy.parquet")),
            "segments": table(R.parquet(REV + "val_segments.parquet")),
            "interval_width": table(R.parquet(REV + "val_interval_width.parquet")),
            "calibration_by_p50_size": table(R.parquet(REV + "val_calibration.parquet")),
            "series_vs_snaive": table(R.parquet(REV + "val_series_vs_snaive.parquet")),
            "scope": R.json(SUMMARY)["landing"]["backtest_reliability"],
        }
        E.json("accuracy.json", o, len(o["segments"]["rows"]), used)


# ------------------------------------------------------------------------------------------------ data health
# rows of the issues table that are table sizes or status counts, not problems found in a file
TOTAL_RULES = {"T00": "raw rows", "T17": "rows in clean sales table", "T18": "series-month status"}


def _health_by_file(issues: pd.DataFrame, audit_files: pd.Series) -> pd.DataFrame:
    """One row per input file from the issue rows that are real issues (totals left out) and the audit log's row count."""
    real = issues[~issues.is_total]
    audit = audit_files.value_counts()
    out = []
    for f in dict.fromkeys(issues.file):
        g = real[real.file == f]
        hit = g[g.rows_affected > 0].sort_values("rows_affected", ascending=False, kind="stable")
        out.append({"file": f, "checks_run": int(len(g)), "issues_found": int(len(hit)), "rows_affected": int(hit.rows_affected.sum()),
                    "issue_types": list(dict.fromkeys(hit.issue_type)), "audit_rows_changed": int(audit.get(f, 0))})
    return pd.DataFrame(out)


def b_data_health(R, E):
    with R.track() as used:
        ds = R.json(REV + "data_summary.json")
        iss = R.parquet(DASH + "data_health.parquet")
        iss["is_total"] = iss.rule.isin(TOTAL_RULES)
        assert dict(iss[iss.is_total].groupby("rule").issue_type.first()) == TOTAL_RULES
        by_file = _health_by_file(iss, R.parquet(OUT + "audit_log.parquet", columns=["file"]).file)
        o = {
            "issues": table(iss),
            "by_file": table(by_file),
            "total_rules": TOTAL_RULES,
            "taxonomy": table(R.parquet(REV + "data_taxonomy.parquet")),
            "ruled_out": table(R.parquet(REV + "data_ruled_out.parquet")),
            "open_items": {
                "recoverable_regions": table(R.parquet(REV + "data_open_recoverable_regions.parquet")),
                "stockout_months_missing_from_file": table(R.parquet(REV + "data_open_stockout_missing.parquet")),
                "europe_price": table(R.parquet(REV + "data_open_europe_price.parquet")),
                "lost_rows_set_to_zero": table(R.parquet(REV + "data_open_lost_vs_zero.parquet")),
                "one_off_cap": table(R.parquet(REV + "data_open_oneoff_cap.parquet")),
                "detail": ds["open_items"],
            },
            "unit_repairs": table(R.parquet(REV + "data_unit_repairs.parquet")),
            "restated": table(R.parquet(REV + "data_restated_summary.parquet")),
            "negatives_by_group": table(R.parquet(REV + "data_negatives_by_group.parquet")),
            "summary": {k: ds[k] for k in ["taxonomy", "events", "anomaly_effect_on", "customers", "missing", "year2062", "negatives"]},
        }
        E.json("data_health.json", o, len(o["issues"]["rows"]), used)


# ------------------------------------------------------------------------------------------------ scenarios, actions, landing
def b_scenarios(R, E):
    with R.track() as used:
        S = R.json(SUMMARY)
        ev = R.parquet(REV + "plan_ev_scenarios.parquet").sort_values(["SKU_ID", "Region", "h"])
        cols = ["p50_base", "p50_hold", "p50_decline", "p50_recovery", "p50_3m"]
        ev_series = {"months": FC_MONTHS, "sku": [], "region": [], "family": [], "customer": [], "scenario_applies": [], "level12": [],
                     "price_assumed": [], **{c: [] for c in cols}}
        for (sku, reg), g in ev.groupby(["SKU_ID", "Region"], sort=True):
            assert g.Date.is_unique and set(g.Date) <= set(FC_MONTHS), (sku, reg)
            g = g.set_index("Date").reindex(FC_MONTHS).assign(Family_Code=lambda d: d.Family_Code.ffill().bfill(), customer=lambda d: d.customer.ffill().bfill(), scenario_applies=lambda d: d.scenario_applies.ffill().bfill(), level12=lambda d: d.level12.ffill().bfill())
            ev_series["sku"].append(sku); ev_series["region"].append(reg); ev_series["family"].append(g.Family_Code.iloc[0])
            ev_series["customer"].append(g.customer.iloc[0]); ev_series["scenario_applies"].append(bool(g.scenario_applies.iloc[0]))
            ev_series["level12"].append(g.level12.iloc[0]); ev_series["price_assumed"].append(numlist(g.price_assumed))
            for c in cols:
                ev_series[c].append(numlist(g[c]))
        by_month = ev.groupby("Date")[cols].sum().reset_index()
        o = {
            "ev": {"summary": S["ev_scenarios"], "by_month": table(by_month), "series": ev_series,
                   "drivers": table(R.parquet(REV + "plan_ev_decline_drivers.parquet")),
                   "note": "EV scenarios change only the growth assumption for EV series (level = last 12 months of demand x (1+g)^(h/12)); the base forecast is unchanged"},
            "upswing": {"summary": S["upswing_persists"], "by_month": table(R.parquet(REV + "plan_upswing_scenario.parquet"))},
            "base_no_macro": {"summary": S["base_no_macro"], "by_month": table(R.parquet(REV + "plan_base_no_macro_by_month.parquet")),
                              "decision": "D89", "note": S["base_no_macro"]["note"]},
            "price": {"summary": S["price_pull_forward"], "by_channel_month": table(R.parquet(REV + "plan_price_scenario.parquet"))},
            "orion": {"summary": S["orion_what_if"], "table": table(R.parquet(REV + "plan_orion_whatif.parquet"))},
            "macro": R.json(DASH + "whatif_support.json"),
            "macro_interval_test": S["macro_interval_test"],
            "base_forecast_note": "The base forecast (forecast_full P50) is unchanged by every scenario here; scenarios are stored overlays computed in the backend.",
        }
        E.json("scenarios.json", o, len(ev), used)


def b_actions(R, E):
    with R.track() as used:
        o = {"actions": table(R.parquet(REV + "plan_actions.parquet")), "dormant": table(R.parquet(REV + "plan_dormant.parquet")),
             "exception_list": table(R.parquet(OUT + "exception_list.parquet")),
             "ev_drivers": table(R.parquet(REV + "plan_ev_decline_drivers.parquet")),
             "summary": {k: R.json(SUMMARY)[k] for k in ["actions", "dormant"]}}
        E.json("actions.json", o, len(o["actions"]["rows"]), used)


def b_landing(R, E):
    with R.track() as used:
        S = R.json(SUMMARY)
        E.json("landing.json", S, len(S), used)


# ------------------------------------------------------------------------------------------------ lifecycle, stockouts, macro, p90, anomaly top
def b_lifecycle(R, E):
    with R.track() as used:
        fc = R.parquet(FORECAST, columns=["Date", "SKU_ID", "Region", "Family_Code", "series_status", "lifecycle_flag", "new_launch", "eol_zeroed", "dormant"])
        uniq = fc.drop_duplicates(["SKU_ID", "Region", "series_status"])
        st = fc.groupby("series_status").size().reset_index(name="rows").merge(
            uniq.groupby("series_status").size().reset_index(name="series"), on="series_status")
        # one status per series (mutually exclusive, sums to the series total): the first of STATUS_PRECEDENCE the series ever has.
        # Same forecast_full columns as above; "series_status" above counts a series in every status it has in any month.
        sets = fc.groupby(["SKU_ID", "Region"]).series_status.agg(lambda s: set(s))
        one = sets.map(lambda ss: next(p for p in STATUS_PRECEDENCE if p in ss))
        rows_per = fc.groupby(["SKU_ID", "Region"]).size()
        ex = pd.DataFrame({"series_status": one, "rows": rows_per}).groupby("series_status").agg(series=("rows", "size"), rows=("rows", "sum")).reset_index()
        ex = ex.set_index("series_status").loc[[p for p in STATUS_PRECEDENCE if p in set(ex.series_status)]].reset_index()[["series_status", "rows", "series"]]
        by_month = fc.groupby(["Date", "series_status"]).size().unstack(fill_value=0)
        fam = uniq.groupby(["Family_Code", "series_status"]).size().reset_index(name="series")
        sm = R.parquet(SKU_MASTER)
        life = sm[(sm.Lifecycle_Status != "Active") | sm.Launch_Date.notna() & (sm.Launch_Date >= "2019-01") | sm.EOL_Date.notna() | sm.Replaces_SKU.notna()]
        life = life[["SKU_ID", "Family_Code", "SKU_Description", "Powertrain_Application", "Launch_Date", "EOL_Date", "Replaces_SKU", "Lifecycle_Status"]]
        o = {"launch_curve": table(R.parquet(REV + "val_launch_curve.parquet")), "launch_pairs": table(R.parquet(REV + "val_launch_pairs.parquet")),
             "launch_headline": table(R.parquet(REV + "val_launch_headline.parquet")),
             "series_status": table(st), "series_status_exclusive": table(ex),
             "series_status_note": "series_status counts a series in every status it has in any month (so an end-of-life series is also counted active); "
                                   "series_status_exclusive gives each series one status, the first of series_status_precedence it ever has, so its series column sums to the number of forecast series",
             "series_status_precedence": STATUS_PRECEDENCE, "series_status_by_family": table(fam),
             "series_status_by_month": {"months": list(by_month.index), "statuses": list(by_month.columns),
                                        "rows_per_month": {c: [int(v) for v in by_month[c]] for c in by_month.columns}},
             "sku_lifecycle": table(life),
             "upcoming": R.json(SUMMARY)["landing"]["upcoming"],
             "insight_detail": table(R.parquet(REV + "plan_insights_detail.parquet"))}
        E.json("lifecycle.json", o, len(st), used)


def b_stockouts(R, E):
    with R.track() as used:
        u = R.json(OUT + "unconstrained_validation.json")
        sm = R.parquet(SKU_MASTER)[["SKU_ID", "Family_Code"]]
        so = R.parquet("data/clean/stockouts_clean.parquet").merge(sm, on="SKU_ID", how="left", validate="m:1")
        assert so.Family_Code.notna().all()
        g = so.groupby(["Family_Code", "Date", "Reason"]).agg(
            rows=("SKU_ID", "size"), requested_units=("Requested_Units", "sum"), shipped_units=("Shipped_Units", "sum"),
            backordered_units=("Backordered_Units", "sum"), lost_units=("Lost_Units", "sum")).reset_index()
        pn = R.parquet(PANEL, columns=["Family_Code", "Date", "demand", "Units_Sold", "demand_flag"])
        est = pn[pn.demand_flag == "stockout_estimated"].assign(lost=lambda d: d.demand - d.Units_Sold)
        e = est.groupby(["Family_Code", "Date"]).agg(rows=("lost", "size"), estimated_lost_units=("lost", "sum")).reset_index()
        bo = pn[pn.demand_flag == "backorder_adjusted"].assign(adj=lambda d: d.Units_Sold - d.demand)
        b = bo.groupby(["Family_Code", "Date"]).agg(rows=("adj", "size"), backorder_carried_in_units=("adj", "sum")).reset_index()
        o = {"validation": u, "listed_by_family_month_reason": table(g), "estimated_unlisted_by_family_month": table(e),
             "backorder_carried_in_by_family_month": table(b),
             "segments": table(R.parquet(REV + "data_stockout_segments.parquet")),
             "missing_from_file": table(R.parquet(REV + "data_open_stockout_missing.parquet")),
             "note": "Listed stockouts are rows of the stockout file (requested vs shipped, lost and backordered units). Estimated rows are stockout months not in the file, "
                     "reconstructed from the month fill rate (demand minus units shipped). Backorders carried in are shipped units that were last month's demand."}
        E.json("stockouts.json", o, len(g), used)


def b_macro(R, E):
    with R.track() as used:
        o = {"heatmap": table(R.parquet(DASH + "macro_leadlag_heatmap.parquet")), "stable": R.json(DASH + "whatif_support.json"),
             "note": "Correlational. Used for monitoring and for what-if overlays on four stable pairs; not used in the forecast level."}
        E.json("macro.json", o, len(o["heatmap"]["rows"]), used)


def b_p90(R, E):
    with R.track() as used:
        p = R.parquet(DASH + "p90_demand_exposure.parquet")
        note = p.note.iloc[0]
        S = R.json(SUMMARY)
        o = {"note": note, "table": table(p.drop(columns=["note"])), "money": table(R.parquet(REV + "plan_money.parquet")),
             "summary": {"p90_demand_exposure": S["p90_demand_exposure"], "money": S["money"]},
             "cost_basis": {
                 "final": "cost_view rows in money (and the cost table on the page): the final model scored on its final intervals, scorecard.parquet "
                          "(row 'sprint 3 final (ensemble)'), after the top-decile interval multiplier (D62).",
                 "before_top_decile": "summary.money.cost_view_unit_costs and the cost_p90_r2, cost_p90_r4, cost_p90_r9 columns of the exposure table rows: "
                                      "the blended quantiles chosen in quantile_choice.parquet (source (a), all rows), before the top-decile interval multiplier (D62). "
                                      "The multiplier widens the top P50 decile, so P90 planning costs more at 2 and 4 to 1 and a little less at 9 to 1."}}
        E.json("p90_exposure.json", o, len(p), used)


TOP30_BASIS = {"impact_field": "impact_units", "impact_rule": "|new - old| units (a blank old value counts as 0)",
               "scope": "unit corrections in the audit log (sign error, unit scale error, missing units recovered, units contradict stockout file), "
                        "scored by the same rule as the ranked list; events and restated duplicates are scored only in the ranked list"}
UNIT_RULES = {"T12": "sign error", "T13": "unit scale error", "T14": "missing units", "T19": "units contradict stockout file"}
RAW_ROW = re.compile(r"\(raw row (\d+),")


def _num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")


def _anomaly_top_detail(R):
    """The 20 ranked rows and the 30 largest unit corrections, each with its register classification, reason and action."""
    top = R.parquet(REV + "data_anomaly_top.parquet")
    reg = R.parquet(OUT + "anomaly_register.parquet")
    audit = R.parquet(OUT + "audit_log.parquet")
    sales = R.parquet("data/clean/sales_clean.parquet", columns=["Record_ID", "Date", "SKU_ID", "Region"]).dropna(subset=["Record_ID"]).drop_duplicates("Record_ID").set_index("Record_ID")
    reg = reg.assign(raw_row=pd.to_numeric(reg.reason.str.extract(RAW_ROW)[0]))
    by_row = reg.dropna(subset=["raw_row"]).set_index(["type", "raw_row"])
    assert by_row.index.is_unique

    def fill(df):
        """Add register_id, classification, reason, action; text falls back to what the row itself says (type, detector)."""
        rid, cls, why, act = [], [], [], []
        for r in df.itertuples():
            if r.raw_row == r.raw_row and (r.reg_type, r.raw_row) in by_row.index:
                m = by_row.loc[(r.reg_type, r.raw_row)]
            else:
                c = reg[reg.reason.str.startswith(r.id) & (reg.type == r.reg_type)]
                assert len(c) == 1, (r.id, r.reg_type, len(c))
                m = c.iloc[0]
            rid.append(m.anomaly_id); cls.append(m.classification)
            why.append(m.reason if isinstance(m.reason, str) and m.reason.strip() else f"{m.type}, found by {m.detector}")
            act.append(m.action if isinstance(m.action, str) and m.action.strip() else "no action recorded")
        return df.assign(register_id=rid, classification=cls, reason=why, action=act)

    # the ranked list: data errors are matched to the register by raw row, events by their EV id in the reason
    rawrow = audit[audit.column == "Units_Sold"].drop_duplicates("record_id").set_index("record_id").raw_row_id
    reg_type = {"unit scale error": "unit scale error", "sign error": "sign error", "missing units recovered": "missing units",
                "units contradict stockout file": "units contradict stockout file"}
    t = top.assign(reg_type=top.type.map(lambda x: reg_type.get(x, x)))
    t["raw_row"] = [rawrow.get(i) if k == "data_error" else None for i, k in zip(t.id, t.kind)]
    t["raw_row"] = pd.to_numeric(t.raw_row)
    # a record can appear under several rules: take the raw row of the audit line for this rule
    ur = audit[(audit.column == "Units_Sold") & (audit.file == "train.csv") & audit.rule.isin(UNIT_RULES)].copy()
    ur["type"] = ur.rule.map(UNIT_RULES)
    for i, r in t.iterrows():
        if r.kind == "data_error":
            hit = ur[(ur.record_id == r.id) & (ur.type == r.reg_type)]
            assert len(hit) == 1, r.id
            t.loc[i, "raw_row"] = hit.raw_row_id.iloc[0]
    t = fill(t).drop(columns=["reg_type", "raw_row"])

    ur["old"], ur["new"] = _num(ur.old_value), _num(ur.new_value)
    ur["impact_units"] = (ur.new - ur.old.fillna(0)).abs()
    for c in ["Date", "SKU_ID", "Region"]:
        ur[c] = ur.record_id.map(sales[c])
    ur = ur.sort_values(["impact_units", "record_id"], ascending=[False, True]).head(30).reset_index(drop=True)
    d = pd.DataFrame({"rank": range(1, 31), "id": ur.record_id, "type": ur.type, "Date": ur.Date, "SKU_ID": ur.SKU_ID, "Region": ur.Region,
                      "impact_units": ur.impact_units, "detail": ur.old_value.astype(str) + " -> " + ur.new_value.astype(str),
                      "reg_type": ur.type, "raw_row": ur.raw_row_id.astype(float)})
    return t, fill(d).drop(columns=["reg_type", "raw_row"])


def b_anomaly_top(R, E):
    with R.track() as used:
        top, top30 = _anomaly_top_detail(R)
        o = {"top": table(top), "top30": table(top30), "top30_basis": TOP30_BASIS, "by_type": table(R.parquet(REV + "data_anomaly_by_type.parquet")),
             "summary_by_family_year": table(R.parquet(DASH + "anomaly_summary.parquet")),
             "effect_on_counts": R.json(REV + "data_summary.json")["anomaly_effect_on"],
             "ranking": R.json(REV + "data_summary.json")["anomaly_ranking"]}
        E.json("anomaly_top.json", o, len(o["top"]["rows"]), used)


def b_order_timing(R, E):
    """Expected orders per forecast month for every family and region (demand explorer, order cycle panel)."""
    with R.track() as used:
        t = R.parquet(DASH + "order_timing_family_region.parquet").sort_values(["Family_Code", "Region", "Date"])
        assert sorted(t.Date.unique()) == FC_MONTHS
        E.json("order_timing.json", {"months": FC_MONTHS, "table": table(t),
                                     "note": "expected_orders is the number of series expected to order in that month; expected_order_share is that count over the series in the family and region"},
               len(t), used)


# ------------------------------------------------------------------------------------------------ filters
def _panel_keys(R):
    p = R.parquet(PANEL, columns=["SKU_ID", "Region", "Date", "Family_Code", "Customer_Name", "Sales_Channel", "Powertrain_Application", "SKU_Description", "Product_Family", "Business_Unit"])
    return p


def b_filters(R, E):
    with R.track() as used:
        p = _panel_keys(R)
        f = R.parquet(FORECAST, columns=["SKU_ID", "Region", "Family_Code", "Customer_Name", "Sales_Channel", "Powertrain_Application"]).drop_duplicates(["SKU_ID", "Region"])
        fam = p.drop_duplicates("Family_Code")[["Family_Code", "Product_Family", "Business_Unit"]].sort_values("Family_Code")
        sk = R.parquet(SKU_MASTER)[["SKU_ID", "Family_Code", "SKU_Description"]].sort_values("SKU_ID")
        last = p.sort_values("Date").drop_duplicates(["SKU_ID", "Region"], keep="last").set_index(["SKU_ID", "Region"])
        custs = p.groupby(["SKU_ID", "Region"]).Customer_Name.agg(lambda s: sorted(set(s)))
        keys = sorted(set(last.index) | set(map(tuple, f[["SKU_ID", "Region"]].values.tolist())))
        fi = f.set_index(["SKU_ID", "Region"])
        regions = sorted(set(p.Region) | set(f.Region)); chans = sorted(set(p.Sales_Channel) | set(f.Sales_Channel))
        cust = sorted(set(p.Customer_Name) | set(f.Customer_Name)); pts = sorted(set(p.Powertrain_Application) | set(f.Powertrain_Application))
        skus = list(sk.SKU_ID)
        pos = {id(l): {v: i for i, v in enumerate(l)} for l in (skus, regions, chans, cust, pts)}
        ix = lambda lst, v: pos[id(lst)][v]  # noqa: E731
        rows = []
        for k in keys:
            has_f = k in fi.index
            src = fi.loc[k] if has_f else last.loc[k]
            cs = sorted({src.Customer_Name} | set(custs.get(k, [])))
            rows.append([ix(skus, k[0]), ix(regions, k[1]), ix(chans, src.Sales_Channel), [ix(cust, c) for c in cs], ix(pts, src.Powertrain_Application),
                         int(k in last.index), int(has_f), ix(cust, src.Customer_Name)])
        o = {"families": table(fam), "skus": table(sk), "regions": regions, "channels": chans, "customers": cust, "powertrains": pts,
             "pairs": {"columns": ["sku_i", "region_i", "channel_i", "customer_is", "powertrain_i", "has_history", "has_forecast", "customer_current_i"], "rows": rows},
             "note": "pairs index into skus/regions/channels/customers/powertrains; customer_is lists every customer the pair had in history (23 pairs changed customer), customer_current_i is the one in the forecast"}
        E.json("filters.json", o, len(rows), used)
        ctx = R.parquet(REV + "plan_filter_context.parquet")
        E.json("filter_context.json", {"table": table(ctx), "thresholds": C.THRESHOLDS,
                                       "thin_rule_in_plan_summary": R.json(SUMMARY)["filter_context"]}, len(ctx), used)


# ------------------------------------------------------------------------------------------------ series and anomalies by family
def _codes(values, legend):
    idx = {v: i for i, v in enumerate(legend)}
    return np.array([idx[v] for v in values], dtype=np.int8)


def _strs(codes: np.ndarray, absent) -> list:
    ch = np.where(absent, ord("-"), 48 + codes).astype(np.uint8)
    return [r.tobytes().decode("ascii") for r in ch]


def b_series(R, E):
    with R.track() as used:
        panel = R.parquet(PANEL, columns=["SKU_ID", "Region", "Date", "Family_Code", "Customer_Name", "Sales_Channel", "Powertrain_Application",
                                           "Units_Sold", "demand", "demand_flag"])
        panel["demand_flag"] = panel.demand_flag.fillna("none")
        fc = R.parquet(FORECAST, columns=["Date", "SKU_ID", "Region", "Family_Code", "Customer_Name", "Sales_Channel", "Powertrain_Application", "p10", "p50", "p90",
                                           "series_status", "lifecycle_flag", "expected_order_month", "revenue_p50_usd", "p50_ev_switch_on", "dormant"])
        prof = R.parquet(DASH + "sku_profile.parquet")
        assert not prof.duplicated(["SKU_ID", "Region"]).any()
        prof = prof.set_index(["SKU_ID", "Region"])
        PCOLS = ["observed_months", "zero_months", "zero_month_share", "cycle_k", "peak_month", "peak_index", "lifecycle_status", "first_month", "last_month"]
        flags = sorted(panel.demand_flag.unique())
        statuses = sorted(fc.series_status.unique()); lifes = sorted(fc.lifecycle_flag.unique())
        hm = {m: i for i, m in enumerate(HIST_MONTHS)}; fm = {m: i for i, m in enumerate(FC_MONTHS)}
        for fam in sorted(set(panel.Family_Code) | set(fc.Family_Code)):
            p = panel[panel.Family_Code == fam]; f = fc[fc.Family_Code == fam]
            keys = pd.MultiIndex.from_frame(pd.concat([p[["SKU_ID", "Region"]], f[["SKU_ID", "Region"]]]).drop_duplicates().sort_values(["SKU_ID", "Region"]))
            n = len(keys)
            si = keys.get_indexer(pd.MultiIndex.from_frame(p[["SKU_ID", "Region"]]))
            mi = p.Date.map(hm).to_numpy()
            assert (si >= 0).all() and not np.isnan(mi.astype(float)).any()
            mi = mi.astype(int)
            D = np.full((n, len(HIST_MONTHS)), np.nan); U = D.copy(); F = np.full(D.shape, -1, dtype=np.int8)
            D[si, mi] = p.demand.to_numpy(); U[si, mi] = p.Units_Sold.to_numpy(); F[si, mi] = _codes(p.demand_flag, flags)
            sf = keys.get_indexer(pd.MultiIndex.from_frame(f[["SKU_ID", "Region"]])); mf = f.Date.map(fm).to_numpy().astype(int)
            P = {c: np.full((n, len(FC_MONTHS)), np.nan) for c in ["p10", "p50", "p90", "revenue_p50_usd", "p50_ev_switch_on"]}
            for c in P:
                P[c][sf, mf] = f[c].to_numpy()
            S = np.full((n, len(FC_MONTHS)), -1, dtype=np.int8); L = S.copy(); O = S.copy()
            S[sf, mf] = _codes(f.series_status, statuses); L[sf, mf] = _codes(f.lifecycle_flag, lifes); O[sf, mf] = f.expected_order_month.astype(int).to_numpy()
            # series attributes: forecast row when there is one, else the last history row
            plast = p.sort_values("Date").drop_duplicates(["SKU_ID", "Region"], keep="last").set_index(["SKU_ID", "Region"])
            fl = f.drop_duplicates(["SKU_ID", "Region"]).set_index(["SKU_ID", "Region"])
            cust_hist = p.groupby(["SKU_ID", "Region"]).Customer_Name.agg(lambda s: sorted(set(s)))
            sku, reg, chan, cust, pt, extra = [], [], [], [], [], {}
            for i, k in enumerate(keys):
                a = fl.loc[k] if k in fl.index else plast.loc[k]
                sku.append(k[0]); reg.append(k[1]); chan.append(a.Sales_Channel); cust.append(a.Customer_Name); pt.append(a.Powertrain_Application)
                ch = cust_hist.get(k, [])
                if len(ch) > 1:
                    extra[str(i)] = ch
            pr = prof.reindex(keys)[PCOLS]
            on = P["p50_ev_switch_on"]; diff = np.nanmax(np.abs(np.where(np.isnan(on), 0.0, on - P["p50"])), axis=1)
            ev_idx = [int(i) for i in np.where(np.nan_to_num(diff) > 0.05)[0]]
            o = {
                "family": fam, "n_series": n, "hist_months": HIST_MONTHS, "fc_months": FC_MONTHS,
                "legend": {"demand_flag": flags, "series_status": statuses, "lifecycle_flag": lifes,
                           "flag_strings": "one character per month: index into demand_flag, '-' where the series has no row that month",
                           "fc_strings": "one character per forecast month: index into series_status / lifecycle_flag, '-' where there is no forecast row; expected_order is 1 or 0"},
                "keys": {"sku": sku, "region": reg, "channel": chan, "customer": cust, "powertrain": pt, "customers_in_history": extra,
                         "profile": {c: numlist(pr[c]) if pr[c].dtype.kind in "fi" else [None if pd.isna(v) else v for v in pr[c]] for c in PCOLS}},
                "hist": {"demand": [numlist(r) for r in D], "units_sold": [numlist(r) for r in U], "demand_flag": _strs(F, F < 0)},
                "fc": {"p10": [numlist(r) for r in P["p10"]], "p50": [numlist(r) for r in P["p50"]], "p90": [numlist(r) for r in P["p90"]],
                       "revenue_p50_usd": [numlist(r) for r in P["revenue_p50_usd"]],
                       "series_status": _strs(S, S < 0), "lifecycle_flag": _strs(L, L < 0), "expected_order": _strs(O, O < 0)},
                "ev_switch_on": {"index": ev_idx, "p50": [numlist(on[i]) for i in ev_idx]},
            }
            E.json(f"series/{fam}.json", o, n, used)


def b_anomalies(R, E):
    with R.track() as used:
        reg = R.parquet(OUT + "anomaly_register.parquet")
        eff = R.parquet(REV + "data_anomaly_effect_on.parquet")[["anomaly_id", "effect_on"]]
        assert eff.anomaly_id.is_unique and reg.anomaly_id.is_unique
        df = reg.merge(eff, on="anomaly_id", how="left", validate="1:1")
        assert df.effect_on.notna().all() and len(df) == len(reg)
        sm = R.parquet(SKU_MASTER)[["SKU_ID", "Family_Code"]]
        df = df.merge(sm, on="SKU_ID", how="left", validate="m:1")
        assert df.Family_Code.isna().sum() == df.SKU_ID.isna().sum()      # only event rows without a SKU have no family
        df["Family_Code"] = df.Family_Code.fillna("_events")               # calendar events that are not tied to one SKU
        df = df.sort_values(["Date", "SKU_ID", "Region", "anomaly_id"])
        DICT = ["scope", "type", "detector", "magnitude_unit", "classification", "action", "effect_on"]
        for fam, g in df.groupby("Family_Code", sort=True):
            dicts, cols = {}, {}
            for c in DICT:
                vals = sorted(g[c].dropna().unique()); dicts[c] = vals
                cols[c] = [None if pd.isna(v) else vals.index(v) for v in g[c]]
            o = {"family": fam, "n": len(g), "dict": dicts,
                 "id": list(g.anomaly_id), "date": list(g.Date), "sku": [None if pd.isna(v) else v for v in g.SKU_ID], "region": [None if pd.isna(v) else v for v in g.Region],
                 "magnitude": numlist(g.magnitude), "confidence": numlist(g.confidence), "reason": list(g.reason), **cols,
                 "note": "columns in DICT are stored as indexes into dict[column]; effect_on says what the anomaly changes (demand, supply, observation or none)"}
            E.json(f"anomalies/{fam}.json", o, len(g), used)


# ------------------------------------------------------------------------------------------------ downloads
def b_downloads(R, E):
    with R.track() as used:
        f = R.parquet(FORECAST, columns=["Date", "SKU_ID", "Region", "Family_Code", "Customer_Name", "Sales_Channel", "Powertrain_Application", "h",
                                          "p10", "p50", "p90", "series_status", "lifecycle_flag", "revenue_p50_usd"]).sort_values(["SKU_ID", "Region", "Date"])
        for c in ["p10", "p50", "p90", "revenue_p50_usd"]:
            f[c] = f[c].round(1)
        f = f.rename(columns={"p10": "P10", "p50": "P50", "p90": "P90"})
        E.csv("download/forecast_p10_p50_p90.csv", f, used)
        reg = R.parquet(OUT + "anomaly_register.parquet")
        eff = R.parquet(REV + "data_anomaly_effect_on.parquet")[["anomaly_id", "effect_on"]]
        r = reg.merge(eff, on="anomaly_id", how="left", validate="1:1").sort_values(["Date", "SKU_ID", "Region", "anomaly_id"])
        r["magnitude"] = r.magnitude.round(4); r["confidence"] = r.confidence.round(4)
        E.csv("download/anomaly_register.csv", r, used)
        a = R.parquet(REV + "plan_actions.parquet")
        for c in a.select_dtypes("float").columns:
            a[c] = a[c].round(1)
        E.csv("download/exceptions_actions.csv", a, used)
        x = R.parquet(OUT + "exception_list.parquet")
        for c in x.select_dtypes("float").columns:
            x[c] = x[c].round(1)
        E.csv("download/exceptions_list.csv", x, used)
        d = R.parquet(REV + "plan_dormant.parquet")
        for c in d.select_dtypes("float").columns:
            d[c] = d[c].round(4)
        E.csv("download/dormant_accounts.csv", d, used)
        sub = R.bytes("submission.csv")
        E.raw("download/submission.csv", sub, sub.count(b"\n") - 1, used)


# ------------------------------------------------------------------------------------------------ run
def run(out_dir=None, root=None) -> dict:
    out = Path(out_dir) if out_dir else C.DEFAULT_OUT
    R = Reader(Path(root) if root else C.ROOT)
    out.mkdir(parents=True, exist_ok=True)
    E = Emitter(out, R)
    for b in (b_monthly, b_hierarchy, b_accuracy, b_data_health, b_scenarios, b_actions, b_landing, b_lifecycle, b_stockouts, b_macro, b_p90,
              b_anomaly_top, b_order_timing, b_filters, b_series, b_anomalies, b_downloads):
        b(R, E)
    from .insights import build_insights
    with R.track() as used:
        ins = build_insights(R)
        E.json("insights.json", {"insights": ins}, len(ins), used)
    files = sorted(E.entries, key=lambda e: e["path"])
    fdates = sorted(R.parquet("outputs/forecast_full.parquet").Date.unique())
    hdates = sorted(R.parquet("data/clean/demand_panel.parquet").Date.unique())
    manifest = {"freeze_tag": C.FREEZE_TAG, "thresholds": C.THRESHOLDS,
                "forecast_start": str(fdates[0]), "forecast_end": str(fdates[-1]),
                "history_start": str(hdates[0]), "history_end": str(hdates[-1]),
                "rounding": "numbers with |x| < 10 keep 4 decimals, others 1 decimal; whole numbers are written as integers; no timestamps",
                "files": files}
    (out / "manifest.json").write_bytes(dumps(manifest))
    keep = {e["path"] for e in files} | {"manifest.json"}
    for p in sorted(out.rglob("*")):
        if p.is_file() and str(p.relative_to(out)) not in keep:
            p.unlink()
    for d in sorted([q for q in out.rglob("*") if q.is_dir()], reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    return manifest
