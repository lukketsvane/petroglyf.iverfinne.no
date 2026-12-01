"""Fill the review-board template (figma_board_template.js) for traced sources; paste the output into the Figma plugin runner.

Usage: python figma_board_code.py <out js> <source folder>...
Each source folder holds build/scene.json (scripts/trace_source.py build) and uploads.json (figma_upload.py).
"""
import hashlib
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
configs = []
for folder in (Path(p) for p in sys.argv[2:]):
    uploads = json.loads((folder / "uploads.json").read_text(encoding="utf8"))
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    svg = (folder / "build/candidate.svg").read_bytes()
    verify = scene["verify"]
    if hashlib.sha256(svg).hexdigest() != verify["candidate_svg_sha256"] or uploads["candidate_bytes"] != len(svg):
        raise SystemExit("candidate.svg does not match scene.json or the upload: " + scene["source_id"])
    configs.append({
        "sourceId": scene["source_id"], "title": scene["site"], "identity": scene["source_id"],
        "url": scene["source_url"], "sha": scene["source_sha256"], "width": scene["frame"][0], "height": scene["frame"][1], "paths": verify["paths"],
        "note": (f"{verify['paths']} paths, each the exact outline of the ink components that the tracing spec assigns to one figure; "
                 f"{verify['excluded_components']} components excluded as printed annotation; {verify['unassigned_components']} left unassigned. "
                 "Connected regions are not authenticated motifs."),
        "contributor": "Contributor: Petroglyf database fleet (spec by Claude Sonnet, scripts/trace_source.py) · Status: candidate, not approved · Preserve native coordinates.",
        "candidateUpload": uploads["candidate_node"], "originalUpload": uploads["original_node"], "expectedSha": verify["candidate_svg_sha256"], "expectedBytes": len(svg),
    })
template = Path(__file__).with_name("figma_board_template.js").read_text(encoding="utf8")
out.write_text(template.replace("__CFGS__", json.dumps(configs, ensure_ascii=False)), encoding="utf8")
print(json.dumps({"sources": [c["sourceId"] for c in configs], "js_bytes": out.stat().st_size}))
