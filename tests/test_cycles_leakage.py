import numpy as np
import pandas as pd
import pytest

from celeris.cycles import cycle_regimes, expected_order, fit_cycle
from celeris.paths import CLEAN


def test_fit_cycle_monthly_bimonthly_quarterly_and_two_of_three():
    t = np.arange(24)
    assert fit_cycle(t, np.ones(24, bool))[0] == 1
    k, mask, s = fit_cycle(t, t % 2 == 1)
    assert (k, mask, s) == (2, 0b10, 1.0)
    k, mask, s = fit_cycle(t, t % 3 == 0)
    assert (k, mask) == (3, 0b001)
    k, mask, s = fit_cycle(t, t % 3 != 2)
    assert (k, mask) == (3, 0b011)
    assert expected_order(np.array([0, 1, 2, 3]), np.array([3] * 4), np.array([0b011] * 4)).tolist() == \
        [True, True, False, True]


def test_monthly_with_random_zeros_stays_monthly():
    rng = np.random.default_rng(0)
    o = rng.random(36) > 0.1
    assert fit_cycle(np.arange(36), o)[0] == 1


def test_cycle_regimes_dates_a_change():
    t = np.arange(48)
    o = np.where(t < 24, True, t % 2 == 0)
    r = cycle_regimes(t, o)
    assert r.k.tolist() == [1, 2]
    assert abs(int(r.start.iloc[1]) - 24) <= 1


@pytest.mark.skipif(not (CLEAN / "demand_panel.parquet").exists(), reason="pipeline not run")
def test_origin_features_do_not_see_the_future():
    from celeris.data import load
    from celeris.features import FEATURES, Calendar, origin_frame
    D = load()
    cal = Calendar(D)
    o = D.col("2024-10")
    sids = np.arange(0, D.Y.shape[0], 7)
    a = origin_frame(D, cal, o, 19, with_target=False, sids=sids)
    rng = np.random.default_rng(1)
    for m in (D.Y, D.Yt, D.Yf, D.U):
        m[:, o + 1:] = rng.integers(0, 1000, size=m[:, o + 1:].shape)
    D.active[:, o + 1:] = rng.random(D.active[:, o + 1:].shape) > 0.5
    if D.KT is not None:   # caps confirmed after the origin: their timing is future information
        late = D.KT > o
        D.KT[late] = o + 1 + rng.integers(0, 30, size=int(late.sum()))
    b = origin_frame(D, cal, o, 19, with_target=False, sids=sids)
    pd.testing.assert_frame_equal(a[FEATURES], b[FEATURES])


@pytest.mark.skipif(not (CLEAN / "demand_panel.parquet").exists(), reason="pipeline not run")
def test_announced_next_is_gated_on_the_origin():
    """D86: the Jan 2023 rise was announced on 15 Nov 2022 (EV-030). A row whose origin is before
    2022-11 cannot know it, so announced_next must be 0 there; from origin 2022-11 on, the Dec 2022
    row carries it."""
    from celeris.data import load
    from celeris.features import Calendar, origin_frame
    D = load()
    cal = Calendar(D)
    ann = D.col("2022-11")
    sids = np.arange(0, D.Y.shape[0], 25)
    for o in range(ann - 12, ann):
        f = origin_frame(D, cal, o, 19, with_target=False, sids=sids)
        assert (f["announced_next"] == 0).all(), f"origin {o} sees the announcement"
    f = origin_frame(D, cal, ann, 19, with_target=False, sids=sids)
    assert (f.loc[f.c == D.col("2022-12"), "announced_next"] == 1).all()
