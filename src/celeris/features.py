"""Origin-based feature frame for the global model.

For an origin column o and horizon h, one row per (series, h): features use only data up to o
(and known future facts: calendar, planned events, price schedule, lifecycle dates), the
target is demand at o+h. Values are divided by the series scale (recent mean) so one model
serves series of every size; the scale is kept to turn predictions back into units.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import models as S
from .cycles import expected_order
from .data import HORIZON, Data, per, per_str
from .paths import CLEAN

CATS = ["Family_Code", "Region", "Sales_Channel", "Customer_Name", "Powertrain_Application"]


class Calendar:
    """Known-in-advance facts per month: events, holiday days, price schedule, macro."""

    def __init__(self, D: Data, last_month: str = "2028-05"):
        ev = pd.read_parquet(CLEAN / "events_clean.parquet")
        self.months = [per_str(o) for o in range(D.t0, per(last_month) + 1)]
        self.t0 = D.t0
        n = len(self.months)
        idx = {m: i for i, m in enumerate(self.months)}
        self.lny_days = np.zeros(n)          # Asia Pacific Lunar New Year days in month
        self.ramadan_days = np.zeros(n)      # Middle East & Africa Ramadan days in month
        self.price_pct = np.zeros(n)         # list-price increase effective this month
        self.announced = np.zeros(n)         # increase announced in advance (early-buying signal)
        self.announced_at = np.full(n, np.inf)  # calendar index of the month the announcement was made
        self.customer_events = []            # (customer, region, start_i, end_i, kind)
        for e in ev.itertuples(index=False):
            if e.Event_Type == "Holiday" and e.Scope_Value in ("Asia Pacific", "Middle East & Africa") \
                    and isinstance(e.End_Date, str) and len(e.Start_Date) == 10:
                days = pd.date_range(e.Start_Day, e.End_Day, freq="D")
                for d in days:
                    m = f"{d.year:04d}-{d.month:02d}"
                    if m in idx:
                        if e.Scope_Value == "Asia Pacific":
                            self.lny_days[idx[m]] += 1
                        else:
                            self.ramadan_days[idx[m]] += 1
            if e.Event_Type == "Price Change" and e.Start_Month.endswith("-01") and e.Start_Month in idx:
                self.price_pct[idx[e.Start_Month]] = e.Pct
            if e.Event_Type == "Announcement":
                y = int(e.Start_Month[:4]) + 1
                m = f"{y}-01"
                if m in idx:
                    self.announced[idx[m]] = 1
                    if e.Start_Month in idx:
                        self.announced_at[idx[m]] = idx[e.Start_Month]
            if e.Scope_Type == "Customer" and e.Event_Type == "Customer Event":
                s = idx.get(e.Start_Month)
                en = idx.get(e.End_Month) if isinstance(e.End_Month, str) else None
                if s is not None:
                    kind = "capacity_up" if "permanent" in e.Description.lower() else "shutdown"
                    self.customer_events.append((e.Scope_Customer, e.Scope_Region, s, en, kind))
        mc = pd.read_parquet(CLEAN / "macro_clean.parquet").set_index("Date")
        self.macro = mc.reindex(self.months)

    def i(self, c: int) -> int:
        return c  # matrix column == calendar index (both start at D.t0)


def series_static(D: Data) -> pd.DataFrame:
    k = D.keys.copy()
    for c in CATS:
        k[c] = k[c].astype("category")
    k["launch_o"] = [per(x) if isinstance(x, str) and x != "None" else np.nan for x in k.Launch_Date]
    k["eol_o"] = [per(x) if isinstance(x, str) and x != "None" else np.nan for x in k.EOL_Date]
    return k


def origin_frame(D: Data, cal: Calendar, o: int, H: int = HORIZON, with_target: bool = True,
                 sids: np.ndarray | None = None, cycle_out=None) -> pd.DataFrame:
    """Feature rows for every known series at origin o and horizons 1..H."""
    Z = S.history(D, o)
    n = Z.shape[0]
    known = (D.keys["first"].to_numpy() - D.t0) <= o
    # series must have been seen in the last 24 months to be forecast
    if sids is None:
        recent = D.active[:, max(0, o - 23): o + 1].any(axis=1)
        sids = np.flatnonzero(known & recent)
    F, parts = cycle_out if cycle_out is not None else S.cycle_model(D, o, H, return_parts=True)
    Fm, _ = S.cycle_model(D, o, H, point="mean", return_parts=True) if cycle_out is None else (None, None)
    grp = S.group_codes(D)
    si = S.seasonal_index(D, o, grp)
    gr = S.group_codes(D, ("Region",))
    si_r = S.seasonal_index(D, o, gr)

    Zs = Z[sids]
    def nanmean_last(m, w):
        x = m[:, -w:]
        with np.errstate(all="ignore"):
            return np.nanmean(x, axis=1)
    m3, m6, m12, m24 = (nanmean_last(Zs, w) for w in (3, 6, 12, 24))
    prev12 = np.nanmean(Zs[:, -24:-12], axis=1) if Zs.shape[1] >= 24 else np.full(len(sids), np.nan)
    scale = np.where(np.isnan(m12) | (m12 <= 0), np.nanmax(np.c_[m24, m6, np.ones(len(sids))], axis=1), m12)
    scale = np.maximum(scale, 1.0)
    last = np.array([r[~np.isnan(r)][-1] if (~np.isnan(r)).any() else np.nan for r in Zs])
    zero12 = np.nanmean((Zs[:, -12:] == 0).astype(float) + np.where(np.isnan(Zs[:, -12:]), np.nan, 0), axis=1)
    pos = np.where(Zs > 0, Zs, np.nan)
    with np.errstate(all="ignore"):
        pos_med12 = np.nanmedian(pos[:, -12:], axis=1)
        pos_cv12 = np.nanstd(pos[:, -12:], axis=1) / np.nanmean(pos[:, -12:], axis=1)
    since = np.array([o - np.flatnonzero(r > 0)[-1] if (r > 0).any() else 99 for r in np.nan_to_num(Zs)])
    age = o - (D.keys["first"].to_numpy()[sids] - D.t0)
    st = series_static(D)
    st = st.iloc[sids].reset_index(drop=True)
    o_abs = D.t0 + o

    rows = []
    for h in range(1, H + 1):
        c = o + h
        cal_m = (D.t0 + c) % 12
        lag12 = c - 12 * int(np.ceil(h / 12))
        same_ly = Z[sids, lag12] if lag12 <= o else np.full(len(sids), np.nan)
        same_2y = Z[sids, lag12 - 12] if lag12 - 12 >= 0 else np.full(len(sids), np.nan)
        df = pd.DataFrame({
            "sid": sids, "h": h, "c": c, "month": cal_m + 1,
            "cyc_k": parts["k"][sids], "cyc_score": parts["score"][sids], "cyc_hit": parts["hit"][sids],
            "cyc_slot": expected_order(np.full(len(sids), c), parts["k"][sids], parts["mask"][sids]).astype(int),
            "dormant": parts["dormant"][sids].astype(int),
            "cyc_f": F[sids, h - 1] / scale, "cyc_size": parts["size"][sids] / scale,
            "m3": m3 / scale, "m6": m6 / scale, "m12": m12 / scale, "m24": m24 / scale,
            "tr12": m12 / np.where(prev12 > 0, prev12, np.nan), "tr6": m3 / np.where(m12 > 0, m12, np.nan),
            "last": last / scale, "same_ly": same_ly / scale, "same_2y": same_2y / scale,
            "zero12": zero12, "pos_med12": pos_med12 / scale, "pos_cv12": pos_cv12, "since_order": since,
            "si": si[grp[sids], cal_m], "si_reg": si_r[gr[sids], cal_m],
            "age": age + h, "scale": scale, "log_scale": np.log(scale),
        })
        if Fm is not None:
            df["cyc_mean_f"] = Fm[sids, h - 1] / scale
        reg = st.Region.astype(str).to_numpy()
        df["na_july"] = ((reg == "North America") & (cal_m == 6)).astype(int)
        df["na_aug"] = ((reg == "North America") & (cal_m == 7)).astype(int)
        df["eu_aug"] = ((reg == "Europe") & (cal_m == 7)).astype(int)
        df["eu_july"] = ((reg == "Europe") & (cal_m == 6)).astype(int)
        df["lny_days"] = np.where(reg == "Asia Pacific", cal.lny_days[c], 0)
        df["lny_days_prev"] = np.where(reg == "Asia Pacific", cal.lny_days[c - 1], 0)
        df["ramadan_days"] = np.where(reg == "Middle East & Africa", cal.ramadan_days[c], 0)
        df["price_pct"] = cal.price_pct[c]
        df["price_pct_next"] = cal.price_pct[c + 1] if c + 1 < len(cal.price_pct) else 0.0
        # Known only once announced: the flag is 1 only if the announcement month is on or before
        # the origin o (D86; EV-030 was announced on 15 Nov 2022). Gating on the full-history
        # calendar leaked the Jan 2023 rise into rows whose origin predates the announcement.
        nxt = c + 1
        ann_known = nxt < len(cal.announced) and cal.announced_at[nxt] <= o
        df["announced_next"] = cal.announced[nxt] if ann_known else 0.0
        cust = st.Customer_Name.astype(str).to_numpy()
        shut = np.zeros(len(sids))
        capup = np.zeros(len(sids))
        for (cn, rg, s_i, e_i, kind) in cal.customer_events:
            hit = (cust == cn) & (reg == rg)
            if kind == "shutdown" and s_i <= c <= (e_i if e_i is not None else s_i):
                shut[hit] = 1
            if kind == "capacity_up" and c >= s_i and o >= s_i:
                capup[hit] = 1    # only once the step is in the history the model can scale it
        df["cust_shutdown"] = shut
        df["cust_capacity_up"] = capup
        launch = st.launch_o.to_numpy()
        eol = st.eol_o.to_numpy()
        df["sku_age"] = (D.t0 + c) - launch
        df["to_eol"] = np.where(np.isnan(eol), 99, eol - (D.t0 + c))
        mac = cal.macro.iloc[o]
        prev = cal.macro.iloc[o - 12] if o >= 12 else mac
        for col in ["ISM_Manufacturing_PMI", "New_Vehicle_Orders_Index", "Auto_Production_YoY_Pct",
                    "Vehicle_Inventory_Days", "EV_Adoption_Index"]:
            df[f"mac_{col}_o"] = mac[col]
            df[f"mac_{col}_d12"] = mac[col] - prev[col]
        for ccol in CATS:
            df[ccol] = st[ccol].to_numpy()
        if with_target:
            df["y"] = D.Y[sids, c] if c < D.T else np.nan
            df["yt"] = D.Yt[sids, c] if c < D.T else np.nan
            df["kt"] = D.KT[sids, c] if (c < D.T and D.KT is not None) else np.inf
            df["valid"] = D.active[sids, c] & ~np.isnan(df["y"].to_numpy()) if c < D.T else False
        rows.append(df)
    out = pd.concat(rows, ignore_index=True)
    for ccol in CATS:
        out[ccol] = pd.Categorical(out[ccol].astype(str), categories=sorted(D.keys[ccol].astype(str).unique()))
    out["origin_c"] = o
    return out


FEATURES = [
    "h", "month", "cyc_k", "cyc_score", "cyc_hit", "cyc_slot", "dormant", "cyc_f", "cyc_mean_f", "cyc_size",
    "m3", "m6", "m12", "m24", "tr12", "tr6", "last", "same_ly", "same_2y", "zero12", "pos_med12",
    "pos_cv12", "since_order", "si", "si_reg", "age", "log_scale", "na_july", "na_aug", "eu_aug",
    "eu_july", "lny_days", "lny_days_prev", "ramadan_days", "price_pct", "price_pct_next",
    "announced_next", "cust_shutdown", "cust_capacity_up", "sku_age", "to_eol",
    "mac_ISM_Manufacturing_PMI_o", "mac_ISM_Manufacturing_PMI_d12", "mac_New_Vehicle_Orders_Index_o",
    "mac_New_Vehicle_Orders_Index_d12", "mac_Auto_Production_YoY_Pct_o", "mac_Auto_Production_YoY_Pct_d12",
    "mac_Vehicle_Inventory_Days_o", "mac_Vehicle_Inventory_Days_d12", "mac_EV_Adoption_Index_o",
    "mac_EV_Adoption_Index_d12",
] + CATS
