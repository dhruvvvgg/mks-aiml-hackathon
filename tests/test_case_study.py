"""The worked case study: files exist, the chosen series meets the selection rule, and every number in
docs/CASE_STUDY.md is a number stored in outputs/review/case_study.json."""
import json
import re

import pandas as pd
import pytest

from celeris import case_study
from celeris.paths import CLEAN, DOCS, OUT

CASE = OUT / "review" / "case_study.json"
DOC = DOCS / "CASE_STUDY.md"
WALK = DOCS / "WALKTHROUGH.md"

pytestmark = pytest.mark.skipif(not CASE.exists(), reason="run `python -m celeris.report` first")


@pytest.fixture(scope="module")
def case():
    return json.load(open(CASE))


def test_files_exist():
    assert CASE.exists() and DOC.exists() and WALK.exists()


def test_selected_series_meets_the_rule(case):
    c, s = case["constants"], case["series"]
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    ps = panel[(panel.SKU_ID == s["sku"]) & (panel.Region == s["region"])].sort_values("Date")
    last = panel.Date.max()
    assert ps.Date.max() == last
    assert int(ps.cycle_k.iloc[-1]) in c["cycle_ks"]
    months = case_study._months_back(last, c["window_months"])
    w = ps[ps.Date.isin(months)]
    assert w.demand_flag.isin(case_study.STOCKOUT).sum() >= 1
    assert w.demand.sum() >= c["min_units"]
    fc = pd.read_parquet(OUT / "forecast_full.parquet")
    f = fc[(fc.SKU_ID == s["sku"]) & (fc.Region == s["region"])]
    assert len(f) and (f.series_status == "active").all()
    bt = pd.read_parquet(OUT / "backtest_predictions.parquet")
    assert bt[(bt.SKU_ID == s["sku"]) & (bt.Region == s["region"])].origin.nunique() == c["backtest_origins"]


def test_selection_is_the_top_ranked_candidate(case):
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    fc = pd.read_parquet(OUT / "forecast_full.parquet")
    bt = pd.read_parquet(OUT / "backtest_predictions.parquet")
    ranked, funnel, _ = case_study.select(panel, fc, bt)
    top = ranked.iloc[0]
    assert (top.SKU_ID, top.Region) == (case["series"]["sku"], case["series"]["region"])
    assert funnel == case["rule"]["funnel"]
    # nothing else in the ranking beats it on the rule's own key
    assert (ranked.unshipped_units <= top.unshipped_units).all()


def test_history_table_equals_the_panel(case):
    s = case["series"]
    panel = pd.read_parquet(CLEAN / "demand_panel.parquet")
    ps = panel[(panel.SKU_ID == s["sku"]) & (panel.Region == s["region"])].set_index("Date")
    assert len(case["history"]) == case["constants"]["window_months"]
    for r in case["history"]:
        assert r["shipments"] == ps.at[r["Date"], "Units_Sold"]
        assert r["demand"] == ps.at[r["Date"], "demand"]


def test_forecast_rows_equal_forecast_full(case):
    s = case["series"]
    fc = pd.read_parquet(OUT / "forecast_full.parquet")
    f = fc[(fc.SKU_ID == s["sku"]) & (fc.Region == s["region"])].set_index("Date")
    assert len(case["forecast_rows"]) == len(f)
    for r in case["forecast_rows"]:
        assert r["p50"] == pytest.approx(f.at[r["Date"], "p50"])
        assert r["p10"] <= r["p50"] <= r["p90"]


def _numbers(obj, out):
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers(v, out)


def _stored_numbers(case):
    nums: set[float] = set()
    _numbers(case, nums)
    # counts that are derived in the text from stored lists
    nums.update({float(len(case["forecast_rows"])), float(len(case["history"])), float(len(case["stockouts"]))})
    return nums


def _matches(token: str, nums: set[float]) -> bool:
    t = token.replace(",", "")
    pct = t.endswith("%")
    t = t.rstrip("%")
    dec = len(t.split(".")[1]) if "." in t else 0
    v = abs(float(t))
    for n in nums:
        cand = n * 100 if pct else n
        if round(cand, dec) == pytest.approx(v, abs=10 ** -(dec + 1) / 2 * 0.999):
            return True
        if pct and round(n, dec) == pytest.approx(v):  # a percentage already stored as a percentage
            return True
    return False


def test_every_number_in_the_doc_is_in_the_json(case):
    text = DOC.read_text()
    text = re.sub(r"`[^`]*`", " ", text)                       # code spans and file names
    text = re.sub(r"\b\d{4}-\d{2}\b", " ", text)               # months
    text = re.sub(r"\b[A-Z]{3}-\d{3}\b", " ", text)            # SKU ids
    text = re.sub(r"\bP\d+\b", " ", text)                      # P10 / P50 / P90
    text = re.sub(r"\bpinball\b|\bEV-\d+\b", " ", text)
    nums = _stored_numbers(case)
    tokens = re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?%?", text)
    assert tokens, "no numbers found in the doc"
    missing = sorted({t for t in tokens if not _matches(t, nums)})
    assert not missing, f"numbers in CASE_STUDY.md not found in case_study.json: {missing}"


def test_render_is_reproducible(case, tmp_path, monkeypatch):
    before = DOC.read_text()
    case_study.render()
    assert DOC.read_text() == before
