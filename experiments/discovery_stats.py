"""Data facts quoted in the docs: order cycles, slot hit rate, closure months, lost accounts, replacement
volumes, price-increase buying, EV growth before each origin and the EV change in the forecast.

Everything is computed from the cleaned panel (data/clean/demand_panel.parquet, column `demand`, NaN =
unknown) and repo outputs (order_cycles, dormant_series, price_effects_segments, forecast_full).
Writes outputs/experiments/discovery_stats.parquet (origin "all" unless the fact is per origin).
Usage: python -m experiments.discovery_stats   (about 1 minute)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from experiments import common as C
from celeris import hybrid
from celeris.data import load, per_str

NAME = "discovery_stats"
PANEL = C.ROOT / "data" / "clean" / "demand_panel.parquet"
rows: list[dict] = []


def add(approach, variant, metric, value, origin="all"):
    rows.append(C.long(NAME, approach, variant, origin, metric, value))


def latest_regimes() -> pd.DataFrame:
    o = pd.read_parquet(C.OUT / "order_cycles.parquet")
    return o.sort_values("regime").groupby(["SKU_ID", "Region"]).tail(1)


def cycles(last):
    add("order cycles (latest regime per series)", "all series", "n_series", len(last))
    pop = last["mask"].map(lambda m: bin(int(m)).count("1"))
    groups = {"monthly (k=1)": last.k == 1, "every 2nd month (k=2)": last.k == 2,
              "every 3rd month, one slot": (last.k == 3) & (pop == 1),
              "every 3rd month, two slots (two on, one off)": (last.k == 3) & (pop == 2),
              "three-month patterns, all": last.k == 3, "other period (k=6)": last.k == 6,
              "no pattern fitted (k=0)": last.k == 0}
    for v, m in groups.items():
        add("order cycles (latest regime per series)", v, "n_series", int(m.sum()))
    add("order cycles (latest regime per series)", "other patterns incl. no pattern", "n_series",
        int(((last.k == 6) | (last.k == 0)).sum()))


def slots(p):
    x = p[p.demand.notna()]
    e, n = x[x.in_phase], x[~x.in_phase]
    add("order slots", "expected slot months", "n_months", len(e))
    add("order slots", "expected slot months", "order_rate", float((e.demand > 0).mean()))
    add("order slots", "months outside the slots", "n_months", len(n))
    add("order slots", "months outside the slots", "n_with_order", int((n.demand > 0).sum()))
    add("order slots", "months outside the slots", "order_rate", float((n.demand > 0).mean()))


def closures(p, last):
    mon = last[last.k == 1][["SKU_ID", "Region"]]
    d = p.merge(mon, on=["SKU_ID", "Region"])
    d = d[d.demand.notna()].assign(cal=lambda t: t.Date.str[5:].astype(int), z=lambda t: t.demand == 0)
    g0 = d.groupby(["SKU_ID", "Region", "cal"]).z.agg(["mean", "count"]).reset_index()
    for thr in (0.6, 0.8, 1.0):
        for miny in (3, 4, 5, 6):
            g = g0[(g0["count"] >= miny) & (g0["mean"] >= thr)]
            n = g[["SKU_ID", "Region"]].drop_duplicates().shape[0]
            v = f"calendar month at zero in >= {int(thr * 100)}% of years, >= {miny} years observed"
            add("closure months (monthly series)", v, "n_series", n)
            add("closure months (monthly series)", v, "share_of_monthly_series", n / len(mon))
    add("closure months (monthly series)", "monthly series", "n_series", len(mon))


def lost_accounts(p):
    dorm = pd.read_parquet(C.OUT / "dormant_series.parquet")
    dset = set(map(tuple, dorm[["SKU_ID", "Region"]].values))
    T = int(p.t.max())
    obs = p[p.demand.notna()]

    def scan(select, lo, hi):
        cases = resumed = 0
        ser, res = set(), set()
        for key, g in obs.groupby(["SKU_ID", "Region"]):
            if not select(key):
                continue
            g = g.sort_values("t")
            t, d = g.t.to_numpy(), g.demand.to_numpy()
            for o in range(int(t.min()) + 1, T):          # monthly origins; the last month has no future
                dd = d[t <= o]
                nz = np.flatnonzero(dd > 0)
                if len(nz) == 0:
                    continue
                run = len(dd) - 1 - nz[-1]               # observed zero months since the last order
                if lo <= run <= hi:
                    cases += 1
                    ser.add(key)
                    if (d[(t > o) & (t <= o + 19)] > 0).any():
                        resumed += 1
                        res.add(key)
        return cases, resumed, len(ser), len(res)

    for v, sel, lo in [("the 16 lost-account series, 3-19 zero months at the origin", lambda k: k in dset, 3),
                       ("all series, 6-19 zero months at the origin", lambda k: True, 6),
                       ("all series, 3-19 zero months at the origin", lambda k: True, 3)]:
        c, r, s, rs = scan(sel, lo, 19)
        add("lost accounts", v, "origin_series_cases", c)
        add("lost accounts", v, "cases_with_order_in_next_19_months", r)
        add("lost accounts", v, "series_with_cases", s)
        add("lost accounts", v, "series_that_resumed", rs)
    add("lost accounts", "dormant series list", "n_series", len(dorm))


def replacements(p):
    m = pd.read_parquet(C.ROOT / "data" / "clean" / "sku_master_clean.parquet").set_index("SKU_ID")
    q = p[p.demand.notna()].copy()
    q["o"] = pd.PeriodIndex(q.Date, freq="M").astype("int64")
    ratios = []
    for sku, r in m[m.Replaces_SKU.notna() & (m.Lifecycle_Status == "Active")].iterrows():
        L = pd.Period(r.Launch_Date, "M").ordinal
        s = q[(q.SKU_ID == sku) & (q.o >= L + 6) & (q.o <= L + 17)].groupby("Region").demand.mean().sum()
        b = q[(q.SKU_ID == r.Replaces_SKU) & (q.o >= L - 12) & (q.o < L)].groupby("Region").demand.mean().sum()
        ratios.append(s / b)
        add("replacement volume", f"{sku} replaces {r.Replaces_SKU}", "successor_to_predecessor_ratio", s / b)
    add("replacement volume", "six past replacements", "ratio_min", min(ratios))
    add("replacement volume", "six past replacements", "ratio_max", max(ratios))
    add("replacement volume", "six past replacements", "n_pairs", len(ratios))


def price_buying():
    s = pd.read_parquet(C.OUT / "price_effects_segments.parquet")
    x = s[(s.segment_type == "Sales_Channel") & (s.increase_year == 2023)]
    for r in x.itertuples():
        add("buying ahead of the announced 2023 price increase", r.segment, "december_excess_log", r.dec_excess)
        add("buying ahead of the announced 2023 price increase", r.segment, "december_excess_pct", np.expm1(r.dec_excess))
        add("buying ahead of the announced 2023 price increase", r.segment, "january_excess_log", r.jan_excess)
        add("buying ahead of the announced 2023 price increase", r.segment, "january_excess_pct", np.expm1(r.jan_excess))


def ev_growth(D, p):
    g = {o: hybrid.ev_same_store_growth(D, D.col(o)) for o in C.ORIGINS}
    for o, v in g.items():
        add("EV same-store growth, 12 months before the origin", o, "ev_same_store_growth_12m", v, origin=o)
    add("EV same-store growth, 12 months before the origin", "backtest origins", "min_growth", min(g.values()))
    fo = D.T - 1
    add("EV same-store growth, 12 months before the origin", f"forecast origin {per_str(D.t0 + fo)}",
        "ev_same_store_growth_12m", hybrid.ev_same_store_growth(D, fo), origin="forecast")
    add("EV same-store growth, 12 months before the origin", "switch threshold", "ev_plateau_growth", hybrid.EV_PLATEAU_GROWTH)

    f = pd.read_parquet(C.OUT / "forecast_full.parquet")
    ev = f.Powertrain_Application == "EV"
    prior = p[(p.Date >= "2024-11") & (p.Date <= "2026-05") & p.demand.notna() & (p.Powertrain_Application == "EV")].demand.sum()
    on = f.point_forecast[ev].sum()
    add("EV forecast against the 19 months 2024-11..2026-05", "with the regime switch (published forecast)",
        "ev_change", on / prior - 1)
    for col, how in [("hybrid_lgb", "LightGBM member alone (column hybrid_lgb, before lifecycle and event steps)"),
                     ("generative", "generative member alone (column generative)")]:
        add("EV forecast against the 19 months 2024-11..2026-05", how, "ev_change", f[col][ev & ~f.dormant].sum() / prior - 1)
    if "p50_ev_switch_off" in f:
        off = np.floor(f.p50_ev_switch_off[ev] + 0.5).sum()
        how = "switch off (column p50_ev_switch_off)"
        add("EV forecast against the 19 months 2024-11..2026-05", how, "ev_change", off / prior - 1)
    else:
        # recompute the pre-switch level: the switch rescales per family x (EV / other) so that the sum of
        # the ensemble over live rows equals the cycle total; every later step is a common factor
        pre = (0.5 * f.hybrid_lgb + 0.5 * f.generative).where(~f.dormant, 0.0)
        ok = pre.notna() & f.cycle.notna()
        grp = [f.Family_Code, np.where(ev, "EV", "other")]
        num = f.cycle.where(ok & ~f.dormant, 0.0).groupby(grp).transform("sum")
        den = pre.where(ok, 0.0).groupby(grp).transform("sum").replace(0, np.nan)
        fac = (num / den).where(ok)
        p50_off = (f.p50 / fac).where(ok & (fac > 0), f.p50)
        # rows the switch cannot touch (launches, lifecycle zeros) keep the published value
        off = np.floor(p50_off[ev] + 0.5).sum()
        add("EV forecast against the 19 months 2024-11..2026-05",
            "switch off (recomputed from hybrid_lgb, generative, cycle)", "ev_change", off / prior - 1)


def main():
    D = load()
    p = pd.read_parquet(PANEL, columns=["SKU_ID", "Region", "Date", "demand", "t", "in_phase", "Powertrain_Application"])
    last = latest_regimes()
    cycles(last)
    slots(p)
    closures(p, last)
    lost_accounts(p)
    replacements(p)
    price_buying()
    ev_growth(D, p)
    C.write_table(NAME, [pd.DataFrame(rows)])


if __name__ == "__main__":
    main()
