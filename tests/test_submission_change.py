"""The D64 / D65 fix pass may change the submission only on EV parts (the EV hold no longer fires) and on
predecessor rows whose run-down share no longer applies (successor not forecast). Every other row must
equal the submission before the change (tests/fixtures/submission_before_d64.csv)."""
from pathlib import Path

import pandas as pd
import pytest

from celeris.paths import OUT, ROOT

FIX = Path(__file__).parent / "fixtures" / "submission_before_d64.csv"
KEY = ["Date", "SKU_ID", "Region"]


def test_only_ev_and_rundown_rows_change():
    if not (ROOT / "submission.csv").exists() or not (OUT / "forecast_full.parquet").exists():
        pytest.skip("pipeline not run")
    old = pd.read_csv(FIX)
    new = pd.read_csv(ROOT / "submission.csv")
    f = pd.read_parquet(OUT / "forecast_full.parquet", columns=KEY + ["Powertrain_Application"])
    m = old.merge(new, on=KEY, suffixes=("_old", "_new")).merge(f, on=KEY)
    assert len(m) == len(old) == len(new)
    changed = m.Units_Sold_Forecast_old != m.Units_Sold_Forecast_new
    # predecessors of SKUs that are replaced in the master but whose successor has no test rows
    from celeris.paths import CLEAN
    master = pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    test_skus = set(pd.read_parquet(CLEAN / "test_clean.parquet").SKU_ID)
    rep = master[master.Replaces_SKU.notna()]
    no_succ = set(rep.loc[~rep.SKU_ID.isin(test_skus), "Replaces_SKU"])
    allowed = (m.Powertrain_Application == "EV") | m.SKU_ID.isin(no_succ)
    assert not (changed & ~allowed).any(), m[changed & ~allowed].head()
