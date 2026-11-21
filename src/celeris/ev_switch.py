"""EV plateau switch (docs/DECISIONS.md D46, D54): what it changes and how fragile the decision is.

The switch holds EV parts at the flat cycle level when EV same-store growth before the origin is
below +10%. No backtest origin had an EV plateau, so the rule cannot be validated by a backtest;
this stage shows the judgement and its cost instead.

Writes
- outputs/ev_switch_sensitivity.parquet: EV forecast by month x family x region with the switch on
  (the forecast) and off, and the difference;
- outputs/ev_switch_thresholds.parquet: EV same-store growth at every backtest origin and at the
  forecast origin for several growth windows, and whether the switch fires at each threshold;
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
    g = ev.groupby(["Date", "Family_Code", "Region"], as_index=False)[["p50", "p50_ev_switch_off"]].sum()
    g = g.rename(columns={"p50": "p50_switch_on", "p50_ev_switch_off": "p50_switch_off"})
    g["difference"] = g.p50_switch_on - g.p50_switch_off
    g.to_parquet(OUT / "ev_switch_sensitivity.parquet", index=False)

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
    on = float(np.floor(ev.p50 + 0.5).sum())
    off = float(np.floor(ev.p50_ev_switch_off + 0.5).sum())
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
           "backtest_min_growth": float(bt.growth.min())}
    with open(OUT / "ev_switch.json", "w") as fh:
        json.dump(out, fh, indent=2)
    return {k: out[k] for k in ["ev_units_difference", "forecast_origin_fires_all_choices",
                                "backtest_origins_fire_any_choice"]}
