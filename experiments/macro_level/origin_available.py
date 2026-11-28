"""Origin-available rerun of the chosen macro level variant (diagnostic, nothing here is shipped).

The integrated variant (src/celeris/macro_level.py) builds x(t) = F[t-2] - F[t-14], F = log(Industrial_Util_Rate_Pct),
from the csv path even when t-2 is after the origin (an 'oracle' on the macro path). Here, for origin o the feature
uses only macro months <= o: the reference month a = min(t-2, o), so a target whose lag-2 reference is after the
origin holds the feature at its last known value x = F[o] - F[o-12]. Training pairs (o', t) use the feature as it was
available at their own origin o'. Coefficients are refitted exactly as before (macro_level._fit: OLS through zero,
family blended 50/50 with company, expanding over earlier origins, target months <= origin). Same chosen variant,
same gate definitions. Coverage for adjusted variants: nested leave-one-origin-out recalibration with the repo
calibration functions (as the gate); baseline coverage: stored pre-macro p10 / p90.

Writes outputs/experiments/macro_level_origin_available/{scores.parquet, summary.json}.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)

from celeris import hybrid  # noqa: E402
from celeris import macro_level as ML  # noqa: E402
from celeris import metrics as M  # noqa: E402

OUT = ROOT / "outputs"
EXPOUT = OUT / "experiments" / "macro_level_origin_available"
ORIGINS = ["2023-04", "2023-10", "2024-04", "2024-10", "2025-03"]
SEL, CONF = ORIGINS[:3], ORIGINS[3:]


def ref_month(t: str, origin: str) -> int:
    """Macro month the lag-2 feature reads for target t at `origin`, capped at the origin."""
    return min(ML.mi(t) - ML.LAG, ML.mi(origin))


def months_used(t: str, origin: str) -> tuple[int, int]:
    a = ref_month(t, origin)
    return a, a - 12


def feature_available(t: str, origin: str, mac: dict[int, float]) -> float:
    a, b = months_used(t, origin)
    return float(np.log(mac[a]) - np.log(mac[b]))


def panel(df: pd.DataFrame, p50: str, keys: list[str], mac, restricted: bool) -> pd.DataFrame:
    g = df.groupby(["origin", "Date"] + keys)[["y", p50]].sum().reset_index()
    g = g[(g.y > 0) & (g[p50] > 0)].copy()
    g["r"] = np.log(g.y / g[p50])
    g["t_i"] = g.Date.map(ML.mi)
    g["x"] = [feature_available(t, o, mac) if restricted else ML.feature(t, mac) for t, o in zip(g.Date, g.origin)]
    return g


def multipliers(pred: pd.DataFrame, restricted: bool, p50: str = ML.PRE) -> tuple[np.ndarray, dict]:
    """Same expanding scheme as macro_level.backtest_multipliers, with the feature chosen by `restricted`."""
    mac = ML._macro()
    clean = pred[pred.clean]
    Pco, Pfam = panel(clean, p50, [], mac, restricted), panel(clean, p50, ["Family_Code"], mac, restricted)
    order = {o: i for i, o in enumerate(ORIGINS)}
    families = sorted(pred.Family_Code.unique())
    mult, coefs = np.ones(len(pred)), {}
    for k, o in enumerate(ORIGINS):
        fit = ML._fit(Pco, Pfam, lambda P, k=k: P.origin.map(order).to_numpy() < k, ML.mi(o), families)
        coefs[o] = {"company_beta": fit["company_beta"], "company_pairs": fit["company_pairs"]}
        sel = (pred.origin == o).to_numpy()
        beta = pred.loc[sel, "Family_Code"].map({f: v["beta"] for f, v in fit["family"].items()}).fillna(fit["company_beta"])
        fx = (lambda t, o=o: feature_available(t, o, mac)) if restricted else (lambda t: ML.feature(t, mac))
        x = pred.loc[sel, "Date"].map({t: fx(t) for t in pred.loc[sel, "Date"].unique()})
        mult[sel] = np.exp(ML.SHRINK * beta.to_numpy() * x.to_numpy())
    return mult, coefs


def recal(train, test, mt, me):
    p_tr, q10_tr, q90_tr = train[ML.PRE].to_numpy() * mt, train.q10_pre_macro.to_numpy() * mt, train.q90_pre_macro.to_numpy() * mt
    c = hybrid.fit_calibration_groups(train.y, p_tr, q10_tr, q90_tr, train.cyc_k)
    lo_tr, hi_tr = hybrid.apply_calibration_groups(p_tr, q10_tr, q90_tr, train.cyc_k, c)
    top = hybrid.fit_top_decile(train.y, p_tr, lo_tr, hi_tr)
    p_te, q10_te, q90_te = test[ML.PRE].to_numpy() * me, test.q10_pre_macro.to_numpy() * me, test.q90_pre_macro.to_numpy() * me
    lo, hi = hybrid.apply_calibration_groups(p_te, q10_te, q90_te, test.cyc_k, c)
    return hybrid.apply_top_decile(p_te, lo, hi, top)


def loo_intervals(bt, m):
    lo, hi = np.zeros(len(bt)), np.zeros(len(bt))
    for o in ORIGINS:
        te = (bt.origin == o).to_numpy()
        lo[te], hi[te] = recal(bt[~te], bt[te], m[~te], m[te])
    return lo, hi


def score(bt, p, lo, hi, variant, coverage_method):
    rows = []
    for name, og in {**{o: [o] for o in ORIGINS}, "selection": SEL, "confirmation": CONF, "all": ORIGINS}.items():
        s = bt.origin.isin(og).to_numpy()
        d = bt[s].assign(_f=p[s])
        g = d.groupby(["origin", "Date"])[["y", "_f"]].sum()
        rows.append({"variant": variant, "subset": name, "coverage_method": coverage_method,
                     "row_wape": M.wape(d.y, d._f), "wape_month_total": M.wape(g.y, g._f), "bias": M.bias(d.y, d._f),
                     "coverage": float(((bt.y.to_numpy()[s] >= lo[s]) & (bt.y.to_numpy()[s] <= hi[s])).mean())})
    return rows


def main():
    EXPOUT.mkdir(parents=True, exist_ok=True)
    pred = pd.read_parquet(OUT / "backtest_predictions.parquet")
    m_cur, c_cur = multipliers(pred, restricted=False)
    stored = pred.macro_multiplier.to_numpy()
    assert np.allclose(m_cur, stored, rtol=0, atol=1e-12), "oracle rerun does not reproduce the stored multiplier"
    m_res, c_res = multipliers(pred, restricted=True)
    cl = pred.clean.to_numpy()
    bt = pred[cl].reset_index(drop=True)
    mr, mc = m_res[cl], m_cur[cl]
    base = bt[ML.PRE].to_numpy()
    rows = score(bt, base, bt.p10_pre_macro.to_numpy(), bt.p90_pre_macro.to_numpy(), "baseline (pre-macro)", "stored p10/p90")
    rows += score(bt, base * mr, *loo_intervals(bt, mr), "restricted (origin-available)", "loo recalibration")
    rows += score(bt, base * mc, *loo_intervals(bt, mc), "current (oracle macro path)", "loo recalibration")
    res = pd.DataFrame(rows)
    res.to_parquet(EXPOUT / "scores.parquet", index=False)
    held = int(sum((ML.mi(t) - ML.LAG) > ML.mi(o) for o, t in zip(bt.origin, bt.Date)))
    summary = {"variant": {"indicator": ML.INDICATOR, "form": ML.FORM, "lag": ML.LAG, "blend_w": ML.BLEND_W, "shrink": ML.SHRINK},
               "oracle_reproduces_stored_multiplier": True,
               "rows_with_held_feature": held, "clean_rows": int(len(bt)),
               "coefficients": {"restricted": c_res, "current": c_cur and {o: {"company_beta": v["company_beta"]} for o, v in c_cur.items()}},
               "multiplier_range": {"restricted": [float(mr.min()), float(mr.max())], "current": [float(mc.min()), float(mc.max())]},
               "scores": res.to_dict("records")}
    (EXPOUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(res.pivot_table(index="subset", columns="variant", values=["row_wape", "wape_month_total", "bias", "coverage"]).round(4).to_string())


if __name__ == "__main__":
    main()
