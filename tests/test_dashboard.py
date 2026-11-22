"""Dashboard tables and insights.json agree with the source outputs."""
import json

import numpy as np
import pandas as pd
import pytest

from celeris.dashboard import GRAINS
from celeris.paths import CLEAN, OUT

D = OUT / "dashboard"
pytestmark = pytest.mark.skipif(not (D / "monthly_total.parquet").exists(), reason="dashboard not run")


@pytest.fixture(scope="module")
def fc():
    return pd.read_parquet(OUT / "forecast_full.parquet")


@pytest.fixture(scope="module")
def ins():
    return json.load(open(OUT / "insights.json"))


def tab(g):
    return pd.read_parquet(D / f"monthly_{g}.parquet")


def test_family_p50_equals_forecast_sum(fc):
    t = tab("family")
    t = t[t.kind == "forecast"].set_index(["Family_Code", "Date"]).p50
    s = fc.groupby(["Family_Code", "Date"]).p50.sum()
    assert np.allclose(t.sort_index().to_numpy(), s.sort_index().to_numpy())
    assert abs(tab("total").query("kind == 'forecast'").p50.sum() - fc.p50.sum()) < 1e-6


def test_history_totals_equal_demand_panel():
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")
    for g in GRAINS:
        h = tab(g).query("kind == 'history'")
        assert abs(h.demand.sum() - p.demand.sum()) < 1e-6, g
        assert abs(h.shipped_units.sum() - p.Units_Sold.sum()) < 1e-6, g


def test_forecast_quantile_order():
    for g in GRAINS:
        f = tab(g).query("kind == 'forecast'")
        x = f.dropna(subset=["p10", "p90"])
        assert (x.p10 <= x.p50 + 1e-9).all() and (x.p50 <= x.p90 + 1e-9).all(), g
        if g == "powertrain":
            assert f.p10.isna().all() and f.p90.isna().all()
        else:
            assert f.p10.notna().all() and f.p90.notna().all(), g


def test_powertrain_switch_off_and_order_timing(fc):
    t = tab("powertrain").query("kind == 'forecast'")
    assert abs(t.p50_ev_switch_off.sum() - fc.p50_ev_switch_off.sum()) < 1e-6
    o = pd.read_parquet(D / "order_timing_family_region.parquet")
    assert o.expected_orders.sum() == fc.expected_order_month.sum()


KEYS = ["ev_switch", "dormant_accounts", "exception_groups", "stockout_lost_sales", "lifecycle_transitions",
        "macro_lead_lag", "price_pullforward", "price_effect_conclusion", "order_timing", "quantile_source", "shortage"]


def test_insights_keys_and_numbers(ins, fc):
    for k in KEYS:
        assert k in ins, k
    ev = json.load(open(OUT / "ev_switch.json"))
    for k, v in ev.items():
        assert ins["ev_switch"][k] == v
    d = fc[fc.dormant]
    assert ins["dormant_accounts"]["count"] == len(d.groupby(["SKU_ID", "Region"]))
    assert abs(ins["dormant_accounts"]["units_at_stake_p90"] - d.p90.sum()) < 1e-6
    hl = pd.read_parquet(OUT / "exception_headline.parquet")
    assert ins["exception_groups"]["series"] == len(hl)
    n_lost = hl.reasons.str.contains("lost account").sum()
    assert ins["exception_groups"]["by_reason"]["lost account"]["series"] == n_lost
    drv = json.load(open(OUT / "drivers_summary.json"))
    assert ins["macro_lead_lag"]["stable_pairs"] == drv["stable_pairs"] and ins["macro_lead_lag"]["pairs"] == drv["pairs"]
    assert f"{drv['stable_pairs']} of {drv['pairs']}" in ins["macro_lead_lag"]["text"]
    val = json.load(open(OUT / "unconstrained_validation.json"))["lost_demand_units"]
    assert ins["stockout_lost_sales"]["total_lost_units"] == val["listed_months_never_shipped"] + val["estimated_unlisted_months"]
    qc = pd.read_parquet(OUT / "quantile_choice.parquet")
    a = qc[qc.source.str.startswith("(a)") & (qc.subset == "all")].iloc[0]
    assert ins["quantile_source"]["pinball_p90"] == a.pinball_p90 and ins["quantile_source"]["cost_p90_r4"] == a.cost_p90_r4
    assert ins["order_timing"]["forecast_expected_order_share"] == fc.expected_order_month.mean()
    assert ins["lifecycle_transitions"]["rows_eol_zero"] == int((fc.lifecycle_flag == "eol_zero").sum())


NEW = ["backtest_accuracy", "procurement_plan", "data_health", "anomaly_summary", "sku_profile", "macro_leadlag_heatmap"]


def test_new_tables_not_empty():
    for n in NEW:
        assert len(pd.read_parquet(D / f"{n}.parquet")) > 0, n
    w = json.load(open(D / "whatif_support.json"))
    assert w["n_pairs"] == 56 and w["statement"]


def test_backtest_accuracy_pools_to_overall_wape():
    t = pd.read_parquet(D / "backtest_accuracy.parquet")
    m = pd.read_parquet(OUT / "backtest_metrics.parquet")
    overall = m[(m.subset == "clean") & (m.origin == "all") & (m.model == "hybrid")].iloc[0]
    assert abs(overall.wape - 0.2757) < 1e-4
    for st in ["Family_Code", "Region", "h", "h_bucket"]:
        x = t[t.segment_type == st]
        assert abs((x.wape * x.actual_units).sum() / x.actual_units.sum() - overall.wape) < 1e-4, st


def test_procurement_plan_equals_hierarchy():
    pp = pd.read_parquet(D / "procurement_plan.parquet")
    h = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    h = h[h.level == "family_region"]
    h = h.assign(Family_Code=h.key.str.split("|").str[0], Region=h.key.str.split("|").str[1])
    m = pp.merge(h, on=["Family_Code", "Region", "Date"], suffixes=("", "_h"))
    assert len(m) == len(pp) == len(h)
    assert np.allclose(m.p90, m.p90_h) and np.allclose(m.p10, m.p10_h)


VIEWS = ["executive_overview", "data_health", "demand_explorer", "anomaly_monitor", "forecast_accuracy", "macro_lead_lag",
         "what_if", "procurement_plan", "lifecycle", "stockouts_lost_sales", "exception_list", "data_download"]


def test_views(ins):
    for v in VIEWS:
        e = ins["views"][v]
        assert e["inputs"] and e["numbers"] and 20 < len(e["insight"]) < 900, v
    assert ins["views"]["forecast_accuracy"]["numbers"]["wape_row"] == pytest.approx(0.2757, abs=1e-4)


def test_p90_demand_exposure_matches_procurement_plan():
    old = pd.read_parquet(D / "procurement_plan.parquet")
    new = pd.read_parquet(D / "p90_demand_exposure.parquet")
    assert "note" in new and new.note.str.contains("not a procurement plan").all()
    pd.testing.assert_frame_equal(new.drop(columns="note"), old)
