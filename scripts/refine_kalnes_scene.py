import io
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_kalnes_scene import ROOT, OUT, SOURCE_ID, MOTIFS, NS

def render(path):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(url=str(path)))).convert("RGBA"))[:,:,3]>127

def run():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        r=dict(db.execute("select * from sources where source_id=?",(SOURCE_ID,)).fetchone())
    folder=OUT/r["sha256"]
    source=Image.open(ROOT/"helleristninger"/r["raw_path"]).convert("RGB")
    w,h=source.size
    gray=cv2.cvtColor(np.asarray(source),cv2.COLOR_RGB2GRAY)
    blurred=cv2.GaussianBlur(gray,(0,0),2)
    background=cv2.GaussianBlur(gray,(0,0),19)
    contrast=blurred.astype(np.float32)-background.astype(np.float32)
    masks=[]
    original=[]
    for name,kind,_ in MOTIFS:
        mask=render(folder/(name+".svg"))
        original.append(mask)
        dist=cv2.distanceTransform((~mask).astype(np.uint8),cv2.DIST_L2,5)
        region=(dist<=11)&(contrast>3)&(blurred>175)
        core=cv2.erode(mask.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
        candidate=(region|core).astype(np.uint8)
        candidate=cv2.morphologyEx(candidate,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
        n,labels,stats,_=cv2.connectedComponentsWithStats(candidate,8)
        keep=np.unique(labels[core])
        keep=keep[keep!=0]
        candidate=np.isin(labels,keep)
        masks.append(candidate)
    composite=np.zeros((h,w),bool)
    refined=folder/"source-guided"
    refined.mkdir(exist_ok=True)
    root=ET.Element("svg",xmlns=NS,viewBox=f"0 0 {w} {h}")
    results=[]
    for (name,kind,_),mask,base in zip(MOTIFS,masks,original):
        paths=[]
        for y,row in enumerate(mask):
            edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
            for x1,x2 in zip(edges[::2],edges[1::2]):
                paths.append(f"M{x1} {y}h{x2-x1}v1h{x1-x2}Z")
        path=" ".join(paths)
        node=ET.SubElement(root,"path",id=name,d=path)
        element=ET.Element("svg",xmlns=NS,viewBox=f"0 0 {w} {h}")
        element.append(node)
        target=refined/(name+".svg")
        ET.ElementTree(element).write(target,encoding="utf-8")
        assert np.array_equal(render(target),mask)
        composite|=mask
        results.append({"id":name,"motif_class":kind,"method":"source contrast constrained by manual trace","mask_pixels":int(mask.sum()),"manual_mask_iou":float((mask&base).sum()/max(1,(mask|base).sum()))})
    target=refined/"composition.svg"
    ET.ElementTree(root).write(target,encoding="utf-8")
    assert np.array_equal(render(target),composite)
    Image.fromarray(np.where(composite,0,255).astype(np.uint8)).save(refined/"preview.png")
    overlay=source.copy()
    overlay.paste(Image.new("RGB",source.size,(25,70,240)),(0,0),Image.fromarray(np.where(composite,150,0).astype(np.uint8)))
    overlay.save(refined/"overlay.jpg",quality=94)
    (refined/"manifest.json").write_text(json.dumps({"source_id":SOURCE_ID,"source_sha256":r["sha256"],"status":"candidate","review_status":"unreviewed","geometry_note":"The mask is constrained by the manually estimated centerlines; it does not independently establish groove boundaries.","raster_iou":1.0,"elements":results},indent=2),encoding="utf-8")
    print(json.dumps({"elements":len(results),"raster_iou":1.0,"manual_mask_iou_min":min(x["manual_mask_iou"] for x in results)}),flush=True)

if __name__=="__main__":
    run()
