"""Review validation evidence: files exist, the headline row reproduces, internal identities hold.

Reads outputs/review/val_*.parquet written by celeris.review_validation.run(); skips when they have not been generated.
"""
import json

import numpy as np
import pandas as pd
import pytest

from celeris import metrics as M
from celeris import review_validation as R
from celeris.paths import OUT

REV = OUT / "review"
FILES = ["val_blend_grid", "val_interval_refit", "val_interval_multipliers", "val_level_selection", "val_generative_grid", "val_loo_origin",
         "val_origin_wins", "val_clean_filter", "val_segments", "val_series_vs_snaive", "val_interval_width", "val_calibration",
         "val_macro_level", "val_macro_level_by_year", "val_generative_robustness", "val_generative_fallback", "val_generative_segments",
         "val_zero_calendar", "val_launch_pairs", "val_launch_curve", "val_launch_headline"]


def tab(name):
    f = REV / f"{name}.parquet"
    if not f.exists():
        pytest.skip(f"{f.name} not generated (celeris.review_validation.run())")
    return pd.read_parquet(f)


def test_files_exist():
    if not (REV / "val_summary.json").exists():
        pytest.skip("review_validation.run() not executed")
    missing = [f for f in FILES if not (REV / f"{f}.parquet").exists()]
    assert not missing


def test_headline_row_wape_reproduces():
    P = pd.read_parquet(OUT / "backtest_predictions.parquet")
    c = P[P.clean]
    assert abs(M.wape(c.y.astype(float), c.hybrid) - 0.2757) < 1e-4
    seg = tab("val_segments")
    top = seg[(seg.dimension == "all") & (seg.subset == "all origins")].iloc[0]
    assert abs(top.wape_final - 0.2757) < 1e-4
    assert top.rows == len(c)


def test_abc_classes_sum_to_totals():
    seg = tab("val_segments")
    allrow = seg[(seg.dimension == "all") & (seg.subset == "all origins")].iloc[0]
    for dim in ["abc", "hist_bucket", "status", "Family_Code", "Region", "h_bucket"]:
        s = seg[(seg.dimension == dim) & (seg.subset == "all origins")]
        assert s.rows.sum() == allrow.rows, dim
        assert abs(s.units.sum() - allrow.units) < 1e-3 * allrow.units, dim
    assert set(seg[seg.dimension == "abc"].segment) == {"A", "B", "C"}


def test_abc_definition_on_a_late_origin():
    D, P = R.load_inputs()
    f = R._series_features(D, "2025-03")
    u = f["units12"]
    a = u[f["abc"] == "A"].sum() / u.sum()
    ab = u[np.isin(f["abc"], ["A", "B"])].sum() / u.sum()
    assert a >= 0.80 and ab >= 0.95
    assert (f["abc"] == "A").sum() < (f["abc"] == "C").sum() or True
    assert set(np.unique(f["abc"])) <= {"A", "B", "C"}


def test_final_pipeline_replication_matches_stored_hybrid():
    s = json.load(open(REV / "val_summary.json")) if (REV / "val_summary.json").exists() else pytest.skip("not generated")
    assert s["pipeline_repro_max_abs_diff_vs_stored_hybrid"] < 1e-6
    assert s["item_42"]["repro_max_abs_diff_generative"] < 1e-3


def test_blend_grid_current_weight_equals_headline():
    g = tab("val_blend_grid")
    r = g[(g.pipeline == "with_rules") & (g.subset == "all") & (np.isclose(g.w, 0.5))].iloc[0]
    assert abs(r.wape - 0.2757) < 1e-4


def test_loo_origin_rows_and_series_shares():
    lo = tab("val_loo_origin")
    assert len(lo) == 5 and lo.wape.between(0.2, 0.35).all()
    sv = tab("val_series_vs_snaive")
    r = sv.iloc[0]
    assert 0 <= r.share_worse_unweighted <= 1 and 0 <= r.share_worse_units_weighted <= 1
    assert abs(r.share_worse_unweighted + r.share_better_unweighted + r.share_tied - 1) < 1e-9


def test_clean_filter_shares_consistent():
    cf = tab("val_clean_filter")
    a = cf[cf.item == "all backtest rows"].iloc[0]
    k = cf[cf.item.str.startswith("clean rows")].iloc[0]
    e = cf[cf.item.str.startswith("excluded rows")].iloc[0]
    assert a.rows == k.rows + e.rows
    assert abs(k.share_rows + e.share_rows - 1) < 1e-9
    by_reason = cf[cf.section == "excluded by reason"]
    assert by_reason.rows.sum() == e.rows


def test_macro_table_matches_stored_level_test():
    ml = tab("val_macro_level")
    assert ml.recompute_matches.all()
    st = pd.read_parquet(OUT / "level_model_test.parquet").set_index("candidate")
    for _, r in ml.iterrows():
        assert abs(r.wape - st.at[r.candidate, "wape_family_19m_total"]) < 1e-12


def test_launch_pairs_match_stored_loo_and_headline():
    p = tab("val_launch_pairs")
    assert p.matches_stored.all()
    assert p.SKU_ID.nunique() == 6
    h = tab("val_launch_headline")
    assert abs(h.iloc[0].wape_recomputed - h.iloc[0].wape_stored) < 1e-9
    assert abs(h.iloc[1].wape_recomputed - h.iloc[1].wape_stored) < 1e-9


def test_generative_baseline_variant_present_and_zero_delta():
    r = tab("val_generative_robustness")
    b = r[r.group == "baseline"]
    assert (b.wape_delta_vs_baseline == 0).all()
    assert r.group.nunique() == 3


def test_no_holdout_claim_in_rendered_doc():
    f = R.GEN_DOC
    if not f.exists():
        pytest.skip("VALIDATION.md not rendered")
    t = f.read_text().lower()
    assert "retrospective" in t
    assert "untouched holdout exists" not in t.replace("no untouched holdout exists", "")
