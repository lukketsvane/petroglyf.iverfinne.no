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

SHA = "f19a19ce619703589e9c7eefc22ad0090f1964f9fa7b5a4c67fee23930309e38"
SID = "hs-" + SHA[:24]
GROUPS = [
    ("n01","patterned outline",[1],[2]),
    ("n02","open outline",[2],[79,83]),
    ("n03","patterned outline",[3],[98]),
    ("n04","patterned outline",[4],[111]),
    ("n05","curved fragment",[5],[106]),
    ("n06","patterned outline",[6],[112]),
    ("n07","curved fragment",[7],[123]),
    ("n08","patterned outline",[8],[150]),
    ("n09","patterned outline",[9],[158]),
    ("n10","patterned outline",[10],[152]),
    ("n11","patterned outline",[11],[119]),
    ("n12","patterned outline",[12],[159]),
    ("n13-18-19-22-24-25-26","touching motif group",[13,18,19,22,24,25,26],[44,74,76]),
    ("n14","animal fragment",[14],[116]),
    ("n15","fish-like figure",[15],[121]),
    ("n16","animal fragment",[16],[93]),
    ("n17","animal-like outline",[17],[95]),
    ("n20","paired marks",[20],[117]),
    ("n21","animal-like outline",[21],[75]),
    ("n23","curved fragment",[23],[73]),
    ("n27","animal",[27],[94]),
    ("n28","patterned animal outline",[28],[92]),
    ("n29","paired marks",[29],[107,108]),
    ("n30","paired marks",[30],[81,82]),
    ("n31","uncertain figure",[31],[1,29]),
]
LABEL_IDS={35,36,77,78,80,85,86,87,88,89,90,96,97,99,100,101,102,103,104,105,109,110,113,114,115,118,120,122,124,151,153,154,155,156,157,160,161}
TEXT_RECTS=[(680,46,1145,91),(215,675,430,715),(0,900,1724,994)]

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
    assert (w,h)==(1724,994)
    initial=masks(rgb,{"threshold":147,"crop":[0,0,1,.903]})["neutral"]
    n,labels,stats,_=cv2.connectedComponentsWithStats(initial,connectivity=8)
    assert n==162
    def contained(b,r):
        x,y,bw,bh,_=map(int,b)
        return x>=r[0] and y>=r[1] and x+bw<=r[2] and y+bh<=r[3]
    excluded=set(LABEL_IDS)
    for i,b in enumerate(stats[1:],1):
        if any(contained(b,r) for r in TEXT_RECTS):
            excluded.add(i)
    owner={}
    for name,kind,nums,ids in GROUPS:
        for i in ids:
            assert i not in excluded and i not in owner,(name,i)
            owner[i]=name
    retained=initial&~np.isin(labels,list(excluded)).astype(np.uint8)
    used=np.zeros_like(initial)
    records=[]
    preview=np.full_like(rgb,255)
    def add(name,kind,nums,ids,candidate):
        m=np.isin(labels,ids).astype(np.uint8)&retained
        ys,xs=np.where(m)
        assert len(xs)
        l,t,r,b=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
        path,nc,iou=contour_path(m[t:b,l:r],l,t)
        assert path and iou>=.999999 and not np.any(used&m)
        used[:]|=m
        touch=kind=="touching motif group"
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,
           "description":"Source labels "+", ".join(map(str,nums)) if nums else "Unassigned ink",
           "source_numbers":nums,"status":"candidate_element" if candidate else "unresolved_stroke",
           "source_ink":"neutral","touching_group":touch,"bbox":[l,t,r-l,b-t],
           "path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],
           "component_ids":ids,"component_count":len(ids),"contour_count":nc,
           "raster_pixels":int(m.sum()),"contour_replay_iou":iou}
        records.append(e)
        preview[m.astype(bool)]=[150,150,150] if not candidate else ([117,83,55] if touch else [22,22,22])
    for name,kind,nums,ids in GROUPS:
        add(name,kind,nums,ids,True)
    for i in sorted(set(range(1,n))-excluded-set(owner)):
        add(f"unassigned-{i:03}","unclassified",[],[i],False)
    assert np.array_equal(used,retained)
    assert len({e["element_id"] for e in records})==len(records)
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Skogerveien field B numbered plate")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Skogerveien field B candidate motifs",unresolved=False)
    for e in records:
        if e["status"]=="candidate_element":
            svg(out/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    png=cairosvg.svg2png(url=str(out/"scene.svg"),output_width=w,output_height=h)
    actual=np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))[:,:,3]>=128
    iou=float(np.count_nonzero(actual&used)/np.count_nonzero(actual|used))
    assert iou>=.95,iou
    Image.fromarray(preview).save(out/"preview.png")
    removed=initial&~used
    annotated=rgb.copy()
    annotated[removed.astype(bool)]=[218,45,55]
    Image.fromarray(annotated).save(out/"annotation-review.png")
    meta={"scene_id":SID,"site":"Skogerveien, Drammen","country":"NO","source_sha256":SHA,
          "source_image_url":"https://helleristninger.com/helleristninger.fld/image031b.jpg",
          "reference":"Egil Mikkelsen (1977), after E. S. Engelstad (1934), field B",
          "source_width_px":w,"source_height_px":h,"revision":"skogerveien-numbered-001",
          "coverage_status":"partial_or_unknown","review_status":"candidate",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),
          "source_numbers":sorted({i for e in records for i in e["source_numbers"]}),
          "excluded_components":len(excluded),"excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),
          "render_iou":iou,
          "note":"Number associations refer to the published source labels, not a count of authenticated carvings. The central touching complex retains the source geometry; do not count its seven labelled members separately. Modern caption, numerals and headings are excluded. Source interpretation of snowshoes and deer is not assumed."}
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
