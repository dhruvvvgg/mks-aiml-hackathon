"""Year-on-year sanity check: each forecast month is compared with the historical range at its OWN
reference lag (12 or 24 months; Codex review on PR 3, D93)."""
import pandas as pd

from celeris.sanity import month_profile_check


def _hist():
    # 36 history months 2024-01..2026-12; 12-month ratios 0.9..1.1, 24-month ratios therefore 0.81..1.21
    idx = pd.period_range("2024-01", "2026-12", freq="M").astype(str)
    vals = [100.0] * 12 + [110.0] * 12 + [99.0] * 12
    return pd.Series(vals, index=idx)


def test_each_lag_used_and_bounded_by_its_own_history():
    hm = _hist()
    mt = pd.Series({"2027-01": 100.0, "2028-01": 100.0})   # 2027-01 -> 2026-01 (12), 2028-01 -> 2026-01 (24)
    prof, chk = month_profile_check(mt, hm)
    assert prof["2027-01"]["ref_lag_months"] == 12 and prof["2028-01"]["ref_lag_months"] == 24
    b12, b24 = chk["bounds_by_lag"]["12"], chk["bounds_by_lag"]["24"]
    assert (round(b12["history_min"], 6), round(b12["history_max"], 6)) == (0.9, 1.1)
    assert (round(b24["history_min"], 6), round(b24["history_max"], 6)) == (0.99, 0.99)
    assert chk["months_by_lag"] == {"12": ["2027-01"], "24": ["2028-01"]}


def test_24_month_ratio_fails_against_24_month_bounds_even_inside_12_month_bounds():
    hm = _hist()
    # 2028-01 / 2026-01 = 1.05: inside the 12-month range (0.9..1.1), outside the 24-month range (0.99..0.99)
    prof, chk = month_profile_check(pd.Series({"2027-01": 100.0, "2028-01": 103.95}), hm)
    assert prof["2027-01"]["within_bounds"] and not prof["2028-01"]["within_bounds"]
    assert chk["failing_months"] == ["2028-01"] and chk["pass"] is False
