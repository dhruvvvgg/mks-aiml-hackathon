"""Rolling-origin backtest at the 19-month horizon.

Origins: forecasts are made at the end of the origin month with data up to and including it,
for the next 19 months. The final origin, 2024-10, mimics the real task (forecast Nov to May of
the year after next, from an October origin). Evaluation rows are all months of known series
(first row on or before the origin) that exist in the window, scored against unconstrained
demand. Series that start after the origin (launches) are scored separately as cold starts.
"""
from __future__ import annotations

import json
from typing import Callable

import numpy as np
import pandas as pd

from . import metrics as M
from .data import HORIZON, Data, load, per, per_str
from .paths import OUT

ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
FINAL_ORIGIN = "2024-10"


def eval_frame(D: Data, o: int, H: int = HORIZON) -> pd.DataFrame:
    """Long frame of (series, month) evaluation rows for origin column o."""
    known = (D.keys["first"].to_numpy() - D.t0) <= o
    rows = []
    for h in range(1, H + 1):
        c = o + h
        if c >= D.T:
            break
        ok = known & D.active[:, c] & ~np.isnan(D.Y[:, c])
        sid = np.flatnonzero(ok)
        rows.append(pd.DataFrame({"sid": sid, "h": h, "c": c, "y": D.Y[sid, c]}))
    df = pd.concat(rows, ignore_index=True)
    k = D.keys
    for col in ["SKU_ID", "Region", "Family_Code", "Sales_Channel", "Customer_Name", "Powertrain_Application"]:
        df[col] = k[col].to_numpy()[df.sid]
    df["Date"] = [per_str(D.t0 + c) for c in df.c]
    # MASE scale: in-sample mean absolute month-to-month change up to the origin
    Z = np.where(np.isnan(D.Yt), D.Yf, D.Yt)[:, : o + 1]
    d = np.abs(np.diff(Z, axis=1))
    scale = np.nanmean(d[:, -36:], axis=1)
    df["scale"] = scale[df.sid]
    return df


def intermittency_class(D: Data, o: int) -> np.ndarray:
    """Syntetos-Boylan class on the last 36 observed months: smooth, erratic, intermittent, lumpy
    (ADI cut 1.32, CV2 cut 0.49)."""
    Z = np.where(np.isnan(D.Yt), D.Yf, D.Yt)[:, : o + 1]
    out = []
    for row in Z:
        x = row[~np.isnan(row)][-36:]
        nz = x[x > 0]
        if len(nz) < 2:
            out.append("no demand")
            continue
        adi = len(x) / len(nz)
        cv2 = (nz.std() / nz.mean()) ** 2
        out.append(("smooth" if cv2 < 0.49 else "erratic") if adi < 1.32 else
                   ("intermittent" if cv2 < 0.49 else "lumpy"))
    return np.array(out)


def run_models(D: Data, models: dict[str, Callable], origins=ORIGINS, H: int = HORIZON) -> pd.DataFrame:
    frames = []
    for org in origins:
        o = D.col(org)
        ev = eval_frame(D, o, H)
        cls = intermittency_class(D, o)
        ev["intermittency"] = cls[ev.sid]
        ev["origin"] = org
        for name, fn in models.items():
            F = fn(D, o, H)
            ev[name] = np.clip(F[ev.sid.to_numpy(), ev.h.to_numpy() - 1], 0, None)
        frames.append(ev)
    return pd.concat(frames, ignore_index=True)


def score(pred: pd.DataFrame, models: list[str]) -> pd.DataFrame:
    rows = []
    for (org,), g in pred.groupby(["origin"]):
        for m in models:
            rows.append({"origin": org, "model": m, **M.summary(g, f=m)})
    for m in models:
        rows.append({"origin": "all", "model": m, **M.summary(pred.assign(sid=pred.sid.astype(str) + pred.origin), f=m)})
    return pd.DataFrame(rows)


def segment_scores(pred: pd.DataFrame, models: list[str], seg: str) -> pd.DataFrame:
    rows = []
    for key, g in pred.groupby(seg):
        for m in models:
            rows.append({"segment_type": seg, "segment": str(key), "model": m, "rows": len(g),
                         "actual_units": float(g.y.sum()), "wape": M.wape(g.y, g[m]), "bias": M.bias(g.y, g[m])})
    return pd.DataFrame(rows)


def baseline_models() -> dict[str, Callable]:
    from . import models as S
    return {
        "naive_ma12": lambda D, o, H: S.moving_average(D, o, H, 12),
        "naive_ma3": lambda D, o, H: S.moving_average(D, o, H, 3),
        "seasonal_naive": S.seasonal_naive,
        "croston": lambda D, o, H: S.croston(D, o, H, variant="croston"),
        "sba": lambda D, o, H: S.croston(D, o, H, variant="sba"),
        "tsb": lambda D, o, H: S.croston(D, o, H, variant="tsb"),
        "cycle": S.cycle_model,
    }


def run() -> dict:
    D = load()
    models = baseline_models()
    pred = run_models(D, models)
    names = list(models)
    sc = score(pred, names)
    pred.to_parquet(OUT / "backtest_predictions.parquet", index=False)
    sc.to_parquet(OUT / "backtest_metrics.parquet", index=False)
    return {"rows": len(pred)}
