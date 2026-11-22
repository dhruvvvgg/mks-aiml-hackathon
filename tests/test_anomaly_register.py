"""Anomaly register: phase-shift entries are real shifts; recoverable gap entries match sales_unresolved."""
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "outputs" / "anomaly_register.parquet"
CYC = ROOT / "outputs" / "order_cycles.parquet"
UNRES = ROOT / "data" / "clean" / "sales_unresolved.parquet"

pytestmark = pytest.mark.skipif(not (REG.exists() and CYC.exists() and UNRES.exists()),
                                reason="run `python -m celeris.run anomalies` first")

EXPECTED_COUNTS = json.loads(r'''{"stockout (listed)": 5830, "duplicate load / restatement": 3682, "missing units": 3164, "stockout (estimated, unlisted)": 1925, "price error": 1792, "revenue error": 1421, "backorder carried in": 1048, "lost row": 925, "unit scale error": 753, "missing region": 723, "sign error": 491, "one-off order": 451, "lost row (ERP migration)": 383, "ordering-cycle change": 125, "level shift": 114, "units contradict stockout file": 37, "date error (year 2062)": 30, "event: Holiday": 29, "discontinued SKU": 25, "customer switch": 23, "series gap at end": 21, "lost account (orders stopped)": 16, "event: Price Change": 9, "event: Disruption": 5, "event: Corporate": 2, "event: System": 2, "event: Customer Event": 2, "event: Marketing": 2, "sales before master launch date": 1, "event: Supply Constraint": 1, "event: Market Entry": 1, "event: Announcement": 1, "event: Logistics": 1}''')


@pytest.fixture(scope="module")
def reg():
    return pd.read_parquet(REG)


def test_no_phase_shift_with_unchanged_k_and_mask(reg):
    cyc = pd.read_parquet(CYC).sort_values(["SKU_ID", "Region", "start"])
    ps = reg[reg.type == "ordering phase shift"]
    n_changed = 0
    for (sku, region), g in cyc.groupby(["SKU_ID", "Region"]):
        rows = list(g.itertuples(index=False))
        for a, b in zip(rows[:-1], rows[1:]):
            if a.k == b.k:
                hit = ((ps.SKU_ID == sku) & (ps.Region == region) & (ps.Date == b.start_date)).any()
                assert hit == (a.mask != b.mask), (sku, region, b.start_date)
                n_changed += int(a.mask != b.mask)
    assert n_changed == len(ps)


def test_recoverable_gap_entries_match_unresolved(reg):
    un = pd.read_parquet(UNRES)
    un = un[un.Region_raw.fillna("").astype(str).str.strip() == ""]
    rec = reg[(reg.type == "series gap at end") & (reg.classification == "recoverable, region not applied")]
    assert len(rec) > 0
    for r in rec.itertuples(index=False):
        m = un[(un.SKU_ID == r.SKU_ID) & (un.Date > r.Date)]
        assert len(m) >= 1, r
        assert "not applied" in r.reason and "blank region" in r.reason
    other = reg[(reg.type == "series gap at end") & (reg.classification != "recoverable, region not applied")]
    for r in other.itertuples(index=False):
        assert not ((un.SKU_ID == r.SKU_ID) & (un.Date > r.Date)).any(), r


def test_register_type_counts(reg):
    assert reg.type.value_counts().to_dict() == EXPECTED_COUNTS
