import argparse
import hashlib
import json
from pathlib import Path

from verify_bogge_figma_export import decode, svg, mask, iou

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def check(folder):
    meta=read(folder/"scene.json")
    manifest=read(folder/"MANIFEST.json")
    assert manifest["scene"]==meta
    for name,expected in manifest["files"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==expected,name
    elements=read(folder/"elements.json")
    transfer=read(folder/"figma-transfer-00.json")
    want={e["element_id"]:e for e in elements}
    known={r["name"]:r["id"] for g in transfer["groups"] for r in g["verified"]}
    assert set(known)==set(want) and len(want)==len(elements)==27
    assert all(not g["errors"] and g["count"]==len(g["verified"]) for g in transfer["groups"])
    box=[0,0,meta["source_width_px"],meta["source_height_px"]]
    assert box==[0,0,1724,994]
    assert sum(e["status"]=="candidate_element" for e in elements)==meta["candidate_elements"]==25
    assert sum(e["status"]=="unresolved_stroke" for e in elements)==meta["unresolved_strokes"]==2
    parts=sorted((read(p) for p in folder.glob("figma-large-vector-*.json")),key=lambda p:p["offset"])
    assert parts and parts[0]["offset"]==0
    first=parts[0]
    cursor=0
    encoded=[]
    for p in parts:
        assert all(p[k]==first[k] for k in ("name","id","fill","total"))
        assert p["offset"]==cursor and p["next"]-cursor==len(p["data"])
        encoded.append(p["data"])
        cursor=p["next"]
    assert cursor==first["total"]
    large={"start":12,"next":13,"total":27,"records":[[first["name"],"".join(encoded),first["fill"],first["id"]]],"compositionId":transfer["compositionId"],"width":box[2],"height":box[3]}
    pages=sorted([large]+[read(p) for p in folder.glob("figma-vector-export-*.json")],key=lambda p:p["start"])
    rows=[]
    cursor=0
    for p in pages:
        assert p["start"]==cursor and p["next"]-cursor==len(p["records"]) and p["total"]==len(want)
        assert p["compositionId"]==transfer["compositionId"] and [p["width"],p["height"]]==box[2:]
        for name,d,fill,node in p["records"]:
            e=want[name]
            assert node==known[name]
            color="#969696" if e["status"]=="unresolved_stroke" else "#755337" if e["touching_group"] else "#161616"
            assert color==fill,(name,color,fill)
            rows.append((name,decode(d),fill))
        cursor=p["next"]
    assert cursor==len(want) and len(set(r[0] for r in rows))==len(want)
    assert set(r[0] for r in rows)==set(want)
    scores={}
    for name,d,fill in rows:
        e=want[name]
        score=iou(mask(svg([(name,d,fill)],e["bbox"])),mask(svg([(name,e["path_d"],fill)],e["bbox"])))
        assert score>=.99999,(name,score)
        scores[name]=score
    full=svg(rows,box)
    candidate=svg([r for r in rows if want[r[0]]["status"]=="candidate_element"],box)
    f=iou(mask(full),mask((folder/"scene.svg").read_bytes()))
    c=iou(mask(candidate),mask((folder/"candidate.svg").read_bytes()))
    assert min(f,c)>=.99999,(f,c)
    (folder/"figma-clean-composition.svg").write_bytes(full)
    (folder/"figma-clean-candidate.svg").write_bytes(candidate)
    report={"source_sha256":meta["source_sha256"],"source_image_url":meta["source_image_url"],"revision":meta["revision"],"figma_board_id":transfer["boardId"],"figma_revision_id":transfer["revisionId"],"figma_composition_id":transfer["compositionId"],"native_frame_px":box[2:],"candidate_groups":meta["candidate_elements"],"unresolved_vectors":meta["unresolved_strokes"],"touching_groups":meta["touching_groups"],"source_numbers":meta["source_numbers"],"excluded_components":meta["excluded_components"],"explicitly_excluded_pixels":meta["excluded_pixels"],"native_export_method":"Read the current editable Figma paths in bounded responses, reassemble the oversized touching-group vector without simplification, and serialise in the native source frame.","full_raster_iou":f,"candidate_raster_iou":c,"minimum_vector_raster_iou":min(scores.values()),"figma_composition_sha256":hashlib.sha256(full).hexdigest(),"figma_candidate_sha256":hashlib.sha256(candidate).hexdigest(),"local_source_mask_render_iou":meta["render_iou"],"element_ids_to_figma_nodes":known,"status":"verified_geometry_candidate_not_archaeological_approval"}
    (folder/"figma-export-check.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="element_ids_to_figma_nodes"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    check(a.folder)
