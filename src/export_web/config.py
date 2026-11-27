"""Settings for the dashboard export. Nothing here is a model output: paths, rounding and the two
reliability thresholds that outputs/review/plan_filter_context.parquet applies but does not store."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FREEZE_MD = ROOT / "docs" / "FREEZE.md"
DEFAULT_OUT = ROOT / "web" / "public" / "data"
FREEZE_TAG = "backend-freeze-v2"

# Files the export may read: everything listed in docs/FREEZE.md (md5 checked on every read), the frozen
# data/clean/*.parquet, and outputs/review/* (tracked in git, written by the same pipeline, but not listed in
# FREEZE.md; their md5 is recorded as it is on disk and flagged "file" in the manifest).
CLEAN_PREFIX = "data/clean/"
REVIEW_PREFIX = "outputs/review/"

LAST_HISTORY = "2026-10"
FIRST_FORECAST = "2026-11"

# plan_filter_context.parquet stores the *result* of these rules (columns reliability_flag, reliability) but not the
# thresholds. They are copied from src/celeris/review_planning.py lines 40-41 (THIN_SERIES, CONF_HIGH, CONF_MED).
# tests/test_export_web.py checks that every row of the file is consistent with them.
THRESHOLDS = {
    "thin_series_below": 30,        # a selection with fewer series than this is flagged "thin"
    "reliability_high_wape_below": 0.25,
    "reliability_medium_wape_below": 0.40,   # at or above this: "low"
    "source": "src/celeris/review_planning.py THIN_SERIES, CONF_HIGH, CONF_MED (not stored in plan_filter_context.parquet)",
}

# Rounding: |x| < 10 -> 4 decimals (ratios, rates); otherwise 1 decimal (units, dollars). Whole numbers become ints.
RATIO_DECIMALS = 4
UNIT_DECIMALS = 1
RATIO_LIMIT = 10
