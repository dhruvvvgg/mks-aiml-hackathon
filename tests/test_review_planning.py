"""Planning outputs (review_planning): files exist, scenarios are anchored to the forecast, the action table is sorted."""
import json

import numpy as np
import pandas as pd
import pytest

from celeris import review_planning as RP
from celeris.paths import OUT

REV = OUT / "review"
FILES = ["plan_ev_scenarios", "plan_ev_decline_drivers", "plan_macro_interval_test", "plan_price_scenario", "plan_orion_whatif",
         "plan_dormant", "plan_actions", "plan_money", "plan_insights_detail", "plan_filter_context", "plan_three_series"]
pytestmark = pytest.mark.skipif(not (OUT / "forecast_full.parquet").exists(), reason="forecast not run")


@pytest.fixture(scope="module")
def fc():
    return pd.read_parquet(OUT / "forecast_full.parquet")


@pytest.fixture(scope="module")
def summary():
    RP.run()
    return json.load(open(REV / "plan_summary.json"))


def test_files_exist(summary):
    for f in FILES:
        assert (REV / f"{f}.parquet").exists(), f
    assert {"landing", "top5_decisions_for_tomorrow", "definitions", "p90_demand_exposure"} <= set(summary)


def test_ev_flat_scenario_is_forecast_p50(summary, fc):
    sc = pd.read_parquet(REV / "plan_ev_scenarios.parquet")
    assert abs(sc.p50_flat.sum() - fc[fc.Powertrain_Application == "EV"].p50.sum()) < 1e-6
    assert summary["ev_scenarios"]["flat_equals_forecast_p50"]
    assert sc.p50_decline.sum() < sc.p50_flat.sum() < sc.p50_recovery.sum()
    assert (sc[["p50_decline", "p50_flat", "p50_recovery"]] >= 0).all().all()


def test_action_table_sorted_by_value_at_risk():
    a = pd.read_parquet(REV / "plan_actions.parquet")
    assert len(a) > 0
    assert a.value_at_risk_usd.is_monotonic_decreasing
    assert (a.row_type == "series").sum() == len(pd.read_parquet(OUT / "exception_headline.parquet"))
    assert a.confidence.isin(["high", "medium", "low"]).all()
    assert {"suggested_action", "owner", "units_at_risk"} <= set(a.columns)


def test_price_scenario_conserves_structure(fc):
    p = pd.read_parquet(REV / "plan_price_scenario.parquet")
    assert abs(p.groupby("Date").base.sum().loc["2026-12"] - fc[fc.Date == "2026-12"].p50.sum()) < 1e-6


def test_dormant_rows_and_bound(summary, fc):
    d = summary["dormant"]
    assert d["rows"] == int(fc.dormant.sum()) == 304
    assert abs(d["reactivation_upper_95"] - (1 - 0.05 ** (1 / d["origin_series_cases"]))) < 1e-12


def test_orion_base_row_matches_stored_forecast(fc):
    o = pd.read_parquet(REV / "plan_orion_whatif.parquet")
    base = o[(o.Date == "Jul+Aug 2027") & (o.what_if.str.startswith("base"))].iloc[0]
    assert abs(base.orion_na_units_p50 - fc[fc.event_adjusted != ""].p50.sum()) < 1e-6


def test_render_writes_md(summary):
    path = RP.render()
    assert "Top 5 decisions" in open(path).read()
