import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from reconstruct import contour_path, svg
from verify_bogge_figma_export import svg as render_svg, mask, iou

SHA="3ad2e1e7fd053943c7634e553faf241eece531acea68419b82fa00e197612486"
SID="hs-"+SHA[:24]
LABELS=[(90,637,107,661),(379,637,400,663),(337,524,357,550),(321,721,338,743),(465,437,485,459),(566,485,587,509),(759,386,779,410),(891,332,914,357),(990,253,1009,278),(1027,353,1058,379),(1189,85,1210,106),(1206,286,1241,311),(1070,550,1103,577),(1275,325,1306,350)]
EDITORIAL=[(69,95,825,190),(510,684,1360,814),(355,823,1060,856),(1210,535,1355,582)]
GROUPS=[
 ("n04","human-like figure",[4],(290,660,322,738),False),
 ("n01","animal outline",[1],(15,520,186,677),True),
 ("n02","patterned animal",[2],(196,565,382,714),True),
 ("n03","animal fragment",[3],(235,477,335,578),False),
 ("n05","patterned animal",[5],(353,298,570,475),True),
 ("n07","open animal outline",[7],(706,311,826,383),False),
 ("n08-11","touching motif group",[8,9,10,11],(833,40,1198,354),False),
 ("n12","patterned animal outline",[12],(1158,191,1288,284),True),
 ("n13","patterned animal",[13],(970,469,1150,579),True),
 ("n14","uncertain figure",[14],(1280,241,1372,323),False),
]
def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def build(source,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    rgb=np.asarray(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(1402,918)
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    initial=(gray<195).astype(np.uint8)
    n,labels,stats,_=cv2.connectedComponentsWithStats(initial,connectivity=8)
    def inside(b,rect):
        x,y,bw,bh,_=map(int,b)
        return x>=rect[0] and y>=rect[1] and x+bw<=rect[2] and y+bh<=rect[3]
    excluded={i for i in range(1,n) if any(inside(stats[i],r) for r in LABELS+EDITORIAL)}
    owner={}
    for name,kind,nums,rect,eligible in GROUPS:
        for i in range(1,n):
            if i not in excluded and i not in owner and inside(stats[i],rect):
                owner[i]=name
    retained=initial&~np.isin(labels,list(excluded)).astype(np.uint8)
    used=np.zeros_like(initial)
    records=[]
    preview=np.full_like(rgb,255)
    out.mkdir(parents=True,exist_ok=False)
    (out/"elements").mkdir()
    def add(name,kind,nums,ids,eligible,status):
        m=np.isin(labels,ids).astype(np.uint8)&retained
        ys,xs=np.where(m)
        assert len(xs),(name,ids)
        x,y,rr,bb=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
        path,nc,score=contour_path(m[y:bb,x:rr],x,y)
        assert path and score>=.999999 and not np.any(used&m)
        used[:]|=m
        touch=kind=="touching motif group"
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,"description":name+" "+kind,"source_numbers":nums,"status":status,"source_ink":"neutral","touching_group":touch,"eligible_for_milestone":eligible,"bbox":[x,y,rr-x,bb-y],"path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],"component_ids":ids,"component_count":len(ids),"contour_count":nc,"raster_pixels":int(m.sum()),"contour_replay_iou":score}
        fill="#969696" if status=="unresolved_stroke" else "#755337" if touch else "#161616"
        e["source_mask_iou"]=iou(mask(render_svg([(e["element_id"],path,fill)],e["bbox"])),m[y:bb,x:rr].astype(bool))
        if status=="candidate_element":assert e["source_mask_iou"]>=.95,(name,e["source_mask_iou"])
        records.append(e)
        preview[m.astype(bool)]=[150,150,150] if status=="unresolved_stroke" else [117,83,55] if touch else [22,22,22]
    for name,kind,nums,rect,eligible in GROUPS:
        add(name,kind,nums,sorted(i for i,k in owner.items() if k==name),eligible,"candidate_element")
    # The faint dotted region near label 6 and remaining marks are not counted.
    remaining=set(range(1,n))-excluded-set(owner)
    buckets={}
    for i in sorted(remaining):
        x,y,bw,bh,_=map(int,stats[i])
        key=(int((x+bw/2)//350),int((y+bh/2)//300))
        buckets.setdefault(key,[]).append(i)
    for (x,y),ids in sorted(buckets.items()):
        add(f"review-{x}-{y}","unclassified",[],ids,False,"unresolved_stroke")
    assert np.array_equal(used,retained)
    box=f"0 0 {w} {h}"
    svg(out/"scene.svg",box,records,"Ekeberg numbered source composition")
    svg(out/"candidate.svg",box,records,"Ekeberg candidate regions",unresolved=False)
    for e in records:
        if e["status"]=="candidate_element":
            svg(out/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    Image.fromarray(preview).save(out/"preview.png")
    removed=initial&~used
    overlay=rgb.copy()
    overlay[removed.astype(bool)]=[218,45,55]
    Image.fromarray(overlay).save(out/"annotation-review.png")
    score=iou(mask((out/"scene.svg").read_bytes()),used.astype(bool))
    assert score>=.95,score
    meta={"scene_id":SID,"site":"Ekeberg, Oslo","country":"NO","source_sha256":SHA,"source_image_url":"https://helleristninger.com/helleristninger.fld/image076b.jpg","reference":"Egil Mikkelsen (1977), source drawing reproduced with editorial recolouring","source_width_px":w,"source_height_px":h,"revision":"ekeberg-numbered-001","coverage_status":"partial_or_unknown","review_status":"candidate","candidate_elements":sum(r["status"]=="candidate_element" for r in records),"unresolved_strokes":sum(r["component_count"] for r in records if r["status"]=="unresolved_stroke"),"unresolved_vector_groups":sum(r["status"]=="unresolved_stroke" for r in records),"touching_groups":sum(r["touching_group"] for r in records),"eligible_ids":[r["element_id"] for r in records if r["eligible_for_milestone"]],"source_numbers":sorted({k for r in records for k in r["source_numbers"]}),"excluded_components":len(excluded),"excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),"render_iou":score,"minimum_candidate_mask_iou":min(r["source_mask_iou"] for r in records if r["status"]=="candidate_element"),"note":"Native source ink regrouped by printed-number regions; modern printed labels and scale excluded. Region 6 and unassigned marks retained for review. No speculative attribution or dating adopted. The contact complex 8–11 is not counted as separate motifs."}
    save(out/"elements.json",records)
    save(out/"scene.json",meta)
    save(out/"MANIFEST.json",{"scene":meta,"files":{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*")) if p.is_file()}})
    print(json.dumps(meta,ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.output)
