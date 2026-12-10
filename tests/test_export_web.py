"""The dashboard export: sources match the freeze, headline figures equal their files, series add up to the
hierarchy, and re-running gives byte-identical files."""
import gzip
import hashlib
import json
import math
import re
import subprocess

import pytest

from export_web import run
from export_web.config import DEFAULT_OUT, ROOT, THRESHOLDS
from export_web.core import Reader, md5_file

FREEZE = ROOT / "docs" / "FREEZE.md"
ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{32})` \|$")


def _freeze():
    rows = [ROW.match(l.strip()) for l in FREEZE.read_text().splitlines()]
    return {m.group(1): m.group(2) for m in rows if m}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    a, b = tmp_path_factory.mktemp("export_a"), tmp_path_factory.mktemp("export_b")
    ma, mb = run(a), run(b)
    return a, b, ma, mb


def _load(d, rel):
    return json.loads((d / rel).read_text(encoding="utf-8"))


def test_manifest_source_md5s(runs):
    a, _, m, _ = runs
    fz = _freeze()
    assert m["files"]
    seen = set()
    for e in m["files"]:
        assert e["sources"], e["path"]
        for s in e["sources"]:
            seen.add(s["path"])
            if s["path"] in fz:
                assert s["md5"] == fz[s["path"]], s
                assert s["md5_origin"] == "docs/FREEZE.md"
            else:
                assert s["path"].startswith(("data/clean/", "outputs/review/")), s
                assert s["md5"] == md5_file(ROOT / s["path"]), s
    assert "outputs/forecast_full.parquet" in seen and "data/clean/demand_panel.parquet" in seen


def test_review_sources_are_tracked_and_unmodified(runs):
    """outputs/review/* is not md5-listed in FREEZE.md; at least make sure git sees it unmodified."""
    _, _, m, _ = runs
    review = sorted({s["path"] for e in m["files"] for s in e["sources"] if s["path"].startswith("outputs/review/")})
    assert review
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", *review], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git not available")
    assert out.strip() == "", out


def test_manifest_hashes_and_sizes(runs):
    a, _, m, _ = runs
    for e in m["files"]:
        data = (a / e["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == e["sha256"], e["path"]
        assert len(data) == e["bytes"] and e["rows"] > 0
        assert len(gzip.compress(data, mtime=0)) < 5_000_000, e["path"]
    on_disk = {str(p.relative_to(a)) for p in a.rglob("*") if p.is_file()}
    assert on_disk == {e["path"] for e in m["files"]} | {"manifest.json"}


def _close(x, y, path=""):
    if isinstance(y, dict):
        assert set(x) == set(y), path
        for k in y:
            _close(x[k], y[k], f"{path}/{k}")
    elif isinstance(y, list):
        assert len(x) == len(y), path
        for i, (p, q) in enumerate(zip(x, y)):
            _close(p, q, f"{path}[{i}]")
    elif isinstance(y, bool) or isinstance(y, str) or y is None:
        assert x == y, path
    else:
        assert math.isclose(x, y, rel_tol=1e-4, abs_tol=0.06), (path, x, y)


def test_landing_equals_plan_summary(runs):
    a, *_ = runs
    src = json.loads((ROOT / "outputs/review/plan_summary.json").read_text())
    got = _load(a, "landing.json")
    _close(got, src)
    L, S = got["landing"], src["landing"]
    for k in ["forecast_p50_19m_units", "forecast_p50_first12m_units", "revenue_p50_usd", "value_at_risk_exceptions_usd", "history_last12_demand_units",
              "change_vs_last12_demand"]:
        assert math.isclose(L[k], S[k], rel_tol=1e-4, abs_tol=0.06), k
    assert L["next_month"]["p50"] == S["next_month"]["p50"]
    assert L["forecast_window"] == S["forecast_window"]


def test_series_sum_to_hierarchy_and_history(runs):
    a, *_ = runs
    hier = _load(a, "hierarchy.json")["levels"]["total"]["Total"]
    mt = _load(a, "monthly/total.json")["groups"]["Total"]
    n_hist, n_fc = 94, 19
    p50 = [0.0] * n_fc; dem = [0.0] * n_hist; ship = [0.0] * n_hist; p10 = [0.0] * n_fc; n_series = 0
    for fam in "BSS CSS ELA HYD PMP PTC THM".split():
        s = _load(a, f"series/{fam}.json")
        n_series += s["n_series"]
        assert len(s["hist_months"]) == n_hist and s["hist_months"][-1] == "2026-10" and s["fc_months"][0] == "2026-11"
        for row in s["fc"]["p50"]:
            for i, v in enumerate(row):
                p50[i] += v or 0
        for row in s["hist"]["demand"]:
            for i, v in enumerate(row):
                dem[i] += v or 0
        for row in s["hist"]["units_sold"]:
            for i, v in enumerate(row):
                ship[i] += v or 0
    assert n_series == len(_load(a, "filters.json")["pairs"]["rows"])
    for i in range(n_fc):
        assert abs(p50[i] - hier["p50_raw"][i]) <= 10, (i, p50[i], hier["p50_raw"][i])           # rounding of ~3,000 rows to 1 decimal
        assert abs(p50[i] - hier["p50"][i]) <= 0.0005 * hier["p50"][i], (i, p50[i], hier["p50"][i])  # hierarchy p50 is the sum of whole-unit row forecasts
    for i in range(n_hist):
        assert abs(dem[i] - mt["demand"][i]) <= 1, (i, dem[i], mt["demand"][i])
        assert abs(ship[i] - mt["shipped_units"][i]) <= 1, (i, ship[i], mt["shipped_units"][i])
    assert sum(mt["p50"][94:]) == pytest.approx(sum(hier["p50_raw"]), abs=5)


def test_family_totals_match_monthly_family(runs):
    a, *_ = runs
    mf = _load(a, "monthly/family.json")["groups"]
    for fam, g in mf.items():
        s = _load(a, f"series/{fam}.json")
        dem = [sum((r[i] or 0) for r in s["hist"]["demand"]) for i in range(94)]
        assert max(abs(x - y) for x, y in zip(dem, g["demand"][:94])) <= 1, fam


def test_lifecycle_exclusive_status_sums_to_forecast_series(runs):
    a, *_ = runs
    import pandas as pd
    life = _load(a, "lifecycle.json")
    ex = {r[0]: (r[1], r[2]) for r in life["series_status_exclusive"]["rows"]}
    fc = pd.read_parquet(ROOT / "outputs" / "forecast_full.parquet", columns=["SKU_ID", "Region"])
    assert sum(v[1] for v in ex.values()) == fc.drop_duplicates().shape[0]
    assert sum(v[0] for v in ex.values()) == len(fc)
    plain = {r[0]: r[2] for r in life["series_status"]["rows"]}["active"]
    assert ex["active"][1] == plain - ex["EOL"][1]  # the 18 end-of-life series are also "active" in some month


def test_rerun_is_byte_identical(runs):
    a, b, ma, mb = runs
    assert ma == mb
    for e in ma["files"]:
        assert (a / e["path"]).read_bytes() == (b / e["path"]).read_bytes(), e["path"]
    assert (a / "manifest.json").read_bytes() == (b / "manifest.json").read_bytes()


def test_committed_export_is_current(runs):
    a, *_ = runs
    if not (DEFAULT_OUT / "manifest.json").exists():
        pytest.skip("web/public/data not exported yet")
    assert (DEFAULT_OUT / "manifest.json").read_bytes() == (a / "manifest.json").read_bytes(), "run `python -m export_web` and commit web/public/data"


def test_thresholds_match_filter_context(runs):
    a, *_ = runs
    t = _load(a, "filter_context.json")
    cols = t["table"]["columns"]
    for r in t["table"]["rows"]:
        d = dict(zip(cols, r))
        assert (d["series"] < THRESHOLDS["thin_series_below"]) == (d["reliability_flag"] != "ok"), d
        w = d["backtest_wape_clean"]
        want = "high" if w < THRESHOLDS["reliability_high_wape_below"] else "medium" if w < THRESHOLDS["reliability_medium_wape_below"] else "low"
        assert d["reliability"] == want, d
    assert t["thresholds"] == THRESHOLDS


def test_insights_shape(runs):
    a, *_ = runs
    ins = _load(a, "insights.json")["insights"]
    views = {"today", "executive", "data_health", "demand_explorer", "anomaly_monitor", "forecast_accuracy", "lifecycle", "stockouts", "p90_exposure",
             "whatif", "macro", "exceptions", "download"}
    assert {i["view"] for i in ins} == views
    for v in views:
        assert 1 <= sum(i["view"] == v for i in ins) <= 2, v
    for i in ins:
        assert set(i) == {"id", "view", "text", "numbers", "source"}
        assert "{" not in i["text"] and "nan" not in i["text"].lower() and i["numbers"]
        first = i["source"].split(";")[0].split(" (")[0].strip()
        assert (ROOT / first).exists(), i["source"]
    ids = [i["id"] for i in ins]
    assert len(ids) == len(set(ids))
    # a spot check that the sentence numbers are the file's numbers
    S = json.loads((ROOT / "outputs/review/plan_summary.json").read_text())["landing"]
    t = next(i for i in ins if i["id"] == "today.next_month")
    assert t["numbers"]["p50"] == S["next_month"]["p50"] and f"{S['next_month']['p50']:,.0f}" in t["text"]


def test_reader_refuses_unlisted_files():
    R = Reader(ROOT)
    with pytest.raises(PermissionError):
        R.parquet("outputs/cache/anything.parquet")
    with pytest.raises(PermissionError):
        R.json("data/raw/problem_statement.pdf")


def test_base_no_macro_scenario_is_a_p50_delta_only(runs):
    """D89: the forecast without the macro adjustment is a stored overlay; the published P50 is the forecast P50,
    the scenario equals forecast_full.p50_base_no_macro, no intervals, labelled with its decision."""
    import pandas as pd
    a, _, _, _ = runs
    mp = _load(a, "scenarios.json")["base_no_macro"]
    by, s = mp["by_month"], mp["summary"]
    rows = [dict(zip(by["columns"], r)) for r in by["rows"]]
    assert len(rows) == 19 and s["months"] == 19
    assert not any(k in r for r in rows for k in ("p10", "p90"))
    fc = pd.read_parquet(ROOT / "outputs" / "forecast_full.parquet").groupby("Date")[["p50", "p50_base_no_macro"]].sum()
    for r in rows:
        assert math.isclose(r["p50"], fc.p50[r["Date"]], rel_tol=1e-6)
        assert math.isclose(r["p50_base_no_macro"], fc.p50_base_no_macro[r["Date"]], rel_tol=1e-6)
        assert math.isclose(r["p50_base_no_macro"] - r["p50"], r["delta"], rel_tol=1e-6, abs_tol=0.5)
    assert math.isclose(sum(r["delta"] for r in rows), s["delta_units"], abs_tol=1.0)
    assert max(rows, key=lambda r: abs(r["delta"]))["Date"] == s["peak_month"]
    for phrase in ("macro_indicators.csv", "D87", "D89", "2.1% high"):
        assert phrase in mp["note"]
    assert mp["decision"] == "D89"


def test_data_health_by_file_matches_report(runs):
    """One row per input file; its counts add up to the report's issue rows, and the size rows are left out."""
    a, _, _, _ = runs
    report = json.loads((ROOT / "outputs" / "data_quality_report.json").read_text())["issues"]
    dh = _load(a, "data_health.json")
    totals = dh["total_rules"]
    assert set(totals) == {"T00", "T17", "T18"}
    real = [i for i in report if i["rule"] not in totals]
    cols = dh["by_file"]["columns"]
    by = {r[0]: dict(zip(cols, r)) for r in dh["by_file"]["rows"]}
    assert set(by) == {i["file"] for i in report}
    for f, row in by.items():
        mine = [i for i in real if i["file"] == f]
        assert row["checks_run"] == len(mine)
        assert row["issues_found"] == sum(1 for i in mine if i["rows_affected"] > 0)
        assert row["rows_affected"] == sum(i["rows_affected"] for i in mine)
        assert set(row["issue_types"]) == {i["issue_type"] for i in mine if i["rows_affected"] > 0}
    assert sum(r["rows_affected"] for r in by.values()) == sum(i["rows_affected"] for i in real)
    ic = dh["issues"]["columns"]
    flagged = {(r[ic.index("rule")], r[ic.index("issue_type")]) for r in dh["issues"]["rows"] if r[ic.index("is_total")]}
    assert {k for k, _ in flagged} == set(totals)
    import pandas as pd
    audit = pd.read_parquet(ROOT / "outputs" / "audit_log.parquet", columns=["file"]).file.value_counts()
    assert {f: r["audit_rows_changed"] for f, r in by.items()} == {f: int(audit.get(f, 0)) for f in by}


def test_anomaly_top_has_error_or_event_reason_action(runs):
    a, _, _, _ = runs
    d = _load(a, "anomaly_top.json")
    for key in ("top", "top30"):
        cols = d[key]["columns"]
        assert {"classification", "reason", "action", "register_id"} <= set(cols)
        for r in d[key]["rows"]:
            row = dict(zip(cols, r))
            assert row["classification"] in {"error", "real event", "real event, no visible demand effect", "error (master data)", "recoverable, region not applied"}
            assert isinstance(row["reason"], str) and row["reason"].strip()
            assert isinstance(row["action"], str) and row["action"].strip()
    top = d["top30"]
    imp = [r[top["columns"].index("impact_units")] for r in top["rows"]]
    assert len(imp) == 30 and imp == sorted(imp, reverse=True)
    assert d["top30_basis"]["impact_field"] == "impact_units"
    # the 30 share their scoring with the ranked list: its data-error rows are the first ten
    rk = d["top"]["columns"]
    ranked = [(r[rk.index("id")], r[rk.index("impact_units")]) for r in d["top"]["rows"] if r[rk.index("kind")] == "data_error"]
    assert [(r[top["columns"].index("id")], r[top["columns"].index("impact_units")]) for r in top["rows"][: len(ranked)]] == ranked
    # register text is carried unchanged
    import pandas as pd
    reg = pd.read_parquet(ROOT / "outputs" / "anomaly_register.parquet").set_index("anomaly_id")
    for r in d["top30"]["rows"]:
        row = dict(zip(top["columns"], r))
        assert reg.loc[row["register_id"], "reason"] == row["reason"] and reg.loc[row["register_id"], "action"] == row["action"]
