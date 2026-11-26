from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"

for _p in (CLEAN, OUT):
    _p.mkdir(parents=True, exist_ok=True)
