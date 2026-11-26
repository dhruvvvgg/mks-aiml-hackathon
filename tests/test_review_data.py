"""Checks on the stored data-evidence outputs (outputs/review/data_*.parquet, data_summary.json)."""
import json
import math

import pandas as pd
import pytest

from celeris import review_data as rd
from celeris.paths import CLEAN, OUT

REV = OUT / "review"


@pytest.fixture(scope="module")
def S():
    return json.load(open(REV / "data_summary.json"))


def _numbers(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _numbers(v)
    elif isinstance(o, list):
        for v in o:
            yield from _numbers(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        yield o


def test_files_exist():
    for n in rd.REGULAR_FILES + ["data_summary"]:
        assert (REV / (n + (".json" if n == "data_summary" else ".parquet"))).exists(), n
    assert (rd.DOC).exists()
    assert len(rd.DOC.read_text()) > 5000


def test_no_nan_in_key_numbers(S):
    nums = list(_numbers(S))
    assert len(nums) > 200
    assert all(not (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) for x in nums)
    sens = pd.read_parquet(REV / "data_sensitivity.parquet")
    assert len(sens) == 3
    assert sens[["change_units", "change_pct", "baseline_total_mean_units", "scenario_total_mean_units"]].notna().all().all()
    assert sens.baseline_total_mean_units.nunique() == 1


def test_taxonomy_counts_sum_to_panel_rows(S):
    t = pd.read_parquet(REV / "data_taxonomy.parquet")
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    part = t[t.role == "partition"]
    assert part.rows.sum() == len(panel) == S["taxonomy"]["panel_rows"]
    by = dict(zip(t.situation, t.rows))
    assert by["listed stockout"] == (panel.demand_flag == "stockout_listed").sum()
    assert by["estimated stockout (unlisted)"] == (panel.demand_flag == "stockout_estimated").sum()
    assert by["backorder carried in"] == (panel.demand_flag == "backorder_adjusted").sum()
    assert by["ERP gap (Latin America, EV-033)"] == (panel.month_status == "erp_gap").sum()
    assert by["lost row (not ERP)"] == (panel.month_status == "lost_row").sum()
    assert S["taxonomy"]["estimated_rows_match_validation_json"] and S["taxonomy"]["listed_rows_match_validation_json"]
    assert t.example_sku.notna().all()
    for c in ["sign error (negative units)", "scale error (x10, x100, x0.1)"]:
        assert t.set_index("situation").rows[c] == (panel.units_flag == c_flag(c)).sum()


def c_flag(name):
    return "sign_fixed" if name.startswith("sign") else "scale_fixed"


def test_event_labels():
    e = pd.read_parquet(REV / "data_event_effect_on.parquet")
    ev = pd.read_parquet(CLEAN / "events_clean.parquet")
    assert len(e) == len(ev) and set(e.Event_ID) == set(ev.Event_ID)
    assert set(e.effect_on) <= {"demand", "supply", "observation", "none"}
    assert e.set_index("Event_ID").effect_on["EV-033"] == "observation"
    assert e.set_index("Event_ID").effect_on["EV-019"] == "supply"
    assert e.set_index("Event_ID").effect_on["EV-038"] == "demand"
    assert e.set_index("Event_ID").effect_on["EV-048"] == "none"
    cf = set(e[e.changes_forecast].Event_ID)
    assert {"EV-062", "EV-059", "EV-065"} <= cf
    # every event applied in the forecast is in the window, except EV-052 (a permanent step that stays on)
    assert set(e[e.changes_forecast & ~e.in_forecast_window].Event_ID) <= {"EV-052"}
    a = pd.read_parquet(REV / "data_anomaly_effect_on.parquet")
    assert len(a) == len(pd.read_parquet(OUT / "anomaly_register.parquet"))
    assert a.effect_on.notna().all() and set(a.effect_on) <= {"demand", "supply", "observation", "none"}


def test_negatives_evidence(S):
    n = S["negatives"]
    assert n["raw_negative_rows"] == 497 and n["share_negative_revenue"] == 1.0
    assert n["n_sharing_key_with_positive_row"] == 0
    assert n["repaired_sign_fixed_in_panel"] == 490


def test_customers_year2062_restated(S):
    assert S["customers"]["ambiguous"] == 0 and S["customers"]["canonical_equals_test_names"]
    assert S["year2062"]["rows"] == 30 and S["year2062"]["load_one_month_after_corrected"] == 30
    r = S["restated"]
    assert r["groups_with_changed_content"] == 732
    assert sum(r["direction_counts"].values()) == 732


def test_ruled_out_table():
    t = pd.read_parquet(REV / "data_ruled_out.parquet")
    assert {"check", "test_used", "result", "verdict"} <= set(t.columns)
    assert len(t) >= 13 and (t[["check", "test_used", "result", "verdict"]].apply(lambda c: c.str.len() > 0)).all().all()
    assert (t.status == "run now").sum() >= 7


def test_anomaly_ranking_and_segments(S):
    top = pd.read_parquet(REV / "data_anomaly_top.parquet")
    assert set(top.kind) == {"data_error", "demand_event"}
    for k, g in top.groupby("kind"):
        assert len(g) == 10 and g.impact_units.is_monotonic_decreasing and g.impact_units.notna().all()
    seg = pd.read_parquet(REV / "data_stockout_segments.parquet")
    assert S["stockout_segments"]["reproduces_stored_figure"]
    v = seg[seg.population.str.startswith("validated") & (seg.dimension == "overall")].iloc[0]
    stored = json.load(open(OUT / "unconstrained_validation.json"))["methods"]["month_fill_rate_x_series_factor"]["row_wape"]
    assert abs(v.wape - stored) < 1e-9
    assert {"fill-rate band", "reason", "family"} <= set(seg.dimension)


# ------------------------------------------------------------------ open items (section 4)
def test_open_items_present(S):
    O = S["open_items"]
    for k in ["oneoff_cap", "lost_row_vs_zero", "stockout_months_missing", "unlisted_ela_estimate", "off_phase_lost_rows",
              "recoverable_regions", "europe_oem_price"]:
        assert k in O, k
    for n in ["data_open_oneoff_cap", "data_open_lost_vs_zero", "data_open_stockout_missing",
              "data_open_recoverable_regions", "data_open_europe_price"]:
        assert (REV / f"{n}.parquet").exists()
    txt = rd.DOC.read_text()
    for h in ["4.1 One-off cap", "4.2 Lost-row", "4.3 Stockout months", "4.4 The 2021-22", "4.5 Lost-row", "4.6 Recoverable", "4.7 Europe"]:
        assert h in txt, h


def test_oneoff_cap_consistent(S):
    c = S["open_items"]["oneoff_cap"]
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    sp = panel[panel.spike]
    assert c["cells"] == len(sp) > 0
    assert c["units_capped_out"] == pytest.approx((sp.demand - sp.demand_train).sum())
    assert c["units_in_spike_months_uncapped"] - c["units_in_spike_months_capped"] == pytest.approx(c["units_capped_out"])
    assert c["scenario_total_mean_units"] - c["baseline_total_mean_units"] == pytest.approx(c["change_units"])
    assert c["change_pct"] == pytest.approx(100 * c["change_units"] / c["baseline_total_mean_units"])
    assert c["change_pct"] != 0 and abs(c["change_pct"]) < 5


def test_lost_row_vs_zero_matches_sensitivity(S):
    z = S["open_items"]["lost_row_vs_zero"]
    s24 = S["sensitivity"]["scenarios"]["2.4"]
    assert z["cells"] == s24["cells_changed"]
    assert z["total_mean_units_imputed"] == pytest.approx(s24["baseline_total_mean_units"])
    assert z["total_mean_units_zero"] == pytest.approx(s24["scenario_total_mean_units"])
    assert z["change_units"] == pytest.approx(z["total_mean_units_zero"] - z["total_mean_units_imputed"])
    assert z["change_units"] < 0 and z["units_imputed_total"] > 0


def test_stockout_months_missing():
    m = json.load(open(REV / "data_summary.json"))["open_items"]["stockout_months_missing"]
    assert m["rows_prior_month_missing_in_file"] >= 64
    assert m["rows_prior_month_missing_in_file"] <= m["rows_with_carried_in"]
    assert 0 < m["carried_in_units_in_those_rows"] <= m["carried_in_units_total"]
    d = pd.read_parquet(REV / "data_open_stockout_missing.parquet")
    assert len(d) == m["rows_prior_month_missing_in_file"] and (d.Carried_In_Units > 0).all() and not d.prior_in_file.any()
    assert d.Carried_In_Units.sum() == pytest.approx(m["carried_in_units_in_those_rows"])
    assert len(m["examples"]) >= 5


def test_unlisted_ela_estimate(S):
    u = S["open_items"]["unlisted_ela_estimate"]
    v = json.load(open(OUT / "unconstrained_validation.json"))
    assert u["units"] == pytest.approx(v["lost_demand_units"]["estimated_unlisted_months"])
    assert round(u["units"]) == 23284
    assert u["rows"] == v["unlisted_constrained_rows"]
    assert u["listed_rows_among_these_series_months"] == 0 and u["testable"] is False
    assert u["extension_overall_wape"] > 2 * u["validation_row_wape_on_hidden_listed_rows"]
    assert u["extension_rows"] == S["stockout_segments"]["extension_rows"]


def test_off_phase_lost_rows():
    o = json.load(open(REV / "data_summary.json"))["open_items"]["off_phase_lost_rows"]
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    lost = panel[panel.month_status == "lost_row"]
    assert o["lost_rows"] == len(lost)
    assert o["off_phase_rows"] == int((~lost.in_phase).sum())
    assert o["off_phase_units_imputed"] == pytest.approx(lost[~lost.in_phase].demand_filled.sum())
    assert 2000 < o["off_phase_units_imputed"] < 3500 and "causal" in o["why_not_changed"]


def test_recoverable_regions(S):
    r = S["open_items"]["recoverable_regions"]
    un = pd.read_parquet(CLEAN / "sales_unresolved.parquet")
    d = pd.read_parquet(REV / "data_open_recoverable_regions.parquet")
    assert r["unresolved_rows"] == len(un) and r["rows_with_unique_series_by_sku_customer_channel"] == len(d) == 14
    assert r["units"] == pytest.approx(un.Units_Sold.sum()) == pytest.approx(d.units.sum())
    assert r["rows_before_series_start"] + r["rows_after_series_end"] + r["rows_inside_span_with_row_already_present"] <= len(d)
    assert r["series_gap_at_end_matched_by_an_unresolved_row_computed_here"] == 5
    assert r["series_gap_at_end_matched_by_an_unresolved_row_computed_here"] <= r["series_gap_at_end_register_rows"]
    assert r["series_gap_at_end_labelled_recoverable_in_register"] in (0, 5)   # 0 before the relabel in anomalies.py, 5 after


def test_europe_oem_price(S):
    e = S["open_items"]["europe_oem_price"]
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    q = panel[panel.price_flag.str.startswith("x0.89", na=False)]
    assert e["rows_in_audit_log"] == e["rows_in_panel_with_flag"] == len(q) == 498
    assert e["revenue_difference_usd"] == pytest.approx(e["revenue_at_list_price_usd"] - e["revenue_recorded_usd"])
    assert e["revenue_difference_usd"] > 0 and e["recorded_over_list"] == pytest.approx(0.89, abs=0.005)
    assert e["units_changed"] == 0 and "D06" in e["rule"] and "T11" in e["rule"]
