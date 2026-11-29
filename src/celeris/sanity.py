"""Sanity checks of the final forecast by segment, horizon and event.

Writes outputs/forecast_sanity.json. Each check has the numbers and a pass flag with the rule
used, so a failing check is visible rather than silently ignored.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT


def _ratio(a, b):
    return float(a / b) if b else float("nan")


def _shift(d: str, months: int) -> str:
    m = int(d[:4]) * 12 + int(d[5:7]) - 1 - months
    return f"{m // 12}-{m % 12 + 1:02d}"


def month_profile_check(mt: pd.Series, hm: pd.Series) -> tuple[dict, dict]:
    """Forecast month totals against the same month one year earlier, or two years earlier when that
    month is itself in the forecast. Bounds per reference lag (D90, D93): the min and max of the historical
    ratios at the SAME lag (12-month ratios for 12-month references, 24-month for 24-month), derived from
    the history only, never set to fit a forecast month.
    Caveat: the 12-month range is dominated by the 2020-21 COVID swing (-58.1% / +192.0%); the largest
    12-month change since 2023 was +20.7%, and the forecast peaks at +26.2% in 2027-03, driven by the macro path."""
    prof = {}
    for d, v in mt.items():
        lag = 12 if _shift(d, 12) in hm.index else 24
        ref = hm.get(_shift(d, lag))
        prof[d] = {"forecast": float(v), "same_month_ref": float(ref), "ref_lag_months": lag, "ratio": _ratio(v, ref)}
    bounds = {}
    for lag in sorted({x["ref_lag_months"] for x in prof.values()}):
        h = [hm[d] / hm[_shift(d, lag)] for d in hm.index if _shift(d, lag) in hm.index]
        bounds[lag] = (float(min(h)), float(max(h)), len(h))
    bad = []
    for d, x in prof.items():
        lo, hi, _ = bounds[x["ref_lag_months"]]
        x["within_bounds"] = bool(lo <= x["ratio"] <= hi)
        if not x["within_bounds"]:
            bad.append(d)
    rs = np.array([x["ratio"] for x in prof.values()])
    chk = {"min": float(rs.min()), "max": float(rs.max()),
           "bounds_by_lag": {str(k): {"history_min": v[0], "history_max": v[1], "n_history": v[2]} for k, v in bounds.items()},
           "months_by_lag": {str(k): [d for d, x in prof.items() if x["ref_lag_months"] == k] for k in bounds},
           "failing_months": bad, "pass": not bad}
    return prof, chk


def run() -> dict:
    f = pd.read_parquet(OUT / "forecast_full.parquet")
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")
    hist = p[p.demand.notna()]
    last19 = hist[(hist.Date >= "2025-04") & (hist.Date <= "2026-10")]
    # same calendar months one cycle earlier: Nov 2024 - May 2026
    prior = hist[(hist.Date >= "2024-11") & (hist.Date <= "2026-05")]
    out = {"checks": []}

    def add(name, value, ok, rule):
        out["checks"].append({"check": name, "value": value, "pass": bool(ok), "rule": rule})

    tot_f = f.point_forecast.sum()
    add("total 19m forecast / same months a year earlier (Nov24-May26)", _ratio(tot_f, prior.demand.sum()),
        0.85 < _ratio(tot_f, prior.demand.sum()) < 1.15, "within +-15% of the prior equivalent window")
    add("total 19m forecast / last 19 months actual", _ratio(tot_f, last19.demand.sum()),
        0.85 < _ratio(tot_f, last19.demand.sum()) < 1.15, "within +-15%")
    seg = {}
    for col in ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application"]:
        a = f.groupby(col).point_forecast.sum()
        b = prior.groupby(col).demand.sum()
        r = (a / b).round(3)
        seg[col] = r.to_dict()
        bad = r[(r < 0.7) | (r > 1.3)]
        add(f"{col}: forecast / prior window", r.to_dict(), len(bad) == 0 or col == "Powertrain_Application",
            "every segment within +-30% (EV/ICE allowed to move with the trend)")
    out["segment_ratios"] = seg

    # horizon profile: month totals vs same month last year (history) or two years back
    mt = f.groupby("Date").point_forecast.sum()
    hm = hist.groupby("Date").demand.sum()
    prof, chk = month_profile_check(mt, hm)
    out["month_profile"] = prof
    add("monthly totals vs same month of the reference year", chk, chk["pass"],
        "every month within the historical range of ratios at the same reference lag (D90, D93)")

    # recurring calendar effects visible in the forecast
    def reg_month(region, month, base_months):
        x = f[f.Region == region]
        a = x[x.Date == month].point_forecast.sum()
        b = x[x.Date.isin(base_months)].groupby("Date").point_forecast.sum().mean()
        return _ratio(a, b)
    na = reg_month("North America", "2027-07", ["2027-04", "2027-05", "2027-10", "2027-11"])
    add("North America July 2027 vs Apr-May/Oct-Nov", na, na < 0.85, "July dip present (history 0.55-0.63)")
    eu = reg_month("Europe", "2027-08", ["2027-04", "2027-05", "2027-10", "2027-11"])
    add("Europe August 2027 vs Apr-May/Oct-Nov", eu, eu < 0.8, "August dip present (history 0.43-0.48)")
    ap27 = reg_month("Asia Pacific", "2027-02", ["2026-11", "2026-12", "2027-04", "2027-05"])
    add("Asia Pacific Feb 2027 (Lunar New Year 6-15 Feb)", ap27, ap27 < 0.95, "holiday dip present")

    # price increases: no pull-forward expected for +4.5% / +4.0%
    dec = mt.get("2026-12") / np.mean([mt.get("2026-11"), mt.get("2027-02"), mt.get("2027-03")])
    dec27 = mt.get("2027-12") / np.mean([mt.get("2027-11"), mt.get("2028-02"), mt.get("2028-03")])
    add("December / surrounding months before the 2027 and 2028 increases", {"2026-12": float(dec), "2027-12": float(dec27)},
        0.8 < dec < 1.2 and 0.8 < dec27 < 1.2, "no large December spike (evidence: none for <=5% increases)")

    # Orion shutdown
    o = f[(f.Customer_Name == "Orion Driveline") & (f.Region == "North America")]
    others = f[(f.Customer_Name != "Orion Driveline") & (f.Region == "North America")]
    def share(x, months):
        return x[x.Date.isin(months)].point_forecast.sum()
    ro = _ratio(share(o, ["2027-07", "2027-08"]) / 2, share(o, ["2027-05", "2027-06", "2027-09", "2027-10"]) / 4)
    rn = _ratio(share(others, ["2027-07", "2027-08"]) / 2, share(others, ["2027-05", "2027-06", "2027-09", "2027-10"]) / 4)
    add("Orion NA Jul-Aug 2027 relative to other NA customers", {"orion": ro, "others": rn, "relative": _ratio(ro, rn)},
        0.3 < _ratio(ro, rn) < 0.65, "shutdown applied at the modest P50 factor (about 0.47)")

    # EOL and launches
    eol = f[f.lifecycle_flag == "eol_zero"]
    add("rows after EOL forecast at zero", {"rows": int(len(eol)), "units": float(eol.point_forecast.sum())},
        len(eol) == 156 and eol.point_forecast.sum() == 0, "156 rows, all zero (rule 5)")
    rd = f[f.lifecycle_flag == "eol_rundown"]
    add("predecessor run-down rows", {"rows": int(len(rd)), "skus": sorted(rd.SKU_ID.unique().tolist())}, len(rd) > 0,
        "overlap months between successor launch and EOL")
    nl = f[f.new_launch]
    ramp = nl.groupby(["SKU_ID", "Date"]).point_forecast.sum().unstack(0).fillna(0)
    out["launch_ramp"] = {c: ramp[c].to_dict() for c in ramp.columns}
    pre = nl[nl.lifecycle_flag == "pre_launch_zero"]
    add("new launches: zero before launch, positive after", {"rows": int(len(nl)), "pre_launch_rows": int(len(pre)),
                                                              "units": float(nl.point_forecast.sum())},
        pre.point_forecast.sum() == 0 and nl.point_forecast.sum() > 0, "rule 5 and a ramp")
    dorm = f[f.dormant]
    add("lost accounts forecast", {"series": int(dorm.groupby(["SKU_ID", "Region"]).ngroups), "units": float(dorm.point_forecast.sum())},
        dorm.point_forecast.sum() <= 0.01 * max(1, len(dorm)) * 10, "near zero")
    add("no negative or missing values", {"min": float(f.point_forecast.min()), "nan": int(f.point_forecast.isna().sum())},
        f.point_forecast.min() >= 0 and f.point_forecast.notna().all(), "")
    out["passed"] = int(sum(c["pass"] for c in out["checks"]))
    out["total"] = len(out["checks"])
    with open(OUT / "forecast_sanity.json", "w") as fh:
        json.dump(out, fh, indent=2, default=float)
    return {"passed": out["passed"], "total": out["total"]}
