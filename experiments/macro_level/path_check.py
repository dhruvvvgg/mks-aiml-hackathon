"""Projected macro path check (diagnostic): Industrial_Util_Rate_Pct history (to 2026-10) against the csv
projection (2026-11..2028-05) on month-to-month change: std, lag-1 autocorrelation, sign changes per 12 months.
Writes outputs/experiments/macro_level_path_check/{path_check.json, path_check.png}."""
import json
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
OUTD = ROOT / "outputs" / "experiments" / "macro_level_path_check"
IND, LAST = "Industrial_Util_Rate_Pct", "2026-10"


def stats(s: pd.Series) -> dict:
    d = s.diff().dropna()
    sg = np.sign(d.to_numpy())
    sg = sg[sg != 0]
    flips = int((sg[1:] != sg[:-1]).sum())
    return {"months": int(len(s)), "changes": int(len(d)), "std_change": float(d.std()),
            "lag1_autocorr_change": float(d.autocorr(1)), "sign_changes": flips,
            "sign_changes_per_12m": float(flips / max(len(sg) - 1, 1) * 12)}


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    m = pd.read_parquet("data/clean/macro_clean.parquet").set_index("Date")[IND].astype(float).sort_index()
    hist, proj = m[m.index <= LAST], m[m.index > LAST]
    proj_w = m[m.index >= LAST]           # include 2026-10 so the first projected change is counted
    h_recent = m[(m.index >= "2023-01") & (m.index <= LAST)]
    out = {"indicator": IND, "history": stats(hist), "history_since_2023": stats(h_recent),
           "projection": {**stats(proj_w), "months": int(len(proj)), "first": proj.index[0], "last": proj.index[-1]}}
    (OUTD / "path_check.json").write_text(json.dumps(out, indent=1))
    fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    x = pd.PeriodIndex(m.index, freq="M").to_timestamp()
    ih = m.index <= LAST
    ax[0].plot(x[ih], m[ih], color="#2E5E8C", label="history")
    ax[0].plot(x[m.index >= LAST], m[m.index >= LAST], color="#B42318", label="csv projection")
    ax[0].set_ylabel(IND); ax[0].legend(frameon=False)
    d = m.diff()
    ax[1].bar(x[ih], d[ih], width=20, color="#2E5E8C")
    ax[1].bar(x[~ih], d[~ih], width=20, color="#B42318")
    ax[1].set_ylabel("month-to-month change")
    ax[1].set_title(f"std {out['history']['std_change']:.2f} history vs {out['projection']['std_change']:.2f} projection", fontsize=10)
    fig.tight_layout(); fig.savefig(OUTD / "path_check.png", dpi=120)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
