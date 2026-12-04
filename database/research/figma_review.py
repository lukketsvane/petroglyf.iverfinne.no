import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

from .catalog import connect_readonly, verify_inputs, safe_path, sha256, ROOT, ARCHIVE, ATLAS, DATABASE
from .workbench import queue_rows


NS = "http://www.w3.org/2000/svg"
ID = re.compile(r"[A-Za-z0-9_-]+")
PATH = re.compile(r"[MmZzLlHhVvCcSsQqTtAa0-9eE.,+\-\s]+")
FILL = re.compile(r"#[0-9a-fA-F]{3,8}|black|white|none")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def svg_bytes(viewbox, elements, positioned=True):
    box = " ".join(str(x) for x in viewbox)
    parts = [f'<svg xmlns="{NS}" width="{viewbox[2]}" height="{viewbox[3]}" viewBox="{box}" fill="none">']
    for e in elements:
        transform = ' transform=' + quoteattr("matrix(" + " ".join(str(x) for x in e["matrix"]) + ")") if positioned else ""
        parts.append(f'<path id={quoteattr(e["id"])} d={quoteattr(e["path"])} fill="#18181b" fill-rule={quoteattr(e["fill_rule"])}{transform}/>')
    parts.append("</svg>\n")
    return "\n".join(parts).encode("utf8")


def frame_record(db, frame_id):
    r = db.execute("""
        SELECT sf.frame_id,sf.source_id,sf.width_px,sf.height_px,sf.dimensions_status,
            sf.coverage_status,s.sha256,s.source_url,s.raw_path,s.rights_holder,s.licence,sa.raw_status
        FROM source_frames sf JOIN sources s USING(source_id)
        JOIN source_audit sa USING(source_id) WHERE sf.frame_id=?
        """, (frame_id,)).fetchone()
    if not r:
        raise ValueError("Unknown source frame: " + frame_id)
    meta = dict(zip(("frame_id","source_id","width","height","dimensions_status","coverage",
                     "source_sha256","source_url","raw_path","rights_holder","licence","raw_status"), r))
    rows = db.execute("""
        SELECT e.element_id,e.geometry_d,e.fill_rule,e.a,e.b,e.c,e.d,e.e,e.f,
            e.atlas_decision,e.dual_trace_qa_status,f.view_box,f.svg_sha256,e.review_status,e.motif_class
        FROM element_geometry e LEFT JOIN figure_audit f USING(figure_id)
        WHERE e.frame_id=? AND e.kind='archive_trace' AND e.geometry_d IS NOT NULL ORDER BY e.element_id
        """, (frame_id,))
    elements = []
    for r in rows:
        if not ID.fullmatch(r[0]):
            raise ValueError("Unsafe element ID: " + r[0])
        e = dict(id=r[0], path=r[1], fill_rule=r[2], matrix=list(r[3:9]), decision=r[9],
                 qa=r[10], view_box=r[11], archive_sha256=r[12], review_status=r[13], motif_class=r[14])
        e["excluded"] = e["decision"] == "exclude" or e["review_status"] == "rejected" or e["motif_class"] == "non_motif_artifact"
        elements.append(e)
    if not elements and (meta["raw_status"] != "matched" or meta["dimensions_status"] != "reported_dimensions"
                         or db.execute("SELECT 1 FROM figures WHERE source_id=? LIMIT 1", (meta["source_id"],)).fetchone()):
        raise ValueError("Frame has no vector geometry: " + frame_id)
    return meta, elements


def export_frame(db, folder, frame_id):
    meta, elements = frame_record(db, frame_id)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "elements").mkdir()
    box = [0, 0, meta["width"], meta["height"]]
    original = svg_bytes(box, elements)
    candidate = svg_bytes(box, [e for e in elements if not e["excluded"]])
    (folder / "archive.svg").write_bytes(original)
    (folder / "candidate.svg").write_bytes(candidate)
    for e in elements:
        if e["view_box"]:
            (folder / "elements" / (e["id"] + ".svg")).write_bytes(
                svg_bytes([float(x) for x in e["view_box"].split()], [e], positioned=False))
    manifest = {"schema_version": 1, **meta, "view_box": box, "archive_svg_sha256": digest(original),
                "candidate_seed_sha256": digest(candidate),
                "elements": [{k: v for k, v in e.items() if k != "path"} for e in elements]}
    save_json(folder / "manifest.json", manifest)
    return manifest


def validate_candidate(svg, manifest):
    if re.search(br"<!\s*(DOCTYPE|ENTITY)", svg, re.I):
        raise ValueError("DTD and entities are not allowed")
    root = ET.fromstring(svg)
    if root.tag != "{" + NS + "}svg":
        raise ValueError("Expected an SVG document")
    box = [float(x) for x in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if x]
    if box != manifest["view_box"] or not all(math.isfinite(x) for x in box):
        raise ValueError("Candidate viewBox must match the original source frame")
    allowed = {"svg": {"width", "height", "viewBox", "fill", "id"},
               "g": {"id", "fill", "fill-rule", "clip-rule", "transform"},
               "path": {"id", "d", "fill", "fill-rule", "clip-rule", "transform"}}
    ids = set()
    known = {e["id"]: e for e in manifest["elements"]}
    for n in root.iter():
        tag = n.tag.removeprefix("{" + NS + "}")
        if tag not in allowed or set(n.attrib) - allowed[tag]:
            raise ValueError("Unsupported SVG element or attribute: " + tag)
        if n.get("fill") and not FILL.fullmatch(n.get("fill")):
            raise ValueError("Use solid fills only")
        if tag != "path":
            continue
        name = n.get("id", "")
        if not ID.fullmatch(name) or name in ids or (name not in known and not name.startswith("new-")):
            raise ValueError("Each path needs a unique archive ID or new-* ID: " + name)
        if known.get(name, {}).get("excluded"):
            raise ValueError("Excluded archival annotation must not enter a candidate: " + name)
        if not n.get("d") or not PATH.fullmatch(n.get("d")) or not n.get("d").lstrip().startswith(("M", "m")):
            raise ValueError("Expected a vector path: " + name)
        if n.get("fill-rule", "nonzero") not in ("nonzero", "evenodd"):
            raise ValueError("Invalid fill rule")
        ids.add(name)
    if not ids:
        raise ValueError("Candidate contains no paths")
    return {"paths": sorted(ids), "added": sorted(ids - known.keys()),
            "omitted": sorted(k for k, e in known.items() if not e["excluded"] and k not in ids)}


def submit(db, folder, svg_path, reviewer, reason, figma_url, output):
    if not reviewer.strip() or not reason.strip():
        raise ValueError("Reviewer and source-based reason are required")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    meta, elements = frame_record(db, manifest["frame_id"])
    box = [0, 0, meta["width"], meta["height"]]
    original = svg_bytes(box, elements)
    if (manifest["source_sha256"] != meta["source_sha256"] or manifest["view_box"] != box
            or manifest["archive_svg_sha256"] != digest(original)
            or (folder / "archive.svg").read_bytes() != original
            or manifest["elements"] != [{k: v for k, v in e.items() if k != "path"} for e in elements]):
        raise ValueError("Review pack is stale or its archival reference was modified")
    if meta["raw_status"] != "matched" or not meta["raw_path"] or sha256(safe_path(ARCHIVE, meta["raw_path"])) != meta["source_sha256"]:
        raise ValueError("Recover and verify the source before submitting a correction")
    svg = svg_path.read_bytes()
    changes = validate_candidate(svg, manifest)
    revision = {"schema_version": 1, "status": "candidate_pending_review", "frame_id": meta["frame_id"],
                "source_id": meta["source_id"], "source_sha256": meta["source_sha256"],
                "source_url": meta["source_url"], "view_box": box,
                "archive_svg_sha256": digest(original), "candidate_svg_sha256": digest(svg),
                "reviewer": reviewer, "reason": reason, "figma_url": figma_url, **changes}
    dest = output / meta["source_sha256"] / digest(json.dumps(revision, sort_keys=True).encode("utf8"))[:24]
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "candidate.svg").write_bytes(svg)
    save_json(dest / "revision.json", revision)
    return dest


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("pack")
    pack.add_argument("--source-id", action="append")
    pack.add_argument("--limit", type=int, default=12)
    pack.add_argument("--offset", type=int, default=0)
    pack.add_argument("--output", type=Path, required=True)
    send = sub.add_parser("submit")
    send.add_argument("--pack", type=Path, required=True)
    send.add_argument("--svg", type=Path, required=True)
    send.add_argument("--reviewer", required=True)
    send.add_argument("--reason", required=True)
    send.add_argument("--figma-url", default="")
    send.add_argument("--output", type=Path, default=ROOT / "data/figma-review/submissions")
    args = parser.parse_args()
    with closing(connect_readonly(DATABASE)) as db:
        verify_inputs(db, ARCHIVE, ATLAS, ingestion=False)
        if args.command == "pack":
            if args.limit < 1 or args.offset < 0:
                raise ValueError("Invalid batch range")
            queue = queue_rows(db, args.source_id)
            if args.source_id:
                wanted = set(args.source_id)
                if {r["source_id"] for r in queue} != wanted:
                    raise ValueError("Unknown source ID")
            queue = queue[args.offset:args.offset + args.limit]
            if not queue:
                raise ValueError("Empty batch")
            args.output.mkdir(parents=True, exist_ok=False)
            index = []
            for r in queue:
                folder = r["frame_id"].removeprefix("frame:")
                m = export_frame(db, args.output / folder, r["frame_id"])
                index.append({**r, "directory": folder, "elements": len(m["elements"])})
            save_json(args.output / "batch.json", index)
            print(f"Prepared {len(index)} source frames, {sum(r['elements'] for r in index)} elements")
        else:
            print(submit(db, args.pack, args.svg, args.reviewer, args.reason, args.figma_url, args.output))


if __name__ == "__main__":
    main()
