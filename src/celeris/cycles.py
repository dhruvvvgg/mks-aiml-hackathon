"""Customer ordering-cycle detection (business rule 6).

A customer orders a series every k months (k = 1, 2, 3, 4 or 6) on a fixed
phase pattern. Given the order indicator (units > 0) of a series, `fit_cycle` scores
every (k, phase) pattern on a window and returns the best one. `cycle_regimes`
slides the window through history and splits the series into regimes with a
constant cycle, which is how cycle changes are detected and dated.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CANDIDATE_K = (1, 2, 3, 4, 6)


def fit_cycle(t: np.ndarray, ordered: np.ndarray, min_score: float = 0.75) -> tuple[int, int, float]:
    """Best (k, mask, score) for order indicators observed at month indices t.

    A pattern is a period k and a binary mask over the k positions (t % k): the customer orders in
    the positions where the mask bit is set. The mask is the majority vote of the observed months
    at each position, so "every 3rd month" and "two months on, one off" are both period 3.
    score = share of months whose order/no-order matches the pattern. A longer period must beat
    the best shorter one by 0.05, so a monthly series with a few random zeros stays monthly.
    The mask is returned as an int bitmask (bit p set = order expected when t % k == p).
    Returns k=0 when nothing reaches min_score.
    """
    t = np.asarray(t, int)
    o = np.asarray(ordered, bool)
    if len(t) == 0:
        return 0, 0, 0.0
    best = (0, 0, 0.0)
    for k in CANDIDATE_K:
        if len(t) < 2 * k:
            continue
        pos = t % k
        mask = 0
        for ph in range(k):
            sel = pos == ph
            if sel.any() and o[sel].mean() > 0.5:
                mask |= 1 << ph
        if mask == 0:
            continue
        pat = ((mask >> pos) & 1).astype(bool)
        score = float((pat == o).mean())
        if score > best[2] + (0.05 if best[0] else 0.0):
            best = (k, mask, score)
    if best[2] < min_score:
        return 0, 0, best[2]
    return best


def expected_order(t, k, mask):
    """True where the pattern (k, mask) expects an order. k=0 -> always True."""
    t = np.asarray(t, int)
    k = np.asarray(k, int)
    mask = np.asarray(mask, int)
    kk = np.where(k > 0, k, 1)
    return np.where(k > 0, ((mask >> (t % kk)) & 1).astype(bool), True)


def cycle_regimes(t: np.ndarray, ordered: np.ndarray, window: int = 12, min_len: int = 6) -> pd.DataFrame:
    """Split a series into constant-cycle regimes.

    For each month the cycle is fitted on the trailing `window` observed months.
    Runs shorter than `min_len` are merged into the previous regime. Returns
    one row per regime: start, end (month index), k, mask (bitmask of order positions), score.
    """
    t = np.asarray(t, int)
    o = np.asarray(ordered, bool)
    n = len(t)
    if n == 0:
        return pd.DataFrame(columns=["start", "end", "k", "mask", "score"])
    ks = np.zeros(n, int)
    phs = np.zeros(n, int)
    for i in range(n):
        lo = max(0, i - window + 1)
        if i - lo + 1 < min(window, 6):
            lo = 0
            hi = min(n, max(window, 6))
        else:
            hi = i + 1
        k, ph, _ = fit_cycle(t[lo:hi], o[lo:hi])
        ks[i], phs[i] = k, ph
    # run-length encode (k, phase)
    runs = []
    s = 0
    for i in range(1, n + 1):
        if i == n or ks[i] != ks[s] or phs[i] != phs[s]:
            runs.append([s, i - 1, ks[s], phs[s]])
            s = i
    merged = []
    for r in runs:
        if merged and (r[1] - r[0] + 1) < min_len:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    # the trailing window lags a real change by up to window-1 months: move each start back to
    # the first order that fits the new pattern
    out = []
    for j, (a, b, k, ph) in enumerate(merged):
        if j > 0 and k > 0:
            prev_end = out[-1]["end_i"]
            back = a
            for i in range(a - 1, max(out[-1]["start_i"], a - window), -1):
                if bool(expected_order(t[i], k, ph)) == o[i]:
                    back = i
                else:
                    break
            if back < a:
                out[-1]["end_i"] = back - 1
                a = back
        out.append({"start_i": a, "end_i": b, "k": k, "phase": ph})
    out = [r for r in out if r["end_i"] >= r["start_i"]]
    rows = []
    for r in out:
        sl = slice(r["start_i"], r["end_i"] + 1)
        k, ph = r["k"], r["phase"]
        score = float((expected_order(t[sl], k, ph) == o[sl]).mean()) if k else float(o[sl].mean())
        rows.append({"start": int(t[r["start_i"]]), "end": int(t[r["end_i"]]), "k": int(k),
                     "mask": int(ph), "score": score})
    return pd.DataFrame(rows)
