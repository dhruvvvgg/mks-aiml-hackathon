"""EV plateau switch (docs/DECISIONS.md D46, D54): what it changes and how fragile the decision is.

The switch holds EV parts at the flat cycle level when EV same-store growth before the origin is
below +10%. No backtest origin had an EV plateau, so the rule cannot be validated by a backtest;
this stage shows the judgement and its cost instead.

Writes
- outputs/ev_switch_sensitivity.parquet: EV forecast by month x family x region with the switch on
  (the forecast) and off, and the difference;
- outputs/ev_switch_thresholds.parquet: EV same-store growth at every backtest origin and at the
  forecast origin for several growth windows, and whether the switch fires at each threshold;
- outputs/ev_switch_versions.parquet: forecast by powertrain and by family for the three versions
  (switch on = the EV hold scenario, EV parts only; switch off = the forecast since D64; switch off; rejected mix-shift design that also moved
  ICE / Universal parts to their flat level and kept family totals fixed, D57);
- outputs/ev_switch_family_test.parquet: backtest evidence for D57, WAPE / bias of EV and non-EV
  parts with the ensemble and with each group rescaled to its flat cycle level;
- outputs/ev_switch.json: totals, year-over-year change with the switch on and off, and whether any
  threshold / window choice flips the decision at the forecast origin.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .data import load
from .paths import CLEAN, OUT

THRESHOLDS = (0.05, 0.10, 0.20)
WINDOWS = (3, 6, 12)          # months compared with the same months a year earlier
PRIOR = ("2024-11", "2026-05")  # the 19 months a year before the forecast window


def same_store_growth(D, o: int, window: int = 12) -> float:
    """EV demand in the last `window` months to origin column o vs the same months a year earlier,
    over EV series with demand in both periods. window=12 equals hybrid.ev_same_store_growth."""
    from .models import history
    Z = history(D, o)
    ev = (D.keys.Powertrain_Application == "EV").to_numpy()
    a = np.nansum(Z[ev, -window:], axis=1)
    b = np.nansum(Z[ev, -12 - window:-12], axis=1)
    both = (a > 0) & (b > 0)
    return float(a[both].sum() / b[both].sum() - 1) if both.any() else float("nan")


def run() -> dict:
    from .backtest import ORIGINS
    from .hybrid import EV_PLATEAU_GROWTH
    D = load()
    f = pd.read_parquet(OUT / "forecast_full.parquet")
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")

    ev = f[f.Powertrain_Application == "EV"]
    g = ev.groupby(["Date", "Family_Code", "Region"], as_index=False)[["p50_ev_switch_on", "p50"]].sum()
    g = g.rename(columns={"p50_ev_switch_on": "p50_switch_on", "p50": "p50_switch_off"})
    g["difference"] = g.p50_switch_on - g.p50_switch_off
    g.to_parquet(OUT / "ev_switch_sensitivity.parquet", index=False)

    vers = {"switch on (EV hold, scenario)": "p50_ev_switch_on", "switch off": "p50",
            "mix-shift design (rejected)": "p50_ev_switch_mix_shift"}
    vrows = []
    for dim in ["Powertrain_Application", "Family_Code"]:
        for k, v in f.groupby(dim)[list(vers.values())].sum().iterrows():
            vrows.append({"dimension": dim, "key": k, **{n: float(v[c]) for n, c in vers.items()}})
    vt = pd.DataFrame(vrows)
    vt["on_minus_off"] = vt["switch on (EV hold, scenario)"] - vt["switch off"]
    vt["mix_shift_minus_off"] = vt["mix-shift design (rejected)"] - vt["switch off"]
    vt.to_parquet(OUT / "ev_switch_versions.parquet", index=False)
    ft = family_test()
    ft.to_parquet(OUT / "ev_switch_family_test.parquet", index=False)

    origins = [(o, D.col(o)) for o in ORIGINS] + [("forecast 2026-10", D.T - 1)]
    rows = []
    for name, o in origins:
        for w in WINDOWS:
            gr = same_store_growth(D, o, w)
            for t in THRESHOLDS:
                rows.append({"origin": name, "window_months": w, "growth": gr, "threshold": t,
                             "switch_fires": bool(gr < t)})
    th = pd.DataFrame(rows)
    th.to_parquet(OUT / "ev_switch_thresholds.parquet", index=False)

    obs = p[p.demand.notna() & (p.Date >= PRIOR[0]) & (p.Date <= PRIOR[1])]
    prior_ev = float(obs.loc[obs.Powertrain_Application == "EV", "demand"].sum())
    on = float(np.floor(ev.p50_ev_switch_on + 0.5).sum())
    off = float(np.floor(ev.p50 + 0.5).sum())
    fc = th[th.origin == "forecast 2026-10"]
    bt = th[th.origin != "forecast 2026-10"]
    out = {"threshold_used": EV_PLATEAU_GROWTH, "window_used_months": 12,
           "ev_units_switch_on": on, "ev_units_switch_off": off, "ev_units_difference": on - off,
           "ev_prior_window_units": prior_ev,
           "ev_change_vs_prior_window_switch_on": on / prior_ev - 1,
           "ev_change_vs_prior_window_switch_off": off / prior_ev - 1,
           "forecast_origin_growth_by_window": {int(w): float(x) for w, x in
                                                fc.groupby("window_months").growth.first().items()},
           "forecast_origin_fires_all_choices": bool(fc.switch_fires.all()),
           "forecast_origin_fires_any_choice": bool(fc.switch_fires.any()),
           "backtest_origins_fire_any_choice": bool(bt.switch_fires.any()),
           "backtest_min_growth": float(bt.growth.min()),
           "company_units_by_version": {n: float(f[c].sum()) for n, c in vers.items()},
           "max_abs_family_change_mix_shift": float(vt[vt.dimension == "Family_Code"].mix_shift_minus_off.abs().max()),
           "units_note": "ev_units_* are sums of rounded point forecasts; ev_switch_versions.parquet sums unrounded P50.",
           "rule": "the hold fires only when 3, 6 and 12-month same-store EV growth are all below the threshold (D64); otherwise the forecast is the switch-off version and the hold is a scenario",
           "fires_in_forecast": bool(json.load(open(OUT / "forecast_checks.json"))["ev_plateau_switch"]),
           "explanation": ("The switch holds EV parts at their flat cycle level. EV units fall and the family and "
                           "company totals fall by the same amount; ICE and Universal parts are unchanged. An "
                           "earlier design also moved ICE and Universal parts to their flat level, which kept every "
                           "family total fixed and only shifted volume from EV to ICE and Universal parts; it was "
                           "rejected because that rescaling makes non-EV parts worse at every backtest origin (D57).")}
    with open(OUT / "ev_switch.json", "w") as fh:
        json.dump(out, fh, indent=2)
    return {k: out[k] for k in ["ev_units_difference", "forecast_origin_fires_all_choices",
                                "backtest_origins_fire_any_choice"]}


def family_test() -> pd.DataFrame:
    """Backtest (clean, live rows): EV and non-EV parts with the ensemble P50 and with that group
    rescaled per origin x family to its flat cycle level (the non-EV half of the rejected design)."""
    p = pd.read_parquet(OUT / "backtest_predictions.parquet")
    p = p[p.clean & ~p.dormant].copy()
    p["group"] = np.where(p.Powertrain_Application == "EV", "EV", "ICE and Universal")
    g = p.groupby(["origin", "Family_Code", "group"])
    p["rescaled"] = p.hybrid * (g.cycle.transform("sum") / g.hybrid.transform("sum").replace(0, np.nan)).fillna(1.0)
    rows = []
    for (grp, org), x in list(p.groupby(["group", "origin"])) + [((k, "all"), x) for k, x in p.groupby("group")]:
        for name, col in {"ensemble": "hybrid", "rescaled to flat cycle level": "rescaled"}.items():
            rows.append({"group": grp, "origin": org, "version": name,
                         "wape": float((x.y - x[col]).abs().sum() / x.y.sum()),
                         "bias": float(x[col].sum() / x.y.sum() - 1)})
    return pd.DataFrame(rows)
