"""Overall level as its own problem (docs/DECISIONS.md D43).

Port of the sprint 3 level_tab / level_eval experiments, logic unchanged. For every monthly origin from
2021-04 to 2025-03 and for four groupings (family x region, family x powertrain, powertrain, total) the
19-month actual total is compared with candidate level forecasts built from the same-store monthly
history of the group's series:
  cycle           the cycle model total (production level)
  snaive          the same 19 months one year earlier (last 12 months plus the first 7 of them)
  snaive_growth*  seasonal naive x damped 12-month growth (phi 0.25 / 0.5 / 1.0, factor clipped 0.5-1.5)
  cycle_growth*   cycle total x damped 12-month growth (phi 0.25 / 0.5), cycle_growth6_* the 6-month version
  avg_*           equal-weight averages
Periods (origin column): "choose" = origins 2021-04..2023-06, "test" = 2023-07..2025-03,
"late" = 2024-10..2025-03. Metrics: wape of the 19-month group totals, bias, mean absolute per-origin bias.
Usage: python -m experiments.level_models   (a few minutes)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from experiments import common as C
from celeris import backtest as B, models as S
from celeris.data import load, per_str

NAME = "level_models"
GROUP_NAMES = {"fr": "family x region", "fp": "family x powertrain", "pt": "powertrain", "tot": "total"}
PERIODS = {"choose": ("2021-04", "2023-06"), "test": ("2023-07", "2025-03"), "late": ("2024-10", "2025-03")}


def build_table(D):
    K = D.keys
    fam, reg, pt = K.Family_Code.to_numpy().astype(str), K.Region.to_numpy().astype(str), K.Powertrain_Application.to_numpy()
    cols = {"fr": np.char.add(np.char.add(fam, "|"), reg), "fp": np.char.add(np.char.add(fam, "|"), pt.astype(str)),
            "pt": pt, "tot": np.array(["T"] * len(fam))}
    rows, hist = [], {}
    for o in range(D.col("2021-04"), D.col("2025-03") + 1):
        F = S.cycle_model(D, o, 19)
        ev = B.eval_frame(D, o)
        ev["f"] = F[ev.sid, ev.h - 1]
        Z = S.history(D, o)
        for gname, col in cols.items():
            ec = col[ev.sid]
            for g in np.unique(ec):
                e = ev[ec == g]
                s = np.unique(e.sid)
                rows.append({"o": o, "origin": per_str(D.t0 + o), "grp": gname, "key": g, "y": e.y.sum(), "cyc": e.f.sum()})
                hist[len(rows) - 1] = np.nansum(Z[s][:, -48:], axis=0)
        print(per_str(D.t0 + o), flush=True)
    return pd.DataFrame(rows), hist


def main():
    D = load()
    T, H = build_table(D)
    F = np.array([(h[-12:].sum() + h[-12:-5].sum(), h[-12:].sum() / max(h[-24:-12].sum(), 1e-9),
                   h[-6:].sum() / max(h[-18:-12].sum(), 1e-9)) for h in (H[i] for i in range(len(T)))])
    T["sn"], T["g"], T["g6"] = F[:, 0], F[:, 1], F[:, 2]
    cand = {"cycle": T.cyc, "snaive": T.sn}
    for phi in [0.25, 0.5, 1.0]:
        cand[f"snaive_growth{phi}"] = T.sn * np.clip(1 + phi * (T.g - 1), 0.5, 1.5)
    for phi in [0.25, 0.5]:
        cand[f"cycle_growth{phi}"] = T.cyc * np.clip(1 + phi * (T.g - 1), 0.5, 1.5)
    cand["avg_cycle_snaive"] = (T.cyc + T.sn) / 2
    cand["avg_cycle_snaiveg0.5"] = (T.cyc + cand["snaive_growth0.5"]) / 2
    for phi in [0.25, 0.5]:
        cand[f"cycle_growth6_{phi}"] = T.cyc * np.clip(1 + phi * (T.g6 - 1), 0.5, 1.5)
    rows = []
    for grp, gname in GROUP_NAMES.items():
        for per, (a, b) in PERIODS.items():
            x = T[(T.grp == grp) & (T.origin >= a) & (T.origin <= b)]
            for k, v in cand.items():
                v = v[x.index]
                po = x.assign(f=v).groupby("origin").apply(lambda g: g.f.sum() / g.y.sum() - 1)
                for metric, val in [("wape", np.abs(x.y - v).sum() / x.y.sum()), ("bias", v.sum() / x.y.sum() - 1),
                                    ("abs_origin_bias", po.abs().mean())]:
                    rows.append(C.long(NAME, gname, k, per, metric, val))
    C.write_table(NAME, [pd.DataFrame(rows)])


if __name__ == "__main__":
    main()
