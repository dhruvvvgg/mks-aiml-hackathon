"""One scorecard for every candidate, on the clean rolling-origin backtest.

A candidate is a set of columns on the backtest rows: a point forecast (p50) and optionally
p10 / p90. Measures (all on clean rows):
- row: WAPE, bias, RMSSE (squared error scaled per series by its in-sample month-to-month
  variation, every series counts equally, zero-safe), order-timing F1 (forecast >= 0.5 units
  vs actual > 0) and order-month recall / precision;
- aggregate: monthly-total WAPE and bias for company, family, region, channel, customer;
  WAPE of each series' 19-month total;
- probabilistic: pinball loss at P10 / P50 / P90 (normalised by actual volume), [P10, P90]
  coverage overall and per segment;
- stability: per-origin row WAPE, bias and month-total WAPE, with their spread (max - min);
- business: procurement cost of planning on P50 and on P90: holding cost 1 per unit over,
  shortage cost r per unit under (r = 2, 4, 9), as a share of actual volume;
- segments: EV parts, Middle East & Africa, lumpy / erratic series, launches excluded (scored
  separately), and the last two windows (2024-10, 2025-03).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import metrics as M

LATE = ["2024-10", "2025-03"]
COST_RATIOS = (2, 4, 9)
LEVELS = {"total": [], "family": ["Family_Code"], "region": ["Region"], "channel": ["Sales_Channel"],
          "customer": ["Customer_Name"]}


def _pin(y, q, tau):
    d = y - q
    return float(np.sum(np.maximum(tau * d, (tau - 1) * d)) / max(np.sum(y), 1e-9))


def _rmsse(df, f):
    s = df.assign(se=(df.y - df[f]) ** 2).groupby(["origin", "sid"]).agg(mse=("se", "mean"), sc=("scale", "first"))
    s = s[s.sc > 0]
    return float(np.sqrt(s.mse / s.sc ** 2).mean())


def _timing(df, f):
    pred = df[f].to_numpy() >= 0.5
    act = df.y.to_numpy() > 0
    tp = float((pred & act).sum())
    prec = tp / max(pred.sum(), 1)
    rec = tp / max(act.sum(), 1)
    return prec, rec, 2 * prec * rec / max(prec + rec, 1e-9)


def _cost(y, plan, r):
    over = np.clip(plan - y, 0, None).sum()
    under = np.clip(y - plan, 0, None).sum()
    return float((over + r * under) / max(y.sum(), 1e-9))


def score(df: pd.DataFrame, p50: str, p10: str | None = None, p90: str | None = None, name: str | None = None) -> dict:
    """Full scorecard for one candidate. df = backtest rows (must have y, origin, sid, Date, clean,
    scale and the segment columns)."""
    d = df[df.clean] if "clean" in df else df
    out = {"candidate": name or p50, "rows": int(len(d))}
    out["row_wape"] = M.wape(d.y, d[p50])
    out["bias"] = M.bias(d.y, d[p50])
    out["rmsse"] = _rmsse(d, p50)
    out["mase"] = M.mase(d.assign(sid=d.sid.astype(str) + d.origin), f=p50)
    out["order_precision"], out["order_recall"], out["order_f1"] = _timing(d, p50)
    pred, act = d[p50].to_numpy() >= 0.5, d.y.to_numpy() > 0
    out["order_balanced_acc"] = float(((pred & act).sum() / max(act.sum(), 1) + (~pred & ~act).sum() / max((~act).sum(), 1)) / 2)
    nm = d.cyc_k.isin([2, 3, 4, 6]).to_numpy() if "cyc_k" in d else np.zeros(len(d), bool)
    if nm.any():
        out["order_balanced_acc_nonmonthly"] = float(((pred & act & nm).sum() / max((act & nm).sum(), 1)
                                                      + (~pred & ~act & nm).sum() / max((~act & nm).sum(), 1)) / 2)
    for lvl, keys in LEVELS.items():
        g = d.groupby(["origin", "Date"] + keys)[["y", p50]].sum()
        out[f"wape_month_{lvl}"] = M.wape(g.y, g[p50])
        if lvl == "total":
            out["bias_month_total_abs_mean"] = float((g[p50] / g.y - 1).abs().mean())
    g = d.groupby(["origin", "sid"])[["y", p50]].sum()
    out["wape_sku_19m"] = M.wape(g.y, g[p50])
    out["pinball_p50"] = _pin(d.y.to_numpy(), d[p50].to_numpy(), 0.5)
    if p10 and p90:
        out["pinball_p10"] = _pin(d.y.to_numpy(), d[p10].to_numpy(), 0.1)
        out["pinball_p90"] = _pin(d.y.to_numpy(), d[p90].to_numpy(), 0.9)
        inside = (d.y >= d[p10]) & (d.y <= d[p90])
        out["coverage_80"] = float(inside.mean())
        for seg in ["Family_Code", "Region", "intermittency", "h_bucket", "Powertrain_Application"]:
            c = inside.groupby(d[seg]).mean()
            out[f"coverage_worst_{seg}"] = float((c - 0.8).abs().max())
    for r in COST_RATIOS:
        out[f"cost_p50_r{r}"] = _cost(d.y.to_numpy(), d[p50].to_numpy(), r)
        if p90:
            out[f"cost_p90_r{r}"] = _cost(d.y.to_numpy(), d[p90].to_numpy(), r)
    po = d.groupby("origin").apply(lambda x: pd.Series({
        "w": M.wape(x.y, x[p50]), "b": M.bias(x.y, x[p50]),
        "m": M.agg_wape(x, ["Date"], f=p50)}))
    for o, r_ in po.iterrows():
        out[f"wape_{o}"] = float(r_.w)
        out[f"bias_{o}"] = float(r_.b)
    out["wape_spread"] = float(po.w.max() - po.w.min())
    out["bias_spread"] = float(po.b.max() - po.b.min())
    out["bias_abs_max_origin"] = float(po.b.abs().max())
    out["month_total_wape_spread"] = float(po.m.max() - po.m.min())
    late = d[d.origin.isin(LATE)]
    out["late_wape"] = M.wape(late.y, late[p50])
    out["late_bias"] = M.bias(late.y, late[p50])
    out["late_month_total_wape"] = M.agg_wape(late, ["origin", "Date"], f=p50)
    for nm, mask in {"ev": d.Powertrain_Application == "EV", "mea": d.Region == "Middle East & Africa",
                     "lumpy_erratic": d.intermittency.isin(["lumpy", "erratic"])}.items():
        x = d[mask]
        out[f"{nm}_wape"] = M.wape(x.y, x[p50])
        out[f"{nm}_bias"] = M.bias(x.y, x[p50])
        xl = x[x.origin.isin(LATE)]
        out[f"{nm}_late_bias"] = M.bias(xl.y, xl[p50])
    return out


HEADLINE = ["row_wape", "bias", "rmsse", "order_balanced_acc", "order_balanced_acc_nonmonthly", "wape_month_total", "wape_month_family", "wape_month_region",
            "wape_month_channel", "wape_month_customer", "wape_sku_19m", "pinball_p10", "pinball_p50", "pinball_p90",
            "coverage_80", "wape_spread", "bias_spread", "bias_abs_max_origin", "late_wape", "late_bias",
            "ev_bias", "ev_late_bias", "mea_wape", "lumpy_erratic_wape", "cost_p50_r4", "cost_p90_r4", "cost_p90_r9"]


def table(df: pd.DataFrame, candidates: dict) -> pd.DataFrame:
    """candidates: name -> (p50, p10 or None, p90 or None)."""
    return pd.DataFrame([score(df, *v, name=k) for k, v in candidates.items()])
