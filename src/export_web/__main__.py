import argparse
from pathlib import Path

from .config import DEFAULT_OUT
from .export import run


def main():
    ap = argparse.ArgumentParser(prog="export_web", description="Export the frozen backend outputs for the dashboard.")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory (default web/public/data)")
    ap.add_argument("--sizes", type=Path, help="also write the size table (markdown) here")
    ap.add_argument("--schema", type=Path, help="also write the JSON schema summary (markdown) here")
    a = ap.parse_args()
    manifest = run(a.out)
    print(f"wrote {len(manifest['files'])} files to {a.out}")
    if a.sizes or a.schema:
        from .describe import write_schema, write_sizes
        if a.sizes:
            write_sizes(a.out, manifest, a.sizes)
        if a.schema:
            write_schema(a.out, manifest, a.schema)


if __name__ == "__main__":
    main()
