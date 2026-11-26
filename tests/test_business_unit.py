"""One Business_Unit per SKU across the master, sales, panel and test, and one per family."""
import pandas as pd
import pytest

from celeris.paths import CLEAN

FILES = {"master": "sku_master_clean.parquet", "sales": "sales_clean.parquet",
         "panel": "demand_panel.parquet", "test": "test_clean.parquet"}


@pytest.fixture(scope="module")
def tables():
    out = {}
    for k, f in FILES.items():
        if not (CLEAN / f).exists():
            pytest.skip("pipeline not run")
        out[k] = pd.read_parquet(CLEAN / f, columns=["SKU_ID", "Business_Unit"])
    return out


def test_one_unit_per_sku_everywhere(tables):
    allr = pd.concat([t.assign(src=k) for k, t in tables.items()], ignore_index=True)
    n = allr.dropna().groupby("SKU_ID").Business_Unit.nunique()
    assert (n == 1).all(), n[n > 1].index.tolist()


def test_one_unit_per_family(tables):
    m = tables["master"]
    assert (m.groupby(m.SKU_ID.str[:3]).Business_Unit.nunique() == 1).all()
