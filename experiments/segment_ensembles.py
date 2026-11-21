"""Segment-specific ensemble weights (docs/DECISIONS.md D50).

Port of the sprint 3 F_segens experiment, logic unchanged. Members: hybrid_lgb (LightGBM hybrid),
generative (rescaled generative mean), cycle, adida (quarterly ADIDA over the slot mask, rescaled).
Weights come from a simplex grid with step 0.1 (286 combinations) minimising the absolute error on the
clean rows of the early origins (2023-04, 2023-10, 2024-04), globally and per segment (cycle type,
intermittency, region, powertrain; segments with fewer than 200 early clean rows use the global
weights). Everything is scored on the late origins (2024-10, 2025-03) only, against the equal-weight
final ensemble (column hybrid) and an equal four-way average. Lifecycle zeroing: forecast 0 where the
final ensemble is 0 and the two-way blend is positive.
Usage: python -m experiments.segment_ensembles   (about 1 minute, plus the ADIDA member if not cached)
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from experiments import common as C
from experiments.temporal_aggregation import adida_q_mask_mean_resc

NAME = "segment_ensembles"
MEMBERS = ["hybrid_lgb", "generative", "cycle", "adida"]


def main():
    d = C.eval_rows()
    a = adida_q_mask_mean_resc().rename(columns={"p50": "adida"})
    n = len(d)
    d = d.merge(a, on=C.KEYS, how="left")
    assert len(d) == n
    d["adida"] = d.adida.fillna(d.hybrid_lgb)
    d["cykg"] = np.where(d.cyc_k == 1, "1", np.where(d.cyc_k.isin([2, 3]), "2-3", "other"))
    eq = 0.5 * d.hybrid_lgb + 0.5 * d.generative
    zero = ((d.hybrid == 0) & (eq > 0)).to_numpy()
    W = np.array([w for w in itertools.product(range(11), repeat=4) if sum(w) == 10]) / 10
    early = d.origin.isin(C.ORIGINS[:3]) & d.clean
    X = d[MEMBERS].to_numpy()
    y = d.y.to_numpy()

    def fit(mask):
        m = mask.to_numpy() if hasattr(mask, "to_numpy") else mask
        Xm, ym = X[m], y[m]
        return W[int(np.argmin([np.abs(ym - Xm @ w).sum() for w in W]))]

    gw = fit(early)
    chosen = {"global": {"all": (gw, int(early.sum()))}}
    d["global"] = X @ gw
    for seg, col in [("cyc_k", "cykg"), ("intermittency", "intermittency"), ("Region", "Region"),
                     ("Powertrain", "Powertrain_Application")]:
        p = np.zeros(n)
        chosen[seg] = {}
        for v in d[col].unique():
            e = early & (d[col] == v)
            w = fit(e) if e.sum() >= 200 else gw
            chosen[seg][v] = (w, int(e.sum()))
            mk = (d[col] == v).to_numpy()
            p[mk] = X[mk] @ w
        d["seg_" + seg] = p
    d["equal2_final"] = d.hybrid
    d["equal4"] = X.mean(1)
    cands = ["equal2_final", "equal4", "global"] + ["seg_" + s for s in ["cyc_k", "intermittency", "Region", "Powertrain"]]
    for c in cands[1:]:
        d[c] = np.where(zero, 0, d[c])
    late = d[d.origin.isin(C.LATE)]
    early_rows = d[early]
    parts = []
    scores = {}
    for c in cands:
        s = C.score_column(late, c, c)
        scores[c] = s
        t = C.tidy(NAME, "segment ensemble" if c.startswith(("seg_", "global")) else "reference", c, s)
        t = t[t.origin != "late"]               # late_* keys duplicate the pooled keys of a late-only frame
        t.loc[t.origin == "all", "origin"] = "late"
        parts.append(t)
        parts.append(C.long(NAME, "segment ensemble", c, "early", "row_wape_in_sample",
                            np.abs(early_rows.y - early_rows[c]).sum() / early_rows.y.sum()))
    base = scores["equal2_final"]
    for c in cands[1:]:
        both = scores[c]["wape_2024-10"] < base["wape_2024-10"] and scores[c]["wape_2025-03"] < base["wape_2025-03"]
        parts.append(C.long(NAME, "segment ensemble", c, "late", "beats_equal_weights_on_both_origins", float(both)))
    for seg, dd in chosen.items():
        for v, (w, ne) in dd.items():
            for m, wi in zip(MEMBERS, w):
                parts.append(C.long(NAME, "weights", f"{seg}={v}", "early", f"weight_{m}", wi))
            parts.append(C.long(NAME, "weights", f"{seg}={v}", "early", "early_clean_rows", ne))
    C.write_table(NAME, parts)


if __name__ == "__main__":
    main()
