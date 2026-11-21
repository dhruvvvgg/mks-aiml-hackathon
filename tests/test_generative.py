import numpy as np
import pandas as pd
import pytest

from celeris import generative as G
from celeris.data import Data, load
from celeris.models import history

H = 19


@pytest.fixture(scope="module")
def D():
    return load()


@pytest.fixture(scope="module")
def real(D):
    o = D.col("2024-04")
    return o, G.generate(D, o, n_draws=100, seed=7)


def test_output_covers_all_series_and_horizons(D, real):
    _, f = real
    assert list(f.columns) == ["sid", "h", "mean", "median", "p10", "p90", "p_order"]
    assert f.p_order.between(0, 1).all()
    assert len(f) == len(D.keys) * H
    assert set(f.sid) == set(D.keys.sid)
    assert (f.groupby("sid").h.apply(lambda s: s.tolist() == list(range(1, H + 1)))).all()
    assert f[["mean", "median", "p10", "p90"]].notna().all().all()


def test_no_negative_values_and_ordered_quantiles(real):
    _, f = real
    assert (f[["mean", "median", "p10", "p90"]] >= 0).all().all()
    assert (f.p10 <= f["median"] + 1e-9).all() and (f["median"] <= f.p90 + 1e-9).all()
    assert (f["mean"] > 0).mean() > 0.5


def test_deterministic_for_fixed_seed_and_subset_invariant(D, real):
    o, f = real
    g = G.generate(D, o, n_draws=100, seed=7)
    pd.testing.assert_frame_equal(f, g)
    h = G.generate(D, o, n_draws=100, seed=8)
    assert not np.allclose(f["mean"], h["mean"])
    sids = [5, 17, 400]
    s = G.generate(D, o, sids=sids, n_draws=100, seed=7)
    assert sorted(set(s.sid)) == sids
    ref = f[f.sid.isin(sids)].reset_index(drop=True)
    pd.testing.assert_frame_equal(s.reset_index(drop=True), ref)


def test_causal_future_columns_do_not_change_forecast(D):
    o = D.col("2023-10")
    f = G.generate(D, o, sids=[0, 1, 2], n_draws=50)
    D2 = Data(keys=D.keys, t0=D.t0, Y=D.Y.copy(), Yt=D.Yt.copy(), Yf=D.Yf.copy(), U=D.U, active=D.active,
              clean=D.clean, KT=D.KT)
    for a in (D2.Y, D2.Yt, D2.Yf):
        a[:, o + 1:] = 1e6
    g = G.generate(D2, o, sids=[0, 1, 2], n_draws=50)
    pd.testing.assert_frame_equal(f, g)


def test_lost_account_forecast_is_zero_on_real_data(D):
    o = D.T - 1
    Z = history(D, o)
    lost = [i for i in range(Z.shape[0]) if (v := Z[i][~np.isnan(Z[i])]).size > 6 and (v[-6:] == 0).all() and (v > 0).any()]
    if not lost:
        pytest.skip("no lost account at the last origin")
    f = G.generate(D, o, sids=lost[:3], n_draws=30)
    assert (f[["mean", "median", "p10", "p90"]] == 0).all().all()


def _synthetic(n_clos=40, n_ctrl=40, T=48):
    """Europe monthly series, level 100: n_clos never order in August (calendar index 7), the controls always do;
    one extra series orders for 30 months then stops (lost account)."""
    t0 = pd.Period("2019-01", "M").ordinal
    cal = (t0 + np.arange(T)) % 12
    wob = 1 + 0.05 * np.sin(np.arange(T) * 1.7)
    rows = []
    for i in range(n_clos + n_ctrl):
        y = 100 * wob * (1 + 0.02 * (i % 5))
        if i < n_clos:
            y = np.where(cal == 7, 0.0, y)
        rows.append(y)
    lost = 100 * wob; lost[30:] = 0.0
    rows.append(lost)
    Y = np.array(rows)
    n = len(Y)
    keys = pd.DataFrame({"SKU_ID": [f"s{i}" for i in range(n)], "Region": "Europe", "Family_Code": "F1",
                         "Powertrain_Application": "Universal", "sid": np.arange(n)})
    return Data(keys=keys, t0=t0, Y=Y, Yt=Y.copy(), Yf=Y.copy(), U=Y.copy(), active=np.ones_like(Y, bool),
                clean=np.ones_like(Y, bool), KT=np.full_like(Y, np.inf)), n_clos, n_ctrl


def test_closure_month_logic_on_synthetic_data():
    D, n_clos, n_ctrl = _synthetic()
    o = D.T - 1                      # 2022-12; August 2023 is h=8, August 2024 is h=20 (outside)
    f = G.generate(D, o, n_draws=100, params=G.Params(trend_damp=0.0))
    clos = f[f.sid < n_clos].groupby("h")["mean"].mean()
    ctrl = f[(f.sid >= n_clos) & (f.sid < n_clos + n_ctrl)].groupby("h")["mean"].mean()
    assert clos[8] < 25                                 # closure month: ~empty (Beta-shrunk zero rate, 4 of 4 years)
    assert (f[(f.sid < n_clos) & (f.h == 8)]["median"] == 0).all()
    assert (clos.drop(8) > 60).all()                    # every other month is ordered
    assert ctrl[8] > 60                                 # controls do order in August
    assert clos[9] > 60                                 # next month is not suppressed


def test_synthetic_lost_account_is_all_zero_and_others_not():
    D, n_clos, n_ctrl = _synthetic()
    f = G.generate(D, D.T - 1, n_draws=50)
    lost = f[f.sid == n_clos + n_ctrl]
    assert (lost[["mean", "median", "p10", "p90"]] == 0).all().all()
    assert len(lost) == H
    assert f[f.sid == n_clos + n_ctrl - 1]["mean"].gt(0).all()


def test_real_closure_series_forecasts_an_empty_closure_month(D):
    o = D.col("2024-04")
    Z = history(D, o)
    cal = (D.t0 + np.arange(o + 1)) % 12
    eur = (D.keys.Region == "Europe").to_numpy()
    aug = (cal == 7) & (np.arange(o + 1) >= o - 36)
    cand = [i for i in np.flatnonzero(eur)
            if np.nan_to_num(Z[i, aug], nan=1.0).max() == 0 and (Z[i, ~aug][-24:] > 0).mean() > 0.95]
    assert cand, "expected at least one Europe series closed every August"
    f = G.generate(D, o, sids=cand[:5], n_draws=100)
    aug_h = [h for h in range(1, H + 1) if (D.t0 + o + h) % 12 == 7][0]
    for _, g in f.groupby("sid"):
        g = g.set_index("h")
        assert g.loc[aug_h, "median"] == 0
        assert g.loc[aug_h, "mean"] < 0.25 * g["mean"].drop(aug_h).median()
