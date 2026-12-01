import sys, hashlib, json, sqlite3, io
from pathlib import Path
import numpy as np
from PIL import Image
import cairosvg
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from astra_fleet import labels_for
from trace_valla_tossene import path_for, exact_runs, raster, iou, svg
SOURCE="shfa_134252"
SHA="23494e0c6071e7964a0901a32d3c2e3d822b505fdf0cfc42b36270c5631227bc"
OUT=ROOT/"data/nordic-scene-candidates/VEHAMMAREN-1-1E-44"/SHA
with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
    db.row_factory=sqlite3.Row
    rec=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
raw=ROOT/"helleristninger"/rec["raw_path"]
assert hashlib.sha256(raw.read_bytes()).hexdigest()==rec["sha256"]==SHA
im=Image.open(raw).convert("RGB")
w,h=im.size
assert (w,h)==(3926,3084)
job=json.loads((ROOT/"data/astra-fleet/jobs"/SHA/"job.json").read_text(encoding="utf-8-sig"))
assert all(rec[k]==job[k] for k in ("source_id","sha256","site","raw_path","licence","rights_holder"))
labels,records=labels_for(im)
assert records==job["components"]
excluded={19,122,131,132,133,134}
keep=[r for r in records if r["component_id"] not in excluded]
OUT.mkdir(parents=True,exist_ok=True)
parts=[]
target=np.zeros((h,w),bool)
rendered=np.zeros((h,w),bool)
for r in keep:
    x,y,bw,bh=r["bbox"]
    box=r["bbox"]
    m=labels[y:y+bh,x:x+bw]==r["component_id"]
    for eps in (0.65,0.35,0.0):
        d=path_for(m,x,y,eps)
        if d:
            a=raster(box,d)
            if iou(m,a)>=.985:break
    else:
        d=exact_runs(m,x,y)
        a=raster(box,d)
    assert iou(m,a)>=.985
    target[y:y+bh,x:x+bw]|=m
    rendered[y:y+bh,x:x+bw]|=a
    parts.append({"id":"part-"+str(r["component_id"]),"d":d,"iou":iou(m,a)})
item={"id":"new-shfa-134252-animal-44","d":"".join(x["d"] for x in parts)}
composition=svg([0,0,w,h],[item])
full=raster([0,0,w,h],item["d"]); print("union difference",int(np.count_nonzero(full!=rendered))); assert iou(full,target)>=.985; rendered=full
(OUT/"composition.svg").write_bytes(composition)
overlay=im.copy()
overlay.paste(Image.new("RGB",im.size,(25,65,230)),(0,0),Image.fromarray(np.where(rendered,190,0).astype(np.uint8)))
overlay.thumbnail((1200,1200))
overlay.save(OUT/"overlay.jpg",quality=90)
preview=im.copy()
preview.thumbnail((650,650))
preview.save(OUT/"reference.jpg",quality=65)
manifest={"source_id":SOURCE,"source_sha256":SHA,"native_width":w,"native_height":h,"candidate_id":item["id"],"component_ids":[r["component_id"] for r in keep],"excluded_annotations":[131,132,133,134],"withheld_incidental_ink":[19,122],"source_mask_iou":iou(target,rendered),"min_component_iou":min(x["iou"] for x in parts),"composition_sha256":hashlib.sha256(composition).hexdigest(),"review_status":"pending_figma_sync","scope":"One animal-like composite with interior markings; preserve gaps, do not count parts separately. Two isolated specks withheld; printed scale excluded. Motif touches top edge, cross-source identity not established."}
(OUT/"review.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")
chunks=[]; batch=[]
for a in parts:
    if batch and len(svg([0,0,w,h],batch+[a]))>28000:
        chunks.append(batch);batch=[]
    batch.append(a)
if batch:chunks.append(batch)
for i,b in enumerate(chunks):
    (OUT/f"import-{i:02d}.svg").write_bytes(svg([0,0,w,h],b))
print(json.dumps({"review":manifest,"chunks":[len(svg([0,0,w,h],b)) for b in chunks],"maxpart":max(len(x["d"]) for x in parts)},ensure_ascii=True))
