"""Reorder the published vector library so discernible figures come first.

Reads website/atlas/best-figures.json (morphological order) and rewrites
website/public/vector-data so those records lead the index and share the
first chunks; everything else keeps its existing order. Figures listed in
website/atlas/excluded-figures.json are dropped. Safe to re-run.
"""

import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "website" / "public" / "vector-data"
BEST = ROOT / "website" / "atlas" / "best-figures.json"
EXCLUDED = ROOT / "website" / "atlas" / "excluded-figures.json"
LIMIT = 500_000


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def main():
    index = json.loads((DATA / "index.json").read_bytes())
    geometry = {}
    for chunk in index["chunks"]:
        geometry.update(json.loads(gzip.decompress((DATA / chunk["file"]).read_bytes())))
    records = {r[0]: r for r in index["records"]}
    if len(records) != index["total"] or set(records) != set(geometry):
        raise ValueError("Index and chunks disagree")
    excluded = set(json.loads(EXCLUDED.read_bytes()))
    index["records"] = [r for r in index["records"] if r[0] not in excluded]
    records = {r[0]: r for r in index["records"]}
    best = [i for i in dict.fromkeys(json.loads(BEST.read_bytes())["order"]) if i in records]
    lead = set(best)
    ordered = [records[i] for i in best] + [r for r in index["records"] if r[0] not in lead]

    chunks, out, pending, size = [], [], {}, 0

    def flush():
        name = f"paths-{len(chunks):03d}.json.gz"
        chunks.append((name, gzip.compress(json_bytes(pending), compresslevel=6, mtime=0), len(pending)))
        pending.clear()

    for identity, label, group, _ in ordered:
        path = geometry[identity][1]
        if pending and size + len(path) > LIMIT:
            flush()
            size = 0
        pending[identity] = geometry[identity]
        out.append([identity, label, group, len(chunks)])
        size += len(path)
    if pending:
        flush()

    for old in DATA.glob("paths-*.json.gz"):
        old.unlink()
    for name, blob, _ in chunks:
        (DATA / name).write_bytes(blob)
    index["chunks"] = [{"file": name, "count": count} for name, _, count in chunks]
    index["records"] = out
    index["total"] = len(out)
    counts = {}
    for record in out:
        counts[record[2]] = counts.get(record[2], 0) + 1
    for group in index["groups"]:
        group["count"] = counts.get(group["key"], 0)
    (DATA / "index.json").write_bytes(json_bytes(index))
    print(json.dumps({"total": len(out), "leading": len(best), "chunks": len(chunks)}))


if __name__ == "__main__":
    main()
