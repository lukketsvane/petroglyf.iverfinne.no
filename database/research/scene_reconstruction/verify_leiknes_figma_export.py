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
    assert set(known)==set(want) and len(want)==len(elements)==10
    assert all(not g["errors"] and g["count"]==len(g["verified"]) for g in transfer["groups"])
    box=[0,0,meta["source_width_px"],meta["source_height_px"]]
    assert box==[0,0,1052,1520]
    pages=sorted((read(p) for p in folder.glob("figma-vector-export-*.json")),key=lambda p:(p["start"],p["offset"]))
    rows=[]
    cursor=offset=0
    pieces=[]
    identity=None
    for page in pages:
        assert (page["start"],page["offset"])==(cursor,offset) and page["total"]==len(want)
        assert page["compositionId"]==transfer["compositionId"] and [page["width"],page["height"]]==box[2:]
        for part in page["records"]:
            ident=(part["name"],part["id"],part["fill"],part["total"])
            assert part["index"]==cursor and part["offset"]==offset
            if offset==0:identity=ident
            assert ident==identity
            pieces.append(part["data"])
            offset+=len(part["data"])
            assert offset<=part["total"]
            if offset==part["total"]:
                name,node,fill,_=identity
                e=want[name]
                assert node==known[name]
                expected="#969696" if e["status"]=="unresolved_stroke" else "#755337" if e["touching_group"] else "#161616"
                assert fill==expected
                rows.append((name,decode("".join(pieces)),fill))
                cursor+=1
                offset=0
                pieces=[]
        assert (cursor,offset)==(page["next"],page["nextOffset"])
    assert cursor==len(want) and offset==0 and len(set(r[0] for r in rows))==len(want)
    assert set(r[0] for r in rows)==set(want)
    scores={}
    for name,d,fill in rows:
        e=want[name]
        scores[name]=iou(mask(svg([(name,d,fill)],e["bbox"])),mask(svg([(name,e["path_d"],fill)],e["bbox"])))
        assert scores[name]==1,(name,scores[name])
    full=svg(rows,box)
    candidate=svg([r for r in rows if want[r[0]]["status"]=="candidate_element"],box)
    f=iou(mask(full),mask((folder/"scene.svg").read_bytes()))
    c=iou(mask(candidate),mask((folder/"candidate.svg").read_bytes()))
    assert f==c==1
    (folder/"figma-clean-composition.svg").write_bytes(full)
    (folder/"figma-clean-candidate.svg").write_bytes(candidate)
    report={**meta,"figma_board_id":transfer["boardId"],"figma_revision_id":transfer["revisionId"],"figma_composition_id":transfer["compositionId"],"figma_candidate_id":next(g["id"] for g in transfer["groups"] if g["kind"]=="CANDIDATE"),"candidate_groups":meta["candidate_elements"],"unresolved_vectors":meta["unresolved_vector_groups"],"native_frame_px":box[2:],"full_raster_iou":f,"candidate_raster_iou":c,"minimum_vector_raster_iou":min(scores.values()),"roundtrip_differing_pixels":0,"figma_composition_sha256":hashlib.sha256(full).hexdigest(),"figma_candidate_sha256":hashlib.sha256(candidate).hexdigest(),"element_ids_to_figma_nodes":known,"prior_live_contours_matched":True,"status":"verified_geometry_review_proposal_not_archaeological_approval"}
    (folder/"figma-export-check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="element_ids_to_figma_nodes"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    check(a.folder)
