"""Re-apply the eligibility rule to traced plates without rebuilding geometry, and rank them.

Usage: python rescore_batch.py <batch dir> <ranked json> [workers]
Writes one entry per plate, sorted by eligible_v2. spec.json "eligible" is updated only in folders with neither
uploads.json nor review.json; build/ outputs are left as they are. Needs numpy, scipy and Pillow.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_trace as at  # noqa: E402


def rescore(folder):
    row = json.loads((folder / "row.json").read_text(encoding="utf8"))
    entry = {"source_id": row["source_id"], "folder": str(folder), "paths": row.get("paths", 0),
             "eligible_v1": row.get("eligible", 0), "eligible_v2": 0, "flag": None}
    if "error" in row:
        return {**entry, "flag": "trace_error"}
    try:
        info = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))
        image = at.ts.source_record(info["source_id"], at.ts.shared_root())[1]
        labels, components, inventory = at.ts.ink_components(image, info["mask"])
        if inventory != info["inventory_sha256"]:
            return {**entry, "flag": "inventory_changed"}
        at.ts.classify(components, *image.size)
        left_out = at.text_like(components, *image.size) | at.structural_annotations(components, labels, *image.size)
        chosen = at.eligible_by_rule(components, labels, left_out)
        if not chosen and at.thin_line_plate(components, labels, set(at.isolated_figures(components, labels, left_out))):
            entry["flag"] = "thin_lines"
        spec = folder / "spec.json"
        if not (folder / "uploads.json").exists() and not (folder / "review.json").exists():
            delta = json.loads(spec.read_text(encoding="utf8"))
            spec.write_text(json.dumps({**delta, "eligible": chosen}) + "\n", encoding="utf8")
        return {**entry, "eligible_v2": len(chosen)}
    except (Exception, SystemExit) as error:
        return {**entry, "flag": "error: " + str(error)[:160]}


def main():
    batch, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    folders = sorted(p.parent for p in batch.glob("*/row.json"))
    with ProcessPoolExecutor(workers) as executor:
        entries = list(executor.map(rescore, folders))
    entries.sort(key=lambda e: (-e["eligible_v2"], e["source_id"]))
    out.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    flags = {}
    for e in entries:
        if e["flag"]:
            flags[e["flag"]] = flags.get(e["flag"], 0) + 1
    print(json.dumps({"plates": len(entries), "eligible_v1": sum(e["eligible_v1"] for e in entries),
                      "eligible_v2": sum(e["eligible_v2"] for e in entries), "flags": flags,
                      "with_eligible": sum(e["eligible_v2"] > 0 for e in entries),
                      "top": [[e["source_id"], e["eligible_v2"], e["eligible_v1"]] for e in entries[:10]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
