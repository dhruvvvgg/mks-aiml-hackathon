"""Fresh-clone reproducibility check (make verify).

Clones the current commit into a temporary folder, deletes every generated file, runs
`make all` there and compares the key outputs with this working copy byte for byte (and, if
bytes differ, row by row so the difference can be located). Writes outputs/verify_report.json.
The working copy must be committed: the clone sees HEAD, not uncommitted edits.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

from .paths import OUT, ROOT

FILES = ["submission.csv", "outputs/forecast_full.parquet", "outputs/backtest_predictions.parquet",
         "outputs/forecast_hierarchy.parquet", "data/clean/sales_clean.parquet", "data/clean/demand_panel.parquet",
         "outputs/anomaly_register.parquet", "data/clean/sales_unresolved.parquet"]


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def _content_equal(a: Path, b: Path) -> bool:
    if a.suffix == ".csv":
        return pd.read_csv(a).equals(pd.read_csv(b))
    x, y = pd.read_parquet(a), pd.read_parquet(b)
    return x.shape == y.shape and x.equals(y)


def main(keep: bool = False) -> dict:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "tests", "Makefile", "requirements.txt"],
                           cwd=ROOT, capture_output=True, text=True).stdout.strip()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="celeris_verify_"))
    clone = tmp / "repo"
    subprocess.run(["git", "clone", "-q", str(ROOT), str(clone)], check=True)
    for pattern in ["outputs/*.parquet", "outputs/*.json", "outputs/*.csv", "data/clean/*.parquet",
                    "submission.csv", "docs/generated/*"]:
        for f in clone.glob(pattern):
            f.unlink()
    shutil.rmtree(clone / "outputs" / "cache", ignore_errors=True)
    run = subprocess.run(["make", "all"], cwd=clone, capture_output=True, text=True)
    report = {"commit": head, "uncommitted_code_changes": bool(dirty), "make_all_returncode": run.returncode,
              "make_all_tail": run.stdout[-1500:] + run.stderr[-1500:], "files": {}}
    ok = run.returncode == 0
    for rel in FILES:
        a, b = ROOT / rel, clone / rel
        if not b.exists():
            report["files"][rel] = {"status": "missing in clone"}
            ok = False
            continue
        same_bytes = _md5(a) == _md5(b)
        same_content = same_bytes or _content_equal(a, b)
        report["files"][rel] = {"bytes_identical": same_bytes, "content_identical": same_content,
                                "md5_repo": _md5(a), "md5_clone": _md5(b)}
        ok &= same_bytes
    report["passed"] = bool(ok)
    with open(OUT / "verify_report.json", "w") as fh:
        json.dump(report, fh, indent=2)
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return report


if __name__ == "__main__":
    r = main(keep="--keep" in sys.argv)
    print(json.dumps({k: v for k, v in r.items() if k != "make_all_tail"}, indent=2))
    sys.exit(0 if r["passed"] else 1)
