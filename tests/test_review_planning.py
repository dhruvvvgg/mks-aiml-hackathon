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


def test_ev_base_is_forecast_p50_and_hold_is_switch_on(summary, fc):
    sc = pd.read_parquet(REV / "plan_ev_scenarios.parquet")
    ev = fc[fc.Powertrain_Application == "EV"]
    assert abs(sc.p50_base.sum() - ev.p50.sum()) < 1e-6
    assert abs(sc.p50_hold.sum() - ev.p50_ev_switch_on.sum()) < 1e-6
    assert abs(summary["ev_scenarios"]["units"]["hold"] - ev.p50_ev_switch_on.sum()) < 1e-6
    assert summary["ev_scenarios"]["base_equals_forecast_p50"]
    assert sc.p50_decline.sum() < sc.p50_base.sum() < sc.p50_recovery.sum()
    assert (sc[["p50_decline", "p50_base", "p50_hold", "p50_recovery", "p50_3m"]] >= 0).all().all()
    assert set(summary["ev_scenarios"]["p90_cover"]["by_scenario"]) == {"base", "hold", "decline", "recovery", "path_3m"}


def test_upswing_base_equals_forecast_p50_by_month(summary, fc):
    u = pd.read_parquet(REV / "plan_upswing_scenario.parquet")
    assert list(u.columns) == ["Date", "base", "same_month_year_earlier", "target", "scenario", "delta"]
    assert (u.scenario >= u.base - 1e-9).all() and (u.delta >= -1e-9).all()   # gap rule: never below P50
    p50 = fc.groupby("Date").p50.sum()
    assert np.allclose(u.set_index("Date").base, p50.reindex(u.Date).to_numpy(), atol=1e-6)
    assert np.allclose(u.delta, u.scenario - u.base)
    s = summary["upswing_persists"]
    assert {"units", "total_p90_covers", "backtest_record"} <= set(s)
    assert {"before_abs_error_pct", "after_fixed_rule_abs_error_pct"} <= set(s["backtest_record"]["held_out"])


def test_nov_jan_yoy_stored(summary, fc):
    nj = summary["forecast_yoy_nov_jan"]
    assert nj["forecast_months"] == ["2026-11", "2026-12", "2027-01"]
    exp = fc[fc.Date.isin(nj["forecast_months"])].p50.sum()
    assert abs(nj["total"]["forecast_p50"] - exp) < 1e-6
    assert {r["key"] for r in nj["by_powertrain"]} == set(fc.Powertrain_Application.unique())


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


def test_upswing_only_in_months_1_to_6():
    import json
    from celeris.paths import OUT
    u = pd.read_parquet(OUT / "review" / "plan_upswing_scenario.parquet").reset_index(drop=True)
    assert (u.delta.iloc[6:].abs() < 1e-9).all()
    s = json.load(open(OUT / "review" / "plan_summary.json"))["upswing_persists"]
    assert s["max_horizon"] == 6
    gb = s["p50_below_year_earlier_breakdown"]
    assert abs(sum(gb["by_group"].values()) - gb["gap_total"]) < 1e-6
    assert not any("scenario" in k for k in gb["by_group"])
    assert abs(gb["rest_months_1_12"] - gb["by_group"]["rest, months 1-12: flat-level choice"]
               - gb["by_group"]["rest, months 1-12: unexplained"]) < 1e-6
