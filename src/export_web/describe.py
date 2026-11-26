"""Size table and JSON schema summary for the front-end builders."""
import gzip
import json
from pathlib import Path


def write_sizes(out: Path, manifest: dict, dest: Path):
    lines = ["# Export sizes", "", "| file | bytes | gzipped bytes | rows |", "|---|---:|---:|---:|"]
    tb = tg = 0
    for e in manifest["files"]:
        b = (out / e["path"]).read_bytes()
        g = len(gzip.compress(b, mtime=0))
        tb += len(b); tg += g
        lines.append(f"| `{e['path']}` | {len(b):,} | {g:,} | {e['rows']:,} |")
    mb = (out / "manifest.json").read_bytes()
    lines += [f"| `manifest.json` | {len(mb):,} | {len(gzip.compress(mb, mtime=0)):,} | {len(manifest['files']):,} |",
              f"| **total** | {tb + len(mb):,} | {tg + len(gzip.compress(mb, mtime=0)):,} | |", ""]
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_text("\n".join(lines))


def _shape(o, depth=0, maxdepth=4) -> str:
    if isinstance(o, dict):
        if set(o) == {"columns", "rows"}:
            return f"TABLE rows={len(o['rows'])} columns={o['columns']}"
        if depth >= maxdepth:
            return "{...}"
        if len(o) > 14:
            k = sorted(o)[0]
            return f"{{<{len(o)} keys, e.g. {k!r}>: {_shape(o[k], depth + 1, maxdepth)}}}"
        return "{" + ", ".join(f"{k}: {_shape(v, depth + 1, maxdepth)}" for k, v in sorted(o.items())) + "}"
    if isinstance(o, list):
        if not o:
            return "[]"
        if all(not isinstance(x, (list, dict)) for x in o[:50]):
            ex = o[0] if not isinstance(o[0], str) or len(o[0]) < 40 else o[0][:40] + "..."
            return f"[{len(o)} x {type(o[0]).__name__ if o[0] is not None else 'null'}, e.g. {json.dumps(ex)}]"
        return f"[{len(o)} x {_shape(o[0], depth + 1, maxdepth)}]"
    return type(o).__name__ if o is not None else "null"


def write_schema(out: Path, manifest: dict, dest: Path):
    lines = ["# Export schema summary", "",
             "Every JSON file is deterministic (sorted keys, numbers rounded: |x|<10 keep 4 decimals, others 1 decimal, whole numbers are ints, NaN is null).",
             "`TABLE` means `{columns:[...], rows:[[...]]}`; rows keep the order of the source file. Months are `YYYY-MM` strings; "
             "history is 2019-01..2026-10 (94 months), forecast 2026-11..2028-05 (19 months).", ""]
    for e in manifest["files"]:
        p = e["path"]
        lines.append(f"## `{p}`  ({e['rows']:,} rows, {e['bytes']:,} bytes)")
        lines.append("sources: " + ", ".join(f"`{s['path']}`" for s in e["sources"]))
        if p.endswith(".json"):
            o = json.loads((out / p).read_text())
            if p.startswith(("series/", "anomalies/")) and not (p.endswith(("BSS.json",))):
                continue
            if isinstance(o, dict):
                for k in sorted(o):
                    lines.append(f"- `{k}`: {_shape(o[k])}")
            else:
                lines.append(f"- {_shape(o)}")
        else:
            head = (out / p).read_text().split("\n", 1)[0]
            lines.append(f"- CSV columns: `{head}`")
        lines.append("")
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_text("\n".join(lines))
