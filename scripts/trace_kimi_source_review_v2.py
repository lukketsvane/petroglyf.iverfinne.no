import base64
import hashlib
import io
import json
import re
import sqlite3
import sys
import zlib
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

import astra_fleet as a

SOURCES = {
    "16dd8b45fc9f97427635d5727b5a310c8aefc24780491746d3688d34c04dd659": {
        "id": "shfa_134358",
        "groups": [(str(i), [i], "other_motif" if i == 6 else "uncertain") for i in range(3,17)],
        "exclusions": "Printed H and arrow, avsats text, scale and thin rock-ledge contour touching component 6. Detached ink remains provisional source observations, not independent authenticated motifs. Thin contact portions and weak strokes remain uncertain.",
    },
}

def normalize(d):
    toks=re.findall(r"[MLZhv]|[-+]?\d+(?:\.\d+)?",d)
    x=y=sx=sy=0;i=0;out=[]
    def f(v):return str(int(v)) if v==int(v) else str(v)
    while i<len(toks):
        op=toks[i];i+=1
        if op in ("M","L"):
            x,y=float(toks[i]),float(toks[i+1]);i+=2
            if op=="M":sx,sy=x,y
            out.append(op+f(x)+" "+f(y))
        elif op=="h":
            x+=float(toks[i]);i+=1;out.append("L"+f(x)+" "+f(y))
        elif op=="v":
            y+=float(toks[i]);i+=1;out.append("L"+f(x)+" "+f(y))
        elif op=="Z":
            x,y=sx,sy;out.append("Z")
        else:raise ValueError(op)
    return "".join(out)

def encode(obj):
    c=zlib.compressobj(9,wbits=-15)
    data=json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode("ascii")
    return base64.b64encode(c.compress(data)+c.flush()).decode("ascii")

def build(sha,config):
    folder=a.OUT/"jobs"/sha
    job=a.load(folder/"job.json")
    assert job["source_id"]==config["id"] and job["sha256"]==sha
    assert job["source_id"] not in a.claimed(), "Existing source claim"
    with sqlite3.connect(a.ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(job["source_id"],)).fetchone())
    assert not row["quarantined"] and all(row[k]==job[k] for k in ("source_id","sha256","raw_path","source_url","licence","rights_holder","country","width_px","height_px"))
    im=a.read_source(job)
    W,H=im.size
    labels,records=a.labels_for(im)
    assert records==job["components"]
    available={r["component_id"] for r in records}
    chosen=[i for _,g,_ in config["groups"] for i in g]
    assert len(chosen)==len(set(chosen)) and set(chosen)<=available
    out=folder/"source-review-v2"
    out.mkdir(exist_ok=False)
    elements=[]
    total=np.zeros((H,W),bool)
    selected=np.zeros((H,W),bool)
    withheld=0
    for slug,ids,kind in config["groups"]:
        mask=np.isin(labels,ids)
        if config["id"]=="shfa_134358" and ids==[6]:
            opened=cv2.morphologyEx(mask.astype("uint8"),cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
            near=cv2.distanceTransform((opened==0).astype("uint8"),cv2.DIST_L2,5)<=2
            clean=mask & near
            withheld=int(np.count_nonzero(mask & ~clean))
            assert 100 < withheld < int(mask.sum())*.03
            mask=clean
        ys,xs=np.nonzero(mask)
        assert len(xs)>0
        x,y=int(xs.min()),int(ys.min())
        w,h=int(xs.max()+1-x),int(ys.max()+1-y)
        b=[x,y,w,h]
        m=mask[y:y+h,x:x+w]
        d=a.path_for(m,x,y,.35)
        r=a.raster(b,d) if d else np.zeros_like(m)
        score=a.iou(m,r)
        if score<.99:
            d=a.exact_runs(m,x,y);r=a.raster(b,d);score=a.iou(m,r)
        assert score>=.99
        assert not np.any(total[y:y+h,x:x+w]&r)
        total[y:y+h,x:x+w]|=r
        selected|=mask
        elements.append({"id":"new-review-"+sha[:12]+"-"+slug,"source_components":ids,"motif_class":kind,"model_uncertain":True,"bbox":b,"d":d,"mask_iou":score,"review_status":"source_selection_pending_independent_review"})
    comp=a.svg([0,0,W,H],elements)
    actual=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=comp))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(actual,total)
    (out/"composition.svg").write_bytes(comp)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(24,65,230)),(0,0),Image.fromarray(np.where(total,180,0).astype(np.uint8)))
    overlay.thumbnail((1800,1800));overlay.save(out/"overlay.jpg",quality=94)
    meta={k:job[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","raw_path","width_px","height_px")}
    meta.update(count=len(elements),elements=elements,composition_sha256=hashlib.sha256(comp).hexdigest(),excluded_components=sorted(available-set(chosen)),selected_components=sorted(chosen),withheld_contact_pixels=withheld,exclusion_reason=config["exclusions"],review_status="candidate_not_approved",count_toward_milestone=0,minimum_iou=min(e["mask_iou"] for e in elements),composition_iou=a.iou(selected,total),source_model="moonshotai.kimi-k2.5",manual_correction=True)
    a.save(out/"scene.json",meta)
    a.save(out/"meta.json",{k:v for k,v in meta.items() if k!="elements"})
    preview=im.copy();preview.thumbnail((780,780))
    for quality in (70,55,40,25):
        b=io.BytesIO();preview.save(b,format="JPEG",quality=quality,optimize=True)
        if len(b.getvalue())<23000:break
    (out/"preview.b64").write_text(base64.b64encode(b.getvalue()).decode("ascii"),encoding="ascii")
    chunks=[];current=[]
    for e in elements:
        r={"id":e["id"],"d":normalize(e["d"]),"kind":e["motif_class"]}
        if current and len(encode(current+[r]))>28000:
            chunks.append(current);current=[]
        current.append(r)
    if current:chunks.append(current)
    sizes=[]
    for i,chunk in enumerate(chunks,1):
        enc=encode(chunk)
        assert len(enc)<38000
        (out/f"chunk-{i:02d}.b64").write_text(enc,encoding="ascii")
        sizes.append(len(enc))
    return {"source_id":job["source_id"],"sha256":sha,"groups":len(elements),"minimum_iou":meta["minimum_iou"],"composition_iou":meta["composition_iou"],"withheld_contact_pixels":withheld,"chunks":sizes,"preview_chars":(out/"preview.b64").stat().st_size}

if __name__=="__main__":
    for sha,c in SOURCES.items():
        print(json.dumps(build(sha,c),ensure_ascii=True),flush=True)
