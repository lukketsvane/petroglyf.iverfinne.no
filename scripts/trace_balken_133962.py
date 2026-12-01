import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image
from trace_valla_tossene import path_for, exact_runs, raster, iou, svg

ROOT=Path(__file__).resolve().parents[1]
SOURCE="shfa_133962"
SHA="2d4910020ea16c52aaddd6469721e423a46bff08156c4d9e488441744151d651"
OUT=ROOT/"data/nordic-scene-candidates/BALKEN-TANUM-262-1"/SHA
GROUPS=[
("upper-sole-like",[2],False),("upper-crew-complex",[5],False),
("upper-left-boat",[191],True),("upper-left-double-hull",[423],True),
("upper-left-hook",[599],False),("upper-left-open-hull",[723],False),
("upper-left-boat-contact",[1067,1068],False),("upper-left-linked-curve",[744,1043],False),
("upper-right-animal",[161],True),("upper-right-antlered-animal",[170],True),
("upper-right-fragment",[235,266],False),("upper-right-inverted-animal",[356],True),
("upper-right-outline-animal-contact",[426,406],False),
("upper-right-comb-complex",[515,536,563],False),
("upper-right-upright-fragment",[559],False),("upper-right-animal-small",[560],True),
("upper-right-arc",[583],False),("upper-right-boat",[721],True),
("left-animal",[2402],True),("central-small-arc",[2748],False),
("central-boat-contact",[3026],False),("central-human-contact",[3225],False),
("left-hook",[3267],False),("central-wheel-contact",[3329],False),("left-angle",[3468],False),
("far-right-figure",[4312],False),("far-right-hook",[5540],False),
("lower-left-outline-fragment",[5615],False),("lower-central-animal-contact",[5755],False),
("lower-central-small-fragment",[5756],False),("right-tall-human",[5771],True),
("right-boat",[5774],True),("right-human",[6175],True),
("central-ladder-like",[6399],False),("far-right-angle",[6468],False),("far-right-arc",[6500],False),
("central-upright",[6542],True),("left-small-hook",[6570],False),("central-short-curve",[6577],False),
("right-diagonal-contact",[6647,6778],False),("large-central-boat",[6726],True),
("right-ring-line-contact",[6779,7053],False),("right-thin-human",[6809],False),("right-small-human",[6813],False),
("central-animal-contact",[6933,7227],False),("central-short-line",[6980],False),
("left-sole-outline",[6981],True),("left-sole-contact",[7073,7245],False),("right-standing-human",[7084],True),
("central-overlapping-boats",[7185],False),("left-large-boat-contact",[7217],False),
("far-right-small-boat",[7404],True),("central-lower-animal",[7483],True),
("left-ring-outline",[7523],True),("central-detached-region",[7527],False),
("central-ring-outline",[7585],True),("left-upright-mark",[7595],False),
("right-boat-fragment",[7606],False),("left-upright-fragment",[7611],False),
("central-small-boat",[7623],True),("central-vertical-mark",[7651],False),
("central-hook",[7652],False),("central-curve",[7667],False),
("lower-diagonal-contact",[7673],False),("left-small-human",[7680],False),
("left-lower-boat",[7691],True),("central-small-animal",[7705],True),
("large-lower-boat",[7707],True),("left-bottom-boat",[7739],True),
("left-horizontal-line",[7752],False),("lower-curve",[7759],False),
("lower-right-boat",[7764],True),("lower-spiral-pair",[7796],True),
("left-arc",[7811],False),("lower-left-sole-pair",[7835],False),("lower-hook",[7890],False),
("lower-left-human-contact",[7905],False),("lower-left-boat",[7925],True),
("far-lower-right-contact",[7933],False),("lower-right-sole-pair",[7950],False),
("lower-left-human",[7956],True),("lower-center-loop",[7958],False),
("lower-small-boat",[8010],True),("lower-animal",[8024],True),
("lower-right-curve",[8045],False),("lower-upright-human",[8051],True),
("lower-right-human",[8056],True),("lower-right-hook",[8076],False),
("lower-small-mark-a",[8083],False),("lower-small-boat-right",[8084],True),("lower-small-mark-b",[8085],False),
("lower-detached-mark",[8088],False),("bottom-overlapping-boats",[8102],False)
]

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/row["raw_path"]
    assert row["sha256"]==SHA==hashlib.sha256(raw.read_bytes()).hexdigest()
    assert row["licence"]=="CC BY 4.0" and row["country"]=="SE"
    im=Image.open(raw).convert("RGB")
    w,h=im.size
    assert (w,h)==(5233,3888)==(row["width_px"],row["height_px"])
    gray=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2GRAY)
    mask=gray<110
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    ids=[i for _,group,_ in GROUPS for i in group]
    assert len(ids)==len(set(ids)) and min(ids)>0 and max(ids)<n
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    elements=[]
    total=np.zeros((h,w),bool)
    selected=np.zeros((h,w),bool)
    for name,group,eligible in GROUPS:
        boxes=[stats[i] for i in group]
        x=min(int(b[0]) for b in boxes);y=min(int(b[1]) for b in boxes)
        bw=max(int(b[0]+b[2]) for b in boxes)-x;bh=max(int(b[1]+b[3]) for b in boxes)-y
        box=[x,y,bw,bh]
        target=np.isin(labels[y:y+bh,x:x+bw],group)
        for eps in (1,.65,.35,0):
            d=path_for(target,x,y,eps)
            if not d:continue
            m=raster(box,d);score=iou(target,m)
            if score>=.985:break
        else:
            d=exact_runs(target,x,y);m=raster(box,d);score=iou(target,m)
            assert score==1
        e={"id":"new-balken-133962-"+name,"source_components":group,"bbox":box,"d":d,"mask_iou":score,"eligible_provisional":eligible,"review_status":"candidate" if eligible else "candidate_unresolved_motif_identity"}
        elements.append(e)
        assert not np.any(selected[y:y+bh,x:x+bw]&target)
        total[y:y+bh,x:x+bw]|=m
        selected[y:y+bh,x:x+bw]|=target
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(box,[e]))
    composition=svg([0,0,w,h],elements)
    (OUT/"composition.svg").write_bytes(composition)
    actual=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(actual,total)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(24,65,230)),(0,0),Image.fromarray(np.where(total,210,0).astype(np.uint8)))
    overlay.thumbnail((1600,1600));overlay.save(OUT/"overlay.jpg",quality=95)
    residual=im.copy();residual.paste(Image.new("RGB",im.size,(238,103,25)),(0,0),Image.fromarray(np.where(mask&~selected,180,0).astype(np.uint8)));residual.thumbnail((1600,1600));residual.save(OUT/"residual.jpg",quality=95)
    batches=[];batch=[]
    for e in elements:
        if batch and len(svg([0,0,w,h],batch+[e]))>36000:batches.append(batch);batch=[]
        batch.append(e)
    if batch:batches.append(batch)
    for i,b in enumerate(batches):
        (OUT/f"import-{i:02d}.svg").write_bytes(svg([0,0,w,h],b))
    m={k:row[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","raw_path")}
    m.update(width_px=w,height_px=h,selected_components=len(ids),groups=len(elements),scope="Manually selected dark components of archival tracing; stippled rock texture, unselected small marks, faint contacts and uncertain boundaries withheld. Composite contacts are preserved but not credited. No completeness claim.",threshold_gray=110,review_status="pending_figma_sync",elements=elements,minimum_element_iou=min(e["mask_iou"] for e in elements),composition_mask_iou=iou(total,selected),composition_sha256=hashlib.sha256(composition).hexdigest(),unassigned_dark_pixels=int((mask&~selected).sum()),batches=[len(b) for b in batches])
    (OUT/"scene.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in m.items() if k!="elements"},ensure_ascii=True),flush=True)
    print("eligible",sum(e["eligible_provisional"] for e in elements),"batch bytes",[len(svg([0,0,w,h],b)) for b in batches],flush=True)

if __name__=="__main__":
    main()
