import argparse
import hashlib
import io
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

FONTFORGE_BIN = Path(r"C:\Program Files\FontForgeBuilds\bin")
if FONTFORGE_BIN.is_dir():
    os.environ["PATH"] = f"{FONTFORGE_BIN};{os.environ.get('PATH', '')}"

import cairosvg
import numpy as np
from PIL import Image

NS = "{http://www.w3.org/2000/svg}"
ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
from research.scene_reconstruction.native_mask_compare import (
    UnsupportedPath, native_box, parse_polyline, render_polyline, render_polylines,
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def source_paths(path):
    root = ET.parse(path).getroot()
    assert root.tag == NS + "svg"
    box = tuple(map(float, root.attrib["viewBox"].split()))
    assert len(box) == 4 and all(map(math.isfinite, box)) and box[2] > 0 and box[3] > 0
    parents = {child: parent for parent in root.iter() for child in parent}
    result = {}
    for node in root.iter(NS + "path"):
        name = node.get("id")
        assert name and name not in result, (path, name)
        assert node.get("d") and node.get("fill", "#000") != "none"
        assert node.get("fill-rule", "nonzero") in ("evenodd", "nonzero")
        ancestor = node
        while ancestor is not None:
            assert not ancestor.get("transform") and not ancestor.get("style"), (path, name)
            assert ancestor.get("opacity", "1") == "1" and ancestor.get("fill-opacity", "1") == "1"
            assert ancestor.get("display", "") != "none" and ancestor.get("visibility", "") != "hidden"
            ancestor = parents.get(ancestor)
        result[name] = (node.attrib["d"], node.get("fill-rule", "nonzero"), node.get("fill", "#000").lower())
    return box, result


def mask(box, paths):
    _, _, w, h = box
    assert w == int(w) and h == int(h) and w*h <= 20000000, box
    root = ET.Element("svg", xmlns=NS[1:-1], viewBox=" ".join(map(str,box)), width=str(int(w)),height=str(int(h)))
    for d, rule, fill in paths:
        ET.SubElement(root,"path",d=d,fill=fill,**{"fill-rule":rule})
    raw = cairosvg.svg2png(bytestring=ET.tostring(root),output_width=int(w),output_height=int(h))
    with Image.open(io.BytesIO(raw)) as im:
        return np.asarray(im.convert("RGBA"))[:,:,3] > 127


def native_differences(box, a, b):
    w, h = map(int, box[2:])
    if box != (0, 0, w, h) or w*h > 20000000:
        raise UnsupportedPath("Unsupported native frame")
    if not all(rule == "evenodd" and re.fullmatch(r"#[0-9a-f]{3}(?:[0-9a-f]{3})?", fill)
               for _, rule, fill in a.values()):
        raise UnsupportedPath("Unsupported fill semantics")
    pa = {k: parse_polyline(t[0]) for k, t in a.items()}
    pb = {k: pa[k] if a[k] == t else parse_polyline(t[0]) for k, t in b.items()}
    differences = {}
    for k in a:
        if a[k] == b[k]:
            differences[k] = 0
            continue
        crop = native_box(pa[k][1] + pb[k][1], w, h)
        differences[k] = int(np.count_nonzero(render_polyline(pa[k][0], crop) != render_polyline(pb[k][0], crop)))
    full = 0 if list(a.items()) == list(b.items()) else int(np.count_nonzero(
        render_polylines((v[0] for v in pa.values()), (0, 0, w, h)) !=
        render_polylines((v[0] for v in pb.values()), (0, 0, w, h))))
    return differences, full


def compare(earlier, current):
    box,a = source_paths(earlier)
    live_box,b = source_paths(current)
    assert box == live_box and a.keys() == b.keys()
    for name in a:
        assert a[name][1:] == b[name][1:], (name,"fill semantics changed")
    try:
        differences, full = native_differences(box, a, b)
    except UnsupportedPath:
        differences = {name: 0 if a[name] == b[name] else
                       int(np.count_nonzero(mask(box, [a[name]]) != mask(box, [b[name]]))) for name in a}
        full = int(np.count_nonzero(mask(box, a.values()) != mask(box, b.values())))
    return {"path_count":len(a),"individual_differing_pixels":sum(differences.values()),"composition_differing_pixels":full,
            "changed_ids":[k for k,v in differences.items() if v],"native_viewbox":list(box)}


def stored_export(root, record):
    manifest=root/record["local_manifest"]
    paths=list(manifest.parent.glob("*.svg"))
    if record.get("submission_id"):
        p=root/"data/figma-review/submissions"/record["source_sha256"]/record["submission_id"]
        rev=read(p/"revision.json")
        assert rev["source_sha256"]==record["source_sha256"] and rev["source_id"]==record["source_id"]
        assert rev["candidate_svg_sha256"]==record["figma_export_sha256"]
        assert set(record["eligible_ids"])<=set(rev["paths"])
        paths.insert(0,p/"candidate.svg")
    return next((p for p in paths if p.is_file() and digest(p)==record["figma_export_sha256"]),None)


def main(root):
    local=root/"data/figma-review"
    out=root/"data/coordination"
    live={r["id"]:r for p in local.glob("shared-live-verification-*.json") for r in read(p)}
    snapshot=max(out.glob("figma-snapshot-*.json"),key=lambda p:p.stat().st_mtime)
    boards={b["board_id"]:b for b in read(snapshot)["boards"]}
    evidence=[]
    accepted=set()
    used_sources=set()
    for file in sorted((root/"docs/milestone-candidates").glob("*.json")):
        for record in read(file)["records"]:
            sid=record["source_id"]; sha=record["source_sha256"]; node=record["figma_candidate"]; board=record["figma_board"]
            ids=set(record["eligible_ids"]); excluded=set(record.get("excluded_from_count",[]))
            row=dict(source_id=sid,source_sha256=sha,figma_board=board,figma_candidate=node,record=file.name,eligible_ids=sorted(ids),recorded_export_sha256=record["figma_export_sha256"],submission_backed=bool(record.get("submission_id")))
            try:
                assert ids and not ids&excluded and len(ids)==len(record["eligible_ids"])
                assert record["roundtrip_differing_pixels"]==0
                assert sha in boards[board]["source_hashes"]
                l=live[node]
                assert l["board"]==board and ids<=set(l["names"])
                assert all(l["names"].count(k)==1 for k in ids)
                proof=stored_export(root,record)
                assert proof is not None
                row["stored_export"]=proof.relative_to(root).as_posix()
                row["live_export_sha256"]=l["sha256"]
                if l["sha256"]==record["figma_export_sha256"]:
                    row["verification"]="exact_live_export_sha256"
                else:
                    current=out/"milestone-raw-exports"/(node.replace(":","-")+".svg")
                    comparison=compare(proof,current)
                    assert comparison["individual_differing_pixels"]==comparison["composition_differing_pixels"]==0,comparison
                    row.update(verification="native_path_raster_equivalence",downloaded_export_sha256=digest(current),comparison=comparison)
                assert sha not in used_sources,"Multiple primary evidence records for one source"
                used_sources.add(sha)
                accepted.update((sha,k) for k in ids)
                row["status"]="verified_current_candidate_geometry"
            except (AssertionError,KeyError,FileNotFoundError,StopIteration,ValueError) as exc:
                row.update(status="withheld",reason=str(exc) or type(exc).__name__)
            evidence.append(row)
            print(node,row["status"],len(ids),row.get("verification",row.get("reason")),flush=True)
    summary={"goal":10000,"verified_current_source_element_pairs":len(accepted),"remaining":max(0,10000-len(accepted)),
             "submission_backed_pairs":sum(len(r["eligible_ids"]) for r in evidence if r["status"]=="verified_current_candidate_geometry" and r["submission_backed"]),
             "equivalent_independent_evidence_pairs":sum(len(r["eligible_ids"]) for r in evidence if r["status"]=="verified_current_candidate_geometry" and not r["submission_backed"]),
             "source_records":len(evidence),"withheld_records":sum(r["status"]=="withheld" for r in evidence)}
    report={"schema_version":1,"checked_at":datetime.now(timezone.utc).isoformat(),"figma_snapshot":snapshot.name,"summary":summary,"records":evidence,
            "count_definition":"Unique source SHA-256 and explicit primary eligible element ID with current Figma frame membership and exact live SVG hash or native path-mask equivalence to previously verified evidence. Not archaeological authentication or cross-source physical identity."}
    target=out/"live-geometry-verification.json"
    target.write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n",encoding="utf8")
    print(json.dumps(summary,indent=2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=ROOT)
    main(p.parse_args().root.resolve())
