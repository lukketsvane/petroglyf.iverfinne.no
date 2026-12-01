"""Evidence records for traced sources: trace and review results (an optional verify result may demote), plus the integration record.

Usage: python assemble_new_evidence.py <workflow result json> <worktree root> <shared root> [--write] [--only id,id] [--resolved file]
Each result item names its source folder through trace.build_dir; <folder>/integration.json comes from integrate_traced_source.py.
Fail-closed: a source that misses any gate gets no record.
--resolved {source_id: {path_id: finding}}: annotation suspects the integration owner inspected and keeps as withheld observations.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[2])
from research.ingest import candidate_paths  # noqa: E402

result, worktree, shared = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
write = "--write" in sys.argv
resolved = json.loads(Path(sys.argv[sys.argv.index("--resolved") + 1]).read_text(encoding="utf8")) if "--resolved" in sys.argv else {}
only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
items = json.loads(result.read_text(encoding="utf8"))
items = items.get("result", items) if isinstance(items, dict) else items
report = []
for v in items:
    sid = v["source_id"]
    if only is not None and sid not in only:
        continue
    trace, review, verify = v["trace"], v["review"], v.get("verify") or {}
    verified = bool(v.get("verify"))
    entry = {"source": sid, "problems": []}
    report.append(entry)
    problems = entry["problems"]
    if not trace or not trace.get("build_ok") or not review:
        entry["record"] = "none: the fleet did not finish this source"
        continue
    folder = Path(trace["build_dir"]).parent
    integration = json.loads((folder / "integration.json").read_text(encoding="utf8"))
    scene = json.loads((shared / integration["local_manifest"]).read_text(encoding="utf8"))
    stored = shared / "data/figma-review/submissions" / integration["source_sha256"] / integration["submission_id"] / "candidate.svg"
    data = stored.read_bytes()
    _, paths = candidate_paths(data)
    roundtrip = json.loads((shared / integration["roundtrip_file"]).read_text(encoding="utf8"))
    decisions = {d["path_id"]: d for d in review["decisions"]}
    demoted = {d["path_id"]: d["reason"] for d in verify.get("demote", [])}
    suspects = {d["path_id"]: d["what"] for d in review.get("suspect_annotation", []) + verify.get("annotation_suspects", [])}
    if hashlib.sha256(data).hexdigest() != integration["candidate_svg_sha256"] or integration["source_id"] != sid:
        problems.append("stored submission and integration record disagree")
    if set(decisions) != set(paths) or len(review["decisions"]) != len(paths):
        problems.append(f"decisions cover {len(set(decisions) & set(paths))} of {len(paths)} paths ({len(set(decisions) - set(paths))} unknown ids)")
    if set(demoted) - set(decisions) or set(suspects) - set(decisions):
        problems.append("the verifier or reviewer named unknown paths")
    if not (roundtrip.get("verified") is True and roundtrip.get("roundtrip_differing_pixels") == 0 and roundtrip.get("export_sha256") == integration["candidate_svg_sha256"]):
        problems.append("round trip against the traced masks is not verified")
    if [e["path_id"] for e in scene["elements"]] != sorted(paths, key=[e["path_id"] for e in scene["elements"]].index) or len(scene["elements"]) != len(paths):
        problems.append("local manifest and submission list different paths")
    eligible = sorted(p for p, d in decisions.items() if d["decision"] == "eligible" and p not in demoted and p not in suspects)
    withheld = sorted(set(paths) - set(eligible))
    findings = resolved.get(sid, {})
    open_suspects = sorted(set(suspects) - set(findings))
    if set(findings) - set(suspects):
        problems.append("owner findings name paths that are not flagged")
    entry.update({"paths": len(paths), "reviewer_eligible": sum(d["decision"] == "eligible" for d in decisions.values()), "demoted": len(demoted),
                  "annotation_suspects": suspects, "eligible": len(eligible), "withheld": len(withheld), "sheets_viewed": [review.get("sheets_viewed"), verify.get("sheets_viewed")]})
    if problems or open_suspects or not eligible:
        entry["record"] = "none: " + ("; ".join(problems) or ("annotation suspects need a corrected candidate: " + ", ".join(open_suspects) if open_suspects else "no eligible group"))
        continue
    reasons = {p: (decisions[p]["reason"] if p in eligible else ("verifier: " + demoted[p] if p in demoted else decisions[p]["reason"])) for p in sorted(paths)}
    for p, finding in findings.items():
        reasons[p] = f"withheld; fleet flagged: {suspects[p]}; integration owner: {finding}"
    verify_json = scene["verify"]
    record = {
        "source_id": sid, "source_sha256": integration["source_sha256"], "source_url": scene["source_url"],
        "figma_board": integration["figma_board"], "figma_candidate": integration["figma_candidate"], "figma_export_sha256": integration["candidate_svg_sha256"],
        "submission_id": integration["submission_id"], "eligible_ids": eligible, "excluded_from_count": withheld,
        "minimum_element_iou": 1.0, "source_mask_iou": 1.0,
        "roundtrip_differing_pixels": 0,
        "roundtrip_evidence": (f"{integration['roundtrip_file']}: \"roundtrip_differing_pixels\": 0, \"verified\": true for {len(paths)} paths, stored submission against the traced "
                               f"component masks; every path reproduces its mask pixel for pixel (\"path_mask_differing_pixels\": {verify_json['path_mask_differing_pixels']}). "
                               f"The configured SVG export of Figma frame {integration['figma_candidate']} equalled this submission by SHA-256 when the board was built."),
        "review_status": "candidate_not_approved", "local_manifest": integration["local_manifest"],
        "eligibility_reason": review["eligibility_reason"],
        "unresolved": review["unresolved"] + ("".join(f" {p}: {f}" for p, f in sorted(findings.items())) if findings else ""),
        "traced_by": "scripts/batch_trace.py without a model: geometry by scripts/trace_source.py as exact outlines of the ink components, 2026-12-01" if v.get("review_mode") == "sheet" else "database tracing fleet: tracing spec by one agent (Claude Sonnet), geometry by scripts/trace_source.py as exact outlines of the selected ink components, 2026-12-01",
        "tracing_note": trace["method_note"],
        "tracing": {"mask": scene["mask"], "inventory_sha256": scene["inventory_sha256"], "ink_components": trace["components"], "groups": verify_json["paths"],
                    "excluded_components": verify_json["excluded_components"], "unassigned_components": verify_json["unassigned_components"]},
        "reviewed_by": (f"{v['reviewer']} (Amazon Bedrock): {v['rule']}; no contact sheets; geometry and Figma export verified by script" if v.get("rule") else f"{v['reviewer']}: contact sheets, one pass, rule-eligible components only; geometry and Figma export verified by script" if v.get("review_mode") == "sheet" else "eligibility asserted by the tracing agent in one pass, no second reviewer; geometry and Figma export verified by script" if v.get("review_mode") == "tracer" else
                        ("one reviewer and one independent verifier per source" if verified else "one reviewer per source, independent of the tracer") + " (Claude Sonnet), source images inspected through review sheets"),
        "decisions": reasons,
    }
    document = {"schema_version": 1, "goal": 10000, "unit": "source-identified primary motif-like candidate group", "scope": review["scope"], "records": [record]}
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", sid).strip("-") + ".json"
    entry["record"] = "docs/milestone-candidates/" + name
    if write:
        target = worktree / "docs/milestone-candidates" / name
        if target.exists():
            raise SystemExit("Evidence record already exists: " + str(target))
        target.write_bytes((json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf8"))
print(json.dumps(report, indent=1, ensure_ascii=False))
print(json.dumps({"sources": len(report), "records": sum(not r["record"].startswith("none") for r in report), "eligible": sum(r.get("eligible", 0) for r in report if not r["record"].startswith("none")),
                  "withheld": sum(r.get("withheld", 0) for r in report if not r["record"].startswith("none")), "written": write}))
