import argparse
import hashlib
import io
import json
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from reconstruct import contour_path, masks, svg

SHA = "4a19926c96c6707b02ff4a9a7b2cc4c202b36625af42bd449f331011988ae4b5"
SID = "hs-" + SHA[:24]
GROUPS = [["upper-left-boat","boat","neutral",[21]],["upper-right-boat-complex","touching motif group","neutral",[2,4,5,7,12,37]],["upper-upright-mark","uncertain figure","neutral",[40]],["upper-paired-boats","touching motif group","neutral",[41,47,51,53]],["left-edge-complex","fragment","neutral",[61,67,68]],["left-middle-boat-a","boat","neutral",[76,77,81,83,85]],["left-middle-boat-b","boat","neutral",[90]],["left-middle-open-outline","fragment","neutral",[91,92,99]],["left-middle-lower-boat","touching motif group","neutral",[107,112,113,116]],["left-isolated-ring","symbol","neutral",[105]],["right-edge-outline","fragment","neutral",[56]],["right-edge-short-boat","boat","neutral",[69]],["mid-upper-small-boat","boat","neutral",[126]],["mid-upper-boat","boat","neutral",[129]],["mid-second-boat","boat","neutral",[147,165]],["mid-lower-boat","touching motif group","neutral",[169,171,184]],["mid-left-boat","boat","neutral",[178]],["mid-left-linear-fragment","fragment","neutral",[139,143]],["mid-left-small-boat","boat","neutral",[168,172,179]],["right-upper-ring","symbol","neutral",[122]],["right-upper-hull","boat","neutral",[123,127]],["right-upper-crew-boat","boat","neutral",[125]],["right-dense-complex","touching motif group","neutral",[132,144,152,154,160,161,164,167,176,180,185]],["right-small-crew-boat","boat","neutral",[174]],["right-middle-boat","boat","neutral",[177]],["right-inverted-pattern","uncertain figure","neutral",[186]],["lower-central-boat","boat","neutral",[207,208]],["lower-central-contact","touching motif group","neutral",[193]],["lower-left-large-boat-complex","touching motif group","neutral",[192,198,202,220,239,252,253,254,282,285,286,311]],["lower-right-large-complex","touching motif group","neutral",[196]],["lower-right-small-boat","boat","neutral",[289]],["lower-right-paired-boats","touching motif group","neutral",[278,290]],["lower-right-u-shaped-boat","boat","neutral",[294]],["bottom-right-complex","touching motif group","neutral",[335,342]],["bottom-left-boat","boat","neutral",[350]],["blue-upper-outline","fragment","blue",[1]],["blue-fish-outline","fish-like figure","blue",[3]],["blue-overlapping-vessel-group","touching motif group","blue",[4,5]],["blue-left-lower-boat","boat","blue",[7]],["blue-left-small-boat","boat","blue",[8]],["blue-right-small-boat","boat","blue",[9]],["blue-right-lower-boat","boat","blue",[10]],["blue-bottom-edge-boat","fragment","blue",[11]]]
EXCLUDE = [(710,20,980,115)]
ELIGIBLE = ["mid-upper-boat","mid-left-boat","right-upper-crew-boat","right-small-crew-boat","right-middle-boat","lower-right-small-boat","lower-right-u-shaped-boat"]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def build(source,out):
    assert sha(source)==SHA
    assert not out.exists()
    out.mkdir(parents=True)
    (out/"elements").mkdir()
    rgb=np.array(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(1044,1202)
    layers=masks(rgb,{"threshold":173,"crop":[.003,.003,.997,.997]})
    lab,stats={},{}
    for color,m in layers.items():
        _,lab[color],stats[color],_=cv2.connectedComponentsWithStats(m,connectivity=8)
    assert len(stats["neutral"])==365 and len(stats["blue"])==12
    excluded={c:set() for c in layers}
    for c in layers:
        for i,b in enumerate(stats[c][1:],1):
            x,y,bw,bh,_=map(int,b)
            if any(x>=l and y>=t and x+bw<=r and y+bh<=bt for l,t,r,bt in EXCLUDE):
                excluded[c].add(i)
    owner={}
    for name,kind,c,ids in GROUPS:
        for i in ids:
            assert i not in excluded[c] and (c,i) not in owner,(name,c,i)
            owner[c,i]=name
    retained={c:layers[c]&~np.isin(lab[c],list(excluded[c])).astype(np.uint8) for c in layers}
    used=np.zeros((h,w),np.uint8)
    records=[]
    preview=np.full_like(rgb,255)
    def add(name,kind,c,ids,candidate):
        m=np.isin(lab[c],ids).astype(np.uint8)&retained[c]
        ys,xs=np.where(m)
        assert len(xs)
        x,y,rr,bb=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
        path,nc,iou=contour_path(m[y:bb,x:rr],x,y)
        assert path and iou>=.999999 and not np.any(used&m)
        used[:]|=m
        touch=kind=="touching motif group"
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,"description":name.replace("-"," "),"source_numbers":[],
           "status":"candidate_element" if candidate else "unresolved_stroke","source_ink":c,"touching_group":touch,
           "bbox":[x,y,rr-x,bb-y],"path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],
           "eligible_for_milestone":candidate and name in ELIGIBLE,"component_ids":ids,"component_count":len(ids),"contour_count":nc,"raster_pixels":int(m.sum()),"contour_replay_iou":iou}
        records.append(e)
        preview[m.astype(bool)]=[150,150,150] if not candidate else ([117,83,55] if touch else [29,75,192] if c=="blue" else [22,22,22])
    for name,kind,c,ids in GROUPS:
        add(name,kind,c,ids,True)
    for c in layers:
        buckets={}
        for i in range(1,len(stats[c])):
            if i in excluded[c] or (c,i) in owner:continue
            x,y,bw,bh,_=map(int,stats[c][i])
            key=(int((x+bw/2)//260),int((y+bh/2)//300))
            buckets.setdefault(key,[]).append(i)
        for (x,y),ids in sorted(buckets.items()):
            add(f"review-{c}-{x}-{y}","unclassified",c,ids,False)
    expected=retained["neutral"]|retained["blue"]
    assert np.array_equal(used,expected)
    assert len({e["element_id"] for e in records})==len(records)
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Amoya source composition")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Amoya candidate motif regions",unresolved=False)
    for e in records:
        if e["status"]=="candidate_element":
            svg(out/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    png=cairosvg.svg2png(url=str(out/"scene.svg"),output_width=w,output_height=h)
    actual=np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))[:,:,3]>=128
    iou=float(np.count_nonzero(actual&used)/np.count_nonzero(actual|used))
    assert iou>=.95,iou
    Image.fromarray(preview).save(out/"preview.png")
    annotated=rgb.copy()
    removed=(layers["neutral"]|layers["blue"])&~used
    annotated[removed.astype(bool)]=[218,45,55]
    Image.fromarray(annotated).save(out/"annotation-review.png")
    meta={"scene_id":SID,"site":"Åmøya, Stavanger","country":"NO","source_sha256":SHA,
          "source_image_url":"https://helleristninger.com/helleristninger.fld/image051.jpg",
          "reference":"Eva and Per Fett (1941), source plate with editorial recolouring",
          "source_width_px":w,"source_height_px":h,"revision":"amoya-regions-002",
          "coverage_status":"partial_or_unknown","review_status":"candidate",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["component_count"] for e in records if e["status"]=="unresolved_stroke"),
          "unresolved_vector_groups":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),"eligible_ids":[e["element_id"] for e in records if e["eligible_for_milestone"]],
          "excluded_components":sum(len(v) for v in excluded.values()),
          "excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),"render_iou":iou,
          "note":"Source-derived candidate vectors, not confirmed distinct carvings. Heading excluded; blue and neutral ink remain separate. Crowded boat complexes and incomplete edge motifs are withheld from milestone credit. Cross-source identity is unresolved. No CC licence is assigned to project-authored drawings by this record; source attribution is retained separately."}
    save(out/"elements.json",records)
    save(out/"scene.json",meta)
    save(out/"MANIFEST.json",{"scene":meta,"files":{p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*")) if p.is_file()}})
    print(json.dumps(meta,ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.output)
