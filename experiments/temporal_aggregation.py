"""Temporal aggregation and intermittent-demand classics: ADIDA, tuned TSB, IMAPA (docs/DECISIONS.md D49).

Port of the sprint 3 C_tagg experiment, logic unchanged. All candidates use history up to the origin
(celeris.models.history, causal one-off cap and filled holes).
  tsb_tuned   TSB with (alpha, beta) from a grid on the one-step MAE of the last 24 months (60 valid months), flat.
  imapa       mean of SES / Croston-SBA forecasts on 1, 2, 3, 4, 6, 12 month aggregates, divided by the length.
  adida_k_*   aggregate to the cycle length k (k = 0 uses quarters); adida_q_* to quarters.
              mask: all volume in the months the fitted order cycle expects (rate x k / slots);
              si: flat rate x family seasonal index; rfsi: mask x region x family seasonal index.
              mean = mean of the last 4 aggregates, ses = SES (alpha 0.3) on the aggregates.
  *_resc      the same, rescaled per origin x family to the cycle model total, dormant rows 0.
Usage: python -m experiments.temporal_aggregation   (a few minutes)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from experiments import common as C
from celeris.cycles import expected_order, fit_cycle
from celeris.data import load
from celeris.models import group_codes, history, seasonal_index

NAME = "temporal_aggregation"
H = 19
D = load()
n = D.Y.shape[0]
fg = group_codes(D, ("Family_Code",))
rg = group_codes(D)


def tsb_run(x, a, b):
    p = float((x[:6] > 0).mean()) if len(x) >= 6 else float((x > 0).mean())
    pos = x[x > 0]
    z = float(pos[:3].mean())
    fc = []
    for v in x:
        fc.append(p * z)
        if v > 0:
            p += b * (1 - p)
            z += a * (v - z)
        else:
            p *= 1 - b
    return p * z, np.array(fc)


GR = (0.05, 0.1, 0.2, 0.3)


def tsb_tuned(x):
    if len(x) == 0 or x.sum() == 0:
        return 0.0
    best = None
    for a in GR:
        for b in GR:
            f, fc = tsb_run(x, a, b)
            m = np.abs(x[-24:] - fc[-24:]).mean()
            if best is None or m < best[0]:
                best = (m, f)
    return best[1]


def ses(x, a=0.3):
    lvl = x[0]
    for v in x[1:]:
        lvl += a * (v - lvl)
    return lvl


def croston_sba(x, a=0.1):
    nz = np.flatnonzero(x > 0)
    if len(nz) == 0:
        return 0.0
    z = x[nz[0]]
    q = float(nz[0] + 1)
    last = nz[0]
    for j in nz[1:]:
        z += a * (x[j] - z)
        q += a * ((j - last) - q)
        last = j
    return z / q * (1 - a / 2)


def agg_blocks(row, m, maxb=None):
    """Non-overlapping blocks of m months ending at the last column; blocks with a missing month are dropped."""
    L = len(row)
    nb = L // m
    if maxb:
        nb = min(nb, maxb)
    out = []
    for i in range(nb):
        s = L - (nb - i) * m
        blk = row[s:s + m]
        if not np.isnan(blk).any():
            out.append(blk.sum())
    return np.array(out)


def imapa(row):
    fs = []
    for m in (1, 2, 3, 4, 6, 12):
        a = agg_blocks(row, m, max(60 // m, 5))
        if len(a) < 2:
            continue
        f = croston_sba(a) if (a == 0).any() else ses(a, 0.2)
        fs.append(f / m)
    return float(np.mean(fs)) if fs else 0.0


def agg_level(row, m, how):
    a = agg_blocks(row, m, 4 if how == "mean" else 12)
    if len(a) == 0:
        v = row[~np.isnan(row)]
        return v.mean() * m if len(v) else 0.0
    return float(a[-4:].mean()) if how == "mean" else float(ses(a, 0.3))


KEYS = ["tsb_tuned", "imapa", "adida_k_mask_mean", "adida_k_mask_ses", "adida_q_mask_mean", "adida_q_mask_ses",
        "adida_k_si_mean", "adida_q_si_mean", "adida_k_mask_rfsi_mean", "adida_k_mask_rfsi_ses",
        "adida_q_mask_rfsi_mean"]


def run_origin(org, fast=False):
    o = D.col(org)
    Z = history(D, o)
    si_f = seasonal_index(D, o, fg)
    si_rf = seasonal_index(D, o, rg)
    fut = np.arange(o + 1, o + H + 1)
    fm = (D.t0 + fut) % 12
    R = {k: np.zeros((n, H)) for k in KEYS}
    for i in range(n):
        row = Z[i]
        ok = ~np.isnan(row)
        if not ok.any():
            continue
        t = np.flatnonzero(ok)
        x = row[ok]
        if x.sum() == 0:
            continue
        if not fast:
            R["tsb_tuned"][i] = tsb_tuned(x[-60:])
            R["imapa"][i] = imapa(row)
        tt, xx = t[-12:], x[-12:]
        k, mask, _ = fit_cycle(tt, xx > 0)
        if k == 0 and len(t) > 12:
            k, mask, _ = fit_cycle(t[-24:], x[-24:] > 0)
        kq = k if k > 0 else 3
        if k > 0:
            exp = expected_order(fut, k, mask)
            non = bin(mask).count("1")
            gain = k / non
        else:
            exp = np.ones(H, bool)
            gain = 1.0
        for tag, m in (("k", kq), ("q", 3)):
            for how in ("mean", "ses"):
                lvl = agg_level(row, m, how) / m
                key_m = f"adida_{tag}_mask_{how}"
                if key_m in R:
                    R[key_m][i] = np.where(exp, lvl * gain, 0.0)
                key_r = f"adida_{tag}_mask_rfsi_{how}"
                if key_r in R:
                    R[key_r][i] = np.where(exp, lvl * gain * si_rf[rg[i], fm], 0.0)
                key_s = f"adida_{tag}_si_{how}"
                if key_s in R:
                    R[key_s][i] = lvl * si_f[fg[i], fm]
    return R


def to_rows(E: pd.DataFrame, arr: dict) -> pd.DataFrame:
    """origin -> (n x H) forecast arrays to a frame keyed like the backtest rows."""
    p = np.zeros(len(E))
    for org, a in arr.items():
        mk = (E.origin == org).to_numpy()
        p[mk] = a[E.sid.to_numpy()[mk], E.h.to_numpy()[mk] - 1]
    c = E[["origin", "sid", "h"]].copy()
    c["p50"] = p
    return c


def adida_q_mask_mean_resc() -> pd.DataFrame:
    """Quarterly ADIDA over the slot mask (mean of the last 4 quarters), rescaled per family to the cycle
    total: the member used in the segment-ensemble experiment. Cached in outputs/cache."""
    path = C.OUT / "cache" / "exp_adida_q_mask_mean_resc.parquet"
    if path.exists():
        return pd.read_parquet(path)
    E = C.eval_rows()
    arr = {org: run_origin(org, fast=True)["adida_q_mask_mean"] for org in C.ORIGINS}
    r = E[["origin", "sid", "h", "Family_Code", "cycle", "dormant"]].copy()
    r["p50"] = to_rows(E, arr).p50.to_numpy()
    r = C.rescale_to_cycle(r, ["p50"])
    r["p50"] = np.where(~r.dormant.to_numpy().astype(bool), r.p50, 0.0)
    out = r[["origin", "sid", "h", "p50"]].reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, index=False)
    return out


def approach(v: str) -> str:
    v = v.removesuffix("_resc")
    return "TSB" if v.startswith("tsb") else "IMAPA" if v.startswith("imapa") else "ADIDA"


def main():
    E = C.eval_rows()
    allp = {}
    for org in C.ORIGINS:
        print(org, flush=True)
        for k, v in run_origin(org).items():
            allp.setdefault(k, {})[org] = v
    rows = E[["origin", "sid", "h", "Family_Code", "cycle", "dormant"]].copy()
    cands = {}
    for k, arr in allp.items():
        c = to_rows(rows, arr)
        p = c.p50.to_numpy()
        cands[k] = c
        r = rows.copy()
        r["p50"] = p
        r = C.rescale_to_cycle(r, ["p50"])
        r["p50"] = np.where(~r.dormant.to_numpy().astype(bool), r.p50, 0.0)
        cands[k + "_resc"] = r[["origin", "sid", "h", "p50"]]
    if "adida_q_mask_mean_resc" in cands:
        (C.OUT / "cache").mkdir(exist_ok=True)
        cands["adida_q_mask_mean_resc"].to_parquet(C.OUT / "cache" / "exp_adida_q_mask_mean_resc.parquet", index=False)
    C.scored_table(NAME, approach, cands)


if __name__ == "__main__":
    main()
