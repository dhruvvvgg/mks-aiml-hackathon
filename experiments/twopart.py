"""Two-part demand model: P(order) x size, backtest (docs/DECISIONS.md D48).

Port of the sprint 3 A_twopart experiment. LightGBM with the production parameters and features,
the same leak rules as celeris.ml.train (origin_c < O, c <= O, valid rows; label = yt unless kt > O
then y). Classifier: binary on label > 0. Size models on rows with label > 0, weight = scale:
gamma on label/scale (mean size) and L1 on log1p(label/scale) (median-type size).
Variants: ev = p x size; med = size if p >= 0.5 else 0; _rs = rescaled per origin x family to the
cycle total (dormant rows set to 0); _lc = _rs plus the lifecycle zero rule (EOL / pre-launch).
Quantiles (ev_*_rs and _lc only): 200 draws of Bernoulli(p) x size x residual ratio (in-sample).

Runtime about 10-15 minutes with 2 threads (five LightGBM retrains x three models).
Usage: python -m experiments.twopart
"""
from __future__ import annotations

import os
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from experiments import common as C
from celeris import ml
from celeris.data import load
from celeris.features import FEATURES

NAME = "twopart"
THREADS = int(os.environ.get("EXP_THREADS", "2"))


def train_predict(F: pd.DataFrame, D, org: str, P: dict, cats: list[str]) -> dict:
    O = D.col(org)
    tr = F[(F.origin_c < O) & (F.c <= O) & F.valid.astype(bool)]
    lab = np.where(tr.kt.to_numpy() <= O, tr.yt.to_numpy(), tr.y.to_numpy())
    sc = tr.scale.to_numpy()
    X = tr[FEATURES]
    ev = F[(F.origin_c == O) & F.valid.astype(bool)]
    pos = lab > 0

    def fit(Xf, y, w, **kw):
        p = dict(P)
        p.update(kw)
        return lgb.train(p, lgb.Dataset(Xf, label=y, weight=w, categorical_feature=cats), num_boost_round=300)

    clf = fit(X, pos.astype(float), None, objective="binary")
    m_g = fit(X[pos], lab[pos] / sc[pos], sc[pos], objective="gamma")
    m_l = fit(X[pos], np.log1p(lab[pos] / sc[pos]), sc[pos], objective="l1")
    Xe = ev[FEATURES]
    d = ev[["sid", "h", "scale", "cyc_f", "dormant", "Family_Code", "origin_c"]].copy()
    d["p"] = clf.predict(Xe)
    d["size_g"] = m_g.predict(Xe) * ev.scale.to_numpy()
    d["size_l"] = np.expm1(np.clip(m_l.predict(Xe), 0, None)) * ev.scale.to_numpy()
    sg = m_g.predict(X[pos])
    sl = np.expm1(np.clip(m_l.predict(X[pos]), 0, None))
    return dict(ev=d, ratio_g=(lab[pos] / sc[pos]) / np.maximum(sg, 1e-6),
                ratio_l=(lab[pos] / sc[pos]) / np.maximum(sl, 1e-6), train_pos_rate=float(pos.mean()))


def rescale(df: pd.DataFrame, col: str):
    live = ~(df.dormant.to_numpy() > 0)
    cyc = (df.cyc_f * df.scale).where(live, 0.0)
    raw = df[col].where(live, 0.0)
    g = [df.origin_c, df.Family_Code.astype(str)]
    a = (cyc.groupby(g).transform("sum") / raw.groupby(g).transform("sum").replace(0, np.nan)).fillna(1.0)
    return (df[col] * a).where(live, 0.0), a.where(live, 0.0)


def main():
    D = load()
    F = C.frames()
    P = dict(ml.PARAMS)
    P["num_threads"] = THREADS
    cats = [f for f in FEATURES if str(F[f].dtype) == "category"]
    out, times = {}, {}
    for org in C.ORIGINS:
        t0 = time.time()
        out[org] = train_predict(F, D, org, P, cats)
        times[org] = time.time() - t0
        print(org, round(times[org]), "s, train positive rate", round(out[org]["train_pos_rate"], 4), flush=True)

    rng = np.random.default_rng(11)
    E = C.eval_rows().set_index(["origin", "sid", "h"]).lifecycle_flag
    rows = []
    for org, r in out.items():
        d = r["ev"].copy()
        d["origin"] = org
        d["Family_Code"] = d.Family_Code.astype(str)
        for sz in ["g", "l"]:
            d[f"ev_{sz}"] = d.p * d[f"size_{sz}"]
            d[f"med_{sz}"] = np.where(d.p >= 0.5, d[f"size_{sz}"], 0.0)
            for k in ["ev", "med"]:
                d[f"{k}_{sz}_rs"], a = rescale(d, f"{k}_{sz}")
                d[f"{k}_{sz}"] = d[f"{k}_{sz}"].where(~(d.dormant > 0), 0.0)
            d[f"anc_{sz}"] = rescale(d, f"ev_{sz}")[1]
            ratio = r[f"ratio_{sz}"]
            n, draws = len(d), 200
            bern = rng.random((n, draws)) < d.p.to_numpy()[:, None]
            res = rng.choice(ratio, size=(n, draws))
            sim = bern * d[f"size_{sz}"].to_numpy()[:, None] * res
            d[f"p10_{sz}"] = np.percentile(sim, 10, axis=1) * d[f"anc_{sz}"]
            d[f"p90_{sz}"] = np.percentile(sim, 90, axis=1) * d[f"anc_{sz}"]
            d[f"p10_{sz}"] = np.minimum(d[f"p10_{sz}"], d[f"ev_{sz}_rs"])
            d[f"p90_{sz}"] = np.maximum(d[f"p90_{sz}"], d[f"ev_{sz}_rs"])
        rows.append(d)
    A = pd.concat(rows, ignore_index=True)
    lcf = A.set_index(["origin", "sid", "h"]).index.map(lambda k: E.get(k, ""))
    A["lc_zero"] = np.isin(np.asarray(lcf), ["eol_zero", "pre_launch_zero"])

    cands = {}
    for sz, nm in [("g", "gamma"), ("l", "l1log")]:
        for k in ["ev", "med"]:
            for rs, sfx in [(False, ""), (True, "_rs")]:
                c = A[["origin", "sid", "h"]].copy()
                c["p50"] = A[f"{k}_{sz}{sfx}"].to_numpy()
                if rs and k == "ev":
                    c["p10"], c["p90"] = A[f"p10_{sz}"].to_numpy(), A[f"p90_{sz}"].to_numpy()
                cands[f"{k}_{nm}{sfx}"] = c
        c = cands[f"ev_{nm}_rs"].copy()
        for q in ["p50", "p10", "p90"]:
            c.loc[A.lc_zero.to_numpy(), q] = 0.0
        cands[f"ev_{nm}_rs_lc"] = c
    for c in cands.values():
        c["sid"] = c.sid.astype(int)
    parts = []
    for k, sc in C.baseline_rows().items():
        parts.append(C.tidy(NAME, "reference", k, sc))
    for v, c in cands.items():
        parts.append(C.tidy(NAME, "two-part model", v, C.score(c, v)))
    for o, t in times.items():
        parts.append(C.long(NAME, "two-part model", "training_seconds", o, "runtime_seconds", t))
    C.write_table(NAME, parts)


if __name__ == "__main__":
    main()
