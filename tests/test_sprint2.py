import numpy as np
import pandas as pd
import pytest

from celeris.anomalies import fill_missing, register_spikes
from celeris.data import Data
from celeris.hybrid import (apply_calibration_groups, combine, cycle_group,
                            fit_calibration_groups)
from celeris.lifecycle import launch_forecast
from celeris.models import history


def _panel(sku, vals, region="EU"):
    return pd.DataFrame({"SKU_ID": sku, "Region": region, "t": np.arange(len(vals)),
                         "Date": [str(pd.Period("2020-01", "M") + i) for i in range(len(vals))],
                         "demand": vals})


# ---------------------------------------------------------------- fill_missing
def test_fill_missing_same_month_one_and_two_years_back():
    v = np.arange(1, 31, dtype=float) * 10
    v[26] = np.nan
    out = fill_missing(_panel("A", v)).set_index("t")
    assert out.loc[26, "demand_filled"] == pytest.approx((v[14] + v[2]) / 2)
    assert bool(out.loc[26, "imputed"])
    assert not out.drop(index=26).imputed.any()
    assert out.drop(index=26).demand_filled.tolist() == out.drop(index=26).demand.tolist()


def test_fill_missing_single_year_back_when_two_years_unavailable():
    v = np.arange(1, 21, dtype=float) * 10
    v[15] = np.nan
    out = fill_missing(_panel("A", v)).set_index("t")
    assert out.loc[15, "demand_filled"] == pytest.approx(v[3])


def test_fill_missing_falls_back_to_last_three_months_then_zero():
    v = np.array([10.0, 20.0, 30.0, 40.0, np.nan, 60.0])
    out = fill_missing(_panel("A", v)).set_index("t")
    assert out.loc[4, "demand_filled"] == pytest.approx(30.0)
    first = fill_missing(_panel("B", np.array([np.nan, 5.0, 6.0]))).set_index("t")
    assert first.loc[0, "demand_filled"] == 0.0
    assert bool(first.loc[0, "imputed"])


def test_fill_missing_is_causal():
    v = np.array([10.0, 20.0, 30.0, 40.0, np.nan, 60.0, 70.0])
    w = v.copy()
    w[5:] = [999.0, 888.0]
    a = fill_missing(_panel("A", v)).set_index("t")
    b = fill_missing(_panel("A", w)).set_index("t")
    assert a.loc[4, "demand_filled"] == b.loc[4, "demand_filled"]
    v2 = np.arange(1, 31, dtype=float)
    v2[26] = np.nan
    w2 = v2.copy()
    w2[27:] = 5000.0
    assert (fill_missing(_panel("A", v2)).set_index("t").loc[26, "demand_filled"]
            == fill_missing(_panel("A", w2)).set_index("t").loc[26, "demand_filled"])


def test_fill_missing_chained_holes_use_filled_values():
    v = np.array([10.0, 20.0, 30.0, np.nan, np.nan])
    out = fill_missing(_panel("A", v)).set_index("t")
    assert out.loc[3, "demand_filled"] == pytest.approx(20.0)
    assert out.loc[4, "demand_filled"] == pytest.approx(np.mean([20, 30, 20]))


# -------------------------------------------------------------- register_spikes
def test_register_spikes_spike_and_level_shift():
    a = np.array([50.0] * 14 + [400.0, 50.0])
    b = np.array([50.0] * 14 + [400.0, 400.0])
    p = pd.concat([_panel("A", a), _panel("B", b)], ignore_index=True)
    rows = []
    out = register_spikes(p, rows)
    A = out[out.SKU_ID == "A"].set_index("t")
    B = out[out.SKU_ID == "B"].set_index("t")
    assert bool(A.loc[14, "spike"]) and not bool(A.loc[14, "level_shift"])
    assert A.loc[14, "spike_cap"] == pytest.approx(75.0)
    assert A.loc[14, "spike_known_t"] == 15
    assert not A.drop(index=14).spike.any()
    assert bool(B.loc[14, "level_shift"]) and not bool(B.loc[14, "spike"])
    assert np.isnan(B.loc[14, "spike_cap"])
    assert [r["type"] for r in rows] == ["one-off order", "level shift"]


def test_register_spikes_cap_uses_trailing_median_and_skips_zero_gaps():
    vals = [50.0, 0.0] * 7 + [400.0, 0.0, 50.0]
    out = register_spikes(_panel("A", vals), []).set_index("t")
    assert bool(out.loc[14, "spike"])
    assert out.loc[14, "spike_cap"] == pytest.approx(75.0)
    assert out.loc[14, "spike_known_t"] == 16


# --------------------------------------------------------------------- history
def _data(KT):
    T = 10
    Y = np.tile(np.arange(1.0, T + 1), (2, 1)) * 10
    Y[:, 5] = 500.0
    Yt = Y.copy()
    Yt[:, 5] = 75.0
    Yf = np.full((2, T), -1.0)
    Y[1, 2] = np.nan
    Yt[1, 2] = np.nan
    Yf[1, 2] = 33.0
    keys = pd.DataFrame({"SKU_ID": ["A", "B"], "Region": ["EU", "EU"]})
    ones = np.ones((2, T), bool)
    return Data(keys=keys, t0=0, Y=Y, Yt=Yt, Yf=Yf, U=Y.copy(), active=ones, clean=ones.copy(), KT=KT)


def test_history_cap_only_after_known():
    KT = np.full((2, 10), np.inf)
    KT[:, 5] = 7
    D = _data(KT)
    h6 = history(D, 6)
    assert h6.shape == (2, 7)
    assert (h6[:, 5] == 500.0).all()
    h7 = history(D, 7)
    assert h7.shape == (2, 8)
    assert (h7[:, 5] == 75.0).all()


def test_history_fills_holes_from_yf_and_without_kt():
    KT = np.full((2, 10), np.inf)
    D = _data(KT)
    h = history(D, 6)
    assert h[1, 2] == 33.0
    assert h[0, 2] == D.Yt[0, 2]
    D2 = _data(None)
    assert history(D2, 8)[0, 5] == 75.0


# --------------------------------------------------------- calibration groups
def test_cycle_group_mapping():
    g = cycle_group([1, 2, 3, 4, 6, 0])
    assert g.tolist() == ["monthly", "k2_3", "k2_3", "other", "other", "other"]


def _calib_data():
    rng = np.random.default_rng(0)
    n = 3000
    k = np.repeat([1, 2, 4], n)
    sd = np.repeat([4.0, 0.5, 1.5], n)
    p50 = np.full(3 * n, 100.0)
    y = p50 + rng.normal(0, sd)
    q10 = p50 - 1.2816 * 1.5
    q90 = p50 + 1.2816 * 1.5
    return y, p50, q10, q90, k


def test_fit_and_apply_calibration_groups():
    y, p50, q10, q90, k = _calib_data()
    cal = fit_calibration_groups(y, p50, q10, q90, k)
    g = cal["groups"]
    assert set(g) == {"monthly", "k2_3", "other"}
    assert g["monthly"]["lower_mult"] > g["k2_3"]["lower_mult"] + 1.0
    assert g["monthly"]["upper_mult"] > g["k2_3"]["upper_mult"] + 1.0
    lo, hi = apply_calibration_groups(p50, q10, q90, k, cal)
    grp = cycle_group(k)
    for name in ["monthly", "k2_3", "other"]:
        m = grp == name
        cov = np.mean((y[m] >= lo[m]) & (y[m] <= hi[m]))
        assert cov == pytest.approx(0.8, abs=0.03)


def test_apply_calibration_groups_without_groups_falls_back():
    p50 = np.array([10.0, 10.0])
    lo, hi = apply_calibration_groups(p50, p50 - 2, p50 + 3, [1, 2], None)
    assert lo.tolist() == [8.0, 8.0] and hi.tolist() == [13.0, 13.0]


def test_small_group_uses_pooled_fit():
    y, p50, q10, q90, k = _calib_data()
    k = k.copy()
    k[:5] = 6
    k[5:] = np.where(k[5:] == 4, 1, k[5:])
    cal = fit_calibration_groups(y, p50, q10, q90, k)
    pooled = cal["groups"]["other"]
    assert pooled["lower_mult"] > 0


# --------------------------------------------------------------------- combine
def test_combine_dormant_zero_and_anchor_excludes_dormant():
    frame = pd.DataFrame({
        "origin_c": [0] * 5, "Family_Code": ["F1", "F1", "F1", "F2", "F2"],
        "sid": [0, 1, 2, 3, 4], "h": [1] * 5, "c": [0] * 5,
        "scale": [1.0, 2.0, 1.0, 1.0, 1.0],
        "cyc_f": [10.0, 5.0, 100.0, 7.0, 7.0],
        "dormant": [0, 0, 1, 0, 1], "cyc_k": [1, 1, 1, 2, 2]})
    preds = pd.DataFrame({"lgb_l1": [8.0, 4.0, 50.0, 6.0, 40.0],
                          "lgb_tweedie": [12.0, 6.0, 70.0, 8.0, 60.0],
                          "lgb_q10": [5.0, 2.0, 30.0, 4.0, 20.0],
                          "lgb_q90": [15.0, 9.0, 90.0, 10.0, 80.0]})
    out = combine(frame, preds)
    point = np.array([10.0, 5.0, 60.0, 7.0, 50.0])
    a1 = (10 * 1 + 5 * 2) / (10 + 5)
    a2 = 7.0 / 7.0
    assert out.anchor.iloc[:2].tolist() == pytest.approx([a1, a1])
    assert out.anchor.iloc[3] == pytest.approx(a2)
    assert out.p50.iloc[0] == pytest.approx(point[0] * a1)
    assert out.p50.iloc[:2].sum() + 0 == pytest.approx(10 + 10)
    for i in (2, 4):
        assert out.p10.iloc[i] == 0 and out.p50.iloc[i] == 0 and out.p90.iloc[i] == 0
    live = out.iloc[[0, 1, 3]]
    assert (live.p10 <= live.p50).all() and (live.p90 >= live.p50).all()


# --------------------------------------------------------------- launch_forecast
def _params(pred=None):
    return {"launch_curve": {"0": 0.2, "1": 0.5}, "level_family_region": {"F1|EU": 100.0},
            "level_family": {"F1": 80.0}, "launch_log_sd": 0.5,
            "predecessor_level": pred or {"NEW-001": 40.0},
            "replacement_ratio_q10": 0.6, "replacement_ratio_q90": 1.4,
            "launch_ratio_q10": 0.3, "launch_ratio_q90": 2.0}


MONTHS = ["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"]


def _keys():
    return pd.DataFrame({"SKU_ID": ["NEW-001", "NEW-002"], "Region": ["EU", "EU"],
                         "Family_Code": ["F1", "F1"], "Launch_Date": ["2024-03", "2024-03"]})


def test_launch_forecast_successor_and_new():
    out = launch_forecast(_keys(), MONTHS, _params())
    s = out[out.SKU_ID == "NEW-001"].set_index("Date")
    n = out[out.SKU_ID == "NEW-002"].set_index("Date")
    lvl_s = np.sqrt(100 * 40)
    assert (s.loc[["2024-01", "2024-02"], ["p10", "p50", "p90"]] == 0).all().all()
    assert (n.loc[["2024-01", "2024-02"], ["p10", "p50", "p90"]] == 0).all().all()
    assert s.loc["2024-03", "p50"] == pytest.approx(lvl_s * 0.2)
    assert s.loc["2024-04", "p50"] == pytest.approx(lvl_s * 0.5)
    assert s.loc["2024-05", "p50"] == pytest.approx(lvl_s)
    assert s.loc["2024-05", "p10"] == pytest.approx(lvl_s * 0.6)
    assert s.loc["2024-05", "p90"] == pytest.approx(lvl_s * 1.4)
    assert n.loc["2024-03", "p50"] == pytest.approx(100 * 0.2)
    assert n.loc["2024-05", "p10"] == pytest.approx(100 * 0.3)
    assert n.loc["2024-05", "p90"] == pytest.approx(200.0)
    assert (s.launch_level_source == "blend with predecessor").all()
    assert (n.launch_level_source == "family-region reference").all()


def test_launch_forecast_family_fallback_and_lognormal_band():
    keys = _keys().iloc[[1]].assign(Region="US")
    p = _params()
    p["launch_ratio_q10"] = p["launch_ratio_q90"] = None
    out = launch_forecast(keys, MONTHS, p).set_index("Date")
    assert out.loc["2024-06", "p50"] == pytest.approx(80.0)
    assert out.loc["2024-06", "p10"] == pytest.approx(80.0 * np.exp(-1.2816 * 0.5))
    assert out.loc["2024-06", "p90"] == pytest.approx(80.0 * np.exp(1.2816 * 0.5))
