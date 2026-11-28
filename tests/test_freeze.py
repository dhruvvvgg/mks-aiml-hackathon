"""Backend freeze (tag backend-freeze-v3, proposed): submission.csv and every file in outputs/ and outputs/dashboard/
must match the md5 recorded in docs/FREEZE.md. Any backend change needs a new decision entry, a new
FREEZE.md and a new tag."""
import hashlib
import re

import pytest

from celeris.paths import ROOT

FREEZE = ROOT / "docs" / "FREEZE.md"
ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{32})` \|$")


def _manifest():
    rows = [ROW.match(line.strip()) for line in FREEZE.read_text().splitlines()]
    return {m.group(1): m.group(2) for m in rows if m}


def test_manifest_lists_every_frozen_file():
    m = _manifest()
    want = {"submission.csv"} | {f"outputs/{p.name}" for p in (ROOT / "outputs").iterdir() if p.is_file() and p.name != ".gitkeep"} \
        | {f"outputs/dashboard/{p.name}" for p in (ROOT / "outputs" / "dashboard").iterdir() if p.is_file()}
    assert want <= set(m), sorted(want - set(m))   # every file present is frozen; files a fresh clone does not rebuild are skipped below


@pytest.mark.parametrize("rel", sorted(_manifest()))
def test_frozen_file_unchanged(rel):
    if not (ROOT / rel).exists():
        pytest.skip(f"{rel} not present (a fresh clone does not rebuild it)")
    assert hashlib.md5((ROOT / rel).read_bytes()).hexdigest() == _manifest()[rel], f"{rel} changed after the freeze"
