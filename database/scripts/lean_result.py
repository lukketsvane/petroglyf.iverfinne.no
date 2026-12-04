"""Collect short-spec builds into the result file that scripts/assemble_new_evidence.py reads.

Usage: python scripts/lean_result.py <out json> <source folder>...
Each folder holds build/ from `trace_source.py build` with a schema_version 2 spec (decisions.json) and note.txt (the tracer's one-line note).
"""
import json
import sys
from pathlib import Path

items = []
for folder in (Path(p) for p in sys.argv[2:]):
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    decisions = json.loads((folder / "build/decisions.json").read_text(encoding="utf8"))
    note = (folder / "note.txt").read_text(encoding="utf8").strip() if (folder / "note.txt").exists() else ""
    eligible = sum(d["decision"] == "eligible" for d in decisions.values())
    reviewed = folder / "review.json"
    sheet = json.loads(reviewed.read_text(encoding="utf8")) if reviewed.exists() else None
    method = sheet and sheet.get("method")
    reviewed_sheets = bool(sheet and sheet["tiles"] > 0)
    rule = method if not reviewed_sheets else None
    items.append({
        "key": scene["source_sha256"][:12], "source_id": scene["source_id"], "review_mode": "sheet" if reviewed_sheets else "rule" if rule else "tracer", "reviewer": sheet and sheet["model"], "rule": rule, "review_method": method, "verify": None,
        "trace": {"build_ok": True, "build_dir": str(folder / "build").replace("\\", "/"), "components": len(json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))["components"]),
                  "method_note": "Every figure-like ink component is its own path unless the tracer joined or excluded it; round marks are separate paths; components at the image edge and tiny components are left out."},
        "review": {"sheets_viewed": sheet["tiles"] if sheet else 0, "suspect_annotation": [],
                   "decisions": [{"path_id": p, **d} for p, d in sorted(decisions.items())],
                   "eligibility_reason": f"A path is eligible only where an automatic rule accepted it as one complete figure or sign: {rule}. No person or contact sheet looked at it. Everything else is withheld." if rule else f"A path is eligible only where a one-pass contact-sheet review kept it as one complete figure, sign or cup mark. Everything else is withheld. {method or ''}".strip() if reviewed_sheets else "A path is eligible only where the tracer asserted one complete figure drawn on its own: not touching another figure, not cut by the plate edge, not a round mark, fragment or annotation. Everything else is withheld.",
                   "scope": f"{scene['site']} ({scene['source_id']}), {len(decisions)} traced paths, {eligible} " + ("kept eligible by an automatic rule on AWS model answers." if rule else "kept eligible in one contact-sheet review." if reviewed_sheets else "asserted eligible in one tracing pass."),
                   "unresolved": note or (f"Eligibility rests on an automatic rule: {rule}." if rule else "Eligibility rests on one pass without a second reviewer.")},
    })
Path(sys.argv[1]).write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
print(json.dumps({"sources": len(items), "paths": sum(len(i["review"]["decisions"]) for i in items), "eligible": sum(d["decision"] == "eligible" for i in items for d in i["review"]["decisions"])}))
