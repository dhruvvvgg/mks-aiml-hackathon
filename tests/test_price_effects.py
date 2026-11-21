"""Checks on the January price-increase analysis outputs."""
import json

import pandas as pd
import pytest

from celeris.paths import OUT

F_OV = OUT / "price_effects_overall.parquet"
F_SEG = OUT / "price_effects_segments.parquet"
F_JS = OUT / "price_effects.json"

pytestmark = pytest.mark.skipif(not (F_OV.exists() and F_SEG.exists() and F_JS.exists()),
                                reason="price_effects not run")


@pytest.fixture(scope="module")
def ov():
    return pd.read_parquet(F_OV).set_index("increase_year")


def test_files_and_one_row_per_year(ov):
    assert F_SEG.exists() and F_JS.exists()
    assert list(ov.index) == list(range(2020, 2027))
    assert ov.index.is_unique
    assert ov.announced.sum() == 1 and ov.loc[2023, "announced"]


def test_2023_pull_forward(ov):
    assert ov.loc[2023, "dec_excess"] > 0.1
    assert ov.loc[2023, "dec_p_placebo"] < 0.05


def test_unannounced_recent_years_flat(ov):
    assert (ov.loc[2024:2026, "dec_excess"].abs() < 0.05).all()


def test_json_contents():
    j = json.loads(F_JS.read_text())
    assert j["placebo_sd"]["all"] > 0
    lo, hi = j["pooled_2024_2026"]["ci95"]
    assert lo < j["pooled_2024_2026"]["mean_dec_excess"] < hi
    assert isinstance(j["conclusion"], str) and j["conclusion"]
