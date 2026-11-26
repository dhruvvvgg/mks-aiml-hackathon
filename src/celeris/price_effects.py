"""Did customers buy ahead of the January price increases, and did January pay for it?

Method in plain words
---------------------
Each January 1 the list price goes up (2020-2026). Only the 2023 increase (9%) was
announced in advance (15 Nov 2022). If customers buy ahead, December is unusually
high and January unusually low. To measure that we:

1. Build the demand history per matched series (SKU x Region x Channel x Customer),
   using the cleaned, shortage-corrected demand.
2. For any month m, compare demand in m against a reference made of the months
   m-3, m-2, m+2 and m+3 (the months just before and after, leaving out the
   neighbouring months that a pull-forward would touch). The statistic is the log
   of that ratio. Only series that have all months in the window are counted, in
   both numerator and reference (matched series).
3. Each calendar month has its own normal level (seasonality), so the "excess"
   is the log ratio minus the median of that same calendar month across years.
4. Family ELA was supply-allocated between Dec 2020 and Mar 2023; any window that
   touches that period is dropped for ELA so shortages do not masquerade as price
   effects.
5. Noise is measured with placebos: the same statistic in months with no price
   event (Feb-Nov), once with and once without windows touching the COVID
   lockdown (Mar-Oct 2020). The p-value is the share of placebo months at least as
   extreme. Same-size random groups of series give the noise level a segment of
   that size would show by chance (fixed seed).
6. A regression of December excess on the increase percentage asks whether bigger
   increases cause more buying ahead, with and without 2023, plus per channel.
7. The pooled December excess of the three unannounced recent years (2024-2026,
   3.7-4.5%) is reported with a placebo-based 95% interval, and the smallest
   single-year effect the data could detect.

A December+January block (window Dec,Jan against Sep,Oct and Mar,Apr in the same
way) tests whether the January dip gives back the December rise (a shift in time,
not new demand).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from .paths import CLEAN, OUT

SEED = 12345
YEARS = list(range(2020, 2027))
N_PERM = 300
SEG_TYPES = ["Family_Code", "Region", "Sales_Channel", "Customer_Name"]
KEY = ["SKU_ID", "Region", "Sales_Channel", "Customer_Name"]
PLACEBO_MONTHS = list(range(2, 12))
Z95 = 1.96
Z95_ONE_SIDED = 1.645


def _increases(events: pd.DataFrame):
    ev = events
    pc = ev[(ev.Event_Type == "Price Change") & ev.Description.str.contains("list-price increase")]
    pc = pc[pc.Start_Month.astype(str).str.endswith("-01")].copy()
    pc["year"] = pc.Start_Month.astype(str).str[:4].astype(int)
    pc = pc[pc.year.isin(YEARS)].drop_duplicates("year").set_index("year")
    inc = {int(y): float(p) for y, p in pc.Pct.items()}
    ids = {int(y): str(i) for y, i in pc.Event_ID.items()}
    ann = ev[ev.Event_Type == "Announcement"].copy()
    ann = ann[ann.Description.str.contains("price increase")]
    announced = set()
    for r in ann.itertuples():
        y = int(str(r.Start_Month)[:4]) + (1 if int(str(r.Start_Month)[5:7]) >= 7 else 0)
        announced.add(y)
    return inc, announced, ids


def pullforward_view(ov: pd.DataFrame) -> pd.DataFrame:
    """Compact per-increase view of the canonical December / January excess.

    Kept for the dashboard and insights with the column names of the earlier
    drivers.py table. Every value is taken from price_effects_overall; nothing is
    estimated separately. The excess is the log ratio against the same calendar
    month's normal level (median over years), so *_ratio = exp(excess) is the
    month relative to its normal level and *_pct = exp(excess) - 1 is the percent change
    (the number to quote).
    """
    return pd.DataFrame({
        "Event_ID": ov.increase_event_id.values,
        "increase_year": ov.increase_year.values,
        "increase_pct": ov.increase_pct.values,
        "announced_early": ov.announced.values.astype(bool),
        "dec_ratio": np.exp(ov.dec_excess.values),
        "jan_ratio": np.exp(ov.jan_excess.values),
        "dec_excess_vs_typical": ov.dec_excess.values,
        "jan_excess_vs_typical": ov.jan_excess.values,
        "dec_excess_pct": np.expm1(ov.dec_excess.values),
        "jan_excess_pct": np.expm1(ov.jan_excess.values),
    })


class _Panel:
    def __init__(self, d: pd.DataFrame):
        self.months = pd.period_range("2019-01", "2026-10", freq="M")
        self.T = len(self.months)
        t = (pd.PeriodIndex(d.Date, freq="M") - self.months[0]).map(lambda x: x.n)
        d = d.assign(t=np.asarray(t))
        d["sid"] = d.groupby(KEY).ngroup()
        self.S = d.groupby("sid").first()[KEY + ["Family_Code"]].reset_index()
        self.N = len(self.S)
        self.M = np.full((self.N, self.T), np.nan)
        self.M[d.sid.values, d.t.values] = d.demand.values
        self.mo = np.array([m.month for m in self.months])
        self.sh0 = (2020 - 2019) * 12 + 11
        self.sh1 = (2023 - 2019) * 12 + 2
        self.cv0 = (2020 - 2019) * 12 + 2
        self.cv1 = (2020 - 2019) * 12 + 9
        self.ela = (self.S.Family_Code == "ELA").values

    def build(self, W, R):
        T, N, M = self.T, self.N, self.M
        Wm = np.full((N, T), np.nan)
        Rm = np.full((N, T), np.nan)
        for t in range(T):
            iw = [t + w for w in W]
            ir = [t + r for r in R]
            if min(iw + ir) < 0 or max(iw + ir) >= T:
                continue
            Wm[:, t] = M[:, iw].mean(1)
            Rm[:, t] = M[:, ir].mean(1)
        ok = ~np.isnan(Wm) & ~np.isnan(Rm)
        Wz = np.where(ok, Wm, 0.0)
        Rz = np.where(ok, Rm, 0.0)
        allo = sorted(W + R)
        bad = np.array([not (t + allo[-1] < self.sh0 or t + allo[0] > self.sh1) for t in range(T)])
        covid = np.array([not (t + allo[-1] < self.cv0 or t + allo[0] > self.cv1) for t in range(T)])
        Wx, Rx = Wz.copy(), Rz.copy()
        Wx[np.ix_(self.ela, bad)] = 0
        Rx[np.ix_(self.ela, bad)] = 0
        return dict(Wz=Wz, Rz=Rz, Wx=Wx, Rx=Rx, bad=bad, covid=covid)

    def logratio(self, mask, A, full=False):
        W, R = (A["Wz"], A["Rz"]) if full else (A["Wx"], A["Rx"])
        w = mask.astype(float) @ W
        r = mask.astype(float) @ R
        with np.errstate(all="ignore"):
            lr = np.log(w / r)
        lr[(w <= 0) | (r <= 0)] = np.nan
        return lr, w, r

    def excess(self, lr, minyrs=5):
        ex = np.full(self.T, np.nan)
        med = np.full(self.T, np.nan)
        for c in range(1, 13):
            ts = np.where(self.mo == c)[0]
            v = lr[ts]
            if np.isfinite(v).sum() >= minyrs:
                m = np.nanmedian(v)
                ex[ts] = v - m
                med[ts] = m
        return ex, med


def _tdec(y):
    return (y - 1 - 2019) * 12 + 11


def _tjan(y):
    return (y - 2019) * 12


def _p_up(x, vals):
    return (1 + np.sum(vals >= x)) / (1 + len(vals)) if np.isfinite(x) else np.nan


def _ols(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    X = np.c_[np.ones(n), x]
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ b
    s2 = e @ e / (n - 2)
    cov = s2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    t = b[1] / se[1]
    p = 2 * (1 - stats.t.cdf(abs(t), n - 2))
    return dict(n=int(n), slope=float(b[1]), se=float(se[1]), p=float(p),
                intercept=float(b[0]), resid_sd=float(np.sqrt(s2)), b=b, cov=cov)


def _reg(x, y, years, drop=()):
    sel = np.isfinite(y) & ~np.isin(years, list(drop))
    if sel.sum() < 4:
        return None
    r = _ols(np.asarray(x)[sel], np.asarray(y)[sel])
    return {k: r[k] for k in ("n", "slope", "se", "p")}


def run() -> dict:
    rng = np.random.default_rng(SEED)
    d = pd.read_parquet(CLEAN / "demand_panel.parquet",
                        columns=KEY + ["Date", "Family_Code", "demand"])
    events = pd.read_parquet(CLEAN / "events_clean.parquet")
    INC, announced, EVID = _increases(events)
    P = _Panel(d)
    S, N, T, mo = P.S, P.N, P.T, P.mo
    A1 = P.build([0], [-3, -2, 2, 3])
    AB = P.build([0, 1], [-3, -2, 3, 4])

    def placebo(ex, A, covid_out):
        sel = np.isin(mo, PLACEBO_MONTHS) & np.isfinite(ex)
        if covid_out:
            sel &= ~A["covid"]
        return ex[sel]

    segs = [("Overall", "All", np.ones(N, bool))]
    for ty in SEG_TYPES:
        for v in sorted(S[ty].unique()):
            segs.append((ty, v, (S[ty] == v).values))

    cells = {}
    plac = {}
    for ty, v, m in segs:
        full = ty == "Family_Code" and v == "ELA"
        lr, w, r = P.logratio(m, A1, full)
        ex, med = P.excess(lr)
        lrb, _, _ = P.logratio(m, AB, False)
        exb, _ = P.excess(lrb)
        plac[(ty, v)] = dict(all=placebo(ex, A1, False), nocovid=placebo(ex, A1, True))
        for y in YEARS:
            td, tj = _tdec(y), _tjan(y)
            cells[(ty, v, y)] = dict(
                dec=ex[td], jan=ex[tj], blk=exb[td],
                u_dec=w[td] - r[td] * np.exp(med[td]),
                u_jan=w[tj] - r[tj] * np.exp(med[tj]),
                conf=bool(full and (A1["bad"][td] or A1["bad"][tj])))

    type_plac = {}
    for ty in ["Overall"] + SEG_TYPES:
        type_plac[ty] = {k: np.concatenate([plac[(t2, v)][k] for t2, v, _ in segs if t2 == ty])
                         for k in ("all", "nocovid")}

    sd_all = float(type_plac["Overall"]["all"].std(ddof=1))
    sd_nc = float(type_plac["Overall"]["nocovid"].std(ddof=1))

    ex_blk, _ = P.excess(P.logratio(np.ones(N, bool), AB)[0])
    blk_placebo = ex_blk[np.isin(mo, [5, 6, 7]) & np.isfinite(ex_blk) & ~AB["covid"]]
    blk_sd = float(blk_placebo.std(ddof=1))

    ov_rows = []
    for y in YEARS:
        c = cells[("Overall", "All", y)]
        ov_rows.append(dict(
            increase_year=y, increase_pct=INC[y], announced=y in announced,
            increase_event_id=EVID[y],
            dec_excess=c["dec"], jan_excess=c["jan"],
            dec_p_placebo=_p_up(c["dec"], type_plac["Overall"]["all"]),
            dec_p_placebo_ex_covid=_p_up(c["dec"], type_plac["Overall"]["nocovid"]),
            dec_jan_block_excess=c["blk"],
            units_dec_excess=c["u_dec"], units_jan_excess=c["u_jan"]))
    ov = pd.DataFrame(ov_rows)

    # same-size random series groups (fixed membership across years)
    tD = np.array([_tdec(y) for y in YEARS])
    tDall = np.where(mo == 12)[0]
    posD = np.array([list(tDall).index(t) for t in tD])
    WDa, RDa = A1["Wx"][:, tDall], A1["Rx"][:, tDall]
    sizes = sorted({int(m.sum()) for ty, v, m in segs if ty != "Overall"})
    perm = {}
    for n in sizes:
        if n < 3 or n >= N:
            continue
        ex = np.empty((N_PERM, len(YEARS)))
        for b in range(N_PERM):
            idx = rng.choice(N, n, replace=False)
            w = WDa[idx].sum(0)
            r = RDa[idx].sum(0)
            with np.errstate(all="ignore"):
                lr = np.log(w / r)
            lr[(w <= 0) | (r <= 0)] = np.nan
            ex[b] = lr[posD] - np.nanmedian(lr)
        perm[n] = ex

    seg_rows = []
    for ty, v, m in segs:
        if ty == "Overall":
            continue
        pv = type_plac[ty]["all"]
        lo, hi = np.percentile(pv, 5), np.percentile(pv, 95)
        sd = float(pv.std(ddof=1))
        n = int(m.sum())
        for j, y in enumerate(YEARS):
            c = cells[(ty, v, y)]
            if c["conf"]:
                continue
            dec = c["dec"]
            outside = bool(np.isfinite(dec) and (dec > hi or dec < lo))
            row = dict(segment_type=ty, segment=v, increase_year=y, dec_excess=dec,
                       jan_excess=c["jan"], outside_placebo_90=outside, placebo_sd=sd,
                       n_series=n)
            if n in perm:
                col = perm[n][:, j]
                col = col[np.isfinite(col)]
                row["dec_p_same_size_random"] = _p_up(dec, col)
                row["same_size_random_sd"] = float(col.std(ddof=1))
            else:
                row["dec_p_same_size_random"] = np.nan
                row["same_size_random_sd"] = np.nan
            seg_rows.append(row)
    seg = pd.DataFrame(seg_rows)

    # regressions of December excess on increase %
    x = np.array([INC[y] for y in YEARS], float)
    ys = np.array(YEARS)
    dec_ov = ov.dec_excess.values
    regression = {"all_years": _reg(x, dec_ov, ys), "excl_2023": _reg(x, dec_ov, ys, (2023,)),
                  "by_channel": {}}
    for ch in sorted(S.Sales_Channel.unique()):
        yy = np.array([cells[("Sales_Channel", ch, y)]["dec"] for y in YEARS])
        regression["by_channel"][ch] = {"all_years": _reg(x, yy, ys),
                                        "excl_2023": _reg(x, yy, ys, (2023,))}

    # 2023 against the line fitted on the other six years
    sel = ys != 2023
    fit = _ols(x[sel], dec_ov[sel])
    xv = np.array([1, INC[2023]])
    pred = float(xv @ fit["b"])
    pse = float(np.sqrt(fit["resid_sd"] ** 2 + xv @ fit["cov"] @ xv))
    obs = float(dec_ov[ys == 2023][0])
    t23 = (obs - pred) / pse
    outlier = {"observed": obs, "predicted_from_other_years": pred, "t_stat": float(t23),
               "p": float(2 * (1 - stats.t.cdf(abs(t23), fit["n"] - 2)))}

    # unannounced recent years
    rec = [y for y in YEARS if y >= 2024]
    m3 = float(np.mean([dec_ov[YEARS.index(y)] for y in rec]))
    half = Z95 * sd_nc / np.sqrt(len(rec))
    pooled = {"years": rec, "mean_dec_excess": m3, "ci95": [m3 - half, m3 + half],
              "placebo_sd_used": sd_nc,
              "mean_dec_excess_pct": float(np.expm1(m3)),
              "ci95_pct": [float(np.expm1(m3 - half)), float(np.expm1(m3 + half))]}
    mde = Z95_ONE_SIDED * sd_nc

    p23 = float(ov.loc[ov.increase_year == 2023, "dec_p_placebo"].iloc[0])
    j23 = float(ov.loc[ov.increase_year == 2023, "jan_excess"].iloc[0])
    b23 = float(ov.loc[ov.increase_year == 2023, "dec_jan_block_excess"].iloc[0])
    e24 = float(ov.loc[ov.increase_year == 2024, "dec_excess"].iloc[0])
    pc = np.expm1  # human-facing numbers are percent changes = exp(log excess) - 1
    conclusion = (
        f"The announced {INC[2023]:.1f}% increase of 2023 produced a December percent change of "
        f"{pc(obs):+.1%} against the normal December (placebo p={p23:.3f}) followed by a January change of "
        f"{pc(j23):+.1%}; the Dec+Jan block change is {pc(b23):+.1%}, so the volume was shifted in time "
        f"rather than created. "
        f"It is an outlier against the other six years (t={t23:.1f}); the data cannot separate "
        f"'announced' from 'large'. For the unannounced {min(INC[y] for y in rec):.1f}-"
        f"{max(INC[y] for y in rec):.1f}% increases of {rec[0]}-{rec[-1]}, the December change pooled is "
        f"{pooled['mean_dec_excess_pct']:+.1%} (95% CI [{pooled['ci95_pct'][0]:+.1%}, {pooled['ci95_pct'][1]:+.1%}]; "
        f"{rec[0]} alone {pc(e24):+.1%}), so an uplift above about {pooled['ci95_pct'][1]:+.1%} is ruled out "
        f"and the best estimate is none. Single-year effects below {pc(mde):.1%} cannot be detected."
    )

    result = {
        "placebo_sd": {"all": sd_all, "ex_covid": sd_nc, "dec_jan_block": blk_sd},
        "regression": regression,
        "outlier_2023": outlier,
        "pooled_2024_2026": pooled,
        "min_detectable_single_year_effect": mde,
        "increase_pct": {str(k): v for k, v in INC.items()},
        "announced_years": sorted(announced),
        "conclusion": conclusion,
        "year_2023": {"dec_excess": obs, "jan_excess": j23, "block_excess": b23,
                      "dec_excess_pct": float(pc(obs)), "jan_excess_pct": float(pc(j23)),
                      "block_excess_pct": float(pc(b23))},
    }

    OUT.mkdir(parents=True, exist_ok=True)
    ov.to_parquet(OUT / "price_effects_overall.parquet", index=False)
    pullforward_view(ov).to_parquet(OUT / "price_pullforward.parquet", index=False)
    seg.to_parquet(OUT / "price_effects_segments.parquet", index=False)
    with open(OUT / "price_effects.json", "w") as f:
        json.dump(result, f, indent=2, default=float)
    return result
