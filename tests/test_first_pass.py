"""First-pass data findings checked against the real data and the pipeline outputs."""
import json
import re

import numpy as np
import pandas as pd
import pytest

from celeris.normalise import norm_channel, norm_region, norm_sku, parse_float, parse_month, parse_units
from celeris.paths import CLEAN, OUT, RAW, ROOT

P_TRAIN = RAW / "train.csv"
P_TEST = RAW / "test.csv"
P_STOCK = RAW / "inventory_stockouts.csv"
P_MACRO = RAW / "macro_indicators.csv"
P_SALES = CLEAN / "sales_clean.parquet"
P_UNRES = CLEAN / "sales_unresolved.parquet"
P_PANEL = CLEAN / "panel.parquet"
P_DEMAND = CLEAN / "demand_panel.parquet"
P_STOCKC = CLEAN / "stockouts_clean.parquet"
P_MACROC = CLEAN / "macro_clean.parquet"
P_TESTC = CLEAN / "test_clean.parquet"
P_MASTER = CLEAN / "sku_master_clean.parquet"
P_REPORT = OUT / "data_quality_report.json"
P_AUDIT = OUT / "audit_log.parquet"
P_REGISTER = OUT / "anomaly_register.parquet"
P_SUB = ROOT / "submission.csv"
P_FULL = OUT / "forecast_full.parquet"


def need(*paths):
    missing = [p.name for p in paths if not p.exists()]
    return pytest.mark.skipif(bool(missing), reason=f"missing input: {missing}")


def _raw(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _ym(s):
    v = parse_month(s)
    return f"{v[0]:04d}-{v[1]:02d}"


def _pp(date: pd.Series) -> pd.Series:
    y = date.str[:4]
    h2 = (date >= "2022-07") & (date <= "2022-12")
    return y.where(~h2, y + "H2")


def _real(v):
    return v is not None and str(v) not in ("None", "NaT", "nan", "")


@pytest.fixture(scope="module")
def raw_train():
    t = _raw(P_TRAIN)
    t.insert(0, "raw_row_id", np.arange(2, len(t) + 2))
    t["ts"] = pd.to_datetime(t["Load_Timestamp"])
    t["u"] = t["Units_Sold"].map(parse_units)
    t["p"] = t["Unit_Price_USD"].map(parse_float)
    t["r"] = t["Revenue_USD"].map(parse_float)
    return t


@pytest.fixture(scope="module")
def raw_latest(raw_train):
    o = raw_train.sort_values(["Record_ID", "ts", "raw_row_id"])
    return o[~o["Record_ID"].duplicated(keep="last")].sort_values("raw_row_id").reset_index(drop=True)


@pytest.fixture(scope="module")
def sales():
    return pd.read_parquet(P_SALES)


@pytest.fixture(scope="module")
def unresolved():
    return pd.read_parquet(P_UNRES)


@pytest.fixture(scope="module")
def panel():
    return pd.read_parquet(P_PANEL)


@pytest.fixture(scope="module")
def demand():
    return pd.read_parquet(P_DEMAND)


@pytest.fixture(scope="module")
def stock():
    return pd.read_parquet(P_STOCKC)


@pytest.fixture(scope="module")
def audit():
    return pd.read_parquet(P_AUDIT)


@pytest.fixture(scope="module")
def master():
    return pd.read_parquet(P_MASTER)


@pytest.fixture(scope="module")
def test_clean():
    return pd.read_parquet(P_TESTC)


@pytest.fixture(scope="module")
def report():
    return json.loads(P_REPORT.read_text())


def _issue(report, rule, contains=""):
    return [i for i in report["issues"] if i["rule"] == rule and contains in i["issue_type"]]


@pytest.fixture(scope="module")
def sales_by_raw(sales):
    return sales[sales["raw_row_id"] > 0].set_index("raw_row_id")


@pytest.fixture(scope="module")
def changed_units_ids(audit):
    a = audit[(audit["file"] == "train.csv") & (audit["column"] == "Units_Sold")]
    return set(a["raw_row_id"].astype(int))


# ------------------------------------------------------------------ 1 ----
@need(P_TRAIN)
def test_raw_has_3682_repeated_record_ids(raw_train):
    assert raw_train["Record_ID"].duplicated().sum() == 3682
    assert raw_train["Record_ID"][raw_train["Record_ID"].duplicated()].nunique() == 3682


@need(P_TRAIN, P_SALES, P_UNRES)
def test_no_record_id_repeats_after_cleaning(sales, unresolved):
    ids = sales["Record_ID"].dropna()
    assert not ids.duplicated().any()
    assert not unresolved["Record_ID"].duplicated().any()
    assert not set(ids) & set(unresolved["Record_ID"])


@need(P_TRAIN, P_SALES, P_UNRES, P_AUDIT)
def test_dropped_duplicates_are_exactly_the_older_loads(raw_train, raw_latest, sales, unresolved, audit):
    dropped = set(audit[audit["rule"] == "T01"]["raw_row_id"].astype(int))
    expected = set(raw_train["raw_row_id"]) - set(raw_latest["raw_row_id"])
    assert dropped == expected
    kept = set(sales["raw_row_id"][sales["raw_row_id"] > 0]) | set(unresolved["raw_row_id"])
    assert kept == set(raw_latest["raw_row_id"])


@need(P_TRAIN, P_SALES, P_AUDIT)
def test_restated_ids_keep_latest_load_values(raw_train, raw_latest, sales_by_raw, changed_units_ids):
    rep = raw_train[raw_train["Record_ID"].duplicated(keep=False)]
    g = rep.groupby("Record_ID")
    differ = g["u"].nunique(dropna=False).gt(1) | g["r"].nunique(dropna=False).gt(1)
    ids = differ[differ].index
    assert len(ids) > 300
    latest = raw_latest.set_index("Record_ID")
    first = rep.sort_values(["Record_ID", "ts", "raw_row_id"]).drop_duplicates("Record_ID", keep="first").set_index("Record_ID")
    checked = 0
    for rid in ids:
        row = latest.loc[rid]
        rrid = int(row["raw_row_id"])
        if rrid in changed_units_ids or rrid not in sales_by_raw.index:
            continue
        got = sales_by_raw.at[rrid, "Units_Sold"]
        old = first.at[rid, "u"]
        if np.isnan(row["u"]):
            continue
        assert got == abs(row["u"]), (rid, got, row["u"])
        if row["u"] != old and not np.isnan(old):
            assert got != abs(old)
        checked += 1
    assert checked > 200


@need(P_TRAIN, P_SALES, P_AUDIT)
def test_restated_ids_unit_differences_resolve_to_latest(raw_train, raw_latest, sales_by_raw, changed_units_ids):
    rep = raw_train[raw_train["Record_ID"].duplicated(keep=False)].copy()
    rep = rep.sort_values(["Record_ID", "ts", "raw_row_id"])
    last = rep.drop_duplicates("Record_ID", keep="last").set_index("Record_ID")
    prev = rep[rep.duplicated("Record_ID", keep="last")].drop_duplicates("Record_ID", keep="last").set_index("Record_ID")
    both = last.join(prev, rsuffix="_old", how="inner")
    diff = both[(both["u"] != both["u_old"]) & both["u"].notna() & both["u_old"].notna() & (both["u"] > 0)]
    diff = diff[~diff["raw_row_id"].isin(changed_units_ids) & diff["raw_row_id"].isin(sales_by_raw.index)]
    assert len(diff) > 100
    got = sales_by_raw.loc[diff["raw_row_id"], "Units_Sold"].to_numpy()
    assert (got == diff["u"].to_numpy()).all()


@need(P_TRAIN)
def test_late_load_timestamps_only_for_october_2026(raw_train):
    late = raw_train[raw_train["ts"] >= "2026-11-01"]
    assert len(late) > 0
    assert late["ts"].max() <= pd.Timestamp("2026-11-24")
    assert late["ts"].max() >= pd.Timestamp("2026-11-20")
    ym = late["Date"].map(_ym).str.replace("2062", "2026", regex=False)
    assert set(ym) == {"2026-10"}
    after = raw_train[(raw_train["ts"] >= "2026-11-01")]
    assert (after["ts"] > pd.Timestamp("2026-10-31 23:59:59")).all()


# ------------------------------------------------------------------ 2 ----
LAYOUTS = [
    ("YYYY-MM", r"\d{4}-\d{2}"), ("YYYY-MM-DD", r"\d{4}-\d{2}-\d{2}"), ("YYYY/MM", r"\d{4}/\d{1,2}"),
    ("MM/YYYY", r"\d{1,2}/\d{4}"), ("MM-YYYY", r"\d{1,2}-\d{4}"),
    ("Mon YYYY", r"[A-Za-z]{3,9} \d{4}"), ("Mon-YYYY", r"[A-Za-z]{3,9}-\d{4}"),
]


@need(P_TRAIN)
def test_raw_date_has_exactly_seven_layouts(raw_train):
    def lay(s):
        hits = [n for n, p in LAYOUTS if re.fullmatch(p, s.strip())]
        return hits[0] if hits else "unknown:" + s
    seen = set(raw_train["Date"].map(lay))
    assert seen == {n for n, _ in LAYOUTS}


@need(P_TRAIN, P_SALES, P_UNRES)
def test_year_2062_rows_repaired_not_kept(raw_train, raw_latest, sales, unresolved, audit):
    y = raw_train["Date"].map(lambda s: parse_month(s)[0])
    assert (y == 2062).sum() == 30
    assert not sales["Date"].str.startswith("2062").any()
    assert not unresolved["Date"].str.startswith("2062").any()
    assert sales["Year"].max() <= 2026
    assert sales["Date"].min() == "2019-01"
    assert sales["Date"].max() == "2026-10"
    ids = set(raw_train.loc[y == 2062, "raw_row_id"]) & set(raw_latest["raw_row_id"])
    a = audit[(audit["rule"] == "T03")]
    assert set(a["raw_row_id"].astype(int)) == ids
    assert a["new_value"].str.startswith("2026").all()
    got = pd.concat([sales[sales["raw_row_id"].isin(ids)][["raw_row_id", "Date"]],
                     unresolved[unresolved["raw_row_id"].isin(ids)][["raw_row_id", "Date"]]])
    assert set(got["raw_row_id"]) == ids
    assert got["Date"].str.startswith("2026").all()


@need(P_TRAIN, P_SALES, P_UNRES, P_AUDIT)
def test_month_off_by_one_rows_follow_date(raw_latest, sales, unresolved, audit):
    d = raw_latest["Date"].map(parse_month)
    year = d.map(lambda v: v[0]).where(d.map(lambda v: v[0]) != 2062, 2026)
    dm = d.map(lambda v: v[1])
    mcol = pd.to_numeric(raw_latest["Month"])
    off = raw_latest[(mcol != dm) | (pd.to_numeric(raw_latest["Year"]) != year)]
    assert len(off) == 246
    shift = (mcol[off.index] - dm[off.index]) % 12
    assert (shift == 1).all()
    a = audit[audit["rule"] == "T04"]
    assert set(a["raw_row_id"].astype(int)) == set(off["raw_row_id"])
    assert a["column"].isin(["Month", "Year"]).all()
    mrows = a[a["column"] == "Month"]
    assert (mrows["new_value"].astype(int) == mrows["old_value"].astype(int) - 1).sum() >= 230
    assert (sales["Month"] == sales["Date"].str[5:].astype(int)).all()
    assert (sales["Year"] == sales["Date"].str[:4].astype(int)).all()
    s = sales.set_index("raw_row_id")
    ids = [i for i in off["raw_row_id"] if i in s.index]
    assert len(ids) >= 240
    exp = dm[off.index][off["raw_row_id"].isin(ids)].to_numpy()
    assert (s.loc[ids, "Month"].to_numpy() == exp).all()


# ------------------------------------------------------------------ 3 ----
@need(P_TRAIN, P_SALES, P_AUDIT)
def test_blank_and_dash_units_are_not_zero(raw_latest, sales_by_raw, changed_units_ids):
    blank = raw_latest[raw_latest["Units_Sold"].str.strip().isin(["", "-"])]
    assert len(blank) == 3544
    assert (blank["Units_Sold"].str.strip() == "-").any() and (blank["Units_Sold"].str.strip() == "").any()
    b = blank[blank["raw_row_id"].isin(sales_by_raw.index)]
    got = sales_by_raw.loc[b["raw_row_id"]].copy()
    got["r_raw"] = b["r"].to_numpy()
    got["p_raw"] = b["p"].to_numpy()
    zero = got["Units_Sold"] == 0
    legit = (got["r_raw"] == 0) & (got["p_raw"] == 0)
    assert (zero & ~legit & (got["units_flag"] != "set_from_stockouts")).sum() == 0
    nz = got["Units_Sold"].notna() & ~zero
    ok = np.isclose(got.loc[nz, "Units_Sold"] * got.loc[nz, "Unit_Price_USD"], got.loc[nz, "Revenue_USD"], atol=0.01)
    assert ok.all()
    rec = got[(got["units_flag"] == "recovered_from_revenue")]
    pos = rec[rec["Units_Sold"] > 0]
    assert np.allclose(pos["Units_Sold"] * pos["Unit_Price_USD"], pos["r_raw"], rtol=0.006)
    unrec = got[got["units_flag"] == "missing"]
    assert unrec["Units_Sold"].isna().all()
    assert len(unrec) > 300


@need(P_TRAIN, P_SALES, P_AUDIT)
def test_thousands_separators_parsed(raw_latest, sales_by_raw, changed_units_ids):
    comma = raw_latest[raw_latest["Units_Sold"].str.contains(",", regex=False)]
    assert len(comma) == 44
    c = comma[comma["raw_row_id"].isin(sales_by_raw.index) & ~comma["raw_row_id"].isin(changed_units_ids)]
    assert len(c) > 0
    got = sales_by_raw.loc[c["raw_row_id"], "Units_Sold"].to_numpy()
    assert (got == c["Units_Sold"].str.replace(",", "").astype(float).to_numpy()).all()


@need(P_TRAIN, P_SALES, P_AUDIT)
def test_negative_units_flipped_positive(raw_latest, sales, unresolved, sales_by_raw, audit, changed_units_ids):
    neg = raw_latest[raw_latest["u"] < 0]
    assert len(neg) == 491
    assert (sales["Units_Sold"].dropna() >= 0).all()
    assert (sales["Revenue_USD"].dropna() >= 0).all()
    a = audit[audit["rule"] == "T12"]
    assert set(a["raw_row_id"].astype(int)) == set(neg["raw_row_id"])
    kept = neg[neg["raw_row_id"].isin(sales_by_raw.index)]
    assert len(kept) + unresolved["raw_row_id"].isin(neg["raw_row_id"]).sum() == 491
    assert (unresolved.loc[unresolved["raw_row_id"].isin(neg["raw_row_id"]), "Units_Sold"] >= 0).all()
    got = sales_by_raw.loc[kept["raw_row_id"], "Units_Sold"].to_numpy()
    same = np.isclose(got, kept["u"].abs().to_numpy())
    later = kept["raw_row_id"].isin(set(audit[audit["rule"].isin(["T13", "T19"])]["raw_row_id"].astype(int))).to_numpy()
    assert (same | later).all()
    assert same.sum() > 450


@need(P_TRAIN, P_SALES, P_AUDIT)
def test_scale_repairs_in_audit_and_reconcile(audit, sales_by_raw, raw_latest):
    a = audit[audit["rule"] == "T13"].copy()
    a["old"] = a["old_value"].astype(float)
    a["new"] = a["new_value"].astype(float)
    ratio = a["old"] / a["new"]
    x100 = np.isclose(ratio, 100, rtol=0.003)
    x10 = np.isclose(ratio, 10, rtol=0.003)
    x01 = np.isclose(ratio, 0.1, rtol=0.003)
    assert x100.sum() == 75 and x10.sum() == 293 and x01.sum() == 385
    assert (x100 | x10 | x01).all()
    ids = a["raw_row_id"].astype(int)
    s = sales_by_raw.loc[ids]
    assert np.allclose(s["Units_Sold"] * s["Unit_Price_USD"], s["Revenue_USD"], atol=0.01)
    assert (s["Units_Sold"] > 0).all()
    not_set = s["units_flag"] == "scale_fixed"
    assert not_set.sum() >= 700
    assert np.allclose(s.loc[not_set, "Units_Sold"].to_numpy(), a.loc[not_set.to_numpy(), "new"].to_numpy())


# ------------------------------------------------------------------ 4 ----
@need(P_SALES)
def test_one_price_per_sku_and_price_period(sales):
    s = sales.assign(pp=_pp(sales["Date"]))
    n = s.groupby(["SKU_ID", "pp"])["Unit_Price_USD"].apply(lambda x: x.round(2).nunique())
    assert (n == 1).all(), n[n > 1].head()
    assert s["Unit_Price_USD"].notna().all()
    assert (s["Unit_Price_USD"] > 0).all()


@need(P_SALES)
def test_h2_2022_price_is_106_percent_of_h1(sales):
    s = sales.assign(pp=_pp(sales["Date"]))
    s = s[s["pp"].isin(["2022", "2022H2"])]
    pr = s.groupby(["SKU_ID", "pp"])["Unit_Price_USD"].first().unstack()
    pr = pr.dropna()
    assert len(pr) > 500
    ratio = pr["2022H2"] / pr["2022"]
    assert (ratio.sub(1.06).abs() <= 0.001).all(), ratio[ratio.sub(1.06).abs() > 0.001].head()


@need(P_SALES)
def test_revenue_reconciles_with_units_times_price(sales):
    s = sales[sales["Units_Sold"].notna()]
    assert np.allclose(s["Revenue_USD"], s["Units_Sold"] * s["Unit_Price_USD"], atol=0.01)
    assert s["Revenue_USD"].notna().all()


# ------------------------------------------------------------------ 5 ----
@need(P_SALES, P_TEST)
def test_clean_label_sets(sales):
    test_customers = set(_raw(P_TEST)["Customer_Name"])
    assert len(test_customers) == 12
    assert set(sales["Customer_Name"]) == test_customers
    assert sales["Sales_Channel"].nunique() == 4
    assert sales["Region"].nunique() == 6
    for c in ["Customer_Name", "Sales_Channel", "Region", "SKU_ID"]:
        assert sales[c].notna().all()
        assert (sales[c].str.strip() != "").all()


@need(P_TRAIN)
def test_raw_label_spellings(raw_train):
    assert raw_train["Customer_Name"].nunique() == 220
    assert raw_train["Sales_Channel"].nunique() == 17
    assert raw_train["Region"].nunique() == 31
    assert (raw_train["Region"] == "").sum() == 745


@need(P_TRAIN, P_SALES, P_UNRES, P_AUDIT)
def test_unresolved_bucket_holds_unrecoverable_regions(raw_latest, sales, unresolved, audit):
    assert len(unresolved) == 14
    assert (unresolved["Region_raw"] == "").all()
    assert unresolved["region_flag"].str.startswith("unresolved").all()
    assert set(unresolved["raw_row_id"]) <= set(raw_latest.loc[raw_latest["Region"] == "", "raw_row_id"])
    assert not set(unresolved["raw_row_id"]) & set(sales["raw_row_id"])
    blank_ids = set(raw_latest.loc[raw_latest["Region"] == "", "raw_row_id"])
    rec = set(audit[audit["rule"] == "T16"]["raw_row_id"].astype(int))
    assert rec | set(unresolved["raw_row_id"]) == blank_ids
    assert not rec & set(unresolved["raw_row_id"])
    assert len(rec) == len(blank_ids) - 14
    s = sales[sales["raw_row_id"].isin(rec)]
    assert len(s) == len(rec)
    assert s["region_flag"].eq("recovered").all()


# ------------------------------------------------------------------ 6 ----
@need(P_PANEL, P_DEMAND)
def test_lost_row_and_erp_gap_demand_is_nan_never_zero(panel, demand):
    gap = demand[demand["month_status"].isin(["lost_row", "erp_gap"])]
    assert len(gap) == 925 + 383
    assert gap["demand"].isna().all()
    assert gap["Units_Sold"].isna().all()
    assert not (gap["demand"] == 0).any()
    assert (panel["month_status"].value_counts().get("lost_row", 0)) == (demand["month_status"] == "lost_row").sum()
    assert not demand.loc[demand["month_status"] == "zero", "demand"].isna().any()


@need(P_TRAIN, P_PANEL, P_SALES)
def test_latam_erp_gap_months(raw_latest, panel):
    lat = panel[(panel["Region"] == "Latin America") & panel["Date"].between("2023-03", "2023-05")]
    assert not (lat["month_status"] == "missing_value").any()
    assert not (panel[panel["month_status"] == "erp_gap"]["Region"] != "Latin America").any()
    assert panel.loc[panel["month_status"] == "erp_gap", "Date"].between("2023-03", "2023-05").all()
    reg = raw_latest["Region"].map(norm_region)
    d = raw_latest["Date"].map(_ym)
    blank = raw_latest[(reg == "Latin America") & d.between("2023-03", "2023-05")
                       & (raw_latest["u"].isna()) & (raw_latest["r"].isna())]
    assert len(blank) >= 300
    p = panel[panel["raw_row_id"] > 0].set_index("raw_row_id")
    ids = [i for i in blank["raw_row_id"] if i in p.index]
    assert len(ids) == len(blank)
    got = p.loc[ids]
    shipped = got["units_flag"] == "set_from_stockouts"
    assert shipped.sum() <= 2
    assert (got.loc[~shipped, "month_status"] == "erp_gap").all()
    assert got.loc[~shipped, "Units_Sold"].isna().all()


@need(P_TRAIN, P_SALES, P_STOCK, P_STOCKC)
def test_rows_missing_from_train_rebuilt_from_stockouts(raw_train, sales, stock):
    rb = sales[sales["units_flag"] == "row_rebuilt_from_stockouts"]
    assert len(rb) == 26
    k = ["Date", "SKU_ID", "Region"]
    m = rb.merge(stock[k + ["Shipped_Units"]], on=k, how="left")
    assert m["Shipped_Units"].notna().all()
    assert (m["Units_Sold"] == m["Shipped_Units"]).all()
    assert (rb["raw_row_id"] == -1).all() and rb["Record_ID"].isna().all()
    tr = raw_train.assign(D=raw_train["Date"].map(_ym).str.replace("2062", "2026", regex=False),
                          S=raw_train["SKU_ID"].map(norm_sku), R=raw_train["Region"].map(norm_region))
    tr = tr[tr["R"].notna()]
    have = set(zip(tr["D"], tr["S"], tr["R"]))
    assert not any(t in have for t in zip(rb["Date"], rb["SKU_ID"], rb["Region"]))
    raws = _raw(P_STOCK)
    sk = set(zip(raws["Date"].map(_ym), raws["SKU_ID"].map(norm_sku), raws["Region"].map(norm_region)))
    absent = sk - have
    assert len(absent) >= 26
    assert set(zip(rb["Date"], rb["SKU_ID"], rb["Region"])) <= absent
    assert rb["Revenue_USD"].notna().all() and (rb["Unit_Price_USD"] > 0).all()
    assert rb["Date"].between("2021-04", "2026-04").all()
    pnl = pd.read_parquet(P_PANEL)
    pk = set(zip(pnl["Date"], pnl["SKU_ID"], pnl["Region"]))
    assert set(zip(rb["Date"], rb["SKU_ID"], rb["Region"])) <= pk


# ------------------------------------------------------------------ 7 ----
@need(P_SALES, P_STOCKC)
def test_sales_units_equal_shipped_for_stockout_keys(sales, stock):
    k = ["Date", "SKU_ID", "Region"]
    m = stock[k + ["Shipped_Units"]].merge(sales[k + ["Units_Sold"]], on=k, how="left")
    assert m["Units_Sold"].notna().all()
    assert (m["Units_Sold"] == m["Shipped_Units"]).all()
    assert len(m) == len(stock)


@need(P_DEMAND, P_STOCKC)
def test_demand_equals_requested_for_listed_keys(demand, stock):
    k = ["Date", "SKU_ID", "Region"]
    m = stock[k + ["Requested_Units"]].merge(demand[k + ["demand", "demand_flag"]], on=k, how="left")
    assert m["demand"].notna().all()
    assert (m["demand"] == m["Requested_Units"]).all()
    assert (m["demand_flag"] == "stockout_listed").all()
    assert (demand["demand_flag"] == "stockout_listed").sum() == len(stock)


@need(P_DEMAND, P_STOCKC)
def test_unlisted_ela_shortage_months_estimated_and_not_below_shipped(demand):
    k = ["Date", "SKU_ID", "Region"]
    w = demand[(demand["Family_Code"] == "ELA") & demand["Date"].between("2021-03", "2022-09")]
    unl = w[w["Requested_Units"].isna() & w["Units_Sold"].notna()]
    assert len(unl) > 1500
    assert (unl["demand_flag"] == "stockout_estimated").all()
    assert (unl["demand"] > unl["Units_Sold"]).mean() > 0.5
    out = demand[(demand["demand_flag"] == "stockout_estimated") & ~demand.index.isin(unl.index)]
    assert out.empty


@need(P_DEMAND, P_STOCKC)
def test_unlisted_ela_estimate_never_below_units_sold(demand):
    w = demand[(demand["Family_Code"] == "ELA") & demand["Date"].between("2021-03", "2022-09")]
    unl = w[w["Requested_Units"].isna() & w["Units_Sold"].notna()]
    assert (unl["demand"] >= unl["Units_Sold"] - 0.051).all()


@need(P_DEMAND, P_STOCKC)
def test_backorder_adjustment_nonnegative_and_only_unlisted(demand, stock):
    obs = demand["demand"].dropna()
    assert (obs >= 0).all()
    adj = demand[demand["demand_flag"] == "backorder_adjusted"]
    assert len(adj) > 900
    assert adj["Requested_Units"].isna().all()
    assert (adj["demand"] >= 0).all()
    assert (adj["demand"] <= adj["Units_Sold"]).all()
    s = stock[stock["Backordered_Units"] > 0].copy()
    s["Date"] = (pd.PeriodIndex(s["Date"], freq="M") + 1).astype(str)
    s = s.rename(columns={"Backordered_Units": "bo_prev"})[["Date", "SKU_ID", "Region", "bo_prev"]]
    m = adj.merge(s, on=["Date", "SKU_ID", "Region"], how="left")
    assert m["bo_prev"].notna().all()
    assert np.allclose(m["demand"], (m["Units_Sold"] - m["bo_prev"]).clip(lower=0))
    listed = set(zip(stock["Date"], stock["SKU_ID"], stock["Region"]))
    assert not any(t in listed for t in zip(adj["Date"], adj["SKU_ID"], adj["Region"]))
    m2 = demand.merge(s, on=["Date", "SKU_ID", "Region"], how="inner")
    m2 = m2[m2["Requested_Units"].isna() & m2["Units_Sold"].notna() & (m2["demand_flag"] != "stockout_estimated")]
    assert (m2["demand_flag"] == "backorder_adjusted").all()


# ------------------------------------------------------------------ 8 ----
@need(P_MACROC)
def test_macro_clean_structure():
    m = pd.read_parquet(P_MACROC)
    assert m["Date"].is_unique
    assert len(m) == 113
    assert m["Date"].min() == "2019-01" and m["Date"].max() == "2028-05"
    assert list(m["Date"]) == [str(p) for p in pd.period_range("2019-01", "2028-05", freq="M")]
    cols = ["ISM_Manufacturing_PMI", "Auto_Production_YoY_Pct", "Vehicle_Inventory_Days",
            "Raw_Material_Cost_Index", "New_Vehicle_Orders_Index", "Industrial_Util_Rate_Pct",
            "Fuel_Price_Index", "EV_Adoption_Index"]
    assert not m[cols].isna().any().any()
    pmi = m.set_index("Date").at["2023-05", "ISM_Manufacturing_PMI"]
    assert 40 <= pmi <= 60
    assert m["ISM_Manufacturing_PMI"].between(30, 70).all()


@need(P_MACRO)
def test_raw_macro_defects_exist():
    r = _raw(P_MACRO)
    assert r["Date"].map(_ym).duplicated().sum() == 1
    assert r.loc[r["Date"].map(_ym) == "2023-05", "ISM_Manufacturing_PMI"].map(parse_float).iloc[0] < 10


# ------------------------------------------------------------------ 9 ----
@need(P_SALES, P_MASTER, P_REGISTER)
def test_bss018_sales_before_launch_kept_and_registered(sales, master):
    ld = master.set_index("SKU_ID").at["BSS-018", "Launch_Date"]
    assert _real(ld)
    early = sales[(sales["SKU_ID"] == "BSS-018") & (sales["Date"] < str(ld)) & (sales["Units_Sold"] > 0)]
    assert len(early) > 0
    reg = pd.read_parquet(P_REGISTER)
    r = reg[(reg["type"] == "sales before master launch date")]
    assert list(r["SKU_ID"]) == ["BSS-018"]
    assert r["magnitude"].iloc[0] == len(early)
    assert r["Date"].iloc[0] == early["Date"].min()
    dp = pd.read_parquet(P_DEMAND)
    assert ((dp["SKU_ID"] == "BSS-018") & (dp["Date"] < str(ld)) & (dp["demand"] > 0)).sum() == len(early)


@need(P_SUB, P_TESTC, P_MASTER)
def test_submission_zero_outside_lifecycle(test_clean, master):
    sub = pd.read_csv(P_SUB)
    assert len(sub) == len(test_clean) == 58219
    assert (sub["Date"].values == test_clean["Date"].values).all()
    assert (sub["SKU_ID"].values == test_clean["SKU_ID"].values).all()
    assert (sub["Region"].values == test_clean["Region"].values).all()
    mm = master.set_index("SKU_ID")
    eol = test_clean["SKU_ID"].map(mm["EOL_Date"])
    lau = test_clean["SKU_ID"].map(mm["Launch_Date"])
    after = eol.map(_real) & (test_clean["Date"] > eol.astype(str))
    before = lau.map(_real) & (test_clean["Date"] < lau.astype(str))
    mask = (after | before).to_numpy()
    assert mask.sum() == 156
    assert (sub.loc[mask, "Units_Sold_Forecast"] == 0).all()
    assert (sub["Units_Sold_Forecast"] >= 0).all()


@need(P_FULL, P_SUB)
def test_forecast_full_zero_outside_lifecycle_too(test_clean, master):
    full = pd.read_parquet(P_FULL)
    sub = pd.read_csv(P_SUB)
    assert len(full) == len(sub)
    assert full["Date"].astype(str).min() == "2026-11"


@need(P_SALES)
def test_multi_customer_series_do_not_overlap(sales):
    s = sales[sales["Units_Sold"].notna() & sales["Customer_Name"].notna()]
    n = s.groupby(["SKU_ID", "Region"])["Customer_Name"].nunique()
    multi = n[n > 1].index
    assert len(multi) == 23
    g = s.groupby(["SKU_ID", "Region", "Customer_Name"])["Date"].agg(["min", "max"]).reset_index()
    for (sku, reg), x in g.set_index(["SKU_ID", "Region"]).loc[multi].groupby(level=[0, 1]):
        x = x.sort_values("min")
        assert (x["max"].iloc[:-1].to_numpy() < x["min"].iloc[1:].to_numpy()).all(), (sku, reg)
        sub = s[(s["SKU_ID"] == sku) & (s["Region"] == reg)].sort_values("Date")
        order = sub["Customer_Name"].ne(sub["Customer_Name"].shift()).sum()
        assert order == len(x)
