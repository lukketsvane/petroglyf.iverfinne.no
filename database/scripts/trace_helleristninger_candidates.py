import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/helleristninger-com"
OUT = SOURCE / "candidates"
SOURCE_KINDS = {'image010c.jpg': 'graphic_plate', 'image011e.jpg': 'graphic_plate', 'image018e.jpg': 'graphic_plate', 'image024f.jpg': 'graphic_plate', 'image025h.jpg': 'graphic_plate', 'image026.jpg': 'graphic_plate', 'image027b.jpg': 'graphic_plate', 'image028i.jpg': 'graphic_plate', 'image029m.jpg': 'graphic_plate', 'image030b.jpg': 'graphic_plate', 'image031b.jpg': 'graphic_plate', 'image032c.jpg': 'graphic_plate', 'image033d.jpg': 'graphic_plate', 'image034.jpg': 'graphic_plate', 'image037k.jpg': 'graphic_plate', 'image038g.jpg': 'graphic_plate', 'image045.jpg': 'graphic_plate', 'image051.jpg': 'graphic_plate', 'image052.jpg': 'graphic_plate', 'image053.jpg': 'graphic_plate', 'image054.jpg': 'graphic_plate', 'image055.jpg': 'graphic_plate', 'image056.jpg': 'graphic_plate', 'image057.jpg': 'graphic_plate', 'image058c.jpg': 'graphic_plate', 'image076b.jpg': 'graphic_plate', 'image078b.jpg': 'graphic_plate', 'image079.jpg': 'graphic_plate', 'image085.jpg': 'graphic_plate', 'image099b.jpg': 'graphic_plate', 'image103.jpg': 'graphic_plate', 'image109.jpg': 'graphic_plate', 'image114b.jpg': 'graphic_plate', 'image115.jpg': 'graphic_plate', 'image116.jpg': 'graphic_plate', 'image117.jpg': 'graphic_plate', 'image118.jpg': 'graphic_plate', 'image119.jpg': 'graphic_plate', 'image120b.jpg': 'graphic_plate', 'image124.jpg': 'graphic_plate', 'image125b.jpg': 'graphic_plate', 'image126.jpg': 'graphic_plate', 'image127.jpg': 'graphic_plate', 'image135d.jpg': 'graphic_plate', 'image137.jpg': 'graphic_plate', 'image005ai.png': 'context_only', 'image013c.jpg': 'context_only', 'image040l.jpg': 'context_only', 'image041f.jpg': 'context_only', 'image059j.jpg': 'context_only', 'image072c.jpg': 'context_only', 'image075c.jpg': 'context_only', 'image077.jpg': 'context_only', 'image081c.jpg': 'context_only', 'image083b.jpg': 'context_only', 'image093.jpg': 'context_only', 'image097.jpg': 'context_only', 'image101.jpg': 'context_only', 'image104.jpg': 'context_only', 'image105.jpg': 'context_only', 'image106c.jpg': 'context_only', 'image110.jpg': 'context_only', 'image111.jpg': 'context_only', 'image112.jpg': 'context_only', 'image113.jpg': 'context_only', 'image136.jpg': 'context_only', 'image138.jpg': 'context_only', 'image139.jpg': 'context_only', 'image007g.png': 'mixed_media', 'image016b.jpg': 'mixed_media', 'image022n.jpg': 'mixed_media', 'image047c.jpg': 'mixed_media', 'image071d.jpg': 'mixed_media', 'image073.jpg': 'mixed_media', 'image084d.jpg': 'mixed_media', 'image098.jpg': 'mixed_media', 'image108.jpg': 'mixed_media', 'image123.jpg': 'mixed_media', 'image131.jpg': 'mixed_media', 'image020.jpg': 'photograph', 'image048.jpg': 'photograph', 'image049.jpg': 'photograph', 'image050.jpg': 'photograph', 'image064.jpg': 'photograph', 'image065.jpg': 'photograph', 'image069c.jpg': 'photograph', 'image100b.jpg': 'photograph', 'image122.jpg': 'photograph', 'image128.jpg': 'photograph', 'image129d.jpg': 'photograph', 'image130.jpg': 'photograph', 'image133.jpg': 'photograph', 'image134.jpg': 'photograph'}
PILOT_EXCLUSIONS = {
    "image030b.jpg": [(0.855,0.230,1,0.292),(0.670,0.336,0.835,0.369),
                     (0.399,0.575,0.536,0.633),(0.807,0.749,1,0.842),
                     (0.667,0.919,1,1)],
    "image126.jpg": [(0,0,1,0.012),(0,0.992,1,1),(0.993,0,1,1),
                    (0.100,0.012,0.108,0.434)]
}


def masks(rgb, name):
    h, w = rgb.shape[:2]
    r,g,b = rgb.astype(np.int16).transpose(2,0,1)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    dark = (gray < 192) & ((np.maximum.reduce([r,g,b])-np.minimum.reduce([r,g,b])) < 52)
    blue = (b-r > 35) & (b-g > 25) & (b > 70) & (r < 155)
    for x1,y1,x2,y2 in PILOT_EXCLUSIONS.get(name, []):
        dark[round(y1*h):round(y2*h),round(x1*w):round(x2*w)] = False
        blue[round(y1*h):round(y2*h),round(x1*w):round(x2*w)] = False
    return {"dark": dark.astype(np.uint8)*255, "blue": blue.astype(np.uint8)*255}


def components(mask):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    h,w = mask.shape
    min_area = max(8, int(h*w*0.000008))
    kept = []
    raster = np.zeros_like(mask)
    for i in range(1,n):
        x,y,bw,bh,area = map(int, stats[i])
        if area < min_area:
            continue
        if (bw > 0.95*w and bh < 0.015*h) or (bh > 0.95*h and bw < 0.015*w):
            continue
        region = (labels[y:y+bh,x:x+bw] == i).astype(np.uint8)*255
        contours, hierarchy = cv2.findContours(region,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE,offset=(x,y))
        if not contours:
            continue
        paths = []
        for c in contours:
            pts = cv2.approxPolyDP(c,0.35,True).reshape(-1,2)
            if len(pts)<3:
                continue
            paths.append("M"+" L".join(f"{px},{py}" for px,py in pts)+" Z")
        if not paths:
            continue
        raster[y:y+bh,x:x+bw] |= region
        kept.append({"bbox":[x,y,bw,bh],"pixel_area":area,"d":" ".join(paths)})
    return kept,raster


def process(record):
    name = record["url"].rsplit("/",1)[-1]
    kind = SOURCE_KINDS.get(name, "unreviewed_media")
    result = {"source_url":record["url"],"source_sha256":record.get("sha256"),
              "source_kind":kind,"review_status":"unreviewed","scene_status":"not_reconstructed"}
    if kind != "graphic_plate":
        return result
    rgb = np.array(Image.open(SOURCE / record["file"]).convert("RGB"))
    h,w = rgb.shape[:2]
    groups = []
    combined = np.zeros((h,w),np.uint8)
    for layer,mask in masks(rgb,name).items():
        traces,raster = components(mask)
        combined |= raster
        for j,t in enumerate(traces,1):
            t.update({"element_id":f"{record['sha256'][:16]}-{layer}-{j:05}",
                      "source_layer":layer,"status":"candidate_fragment","motif_class":"unclassified"})
            groups.append(t)
    key = record["sha256"][:16]
    folder = OUT / key
    folder.mkdir(parents=True,exist_ok=True)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" fill-rule="evenodd">']
    svg.extend(f'<path id="{t["element_id"]}" fill="black" d="{t["d"]}"/>' for t in groups)
    svg.append('</svg>')
    (folder/"composition.svg").write_text("\n".join(svg),encoding="utf-8")
    for t in groups:
        x,y,bw,bh=t["bbox"]
        (folder/(t["element_id"]+".svg")).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {bw} {bh}"><path fill-rule="evenodd" d="{t["d"]}"/></svg>',encoding="utf-8")
    cv2.imwrite(str(folder/"mask.png"),combined)
    result.update({"width_px":w,"height_px":h,"scene_status":"candidate_composition",
                   "coordinate_system":"source_native_pixels","fragments":len(groups),
                   "composition":f"{key}/composition.svg","manual_exclusion_regions":PILOT_EXCLUSIONS.get(name,[]),
                   "elements":groups})
    (folder/"elements.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    result.pop("elements")
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    inventory = json.loads((SOURCE/"inventory.json").read_text(encoding="utf-8"))
    records = [process(r) for r in inventory["images"]]
    (OUT/"manifest.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    from collections import Counter
    print(json.dumps({"source_kinds":dict(Counter(r["source_kind"] for r in records)),
                      "candidate_compositions":sum(r["scene_status"]=="candidate_composition" for r in records),
                      "candidate_fragments":sum(r.get("fragments",0) for r in records),
                      "reviewed_scenes":0}))


if __name__=="__main__":
    main()
