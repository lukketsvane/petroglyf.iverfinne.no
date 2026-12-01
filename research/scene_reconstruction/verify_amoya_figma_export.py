import argparse
import hashlib
import json
from pathlib import Path

from verify_bogge_figma_export import decode, svg, mask, iou

def check(folder):
    meta=json.loads((folder/"scene.json").read_text(encoding="utf8"))
    manifest=json.loads((folder/"MANIFEST.json").read_text(encoding="utf8"))
    assert manifest["scene"]==meta
    for name,expected in manifest["files"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==expected,name
    elements=json.loads((folder/"elements.json").read_text(encoding="utf8"))
    transfer=json.loads((folder/"figma-transfer-00.json").read_text(encoding="utf8"))
    want={e["element_id"]:e for e in elements}
    known={r["name"]:r["id"] for g in transfer["groups"] for r in g["verified"]}
    assert set(known)==set(want) and len(want)==len(elements)==59
    assert all(not g["errors"] and g["count"]==len(g["verified"]) for g in transfer["groups"])
    box=[0,0,meta["source_width_px"],meta["source_height_px"]]
    assert box==[0,0,1044,1202]
    assert sum(e["status"]=="candidate_element" for e in elements)==meta["candidate_elements"]==43
    assert sum(e["status"]=="unresolved_stroke" for e in elements)==meta["unresolved_vector_groups"]==16
    assert sum(e["component_count"] for e in elements if e["status"]=="unresolved_stroke")==meta["unresolved_strokes"]==264
    pages=sorted((json.loads(p.read_text(encoding="utf8")) for p in folder.glob("figma-vector-export-*.json")),key=lambda p:p["start"])
    rows=[]
    cursor=0
    for p in pages:
        assert p["start"]==cursor and p["next"]-cursor==len(p["records"]) and p["total"]==len(want)
        assert p["compositionId"]==transfer["compositionId"] and [p["width"],p["height"]]==box[2:]
        for name,d,fill,node in p["records"]:
            e=want[name]
            assert node==known[name]
            color="#969696" if e["status"]=="unresolved_stroke" else "#755337" if e["touching_group"] else "#1d4bc0" if e["source_ink"]=="blue" else "#161616"
            assert color==fill,(name,color,fill)
            rows.append((name,decode(d),fill))
        cursor=p["next"]
    assert cursor==len(want) and len(set(r[0] for r in rows))==len(want)
    assert set(r[0] for r in rows)==set(want)
    scores={}
    for name,d,fill in rows:
        e=want[name]
        a=svg([(name,d,fill)],e["bbox"])
        b=svg([(name,e["path_d"],fill)],e["bbox"])
        score=iou(mask(a),mask(b))
        assert score>=.99999,(name,score)
        scores[name]=score
    full=svg(rows,box)
    candidate=svg([r for r in rows if want[r[0]]["status"]=="candidate_element"],box)
    f=iou(mask(full),mask((folder/"scene.svg").read_bytes()))
    c=iou(mask(candidate),mask((folder/"candidate.svg").read_bytes()))
    assert min(f,c,min(scores.values()))==1.0,(f,c,min(scores.values()))
    (folder/"figma-clean-composition.svg").write_bytes(full)
    (folder/"figma-clean-candidate.svg").write_bytes(candidate)
    report={"source_sha256":meta["source_sha256"],"source_image_url":meta["source_image_url"],"revision":meta["revision"],"figma_candidate_id":next(g["id"] for g in transfer["groups"] if g["kind"]=="CANDIDATE"),"roundtrip_differing_pixels":0,"figma_board_id":transfer["boardId"],"figma_revision_id":transfer["revisionId"],"figma_composition_id":transfer["compositionId"],"native_frame_px":box[2:],"candidate_groups":meta["candidate_elements"],"unresolved_vectors":meta["unresolved_vector_groups"],"unresolved_ink_components":meta["unresolved_strokes"],"touching_groups":meta["touching_groups"],"excluded_components":meta["excluded_components"],"explicitly_excluded_pixels":meta["excluded_pixels"],"native_export_method":"Read current editable Figma paths and absolute transforms in bounded responses; serialise in the native frame.","full_raster_iou":f,"candidate_raster_iou":c,"minimum_vector_raster_iou":min(scores.values()),"figma_composition_sha256":hashlib.sha256(full).hexdigest(),"figma_candidate_sha256":hashlib.sha256(candidate).hexdigest(),"local_source_mask_render_iou":meta["render_iou"],"element_ids_to_figma_nodes":known,"status":"verified_geometry_candidate_not_archaeological_approval"}
    (folder/"figma-export-check.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="element_ids_to_figma_nodes"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    check(a.folder)
