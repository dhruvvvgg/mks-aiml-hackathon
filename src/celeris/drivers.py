"""Demand drivers: macro lead-lag, stability of the lag structure, EV shift, price pull-forward.

Outputs
- outputs/leadlag_long.parquet  : family x indicator x lag x period correlation (heatmap input)
- outputs/leadlag_table.parquet : best lag per family and indicator, full period and two halves
- outputs/ev_shift.parquet      : yearly demand by powertrain application and family
- outputs/price_pullforward.parquet : December / January effect per price increase
- outputs/drivers_summary.json
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .paths import CLEAN, OUT

INDICATORS = ["ISM_Manufacturing_PMI", "Auto_Production_YoY_Pct", "Vehicle_Inventory_Days",
              "Raw_Material_Cost_Index", "New_Vehicle_Orders_Index", "Industrial_Util_Rate_Pct",
              "Fuel_Price_Index", "EV_Adoption_Index"]
LEVEL_IS_GROWTH = {"Auto_Production_YoY_Pct"}   # already a year-over-year rate
MAX_LAG = 12
PERIODS = {"full": ("2020-04", "2026-10"), "first_half": ("2020-04", "2023-06"),
           "second_half": ("2023-07", "2026-10"), "ex_covid": ("2021-07", "2026-10")}


def family_growth(p: pd.DataFrame) -> pd.DataFrame:
    """YoY log growth of 3-month mean unconstrained demand per family.

    Uses only series active for the full 12 months compared (same-store growth), so launches,
    new regions (MEA from 2022) and discontinuations do not show up as macro effects.
    Ordering cycles and seasonality cancel in a 12-month difference.
    """
    d = p[["Family_Code", "SKU_ID", "Region", "Date", "demand_filled"]].copy()
    d["t"] = pd.PeriodIndex(d.Date, freq="M").astype("int64")
    w = d.pivot_table(index="t", columns=["SKU_ID", "Region"], values="demand_filled", aggfunc="sum")
    fam = pd.Series([c[0][:3] for c in w.columns], index=w.columns)
    out = {}
    for f in sorted(fam.unique()):
        x = w.loc[:, fam == f]
        sm = x.rolling(3).sum()
        both = sm.notna() & sm.shift(12).notna()
        cur = sm.where(both).sum(axis=1)
        prev = sm.shift(12).where(both).sum(axis=1)
        g = np.log(cur / prev).replace([np.inf, -np.inf], np.nan)
        out[f] = g
    g = pd.DataFrame(out)
    g.index = [str(pd.Period(ordinal=int(i), freq="M")) for i in g.index]
    return g


def indicator_changes(m: pd.DataFrame) -> pd.DataFrame:
    x = m.set_index("Date")[INDICATORS].astype(float)
    out = pd.DataFrame(index=x.index)
    for c in INDICATORS:
        out[c] = x[c] if c in LEVEL_IS_GROWTH else x[c].rolling(3).mean().diff(12)
    return out


def lead_lag(g: pd.DataFrame, ind: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for fam in g.columns:
        for c in ind.columns:
            for lag in range(0, MAX_LAG + 1):
                x = ind[c].shift(lag).reindex(g.index)
                y = g[fam]
                for pname, (a, b) in PERIODS.items():
                    sel = x.notna() & y.notna() & (g.index >= a) & (g.index <= b)
                    n = int(sel.sum())
                    r = float(np.corrcoef(x[sel], y[sel])[0, 1]) if n > 8 else np.nan
                    rows.append({"Family_Code": fam, "indicator": c, "lag": lag, "period": pname,
                                 "corr": r, "n": n})
    return pd.DataFrame(rows)


def best_lags(ll: pd.DataFrame) -> pd.DataFrame:
    """Best lag (largest |corr|) per family x indicator x period. The 95% band for a correlation
    of overlapping 12-month growth rates is wide: effective n is about n/12 independent years, so
    the band is reported with n_eff = n / 6 (half-overlap rule of thumb)."""
    v = ll.dropna(subset=["corr"])
    idx = v.groupby(["Family_Code", "indicator", "period"])["corr"].apply(lambda s: s.abs().idxmax())
    b = v.loc[idx.values].copy()
    b["n_eff"] = b["n"] / 6
    b["crit_95"] = 1.96 / np.sqrt(b["n_eff"].clip(lower=3))
    b["significant"] = b["corr"].abs() > b["crit_95"]
    t = b.pivot_table(index=["Family_Code", "indicator"], columns="period", values=["lag", "corr", "significant"],
                      aggfunc="first")
    t.columns = [f"{a}_{p}" for a, p in t.columns]
    t = t.reset_index()
    t["lag_shift_halves"] = (t["lag_second_half"] - t["lag_first_half"]).abs()
    t["stable"] = (t["lag_shift_halves"] <= 2) & (np.sign(t["corr_first_half"]) == np.sign(t["corr_second_half"])) \
        & t["significant_first_half"].astype(bool) & t["significant_second_half"].astype(bool)
    return t


def ev_shift(p: pd.DataFrame, m: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    d = p[p.demand.notna()].copy()
    d["Year"] = d.Date.str[:4].astype(int)
    y = d.groupby(["Year", "Powertrain_Application"]).demand.sum().unstack()
    share = y.div(y.sum(axis=1), axis=0)
    fam = d.groupby(["Year", "Family_Code", "Powertrain_Application"]).demand.sum().reset_index()
    full_years = [yr for yr in y.index if yr <= 2025]
    cagr = {c: float((y.loc[2025, c] / y.loc[2019, c]) ** (1 / 6) - 1) for c in y.columns}
    # same-store growth by powertrain (series present in both years) to separate launches from demand
    d["key"] = d.SKU_ID + "|" + d.Region
    ss = {}
    for c in y.columns:
        sub = d[d.Powertrain_Application == c]
        a = sub[sub.Year == 2023].groupby("key").demand.sum()
        b = sub[sub.Year == 2025].groupby("key").demand.sum()
        k = a.index.intersection(b.index)
        ss[c] = float(b[k].sum() / a[k].sum() - 1) if len(k) else np.nan
    ev = m.set_index("Date")["EV_Adoption_Index"]
    ev_y = ev.groupby(ev.index.str[:4].astype(int)).mean()
    share_corr = {c: float(np.corrcoef(share.loc[full_years, c], ev_y.loc[full_years])[0, 1]) for c in y.columns}
    # SKU counts by launch year and application
    summary = {"units_by_year": {int(k): {c: float(v) for c, v in r.items()} for k, r in y.iterrows()},
               "share_by_year": {int(k): {c: float(v) for c, v in r.items()} for k, r in share.iterrows()},
               "cagr_2019_2025": cagr, "same_store_growth_2023_2025": ss,
               "share_vs_ev_index_corr": share_corr,
               "ev_index_2019": float(ev_y.loc[2019]), "ev_index_2025": float(ev_y.loc[2025]),
               "ev_index_2028_05": float(ev.loc["2028-05"])}
    fam["share_in_family"] = fam.demand / fam.groupby(["Year", "Family_Code"]).demand.transform("sum")
    return fam, summary


def price_pullforward(p: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """December and January demand vs the surrounding months (Oct-Nov, Feb-Mar), per year.

    ratio_dec = Dec / mean(Oct, Nov, Feb, Mar); likewise for Jan. Compared with the size of the
    January price increase to test early buying.
    """
    tot = p[p.demand.notna() & (p.Family_Code != "ELA")].groupby("Date").demand.sum()
    pc = events[(events.Event_Type == "Price Change") & (events.Start_Month.str[5:] == "01")]
    rows = []
    for e in pc.itertuples(index=False):
        y = int(e.Start_Month[:4])
        ref = [f"{y - 1}-10", f"{y - 1}-11", f"{y}-02", f"{y}-03"]
        if not all(r in tot.index for r in ref) or f"{y - 1}-12" not in tot.index:
            continue
        base = tot[ref].mean()
        rows.append({"Event_ID": e.Event_ID, "increase_year": y, "increase_pct": e.Pct,
                     "announced_early": bool(((events.Event_Type == "Announcement") &
                                              (events.Start_Month.str[:4] == str(y - 1))).any()),
                     "dec_ratio": float(tot[f"{y - 1}-12"] / base), "jan_ratio": float(tot[f"{y}-01"] / base)})
    r = pd.DataFrame(rows)
    # typical Dec/Jan ratio (seasonal) estimated from the years with small increases
    small = r[r.increase_pct <= 5]
    r["dec_excess_vs_typical"] = r.dec_ratio / small.dec_ratio.median() - 1
    r["jan_excess_vs_typical"] = r.jan_ratio / small.jan_ratio.median() - 1
    return r


def run() -> dict:
    p = pd.read_parquet(CLEAN / "demand_panel.parquet")
    m = pd.read_parquet(CLEAN / "macro_clean.parquet")
    events = pd.read_parquet(CLEAN / "events_clean.parquet")
    g = family_growth(p)
    ind = indicator_changes(m)
    ll = lead_lag(g, ind)
    bt = best_lags(ll)
    fam_ev, ev_sum = ev_shift(p, m)
    pf = price_pullforward(p, events)
    ll.to_parquet(OUT / "leadlag_long.parquet", index=False)
    bt.to_parquet(OUT / "leadlag_table.parquet", index=False)
    fam_ev.to_parquet(OUT / "ev_shift.parquet", index=False)
    pf.to_parquet(OUT / "price_pullforward.parquet", index=False)
    g.reset_index(names="Date").to_parquet(OUT / "family_growth.parquet", index=False)
    top = (bt.assign(a=bt.corr_full.abs()).sort_values("a", ascending=False)
           .groupby("Family_Code").head(1)[["Family_Code", "indicator", "lag_full", "corr_full",
                                            "lag_first_half", "lag_second_half", "stable"]])
    summary = {"top_indicator_by_family": top.to_dict(orient="records"),
               "stable_pairs": int(bt.stable.sum()), "pairs": int(len(bt)),
               "ev": ev_sum, "price_pullforward": pf.to_dict(orient="records")}
    with open(OUT / "drivers_summary.json", "w") as fh:
        json.dump(summary, fh, indent=2, default=float)
    return {"leadlag_rows": len(ll), "stable_pairs": int(bt.stable.sum()), "pairs": len(bt)}
