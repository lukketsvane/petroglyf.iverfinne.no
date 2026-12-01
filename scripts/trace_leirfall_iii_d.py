import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image
from trace_valla_tossene import path_for, exact_runs, svg, raster, iou

ROOT=Path(__file__).resolve().parents[1]
SOURCE="wikimedia_122019451"
SHA="c5df20702a254df065feb54c034a43e0672830ad6cab8c10f1371785c4c7c3ae"
OUT=ROOT/"data/nordic-scene-candidates/LEIRFALL-III-D"/SHA
W,H=2771,2061
GROUPS={"2":[6],"3":[5],"6":[21,23],"7":[27],"8":[45],"9":[49],"13":[86,98],"16":[55],"17":[38],"18":[63,76],"19":[67],"20":[11,13],"21":[15],"22":[24],"23":[30],"24":[35],"25":[52,56],"26":[69],"27":[73],"28":[107,111],"29":[125,137,138,143,145],"30":[148,149],"31":[112],"32":[180,197],"33":[179,181],"34":[196],"35":[208],"36":[225],"38":[292],"39":[284],"40":[309],"41":[305],"42":[322,324],"43":[370],"44":[371],"45":[102,87,92,93],"46":[106],"47":[128,154,156],"48":[117],"49":[127],"50":[131],"51":[151],"52":[134],"53":[150],"54":[170],"57":[207],"58":[226,235],"61":[222],"62":[253,259],"63":[285,288],"65":[157],"67":[203],"68":[209],"69":[233,254],"70":[223],"72":[262],"76":[231],"77":[241],"78":[267],"79":[276],"80":[270],"81":[275],"82":[243],"83":[287],"84":[318],"85":[307],"86":[329],"87":[330],"88":[346],"91":[373],"92":[398],"93":[451],"94":[432,431],"96":[500],"97":[483],"98":[319],"99":[355,362],"100":[406,422],"101":[386],"102":[377,396],"103":[308,314],"104":[366,369],"105":[410],"106":[414],"107":[400],"108":[446],"109":[1],"110":[496],"111":[484],"112":[520,521,528],"113":[531,532,533],"114":[544,545],"115":[543],"116":[546,547],"117":[552],"118":[577,578],"119":[553],"120":[567,579],"121":[581],"122":[580],"123":[610,611],"124":[609],"125":[607],"unlabelled-upper-ring":[7],"unlabelled-upper-boat":[14],"10-11-contact":[36],"12-complex":[59,64,68],"12-adjacent-dots":[62,72,77,78,81],"unlabelled-upper-outline":[43,44],"37-contact":[230,237],"55-complex":[162,166,185,188,190,192,204,206],"56-contact":[195,205],"59-contact":[169,191],"60-complex":[202,221,227],"64-66-contact":[144],"71-contact":[266,278,269],"73-74-contact":[303,306],"75-complex":[411,481,488,508,509,511,514,515],"89-90-contact":[356],"95-contact":[440,497],"unlabelled-midline":[110],"unresolved-central-dot-cluster":[124,126,132,133,142,182,238,261,265,277],"unresolved-right-dot-cluster":[101,176,271,304,357,575,576,617],"unlabelled-lower-arcs":[563,565,571,527]}
ELIGIBLE=set(["2","6","7","8","16","17","19","21","22","23","24","25","26","27","28","30","31","33","34","35","38","39","40","41","43","44","48","49","50","51","52","53","54","57","61","65","67","70","72","76","77","79","80","81","82","83","84","85","86","97","99","101","103","105","106","107","108","109","110","111","115","116","117","118","119","123","125"])

ELIGIBLE.difference_update({"19","33","43","44"})

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        rec=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/rec["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==rec["sha256"]==SHA
    bgr=cv2.imread(str(raw))
    assert bgr.shape[:2]==(H,W)
    im=Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
    dark=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)<150
    n,labels,stats,_=cv2.connectedComponentsWithStats(dark.astype(np.uint8),8)
    ids=[i for group in GROUPS.values() for i in group]
    assert len(ids)==len(set(ids)) and min(ids)>0 and max(ids)<n
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    selected=np.zeros((H,W),bool)
    total=np.zeros((H,W),bool)
    items=[]
    for label,group in GROUPS.items():
        ss=stats[group]
        x,y=ss[:,0].min(),ss[:,1].min()
        bw=(ss[:,0]+ss[:,2]).max()-x
        bh=(ss[:,1]+ss[:,3]).max()-y
        box=list(map(int,(x,y,bw,bh)))
        target=np.isin(labels[y:y+bh,x:x+bw],group)
        for eps in (.55,.25,0.0):
            d=path_for(target,x,y,eps)
            if d:
                rendered=raster(box,d)
                score=iou(target,rendered)
                if score>=.985:break
        else:
            d=exact_runs(target,x,y)
            rendered=raster(box,d)
            score=iou(target,rendered)
            assert score==1.0
        e={"id":"new-leirfall-iii-d-"+label,"source_label":label,"source_components":group,"bbox":box,"d":d,"mask_iou":score,"milestone_eligible_candidate":label in ELIGIBLE,"review_status":"source_label_candidate" if label in ELIGIBLE else "candidate_unresolved_motif_identity"}
        assert not np.any(selected[y:y+bh,x:x+bw]&target)
        selected[y:y+bh,x:x+bw]|=target
        total[y:y+bh,x:x+bw]|=rendered
        items.append(e)
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(box,[e]))
    composition=svg([0,0,W,H],items)
    (OUT/"composition.svg").write_bytes(composition)
    m=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(m,total)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(25,65,230)),(0,0),Image.fromarray(np.where(total,200,0).astype(np.uint8)))
    overlay.thumbnail((1600,1600))
    overlay.save(OUT/"overlay.jpg",quality=94)
    residual=im.copy()
    residual.paste(Image.new("RGB",im.size,(235,80,10)),(0,0),Image.fromarray(np.where(dark&~selected,180,0).astype(np.uint8)))
    residual.thumbnail((1600,1600))
    residual.save(OUT/"residual.jpg",quality=94)
    manifest={k:rec[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","raw_path")}
    manifest.update(width_px=W,height_px=H,coordinate_system="native_source_pixels",review_status="candidate",complete_panel_claim=False,source_threshold=150,scope="Manually selected numbered source regions and explicitly withheld contacts, adjacent dots and unnumbered fragments; printed numbers and scale omitted. Faint marks and missing or ambiguous source-label boundaries unresolved.",elements=items,composition_sha256=hashlib.sha256(composition).hexdigest(),minimum_mask_iou=min(e["mask_iou"] for e in items),composition_mask_iou=iou(total,selected),unassigned_dark_pixels=int((dark&~selected).sum()))
    (OUT/"scene.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    batches=[]
    batch=[]
    for e in items:
        if batch and len(svg([0,0,W,H],batch+[e]))>33000:
            batches.append(batch)
            batch=[]
        batch.append(e)
    if batch:batches.append(batch)
    for i,b in enumerate(batches):
        (OUT/f"import-{i:02d}.svg").write_bytes(svg([0,0,W,H],b))
    print(json.dumps({k:v for k,v in manifest.items() if k!="elements"}))
    print("groups",len(items),"eligible",len(ELIGIBLE),"batches",len(batches),[len(b) for b in batches])
if __name__=="__main__":
    main()
