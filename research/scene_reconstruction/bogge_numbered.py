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

SHA = "9021515d3172e6421462f6d64b6f3570497f1ae6bb0f280536d815ca01728369"
SID = "hs-" + SHA[:24]
LABELS = [
    (62,248,75,264),(181,401,194,417),(106,499,119,516),(222,639,235,655),
    (407,424,423,441),(545,448,561,464),(652,463,665,480),
    (535,529,553,541),(504,617,519,631),(390,735,410,751),
    (750,311,765,327),(972,315,989,332),(792,511,810,526),(840,598,859,615),
    (1128,598,1146,614),(1184,553,1201,567),(1265,548,1283,563),
    (1312,617,1331,633),(1452,534,1473,550),(1396,628,1413,643),
    (1404,718,1427,735),(1512,743,1534,758),(1625,559,1645,575),
    (1684,562,1705,578),(1669,669,1691,687),(1850,595,1870,610),
    (1751,197,1774,212),(1892,199,1914,215),(1879,286,1898,302),
    (1990,231,2011,247),(2102,234,2123,250),(2205,228,2224,243),
    (2139,141,2158,156),(2245,182,2268,198),(2352,216,2372,231),
    (2248,303,2270,320),(2327,411,2347,427),(2318,472,2340,487),
    (2294,499,2310,514),(2152,491,2174,507)
]
GROUPS = [
    ("n03","animal",[3],"neutral",[25]),("n04","animal",[4],"neutral",[60]),
    ("n05","animal",[5],"neutral",[70]),("n06","animal",[6],"neutral",[179]),
    ("n07","animal",[7],"blue",[10,11,12,13]),("n08","animal",[8],"neutral",[27]),
    ("n09","fragment",[9],"neutral",[69,84]),("n10","fragment",[10],"neutral",[114,131,135,136]),
    ("n11","animal",[11],"neutral",[144,152,180,189,215]),
    ("n12","animal",[12],"neutral",[221]),("n13","animal",[13],"neutral",[39,54,57]),
    ("n14","animal",[14],"neutral",[91]),("n15","animal",[15],"neutral",[123]),
    ("n16","animal",[16],"neutral",[117]),("n17","animal",[17],"neutral",[126]),
    ("n18","animal",[18],"neutral",[100,133]),
    ("n19-21","touching motif group",[19,21],"neutral",[165,190,193,194,197,199,201]),
    ("n20","animal",[20],"neutral",[104]),("n22","animal",[22],"neutral",[208]),
    ("blue-head","animal fragment",[],"blue",[14]),("n24","animal",[24],"neutral",[198]),
    ("n25-27","touching motif group",[25,26,27],"neutral",[129,164]),
    ("n28","animal",[28],"neutral",[130]),("n29","fragment",[29],"neutral",[12]),
    ("n30","animal",[30],"neutral",[3]),("n31","animal",[31],"neutral",[42]),
    ("n32","animal",[32],"neutral",[28]),("n33","animal",[33],"neutral",[22]),
    ("n34","animal",[34],"neutral",[38]),("n35","animal",[35],"neutral",[13]),
    ("n36","animal",[36],"neutral",[14]),("n37","fragment",[37],"neutral",[32,33]),
    ("n38","animal",[38],"neutral",[50]),("n39-41","touching motif group",[39,40,41],"neutral",[61,96]),
    ("n42","animal",[42],"neutral",[62])
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def inside(b,r):
    x,y,w,h=map(int,b[:4])
    l,t,rr,bt=r
    return x>=l and y>=t and x+w<=rr and y+h<=bt

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def build(source,out):
    assert sha(source)==SHA
    assert not out.exists()
    out.mkdir(parents=True)
    (out/"elements").mkdir()
    rgb=np.array(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(2486,836)
    layers=masks(rgb,{"threshold":165,"crop":[0,0,1,1]})
    lab,stats={},{}
    for color,mask in layers.items():
        n,lab[color],stats[color],_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    assert len(stats["neutral"])==264 and len(stats["blue"])==15
    excluded={c:set() for c in layers}
    for c in layers:
        for i,b in enumerate(stats[c][1:],1):
            if inside(b,(1250,75,1490,190)) or inside(b,(1900,689,2440,805)) or (c=="neutral" and any(inside(b,r) for r in LABELS)):
                excluded[c].add(i)
    owner={}
    for name,kind,nums,c,ids in GROUPS:
        for i in ids:
            assert i not in excluded[c], (name,i,"excluded")
            assert (c,i) not in owner
            owner[c,i]=name
    retained={c:layers[c]&~np.isin(lab[c],list(excluded[c])).astype(np.uint8) for c in layers}
    digit_cuts = np.zeros((h,w),np.uint8)
    digit_cuts[531:537,540:551]=1
    digit_cuts[537,547]=1
    digit_cuts[555,1186:1189]=1
    digit_cuts[556:565,1181:1190]=1
    retained["neutral"] &= ~digit_cuts
    used=np.zeros((h,w),np.uint8)
    records=[]
    preview=np.full_like(rgb,255)
    def add(name,kind,nums,c,ids,candidate):
        m=np.isin(lab[c],ids).astype(np.uint8)&retained[c]
        ys,xs=np.where(m)
        if not len(xs):return
        x,y,r,b=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
        path,nc,iou=contour_path(m[y:b,x:r],x,y)
        assert path and iou>=.999999 and not np.any(used&m)
        used[:]|=m
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,
           "description":"Source label(s) "+", ".join(map(str,nums)) if nums else ("Unnumbered blue outline" if candidate else "Unassigned ink"),
           "source_numbers":nums,"status":"candidate_element" if candidate else "unresolved_stroke",
           "source_ink":c,"touching_group":kind=="touching motif group","bbox":[x,y,r-x,b-y],
           "path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],
           "component_ids":ids,"component_count":len(ids),"contour_count":nc,"raster_pixels":int(m.sum()),
           "contour_replay_iou":iou}
        records.append(e)
        preview[m.astype(bool)]=[125,125,125] if not candidate else ([29,75,192] if c=="blue" else [22,22,22])
    for name,kind,nums,c,ids in GROUPS:
        add(name,kind,nums,c,ids,True)
    for c in layers:
        for i in range(1,len(stats[c])):
            if i not in excluded[c] and (c,i) not in owner:
                add("unresolved-"+c+"-"+str(i),"unclassified",[],c,[i],False)
    expected=retained["neutral"]|retained["blue"]
    assert np.array_equal(expected,used)
    assert len({e["element_id"] for e in records})==len(records)
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Bogge I numbered plate")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Bogge I motif candidates",unresolved=False)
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
    meta={"scene_id":SID,"site":"Bogge I","country":"NO","source_sha256":SHA,
          "source_image_url":"https://helleristninger.com/helleristninger.fld/image018e.jpg",
          "reference":"Gutorm Gjessing (1936), source plate excerpt with editorial recolouring",
          "source_width_px":w,"source_height_px":h,"revision":"bogge-numbered-002",
          "coverage_status":"partial_or_unknown","review_status":"candidate",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),
          "source_numbers":sorted({n for e in records for n in e["source_numbers"]}),
          "excluded_components":sum(len(v) for v in excluded.values()),
          "manually_separated_number_pixels":int((layers["neutral"]&digit_cuts).sum()),"excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),
          "render_iou":iou,
          "note":"Source colour is editorial, not chronology. Touching groups are not distinct individual motif counts. Small unassigned ink remains separate. Label 23 is not confidently located."}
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
