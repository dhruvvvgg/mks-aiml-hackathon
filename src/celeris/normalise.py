"""Label and value normalisers shared by every cleaning step.

Each function is pure and unit tested. They return None (or NaN) for values
that cannot be interpreted, so callers can count and log them.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

REGIONS = ["North America", "Europe", "Asia Pacific", "India", "Latin America", "Middle East & Africa"]
CHANNELS = ["Direct OEM", "Tier-1 Distributor", "Aftermarket", "Export"]

_REGION_ALIASES = {
    "north america": "North America", "n. america": "North America", "na": "North America",
    "n america": "North America",
    "europe": "Europe", "eu": "Europe",
    "asia pacific": "Asia Pacific", "asia-pacific": "Asia Pacific", "apac": "Asia Pacific",
    "india": "India",
    "latin america": "Latin America", "latin-america": "Latin America", "latam": "Latin America",
    "middle east & africa": "Middle East & Africa", "middle east and africa": "Middle East & Africa",
    "me&a": "Middle East & Africa", "mea": "Middle East & Africa",
}

_CHANNEL_ALIASES = {
    "direct oem": "Direct OEM", "direct-oem": "Direct OEM", "oem direct": "Direct OEM",
    "tier-1 distributor": "Tier-1 Distributor", "tier 1 distributor": "Tier-1 Distributor",
    "t1 distributor": "Tier-1 Distributor",
    "aftermarket": "Aftermarket", "after-market": "Aftermarket",
    "export": "Export",
}


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


def norm_region(s) -> str | None:
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return None
    k = _key(s)
    if k == "":
        return None
    return _REGION_ALIASES.get(k)


def norm_channel(s) -> str | None:
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return None
    k = _key(s)
    if k == "":
        return None
    return _CHANNEL_ALIASES.get(k)


_SKU_RE = re.compile(r"^([A-Za-z]{3})[\s_\-]*0*(\d{1,3})$")


def norm_sku(s) -> str | None:
    """Map 'bss-001', 'BSS001', ' BSS-001', 'BSS_001', 'BSS-1' to 'BSS-001'."""
    if s is None:
        return None
    m = _SKU_RE.match(str(s).strip())
    if not m:
        return None
    return f"{m.group(1).upper()}-{int(m.group(2)):03d}"


def parse_month(s) -> tuple[int, int] | None:
    """Parse the seven date layouts seen in the ERP extract to (year, month).

    Layouts: YYYY-MM, YYYY-MM-DD, YYYY/MM, MM/YYYY, MM-YYYY, Mon YYYY, Mon-YYYY.
    Returns None if the layout is unknown or the month is out of range.
    """
    if s is None:
        return None
    t = str(s).strip()
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})(?:-(\d{1,2}))?", t)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
    else:
        m = re.fullmatch(r"(\d{1,2})[-/](\d{4})", t)
        if m:
            y, mo = int(m.group(2)), int(m.group(1))
        else:
            m = re.fullmatch(r"([A-Za-z]{3})[a-z]*[\s\-](\d{4})", t)
            if not m or m.group(1).lower() not in MONTHS:
                return None
            y, mo = int(m.group(2)), MONTHS[m.group(1).lower()]
    if not 1 <= mo <= 12:
        return None
    return y, mo


def parse_units(s) -> float:
    """Parse Units_Sold text. Blank and '-' are missing (NaN). '4,400' -> 4400."""
    if s is None:
        return np.nan
    t = str(s).strip()
    if t in ("", "-", "nan", "NaN", "None"):
        return np.nan
    t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return np.nan


def parse_float(s) -> float:
    if s is None:
        return np.nan
    t = str(s).strip().replace(",", "")
    if t in ("", "-"):
        return np.nan
    try:
        return float(t)
    except ValueError:
        return np.nan


_CUST_SUFFIX = re.compile(r"\b(inc|ltd|llc|gmbh|corp|co|plc|sa|ag)\b\.?")


def customer_key(s) -> str:
    """Aggressive key used only for fuzzy clustering of customer spellings."""
    t = unicodedata.normalize("NFKD", str(s)).lower()
    t = _CUST_SUFFIX.sub(" ", t)
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def month_index(year, month):
    """Integer month index (months since 2000-01) for vectorised maths."""
    return (np.asarray(year) - 2000) * 12 + (np.asarray(month) - 1)


def period_str(year: int, month: int) -> str:
    return f"{int(year):04d}-{int(month):02d}"


def to_period(s: pd.Series) -> pd.Series:
    return pd.PeriodIndex(s, freq="M")


def map_customers(raw_names, canonical) -> pd.DataFrame:
    """Map every raw customer spelling to one canonical name.

    Scores use rapidfuzz WRatio on `customer_key`. Returns one row per raw
    spelling with the best match, its score and the margin to the runner-up,
    so ambiguous mappings can be reviewed.
    """
    from rapidfuzz import fuzz, process

    canon_keys = {customer_key(c): c for c in canonical}
    keys = list(canon_keys)
    rows = []
    for raw in pd.unique(pd.Series(list(raw_names), dtype="object")):
        k = customer_key(raw)
        if k == "":
            rows.append((raw, None, 0.0, 0.0))
            continue
        res = process.extract(k, keys, scorer=fuzz.ratio, limit=2)
        best, s1 = res[0][0], res[0][1]
        s2 = res[1][1] if len(res) > 1 else 0.0
        rows.append((raw, canon_keys[best], float(s1), float(s1 - s2)))
    return pd.DataFrame(rows, columns=["raw", "canonical", "score", "margin"])
