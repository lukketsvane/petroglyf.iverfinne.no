import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from reconstruct import masks, svg
from verify_bogge_figma_export import svg as render_svg, mask, iou

SHA="68532c86a6b06ac58545622a1653d5407aa0411883e2ac9f4465d59c27f93f3e"
SID="hs-"+SHA[:24]
GROUPS=[
    ("upper-left-edge","cropped outlines",[1,2,3],False),
    ("upper-isolated-fragment","fragment",[4,7],False),
    ("upper-animal-complex","touching motif group",[5,6,8,9],False),
    ("middle-animal-complex","touching motif group",[10],False),
    ("isolated-small-animal","animal-like outline",[12],True),
    ("right-upper-outline","animal fragment",[13],False),
    ("right-lower-outline","animal fragment",[14],False),
    ("lower-middle-complex","touching motif group",[15,17,18,19],False),
    ("bottom-complex","touching motif group",[21,22],False),
]

def read(p):
    return json.loads(p.read_text(encoding="utf8"))

def save(p,v):
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def build(source,archive,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    old=read(archive/"elements.json")
    assert len(old)==23 and all(r["status"]=="unresolved_stroke" and r["source_ink"]=="neutral" for r in old)
    by_id={int(r["element_id"].rsplit("-",1)[-1]):r for r in old}
    rgb=np.asarray(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(1052,1520)
    initial=masks(rgb,{"threshold":178,"crop":[.003,.003,.997,.997]})["neutral"]
    _,labels,stats,_=cv2.connectedComponentsWithStats(initial,connectivity=8)
    for n,e in by_id.items():
        assert list(map(int,stats[n,:4]))==e["bbox"] and int(stats[n,4])==e["raster_pixels"],n
    assert not out.exists()
    out.mkdir(parents=True)
    (out/"elements").mkdir()
    used=set()
    rows=[]
    preview=np.full_like(rgb,255)
    def add(name,kind,ids,eligible,status):
        assert not used.intersection(ids) and set(ids)<=set(by_id)
        used.update(ids)
        source_rows=[by_id[i] for i in ids]
        left=min(r["bbox"][0] for r in source_rows)
        top=min(r["bbox"][1] for r in source_rows)
        right=max(r["bbox"][0]+r["bbox"][2] for r in source_rows)
        bottom=max(r["bbox"][1]+r["bbox"][3] for r in source_rows)
        box=[left,top,right-left,bottom-top]
        touch=kind=="touching motif group"
        fill="#969696" if status=="unresolved_stroke" else "#755337" if touch else "#161616"
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,"description":name.replace("-"," "),"status":status,"source_ink":"neutral","source_numbers":[],"touching_group":touch,"eligible_for_milestone":eligible,"bbox":box,"path_d":"".join(r["path_d"] for r in source_rows),"fill_rule":"evenodd","transform":[1,0,0,1,0,0],"component_ids":ids,"component_count":len(ids),"raster_pixels":sum(r["raster_pixels"] for r in source_rows),"source_component_ids":[r["element_id"] for r in source_rows]}
        m=np.isin(labels,ids)
        score=iou(mask(render_svg([(e["element_id"],e["path_d"],fill)],box)),m[top:bottom,left:right])
        e["source_mask_iou"]=score
        if status=="candidate_element":
            assert score>=.95,(name,score)
        preview[m]=[150,150,150] if status=="unresolved_stroke" else [117,83,55] if touch else [22,22,22]
        rows.append(e)
    for name,kind,ids,eligible in GROUPS:
        add(name,kind,ids,eligible,"candidate_element")
    add("review-ink","unclassified",sorted(set(by_id)-used),False,"unresolved_stroke")
    assert used==set(by_id)
    box=[0,0,w,h]
    svg(out/"scene.svg"," ".join(map(str,box)),rows,"Leiknes source composition, review revision")
    svg(out/"candidate.svg"," ".join(map(str,box)),rows,"Leiknes candidate motif regions",unresolved=False)
    for r in rows:
        if r["status"]=="candidate_element":
            svg(out/"elements"/(r["element_id"]+".svg")," ".join(map(str,r["bbox"])),[r],r["description"])
    base=mask((archive/"scene.svg").read_bytes())
    reconstructed=mask((out/"scene.svg").read_bytes())
    assert np.array_equal(base,reconstructed),"Repartition changed native geometry"
    Image.fromarray(preview).save(out/"preview.png")
    eligible=[r["element_id"] for r in rows if r["eligible_for_milestone"]]
    meta={"scene_id":SID,"site":"Leiknes","country":"NO","source_sha256":SHA,"source_image_url":"https://helleristninger.com/helleristninger.fld/image053.jpg","reference":"Gutorm Gjessing (1932); reproduced by Hagen (1976), as captioned on source image. Prior board cites 1970; bibliographic discrepancy unresolved.","source_width_px":w,"source_height_px":h,"revision":"leiknes-regions-001","coverage_status":"partial_or_unknown","review_status":"candidate","candidate_elements":len(GROUPS),"unresolved_strokes":sum(r["component_count"] for r in rows if r["status"]=="unresolved_stroke"),"unresolved_vector_groups":1,"touching_groups":sum(r["touching_group"] for r in rows),"eligible_ids":eligible,"prior_source_components":len(old),"base_raster_iou":1.0,"minimum_candidate_mask_iou":min(r["source_mask_iou"] for r in rows if r["status"]=="candidate_element"),"note":"Repartition of the previously reviewed source-ink layer, with no added or removed contour. Large superimposed outlines and partial fragments remain provisional. Only the isolated small animal-like outline is proposed as a milestone candidate. Cross-source identity and interpretation remain unresolved."}
    save(out/"elements.json",rows)
    save(out/"scene.json",meta)
    save(out/"MANIFEST.json",{"scene":meta,"files":{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*")) if p.is_file()}})
    print(json.dumps(meta,ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.archive,a.output)
