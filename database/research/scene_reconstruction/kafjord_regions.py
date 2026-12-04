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

SHA = "46ad86242f02b9f8322baf7c4d0c676cc15ba5932c7619546a9196d61473e8cf"
SID = "hs-" + SHA[:24]
GROUPS = [
    ("top-boat","boat","neutral",[2]),
    ("top-animal","animal","neutral",[1]),
    ("upper-boat-complex","touching motif group","neutral",[23,37]),
    ("upper-human","human-like figure","neutral",[27,42]),
    ("upper-left-pattern","uncertain figure","neutral",[29,33]),
    ("upper-central-fragments","uncertain figure","neutral",[24,28,39]),
    ("upper-crossing-forms","touching motif group","neutral",[40,48,50]),
    ("upper-left-fragment","fragment","neutral",[51]),
    ("upper-left-small-complex","uncertain figure","neutral",[44,46,47,49]),
    ("upper-middle-boat","boat","neutral",[53,54]),
    ("upper-left-animal","animal","neutral",[56]),
    ("upper-middle-animal","animal","neutral",[57]),
    ("upper-left-second-animal","animal","neutral",[63,68]),
    ("upper-small-fragments","uncertain figure","neutral",[67,69,70]),
    ("right-upper-animal","animal","neutral",[64]),
    ("right-upper-human","human-like figure","neutral",[73]),
    ("left-animal-contact","touching motif group","neutral",[82,105,106]),
    ("left-middle-outline","uncertain figure","neutral",[111,113,121]),
    ("left-middle-animal-a","animal","neutral",[99]),
    ("left-middle-animal-b","animal","neutral",[96]),
    ("left-middle-animal-c","animal","neutral",[131,125]),
    ("left-middle-animal-d","animal","neutral",[141]),
    ("left-middle-human","human-like figure","neutral",[143]),
    ("left-middle-contact","touching motif group","neutral",[124,135]),
    ("right-fish-crossing-forms","touching motif group","neutral",[137,144,145,146,147,159,170,174,175,182]),
    ("zigzag-pattern","symbol","neutral",[168,173]),
    ("small-wavy-pattern","symbol","neutral",[176]),
    ("central-left-contact","touching motif group","neutral",[192,199,200]),
    ("central-small-boat","boat","neutral",[207]),
    ("lower-left-animal-a","animal","neutral",[209]),
    ("lower-left-animal-b","animal","neutral",[214]),
    ("lower-left-contact-a","touching motif group","neutral",[218,226]),
    ("lower-left-animal-c","animal","neutral",[244]),
    ("lower-left-contact-b","touching motif group","neutral",[240,242,249,251,271,274,278,283,287,288,290,293,294,295,299,305,307,309,310]),
    ("lower-centre-human-animal","touching motif group","neutral",[252,257]),
    ("lower-left-animal-d","animal","neutral",[269]),
    ("lower-left-small-animal","animal","neutral",[302]),
    ("lower-centre-animal","animal","neutral",[304]),
    ("lower-right-human-a","human-like figure","neutral",[321]),
    ("lower-right-human-b","human-like figure","neutral",[318,320,325]),
    ("right-small-human","human-like figure","neutral",[206,208,216]),
    ("blue-upper-animal","animal","blue",[1,5]),
    ("blue-fish","fish-like figure","blue",[6]),
    ("blue-middle-boat","boat","blue",[11]),
    ("blue-right-boat-contact","touching motif group","blue",[14,15]),
    ("blue-lower-animal","animal","blue",[16]),
    ("blue-bottom-fragment","fragment","blue",[21,25]),
]
EXCLUDE = [(780,30,1000,115)]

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
    assert (w,h)==(1042,1202)
    layers=masks(rgb,{"threshold":190,"crop":[.012,.012,.987,.987]})
    lab,stats={},{}
    for color,m in layers.items():
        _,lab[color],stats[color],_=cv2.connectedComponentsWithStats(m,connectivity=8)
    assert len(stats["neutral"])==380 and len(stats["blue"])==26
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
           "component_ids":ids,"component_count":len(ids),"contour_count":nc,"raster_pixels":int(m.sum()),"contour_replay_iou":iou}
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
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Kafjord source composition")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Kafjord candidate motif regions",unresolved=False)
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
    meta={"scene_id":SID,"site":"Kåfjord, Alta","country":"NO","source_sha256":SHA,
          "source_image_url":"https://helleristninger.com/helleristninger.fld/image052.jpg",
          "reference":"Karin Tansem (2022), source plate with editorial recolouring",
          "source_width_px":w,"source_height_px":h,"revision":"kafjord-regions-001",
          "coverage_status":"partial_or_unknown","review_status":"candidate",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["component_count"] for e in records if e["status"]=="unresolved_stroke"),
          "unresolved_vector_groups":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),
          "excluded_components":sum(len(v) for v in excluded.values()),
          "excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),"render_iou":iou,
          "note":"Source-defined ink groups, not independently authenticated motifs. Border excluded by crop, modern title by region. Blue recolouring is editorial, not chronology. Touching complexes and faint unassigned ink remain explicit. Cross-source identity is unresolved; no assertion that these observations are distinct from other Kafjord plates."}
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
