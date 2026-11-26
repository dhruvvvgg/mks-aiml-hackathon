"""Reading frozen files (md5 checked), rounding and deterministic JSON."""
import contextlib
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

_ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{32})` \|$")


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def freeze_manifest(root: Path = C.ROOT) -> dict:
    rows = [_ROW.match(l.strip()) for l in (root / "docs" / "FREEZE.md").read_text().splitlines()]
    return {m.group(1): m.group(2) for m in rows if m}


# ------------------------------------------------------------------------------------------------ rounding
def num(v):
    """One number -> JSON-safe python number. None for NaN/NA. Whole numbers become int."""
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    f = float(v)
    if math.isnan(f) or math.isinf(f):
        return None
    r = round(f, C.RATIO_DECIMALS if abs(f) < C.RATIO_LIMIT else C.UNIT_DECIMALS)
    if r == 0:
        return 0
    return int(r) if r == int(r) and abs(r) < 1e15 else r


def numlist(a) -> list:
    """Vector of numbers (np array or Series) -> list with the same rule as num(), fast."""
    a = np.asarray(a, dtype="float64")
    out = np.where(np.abs(a) < C.RATIO_LIMIT, np.round(a, C.RATIO_DECIMALS), np.round(a, C.UNIT_DECIMALS))
    res = []
    for v in out.tolist():
        if v != v or v in (math.inf, -math.inf):
            res.append(None)
        elif v == int(v):
            res.append(int(v))
        else:
            res.append(v)
    return res


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return [clean(v) for v in o.tolist()]
    if isinstance(o, pd.DataFrame):
        return table(o)
    if isinstance(o, (str,)):
        return o
    if o is None or o is pd.NA:
        return None
    if isinstance(o, (bool, np.bool_, int, float, np.integer, np.floating)):
        return num(o)
    return str(o)


def table(df: pd.DataFrame, cols=None) -> dict:
    """{"columns": [...], "rows": [[...], ...]} rows keep the file order."""
    if cols is not None:
        df = df[list(cols)]
    cols = [str(c) for c in df.columns]
    rows = [[clean(v) for v in r] for r in df.astype(object).where(df.notna(), None).itertuples(index=False, name=None)]
    return {"columns": cols, "rows": rows}


def dumps(obj) -> bytes:
    return json.dumps(clean(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


# ------------------------------------------------------------------------------------------------ reading
class Reader:
    """Every read goes through here: only files in FREEZE.md, data/clean/ or outputs/review/ are allowed, frozen
    files are md5-verified against docs/FREEZE.md, and each read is recorded for the manifest."""

    def __init__(self, root: Path = C.ROOT):
        self.root = Path(root)
        self.freeze = freeze_manifest(self.root)
        self._cache: dict = {}
        self._md5: dict = {}
        self._active: list[set] = []

    def check(self, rel: str) -> str:
        p = self.root / rel
        if rel in self.freeze:
            origin = "docs/FREEZE.md"
        elif rel.startswith(C.CLEAN_PREFIX) and rel.endswith(".parquet"):
            origin = "file (data/clean, frozen by the pipeline, not md5-listed in FREEZE.md)"
        elif rel.startswith(C.REVIEW_PREFIX):
            origin = "file (outputs/review, not listed in FREEZE.md)"
        else:
            raise PermissionError(f"{rel} is not a frozen file the export may read")
        if not p.exists():
            raise FileNotFoundError(rel)
        if rel not in self._md5:
            m = md5_file(p)
            if rel in self.freeze and m != self.freeze[rel]:
                raise RuntimeError(f"{rel} changed after the freeze (md5 {m} != {self.freeze[rel]})")
            self._md5[rel] = (m, origin)
        for s in self._active:
            s.add(rel)
        return rel

    def source(self, rel: str) -> dict:
        m, origin = self._md5[rel]
        return {"md5": m, "md5_origin": origin, "path": rel}

    @contextlib.contextmanager
    def track(self):
        used: set = set()
        self._active.append(used)
        try:
            yield used
        finally:
            self._active.pop()

    def parquet(self, rel: str, columns=None) -> pd.DataFrame:
        self.check(rel)
        key = (rel, tuple(columns) if columns else None)
        if key not in self._cache:
            self._cache[key] = pd.read_parquet(self.root / rel, columns=list(columns) if columns else None)
        return self._cache[key].copy()

    def json(self, rel: str):
        self.check(rel)
        key = (rel, "json")
        if key not in self._cache:
            self._cache[key] = json.loads((self.root / rel).read_text())
        return json.loads(json.dumps(self._cache[key]))  # private copy

    def bytes(self, rel: str) -> bytes:
        self.check(rel)
        return (self.root / rel).read_bytes()

    def sources(self, used) -> list:
        return [self.source(r) for r in sorted(used)]


def months(first: str, last: str) -> list:
    return [d.strftime("%Y-%m") for d in pd.period_range(first, last, freq="M")]
