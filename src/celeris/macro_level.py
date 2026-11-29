"""Macro path scenario (D87, D88): the macro level adjustment tested on branch `exp/macro-level` and rejected for the
shipped P50 (D87), kept here only to compute the conditional scenario column p50_macro_path. The P50 is not changed.

Same definitions as experiments/macro_level/run.py (validated there, nothing re-tuned):
  indicator   Industrial_Util_Rate_Pct from data/clean/macro_clean.parquet
  feature     12-month change of log(indicator) at lag 2:  x(t) = F[t-2] - F[t-14],  F = log(I)
  target      r(o, t) = log( sum_clean y / sum_clean P50 ) per origin o, target month t, for the company
              total and for each family (rows with y > 0 and P50 > 0 only)
  model       r = beta * x, OLS through the origin; multiplier exp(SHRINK * beta * x) on every row's P50
  blend       beta_family = W * beta_family_ols + (1 - W) * beta_company  (a family with no pairs uses the company beta)
  backtest    leak-free expanding scheme: at origin o_k the coefficients are fitted only on the final model's
              (pre-adjustment) errors from EARLIER origins, with target months <= o_k; the first origin gets 0
  forecast    origin 2026-10: coefficients fitted on all five backtest origins (all target months <= 2026-10)

The multiplier is applied to P50, and to the uncalibrated q10 / q90, before the repo's interval calibration
(cycle-group spread + top-decile multipliers) is fitted / applied, so p10 / p90 follow the adjusted P50.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT

INDICATOR = "Industrial_Util_Rate_Pct"
FORM = "yoy"
LAG = 2
BLEND_W = 0.5
SHRINK = 1.0
FINAL_ORIGIN = "2026-10"
PRE = "hybrid"   # on this branch the backtest `hybrid` is the final model without any macro adjustment


def mi(d: str) -> int:
    """Month index of 'YYYY-MM'."""
    return int(d[:4]) * 12 + int(d[5:7]) - 1


def _macro() -> dict[int, float]:
    mac = pd.read_parquet(CLEAN / "macro_clean.parquet")
    return dict(zip(mac.Date.map(mi), mac[INDICATOR].astype(float)))


def feature(t: str, mac: dict[int, float] | None = None) -> float:
    """12-month change of log(indicator) at lag LAG for target month t ('yoy' form of the experiment)."""
    mac = mac or _macro()
    a = mi(t) - LAG
    return float(np.log(mac[a]) - np.log(mac[a - 12]))


def _panel(df: pd.DataFrame, p50: str, keys: list[str]) -> pd.DataFrame:
    g = df.groupby(["origin", "Date"] + keys)[["y", p50]].sum().reset_index()
    g = g[(g.y > 0) & (g[p50] > 0)].copy()
    g["r"] = np.log(g.y / g[p50])
    g["t_i"] = g.Date.map(mi)
    g["x"] = [feature(t) for t in g.Date]
    return g


def _beta(P: pd.DataFrame, mask: np.ndarray) -> tuple[float, int]:
    """OLS through the origin on the masked pairs; (0, 0) if there are none."""
    if mask.sum() == 0:
        return 0.0, 0
    x, r = P.x.to_numpy()[mask], P.r.to_numpy()[mask]
    den = float((x ** 2).sum())
    return (float((x * r).sum() / den) if den > 0 else 0.0), int(mask.sum())


def _fit(Pco: pd.DataFrame, Pfam: pd.DataFrame, earlier: np.ndarray, upto: int, families: list[str]) -> dict:
    """Company beta and blended family betas from pairs of `earlier` origins with target month <= upto."""
    bco, nco = _beta(Pco, earlier(Pco) & (Pco.t_i.to_numpy() <= upto))
    fam = {}
    for f in families:
        m = earlier(Pfam) & (Pfam.t_i.to_numpy() <= upto) & (Pfam.Family_Code.to_numpy() == f)
        b, n = _beta(Pfam, m)
        fam[f] = {"beta_ols": b, "pairs": n, "beta": BLEND_W * b + (1 - BLEND_W) * bco if n > 0 else bco}
    return {"company_beta": bco, "company_pairs": nco, "family": fam}


def backtest_multipliers(pred: pd.DataFrame, p50: str = PRE) -> tuple[np.ndarray, dict, pd.DataFrame]:
    """Multiplier per backtest row (leak-free expanding fit), the coefficients per origin and a
    (origin, family, month) table of the multipliers. `pred` holds the pre-adjustment final P50 in `p50`."""
    origins = sorted(pred.origin.unique())
    clean = pred[pred.clean]
    Pco, Pfam = _panel(clean, p50, []), _panel(clean, p50, ["Family_Code"])
    order = {o: i for i, o in enumerate(origins)}
    families = sorted(pred.Family_Code.unique())
    mac = _macro()
    mult = np.ones(len(pred))
    coefs, rows = {}, []
    for k, o in enumerate(origins):
        def earlier(P, k=k):
            return P.origin.map(order).to_numpy() < k
        fit = _fit(Pco, Pfam, earlier, mi(o), families)
        coefs[o] = fit
        sel = (pred.origin == o).to_numpy()
        beta = pred.loc[sel, "Family_Code"].map({f: v["beta"] for f, v in fit["family"].items()}).fillna(fit["company_beta"])
        x = pred.loc[sel, "Date"].map({t: feature(t, mac) for t in pred.loc[sel, "Date"].unique()})
        mult[sel] = np.exp(SHRINK * beta.to_numpy() * x.to_numpy())
        for f, v in fit["family"].items():
            for t in sorted(pred.loc[sel, "Date"].unique()):
                rows.append({"origin": o, "Family_Code": f, "Date": t, "x": feature(t, mac), "beta": v["beta"],
                             "multiplier": float(np.exp(SHRINK * v["beta"] * feature(t, mac)))})
    return mult, coefs, pd.DataFrame(rows)


def monthly_origin_multipliers(pred: pd.DataFrame, p50: str = PRE):
    """Multiplier function for ANY monthly origin o ('YYYY-MM'), the same leak-free rule as the backtest:
    coefficients fitted only on the final model's pre-adjustment errors from backtest origins <= o with
    target months <= o (none yet -> coefficient 0, multiplier 1). Returns f(o, families, dates) -> array.
    Used to put the macro adjustment on the monthly-origin level errors behind the aggregate intervals."""
    clean = pred[pred.clean]
    Pco, Pfam = _panel(clean, p50, []), _panel(clean, p50, ["Family_Code"])
    families = sorted(pred.Family_Code.unique())
    mac = _macro()
    fits = {}

    def multipliers(o: str, fam, dates) -> np.ndarray:
        if o not in fits:
            fits[o] = _fit(Pco, Pfam, lambda P: (P.origin <= o).to_numpy(), mi(o), families)
        fit = fits[o]
        beta = pd.Series(np.asarray(fam)).map({f: v["beta"] for f, v in fit["family"].items()}).fillna(fit["company_beta"])
        x = pd.Series(np.asarray(dates)).map({t: feature(t, mac) for t in set(dates)})
        return np.exp(SHRINK * beta.to_numpy() * x.to_numpy())
    return multipliers


def forecast_multipliers(pred: pd.DataFrame, months: list[str], p50: str = PRE) -> tuple[pd.DataFrame, dict]:
    """Family x month multipliers for the live origin: coefficients fitted on all backtest origins
    (every target month is <= FINAL_ORIGIN, so the fit is leak-free for the live origin)."""
    clean = pred[pred.clean]
    Pco, Pfam = _panel(clean, p50, []), _panel(clean, p50, ["Family_Code"])
    families = sorted(pred.Family_Code.unique())
    fit = _fit(Pco, Pfam, lambda P: np.ones(len(P), bool), mi(FINAL_ORIGIN), families)
    mac = _macro()
    rows = []
    for f, v in fit["family"].items():
        for t in months:
            x = feature(t, mac)
            rows.append({"origin": FINAL_ORIGIN, "Family_Code": f, "Date": t, "x": x, "beta": v["beta"],
                         "multiplier": float(np.exp(SHRINK * v["beta"] * x))})
    return pd.DataFrame(rows), fit


def write_coefficients(backtest_coefs: dict, final_fit: dict | None = None) -> None:
    """Merge the backtest and/or final coefficients into outputs/macro_level.json."""
    path = OUT / "macro_level.json"
    d = json.load(open(path)) if path.exists() else {}
    d["setting"] = {"indicator": INDICATOR, "form": FORM, "lag": LAG, "family_blend_w": BLEND_W, "shrink": SHRINK,
                    "source": "data/clean/macro_clean.parquet", "decision": "D87, D88"}
    if backtest_coefs is not None:
        d["backtest_by_origin"] = backtest_coefs
    if final_fit is not None:
        d["final_forecast_origin"] = {"origin": FINAL_ORIGIN, **final_fit}
    elif backtest_coefs is not None:
        d.pop("final_forecast_origin", None)   # a new backtest makes an older final fit stale
    with open(path, "w") as fh:
        json.dump(d, fh, indent=2, default=float)
