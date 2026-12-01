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
SOURCE="shfa_110450"
SHA="b6a8b964c77aba9668c1fdb913358a3dc042b793559269aea4c68f895a302934"
OUT=ROOT/"data/nordic-scene-candidates/TANUM-65-1"/SHA
EXCLUSIONS=[(2650,0,3307,140),(2860,3670,3307,3937)]
W,H=3307,3937

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        s=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/s["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==s["sha256"]==SHA
    im=Image.open(raw).convert("RGB")
    assert im.size==(W,H)
    a=np.asarray(im)
    dark=(cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)<145)&((a.max(axis=2).astype(np.int16)-a.min(axis=2))<60)
    n,labels,stats,_=cv2.connectedComponentsWithStats(dark.astype(np.uint8),8)
    elements=[];excluded=[];small=[]
    total=np.zeros((H,W),bool)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    for k in range(1,n):
        x,y,bw,bh,area=map(int,stats[k])
        b=[x,y,bw,bh]
        if any(x>=x0 and y>=y0 and x+bw<=x1 and y+bh<=y1 for x0,y0,x1,y1 in EXCLUSIONS):
            excluded.append({"source_component":k,"bbox":b,"pixels":area,"reason":"modern_title_or_scale_direction"})
            continue
        if area<20:
            small.append({"source_component":k,"bbox":b,"pixels":area})
            continue
        target=labels[y:y+bh,x:x+bw]==k
        best=None
        for epsilon in (.65,.35,0.0):
            d=path_for(target,x,y,epsilon)
            if not d:continue
            mask=raster(b,d)
            score=iou(target,mask)
            if score>=.985:
                best=(d,mask,score,epsilon,"contour");break
        if best is None:
            d=exact_runs(target,x,y)
            mask=raster(b,d)
            score=iou(target,mask)
            assert score==1.0
            best=(d,mask,score,None,"pixel_runs")
        d,mask,score,epsilon,method=best
        eid=f"new-tanum-65-1-{k:03d}"
        e={"id":eid,"source_component":k,"bbox":b,"source_pixels":area,"d":d,"motif_class":"unclassified_dark_region","review_status":"candidate","geometry_method":method,"epsilon_px":epsilon,"mask_iou":score,"rendered_pixels":int(mask.sum()),"intersection_pixels":int((target&mask).sum())}
        elements.append(e)
        total[y:y+bh,x:x+bw]|=mask
        (OUT/"elements"/(eid+".svg")).write_bytes(svg(b,[e]))
    composition=svg([0,0,W,H],elements)
    (OUT/"composition.svg").write_bytes(composition)
    m=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(m,total)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(18,65,240)),(0,0),Image.fromarray(np.where(total,180,0).astype(np.uint8)))
    overlay.thumbnail((1000,1200))
    overlay.save(OUT/"overlay.jpg",quality=94)
    Image.fromarray(np.where(total,0,255).astype(np.uint8)).resize((840,1000)).save(OUT/"preview.png")
    s2={k:s[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    s2.update(width_px=W,height_px=H,review_status="candidate",complete_panel_claim=False,coordinate_system="native_source_pixels",scope="neutral dark ink; modern title and scale/direction excluded; red documentation lines and small marks unreviewed",threshold_gray=145,channel_spread_lt=60,minimum_component_area=20,exclusion_windows=EXCLUSIONS,excluded_annotations=excluded,unreviewed_small_components=small,elements=elements,composition_sha256=hashlib.sha256(composition).hexdigest(),qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_element_iou":sum(e["intersection_pixels"] for e in elements)/sum(e["source_pixels"]+e["rendered_pixels"]-e["intersection_pixels"] for e in elements)})
    (OUT/"scene.json").write_text(json.dumps(s2,ensure_ascii=False,indent=2),encoding="utf-8")
    chunks=[];batch=[];length=0
    for e in elements:
        item=[e["id"],e["d"]]
        size=len(json.dumps(item,separators=(",",":")))
        assert size<34000,(e["id"],size)
        if batch and length+size>33000:
            chunks.append(batch);batch=[];length=0
        batch.append(item);length+=size
    if batch:chunks.append(batch)
    for i,b in enumerate(chunks,1):
        (OUT/f"figma-part-{i:02d}.json").write_text(json.dumps(b,separators=(",",":")),encoding="utf-8")
    summary={k:s2[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","width_px","height_px","composition_sha256","qa","scope")}
    summary.update(regions=len(elements),excluded_annotations=len(excluded),small_unreviewed=len(small),chunks=len(chunks),svg_bytes=len(composition),element_ids=[e["id"] for e in elements])
    (OUT/"sync-manifest.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="element_ids"},ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
