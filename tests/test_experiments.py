"""Experiment tables in outputs/experiments/: tidy schema, no missing values, and the figures the docs quote.

The tables are written by the scripts in experiments/ (see experiments/run_all.py). The quoted-figure
tests read the stored tables; they do not rerun anything. They skip when a table has not been generated.
"""
import numpy as np
import pandas as pd
import pytest

from celeris import experiments_report as R
from celeris.paths import OUT

EXP = OUT / "experiments"
COLUMNS = ["experiment", "approach", "variant", "origin", "metric", "value", "source"]
TABLES = ["discovery_stats", "launch_loo", "level_models", "generative_variants", "generative_grid", "twopart",
          "temporal_aggregation", "segment_ensembles", "feature_ablations", "reconciliation", "ev_variants"]
SOURCES = {"rerun", "converted from sprint 3 run"}


def table(name):
    f = EXP / f"{name}.parquet"
    if not f.exists():
        pytest.skip(f"{f.name} not generated (python -m experiments.run_all)")
    return pd.read_parquet(f)


def g(df, variant, metric, origin="all", approach=None):
    v = R.get(df, variant, metric, origin, approach)
    assert v == v, f"missing {variant} / {metric} / {origin}"
    return v


@pytest.mark.parametrize("name", TABLES)
def test_tidy_schema_and_no_missing_values(name):
    t = table(name)
    assert list(t.columns) == COLUMNS
    assert len(t) > 0
    assert (t.experiment == name).all()
    assert t.value.notna().all() and np.isfinite(t.value).all()
    for c in ["approach", "variant", "origin", "metric"]:
        assert t[c].notna().all() and (t[c].astype(str).str.len() > 0).all()
    assert set(t.source) <= SOURCES
    assert not t.duplicated(["approach", "variant", "origin", "metric"]).any()


@pytest.mark.parametrize("name", TABLES)
def test_report_section_exists_for_every_table(name):
    assert any(s[0] == name for s in R.SECTIONS)


def test_reference_models_agree_across_tables():
    """The hybrid row WAPE is the same number in every scorecard table."""
    vals = {n: g(table(n), "hybrid", "row_wape") for n in ["twopart", "temporal_aggregation", "generative_variants", "ev_variants"]}
    assert max(vals.values()) - min(vals.values()) < 1e-9
    assert round(vals["twopart"], 4) == 0.2819


# ---- two-part model (D48, SPRINT3_REPORT)
def test_twopart_figures():
    t = table("twopart")
    best = t[(t.approach == "two-part model") & (t.metric == "row_wape") & (t.origin == "all")]
    assert round(best.value.min(), 3) == 0.283
    assert round(g(t, "med_l1log_rs", "row_wape"), 4) == 0.2833
    assert round(g(t, "med_l1log_rs", "order_balanced_acc"), 3) == 0.990
    assert round(g(t, "med_gamma_rs", "order_balanced_acc"), 3) == 0.990
    cov = [g(t, v, "coverage_80") for v in ["ev_gamma_rs", "ev_l1log_rs"]]
    assert 0.775 < min(cov) and max(cov) < 0.795        # "quantiles 0.78-0.79"
    assert (best.value >= g(t, "hybrid", "row_wape") - 1e-12).all()   # none beats the hybrid


# ---- temporal aggregation (D49)
def test_temporal_aggregation_figures():
    t = table("temporal_aggregation")
    assert round(g(t, "adida_q_mask_ses", "row_wape"), 3) == 0.319
    assert round(g(t, "tsb_tuned", "row_wape"), 3) == 0.496
    assert round(g(t, "imapa", "row_wape"), 3) == 0.503
    assert round(g(t, "cycle", "row_wape"), 3) == 0.334
    assert round(g(t, "hybrid", "row_wape"), 3) == 0.282
    mask = [g(t, v, "row_wape") for v in t.variant.unique() if "_mask_" in v and "rfsi" not in v and not v.endswith("_resc")]
    assert 0.005 <= max(mask) - min(mask) <= 0.02       # aggregation level moves WAPE by about 0.005-0.01


# ---- segment ensembles (D50)
def test_segment_ensembles_figures():
    t = table("segment_ensembles")
    seg = ["global", "seg_cyc_k", "seg_intermittency", "seg_Region", "seg_Powertrain"]
    late = [g(t, v, "row_wape", "late") for v in seg]
    assert round(min(late), 4) == 0.2783 and round(max(late), 4) == 0.2791
    assert round(g(t, "equal2_final", "row_wape", "late"), 4) == 0.2779
    for v in seg:
        assert g(t, v, "row_wape", "2024-10") > g(t, "equal2_final", "row_wape", "2024-10")
        assert g(t, v, "row_wape", "2025-03") > g(t, "equal2_final", "row_wape", "2025-03")
        assert g(t, v, "beats_equal_weights_on_both_origins", "late") == 0.0


# ---- feature ablations (D46, D51)
def test_feature_ablation_figures():
    t = table("feature_ablations")
    A, B = "LightGBM alone (sprint 2 path)", "inside the final ensemble"
    assert round(g(t, "phase", "d_row_wape", "all", A), 4) == -0.0021
    assert round(g(t, "phase", "d_row_wape", "all", B), 4) == -0.0006
    assert g(t, "phase", "d_wape_month_total", "all", A) > 0            # month-total WAPE worse
    assert round(g(t, "seed8", "d_row_wape", "all", A), 4) == 0.0003    # noise reference
    assert abs(g(t, "oneoff", "d_row_wape", "all", A)) < 0.0005        # within seed noise
    assert round(g(t, "ev", "d_row_wape", "screen", A), 4) == 0.0065
    assert g(t, "noprice", "d_row_wape", "screen", A) > 0.0005          # worse
    feat = ["phase", "hier", "oneoff", "ordstats", "maclag", "poisson"]
    best_in_ensemble = min(g(t, v, "d_row_wape", "all" if v in ("phase", "hier", "oneoff") else "screen", B) for v in feat)
    assert round(best_in_ensemble, 4) == -0.0006                        # "at most -0.0006 inside the ensemble"


# ---- reconciliation (D37, D52)
def test_reconciliation_figures():
    t = table("reconciliation")
    base = "final_ensemble|"
    bu = g(t, base + "bottom_up", "row_wape")
    assert round(bu, 4) == 0.2757
    rec = [v for v in t.variant.unique() if v.startswith(base + "wls")]
    assert min(g(t, v, "row_wape") for v in rec) >= bu - 1e-4            # no row gain
    assert round(min(g(t, v, "row_wape") for v in rec), 4) == 0.2757
    gain = max(bu_m - g(t, v, m) for v in rec for m in ["wape_month_total", "wape_month_family", "wape_month_region", "wape_month_family_region"]
               for bu_m in [g(t, base + "bottom_up", m)])
    assert round(gain, 4) == 0.0008
    clip = [g(t, v, "rows_clipped") for v in rec]
    assert 12000 <= min(clip) and max(clip) <= 27000


# ---- EV (D46)
def test_ev_figures():
    t = table("ev_variants")
    assert round(g(t, "lgb|family_x_evgroup", "row_wape") - g(t, "lgb|family", "row_wape"), 3) == 0.006
    assert round(g(t, "cycle", "ev_bias", "2023-04"), 2) == -0.48
    assert round(g(t, "cycle", "ev_bias", "2025-03"), 2) == -0.01
    assert round(g(t, "lgb|family", "ev_bias", "2025-03"), 2) == 0.41


# ---- level models (D43)
def test_level_model_figures():
    t = table("level_models")
    fr = t[t.approach == "family x region"]
    assert round(g(fr, "avg_cycle_snaive", "wape", "choose"), 3) == 0.146
    assert round(g(fr, "cycle", "wape", "choose"), 3) == 0.179
    assert round(g(fr, "avg_cycle_snaive", "wape", "test"), 3) == 0.062
    assert round(g(fr, "cycle", "wape", "test"), 3) == 0.055
    ch = fr[(fr.metric == "wape") & (fr.origin == "choose")]
    assert ch.loc[ch.value.idxmin()].variant == "avg_cycle_snaive"       # winner on the choice period
    growth = [v for v in fr.variant.unique() if "growth" in v]
    assert all(g(fr, v, "wape", "test") > g(fr, "cycle", "wape", "test") for v in growth)


# ---- generative model (D45)
def test_generative_figures():
    t = table("generative_variants")
    assert round(g(t, "trend_seed11|mean_rs", "row_wape"), 3) == 0.280
    assert round(g(t, "chosen_seed7|avg_hybrid(mean_rs)", "row_wape"), 3) == 0.276
    for o in ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]:
        assert g(t, "chosen_seed7|avg_hybrid(mean_rs)", "row_wape", o) < g(t, "hybrid", "row_wape", o)


# ---- launch levels (D33, D44)
def test_launch_figures():
    t = table("launch_loo")
    lo = t[t.approach == "leave-one-pair-out"]
    assert round(g(lo, "selected level", "wape"), 3) == 0.522
    assert round(g(lo, "selected level", "bias"), 3) == 0.120
    assert g(lo, "selected level", "folds_choosing_blend") == 6 and g(lo, "selected level", "folds") == 6
    pp = t[t.approach == "per pair"]
    assert round(g(pp, "blend range", "bias_min"), 2) == -0.17
    assert round(g(pp, "blend range", "bias_max"), 2) == 0.58
    pooled = t[t.approach == "pooled, six pairs"]
    assert round(g(pooled, "reference_level", "wape"), 3) == 0.558
    assert round(g(pooled, "predecessor_level", "bias"), 3) == 0.059


# ---- data facts
def test_discovery_figures():
    t = table("discovery_stats")
    cyc = t[t.approach == "order cycles (latest regime per series)"]
    assert g(cyc, "monthly (k=1)", "n_series") == 2297
    assert g(cyc, "every 2nd month (k=2)", "n_series") == 296
    assert g(cyc, "every 3rd month, one slot", "n_series") == 242
    assert g(cyc, "every 3rd month, two slots (two on, one off)", "n_series") == 230
    sl = t[t.approach == "order slots"]
    assert round(g(sl, "expected slot months", "order_rate"), 2) == 0.97
    assert g(sl, "months outside the slots", "n_with_order") == 54
    cl = t[t.approach == "closure months (monthly series)"]
    v = "calendar month at zero in >= 80% of years, >= 4 years observed"
    assert g(cl, v, "n_series") == 724
    assert 0.30 < g(cl, v, "share_of_monthly_series") < 0.34            # "a third close completely"
    la = t[t.approach == "lost accounts"]
    v = "the 16 lost-account series, 3-19 zero months at the origin"
    assert g(la, v, "origin_series_cases") == 155
    assert g(la, v, "series_with_cases") == 16
    assert g(la, v, "cases_with_order_in_next_19_months") == 0
    assert g(la, "all series, 6-19 zero months at the origin", "series_that_resumed") == 0
    rp = t[t.approach == "replacement volume"]
    assert round(g(rp, "six past replacements", "ratio_min"), 2) == 0.51
    assert round(g(rp, "six past replacements", "ratio_max"), 2) == 1.69
    ev = t[t.approach == "EV same-store growth, 12 months before the origin"]
    assert round(g(ev, "backtest origins", "min_growth"), 2) == 0.63
    assert round(g(ev, "forecast origin 2026-10", "ev_same_store_growth_12m", "forecast"), 3) == -0.037
    fc = t[t.approach == "EV forecast against the 19 months 2024-11..2026-05"]
    assert round(g(fc, "with the regime switch (published forecast)", "ev_change"), 3) == 0.046


def test_render_writes_one_section_per_table(tmp_path):
    if not all((EXP / f"{n}.parquet").exists() for n in TABLES):
        pytest.skip("experiment tables not generated")
    p = R.render(tmp_path / "EXPERIMENTS.md")
    text = p.read_text()
    for name, title, _, _ in R.SECTIONS:
        assert f"## {title}" in text
    assert "nan" not in text.lower().replace("finance", "")      # no missing values printed
