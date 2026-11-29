"""Feature and training ablations of the global LightGBM model (docs/DECISIONS.md D46 and D51).

Port of the sprint 3 D_feat experiment. Each variant retrains the two LightGBM point models (L1 and
Tweedie) with the production parameters, leak rules and 300 rounds, and the forecast goes through the
production assembly (family rescale to the cycle total, lifecycle, lost-account rules). Each variant is
scored alone (the sprint 2 hybrid path, p50 only) and inside the final ensemble, 0.5 x variant + 0.5 x the
rescaled generative mean, against the unchanged model on the same origins.

Variants: phase (months since the last order mod cycle length, next slot distance), ordstats (order size
and gap statistics), hier (family x region / region / total yoy, momentum, level ratios), maclag
(macro indicators at lag 2 and 3, only months <= origin), noprice (price features dropped), oneoff
(uncapped labels, spike months x0.3 weight), poisson, q50 (quantile alpha 0.5 = L1), ev (EV rows: separate
models without trend features), seed8 (LightGBM seed 8: the noise reference).
Origins: the screen is 2024-04, 2024-10, 2025-03 ("screen" in the table); phase, hier, oneoff and seed8 were
also run on all five origins ("all").

Two ways to fill the table:
  python -m experiments.feature_ablations --rerun [variant ...]   retrain (5-12 minutes per variant, 2 threads)
  python -m experiments.feature_ablations --convert DIR           score the stored sprint 3 forecasts
                                                                  (DIR/preds/<variant>_<origin>.parquet)
Existing rows of the other source are kept; rows are tagged in the `source` column.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

from experiments import common as C
from celeris import backtest as B, features as Fz, ml, models as S
from celeris.cycles import expected_order
from celeris.data import HORIZON, load
from celeris.paths import CLEAN

warnings.filterwarnings("ignore")
NAME = "feature_ablations"
BASE = list(Fz.FEATURES)
SCREEN = ["2024-04", "2024-10", "2025-03"]
FIVE = {"phase", "hier", "oneoff", "seed8"}
THREADS = int(os.environ.get("EXP_THREADS", "2"))
EXTRA_CACHE = C.OUT / "cache" / "exp_feature_extra.parquet"
_D = None


def D():
    global _D
    if _D is None:
        _D = load()
    return _D


# ---------------------------------------------------------------- extra features (origin-only information)
def origin_extra(o: int) -> pd.DataFrame:
    d = D()
    Z = S.history(d, o)
    n = Z.shape[0]
    Zn = np.nan_to_num(Z)
    ex = {}
    F, parts = S.cycle_model(d, o, HORIZON, return_parts=True)
    k, mask = parts["k"], parts["mask"]
    ordered = Zn > 0
    ex["last_col"] = np.array([np.flatnonzero(r)[-1] if r.any() else -999 for r in ordered])
    nxt = np.full(n, 99.0)
    for dd in range(12, 0, -1):
        e = expected_order(np.full(n, o + dd), k, mask)
        nxt = np.where(e, dd, nxt)
    ex["next_slot_d"] = nxt
    W = 36
    Zw = Z[:, -W:]
    pos = np.where(Zw > 0, Zw, np.nan)
    npos = np.sum(Zw > 0, axis=1)
    nobs = np.sum(~np.isnan(Zw), axis=1)
    with np.errstate(all="ignore"):
        ex["lastnz"] = np.array([r[~np.isnan(r)][-1] if (~np.isnan(r)).any() else np.nan for r in pos])
        meanpos, sdpos = np.nanmean(pos, axis=1), np.nanstd(pos, axis=1)
        ex["meanpos36"] = meanpos
        ex["cv2"] = (sdpos / meanpos) ** 2
        ex["adi"] = np.where(npos > 0, nobs / np.maximum(npos, 1), np.nan)
        gaps = np.full(n, np.nan)
        for i in np.flatnonzero(npos > 1):
            gaps[i] = np.diff(np.flatnonzero(Zw[i] > 0)).mean()
        ex["mean_gap"] = gaps
    st = Fz.series_static(d)
    Zf = np.nan_to_num(Z)

    def grp_feats(codes, name):
        ng = codes.max() + 1

        def gs(sl):
            m = np.zeros((ng, Zf[:, sl].shape[1]))
            np.add.at(m, codes, Zf[:, sl])
            return m

        s12, p12, s3, s36 = gs(slice(-12, None)).mean(1), gs(slice(-24, -12)).mean(1), gs(slice(-3, None)).mean(1), gs(slice(-36, None)).mean(1)
        with np.errstate(all="ignore"):
            ex[f"h_{name}_yoy"] = (s12 / p12 - 1)[codes]
            ex[f"h_{name}_mom"] = (s3 / s12)[codes]
            ex[f"h_{name}_lvl"] = (s12 / s36)[codes]

    grp_feats(pd.factorize(st.Family_Code.astype(str) + "|" + st.Region.astype(str))[0], "famreg")
    grp_feats(pd.factorize(st.Region.astype(str))[0], "reg")
    grp_feats(np.zeros(n, int), "tot")
    return pd.DataFrame(ex).assign(sid=np.arange(n))


def build_extra() -> pd.DataFrame:
    if EXTRA_CACHE.exists():
        return pd.read_parquet(EXTRA_CACHE)
    parts = []
    for o in sorted(C.frames().origin_c.unique()):
        t = origin_extra(int(o))
        t["origin_c"] = int(o)
        parts.append(t)
    out = pd.concat(parts, ignore_index=True)
    EXTRA_CACHE.parent.mkdir(exist_ok=True)
    out.to_parquet(EXTRA_CACHE, index=False)
    return out


def macro_lags():
    cal = Fz.Calendar(D())
    return cal.macro[["ISM_Manufacturing_PMI", "New_Vehicle_Orders_Index", "Auto_Production_YoY_Pct"]].to_numpy()


def add_features(f: pd.DataFrame) -> pd.DataFrame:
    ex = build_extra().replace([np.inf, -np.inf], np.nan)
    f = f.merge(ex, on=["sid", "origin_c"], how="left")
    o, c, k = f.origin_c.to_numpy(), f.c.to_numpy(), f.cyc_k.to_numpy()
    kk = np.where(k > 0, k, 1)
    f["x_since_mod"] = np.where(f.last_col > -900, (o - f.last_col) % kk, np.nan)
    f["x_phase_c"] = np.where(f.last_col > -900, (c - f.last_col) % kk, np.nan)
    f["x_next_slot_d"] = f.next_slot_d
    f["x_slot_gap"] = f.since_order - f.cyc_k * 1.0
    f["x_lastnz_n"] = f.lastnz / f.scale
    f["x_meanpos_n"] = f.meanpos36 / f.scale
    f["x_gap"], f["x_adi"], f["x_cv2"] = f.mean_gap, f.adi, f.cv2
    for g in ["famreg", "reg", "tot"]:
        for s in ["yoy", "mom", "lvl"]:
            f[f"x_h_{g}_{s}"] = f[f"h_{g}_{s}"]
    M = macro_lags()
    for lag in (2, 3):
        ok = (c - lag) <= o
        for j, nm in enumerate(["pmi", "orders", "autoprod"]):
            f[f"x_mac_{nm}_l{lag}"] = np.where(ok, M[np.clip(c - lag, 0, len(M) - 1), j], np.nan)
    return f


FEAT = {
    "phase": ["x_since_mod", "x_phase_c", "x_next_slot_d", "x_slot_gap"],
    "ordstats": ["x_lastnz_n", "x_meanpos_n", "x_gap", "x_adi", "x_cv2"],
    "hier": [f"x_h_{g}_{s}" for g in ["famreg", "reg", "tot"] for s in ["yoy", "mom", "lvl"]],
    "maclag": [f"x_mac_{n}_l{lg}" for n in ["pmi", "orders", "autoprod"] for lg in (2, 3)],
}
PRICE = ["price_pct", "price_pct_next", "announced_next"]
TREND = ["tr12", "tr6", "m3", "m6", "last", "age", "sku_age"]


def spike_matrix():
    p = pd.read_parquet(CLEAN / "demand_panel.parquet", columns=["SKU_ID", "Region", "Date", "spike"])
    d = D()
    p["o"] = pd.PeriodIndex(p.Date, freq="M").astype("int64")
    p = p.merge(d.keys[["SKU_ID", "Region", "sid"]], on=["SKU_ID", "Region"])
    m = np.zeros((len(d.keys), d.T), bool)
    s = p.spike.fillna(False).to_numpy(bool)
    m[p.sid.to_numpy()[s], (p.o - d.t0).to_numpy()[s]] = True
    return m


# ---------------------------------------------------------------- training
def train(fr, O, features, objective, extra_params=None, rows_mask=None, spike_w=None, spikes=None):
    import lightgbm as lgb
    tr = fr[(fr.origin_c < O) & (fr.c <= O) & fr.valid.astype(bool)]
    if rows_mask is not None:
        tr = tr[rows_mask(tr)]
    sc = tr.scale.to_numpy()
    w = sc.copy()
    if spike_w is None:
        lab = np.where(tr.kt.to_numpy() <= O, tr.yt.to_numpy(), tr.y.to_numpy())
    else:
        lab = tr.y.to_numpy()
        sp = spikes[tr.sid.to_numpy(), tr.c.to_numpy()] & (tr.kt.to_numpy() <= O)
        w = np.where(sp, w * spike_w, w)
    p = dict(ml.PARAMS)
    if objective in ml.MODEL_SPECS:
        p.update(ml.MODEL_SPECS[objective])
    if objective == "poisson":
        p["objective"] = "poisson"
    if objective == "quantile50":
        p.update(objective="quantile", alpha=0.5)
    if extra_params:
        p.update(extra_params)
    p["num_threads"] = THREADS
    cats = [f for f in features if str(tr[f].dtype) == "category"]
    ds = lgb.Dataset(tr[features], label=lab / sc, weight=w, categorical_feature=cats, free_raw_data=False)
    return lgb.train(p, ds, num_boost_round=ml.ROUNDS)


def pred(m, fr, features):
    return np.clip(m.predict(fr[features]), 0, None) * fr.scale.to_numpy()


def comp_cached(org):
    return pd.read_parquet(ml.CACHE / f"bt_{B.COMPONENT_VERSION}_{ml.data_signature()}_{org}.parquet")


_master = None


def finish(comp, org, l1, tw) -> pd.DataFrame:
    """Replace the two LightGBM outputs, run the production assembly, return the sprint 2 hybrid path
    (LightGBM member with lifecycle rules)."""
    global _master
    if _master is None:
        _master = pd.read_parquet(B.MASTER_PATH)
    c = comp.copy()
    c["lgb_l1"], c["lgb_tweedie"] = l1, tw
    out = B.assemble(c, D(), org, _master)
    lc = np.where(out.lifecycle_flag.isin(["eol_zero", "pre_launch_zero"]), 0.0,
                  np.where(out.lifecycle_flag == "eol_rundown",
                           (out.hybrid_pre_macro if "hybrid_pre_macro" in out else out.hybrid) / out.hybrid_pre_lifecycle.replace(0, np.nan), 1.0))
    out["p50"] = out.hybrid_lgb.to_numpy() * np.nan_to_num(lc, nan=1.0)
    return out[["origin", "sid", "h", "p50"]]


def run_variant(name: str, origins: list[str]) -> dict[str, pd.DataFrame]:
    d = D()
    needs_extra = name in ("phase", "ordstats", "hier", "maclag")
    f = add_features(C.frames()) if needs_extra else C.frames()
    spikes = spike_matrix() if name == "oneoff" else None
    res = {}
    for org in origins:
        t0 = time.time()
        O = d.col(org)
        te = f[(f.origin_c == O) & f.valid.astype(bool)]
        comp = comp_cached(org)
        assert (comp.sid.to_numpy() == te.sid.to_numpy()).all() and (comp.h.to_numpy() == te.h.to_numpy()).all()
        feats, kw = list(BASE), {}
        if needs_extra:
            feats += FEAT[name]
        if name == "noprice":
            feats = [x for x in feats if x not in PRICE]
        if name == "seed8":
            kw = dict(extra_params=dict(seed=8))
        if name == "oneoff":
            kw = dict(spike_w=0.3, spikes=spikes)
        l1o = "poisson" if name == "poisson" else ("quantile50" if name == "q50" else "lgb_l1")
        if name in ("poisson", "q50"):
            l1 = pred(train(f, O, feats, l1o), te, feats)
            tw = comp.lgb_tweedie.to_numpy()
        elif name == "ev":
            ev_f = [x for x in feats if x not in TREND]
            isev = lambda tr: (tr.Powertrain_Application.astype(str) == "EV").to_numpy()
            m1, m2 = train(f, O, ev_f, "lgb_l1", rows_mask=isev), train(f, O, ev_f, "lgb_tweedie", rows_mask=isev)
            tev = isev(te)
            l1, tw = comp.lgb_l1.to_numpy().copy(), comp.lgb_tweedie.to_numpy().copy()
            l1[tev], tw[tev] = pred(m1, te[tev], ev_f), pred(m2, te[tev], ev_f)
        else:                                            # baseline_repro, phase, ordstats, hier, maclag, noprice, seed8, oneoff
            l1 = pred(train(f, O, feats, "lgb_l1", **kw), te, feats)
            tw = pred(train(f, O, feats, "lgb_tweedie", **kw), te, feats)
        res[org] = finish(comp, org, l1, tw)
        print(name, org, round(time.time() - t0), "s", flush=True)
    return res


def read_converted(root: str, name: str, origins: list[str]) -> dict[str, pd.DataFrame]:
    return {o: pd.read_parquet(f"{root}/preds/{name}_{o}.parquet") for o in origins
            if os.path.exists(f"{root}/preds/{name}_{o}.parquet")}


# ---------------------------------------------------------------- scoring
def score_variant(name: str, by_origin: dict[str, pd.DataFrame], source: str) -> list[pd.DataFrame]:
    """Rows for one variant: scored alone and inside the final ensemble, the unchanged model on the same
    origins as reference ("unchanged@all" / "unchanged@screen"), and deltas against it."""
    E = C.eval_rows()
    origins = list(by_origin)
    label = "all" if len(origins) == 5 else "screen" if len(origins) == 3 else origins[0]
    sub = E[E.origin.isin(origins)].copy()
    p = pd.concat(by_origin.values())
    m = sub.drop(columns=["p10", "p90", "p50"], errors="ignore").merge(p[["origin", "sid", "h", "p50"]], on=C.KEYS, how="left")
    assert m.p50.notna().all(), f"{name}: rows without a forecast"
    m["ens"] = 0.5 * m.p50 + 0.5 * m.lc * m.generative      # inside the final ensemble (the EV switch never fires in the backtest)
    sub["alone"], sub["ens"] = sub.sprint2_hybrid, sub.hybrid   # eval_rows: hybrid is the pre-macro final model
    out = []
    for approach, ref_col, new_col in [("LightGBM alone (sprint 2 path)", "alone", "p50"),
                                       ("inside the final ensemble", "ens", "ens")]:
        r0 = C.score_column(sub, ref_col, "ref")
        r1 = C.score_column(m, new_col, name)
        for variant, r in [(f"unchanged@{label}", r0), (name, r1)]:
            t = C.tidy(NAME, approach, variant, r, source if variant == name else C.SRC_RERUN)
            t.loc[t.origin == "all", "origin"] = label
            out.append(t)
        for o, metric, key in [(label, "d_row_wape", "row_wape"), (label, "d_wape_month_total", "wape_month_total"),
                               ("late", "d_row_wape", "late_wape")]:
            out.append(pd.DataFrame([C.long(NAME, approach, name, o, metric, r1[key] - r0[key], source)]))
    return out


def merge_write(parts: dict):
    """Merge the rows of the variants in `parts` into the table on disk (later rows win)."""
    frames_ = [t for v in parts.values() for t in v]
    if EXP_FILE.exists():
        old = pd.read_parquet(EXP_FILE)
        frames_ = [old[~old.variant.isin(list(parts))]] + frames_
    t = pd.concat(frames_, ignore_index=True)
    t = t.drop_duplicates(["approach", "variant", "origin", "metric"], keep="last")
    C.write_table(NAME, [t])


def origins_of(n: str) -> list[str]:
    return ["2024-04"] if n == "baseline_repro" else C.ORIGINS if n in FIVE else SCREEN


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", nargs="*", default=None, help="variants to retrain (none given: all)")
    ap.add_argument("--convert", default=None, help="sprint 3 D_feat directory with preds/")
    a = ap.parse_args()
    all_names = ["baseline_repro", "phase", "ordstats", "hier", "maclag", "noprice", "oneoff", "poisson", "q50", "ev", "seed8"]
    if a.convert:
        conv = {}
        for n in all_names:
            if n == "baseline_repro":
                continue                                   # parity check of the retrain, only meaningful as a rerun
            r = read_converted(a.convert, n, origins_of(n))
            if r:
                conv[n] = score_variant(n, r, C.SRC_CONVERTED)
        merge_write(conv)
    if a.rerun is not None:
        for n in (a.rerun or all_names):                    # the table is updated after every variant
            merge_write({n: score_variant(n, run_variant(n, origins_of(n)), C.SRC_RERUN)})


EXP_FILE = C.EXP / f"{NAME}.parquet"

if __name__ == "__main__":
    main()
