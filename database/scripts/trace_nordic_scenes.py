import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.sax.saxutils import escape

import cv2
import numpy as np
from PIL import Image



cv2.setNumThreads(1)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/nordic-scene-candidates"
COUNTRIES = ("NO", "SE", "DK", "FI", "IS", "GL", "FO", "AX")


def inventory():
    with sqlite3.connect(ROOT / "data/catalog.sqlite3") as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "WITH covered AS (SELECT DISTINCT t.sha256 FROM source_frames f JOIN sources t ON t.source_id=f.source_id) SELECT s.*, EXISTS(SELECT 1 FROM covered "
            "WHERE covered.sha256=s.sha256) AS has_composition FROM sources s WHERE country IN ("
            + ",".join("?" for _ in COUNTRIES) + ") ORDER BY s.country,s.source_id", COUNTRIES
        ).fetchall()
    records = {}
    for row in rows:
        r = dict(row)
        if not r["sha256"]:
            continue
        raw = ROOT / "helleristninger" / (r["raw_path"] or "")
        r["local_file_available"] = raw.is_file()
        r["status"] = "existing_composition" if r["has_composition"] else "pending"
        if r["quarantined"]:
            r["status"] = "quarantined"
        old = records.get(r["sha256"])
        if not old or (r["local_file_available"] and not old["local_file_available"]):
            records[r["sha256"]] = r
    return list(records.values())


def components(mask):
    h,w=mask.shape
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    minimum=max(8,int(h*w*0.000008))
    eligible=np.zeros(n,dtype=bool)
    eligible[1:]=(stats[1:,4]>=minimum)&~((stats[1:,2]>.95*w)&(stats[1:,3]<.015*h))&~((stats[1:,3]>.95*h)&(stats[1:,2]<.015*w))
    raster=(eligible[labels].astype(np.uint8)*255)
    contours,hierarchy=cv2.findContours(raster,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    paths={}
    if hierarchy is None:
        return [],raster
    hierarchy=hierarchy[0]
    for i,c in enumerate(contours):
        parent=int(hierarchy[i,3])
        outer=contours[parent if parent>=0 else i]
        x,y=map(int,outer[0,0])
        label=int(labels[y,x])
        if not eligible[label]:
            continue
        pts=cv2.approxPolyDP(c,0.35,True).reshape(-1,2)
        if len(pts)>=3:
            paths.setdefault(label,[]).append("M"+" L".join(f"{x},{y}" for x,y in pts)+" Z")
    kept=[{"bbox":list(map(int,stats[label,:4])),"pixel_area":int(stats[label,4]),"d":" ".join(ds)} for label,ds in sorted(paths.items())]
    return kept,raster


def attempt(r):
    try:
        return {"status":"candidate_composition","candidate_fragments":process(r)}
    except Exception as exc:
        return {"status":"manual_review_required","error":str(exc)}


def process(r):
    key = r["sha256"]
    folder = OUT / "plates" / key
    folder.mkdir(parents=True,exist_ok=True)
    target = folder / "elements.json"
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
            if (folder / "composition.svg").exists():
                return existing["fragment_count"]
        except (ValueError, KeyError):
            pass
    raw = ROOT / "helleristninger" / r["raw_path"]
    if hashlib.sha256(raw.read_bytes()).hexdigest() != key:
        raise ValueError("Source checksum mismatch")
    rgb = np.array(Image.open(raw).convert("RGB"))
    h,w = rgb.shape[:2]
    if h*w > 25000000:
        raise ValueError("Source exceeds 25 megapixels; tile review required")
    gray = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    _,mask = cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
    if np.count_nonzero(mask) > mask.size*0.40:
        raise ValueError("Foreground occupies more than 40%; manual polarity/texture review required")
    traces,raster = components(mask)
    for j,t in enumerate(traces,1):
        t.update({"element_id":f"{key[:16]}-{j:05}","status":"candidate_fragment","motif_class":"unclassified"})
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">']
    svg.append(f'<title>{escape(r["site"] or r["source_id"])}</title>')
    svg.extend(f'<path id="{t["element_id"]}" fill="black" fill-rule="evenodd" d="{t["d"]}"/>' for t in traces)
    svg.append('</svg>')
    (folder/"composition.svg").write_text("\n".join(svg),encoding="utf-8")
    cv2.imwrite(str(folder/"mask.png"),raster)
    target.write_text(json.dumps({"source_id":r["source_id"],"source_sha256":key,"source_url":r["source_url"],
                     "country":r["country"],"site":r["site"],"rights_holder":r["rights_holder"],
                     "licence":r["licence"],"licence_url":r["licence_url"],
                     "width_px":w,"height_px":h,"coordinate_system":"source_native_pixels",
                     "review_status":"unreviewed","fragment_count":len(traces),"elements":traces},indent=2),
                     encoding="utf-8")
    return len(traces)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=0)
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    records=inventory()
    pending=[r for r in records if r["status"]=="pending" and r["media_type"]=="bw_tracing" and r["local_file_available"]]
    pending.sort(key=lambda r: (r["country"]=="SE",r["country"],r["source_id"]))
    summary={}
    for country in COUNTRIES:
        subset=[r for r in records if r["country"]==country]
        summary[country]={"sources":len(subset),"existing_compositions":sum(r["status"]=="existing_composition" for r in subset),
                          "pending_drawings":sum(r["status"]=="pending" and r["media_type"]=="bw_tracing" for r in subset),
                          "available_pending_drawings":sum(r in pending for r in subset)}
    print(json.dumps({"coverage":summary}),flush=True)
    if args.limit:
        selected=pending[:args.limit]
        with ProcessPoolExecutor(max_workers=3) as pool:
            for i,(r,result) in enumerate(zip(selected,pool.map(attempt,selected)),1):
                r.update(result)
                if i%50==0:
                    print(f"Processed {i}/{len(selected)}",flush=True)
    for r in pending:
        if r["status"]=="pending":
            target=OUT/"plates"/r["sha256"]/"elements.json"
            if target.is_file() and (target.parent/"composition.svg").is_file():
                r["status"]="candidate_composition"
                r["candidate_fragments"]=json.loads(target.read_text(encoding="utf-8"))["fragment_count"]
    (OUT/"inventory.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    print(json.dumps({"status":dict(Counter(r["status"] for r in records)),
          "new_candidates_by_country":dict(Counter(r["country"] for r in records if r["status"]=="candidate_composition")),
          "candidate_fragments":sum(r.get("candidate_fragments",0) for r in records)}),flush=True)


if __name__=="__main__":
    main()
