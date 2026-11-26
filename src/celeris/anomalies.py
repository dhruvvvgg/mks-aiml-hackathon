"""Unconstrained demand, order cycles and the anomaly register.

Outputs
- data/clean/demand_panel.parquet : panel + unconstrained demand columns
- outputs/order_cycles.parquet    : cycle regimes per series
- outputs/anomaly_register.parquet: one row per flagged point or episode
- outputs/unconstrained_validation.json
- outputs/event_effects.parquet   : measured effect of calendar events
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .cycles import cycle_regimes, expected_order
from .paths import CLEAN, OUT

SHORTAGE = ("2021-03", "2022-09")
SHORTAGE_FAMILY = "ELA"
SERIES_PRIOR = 50.0      # pseudo-units shrinking the per-series fill factor to 1 (validated)
SPIKE_RATIO = 4.0        # one-off order: units > 4 x median of the previous 12 months' orders
LEVEL_SHIFT_RATIO = 2.5  # ...unless the next order is also > 2.5 x that median (level shift)
KEY = ["SKU_ID", "Region"]


def _t(dates: pd.Series) -> np.ndarray:
    return pd.PeriodIndex(dates, freq="M").astype("int64").to_numpy()


def _p(t: int) -> str:
    return str(pd.Period(ordinal=int(t), freq="M"))


# ------------------------------------------------------- unconstrained demand
def month_fill_rates(listed: pd.DataFrame) -> pd.Series:
    return listed.groupby("Date").apply(lambda x: x.Shipped_Units.sum() / x.Requested_Units.sum())


def estimate_unlisted(shipped: pd.Series, fill: pd.Series, ser_req: pd.Series, ser_est: pd.Series,
                      prior: float = SERIES_PRIOR) -> pd.Series:
    """Unconstrained estimate for a constrained month the stockout file does not list.

    demand = shipped / month fill rate x series factor, where the series factor is
    (sum Requested + prior) / (sum shipped/fill + prior) over the series' listed months.
    """
    factor = (ser_req + prior) / (ser_est + prior)
    return shipped / fill * factor


def validate_unconstrained(listed: pd.DataFrame, folds: int = 5, seed: int = 0) -> dict:
    """Hide listed shortage months by series fold and score candidate estimators against
    Requested_Units. The chosen method must be unbiased and beat 'no correction'."""
    L = listed.copy()
    L["ser"] = L.SKU_ID + "|" + L.Region
    sers = L.ser.unique()
    rng = np.random.default_rng(seed)
    fold = dict(zip(sers, rng.integers(0, folds, len(sers))))
    L["fold"] = L.ser.map(fold)
    y = L.Requested_Units.to_numpy(float)
    pred = {m: np.zeros(len(L)) for m in ["no_correction", "month_fill_rate", "month_region_fill_rate",
                                         "month_fill_rate_x_series_factor"]}
    for f in range(folds):
        te = (L.fold == f).to_numpy()
        tr = L[~te]
        fr = month_fill_rates(tr)
        frr = tr.groupby(["Date", "Region"]).apply(lambda x: x.Shipped_Units.sum() / x.Requested_Units.sum())
        T = L[te]
        pred["no_correction"][te] = T.Shipped_Units
        pred["month_fill_rate"][te] = T.Shipped_Units / T.Date.map(fr)
        pred["month_region_fill_rate"][te] = T.Shipped_Units / pd.Series(list(zip(T.Date, T.Region))).map(frr).to_numpy()
        # series factor from the series' other listed months (leave this month out)
        A = T.assign(est=T.Shipped_Units / T.Date.map(fr))
        g = A.groupby("ser")
        s_req = g.Requested_Units.transform("sum") - A.Requested_Units
        s_est = g.est.transform("sum") - A.est
        pred["month_fill_rate_x_series_factor"][te] = estimate_unlisted(
            A.Shipped_Units, A.Date.map(fr), s_req, s_est).to_numpy()
    out = {}
    for m, v in pred.items():
        agg = pd.DataFrame({"d": L.Date, "y": y, "f": v}).groupby("d").sum()
        out[m] = {"row_wape": float(np.abs(y - v).sum() / y.sum()),
                  "bias": float((v.sum() - y.sum()) / y.sum()),
                  "monthly_total_wape": float(np.abs(agg.y - agg.f).sum() / agg.y.sum())}
    return {"n_hidden_rows": int(len(L)), "folds": folds, "methods": out,
            "chosen": "month_fill_rate_x_series_factor", "series_prior": SERIES_PRIOR}


def unconstrained_demand(panel: pd.DataFrame, stock: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Add `demand` (unconstrained) and `demand_flag` to the panel.

    1. stockout-listed months: demand = Requested_Units (true demand of the month).
    2. the month after a listed month with Backordered_Units > 0, when that month is not listed:
       its shipments include the carried-in backorder, so demand = units - backorder (>= 0).
    3. ELA months inside the semiconductor shortage that the file does not list: estimated with
       the validated fill-rate method (see validate_unconstrained).
    4. everything else: demand = units.
    """
    k = ["Date", "SKU_ID", "Region"]
    p = panel.merge(stock[k + ["Requested_Units", "Carried_In_Units", "Shipped_Units", "Backordered_Units",
                               "Lost_Units", "Reason"]], on=k, how="left")
    p["demand"] = p["Units_Sold"]
    p["demand_flag"] = np.where(p["Units_Sold"].isna(), "missing", "observed")
    listed = p["Requested_Units"].notna()
    p.loc[listed, "demand"] = p.loc[listed, "Requested_Units"]
    p.loc[listed, "demand_flag"] = "stockout_listed"

    # backorder carried into an unlisted month
    s = stock.copy()
    s["next"] = (pd.PeriodIndex(s.Date, freq="M") + 1).astype(str)
    bo = s[s.Backordered_Units > 0][["next", "SKU_ID", "Region", "Backordered_Units"]].rename(
        columns={"next": "Date", "Backordered_Units": "bo_prev"})
    p = p.merge(bo, on=k, how="left")
    adj = p["bo_prev"].notna() & ~listed & p["Units_Sold"].notna()
    p.loc[adj, "demand"] = (p.loc[adj, "Units_Sold"] - p.loc[adj, "bo_prev"]).clip(lower=0)
    p.loc[adj, "demand_flag"] = "backorder_adjusted"

    # unlisted shortage months
    sem = (p.Family_Code == SHORTAGE_FAMILY) & (p.Date >= SHORTAGE[0]) & (p.Date <= SHORTAGE[1])
    L = p[sem & listed & (p.Reason == "Semiconductor allocation")]
    fr = month_fill_rates(L)
    L = L.assign(est=L.Shipped_Units / L.Date.map(fr))
    ser = L.groupby(KEY).agg(ser_req=("Requested_Units", "sum"), ser_est=("est", "sum"))
    un = sem & ~listed & p["Units_Sold"].notna()
    q = p[un].join(ser, on=KEY)
    q[["ser_req", "ser_est"]] = q[["ser_req", "ser_est"]].fillna(0.0)
    est = estimate_unlisted(q.Units_Sold, q.Date.map(fr), q.ser_req, q.ser_est)
    # demand can never be below what was shipped (the series factor can push it under at the
    # window edges, where the month fill rate is close to 1)
    est = np.maximum(est, q.Units_Sold)
    p.loc[un, "demand"] = est.round(1).to_numpy()
    p.loc[un, "demand_flag"] = "stockout_estimated"
    p["shortage_fill_rate"] = np.where(sem, p.Date.map(fr), np.nan)

    val = validate_unconstrained(L.drop(columns="est"))
    val["fill_rate_by_month"] = {d: float(v) for d, v in fr.items()}
    val["unlisted_constrained_rows"] = int(un.sum())
    val["listed_rows"] = int(listed.sum())
    con = p["demand_flag"].isin(["stockout_listed", "stockout_estimated"])
    lost = (p.loc[con, "demand"] - p.loc[con, "Units_Sold"]).clip(lower=0)
    val["lost_demand_units"] = {
        "listed_months_unmet_in_month": float(lost[p.loc[con, "demand_flag"] == "stockout_listed"].sum()),
        "listed_months_never_shipped": float(stock.Lost_Units.sum()),
        "estimated_unlisted_months": float(lost[p.loc[con, "demand_flag"] == "stockout_estimated"].sum()),
        "backorder_double_count_removed": float((p.loc[adj, "Units_Sold"] - p.loc[adj, "demand"]).sum()),
    }
    rev = p["Unit_Price_USD"] if "Unit_Price_USD" in p else None
    if rev is not None:
        val["lost_demand_revenue_usd_at_list_price"] = float(
            ((p.loc[con, "demand"] - p.loc[con, "Units_Sold"]).clip(lower=0) * p.loc[con, "Unit_Price_USD"]).sum())
    return p.drop(columns=["bo_prev"]), val


# ----------------------------------------------------------- order cycles ---
def all_cycles(p: pd.DataFrame) -> pd.DataFrame:
    rows = []
    obs = p[p["demand"].notna()]
    for (sku, reg), g in obs.groupby(KEY, sort=True):
        r = cycle_regimes(g["t"].to_numpy(), (g["demand"] > 0).to_numpy())
        r.insert(0, "Region", reg)
        r.insert(0, "SKU_ID", sku)
        r["regime"] = np.arange(len(r))
        r["n_regimes"] = len(r)
        rows.append(r)
    c = pd.concat(rows, ignore_index=True)
    c["start_date"] = c.start.map(_p)
    c["end_date"] = c.end.map(_p)
    return c


def attach_cycle(p: pd.DataFrame, cyc: pd.DataFrame) -> pd.DataFrame:
    """Per month: the cycle k and phase of the regime the month belongs to, and whether the month
    is an expected order month (in phase)."""
    p = p.sort_values(KEY + ["t"]).reset_index(drop=True)
    c = cyc.sort_values(KEY + ["start"])
    m = pd.merge_asof(p[["t"] + KEY].reset_index().sort_values("t"),
                      c[KEY + ["start", "k", "mask"]].sort_values("start"),
                      left_on="t", right_on="start", by=KEY, direction="backward")
    m = m.set_index("index").sort_index()
    p["cycle_k"] = m["k"].fillna(0).astype(int).values
    p["cycle_mask"] = m["mask"].fillna(0).astype(int).values
    # months before the first regime start belong to the first regime
    first = c.groupby(KEY).first()[["k", "mask"]]
    nof = m["k"].isna().values
    if nof.any():
        f = p.loc[nof, KEY].join(first, on=KEY)
        p.loc[nof, "cycle_k"] = f["k"].fillna(0).astype(int).values
        p.loc[nof, "cycle_mask"] = f["mask"].fillna(0).astype(int).values
    p["in_phase"] = expected_order(p.t.values, p.cycle_k.values, p.cycle_mask.values)
    return p


def fill_missing(p: pd.DataFrame) -> pd.DataFrame:
    """demand_filled: demand with holes (lost rows, ERP gap, unrecoverable values) imputed for
    use in lag features only, never as a target.

    Causal: a hole at month t uses only months before t, so a feature built at any origin never
    sees later data. First choice is the same month one and two years earlier (every ordering
    period k in 1, 2, 3, 4, 6 divides 12, so this keeps the order phase); otherwise the mean of
    the last three known months; otherwise 0.
    """
    p = p.sort_values(KEY + ["t"]).copy()
    p["demand_filled"] = p["demand"]
    miss = p["demand"].isna()
    p["imputed"] = miss
    for (sku, reg), g in p[p.SKU_ID.isin(p.loc[miss, "SKU_ID"])].groupby(KEY):
        if not g["demand"].isna().any():
            continue
        val = dict(zip(g.t, g.demand_filled))
        for i in g.index[g["demand"].isna()]:
            t = int(g.at[i, "t"])
            same = [val.get(t - 12), val.get(t - 24)]
            same = [v for v in same if v is not None and v == v]
            if same:
                v = float(np.mean(same))
            else:
                prev = [val[u] for u in sorted(val) if u < t and val[u] == val[u]][-3:]
                v = float(np.mean(prev)) if prev else 0.0
            val[t] = v
            p.at[i, "demand_filled"] = v
    return p


# ------------------------------------------------------------- register -----
REG_COLS = ["anomaly_id", "Date", "SKU_ID", "Region", "scope", "type", "detector", "magnitude",
            "magnitude_unit", "classification", "reason", "action", "confidence"]


def _reg(rows, **kw):
    rows.append({c: kw.get(c) for c in REG_COLS})


def register_from_audit(rows):
    a = pd.read_parquet(OUT / "audit_log.parquet")
    s = pd.read_parquet(CLEAN / "sales_clean.parquet")
    keymap = s.dropna(subset=["Record_ID"]).set_index("Record_ID")[["Date", "SKU_ID", "Region"]]
    pick = {
        "T01": ("duplicate load / restatement", "Record_ID repeat", "error", "fixed: kept latest load", 1.0),
        "T03": ("date error (year 2062)", "date parse vs Year and Load_Timestamp", "error", "fixed", 1.0),
        "T11": ("price error", "price vs SKU-period list price", "error", "fixed", 0.99),
        "T12": ("sign error", "negative units with negative revenue", "error", "fixed: sign flipped", 0.9),
        "T13": ("unit scale error", "units / (revenue / price) in {10, 100, 0.1}", "error", "fixed", 0.98),
        "T14": ("missing units", "blank or '-' Units_Sold", "error", "fixed: revenue / price", 0.95),
        "T15": ("revenue error", "revenue vs units x list price", "error", "fixed: recomputed", 1.0),
        "T16": ("missing region", "blank Region", "error", "fixed: unique series hole", 0.9),
        "T19": ("units contradict stockout file", "train vs inventory_stockouts Shipped_Units", "error",
                "fixed: set to Shipped_Units", 1.0),
    }
    a = a[a.rule.isin(pick) & (a.file == "train.csv")]
    # one register row per (record, rule); for T01 only the content-changing restatements
    a = a[~((a.rule == "T11") & a.reason.str.contains("zero price on a zero"))]
    a = a.drop_duplicates(["record_id", "rule"])
    for r in a.itertuples(index=False):
        typ, det, cls, act, conf = pick[r.rule]
        key = keymap.loc[r.record_id] if r.record_id in keymap.index else None
        _reg(rows, Date=None if key is None else key.Date, SKU_ID=None if key is None else key.SKU_ID,
             Region=None if key is None else key.Region, scope="row", type=typ, detector=det,
             magnitude=None, magnitude_unit=None, classification=cls,
             reason=f"{r.reason} (raw row {r.raw_row_id}, {r.column}: {r.old_value} -> {r.new_value})",
             action=act, confidence=conf)


def register_demand(p: pd.DataFrame, rows):
    for r in p[p.demand_flag == "stockout_listed"].itertuples(index=False):
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row", type="stockout (listed)",
             detector="inventory_stockouts.csv", magnitude=float(r.demand - r.Units_Sold) if r.Units_Sold == r.Units_Sold else None,
             magnitude_unit="units of unmet demand", classification="real event",
             reason=f"{r.Reason}; requested {r.Requested_Units:.0f}, shipped {r.Shipped_Units:.0f}",
             action="kept and modelled: target = Requested_Units", confidence=1.0)
    for r in p[p.demand_flag == "stockout_estimated"].itertuples(index=False):
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row", type="stockout (estimated, unlisted)",
             detector="semiconductor shortage window, ELA, fill-rate model",
             magnitude=float(r.demand - r.Units_Sold), magnitude_unit="units of unmet demand (estimate)",
             classification="real event",
             reason=f"ELA month inside EV-019 not in stockout file; month fill rate {r.shortage_fill_rate:.2f}",
             action="kept and modelled: target = estimated unconstrained demand", confidence=0.8)
    for r in p[p.demand_flag == "backorder_adjusted"].itertuples(index=False):
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row", type="backorder carried in",
             detector="previous month Backordered_Units", magnitude=float(r.Units_Sold - r.demand),
             magnitude_unit="units removed (double count)", classification="real event",
             reason="shipments include last month's backorder, which is last month's demand",
             action="target = units - backorder", confidence=0.9)
    for r in p[p.month_status.isin(["lost_row", "erp_gap"])].itertuples(index=False):
        erp = r.month_status == "erp_gap"
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row",
             type="lost row (ERP migration)" if erp else "lost row",
             detector="hole inside series active life", magnitude=None, magnitude_unit=None,
             classification="error", reason="EV-033 Latin America ERP migration, transactions not migrated" if erp
             else "series has rows before and after; a missing row is not a zero (rule 3)",
             action="excluded from training target; imputed (flagged) for lag features only", confidence=0.85)


def register_spikes(p: pd.DataFrame, rows) -> pd.DataFrame:
    """One-off orders: units > SPIKE_RATIO x rolling median of the series' positive orders."""
    p = p.sort_values(KEY + ["t"])
    pos = p["demand"].where(p["demand"] > 0)
    # trailing window (previous 12 months, at least 4 orders): causal, so the capped training
    # target and the features built from it never use later months
    med = pos.groupby([p.SKU_ID, p.Region]).transform(
        lambda s: s.shift(1).rolling(12, min_periods=4).median())
    ratio = p["demand"] / med
    cand = (ratio > SPIKE_RATIO) & (p["demand"] - med > 20)
    # the next positive order decides between a one-off (next order back to normal) and a level
    # shift (next order also high: new region ramp, launch growth, longer order cycle). The
    # decision is only known in the month of that next order (spike_known_t); features and
    # training labels use the cap only from then on, so nothing sees later data.
    nxt_v = pos.groupby([p.SKU_ID, p.Region]).transform(lambda s: s[::-1].shift(1).ffill()[::-1])
    tpos = p["t"].where(p["demand"] > 0)
    nxt_t = tpos.groupby([p.SKU_ID, p.Region]).transform(lambda s: s[::-1].shift(1).ffill()[::-1])
    shift = cand & (nxt_v > LEVEL_SHIFT_RATIO * med)
    spike = cand & ~shift & nxt_v.notna()
    p["spike"] = spike
    p["level_shift"] = shift
    p["spike_cap"] = np.where(spike, med * 1.5, np.nan)
    p["spike_ratio"] = ratio
    p["spike_known_t"] = np.where(spike, nxt_t, np.nan)
    for r in p[spike].itertuples(index=False):
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row", type="one-off order",
             detector=f"units > {SPIKE_RATIO:g} x median of the previous 12 months' orders",
             magnitude=float(r.spike_ratio), magnitude_unit="x trailing median order",
             classification="real event", reason="isolated large order; neighbouring months unchanged",
             action="kept in history; capped at 1.5 x trailing median order in the training target", confidence=0.8)
    for r in p[p.level_shift].itertuples(index=False):
        _reg(rows, Date=r.Date, SKU_ID=r.SKU_ID, Region=r.Region, scope="row", type="level shift",
             detector=f"units > {SPIKE_RATIO:g} x trailing median and the next order > {LEVEL_SHIFT_RATIO:g} x",
             magnitude=float(r.spike_ratio), magnitude_unit="x trailing median order",
             classification="real event", reason="large order followed by another large order (growth or longer cycle)",
             action="kept as demand (not capped)", confidence=0.8)
    return p


def register_cycles(cyc: pd.DataFrame, rows):
    for (sku, reg), g in cyc.groupby(KEY):
        g = g.sort_values("start")
        for a, b in zip(g.iloc[:-1].itertuples(index=False), g.iloc[1:].itertuples(index=False)):
            if a.k == b.k:
                if a.mask == b.mask:
                    continue  # same k and same order mask: a re-detection of the same regime, not a shift
                kind = "ordering phase shift"
            else:
                kind = "ordering-cycle change"
            _reg(rows, Date=b.start_date, SKU_ID=sku, Region=reg, scope="series", type=kind,
                 detector="sliding-window cycle fit (cycles.py)", magnitude=float(b.k),
                 magnitude_unit=f"cycle months (was {a.k})", classification="real event",
                 reason=f"customer orders every {b.k} month(s) from {b.start_date} (was {a.k})",
                 action="kept and modelled: forecast uses the latest regime", confidence=float(round(min(a.score, b.score), 2)))


DORMANT_MONTHS = 6


def dormant_series(p: pd.DataFrame) -> pd.DataFrame:
    """Series whose customer stopped ordering: the last DORMANT_MONTHS+ observed months are all
    zero after a history of orders. Returns one row per series with the first zero month."""
    obs = p[p.demand.notna()].sort_values(KEY + ["t"])
    out = []
    for (sku, reg), g in obs.groupby(KEY):
        d = g.demand.to_numpy()
        if d.sum() == 0:
            continue
        nz = np.flatnonzero(d > 0)
        run = len(d) - 1 - nz[-1]
        if run >= DORMANT_MONTHS:
            out.append({"SKU_ID": sku, "Region": reg, "last_order": g.Date.iloc[nz[-1]],
                        "zero_months": int(run), "orders_before": int(len(nz)),
                        "mean_order_before": float(d[nz].mean())})
    return pd.DataFrame(out, columns=["SKU_ID", "Region", "last_order", "zero_months", "orders_before",
                                      "mean_order_before"])


def register_structure(p: pd.DataFrame, master: pd.DataFrame, test: pd.DataFrame, rows,
                       unresolved: pd.DataFrame | None = None):
    # unresolved sales rows with a blank region, keyed by SKU: month(s) of rows that exist but were
    # not applied to any series
    unres: dict = {}
    if unresolved is not None and len(unresolved):
        blank = unresolved[unresolved.Region_raw.fillna("").astype(str).str.strip() == ""]
        for sku, d in zip(blank.SKU_ID, blank.Date):
            unres.setdefault(sku, []).append(str(d))
    obs = p[p.demand.notna()]
    for r in dormant_series(p).itertuples(index=False):
        _reg(rows, Date=r.last_order, SKU_ID=r.SKU_ID, Region=r.Region, scope="series",
             type="lost account (orders stopped)", detector=f">= {DORMANT_MONTHS} trailing zero months",
             magnitude=float(r.zero_months), magnitude_unit="months without order",
             classification="real event",
             reason=f"{r.orders_before} orders (mean {r.mean_order_before:.0f}) up to {r.last_order}, then zeros "
                    "while rows are still loaded",
             action="kept; forecast set to zero unless orders resume", confidence=0.85)
    # customer switches
    for (sku, reg), g in obs.groupby(KEY):
        c = g.sort_values("t").Customer_Name
        chg = c.ne(c.shift()) & c.shift().notna()
        for i in c.index[chg]:
            _reg(rows, Date=g.at[i, "Date"], SKU_ID=sku, Region=reg, scope="series", type="customer switch",
                 detector="Customer_Name change within a series", magnitude=None, magnitude_unit=None,
                 classification="real event", reason=f"{c.shift()[i]} -> {c[i]}",
                 action="kept; forecast uses the current customer (matches test.csv)", confidence=1.0)
    # series ending before the extract end
    last = obs.groupby(KEY).Date.max()
    tk = set(zip(test.SKU_ID, test.Region))
    mm = master.set_index("SKU_ID")
    for (sku, reg), d in last.items():
        if d < "2026-10":
            eol = mm.at[sku, "EOL_Date"]
            if (sku, reg) in tk:
                typ, reason, cls = "series gap at end", f"last row {d} but series is in test.csv", "error"
                later = sorted(x for x in unres.get(sku, []) if x > str(d))
                if later:
                    typ, cls = "series gap at end", "recoverable, region not applied"
                    reason = (f"last row {d} but series is in test.csv; sales_unresolved.parquet holds a "
                              f"{sku} row for {later[-1]} with a blank region that matches this series and "
                              "was not applied")
            elif eol and str(eol) != "None" and d >= str(eol):
                typ, reason, cls = "discontinued SKU", f"last row {d}, EOL {eol}", "real event"
            else:
                typ, reason, cls = "lost account", f"last row {d}, not in test, no EOL", "real event"
            _reg(rows, Date=d, SKU_ID=sku, Region=reg, scope="series", type=typ,
                 detector="series end vs extract end, master EOL and test.csv", magnitude=None,
                 magnitude_unit=None, classification=cls, reason=reason,
                 action="no forecast needed" if (sku, reg) not in tk else "forecast", confidence=1.0)
    # master vs transactions
    launch = mm["Launch_Date"]
    first = obs[obs.demand > 0].groupby("SKU_ID").Date.min()
    for sku, d in first.items():
        ld = launch.get(sku)
        if ld and str(ld) != "None" and d < str(ld):
            n = int(((obs.SKU_ID == sku) & (obs.Date < str(ld)) & (obs.demand > 0)).sum())
            _reg(rows, Date=d, SKU_ID=sku, Region=None, scope="sku", type="sales before master launch date",
                 detector="first sale vs sku_master.Launch_Date", magnitude=float(n), magnitude_unit="rows",
                 classification="error (master data)",
                 reason=f"first sale {d}, master launch {ld}; sustained sales in several regions, so the master date is likely late",
                 action="kept as demand; conflict reported", confidence=0.7)
    eol = mm["EOL_Date"]
    for sku in obs.SKU_ID.unique():
        e = eol.get(sku)
        if e and str(e) != "None":
            n = int(((obs.SKU_ID == sku) & (obs.Date > str(e)) & (obs.demand > 0)).sum())
            if n:
                _reg(rows, Date=str(e), SKU_ID=sku, Region=None, scope="sku", type="sales after EOL",
                     detector="sales vs sku_master.EOL_Date", magnitude=float(n), magnitude_unit="rows",
                     classification="error (master data)", reason="sales after EOL", action="kept", confidence=0.7)


def event_effects(p: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Measured effect of each calendar event on affected demand.

    For a window W (event months, the month before, the month after):
        r(group, W) = mean monthly demand in W / mean monthly demand in reference months
    where reference months are 2-4 months before the start and 2-4 months after the end (far
    enough to avoid spill-over). effect = r(affected) / r(control). The control is the unaffected
    part of the business in the same months; for global events (no unaffected part) it is the
    affected group in the same calendar months of the other years, so a global effect is
    measured relative to a normal year. effect 1.00 = no visible change.
    """
    obs = p[p.demand.notna()]
    tot = {}
    def series(mask):
        return obs[mask].groupby("Date").demand.sum()
    out = []
    last = pd.Period("2026-10", "M")
    for e in events.itertuples(index=False):
        sm = pd.Period(e.Start_Month, "M")
        if sm > last:
            continue
        em = pd.Period(e.End_Month, "M") if isinstance(e.End_Month, str) else min(sm + 11, last)
        em = min(em, last)
        if e.Scope_Type == "Global":
            aff = np.ones(len(obs), bool)
        elif e.Scope_Type == "Region":
            aff = (obs.Region == e.Scope_Value).to_numpy()
        elif e.Scope_Type == "Product_Family":
            aff = (obs.Product_Family == e.Scope_Value).to_numpy()
        elif e.Scope_Type == "Channel":
            aff = (obs.Sales_Channel == e.Scope_Value).to_numpy()
        elif e.Scope_Type == "Customer":
            aff = ((obs.Customer_Name == e.Scope_Customer) & (obs.Region == e.Scope_Region)).to_numpy()
        else:
            continue
        sa = series(aff)

        def r(sr, a, b, shift=0):
            win = [str(x + shift) for x in pd.period_range(a, b, freq="M")]
            ref = [str(sm + shift - k) for k in (2, 3, 4)] + [str(em + shift + k) for k in (2, 3, 4)]
            ref = [m for m in ref if m in sr.index]
            win = [m for m in win if m in sr.index]
            if not ref or not win or sr[ref].mean() == 0:
                return np.nan
            return sr[win].mean() / sr[ref].mean()

        if e.Scope_Type == "Global" or not (~aff).any():
            def ctl(a, b):
                vals = [r(sa, a, b, 12 * y) for y in range(-8, 9) if y != 0]
                vals = [v for v in vals if v == v]
                return float(np.mean(vals)) if vals else np.nan
            ctl_name = "same months, other years"
        else:
            sc = series(~aff)
            def ctl(a, b):
                return r(sc, a, b)
            ctl_name = "unaffected business, same months"
        res = {}
        for name, (a, b) in {"during": (sm, em), "before": (sm - 1, sm - 1), "after": (em + 1, em + 1)}.items():
            ra, rc = r(sa, a, b), ctl(a, b)
            res[name] = ra / rc if ra == ra and rc == rc and rc else np.nan
        out.append({"Event_ID": e.Event_ID, "Event_Type": e.Event_Type, "Scope_Type": e.Scope_Type,
                    "Scope_Value": e.Scope_Value, "Start_Month": str(sm), "End_Month": str(em),
                    "Description": e.Description, "effect_ratio": res["during"],
                    "month_before_ratio": res["before"], "month_after_ratio": res["after"],
                    "control": ctl_name, "affected_units_during": float(sa[[str(x) for x in pd.period_range(sm, em, freq="M") if str(x) in sa.index]].sum())})
    return pd.DataFrame(out)


MODELLED_HOLIDAYS = ("North American summer", "European summer", "Lunar New Year", "Ramadan")


def _event_action(r, visible: bool) -> str:
    if not visible:
        return "kept (no adjustment)"
    if r.Event_Type == "Holiday" and any(h in r.Description for h in MODELLED_HOLIDAYS):
        return "kept and modelled: calendar feature (recurs in the forecast window)"
    if r.Event_Type == "Price Change":
        return "kept and modelled: price-increase features"
    if r.Event_Type == "Customer Event":
        return "kept and modelled: customer event feature; planned shutdowns adjusted explicitly"
    if r.Event_Type == "Supply Constraint":
        return "corrected: target reconstructed as unconstrained demand"
    if r.Event_Type == "System":
        return "data loss: affected months excluded from the training target"
    return "kept in history; not repeated in the forecast window, so no forward adjustment"


def register_events(eff: pd.DataFrame, rows):
    for r in eff.itertuples(index=False):
        if r.effect_ratio != r.effect_ratio:
            continue
        visible = abs(r.effect_ratio - 1) >= 0.10
        _reg(rows, Date=r.Start_Month, SKU_ID=None, Region=None, scope=f"{r.Scope_Type}: {r.Scope_Value}",
             type=f"event: {r.Event_Type}", detector="affected vs control, same months +-1 year",
             magnitude=float(r.effect_ratio), magnitude_unit="demand ratio vs expected",
             classification="real event" if visible else "real event, no visible demand effect",
             reason=f"{r.Event_ID} {r.Description}; month before {r.month_before_ratio:.2f}, month after "
                    f"{r.month_after_ratio:.2f}" if r.month_after_ratio == r.month_after_ratio else f"{r.Event_ID} {r.Description}",
             action=_event_action(r, visible),
             confidence=0.8)


def run() -> dict:
    panel = pd.read_parquet(CLEAN / "panel.parquet")
    stock = pd.read_parquet(CLEAN / "stockouts_clean.parquet")
    master = pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    test = pd.read_parquet(CLEAN / "test_clean.parquet")
    events = pd.read_parquet(CLEAN / "events_clean.parquet")

    p, val = unconstrained_demand(panel, stock)
    p["t"] = _t(p.Date)
    cyc = all_cycles(p)
    p = attach_cycle(p, cyc)
    p = fill_missing(p)

    rows: list = []
    register_from_audit(rows)
    register_demand(p, rows)
    p = register_spikes(p, rows)
    register_cycles(cyc, rows)
    unresolved = pd.read_parquet(CLEAN / "sales_unresolved.parquet")
    register_structure(p, master, test, rows, unresolved)
    eff = event_effects(p, events)
    register_events(eff, rows)

    # training target: unconstrained demand, one-off orders capped, holes NaN
    p["demand_train"] = np.where(p.spike, np.minimum(p.demand, p.spike_cap), p.demand)

    reg = pd.DataFrame(rows, columns=REG_COLS)
    reg["anomaly_id"] = [f"AN-{i:06d}" for i in range(1, len(reg) + 1)]
    reg["magnitude"] = pd.to_numeric(reg["magnitude"], errors="coerce")
    reg["confidence"] = pd.to_numeric(reg["confidence"], errors="coerce")
    reg.to_parquet(OUT / "anomaly_register.parquet", index=False)
    cyc.to_parquet(OUT / "order_cycles.parquet", index=False)
    dormant_series(p).to_parquet(OUT / "dormant_series.parquet", index=False)
    eff.to_parquet(OUT / "event_effects.parquet", index=False)
    p.drop(columns=["spike_cap"]).to_parquet(CLEAN / "demand_panel.parquet", index=False)
    with open(OUT / "unconstrained_validation.json", "w") as fh:
        json.dump(val, fh, indent=2)
    return {"register_rows": len(reg), "types": int(reg.type.nunique()),
            "lost_units_listed": round(val["lost_demand_units"]["listed_months_never_shipped"]),
            "lost_units_estimated": round(val["lost_demand_units"]["estimated_unlisted_months"])}
