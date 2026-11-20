"""Customer ordering-cycle detection (business rule 6).

A customer orders a series every k months (k = 1, 2, 3, 4 or 6) on a fixed
phase. Given the order indicator (units > 0) of a series, `fit_cycle` scores
every (k, phase) pattern on a window and returns the best one. `cycle_regimes`
slides the window through history and splits the series into regimes with a
constant cycle, which is how cycle changes are detected and dated.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CANDIDATE_K = (1, 2, 3, 4, 6)


def fit_cycle(t: np.ndarray, ordered: np.ndarray, min_score: float = 0.75) -> tuple[int, int, float]:
    """Best (k, phase, score) for order indicators observed at month indices t.

    score = share of months whose order/no-order matches the pattern "order
    when t % k == phase". Months with missing data are simply absent from t.
    k=1 means monthly; its score is the share of months with an order.
    A longer cycle must beat the shorter ones by a margin, otherwise the
    shorter cycle is kept (a monthly series with a few random zeros should not
    be called bimonthly). Returns k=0 when nothing reaches min_score.
    """
    t = np.asarray(t, int)
    o = np.asarray(ordered, bool)
    if len(t) == 0:
        return 0, 0, 0.0
    best = (0, 0, 0.0)
    for k in CANDIDATE_K:
        if len(t) < 2 * k:
            continue
        for ph in range(k):
            pat = (t % k) == ph
            score = float((pat == o).mean())
            if score > best[2] + (0.05 if best[0] else 0.0):
                best = (k, ph, score)
    if best[2] < min_score:
        return 0, 0, best[2]
    return best


def cycle_regimes(t: np.ndarray, ordered: np.ndarray, window: int = 12, min_len: int = 6) -> pd.DataFrame:
    """Split a series into constant-cycle regimes.

    For each month the cycle is fitted on the trailing `window` observed months.
    Runs shorter than `min_len` are merged into the previous regime. Returns
    one row per regime: start, end (month index), k, phase, score.
    """
    t = np.asarray(t, int)
    o = np.asarray(ordered, bool)
    n = len(t)
    if n == 0:
        return pd.DataFrame(columns=["start", "end", "k", "phase", "score"])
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
                if ((t[i] % k == ph) == o[i]):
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
        score = float(((t[sl] % k == ph) == o[sl]).mean()) if k else float(o[sl].mean())
        rows.append({"start": int(t[r["start_i"]]), "end": int(t[r["end_i"]]), "k": int(k),
                     "phase": int(ph), "score": score})
    return pd.DataFrame(rows)
