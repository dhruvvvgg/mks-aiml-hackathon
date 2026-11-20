"""Checks on pipeline outputs: submission format, lifecycle rules, hierarchy, loaders."""
import json

import numpy as np
import pandas as pd
import pytest

from celeris.paths import CLEAN, OUT, ROOT, RAW

SUB = ROOT / "submission.csv"
needs_sub = pytest.mark.skipif(not SUB.exists(), reason="forecast not run")


@pytest.fixture(scope="module")
def sub():
    return pd.read_csv(SUB, dtype={"Date": str})


@pytest.fixture(scope="module")
def test_keys():
    return pd.read_csv(RAW / "test.csv", dtype=str)[["Date", "SKU_ID", "Region"]]


@needs_sub
def test_submission_shape_and_keys(sub, test_keys):
    assert list(sub.columns) == ["Date", "SKU_ID", "Region", "Units_Sold_Forecast"]
    assert len(sub) == 58219 == len(test_keys)
    a = set(map(tuple, sub[["Date", "SKU_ID", "Region"]].to_numpy()))
    b = set(map(tuple, test_keys.to_numpy()))
    assert a == b
    assert not sub.duplicated(["Date", "SKU_ID", "Region"]).any()


@needs_sub
def test_submission_values(sub):
    v = sub.Units_Sold_Forecast
    assert v.notna().all()
    assert pd.api.types.is_integer_dtype(v)
    assert (v >= 0).all()


@needs_sub
def test_no_sales_after_eol_or_before_launch(sub):
    m = pd.read_csv(RAW / "sku_master.csv", dtype=str, keep_default_na=False).set_index("SKU_ID")
    eol = sub.SKU_ID.map(m.EOL_Date).replace("", np.nan)
    launch = sub.SKU_ID.map(m.Launch_Date)
    after = eol.notna() & (sub.Date > eol)
    before = sub.Date < launch
    assert after.sum() == 156
    assert (sub.loc[after | before, "Units_Sold_Forecast"] == 0).all()


@needs_sub
def test_forecast_full_and_hierarchy_coherent(sub):
    f = pd.read_parquet(OUT / "forecast_full.parquet")
    assert len(f) == len(sub)
    assert (f.p10 <= f.p50 + 1e-9).all() and (f.p50 <= f.p90 + 1e-9).all()
    h = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    tot = h[h.level == "total"].set_index("Date").p50
    for lvl in h.level.unique():
        s = h[h.level == lvl].groupby("Date").p50.sum()
        assert np.allclose(s.reindex(tot.index).to_numpy(), tot.to_numpy())
    assert np.isclose(f.point_forecast.sum(), tot.sum())
    chk = json.load(open(OUT / "forecast_checks.json"))
    assert chk["coherent"]


@pytest.mark.skipif(not (OUT / "backtest_metrics.parquet").exists(), reason="backtest not run")
def test_dashboard_inputs_load():
    """Smoke test of every file the dashboard sprint will read."""
    for p in [CLEAN / "sales_clean.parquet", CLEAN / "demand_panel.parquet", OUT / "anomaly_register.parquet",
              OUT / "backtest_metrics.parquet", OUT / "backtest_segments.parquet", OUT / "leadlag_long.parquet",
              OUT / "leadlag_table.parquet", OUT / "event_effects.parquet", OUT / "order_cycles.parquet"]:
        df = pd.read_parquet(p)
        assert len(df) > 0, p
    json.load(open(OUT / "data_quality_report.json"))
