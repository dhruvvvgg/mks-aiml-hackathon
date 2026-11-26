"""Cleaning pipeline for all seven raw files.

Every rule is a named function. Each change is written to the row-level audit
log (`outputs/audit_log.parquet`) and counted in
`outputs/data_quality_report.json`. Rule ids (T01, M01, ...) are referenced in
docs/DATA_QUALITY.md and docs/DECISIONS.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .audit import Audit
from .normalise import (CHANNELS, REGIONS, map_customers, norm_channel, norm_region, norm_sku,
                        parse_float, parse_month, parse_units)
from .paths import CLEAN, OUT, RAW

TRAIN = "train.csv"
FIRST_MONTH = pd.Period("2019-01", "M")
LAST_MONTH = pd.Period("2026-10", "M")
MEA_OPEN = pd.Period("2022-01", "M")
SURCHARGE = (pd.Period("2022-07", "M"), pd.Period("2022-12", "M"), 1.06)
ERP_GAP = ("Latin America", pd.Period("2023-03", "M"), pd.Period("2023-05", "M"))
SCALE_FACTORS = (100.0, 10.0, 0.1, 0.01)


def _read(name: str) -> pd.DataFrame:
    df = pd.read_csv(RAW / name, dtype=str, keep_default_na=False)
    df.insert(0, "raw_row_id", np.arange(2, len(df) + 2))  # line number in the raw file
    return df


def _close(a, b, tol=0.005):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    return np.isfinite(a) & np.isfinite(b) & (np.abs(a - b) <= tol * np.maximum(np.abs(b), 1e-9))


# ---------------------------------------------------------------- master ----
def clean_master(audit: Audit) -> pd.DataFrame:
    m = _read("sku_master.csv")
    for c in m.columns:
        if m[c].dtype == object or str(m[c].dtype).startswith("str"):
            stripped = m[c].astype(str).str.strip()
            changed = stripped != m[c].astype(str)
            if changed.any():
                audit.log("sku_master.csv", m[changed], c, m.loc[changed, c], stripped[changed], "M01", "trim")
            m[c] = stripped
    m["SKU_ID"] = m["SKU_ID"].map(norm_sku)
    m["Replaces_SKU"] = m["Replaces_SKU"].map(lambda s: norm_sku(s) if s else None)
    for c in ["Launch_Date", "EOL_Date"]:
        p = m[c].map(lambda s: parse_month(s) if s else None)
        m[c] = [pd.Period(f"{y}-{mo:02d}", "M") if v is not None else pd.NaT
                for v in p for (y, mo) in [v if v is not None else (2000, 1)]]
        m.loc[p.isna(), c] = pd.NaT
    m["Family_Code"] = m["SKU_ID"].str[:3]
    # Business_Unit is a property of the family: one SKU (PMP-004) carries a different unit in the master
    # while its sales rows and every other SKU of the family agree; resolve by family majority, logged
    maj = m.groupby("Family_Code")["Business_Unit"].agg(lambda x: x.value_counts().index[0])
    want = m["Family_Code"].map(maj)
    off = m["Business_Unit"] != want
    if off.any():
        audit.log("sku_master.csv", m[off], "Business_Unit", m.loc[off, "Business_Unit"], want[off], "M03",
                  "differs from every other SKU of its family; set to the family-majority unit")
    audit.issue("sku_master.csv", "Business_Unit differs from family majority", "M03", int(off.sum()),
                "set to family-majority unit", detail=", ".join(sorted(m.loc[off, "SKU_ID"])))
    m.loc[off, "Business_Unit"] = want[off]
    dup = m["SKU_ID"].duplicated().sum()
    audit.issue("sku_master.csv", "duplicate SKU", "M02", dup, "none needed" if dup == 0 else "drop")
    return m.drop(columns=["raw_row_id"])


# ----------------------------------------------------------------- train ----
def load_train(audit: Audit) -> pd.DataFrame:
    df = _read(TRAIN)
    audit.issue(TRAIN, "raw rows", "T00", len(df), "loaded", before=len(df))
    return df


def dedupe(df: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    """T01: repeated Record_ID -> keep the row with the latest Load_Timestamp (rule 2).

    Ties on timestamp only occur for exact copies, so the tie-break (later file
    position) cannot change content.
    """
    ts = pd.to_datetime(df["Load_Timestamp"], errors="coerce")
    df = df.assign(_ts=ts)
    rep = df["Record_ID"].duplicated(keep=False)
    order = df.sort_values(["Record_ID", "_ts", "raw_row_id"])
    keep = ~order["Record_ID"].duplicated(keep="last")
    kept = order[keep]
    dropped = order[~keep]
    grp = df[rep].groupby("Record_ID")
    content_cols = [c for c in df.columns if c not in ("raw_row_id", "Load_Timestamp", "_ts")]
    differ = grp[content_cols].nunique().gt(1).any(axis=1)
    audit.log(TRAIN, dropped, "row", "present", "dropped", "T01",
              "duplicate Record_ID; a later Load_Timestamp exists")
    audit.issue(TRAIN, "duplicate Record_ID", "T01", int(rep.sum()),
                "kept latest Load_Timestamp", before=len(df), after=len(kept),
                detail=f"{rep.groupby(df['Record_ID']).any().sum()} repeated ids; "
                       f"{int(differ.sum())} groups restate Units_Sold/Revenue_USD")
    return kept.sort_values("raw_row_id").drop(columns="_ts").reset_index(drop=True)


def fix_dates(df: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    """T02-T04: parse Date (7 layouts), repair year 2062, align Year/Month to Date."""
    parsed = df["Date"].map(parse_month)
    bad = parsed.isna()
    if bad.any():
        raise ValueError(f"{bad.sum()} unparseable dates")
    y = parsed.map(lambda v: v[0]).astype(int)
    mo = parsed.map(lambda v: v[1]).astype(int)
    std = pd.Series([f"{a:04d}-{b:02d}" for a, b in zip(y, mo)], index=df.index)
    reformatted = std != df["Date"]
    audit.log(TRAIN, df[reformatted], "Date", df.loc[reformatted, "Date"], std[reformatted], "T02",
              "non-standard date layout normalised to YYYY-MM")
    audit.issue(TRAIN, "non-standard date layout", "T02", int(reformatted.sum()), "normalised to YYYY-MM")

    # T03: year 2062 is a digit swap of 2026. Year column and Load_Timestamp (always the month
    # after the delivery month) both say 2026, and 2062 is outside the extract.
    ycol = pd.to_numeric(df["Year"], errors="coerce")
    ts = pd.to_datetime(df["Load_Timestamp"], errors="coerce")
    load_period = ts.dt.to_period("M")
    swap = (y > LAST_MONTH.year) & (ycol == LAST_MONTH.year)
    fixed = pd.Series([f"{int(a):04d}-{b:02d}" for a, b in zip(ycol[swap], mo[swap])], index=df.index[swap])
    audit.log(TRAIN, df[swap], "Date", std[swap], fixed, "T03",
              "Date year 2062 is a digit swap; Year column and Load_Timestamp give 2026")
    std[swap] = fixed
    y[swap] = ycol[swap].astype(int)
    audit.issue(TRAIN, "impossible Date year (2062)", "T03", int(swap.sum()), "set to Year column (2026)")

    period = pd.PeriodIndex(std, freq="M")
    df["Date"] = std
    df["Period"] = period
    lag = (load_period.astype("int64") - pd.Series(period.astype("int64"), index=df.index))
    df["_load_lag_months"] = lag

    # T04: Year/Month columns disagree with Date -> trust Date (rule 1); evidence logged.
    mcol = pd.to_numeric(df["Month"], errors="coerce")
    ydis = ycol != y
    mdis = mcol != mo
    dis = ydis | mdis
    support = (lag[dis] == 1).mean() if dis.any() else np.nan
    audit.log(TRAIN, df[ydis], "Year", df.loc[ydis, "Year"], y[ydis], "T04", "Year disagrees with Date; Date wins")
    audit.log(TRAIN, df[mdis], "Month", df.loc[mdis, "Month"], mo[mdis], "T04",
              "Month disagrees with Date; Date wins (Load_Timestamp month = Date month + 1)")
    audit.issue(TRAIN, "Year/Month disagree with Date", "T04", int(dis.sum()), "set from Date",
                detail=f"share of these rows whose load month is Date+1: {support:.3f}")
    df["Year"] = y.values
    df["Month"] = mo.values
    return df


def fix_labels(df: pd.DataFrame, master: pd.DataFrame, customers: list[str], audit: Audit) -> pd.DataFrame:
    """T05-T09: SKU, region, channel, master attributes, customer names."""
    sku = df["SKU_ID"].map(norm_sku)
    ch = sku != df["SKU_ID"]
    audit.log(TRAIN, df[ch], "SKU_ID", df.loc[ch, "SKU_ID"], sku[ch], "T05", "SKU format normalised")
    audit.issue(TRAIN, "SKU_ID format variant", "T05", int(ch.sum()), "normalised to AAA-NNN")
    unknown = ~sku.isin(master["SKU_ID"])
    if unknown.any():
        raise ValueError(f"{unknown.sum()} SKUs not in master")
    df["SKU_ID"] = sku

    reg = df["Region"].map(norm_region)
    ch = (reg != df["Region"]) & reg.notna()
    audit.log(TRAIN, df[ch], "Region", df.loc[ch, "Region"], reg[ch], "T06", "region spelling normalised")
    audit.issue(TRAIN, "Region spelling variant", "T06", int(ch.sum()), "mapped to 6 regions",
                before=int(df["Region"].nunique()), after=int(reg.nunique()))
    df["Region_raw"] = df["Region"]
    df["Region"] = reg

    chan = df["Sales_Channel"].map(norm_channel)
    ch = chan != df["Sales_Channel"]
    audit.log(TRAIN, df[ch], "Sales_Channel", df.loc[ch, "Sales_Channel"], chan[ch], "T07",
              "channel spelling normalised")
    audit.issue(TRAIN, "Sales_Channel spelling variant", "T07", int(ch.sum()), "mapped to 4 channels",
                before=int(df["Sales_Channel"].nunique()), after=int(chan.nunique()))
    df["Sales_Channel"] = chan

    mm = master.set_index("SKU_ID")
    for col in ["Product_Family", "Business_Unit", "SKU_Description"]:
        truth = df["SKU_ID"].map(mm[col])
        blank = df[col].str.strip() == ""
        conflict = ~blank & (df[col] != truth)
        audit.log(TRAIN, df[blank], col, "", truth[blank], "T08", "blank; filled from sku_master")
        audit.log(TRAIN, df[conflict], col, df.loc[conflict, col], truth[conflict], "T08",
                  "contradicts sku_master; master is authoritative")
        audit.issue(TRAIN, f"{col} blank", "T08", int(blank.sum()), "filled from sku_master")
        audit.issue(TRAIN, f"{col} contradicts master", "T08", int(conflict.sum()), "set to master value",
                    detail=", ".join(sorted(df.loc[conflict, "SKU_ID"].unique()))[:200])
        df[col] = truth

    cmap = map_customers(df["Customer_Name"], customers)
    low = cmap[(cmap.score < 90) | (cmap.margin < 10)]
    if len(low):
        raise ValueError(f"ambiguous customer spellings: {low.raw.tolist()}")
    cm = cmap.set_index("raw")["canonical"]
    canon = df["Customer_Name"].map(cm)
    ch = canon != df["Customer_Name"]
    audit.log(TRAIN, df[ch], "Customer_Name", df.loc[ch, "Customer_Name"], canon[ch], "T09",
              "customer spelling mapped to canonical name (fuzzy, see customer_map)")
    audit.issue(TRAIN, "Customer_Name spelling variant", "T09", int(ch.sum()), "mapped to 12 customers",
                before=int(df["Customer_Name"].nunique()), after=int(canon.nunique()),
                detail=f"min similarity {cmap.score.min():.1f}, min margin to runner-up {cmap.margin.min():.1f}")
    cmap.to_csv(OUT / "customer_map.csv", index=False)
    df["Customer_Name"] = canon
    return df


def reference_prices(df: pd.DataFrame) -> pd.DataFrame:
    """Per SKU and price period, the modal positive unit price.

    Price period = calendar year, with 2022 split at the July surcharge. Prices
    are identical across regions within a period (rule 4), so the mode over all
    rows is robust to the minority of scaled prices.
    """
    p = df["_price_raw"]
    sub = df[p > 0].assign(_pp=df["_pp"], _p=p.round(2))
    ref = (sub.groupby(["SKU_ID", "_pp"])["_p"].agg(lambda s: s.value_counts().idxmax())
           .rename("ref_price").reset_index())
    share = sub.merge(ref, on=["SKU_ID", "_pp"]).assign(ok=lambda x: _close(x._p, x.ref_price))
    ref = ref.merge(share.groupby(["SKU_ID", "_pp"]).ok.mean().rename("ref_support").reset_index())
    return ref


def _price_period(period: pd.Series) -> pd.Series:
    y = period.dt.year.astype(str)
    h2 = (period >= SURCHARGE[0]) & (period <= SURCHARGE[1])
    return y.where(~h2, y + "H2")


def fill_reference_gaps(ref: pd.DataFrame, skus, periods) -> pd.DataFrame:
    """Fill price periods with no positive price using neighbouring periods.

    The H2-2022 price is H1-2022 x 1.06 where missing, and vice versa.
    Other gaps take the nearest available period for that SKU.
    """
    full = pd.MultiIndex.from_product([sorted(set(skus)), sorted(set(periods))], names=["SKU_ID", "_pp"])
    r = ref.set_index(["SKU_ID", "_pp"]).reindex(full).reset_index()
    for sku, g in r.groupby("SKU_ID"):
        g = g.set_index("_pp")
        if "2022" in g.index and "2022H2" in g.index:
            if np.isnan(g.at["2022H2", "ref_price"]) and not np.isnan(g.at["2022", "ref_price"]):
                r.loc[(r.SKU_ID == sku) & (r._pp == "2022H2"), "ref_price"] = round(g.at["2022", "ref_price"] * 1.06, 2)
            if np.isnan(g.at["2022", "ref_price"]) and not np.isnan(g.at["2022H2", "ref_price"]):
                r.loc[(r.SKU_ID == sku) & (r._pp == "2022"), "ref_price"] = round(g.at["2022H2", "ref_price"] / 1.06, 2)
    r["ref_price"] = r.groupby("SKU_ID")["ref_price"].transform(lambda s: s.ffill().bfill())
    return r


def _is_adjacent_swap(a: float, b: float) -> bool:
    """True if the 2-decimal text of a equals b with two adjacent digits swapped."""
    sa, sb = f"{a:.2f}", f"{b:.2f}"
    if len(sa) != len(sb) or sa == sb:
        return False
    diff = [i for i, (x, y) in enumerate(zip(sa, sb)) if x != y]
    return len(diff) == 2 and diff[1] == diff[0] + 1 and sa[diff[0]] == sb[diff[1]] and sa[diff[1]] == sb[diff[0]]


def _is_dropped_digit(a: float, b: float) -> bool:
    """True if the text of a equals the text of b with one digit removed."""
    sa, sb = f"{a:.2f}", f"{b:.2f}"
    return len(sb) == len(sa) + 1 and any(sb[:i] + sb[i + 1:] == sa for i in range(len(sb)))


def fix_numbers(df: pd.DataFrame, audit: Audit) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T10-T16: units, price and revenue repair. Repair, never delete."""
    u = df["Units_Sold"].map(parse_units)
    p = df["Unit_Price_USD"].map(parse_float)
    r = df["Revenue_USD"].map(parse_float)
    df["_units_raw"], df["_price_raw"], df["_rev_raw"] = u, p, r
    df["_pp"] = _price_period(df["Period"])

    comma = df["Units_Sold"].str.contains(",", regex=False)
    audit.issue(TRAIN, "Units_Sold with thousands separator", "T10", int(comma.sum()), "parsed as number")
    dash = df["Units_Sold"].str.strip() == "-"
    blank = df["Units_Sold"].str.strip() == ""
    audit.issue(TRAIN, "Units_Sold blank or '-'", "T10", int((dash | blank).sum()),
                "treated as missing; recovered from revenue where possible")

    ref = reference_prices(df)
    ref = fill_reference_gaps(ref, df["SKU_ID"], df["_pp"])
    df = df.merge(ref[["SKU_ID", "_pp", "ref_price"]], on=["SKU_ID", "_pp"], how="left")
    if df["ref_price"].isna().any():
        raise ValueError("SKU without any reference price")
    p, r, u = df["_price_raw"], df["_rev_raw"], df["_units_raw"]
    ref_p = df["ref_price"]

    # T11 price repair: any price that differs from the period reference is replaced by it.
    ratio = p / ref_p
    price_bad = ~_close(p, ref_p)
    kind = pd.Series("other", index=df.index)
    kind[p == 0] = "zero price on a units>0 line"
    kind[(p == 0) & ~(u.abs() > 0)] = "zero price on a zero or blank line"
    for f, lab in [(100, "x100"), (10, "x10"), (0.89, "x0.89 (Europe Direct OEM Q1-2022)")]:
        kind[_close(ratio, f, 0.002)] = lab
    for lab in kind[price_bad].unique():
        sel = price_bad & (kind == lab)
        sub = df[sel]
        audit.log(TRAIN, sub, "Unit_Price_USD", p[sel], ref_p[sel], "T11",
                  f"price {lab} vs SKU list price for the period (rule 4)")
        n_units_pos = int((sel & (u.abs() > 0)).sum())
        audit.issue(TRAIN, f"Unit_Price_USD {lab}", "T11", int(sel.sum()), "set to SKU-period list price",
                    detail=f"{n_units_pos} of these rows have non-zero units")
    price = ref_p.copy()

    # T12 sign errors: negative units with negative revenue that reconciles. They sit on the
    # customer's normal order slots with normal size (see DECISIONS D07) -> sign flipped.
    neg = u < 0
    audit.log(TRAIN, df[neg], "Units_Sold", u[neg], -u[neg], "T12",
              "negative units on a normal order slot; sign error, flipped")
    audit.issue(TRAIN, "negative Units_Sold", "T12", int(neg.sum()), "sign flipped (and revenue)")
    u = u.abs()
    r = r.abs()

    # Revenue at the raw price and at the list price, used to tell which field is wrong.
    implied_raw = np.where(p > 0, r / p, np.nan)          # units implied by revenue and raw price
    implied_ref = r / price                                  # units implied by revenue and list price
    units = u.copy()
    unit_rule = pd.Series("", index=df.index)

    # T13 unit scale errors: units are a power-of-ten multiple of revenue/price.
    # The units implied by revenue must be integral, otherwise revenue itself is suspect.
    for f in (100.0, 10.0):
        for implied in (implied_ref,):  # list price is the truth; raw price may itself be scaled
            imp = pd.Series(implied, index=df.index)
            hit = (unit_rule == "") & (units > 0) & _close(units / imp, f, 0.002) & _close(imp, imp.round(), 1e-6)
            units[hit] = imp[hit].round()
            unit_rule[hit] = f"x{int(f)}"
    # T13b units deflated by 10 while price is inflated by 10 (India, Jul-Dec 2021): revenue is
    # right, price and units are both wrong. Confirmed by inventory_stockouts Shipped = 10 x units.
    imp = pd.Series(implied_ref, index=df.index)
    hit = (unit_rule == "") & (units > 0) & _close(p / ref_p, 10, 0.002) & _close(units / imp, 0.1, 0.002) \
        & _close(imp, imp.round(), 1e-6)
    units[hit] = imp[hit].round()
    unit_rule[hit] = "x0.1"
    for lab in ["x100", "x10", "x0.1"]:
        sel = unit_rule == lab
        audit.log(TRAIN, df[sel], "Units_Sold", u[sel], units[sel], "T13",
                  f"units {lab}; revenue / price gives the true quantity")
        audit.issue(TRAIN, f"Units_Sold scale error {lab}", "T13", int(sel.sum()),
                    "replaced by revenue / price")

    # T14 missing units recovered from revenue / list price when the result is a whole number.
    miss = units.isna()
    imp = pd.Series(implied_ref, index=df.index)
    imp_raw = pd.Series(implied_raw, index=df.index)
    ok_ref = miss & imp.notna() & _close(imp, imp.round(), 1e-6) & (price > 0)
    ok_raw = miss & ~ok_ref & imp_raw.notna() & _close(imp_raw, imp_raw.round(), 1e-6)
    zero_line = miss & (r == 0) & (p == 0)
    rec = pd.Series(np.nan, index=df.index)
    rec[ok_ref] = imp[ok_ref].round()
    rec[ok_raw] = imp_raw[ok_raw].round()
    rec[zero_line & rec.isna()] = 0.0
    got = rec.notna()
    audit.log(TRAIN, df[got], "Units_Sold", df.loc[got, "Units_Sold"], rec[got], "T14",
              "units missing; recovered as revenue / price (revenue 0 with price 0 -> 0)")
    units[got] = rec[got]
    still = units.isna()
    audit.issue(TRAIN, "Units_Sold missing", "T14", int(miss.sum()),
                "recovered from revenue where whole-number; rest left missing (not zero)",
                before=int(miss.sum()), after=int(still.sum()),
                detail=f"{int(got.sum())} recovered ({int(zero_line.sum())} zero lines); "
                       f"{int(still.sum())} unrecoverable (revenue blank)")

    # T15 revenue: recompute from repaired units and list price; classify the old value.
    new_rev = (units * price).round(2)
    rev_bad = r.notna() & units.notna() & ~_close(r, new_rev, 0.005) & ~((r == 0) & (new_rev == 0))
    rk = pd.Series("other", index=df.index)
    rk[r.isna()] = "blank"
    rr = r / new_rev
    for f, lab in [(10, "x10"), (100, "x100"), (0.1, "x0.1")]:
        rk[_close(rr, f, 0.002)] = lab
    at_raw_price = (units * p).round(2)
    rk[rev_bad & (rk == "other") & (p > 0) & _close(r, at_raw_price, 0.001)] = "follows wrong price"
    rk[rev_bad & (rk == "other") & (p > 0) & _close(r, (u * p).round(2), 0.001)] = "follows wrong units"
    cand = rev_bad & (rk == "other")
    digits = pd.Series(False, index=df.index)
    if cand.any():
        digits[cand] = [_is_adjacent_swap(a, b) for a, b in zip(r[cand], new_rev[cand])]
    rk[digits] = "digit transposition"
    cand = rev_bad & (rk == "other")
    dropped = pd.Series(False, index=df.index)
    if cand.any():
        dropped[cand] = [_is_dropped_digit(a, b) for a, b in zip(r[cand], new_rev[cand])]
    rk[dropped] = "digit dropped"
    rk[rev_bad & (p == 0) & (r == 0)] = "zero (price was 0)"
    blank_rev = r.isna() & units.notna()
    for lab in rk[rev_bad].unique():
        sel = rev_bad & (rk == lab)
        audit.log(TRAIN, df[sel], "Revenue_USD", r[sel], new_rev[sel], "T15",
                  f"revenue {lab}; recomputed as units x list price")
        audit.issue(TRAIN, f"Revenue_USD {lab}", "T15", int(sel.sum()), "recomputed as units x list price")
    audit.log(TRAIN, df[blank_rev], "Revenue_USD", None, new_rev[blank_rev], "T15", "revenue blank; recomputed")
    audit.issue(TRAIN, "Revenue_USD blank", "T15", int(r.isna().sum()), "recomputed where units known",
                detail=f"{int(blank_rev.sum())} recomputed")

    df["Units_Sold"] = units
    df["Unit_Price_USD"] = price
    df["Revenue_USD"] = new_rev
    df["units_flag"] = np.select(
        [neg & (unit_rule == ""), unit_rule != "", got, still],
        ["sign_fixed", "scale_fixed", "recovered_from_revenue", "missing"], default="")
    df["price_flag"] = np.where(price_bad, kind, "")
    df["revenue_flag"] = np.where(rev_bad | blank_rev, rk, "")
    return df, ref


def recover_regions(df: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    """T16: blank Region. Assign a region only when exactly one series of the SKU has a hole in
    that month and the candidate is consistent with the customer and channel. Otherwise the row
    goes to the `unresolved` bucket (kept, excluded from modelling)."""
    have = df[df["Region"].notna()]
    series = have.groupby(["SKU_ID", "Region"]).agg(
        first=("Period", "min"), last=("Period", "max"),
        cust=("Customer_Name", lambda s: set(s)), chan=("Sales_Channel", "first")).reset_index()
    present = set(zip(have["SKU_ID"], have["Region"], have["Period"]))
    blank = df[df["Region"].isna()]
    assigned = {}
    status = {}
    for idx, row in blank.iterrows():
        cand = series[(series.SKU_ID == row.SKU_ID) & (series["first"] <= row.Period) & (series["last"] >= row.Period)]
        cand = cand[np.array([(row.SKU_ID, rg, row.Period) not in present for rg in cand.Region], dtype=bool)]
        cand = cand[np.array([row.Customer_Name in cs for cs in cand.cust], dtype=bool) & (cand.chan == row.Sales_Channel).values]
        if len(cand) == 1:
            assigned[idx] = cand.Region.iloc[0]
            status[idx] = "recovered"
        else:
            status[idx] = f"unresolved ({len(cand)} candidates)"
    a = pd.Series(assigned, dtype="object")
    if len(a):
        audit.log(TRAIN, df.loc[a.index], "Region", "", a, "T16",
                  "blank region; the only series of this SKU, customer and channel with a hole that month")
        df.loc[a.index, "Region"] = a
    st = pd.Series(status)
    df["region_flag"] = ""
    df.loc[st.index, "region_flag"] = st
    audit.issue(TRAIN, "Region blank", "T16", len(blank), "recovered when unique, else unresolved bucket",
                before=len(blank), after=int((st != "recovered").sum()),
                detail=st.value_counts().to_dict().__repr__())
    return df


CLEAN_COLUMNS = [
    "Date", "Year", "Month", "SKU_ID", "Region", "Product_Family", "Family_Code", "Business_Unit",
    "SKU_Description", "Customer_Name", "Sales_Channel", "Powertrain_Application", "Units_Sold",
    "Unit_Price_USD", "Revenue_USD", "row_status", "units_flag", "price_flag", "revenue_flag",
    "region_flag", "n_source_rows", "Record_ID", "raw_row_id",
]


def build_sales(df: pd.DataFrame, master: pd.DataFrame, audit: Audit) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per (Date, SKU_ID, Region). Unresolved-region rows go to a separate table."""
    unresolved = df[df["Region"].isna()].copy()
    ok = df[df["Region"].notna()].copy()
    k = ["Period", "SKU_ID", "Region"]
    n = ok.groupby(k)["Record_ID"].transform("size")
    if (n > 1).any():
        raise ValueError(f"{int((n > 1).sum())} rows share a key after cleaning")
    ok["n_source_rows"] = n
    mm = master.set_index("SKU_ID")
    ok["Family_Code"] = ok["SKU_ID"].str[:3]
    ok["Powertrain_Application"] = ok["SKU_ID"].map(mm["Powertrain_Application"])
    ok["row_status"] = np.where(ok["Units_Sold"].isna(), "missing_value", "observed")
    ok["Date"] = ok["Period"].astype(str)
    sales = ok[CLEAN_COLUMNS].sort_values(["SKU_ID", "Region", "Date"]).reset_index(drop=True)
    audit.issue(TRAIN, "rows in clean sales table", "T17", len(sales), "one row per Date-SKU-Region",
                after=len(sales), detail=f"{len(unresolved)} rows held in unresolved bucket")
    unresolved["Date"] = unresolved["Period"].astype(str)
    return sales, unresolved[["Date", "SKU_ID", "Customer_Name", "Sales_Channel", "Units_Sold",
                              "Revenue_USD", "region_flag", "Record_ID", "raw_row_id", "Region_raw"]]


def reconcile_with_stockouts(sales: pd.DataFrame, stock: pd.DataFrame, ref: pd.DataFrame,
                             master: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    """T19: inventory_stockouts.Shipped_Units is what train should show (problem statement 2.6).

    (a) where both exist and differ, Shipped wins (mostly the India Jul-Dec 2021 rows whose units
        were stored at 1/10 precision, so x10 is only approximate);
    (b) where the stockout file lists a month that train lacks, the row was lost; rebuild it from
        Shipped_Units with the series attributes and the list price.
    """
    k = ["Date", "SKU_ID", "Region"]
    m = sales.merge(stock[k + ["Shipped_Units"]], on=k, how="left")
    diff = m["Shipped_Units"].notna() & (m["Units_Sold"] != m["Shipped_Units"])
    rows = m[diff]
    audit.log(TRAIN, rows, "Units_Sold", rows["Units_Sold"], rows["Shipped_Units"], "T19",
              "differs from inventory_stockouts Shipped_Units; shipped figure is authoritative")
    audit.issue(TRAIN, "Units_Sold differs from stockout Shipped_Units", "T19", int(diff.sum()),
                "set to Shipped_Units",
                detail=f"{int((diff & (m.units_flag == 'scale_fixed')).sum())} were approximate scale repairs; "
                       f"{int((diff & m.Units_Sold.isna()).sum())} were missing")
    m.loc[diff, "Units_Sold"] = m.loc[diff, "Shipped_Units"]
    m.loc[diff, "units_flag"] = "set_from_stockouts"
    m.loc[diff, "Revenue_USD"] = (m.loc[diff, "Units_Sold"] * m.loc[diff, "Unit_Price_USD"]).round(2)
    m["row_status"] = np.where(m["Units_Sold"].isna(), "missing_value", "observed")
    m = m.drop(columns="Shipped_Units")

    new = stock.merge(sales[k], on=k, how="left", indicator=True)
    new = new[new["_merge"] == "left_only"][k + ["Shipped_Units"]].copy()
    if len(new):
        attrs = (sales.sort_values("Date").groupby(["SKU_ID", "Region"])
                 [["Product_Family", "Family_Code", "Business_Unit", "SKU_Description", "Customer_Name",
                   "Sales_Channel", "Powertrain_Application"]].last().reset_index())
        new = new.merge(attrs, on=["SKU_ID", "Region"], how="left")
        per = pd.PeriodIndex(new["Date"], freq="M")
        new["Year"], new["Month"] = per.year, per.month
        pp = _price_period(pd.Series(per, index=new.index))
        rp = ref.set_index(["SKU_ID", "_pp"])["ref_price"]
        new["Unit_Price_USD"] = [rp.get((a, b), np.nan) for a, b in zip(new["SKU_ID"], pp)]
        new["Units_Sold"] = new["Shipped_Units"]
        new["Revenue_USD"] = (new["Units_Sold"] * new["Unit_Price_USD"]).round(2)
        new["row_status"] = "observed"
        new["units_flag"] = "row_rebuilt_from_stockouts"
        for c in ["price_flag", "revenue_flag", "region_flag"]:
            new[c] = ""
        new["n_source_rows"] = 0
        new["Record_ID"] = None
        new["raw_row_id"] = -1
        new = new[CLEAN_COLUMNS]
        audit.issue(TRAIN, "row missing from train but listed in stockouts", "T19", len(new),
                    "row rebuilt from Shipped_Units (lost row, evidence of incomplete extract)",
                    detail=", ".join(sorted(new.Date.unique())))
        m = pd.concat([m[CLEAN_COLUMNS], new], ignore_index=True)
    return m.sort_values(["SKU_ID", "Region", "Date"]).reset_index(drop=True)


# ------------------------------------------------------------- the panel ----
def build_panel(sales: pd.DataFrame, master: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    """Full monthly grid per series inside its active window, with a status per month.

    status: observed | zero | missing_value (row present, units unknown) | lost_row (row
    absent inside the active life: imputed later, never as zero) | erp_gap (row absent in the
    Latin America ERP migration window, EV-033).
    Months before a series' first row or after its last row are outside the grid. The first row
    is used (not Launch_Date) because launch dates precede first sales in every case but one and
    a series can open later than its SKU (new region, new account).
    """
    s = sales.assign(Period=pd.PeriodIndex(sales["Date"], freq="M"))
    rng = s.groupby(["SKU_ID", "Region"])["Period"].agg(["min", "max"]).reset_index()
    rows = []
    for r in rng.itertuples(index=False):
        n = (r.max - r.min).n + 1
        rows.append(pd.DataFrame({"SKU_ID": r.SKU_ID, "Region": r.Region,
                                  "Period": pd.period_range(r.min, periods=n, freq="M")}))
    grid = pd.concat(rows, ignore_index=True)
    p = grid.merge(s, on=["SKU_ID", "Region", "Period"], how="left", indicator=True)
    status = np.where(p["_merge"] == "left_only", "lost_row",
                      np.where(p["Units_Sold"].isna(), "missing_value",
                               np.where(p["Units_Sold"] == 0, "zero", "observed")))
    erp = (p["Region"] == ERP_GAP[0]) & (p["Period"] >= ERP_GAP[1]) & (p["Period"] <= ERP_GAP[2]) & \
          np.isin(status, ["lost_row", "missing_value"])
    status = np.where(erp, "erp_gap", status)
    p["month_status"] = status
    # carry series attributes into the holes
    attrs = ["Product_Family", "Family_Code", "Business_Unit", "SKU_Description", "Sales_Channel",
             "Powertrain_Application"]
    for c in attrs:
        p[c] = p.groupby(["SKU_ID", "Region"])[c].transform(lambda x: x.ffill().bfill())
    p["Customer_Name"] = p.groupby(["SKU_ID", "Region"])["Customer_Name"].transform(lambda x: x.ffill().bfill())
    p["Date"] = p["Period"].astype(str)
    vc = pd.Series(status).value_counts().to_dict()
    audit.issue(TRAIN, "series-month status", "T18", len(p), "classified; holes kept as missing",
                detail=repr(vc))
    return p.drop(columns=["_merge"])


# ------------------------------------------------------------ other files ---
def clean_test(master: pd.DataFrame, audit: Audit) -> pd.DataFrame:
    t = _read("test.csv")
    sku = t["SKU_ID"].map(norm_sku)
    reg = t["Region"].map(norm_region)
    chan = t["Sales_Channel"].map(norm_channel)
    per = t["Date"].map(parse_month)
    bad = (sku != t["SKU_ID"]) | (reg != t["Region"]) | (chan != t["Sales_Channel"]) | per.isna()
    audit.issue("test.csv", "key format problems", "X01", int(bad.sum()), "none found" if not bad.any() else "normalised")
    t["SKU_ID"], t["Region"], t["Sales_Channel"] = sku, reg, chan
    t["Date"] = [f"{a:04d}-{b:02d}" for a, b in per]
    dup = t.duplicated(["Date", "SKU_ID", "Region"]).sum()
    audit.issue("test.csv", "duplicate keys", "X02", int(dup), "none")
    mm = master.set_index("SKU_ID")
    for col in ["Product_Family", "Business_Unit", "SKU_Description"]:
        conflict = t[col] != t["SKU_ID"].map(mm[col])
        audit.issue("test.csv", f"{col} contradicts master", "X03", int(conflict.sum()),
                    "kept as given (not a model input)",
                    detail=", ".join(sorted(t.loc[conflict, "SKU_ID"].unique()))[:200])
    return t.drop(columns=["raw_row_id"])


MACRO_COLS = ["ISM_Manufacturing_PMI", "Auto_Production_YoY_Pct", "Vehicle_Inventory_Days",
              "Raw_Material_Cost_Index", "New_Vehicle_Orders_Index", "Industrial_Util_Rate_Pct",
              "Fuel_Price_Index", "EV_Adoption_Index"]


def clean_macro(audit: Audit) -> pd.DataFrame:
    """M-rules: dedupe months, repair decimal slips against neighbours, fill single blanks by
    linear interpolation. Every repaired cell is flagged."""
    f = "macro_indicators.csv"
    m = _read(f)
    per = m["Date"].map(parse_month)
    if per.isna().any():
        raise ValueError("bad macro dates")
    m["Date"] = [f"{a:04d}-{b:02d}" for a, b in per]
    for c in MACRO_COLS:
        m[c] = m[c].map(parse_float)
    # M10 duplicated month: keep the copy closest to the average of the neighbouring months.
    dmask = m["Date"].duplicated(keep=False)
    drop_idx = []
    for date, g in m[dmask].groupby("Date"):
        others = m[~dmask]
        prev = others[others["Date"] < date].iloc[-1]
        nxt = others[others["Date"] > date].iloc[0]
        mid = (prev[MACRO_COLS].astype(float) + nxt[MACRO_COLS].astype(float)) / 2
        scale = m[MACRO_COLS].std()
        dev = g[MACRO_COLS].sub(mid, axis=1).abs().div(scale, axis=1).sum(axis=1)
        keep = dev.idxmin()
        drop_idx += [i for i in g.index if i != keep]
        audit.issue(f, "duplicated month", "M10", len(g), "kept the copy closest to neighbour average",
                    detail=f"{date}: deviations {dev.round(3).tolist()}")
    audit.log(f, m.loc[drop_idx], "row", "present", "dropped", "M10", "duplicated month, worse neighbour fit")
    m = m.drop(index=drop_idx).sort_values("Date").reset_index(drop=True)
    # M09 unit block: a whole year recorded as a fraction instead of a percent (Auto_Production 2019).
    for c in MACRO_COLS:
        yr = m["Date"].str[:4]
        med_all = m[c].abs().median()
        for y, g in m.groupby(yr):
            gm = g[c].abs().median()
            if len(g) >= 6 and gm > 0 and gm < med_all / 30 and _close(gm * 100, med_all, 0.95):
                audit.log(f, m.loc[g.index], c, m.loc[g.index, c], m.loc[g.index, c] * 100, "M09",
                          f"{y} recorded as a fraction; other years are percent")
                audit.issue(f, f"{c} fraction instead of percent", "M09", len(g), "multiplied by 100",
                            detail=f"year {y}: median |x| {gm:.4f} vs {med_all:.2f} elsewhere")
                m.loc[g.index, c] = m.loc[g.index, c] * 100
    flags = pd.DataFrame("", index=m.index, columns=MACRO_COLS)
    for c in MACRO_COLS:
        x = m[c].copy()
        med = x.rolling(5, center=True, min_periods=3).median()
        spread = (x - med).abs().rolling(25, center=True, min_periods=6).median().clip(lower=1e-6)
        for idx in x.index[x.notna()]:
            v, mv = x[idx], med[idx]
            if np.isnan(mv) or abs(v - mv) <= 8 * max(spread[idx], 0.02 * abs(mv)):
                continue
            best = None
            for fct in (10, 0.1, 100, 0.01, -1):
                cand = v * fct
                if abs(cand - mv) <= 4 * max(spread[idx], 0.02 * abs(mv)):
                    best = (fct, cand)
                    break
            if best is not None:
                audit.log(f, m.loc[[idx]], c, v, best[1], "M11", f"value off by factor {best[0]} vs neighbours")
                audit.issue(f, f"{c} scale slip", "M11", 1, f"multiplied by {best[0]}",
                            before=v, after=best[1], detail=m.at[idx, "Date"])
                x[idx] = best[1]
                flags.at[idx, c] = f"scale_x{best[0]}"
            else:
                audit.issue(f, f"{c} unexplained jump", "M12", 1, "kept (could be real)",
                            before=v, detail=m.at[idx, "Date"])
        miss = x.isna()
        if miss.any():
            filled = x.interpolate(limit_direction="both")
            audit.log(f, m[miss], c, None, filled[miss], "M13", "blank; linear interpolation")
            audit.issue(f, f"{c} blank", "M13", int(miss.sum()), "linear interpolation",
                        detail=", ".join(m.loc[miss, "Date"]))
            flags.loc[miss, c] = "interpolated"
            x = filled
        m[c] = x
    m["Year"] = m["Date"].str[:4].astype(int)
    m["Month"] = m["Date"].str[5:].astype(int)
    m["is_future"] = m["Date"] > str(LAST_MONTH)
    m["repair_flags"] = flags.apply(lambda r: ";".join(f"{c}:{v}" for c, v in r.items() if v), axis=1)
    return m.drop(columns=["raw_row_id"])


def clean_events(audit: Audit) -> pd.DataFrame:
    f = "events_calendar.csv"
    e = _read(f)
    out = []
    for r in e.itertuples(index=False):
        s = r.Start_Date.strip()
        en = r.End_Date.strip()
        ps = parse_month(s)
        pe = parse_month(en) if en else None
        out.append({
            "Event_ID": r.Event_ID, "Start_Date": s, "End_Date": en or None,
            "Start_Month": f"{ps[0]:04d}-{ps[1]:02d}",
            "End_Month": f"{pe[0]:04d}-{pe[1]:02d}" if pe else None,
            "Start_Day": pd.Timestamp(s) if len(s) == 10 else pd.Timestamp(f"{s}-01"),
            "End_Day": (pd.Timestamp(en) if len(en) == 10 else pd.Period(en, "M").end_time.normalize()) if en else pd.NaT,
            "Scope_Type": r.Scope_Type, "Scope_Value": r.Scope_Value, "Event_Type": r.Event_Type,
            "Description": r.Description, "Open_Ended": not bool(en),
        })
    ev = pd.DataFrame(out)
    day = ev["Start_Date"].str.len() == 10
    audit.issue(f, "mixed month/day precision", "E01", int(day.sum()), "parsed both; day kept for holiday weighting")
    scope = ev["Scope_Value"].str.split(" | ", regex=False)
    ev["Scope_Customer"] = np.where(ev["Scope_Type"] == "Customer", scope.str[0], None)
    ev["Scope_Region"] = np.where(ev["Scope_Type"] == "Customer", scope.str[-1],
                                  np.where(ev["Scope_Type"] == "Region", ev["Scope_Value"], None))
    pct = ev["Description"].str.extract(r"about ([\d.]+)%")[0].astype(float)
    pct = pct.fillna(ev["Description"].str.extract(r"(\d+(?:\.\d+)?)% raw-material")[0].astype(float))
    ev["Pct"] = pct
    return ev


def clean_stockouts(audit: Audit) -> pd.DataFrame:
    f = "inventory_stockouts.csv"
    s = _read(f)
    per = s["Date"].map(parse_month)
    s["Date"] = [f"{a:04d}-{b:02d}" for a, b in per]
    s["SKU_ID"] = s["SKU_ID"].map(norm_sku)
    s["Region"] = s["Region"].map(norm_region)
    num = ["Requested_Units", "Carried_In_Units", "Shipped_Units", "Backordered_Units", "Lost_Units",
           "Fill_Rate_Pct", "Stockout_Days"]
    for c in num:
        s[c] = s[c].map(parse_float)
    lost = s.Requested_Units + s.Carried_In_Units - s.Shipped_Units - s.Backordered_Units
    bad = ~_close(lost, s.Lost_Units, 1e-9)
    audit.issue(f, "Lost_Units identity fails", "S01", int(bad.sum()), "none" if not bad.any() else "recomputed")
    s["Lost_Units"] = lost
    denom = s.Requested_Units + s.Carried_In_Units
    fr = np.where(denom > 0, 100 * s.Shipped_Units / denom, np.nan)
    frbad = ~(np.abs(fr - s.Fill_Rate_Pct) <= 0.15)
    audit.issue(f, "Fill_Rate_Pct does not equal Shipped/(Requested+Carried_In)", "S02", int(np.nansum(frbad)),
                "recomputed; original kept as Fill_Rate_Pct_reported")
    s["Fill_Rate_Pct_reported"] = s["Fill_Rate_Pct"]
    s["Fill_Rate_Pct"] = fr
    dup = s.duplicated(["Date", "SKU_ID", "Region"]).sum()
    audit.issue(f, "duplicate keys", "S03", int(dup), "none")
    return s.drop(columns=["raw_row_id"])


# ------------------------------------------------------------------- run ----
def run() -> dict:
    audit = Audit()
    master = clean_master(audit)
    test = clean_test(master, audit)
    customers = sorted(test["Customer_Name"].unique())

    df = load_train(audit)
    df = dedupe(df, audit)
    df = fix_dates(df, audit)
    df = fix_labels(df, master, customers, audit)
    df, ref = fix_numbers(df, audit)
    df = recover_regions(df, audit)
    sales, unresolved = build_sales(df, master, audit)
    stock = clean_stockouts(audit)
    sales = reconcile_with_stockouts(sales, stock, ref, master, audit)
    panel = build_panel(sales, master, audit)

    macro = clean_macro(audit)
    events = clean_events(audit)

    sales.to_parquet(CLEAN / "sales_clean.parquet", index=False)
    unresolved.to_parquet(CLEAN / "sales_unresolved.parquet", index=False)
    panel.drop(columns=["Period"]).to_parquet(CLEAN / "panel.parquet", index=False)
    master.assign(Launch_Date=master.Launch_Date.astype(str).replace("NaT", None),
                  EOL_Date=master.EOL_Date.astype(str).replace("NaT", None)).to_parquet(
        CLEAN / "sku_master_clean.parquet", index=False)
    test.to_parquet(CLEAN / "test_clean.parquet", index=False)
    macro.to_parquet(CLEAN / "macro_clean.parquet", index=False)
    events.to_parquet(CLEAN / "events_clean.parquet", index=False)
    stock.to_parquet(CLEAN / "stockouts_clean.parquet", index=False)
    ref.rename(columns={"_pp": "price_period"}).to_parquet(CLEAN / "price_reference.parquet", index=False)

    audit.write(OUT / "audit_log.parquet", OUT / "data_quality_report.json",
                extra={"summary": {"train_raw_rows": int(audit.issues[[i["rule"] for i in audit.issues].index("T00")]["rows_affected"]),
                                   "sales_clean_rows": len(sales), "unresolved_rows": len(unresolved),
                                   "panel_rows": len(panel), "series": int(sales.groupby(["SKU_ID", "Region"]).ngroups)}})
    return {"sales": len(sales), "unresolved": len(unresolved), "panel": len(panel)}
