"""Row-level audit log and issue counter for the data-quality report."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

AUDIT_COLUMNS = ["file", "raw_row_id", "record_id", "column", "old_value", "new_value", "rule", "reason"]


def _s(v):
    if v is None:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    return str(v)


@dataclass
class Audit:
    """Collects row-level changes and per-issue counts.

    `log` writes one audit row per changed cell. `issue` records an entry for
    `outputs/data_quality_report.json` (issue type, file, rows affected,
    before and after values or counts).
    """
    frames: list = field(default_factory=list)
    issues: list = field(default_factory=list)

    def log(self, file: str, rows: pd.DataFrame, column: str, old, new, rule: str, reason: str):
        if len(rows) == 0:
            return
        n = len(rows)
        old = pd.Series(old, index=rows.index) if np.ndim(old) else pd.Series([old] * n, index=rows.index)
        new = pd.Series(new, index=rows.index) if np.ndim(new) else pd.Series([new] * n, index=rows.index)
        f = pd.DataFrame({
            "file": file,
            "raw_row_id": rows["raw_row_id"].astype("int64").values if "raw_row_id" in rows else -1,
            "record_id": rows["Record_ID"].values if "Record_ID" in rows else None,
            "column": column,
            "old_value": [_s(v) for v in old.values],
            "new_value": [_s(v) for v in new.values],
            "rule": rule,
            "reason": reason,
        })
        self.frames.append(f)

    def issue(self, file: str, issue_type: str, rule: str, rows_affected: int, action: str,
              before=None, after=None, detail: str = ""):
        self.issues.append({
            "file": file, "issue_type": issue_type, "rule": rule,
            "rows_affected": int(rows_affected), "action": action,
            "before": before, "after": after, "detail": detail,
        })

    def table(self) -> pd.DataFrame:
        if not self.frames:
            return pd.DataFrame(columns=AUDIT_COLUMNS)
        t = pd.concat(self.frames, ignore_index=True)
        for c in ["old_value", "new_value", "record_id"]:
            t[c] = t[c].astype("string")
        return t[AUDIT_COLUMNS]

    def write(self, audit_path, report_path, extra: dict | None = None):
        self.table().to_parquet(audit_path, index=False)
        payload = {"issues": self.issues}
        if extra:
            payload.update(extra)
        with open(report_path, "w") as fh:
            json.dump(payload, fh, indent=2, default=_json_default)


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (pd.Timestamp, pd.Period)):
        return str(o)
    raise TypeError(type(o))
