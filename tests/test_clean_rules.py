"""Unit tests for the train/macro cleaning rules in celeris.clean, on tiny synthetic frames."""
import numpy as np
import pandas as pd
import pytest

from celeris import clean
from celeris.audit import AUDIT_COLUMNS, Audit
from celeris.clean import (_is_adjacent_swap, _is_dropped_digit, build_panel, clean_macro, dedupe,
                           fix_dates, fix_labels, fix_numbers, recover_regions)

MASTER = pd.DataFrame({
    "SKU_ID": ["AAA-001", "BBB-002"],
    "Product_Family": ["Fam A", "Fam B"],
    "Business_Unit": ["BU A", "BU B"],
    "SKU_Description": ["Desc A", "Desc B"],
    "Powertrain_Application": ["Universal", "Universal"],
})
CUSTOMERS = ["Vantara Auto", "Nexon Motor Group"]
MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@pytest.fixture(autouse=True)
def _isolated_outputs(tmp_path, monkeypatch):
    """fix_labels writes customer_map.csv; keep it out of the repository outputs folder."""
    monkeypatch.setattr(clean, "OUT", tmp_path)


# ------------------------------------------------------------------ builders ----
def make_series(sku="AAA-001", region="Europe", customer="Vantara Auto", channel="Direct OEM",
                price=100.0, year=2024, months=range(1, 13), prefix="A"):
    """One raw series: every column is text, as the raw reader produces it."""
    info = MASTER.set_index("SKU_ID").loc[sku]
    rows = []
    for m in months:
        units = 10 + m
        ny, nm = (year + 1, 1) if m == 12 else (year, m + 1)
        rows.append({
            "Record_ID": f"{prefix}{year}{m:02d}", "Date": f"{year}-{m:02d}", "Year": str(year),
            "Month": str(m), "Product_Family": info.Product_Family, "Business_Unit": info.Business_Unit,
            "SKU_ID": sku, "SKU_Description": info.SKU_Description, "Customer_Name": customer,
            "Sales_Channel": channel, "Region": region, "Units_Sold": str(units),
            "Unit_Price_USD": f"{price:.2f}", "Revenue_USD": f"{units * price:.2f}",
            "Load_Timestamp": f"{ny}-{nm:02d}-01 01:00:00",
        })
    return pd.DataFrame(rows)


def finish(*frames):
    df = pd.concat(frames, ignore_index=True)
    df.insert(0, "raw_row_id", np.arange(2, len(df) + 2))
    return df


def edit(df, record_id, **cols):
    idx = df.index[df["Record_ID"] == record_id]
    assert len(idx) == 1, record_id
    for c, v in cols.items():
        df.loc[idx, c] = v
    return df


def prepare(df, audit=None):
    audit = audit or Audit()
    d = dedupe(df, audit)
    d = fix_dates(d, audit)
    d = fix_labels(d, MASTER, CUSTOMERS, audit)
    return d, audit


def repair(df):
    """dedupe -> fix_dates -> fix_labels -> fix_numbers; returns rows keyed by Record_ID."""
    d, audit = prepare(df)
    out, _ = fix_numbers(d, audit)
    return out.set_index("Record_ID"), audit


def base():
    """A clean year of one series plus one unexplained revenue error (A202412), which keeps the
    'other' revenue bucket non-empty so the digit checks run on at least one row."""
    df = finish(make_series())
    return edit(df, "A202412", Revenue_USD="9173.00")


# --------------------------------------------------------------------- 1 dedupe ----
def test_dedupe_keeps_latest_load_timestamp_even_when_listed_first():
    later = make_series(months=[1], prefix="D")
    earlier = later.copy()
    later["Units_Sold"] = "99"
    later["Load_Timestamp"] = "2024-03-01 01:00:00"
    earlier["Units_Sold"] = "10"
    earlier["Load_Timestamp"] = "2024-02-01 01:00:00"
    other = make_series(months=[2], prefix="E")
    df = finish(later, earlier, other)
    out = dedupe(df, Audit())
    assert out["Record_ID"].is_unique
    assert len(out) == 2
    kept = out.set_index("Record_ID").loc["D202401"]
    assert kept["Units_Sold"] == "99"
    assert kept["raw_row_id"] == 2


def test_dedupe_exact_copies_keep_one_row_and_log_the_drop():
    row = make_series(months=[4], prefix="X")
    df = finish(row, row.copy(), make_series(months=[5], prefix="Y"))
    audit = Audit()
    out = dedupe(df, audit)
    assert sorted(out["Record_ID"]) == ["X202404", "Y202405"]
    assert (audit.table()["rule"] == "T01").sum() == 1


# -------------------------------------------------------------------- 2 dates ----
def test_fix_dates_parses_all_seven_layouts():
    df = finish(make_series(months=range(1, 8)))
    layouts = [
        lambda m: f"2024-{m:02d}", lambda m: f"2024-{m:02d}-01", lambda m: f"2024/{m:02d}",
        lambda m: f"{m:02d}/2024", lambda m: f"{m:02d}-2024", lambda m: f"{MONTH_ABBR[m - 1]} 2024",
        lambda m: f"{MONTH_ABBR[m - 1]}-2024",
    ]
    for m, fmt in enumerate(layouts, start=1):
        df.loc[m - 1, "Date"] = fmt(m)
    out = fix_dates(df.copy(), Audit())
    assert out["Date"].tolist() == [f"2024-{m:02d}" for m in range(1, 8)]
    assert out["Period"].tolist() == [pd.Period(f"2024-{m:02d}", "M") for m in range(1, 8)]


def test_fix_dates_repairs_year_2062_from_year_column():
    df = finish(make_series(year=2026, months=[5]))
    df.loc[0, "Date"] = "2062-05"
    audit = Audit()
    out = fix_dates(df.copy(), audit)
    assert out.loc[0, "Date"] == "2026-05"
    assert out.loc[0, "Period"] == pd.Period("2026-05", "M")
    assert out.loc[0, "Year"] == 2026
    assert (audit.table()["rule"] == "T03").any()


def test_fix_dates_date_wins_over_month_column():
    df = finish(make_series(months=[3]))
    df.loc[0, "Month"] = "7"
    audit = Audit()
    out = fix_dates(df.copy(), audit)
    assert out.loc[0, "Month"] == 3
    assert out.loc[0, "Year"] == 2024
    t = audit.table()
    assert ((t["rule"] == "T04") & (t["column"] == "Month") & (t["old_value"] == "7")
            & (t["new_value"] == "3")).any()


# ------------------------------------------------------------------- 3 labels ----
def test_fix_labels_normalises_variants_and_master_attributes():
    df = finish(make_series(months=range(1, 6)))
    edit(df, "A202401", SKU_ID=" aaa001", Region="APAC", Sales_Channel="oem direct")
    edit(df, "A202402", Region="N. America", Sales_Channel="t1 distributor")
    edit(df, "A202403", Product_Family="")
    edit(df, "A202404", Business_Unit="Wrong BU")
    edit(df, "A202405", Customer_Name="Vantra Auto")
    out, audit = prepare(df)
    out = out.set_index("Record_ID")
    assert out.loc["A202401", "SKU_ID"] == "AAA-001"
    assert out.loc["A202401", "Region"] == "Asia Pacific"
    assert out.loc["A202401", "Sales_Channel"] == "Direct OEM"
    assert out.loc["A202402", "Region"] == "North America"
    assert out.loc["A202402", "Sales_Channel"] == "Tier-1 Distributor"
    assert out.loc["A202403", "Product_Family"] == "Fam A"
    assert out.loc["A202404", "Business_Unit"] == "BU A"
    assert out.loc["A202405", "Customer_Name"] == "Vantara Auto"
    assert set(out["Customer_Name"]) == {"Vantara Auto"}
    rules = set(audit.table()["rule"])
    assert {"T05", "T06", "T07", "T08", "T09"} <= rules


def test_fix_labels_blank_region_stays_missing():
    df = finish(make_series(months=[1, 2]))
    edit(df, "A202401", Region="")
    out, _ = prepare(df)
    assert out["Region"].isna().tolist() == [True, False]


# ---------------------------------------------------------------- 4 unit scale ----
@pytest.mark.parametrize("factor", [10, 100])
def test_unit_scale_errors_are_repaired_from_revenue_over_price(factor):
    df = base()
    edit(df, "A202405", Units_Sold=str(15 * factor))
    out, _ = repair(df)
    row = out.loc["A202405"]
    assert row["Units_Sold"] == 15
    assert row["Revenue_USD"] == pytest.approx(1500.0)
    assert row["Unit_Price_USD"] == pytest.approx(100.0)
    assert row["units_flag"] == "scale_fixed"
    assert row["revenue_flag"] == ""
    assert (out.drop(index="A202405")["units_flag"] == "").all()


# ------------------------------------------------------------ 5 India-style error ----
def test_india_price_x10_units_div10_is_repaired():
    df = base()
    edit(df, "A202410", Unit_Price_USD="1000.00", Units_Sold="2")  # true: 20 units at 100.00
    out, _ = repair(df)
    row = out.loc["A202410"]
    assert row["Units_Sold"] == 20
    assert row["Unit_Price_USD"] == pytest.approx(100.0)
    assert row["Revenue_USD"] == pytest.approx(2000.0)
    assert row["units_flag"] == "scale_fixed"
    assert row["price_flag"] == "x10"


# -------------------------------------------------------------- 6 price repair ----
def test_price_x100_with_true_revenue_resets_price_and_keeps_units():
    df = base()
    edit(df, "A202406", Unit_Price_USD="10000.00")
    out, _ = repair(df)
    row = out.loc["A202406"]
    assert row["Unit_Price_USD"] == pytest.approx(100.0)
    assert row["Units_Sold"] == 16
    assert row["Revenue_USD"] == pytest.approx(1600.0)
    assert row["price_flag"] == "x100"
    assert row["units_flag"] == ""


def test_zero_price_on_positive_units_gets_list_price_and_revenue():
    df = base()
    edit(df, "A202406", Unit_Price_USD="0", Revenue_USD="0")
    out, _ = repair(df)
    row = out.loc["A202406"]
    assert row["Unit_Price_USD"] == pytest.approx(100.0)
    assert row["Units_Sold"] == 16
    assert row["Revenue_USD"] == pytest.approx(1600.0)
    assert row["price_flag"] == "zero price on a units>0 line"
    assert row["revenue_flag"] == "zero (price was 0)"


# ------------------------------------------------------------ 7 revenue repair ----
def test_revenue_x10_is_recomputed():
    df = base()
    edit(df, "A202402", Revenue_USD="12000.00")
    out, _ = repair(df)
    assert out.loc["A202402", "Revenue_USD"] == pytest.approx(1200.0)
    assert out.loc["A202402", "revenue_flag"] == "x10"
    assert out.loc["A202402", "Units_Sold"] == 12


def test_revenue_digit_transposition_is_labelled():
    df = base()
    # true revenue of A202403 is 1300.00; "3100.00" swaps its first two digits
    edit(df, "A202403", Revenue_USD="3100.00")
    out, _ = repair(df)
    assert out.loc["A202403", "Revenue_USD"] == pytest.approx(1300.0)
    assert out.loc["A202403", "revenue_flag"] == "digit transposition"


def test_revenue_dropped_digit_is_labelled():
    df = base()
    edit(df, "A202411", Revenue_USD="200.00")  # true 2100.00 with the '1' removed
    out, _ = repair(df)
    assert out.loc["A202411", "Revenue_USD"] == pytest.approx(2100.0)
    assert out.loc["A202411", "revenue_flag"] == "digit dropped"


@pytest.mark.parametrize("a,b,expected", [
    (3100.0, 1300.0, True),
    (1324.0, 1234.0, True),
    (1300.0, 1300.0, False),
    (1234.0, 3214.0, False),
    (1234.0, 1255.0, False),
    (1234.0, 12340.0, False),
])
def test_is_adjacent_swap(a, b, expected):
    assert _is_adjacent_swap(a, b) is expected


@pytest.mark.parametrize("a,b,expected", [
    (234.0, 1234.0, True),
    (2500.0, 23500.0, True),
    (1234.0, 234.0, False),
    (1234.0, 1234.0, False),
    (1234.0, 5678.0, False),
    (123.0, 12345.0, False),
])
def test_is_dropped_digit(a, b, expected):
    assert _is_dropped_digit(a, b) is expected


# ---------------------------------------------------------------- 8 sign errors ----
def test_negative_units_and_revenue_are_sign_flipped():
    df = base()
    edit(df, "A202407", Units_Sold="-17", Revenue_USD="-1700.00")
    out, _ = repair(df)
    row = out.loc["A202407"]
    assert row["Units_Sold"] == 17
    assert row["Revenue_USD"] == pytest.approx(1700.0)
    assert row["units_flag"] == "sign_fixed"


def test_fix_numbers_runs_when_no_revenue_error_is_unexplained():
    out, _ = repair(finish(make_series()))
    assert (out["revenue_flag"] == "").all()


def test_unexplained_revenue_is_recomputed_and_flagged_other():
    out, _ = repair(base())
    assert out.loc["A202412", "revenue_flag"] == "other"
    assert out.loc["A202412", "Revenue_USD"] == pytest.approx(2200.0)


# ------------------------------------------------------------- 9 missing units ----
def test_blank_units_recovered_from_whole_number_revenue():
    df = base()
    edit(df, "A202408", Units_Sold="")
    edit(df, "A202409", Units_Sold="-")
    out, _ = repair(df)
    assert out.loc["A202408", "Units_Sold"] == 18
    assert out.loc["A202409", "Units_Sold"] == 19
    assert out.loc["A202408", "units_flag"] == "recovered_from_revenue"


def test_blank_units_with_blank_revenue_stays_missing_not_zero():
    df = base()
    edit(df, "A202408", Units_Sold="", Revenue_USD="")
    out, _ = repair(df)
    assert pd.isna(out.loc["A202408", "Units_Sold"])
    assert pd.isna(out.loc["A202408", "Revenue_USD"])
    assert out.loc["A202408", "units_flag"] == "missing"


def test_blank_units_with_fractional_implied_quantity_is_not_guessed():
    df = base()
    edit(df, "A202408", Units_Sold="", Revenue_USD="1850.00")  # 18.5 units: not a whole number
    out, _ = repair(df)
    assert pd.isna(out.loc["A202408", "Units_Sold"])


# ------------------------------------------------------------ 10 region recovery ----
def _region_frame():
    def series(region, holes):
        s = make_series(region=region, months=[m for m in range(1, 7) if m not in holes],
                        prefix=region[:2])
        return s
    europe = series("Europe", holes={3, 5})
    india = series("India", holes={5})
    blank = pd.concat([
        make_series(region="", months=[3], prefix="U"),                      # only Europe has a hole
        make_series(region="", months=[4], prefix="V"),                      # no hole anywhere
        make_series(region="", months=[5], prefix="W"),                      # both series have a hole
        make_series(region="", months=[3], customer="Nexon Motor Group", prefix="Z"),  # wrong customer
    ], ignore_index=True)
    df = finish(europe, india, blank)
    df["Region"] = df["Region"].replace("", None)
    df["Period"] = pd.PeriodIndex(df["Date"], freq="M")
    df["Customer_Name"] = df["Customer_Name"].astype(object)
    return df


def test_recover_regions_assigns_only_unique_candidate_and_flags_the_rest():
    df = _region_frame()
    out = recover_regions(df, Audit()).set_index("Record_ID")
    assert out.loc["U202403", "Region"] == "Europe"
    assert out.loc["U202403", "region_flag"] == "recovered"
    for rid in ["V202404", "W202405", "Z202403"]:
        assert pd.isna(out.loc[rid, "Region"])
        assert out.loc[rid, "region_flag"].startswith("unresolved")
    assert out.loc["W202405", "region_flag"] == "unresolved (2 candidates)"
    assert out.loc["V202404", "region_flag"] == "unresolved (0 candidates)"


def test_recover_regions_leaves_rows_with_region_untouched():
    df = _region_frame()
    out = recover_regions(df, Audit())
    have = out[~out["Record_ID"].str.match(r"^[UVWZ]")]
    assert have["Region"].notna().all()
    assert (have["region_flag"] == "").all()


# ----------------------------------------------------------------- 11 panel ----
def _sales(sku, region, months, units_by_month=None, **attrs):
    rows = []
    for m in months:
        rows.append({
            "Date": m, "SKU_ID": sku, "Region": region,
            "Units_Sold": (units_by_month or {}).get(m, 10.0),
            "Product_Family": "Fam A", "Family_Code": sku[:3], "Business_Unit": "BU A",
            "SKU_Description": "Desc A", "Sales_Channel": "Direct OEM",
            "Powertrain_Application": "Universal", "Customer_Name": "Vantara Auto",
        })
    return pd.DataFrame(rows)


def test_build_panel_month_status():
    europe = _sales("AAA-001", "Europe", ["2024-01", "2024-02", "2024-04", "2024-05", "2024-06"],
                    units_by_month={"2024-04": 0.0, "2024-05": np.nan})
    latam = _sales("AAA-001", "Latin America",
                   ["2023-01", "2023-03", "2023-05", "2023-06", "2023-07", "2023-08"])
    latam = latam[latam["Date"] != "2023-03"]  # the ERP window starts in 2023-03
    sales = pd.concat([europe, latam], ignore_index=True)
    panel = build_panel(sales, MASTER, Audit())
    status = panel.set_index(["Region", "Date"])["month_status"]
    assert status[("Europe", "2024-01")] == "observed"
    assert status[("Europe", "2024-03")] == "lost_row"
    assert status[("Europe", "2024-04")] == "zero"
    assert status[("Europe", "2024-05")] == "missing_value"
    assert status[("Latin America", "2023-02")] == "lost_row"
    assert status[("Latin America", "2023-03")] == "erp_gap"
    assert status[("Latin America", "2023-04")] == "erp_gap"
    assert status[("Latin America", "2023-05")] == "observed"


def test_build_panel_lost_rows_are_not_zero_and_inherit_attributes():
    europe = _sales("AAA-001", "Europe", ["2024-01", "2024-02", "2024-04"])
    panel = build_panel(europe, MASTER, Audit())
    hole = panel[panel["Date"] == "2024-03"].iloc[0]
    assert hole["month_status"] == "lost_row"
    assert pd.isna(hole["Units_Sold"])
    assert hole["Customer_Name"] == "Vantara Auto"
    assert hole["Sales_Channel"] == "Direct OEM"
    assert len(panel) == 4


def test_build_panel_erp_gap_only_applies_to_latin_america():
    sales = pd.concat([
        _sales("AAA-001", "Latin America", ["2023-02", "2023-05"]),
        _sales("AAA-001", "Europe", ["2023-02", "2023-05"]),
    ], ignore_index=True)
    status = build_panel(sales, MASTER, Audit()).set_index(["Region", "Date"])["month_status"]
    assert status[("Latin America", "2023-04")] == "erp_gap"
    assert status[("Europe", "2023-04")] == "lost_row"


# ------------------------------------------------------------------ 12 macro ----
@pytest.fixture(scope="module")
def macro():
    return clean_macro(Audit())


def test_macro_has_unique_months(macro):
    assert not macro["Date"].duplicated().any()


def test_macro_ism_pmi_may_2023_is_plausible(macro):
    v = macro.loc[macro["Date"] == "2023-05", "ISM_Manufacturing_PMI"].iloc[0]
    assert 40 < v < 60


def test_macro_indicators_have_no_missing_values(macro):
    assert not macro[clean.MACRO_COLS].isna().any().any()


def test_macro_auto_production_2019_is_in_percent_units(macro):
    y2019 = macro.loc[macro["Date"].str.startswith("2019"), "Auto_Production_YoY_Pct"]
    assert y2019.abs().median() > 1


# ------------------------------------------------------------------ 13 audit ----
def test_fix_numbers_writes_audit_entries_for_every_numeric_rule():
    df = base()
    edit(df, "A202402", Revenue_USD="12000.00")                          # T15
    edit(df, "A202403", Units_Sold="-13", Revenue_USD="-1300.00")        # T12
    edit(df, "A202405", Units_Sold="150")                                # T13
    edit(df, "A202406", Unit_Price_USD="10000.00")                       # T11
    edit(df, "A202408", Units_Sold="")                                   # T14
    out, audit = repair(df)
    issue_rules = {i["rule"] for i in audit.issues}
    assert {"T11", "T12", "T13", "T14", "T15"} <= issue_rules
    table = audit.table()
    assert list(table.columns) == AUDIT_COLUMNS
    assert {"T11", "T12", "T13", "T14", "T15"} <= set(table["rule"])
    assert table["raw_row_id"].min() >= 2
    t15 = table[table["rule"] == "T15"]
    assert t15["column"].eq("Revenue_USD").all()


def test_empty_audit_table_still_has_audit_columns():
    assert list(Audit().table().columns) == AUDIT_COLUMNS
