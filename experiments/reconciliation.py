"""WLS forecast reconciliation of the bottom-up forecast (docs/DECISIONS.md D37 and D52).

Port of the sprint 3 E_mint experiment, logic unchanged. Hierarchy: total, family, region and family x
region nodes above the series (56 nodes). Aggregate base forecasts come from the cycle model or seasonal
naive summed to the node, the bottom forecast is the model under test. Reconciliation is the
weighted least squares adjustment b~ = b + Vb A'(Va + A Vb A')^-1 (a - A b), month by month within an
origin, with structural weights (node size) or variance weights (leave-one-origin-out backtest error).
Negative reconciled values are clipped to zero and counted.
Run for two bottom forecasts: the final ensemble ("final_ensemble", D52) and the sprint 2 LightGBM hybrid
("hybrid", D37). Usage: python -m experiments.reconciliation   (about 1.5 minutes)
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from experiments import common as C

NAME = "reconciliation"
LEVELS = {"total": None, "family": "Family_Code", "region": "Region", "fr": "fr_"}
NODE_COLS = ["n_tot", "n_family", "n_region", "n_fr"]


def wape(y, f):
    y = np.asarray(y, float)
    f = np.asarray(f, float)
    return np.abs(y - f).sum() / y.sum()


def bias(y, f):
    y = np.asarray(y, float)
    f = np.asarray(f, float)
    return (f.sum() - y.sum()) / y.sum()


def agg(df, by, f):
    g = df.groupby(by)[["y", f]].sum()
    return wape(g.y, g[f])


def run(base_col: str, label: str) -> list[pd.DataFrame]:
    d = C.eval_rows()
    d["hybrid"] = d[base_col]          # bottom-up forecast under test
    origins = sorted(d.origin.unique())
    d["fr_"] = d.Family_Code + "|" + d.Region
    nodes = [("total", "all")]
    for lv, c in LEVELS.items():
        if c:
            nodes += [(lv, v) for v in sorted(d[c].unique())]
    nid = {n: i for i, n in enumerate(nodes)}
    m = len(nodes)
    d["n_tot"] = nid[("total", "all")]
    for lv, c in LEVELS.items():
        if c:
            d["n_" + lv] = [nid[(lv, v)] for v in d[c]]
    node_level = np.array([n[0] for n in nodes])

    def agg_nodes(g, col):
        out = np.zeros(m)
        for nc in NODE_COLS:
            np.add.at(out, g[nc].to_numpy(), g[col].to_numpy())
        return out

    groups = {k: g for k, g in d.groupby(["origin", "Date"])}
    A = {}
    for k, g in groups.items():
        A[k] = dict(y=agg_nodes(g, "y"), cyc=agg_nodes(g, "cycle"), sn=agg_nodes(g, "seasonal_naive"),
                    cnt=agg_nodes(g.assign(one=1.0), "one"))

    def node_mse(cand, exclude):
        return np.mean([(A[k][cand] - A[k]["y"]) ** 2 for k in A if k[0] != exclude], 0)

    d["se_b"] = (d.y - d.hybrid) ** 2

    def bottom_var(exclude):
        t = d[d.origin != exclude]
        return t.groupby("sid").se_b.mean(), t.se_b.mean()

    def reconcile(g, cand_levels, cand, scheme, origin, cache):
        a = A[(origin, g.Date.iloc[0])]
        idx = np.where(np.isin(node_level, cand_levels))[0]
        bhat = g.hybrid.to_numpy()
        n = len(g)
        Mnode = np.zeros((len(idx), n))
        pos = {v: i for i, v in enumerate(idx)}
        for nc in NODE_COLS:
            for j, v in enumerate(g[nc].to_numpy()):
                if v in pos:
                    Mnode[pos[v], j] = 1
        ahat = a[cand][idx]
        if scheme == "struct":
            va, vb = a["cnt"][idx], np.ones(n)
        else:
            mse, bv, gm = cache
            va = mse[idx] + 1e-9
            vb = g.sid.map(bv).fillna(gm).to_numpy() + 1e-9
        VbA = Mnode * vb
        S = np.diag(va) + VbA @ Mnode.T
        lam = np.linalg.solve(S, ahat - Mnode @ bhat)
        return bhat + vb * (Mnode.T @ lam)

    configs = {}
    for nm, cand in [("cyc", "cyc"), ("sn", "sn")]:
        configs[f"{nm}_all"] = (["total", "family", "region", "fr"], cand)
    for lv in ["total", "family", "region", "fr"]:
        configs[f"cyc_{lv}"] = ([lv], "cyc")
    res = {"bottom_up": d.hybrid.to_numpy().copy()}
    clipped = {}
    d = d.reset_index(drop=True)
    for scheme in ["struct", "var"]:
        caches = {}
        if scheme == "var":
            for o in origins:
                bv, gm = bottom_var(o)
                caches[o] = {c: (node_mse(cand, o), bv, gm) for c, cand in [("cyc", "cyc"), ("sn", "sn")]}
        for cname, (lv, cand) in configs.items():
            pred = np.zeros(len(d))
            t1 = time.time()
            for (o, dt), g in groups.items():
                ids = g.index.to_numpy()
                cache = caches[o][cand] if scheme == "var" else None
                pred[ids] = reconcile(d.loc[ids], lv, cand, scheme, o, cache)
            nneg = int((pred < 0).sum())
            pred = np.clip(pred, 0, None)
            key = f"wls_{scheme}|{cname}"
            res[key] = pred
            clipped[key] = nneg
            print(label, key, "clipped", nneg, round(time.time() - t1, 1), "s", flush=True)

    parts = []
    for k, p in res.items():
        d["_f"] = p
        c = d[d.clean]
        approach = "bottom-up" if k == "bottom_up" else ("WLS structural" if "struct" in k else "WLS variance")
        v = f"{label}|{k}"
        t = [("all", "row_wape", wape(c.y, c._f)), ("all", "bias", bias(c.y, c._f)),
             ("all", "wape_month_total", agg(c, ["origin", "Date"], "_f")),
             ("all", "wape_month_family", agg(c, ["origin", "Date", "Family_Code"], "_f")),
             ("all", "wape_month_region", agg(c, ["origin", "Date", "Region"], "_f")),
             ("all", "wape_month_family_region", agg(c, ["origin", "Date", "Family_Code", "Region"], "_f")),
             ("all", "wape_sku_19m", agg(c, ["origin", "sid"], "_f")),
             ("all", "rows_clipped", clipped.get(k, 0))]
        for o, g in c.groupby("origin"):
            t += [(o, "row_wape", wape(g.y, g._f)), (o, "wape_month_total", agg(g, ["Date"], "_f")),
                  (o, "wape_month_family_region", agg(g, ["Date", "Family_Code", "Region"], "_f"))]
        parts += [C.long(NAME, approach, v, o, mt, val) for o, mt, val in t]
    return [pd.DataFrame(parts)]


def main():
    parts = run("hybrid", "final_ensemble") + run("sprint2_hybrid", "hybrid")
    C.write_table(NAME, parts)


if __name__ == "__main__":
    main()
