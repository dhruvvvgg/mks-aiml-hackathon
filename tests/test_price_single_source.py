"""The 2023 December / January price-rise effect has one source (price_effects.py).

Every output that reports it must carry the same value.
"""
import json
import re

import numpy as np
import pandas as pd
import pytest

from celeris.paths import OUT

F_OV = OUT / "price_effects_overall.parquet"
F_JS = OUT / "price_effects.json"
F_PF = OUT / "price_pullforward.parquet"
F_INS = OUT / "insights.json"

pytestmark = pytest.mark.skipif(not all(f.exists() for f in (F_OV, F_JS, F_PF, F_INS)),
                                reason="price/insights outputs not built")

TOL = 1e-9


@pytest.fixture(scope="module")
def canon():
    r = pd.read_parquet(F_OV).set_index("increase_year").loc[2023]
    return float(r.dec_excess), float(r.jan_excess)


def pct(x):
    return float(np.expm1(x))


def test_pullforward_parquet_equals_canonical(canon):
    pf = pd.read_parquet(F_PF).set_index("increase_year")
    assert abs(pf.loc[2023, "dec_excess_vs_typical"] - canon[0]) < TOL
    assert abs(pf.loc[2023, "jan_excess_vs_typical"] - canon[1]) < TOL
    assert abs(pf.loc[2023, "dec_excess_pct"] - pct(canon[0])) < TOL
    assert abs(pf.loc[2023, "jan_excess_pct"] - pct(canon[1])) < TOL


def test_pullforward_all_years_equal_overall():
    ov = pd.read_parquet(F_OV).set_index("increase_year")
    pf = pd.read_parquet(F_PF).set_index("increase_year")
    assert list(pf.index) == list(ov.index)
    assert (pf.dec_excess_vs_typical - ov.dec_excess).abs().max() < TOL
    assert (pf.jan_excess_vs_typical - ov.jan_excess).abs().max() < TOL
    assert (pf.dec_excess_pct - np.expm1(ov.dec_excess)).abs().max() < TOL
    assert (pf.jan_excess_pct - np.expm1(ov.jan_excess)).abs().max() < TOL
    assert (pf.increase_pct == ov.increase_pct).all()


def test_price_effects_json_stored_fields(canon):
    js = json.load(open(F_JS))
    assert abs(js["year_2023"]["dec_excess"] - canon[0]) < TOL
    assert abs(js["year_2023"]["jan_excess"] - canon[1]) < TOL
    assert abs(js["outlier_2023"]["observed"] - canon[0]) < TOL
    assert abs(js["year_2023"]["dec_excess_pct"] - pct(canon[0])) < TOL
    assert abs(js["year_2023"]["jan_excess_pct"] - pct(canon[1])) < TOL


def test_price_effects_conclusion_text(canon):
    txt = json.load(open(F_JS))["conclusion"]
    dec = float(re.search(r"December percent change of ([+-][\d.]+)%", txt).group(1))
    jan = float(re.search(r"January change of ([+-][\d.]+)%", txt).group(1))
    assert abs(dec - round(pct(canon[0]) * 100, 1)) < 1e-9
    assert abs(jan - round(pct(canon[1]) * 100, 1)) < 1e-9


def test_insights_json_equals_canonical(canon):
    ins = json.load(open(F_INS))
    row = next(r for r in ins["price_pullforward"] if r["increase_year"] == 2023)
    assert abs(row["dec_excess_vs_typical"] - canon[0]) < TOL
    assert abs(row["jan_excess_vs_typical"] - canon[1]) < TOL
    assert abs(row["dec_excess_pct"] - pct(canon[0])) < TOL
    assert abs(row["jan_excess_pct"] - pct(canon[1])) < TOL
    txt = ins["price_effect_conclusion"]
    assert txt == json.load(open(F_JS))["conclusion"]
    dec = float(re.search(r"December percent change of ([+-][\d.]+)%", txt).group(1))
    assert abs(dec - round(pct(canon[0]) * 100, 1)) < 1e-9


def test_drivers_summary_has_no_second_estimate():
    drv = json.load(open(OUT / "drivers_summary.json"))
    assert "price_pullforward" not in drv
