import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import numpy as np
from PIL import Image
from astra_fleet import labels_for
from trace_valla_tossene import path_for, exact_runs, raster, iou, svg

ROOT=Path(__file__).resolve().parents[1]
SOURCE="shfa_134311"
SHA="221f78be730daf6f1b5502fc4a6624a914e10a1d12781e6f166a44bd3c378b3e"
PILOT=ROOT/"data/astra-fleet/jobs"/SHA
OUT=ROOT/"data/nordic-scene-candidates/BAK-VEHAMMAREN-2-13B"/SHA
GROUPS={
    "20-partial-outline":[2,6],
    "21-lower-complex":[13,15,16,17,18,19,20,23,24,25],
    "central-linear-complex":[3,4,5,7,8,9,12],
    "22-edge-complex":[1,14],
}
EXCLUDED={10,11,21,22,26,27,28,29,30,31}

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE,)).fetchone())
    original=ROOT/"helleristninger"/row["raw_path"]
    assert row["sha256"]==SHA==hashlib.sha256(original.read_bytes()).hexdigest()
    assert row["licence"]=="CC BY 4.0" and row["country"]=="NO"
    job=json.loads((PILOT/"job.json").read_text(encoding="utf-8-sig"))
    assert all(job[k]==row[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","raw_path","width_px","height_px"))
    im=Image.open(original).convert("RGB")
    w,h=im.size
    assert (w,h)==(1976,1200)==(row["width_px"],row["height_px"])
    labels,records=labels_for(im)
    assert records==job["components"]
    byid={r["component_id"]:r for r in records}
    ids=[i for g in GROUPS.values() for i in g]
    assert len(ids)==len(set(ids)) and not set(ids)&EXCLUDED
    assert set(ids)|EXCLUDED==set(byid)
    OUT.mkdir(parents=True,exist_ok=True)
    elements=[]
    total=np.zeros((h,w),bool)
    selected=np.zeros((h,w),bool)
    for name,group in GROUPS.items():
        boxes=[byid[i]["bbox"] for i in group]
        x=min(b[0] for b in boxes);y=min(b[1] for b in boxes)
        bw=max(b[0]+b[2] for b in boxes)-x;bh=max(b[1]+b[3] for b in boxes)-y
        b=[x,y,bw,bh]
        target=np.isin(labels[y:y+bh,x:x+bw],group)
        d=path_for(target,x,y,.35)
        m=raster(b,d) if d else np.zeros_like(target)
        score=iou(target,m)
        if score<.99:
            d=exact_runs(target,x,y);m=raster(b,d);score=iou(target,m)
        assert score>=.99
        item={"id":"new-bak-134311-"+name,"source_components":group,"bbox":b,"d":d,"mask_iou":score,"review_status":"candidate_unresolved_motif_identity"}
        elements.append(item)
        assert not np.any(total[y:y+bh,x:x+bw]&m)
        total[y:y+bh,x:x+bw]|=m
        selected[y:y+bh,x:x+bw]|=target
    composition=svg([0,0,w,h],elements)
    (OUT/"composition.svg").write_bytes(composition)
    actual=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(actual,total)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(24,65,230)),(0,0),Image.fromarray(np.where(total,180,0).astype(np.uint8)))
    overlay.thumbnail((1800,1800))
    overlay.save(OUT/"overlay.jpg",quality=95)
    batches=[]
    batch=[]
    for e in elements:
        if batch and len(svg([0,0,w,h],batch+[e]))>35000:
            batches.append(batch);batch=[]
        batch.append(e)
    if batch:batches.append(batch)
    for i,b in enumerate(batches):
        (OUT/f"import-{i:02d}.svg").write_bytes(svg([0,0,w,h],b))
    m={k:row[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","raw_path")}
    m.update(width_px=w,height_px=h,source_components=len(records),selected_components=len(ids),excluded_components=sorted(EXCLUDED),exclusion_reason="Printed labels 20, 21, 22, 0, 1 m and scale bar",scope="Selected dark ink in four provisional spatial groups; cropped motifs and ambiguous contacts remain unresolved. No inferred complete animals or humans.",elements=elements,review_status="candidate_not_approved",count_toward_milestone=0,minimum_element_iou=min(e["mask_iou"] for e in elements),composition_mask_iou=iou(total,selected),composition_sha256=hashlib.sha256(composition).hexdigest(),batches=[len(b) for b in batches])
    (OUT/"scene.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in m.items() if k!="elements"},ensure_ascii=True),flush=True)

if __name__=="__main__":
    main()
