import numpy as np
import pytest

from celeris.normalise import (customer_key, map_customers, norm_channel, norm_region, norm_sku,
                               parse_month, parse_units)


@pytest.mark.parametrize("raw,exp", [
    ("2024-03", (2024, 3)), ("2024-03-01", (2024, 3)), ("2024/03", (2024, 3)),
    ("03/2024", (2024, 3)), ("03-2024", (2024, 3)), ("Mar 2024", (2024, 3)),
    ("Mar-2024", (2024, 3)), (" 2024-3 ", (2024, 3)), ("2024-13", None), ("garbage", None),
])
def test_parse_month_layouts(raw, exp):
    assert parse_month(raw) == exp


@pytest.mark.parametrize("raw,exp", [
    ("BSS-001", "BSS-001"), ("bss-001", "BSS-001"), ("BSS001", "BSS-001"), (" BSS-001", "BSS-001"),
    ("BSS_001", "BSS-001"), ("BSS-27", "BSS-027"), ("BSS-7", "BSS-007"), ("XX-1", None),
])
def test_norm_sku(raw, exp):
    assert norm_sku(raw) == exp


@pytest.mark.parametrize("raw,exp", [
    ("NA", "North America"), ("N. America", "North America"), ("india ", "India"),
    ("APAC", "Asia Pacific"), ("Asia-Pacific", "Asia Pacific"), ("LatAm", "Latin America"),
    ("ME&A", "Middle East & Africa"), ("Middle East and Africa", "Middle East & Africa"),
    ("EU", "Europe"), ("", None), ("Mars", None),
])
def test_norm_region(raw, exp):
    assert norm_region(raw) == exp


@pytest.mark.parametrize("raw,exp", [
    ("T1 Distributor", "Tier-1 Distributor"), ("OEM Direct", "Direct OEM"), ("After-market", "Aftermarket"),
    ("EXPORT", "Export"), ("Export ", "Export"), ("AfterMarket", "Aftermarket"),
])
def test_norm_channel(raw, exp):
    assert norm_channel(raw) == exp


def test_parse_units():
    assert parse_units("4,400") == 4400
    assert np.isnan(parse_units("-"))
    assert np.isnan(parse_units(""))
    assert parse_units("-12") == -12


def test_customer_mapping_handles_typos_and_suffixes():
    canon = ["Vantara Auto", "Helios Auto Parts", "Apex Tier One"]
    m = map_customers(["Vntara Auto", "HELIOS AUTO PARTS", "Apex Tier One Inc.", "Apex  Tier One"], canon)
    assert m.set_index("raw").canonical.to_dict() == {
        "Vntara Auto": "Vantara Auto", "HELIOS AUTO PARTS": "Helios Auto Parts",
        "Apex Tier One Inc.": "Apex Tier One", "Apex  Tier One": "Apex Tier One"}
    assert customer_key("Apex Tier One Inc.") == "apex tier one"
