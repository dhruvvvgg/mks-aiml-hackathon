"""Out-of-sample test of family-level models for the 19-month level.

For every monthly origin 2020-06..2026-09 and family: R = actual family total over the
forecast window / cycle-model family total. Candidate level models predict log R from
information available at the origin plus (for the macro variants) the macro path over the
window, fitted by least squares on earlier origins whose window had fully closed.
Output: outputs/level_model_test.parquet (one row per candidate) and the per-origin table.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest as B
from . import macro_level
from . import models as S
from .data import load, per_str
from .features import Calendar
from .paths import OUT

AGG = {"total": [], "family": ["Family_Code"], "region": ["Region"], "channel": ["Sales_Channel"],
       "customer": ["Customer_Name"], "family_region": ["Family_Code", "Region"]}
INDS = {"pmi": "ISM_Manufacturing_PMI", "orders": "New_Vehicle_Orders_Index", "auto": "Auto_Production_YoY_Pct",
        "inventory": "Vehicle_Inventory_Days", "util": "Industrial_Util_Rate_Pct"}
CANDIDATES = {"flat (cycle level)": [], "macro path: pmi": ["d_pmi"], "macro path: pmi + orders": ["d_pmi", "d_orders"],
              "macro path: auto production": ["d_auto"], "macro path: all five": [f"d_{k}" for k in INDS],
              "momentum": ["mom12", "mom3"], "macro as of origin": ["o_pmi", "o_orders", "o_auto"]}


def origin_table(pred: pd.DataFrame | None = None) -> pd.DataFrame:
    """Family-window table of the cycle model (pre-macro, for the level-model test).

    With `pred` (the backtest predictions holding the pre-macro final P50 in `hybrid_pre_macro`) it also
    writes outputs/level_error_by_aggregate.parquet: the window error of every aggregation level at every
    monthly origin, where the forecast is the cycle model TIMES the macro multiplier fitted leak-free at that
    origin (D87 rule, D91), so it measures the macro-adjusted level the shipped model uses. Called by backtest.run."""
    D = load()
    mult = macro_level.monthly_origin_multipliers(pred) if pred is not None else None
    mac = Calendar(D).macro
    fam = D.keys.Family_Code.to_numpy()
    rows, lrows = [], []
    for o in range(D.col("2020-06"), D.col("2026-09") + 1):
        F = S.cycle_model(D, o, 19)
        ev = B.eval_frame(D, o)
        ev["f"] = F[ev.sid, ev.h - 1]
        Z = np.nan_to_num(S.history(D, o))
        for f, g in ev.groupby("Family_Code"):
            z = Z[fam == f]
            a, b = z[:, -12:].sum(), z[:, -24:-12].sum()
            a3, b3 = z[:, -3:].sum(), z[:, -15:-12].sum()
            r = {"o": o, "origin": per_str(D.t0 + o), "Family_Code": f, "H": int(g.h.max()), "y": g.y.sum(),
                 "f": g.f.sum(), "mom12": np.log(a / b) if b > 0 else 0.0, "mom3": np.log(a3 / b3) if b3 > 0 else 0.0}
            cs = g.c.to_numpy()
            for k, ind in INDS.items():
                x = mac[ind].to_numpy()
                r[f"d_{k}"] = float(np.mean(x[cs - 2] - x[o]))
                r[f"o_{k}"] = float(x[o] - x[o - 12])
            rows.append(r)
        if mult is None:
            continue
        # window-level error of every aggregation level (for aggregate intervals), macro-adjusted forecast
        ev["f"] = ev.f * mult(per_str(D.t0 + o), ev.Family_Code, ev.Date)
        for lvl, keys in AGG.items():
            gg = ev.groupby(keys)[["y", "f"]].sum() if keys else ev[["y", "f"]].sum().to_frame().T
            for key, rr in gg.iterrows():
                lrows.append({"o": o, "origin": per_str(D.t0 + o), "level": lvl, "key": str(key),
                              "H": int(ev.h.max()), "y": float(rr.y), "f": float(rr.f)})
    t = pd.DataFrame(rows)
    t["logR"] = np.log(t.y / t.f)
    if mult is not None:
        lv = pd.DataFrame(lrows)
        lv["logR"] = np.log(lv.y / lv.f)
        lv.to_parquet(OUT / "level_error_by_aggregate.parquet", index=False)
    return t


def evaluate(t: pd.DataFrame, first="2022-10", last="2025-03") -> pd.DataFrame:
    full = t[t.H == 19]
    ev = full[(full.origin >= first) & (full.origin <= last)]
    out = []
    for name, fs in CANDIDATES.items():
        parts = []
        for o, g in ev.groupby("o"):
            tr = full[full.o + 19 <= o]
            if not fs or len(tr) < 20:
                pred = np.zeros(len(g))
            else:
                X = np.c_[np.ones(len(tr)), tr[fs].to_numpy()]
                beta = np.linalg.lstsq(X, tr.logR.to_numpy(), rcond=None)[0]
                pred = np.c_[np.ones(len(g)), g[fs].to_numpy()] @ beta
            parts.append(pd.DataFrame({"y": g.y.to_numpy(), "f": g.f.to_numpy() * np.exp(pred),
                                       "err": g.logR.to_numpy() - pred}))
        e = pd.concat(parts)
        out.append({"candidate": name, "family_window_totals": len(e),
                    "wape_family_19m_total": float(np.abs(e.y - e.f).sum() / e.y.sum()),
                    "bias": float((e.f.sum() - e.y.sum()) / e.y.sum()), "mean_abs_log_error": float(e.err.abs().mean())})
    return pd.DataFrame(out)


def run() -> dict:
    t = origin_table()
    t.to_parquet(OUT / "level_model_origins.parquet", index=False)
    r = evaluate(t)
    r.to_parquet(OUT / "level_model_test.parquet", index=False)
    best = r.sort_values("wape_family_19m_total").iloc[0]
    return {"best": best.candidate, "wape": round(float(best.wape_family_19m_total), 4)}
