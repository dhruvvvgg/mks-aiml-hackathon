"""Ablation: add one piece of the system at a time and score each step on the backtest.

Steps (each adds to the previous one):
 0 seasonal naive on recorded shipments
 1 + stockout correction        (seasonal naive on unconstrained demand)
 2 + order-cycle model          (explicit order timing and size)
 3 + global ML model, no event features
 4 + calendar-event features    (holidays, shutdowns, price, customer events)
 5 + hybrid rescaling           (family totals from the cycle model)
 6 + lifecycle rules            (lost accounts at zero, EOL run-down)
 7 + interval calibration       (coverage only; point forecast unchanged)
Scored on the clean subset (targets read straight from the raw file) and on all rows.
Writes outputs/ablation.parquet; docs/generated/ABLATION.md is rendered by report.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest as B
from . import hybrid
from . import metrics as M
from . import ml
from .data import load
from .features import FEATURES
from .paths import OUT

EVENT_FEATURES = ["na_july", "na_aug", "eu_aug", "eu_july", "lny_days", "lny_days_prev", "ramadan_days",
                  "price_pct", "price_pct_next", "announced_next", "cust_shutdown", "cust_capacity_up"]


def no_event_predictions(D, frames: pd.DataFrame, pred: pd.DataFrame) -> pd.Series:
    """L1 + tweedie average trained without the calendar-event features, per backtest row (cached)."""
    feats = [f for f in FEATURES if f not in EVENT_FEATURES]
    out = []
    for org in B.ORIGINS:
        cache = ml.CACHE / f"abl_noevents_{B.COMPONENT_VERSION}_{ml.data_signature()}_{org}.parquet"
        if cache.exists():
            out.append(pd.read_parquet(cache))
            continue
        O = D.col(org)
        te = frames[(frames.origin_c == O) & frames.valid.astype(bool)]
        vals = []
        for spec in ("lgb_l1", "lgb_tweedie"):
            p = dict(ml.PARAMS)
            p.update(ml.MODEL_SPECS[spec])
            m = ml.train(frames, O, params=p, features=feats)
            vals.append(ml.predict(m, te, features=feats))
        r = pd.DataFrame({"origin": org, "sid": te.sid.to_numpy(), "h": te.h.to_numpy(),
                          "lgb_noevents": (vals[0] + vals[1]) / 2})
        r.to_parquet(cache, index=False)
        out.append(r)
    x = pd.concat(out)
    return pred[["origin", "sid", "h"]].merge(x, on=["origin", "sid", "h"], how="left")["lgb_noevents"].to_numpy()


def _scores(df: pd.DataFrame, col: str) -> dict:
    d = df.assign(sid=df.sid.astype(str) + df.origin)
    return {"row_wape": M.wape(d.y, d[col]), "bias": M.bias(d.y, d[col]),
            "month_total_wape": M.agg_wape(d, ["origin", "Date"], f=col),
            "sku_19m_total_wape": M.agg_wape(d, ["sid"], f=col)}


def run() -> dict:
    D = load()
    pred = pd.read_parquet(OUT / "backtest_predictions.parquet")
    frames = B.frames_for(D)
    pred["lgb_noevents"] = no_event_predictions(D, frames, pred)
    steps = [("0 seasonal naive on recorded shipments", "seasonal_naive_shipped"),
             ("1 + stockout correction (seasonal naive on demand)", "seasonal_naive"),
             ("2 + order-cycle model", "cycle"),
             ("3 + global ML model, no event features", "lgb_noevents"),
             ("4 + calendar-event features", "lgb_ens_raw"),
             ("5 + hybrid rescaling to cycle family level", "hybrid_lgb"),
             ("6 + generative model, equal-weight ensemble", "hybrid_pre_lifecycle"),
             ("7 + lifecycle rules (lost accounts, EOL run-down)", "hybrid_pre_macro"),
             ("7b + macro level adjustment (D87, D88)", "hybrid")]
    rows = []
    for sub in ["clean", "all"]:
        P = pred[pred.clean] if sub == "clean" else pred
        for name, col in steps:
            rows.append({"subset": sub, "step": name, "column": col, **_scores(P, col)})
        cal_raw = float(np.mean((P.y >= P.q10) & (P.y <= P.q90)))
        cal = float(np.mean((P.y >= P.p10) & (P.y <= P.p90)))
        rows.append({"subset": sub, "step": "8 + interval calibration", "column": "p10/p90",
                     **_scores(P, "hybrid"), "coverage_80_before": cal_raw, "coverage_80_after": cal})
    a = pd.DataFrame(rows)
    a.to_parquet(OUT / "ablation.parquet", index=False)
    from . import planning
    from . import scorecard as SC
    pl = planning.run(pred)
    t = pl["timing"]
    early = t[(t.subset == "early") & (t.column != "hybrid")].sort_values("balanced_accuracy", ascending=False)
    best = early.column.iloc[0]
    pred["hybrid_reshaped"] = planning.reshape(pred, "hybrid", pred[best].to_numpy() >= 0.5)
    sc = SC.table(pred, {"seasonal naive": ("seasonal_naive", None, None), "order-cycle model": ("cycle", None, None),
                         "LightGBM raw": ("lgb_ens_raw", None, None),
                         "sprint 2 final (LightGBM hybrid)": ("hybrid_lgb", "p10_lgb", "p90_lgb"),
                         "generative model": ("generative", None, None),
                         "sprint 3 final (ensemble)": ("hybrid", "p10", "p90"),
                         "sprint 3 final before macro level adjustment": ("hybrid_pre_macro", "p10_pre_macro", "p90_pre_macro"),
                         f"ensemble reshaped onto {best} order months": ("hybrid_reshaped", None, None)})
    sc["timing_source"] = best
    sc.to_parquet(OUT / "scorecard.parquet", index=False)
    c = a[a.subset == "clean"].set_index("step")
    return {"clean_row_wape_first": round(c.row_wape.iloc[0], 4), "clean_row_wape_last": round(c.row_wape.iloc[-1], 4)}
