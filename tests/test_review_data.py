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
