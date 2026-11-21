"""Statistical forecasters. Each takes (D, o, H) and returns an (n_series, H) array for months
o+1 .. o+H using only matrix columns <= o (no look-ahead)."""
from __future__ import annotations

import numpy as np

from .cycles import expected_order, fit_cycle
from .data import Data


def history(D: Data, o: int) -> np.ndarray:
    """Model input up to column o as known at the end of month o: demand with one-off orders
    capped only where the cap was already confirmed by month o (D.KT), holes filled causally."""
    Yt = D.Yt[:, : o + 1]
    if D.KT is not None:
        Yt = np.where(D.KT[:, : o + 1] <= o, Yt, D.Y[:, : o + 1])
    return np.where(np.isnan(Yt), D.Yf[:, : o + 1], Yt)


# ------------------------------------------------------------- baselines ----
def _last_valid(Z: np.ndarray, n: int) -> list[np.ndarray]:
    out = []
    for row in Z:
        v = row[~np.isnan(row)]
        out.append(v[-n:])
    return out


def moving_average(D: Data, o: int, H: int, window: int = 12) -> np.ndarray:
    Z = history(D, o)
    lv = _last_valid(Z, window)
    m = np.array([v.mean() if len(v) else 0.0 for v in lv])
    return np.repeat(m[:, None], H, axis=1)


def seasonal_naive(D: Data, o: int, H: int) -> np.ndarray:
    """Same month of the latest year available at the origin (t-12, or t-24 for h > 12).
    Falls back to the 12-month mean where that month is missing."""
    Z = history(D, o)
    ma = moving_average(D, o, H)
    f = np.empty((Z.shape[0], H))
    for h in range(1, H + 1):
        lag = 12 * int(np.ceil(h / 12))
        c = o + h - lag
        v = Z[:, c] if c >= 0 else np.full(Z.shape[0], np.nan)
        f[:, h - 1] = np.where(np.isnan(v), ma[:, h - 1], v)
    return f


# ------------------------------------------------------- intermittent -------
def croston(D: Data, o: int, H: int, alpha: float = 0.1, variant: str = "croston",
            beta: float = 0.1, window: int = 48) -> np.ndarray:
    """Croston, SBA (bias-corrected Croston) and TSB on the last `window` observed months."""
    Z = history(D, o)
    out = np.zeros(Z.shape[0])
    for i, row in enumerate(Z):
        x = row[~np.isnan(row)][-window:]
        if len(x) == 0 or x.sum() == 0:
            continue
        if variant == "tsb":
            p = float((x[:6] > 0).mean()) if len(x) >= 6 else float((x > 0).mean())
            z = float(x[x > 0][:3].mean())
            for v in x:
                if v > 0:
                    p = p + beta * (1 - p)
                    z = z + alpha * (v - z)
                else:
                    p = p * (1 - beta)
            out[i] = p * z
            continue
        nz = np.flatnonzero(x > 0)
        z = x[nz[0]]
        q = float(nz[0] + 1)
        last = nz[0]
        for j in nz[1:]:
            z = z + alpha * (x[j] - z)
            q = q + alpha * ((j - last) - q)
            last = j
        f = z / q
        if variant == "sba":
            f *= 1 - alpha / 2
        out[i] = f
    return np.repeat(out[:, None], H, axis=1)


# ------------------------------------------------------- seasonal index -----
def seasonal_index(D: Data, o: int, group: np.ndarray, years: int = 3) -> np.ndarray:
    """Calendar-month multiplicative index per group, from the `years` full years before o.

    Each group-month total is divided by the group's centred 12-month moving average, then the
    ratios are averaged per calendar month and normalised to mean 1. Returns (n_groups, 12)
    indexed by calendar month 0..11.
    """
    Z = history(D, o)
    Zf = np.nan_to_num(Z)
    groups = np.unique(group)
    idx = np.ones((group.max() + 1, 12))
    lo = max(0, o + 1 - 12 * years - 6)
    for g in groups:
        tot = Zf[group == g].sum(axis=0)
        r = np.full(len(tot), np.nan)
        for c in range(lo + 6, o - 5):
            w = tot[c - 6: c + 7].copy()
            ma = (w[0] / 2 + w[1:-1].sum() + w[-1] / 2) / 12
            if ma > 0:
                r[c] = tot[c] / ma
        acc = np.zeros(12)
        cnt = np.zeros(12)
        for c in range(len(r)):
            if not np.isnan(r[c]):
                m = (D.t0 + c) % 12
                acc[m] += r[c]
                cnt[m] += 1
        s = np.where(cnt > 0, acc / np.maximum(cnt, 1), 1.0)
        s = np.clip(s / s.mean(), 0.2, 3.0)
        idx[g] = s / s.mean()
    return idx


def group_codes(D: Data, cols=("Region", "Family_Code")) -> np.ndarray:
    k = D.keys[list(cols)].astype(str).agg("|".join, axis=1)
    _, codes = np.unique(k, return_inverse=True)
    return codes


# ------------------------------------------------------------ cycle model ---
def cycle_model(D: Data, o: int, H: int, size_window: int = 12, trend: bool = False,
                seasonal: bool = True, point: str = "median", dormant_after: int = 6,
                return_parts: bool = False):
    """Explicit order-timing forecast.

    1. fit the customer's current ordering pattern (period k, slot mask) on the last 12 observed
       months (24 if 12 do not give a clear pattern);
    2. order size = mean of recent orders in expected slots, deseasonalised;
    3. forecast = size x seasonal index in expected slots, 0 elsewhere (point='median'), or
       size x slot hit rate in every slot (point='mean').
    Series with no order in the last `dormant_after` observed months are forecast at zero.
    """
    Z = history(D, o)
    n = Z.shape[0]
    grp = group_codes(D)
    si = seasonal_index(D, o, grp) if seasonal else np.ones((grp.max() + 1, 12))
    f = np.zeros((n, H))
    parts = {"k": np.zeros(n, int), "mask": np.zeros(n, int), "size": np.zeros(n), "hit": np.zeros(n),
             "dormant": np.zeros(n, bool), "score": np.zeros(n)}
    fut = np.arange(o + 1, o + H + 1)
    fut_m = (D.t0 + fut) % 12
    for i in range(n):
        row = Z[i]
        ok = ~np.isnan(row)
        if not ok.any():
            continue
        t = np.flatnonzero(ok)
        x = row[ok]
        cal = (D.t0 + t) % 12
        s_hist = si[grp[i], cal]
        if len(x) >= dormant_after and (x[-dormant_after:] == 0).all() and (x > 0).any():
            parts["dormant"][i] = True
            continue
        tt, xx = t[-12:], x[-12:]
        k, mask, sc = fit_cycle(tt, xx > 0)
        if k == 0 and len(t) > 12:
            tt, xx = t[-24:], x[-24:]
            k, mask, sc = fit_cycle(tt, xx > 0)
        parts["k"][i], parts["mask"][i], parts["score"][i] = k, mask, sc
        exp_hist = expected_order(t, k, mask)
        recent = slice(-size_window * max(1, k if k else 1), None)
        sel_t = t[recent]
        sel_x = x[recent]
        sel_s = s_hist[recent]
        sel_e = exp_hist[recent]
        slot_vals = sel_x[sel_e]
        if k == 0:
            size = float((sel_x / sel_s).mean())
            hit = 1.0
            exp_f = np.ones(H, bool)
        else:
            pos = slot_vals > 0
            hit = float(pos.mean()) if len(slot_vals) else 0.0
            size = float((slot_vals[pos] / sel_s[sel_e][pos]).mean()) if pos.any() else 0.0
            exp_f = expected_order(fut, k, mask)
        if trend and len(x) >= 24:
            a, b = x[-12:].mean(), x[-24:-12].mean()
            if b > 0:
                size *= float(np.clip(a / b, 0.85, 1.15))
        seas = si[grp[i], fut_m]
        if point == "median":
            val = np.where(exp_f, size * seas if hit >= 0.5 or k == 0 else 0.0, 0.0)
        else:
            val = np.where(exp_f, size * seas * hit, 0.0)
        f[i] = val
        parts["size"][i], parts["hit"][i] = size, hit
    if return_parts:
        return f, parts
    return f
