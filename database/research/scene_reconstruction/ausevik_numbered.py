import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from reconstruct import contour_path, svg

SHA = "306072b720f914f35c243af7a2728184ba64defaa4aa8f65326b4dd0e4092cad"
SID = "hs-" + SHA[:24]
LABELS = {
    17:[155,708,215,751],18:[286,508,338,554],19:[158,343,215,387],
    20:[401,459,460,500],21:[541,346,586,387],22:[562,573,616,614],
    23:[580,396,635,436],24:[697,275,754,324],25:[565,199,619,245],
    26:[886,593,945,638],27:[879,379,935,422],28:[1110,693,1173,744],
    29:[1008,607,1061,654],30:[1338,588,1397,633],31:[1044,85,1101,129],
    32:[949,258,1009,296],33:[1201,236,1268,279],34:[1472,345,1524,386],
    35:[1556,642,1616,690],36:[1356,293,1416,333],37:[1752,596,1812,641],
    38:[1688,218,1750,264],39:[1926,416,1992,461],40:[2145,594,2210,645],
    42:[1555,81,1613,133],43:[1320,12,1382,60],44:[378,124,434,175]
}
GROUPS = [
    ("17","human",[17],[20,490,267,690],[],False),
    ("18-25","touching motif group",[18,19,20,21,22,23,24,25],[150,185,809,675],[28],True),
    ("26","animal",[26],[748,390,1097,698],[113,204],False),
    ("27","animal",[27],[855,369,966,485],[101],False),
    ("28-30","touching motif group",[28,29,30],[1006,345,1467,693],[86,185,186,196],True),
    ("31","patterned outline",[31],[1018,140,1200,215],[],False),
    ("32","patterned outline",[32],[1014,215,1103,306],[],False),
    ("33","curved line group",[33],[1117,251,1301,349],[54,66,70,72,76],False),
    ("34","patterned outline",[34],[1470,380,1580,446],[104,116],False),
    ("35","open outline",[35],[1458,488,1587,672],[158,192,203,161],False),
    ("36","branched line group",[36],[1322,317,1448,383],[80],False),
    ("37-38","touching motif group",[37,38],[1525,220,1898,588],[41,55,62,150,154,172,187,188,193],True),
    ("39","patterned figure",[39],[1740,330,1936,498],[84,82,85,95,97,98,117,118,119,120,123,124,125,126,131,132,133,134,136,141,144,149,153,157,159,162],False),
    ("40","concentric outline",[40],[2056,428,2195,589],[],False),
    ("42","patterned figure",[42],[1360,62,1647,316],[5,12,19,22,26,40,56,57],False),
    ("43","concentric outline",[43],[1222,24,1367,189],[3,4],False),
    ("44","patterned outline",[44],[362,164,484,267],[23,29],False)
]

def contained(b, rect):
    x,y,w,h=b
    l,t,r,bt=rect
    return l<=x and t<=y and x+w<=r and y+h<=bt

def save_json(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def build(source,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    out.mkdir(parents=True,exist_ok=False)
    rgb=np.array(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(2226,884)
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    initial=((gray<142)&(rgb.max(axis=2).astype(int)-rgb.min(axis=2).astype(int)<45)).astype(np.uint8)
    initial[755:]=0
    n,labels,stats,_=cv2.connectedComponentsWithStats(initial,connectivity=8)
    components={i:{"bbox":list(map(int,stats[i,:4])),"area":int(stats[i,4])} for i in range(1,n)}
    assert len(components)==245, "Component inventory changed"
    excluded={i:k for i,c in components.items() for k,b in LABELS.items() if contained(c["bbox"],b)}
    assert components[199]["bbox"]==[590,578,27,31]
    excluded[199]=22
    annotation=np.isin(labels,list(excluded)).astype(np.uint8)
    digit3=np.zeros_like(initial)
    cv2.fillPoly(digit3,[np.array([[609,398],[633,398],[635,421],[628,429],[620,432],[609,432]],np.int32)],1)
    annotation|=digit3&initial
    retained=initial&~annotation
    owner={}
    records=[]
    preview=np.full_like(rgb,255)
    used=np.zeros_like(initial)
    # Explicitly assigned components take precedence over bounding-region additions.
    for name,kind,nums,rect,ids,touch in GROUPS:
        for i in ids:
            assert i not in excluded and i not in owner
            owner[i]=name
    # Only automatically assign components to one unambiguous region.
    for i,c in components.items():
        if i in excluded or i in owner: continue
        matches=[name for name,kind,nums,rect,ids,touch in GROUPS if contained(c["bbox"],rect)]
        if len(matches)==1:owner[i]=matches[0]
    def add(name,kind,nums,ids,status,touch=False):
        if not ids:return
        mask=np.isin(labels,ids).astype(np.uint8)&retained
        y,x=np.where(mask)
        if len(x)==0:return
        l,t,r,b=int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)
        crop=mask[t:b,l:r]
        path,nc,iou=contour_path(crop,l,t)
        assert iou>=.999999 and path
        assert not (used&mask).any()
        used[:] |= mask
        pixels=int(mask.sum())
        item={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,
              "description":"Source labels "+", ".join(map(str,nums)) if nums else "Unassigned source ink",
              "source_numbers":nums,"status":status,"touching_group":touch,"source_ink":"neutral",
              "bbox":[l,t,r-l,b-t],"path_d":path,"fill_rule":"evenodd",
              "transform":[1,0,0,1,0,0],"component_count":len(ids),"component_ids":ids,
              "contour_count":nc,"raster_pixels":pixels,"contour_replay_iou":iou}
        records.append(item)
        preview[mask.astype(bool)]=[117,83,55] if touch else ([22,22,22] if status=="candidate_element" else [150,150,150])
    for name,kind,nums,rect,ids,touch in GROUPS:
        add("n"+name,kind,nums,sorted(i for i,k in owner.items() if k==name),"candidate_element",touch)
    remaining=sorted(set(components)-set(excluded)-set(owner))
    for i in remaining:
        add(f"unassigned-{i:03}","unclassified",[],[i],"unresolved_stroke")
    assert np.array_equal(used,retained)
    assert not (used&annotation).any()
    assert int(initial.sum())==int(used.sum())+int(annotation.sum())
    assert len({e["element_id"] for e in records})==len(records)
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Ausevik numbered plate, candidate revision")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Ausevik numbered regions",unresolved=False)
    (out/"elements").mkdir()
    for e in records:
        if e["status"]=="candidate_element":
            svg(out/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    Image.fromarray(preview).save(out/"preview.png")
    overlay=rgb.copy()
    overlay[annotation.astype(bool)]=[216,58,65]
    Image.fromarray(overlay).save(out/"excluded-annotation-review.png")
    meta={"scene_id":SID,"source_sha256":SHA,"source_image_url":"https://helleristninger.com/helleristninger.fld/image032c.jpg",
          "site":"Ausevik","country":"NO","reference":"Anders Hagen (1970), numbered plate excerpt",
          "source_width_px":w,"source_height_px":h,"coverage_status":"partial_or_unknown",
          "review_status":"candidate","revision":"ausevik-numbered-001",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),
          "source_numbers":sorted({k for e in records for k in e["source_numbers"]}),
          "excluded_label_components":len(excluded),"excluded_label_pixels":int(annotation.sum()),
          "retained_ink_pixels":int(used.sum()),"input_ink_pixels":int(initial.sum()),
          "note":"Number assignments are visual candidate associations, not individual motif counts. Touching complexes are not split by invented contours. Label 41 is not visible in this excerpt; numbers 17–40 and 42–44 are visible."}
    save_json(out/"elements.json",records)
    save_json(out/"scene.json",meta)
    save_json(out/"MANIFEST.json",{"scene":meta,"files":{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*")) if p.is_file()}})
    print(json.dumps(meta,ensure_ascii=False,indent=2))
    print([(e["description"],e["component_count"],e["raster_pixels"],e["touching_group"]) for e in records if e["status"]=="candidate_element"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.output)
