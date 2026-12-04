import hashlib
import io
import json
import sqlite3
from pathlib import Path
from xml.sax.saxutils import quoteattr

import cairosvg
import cv2
import numpy as np
from PIL import Image
from skimage.measure import find_contours

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "shfa_110668"
EXPECTED_SHA = "8e9665770efa2d29951f91938155dd01948db0b7f118725161e91669f7afece8"
OUT = ROOT / "data/nordic-scene-candidates/VALLA-23-1-A" / EXPECTED_SHA
EXCLUSIONS = [(0, 0, 1100, 250), (3150, 5300, 4600, 5813)]
ROUND = {22,26,32,36,38,40,41,42,43,45,46,48,49,52,58,63,65,67,68,69,70,71,72,73,75,77,78,79,80,81,83,87,88,90,93,95,96,100,106,107,111,113,114,119,121,122,123,124,125,129,132,140,141}
BOAT_LIKE = {57,64,74,76,89,92,94,103,109,112,118,126,128,133}
NS = "http://www.w3.org/2000/svg"


def number(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s and s != "-0" else "0"


def path_for(mask, x, y, epsilon):
    contours = find_contours(np.pad(mask, 1), .5, fully_connected="high")
    parts = []
    for contour in contours:
        xy = contour[:, ::-1] + [x - .5, y - .5]
        xy = cv2.approxPolyDP(xy.astype(np.float32), epsilon, True).reshape(-1, 2)
        if len(xy) < 3:
            continue
        parts.append("M" + "L".join(number(a) + "," + number(b) for a, b in xy) + "Z")
    return "".join(parts)


def exact_runs(mask, x, y):
    pieces = []
    for j, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.r_[0, row.astype(np.uint8), 0]))
        for a, b in zip(edges[::2], edges[1::2]):
            w = b - a
            pieces.append(f"M{x+a},{y+j}h{w}v1h{-w}Z")
    return "".join(pieces)


def svg(viewbox, elements):
    x,y,w,h=viewbox
    paths = [f'<path id={quoteattr(e["id"])} d={quoteattr(e["d"])} fill="#171717" fill-rule="evenodd"/>' for e in elements]
    return (f'<svg xmlns="{NS}" width="{w}" height="{h}" viewBox="{x} {y} {w} {h}">\n' + "\n".join(paths) + "\n</svg>\n").encode("utf8")


def raster(box, d):
    _,_,w,h=box
    b = svg(box, [{"id":"test","d":d}])
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=b,output_width=w,output_height=h))).convert("RGBA"))[:,:,3] > 127


def iou(a,b):
    return float(np.logical_and(a,b).sum()/max(1,np.logical_or(a,b).sum()))


def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        s=dict(db.execute("SELECT * FROM sources WHERE source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/s["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==s["sha256"]==EXPECTED_SHA
    a=np.asarray(Image.open(raw).convert("RGB"))
    h,w=a.shape[:2]
    assert (w,h)==(8170,5813)
    mask=(cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)<130)&((a.max(axis=2).astype(np.int16)-a.min(axis=2))<60)
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    elements=[];excluded=[];small=[]
    for k in range(1,n):
        x,y,bw,bh,area=map(int,stats[k])
        if any(x>=x0 and y>=y0 and x+bw<=x1 and y+bh<=y1 for x0,y0,x1,y1 in EXCLUSIONS):
            excluded.append({"source_component":k,"bbox":[x,y,bw,bh],"pixels":area,"reason":"modern_title_or_scale_direction_credit"})
            continue
        if area<55:
            small.append({"source_component":k,"bbox":[x,y,bw,bh],"pixels":area})
            continue
        box=[x,y,bw,bh]
        target=labels[y:y+bh,x:x+bw]==k
        best=None
        for epsilon in (1.0,.65,.35,0.0):
            d=path_for(target,x,y,epsilon)
            if not d:continue
            b=raster(box,d);score=iou(target,b)
            if score>=.985:
                best=(d,b,score,epsilon,"contour");break
        if best is None:
            d=exact_runs(target,x,y);b=raster(box,d);score=iou(target,b)
            assert score==1.0,(k,score)
            best=(d,b,score,None,"pixel_runs")
        d,b,score,epsilon,method=best
        label="round_mark_candidate" if k in ROUND else "boat_like_region_candidate" if k in BOAT_LIKE else "wheel_and_contact_region_candidate" if k==117 else "unclassified_dark_region"
        eid=f"new-valla-23-1-a-{k:03d}"
        elements.append({"id":eid,"source_component":k,"bbox":box,"source_pixels":area,"d":d,"motif_class":label,
                         "review_status":"candidate","geometry_method":method,"epsilon_px":epsilon,"mask_iou":score,
                         "rendered_pixels":int(b.sum()),"intersection_pixels":int(np.logical_and(target,b).sum()),
                         "differing_pixels":int(np.count_nonzero(target!=b))})
    assert elements and not any(set(e["bbox"])==set(x["bbox"]) for e in elements for x in excluded)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    for e in elements:
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(e["bbox"],[e]))
    composition=svg([0,0,w,h],elements)
    (OUT/"composition.svg").write_bytes(composition)
    source_pixels=sum(e["source_pixels"] for e in elements)
    rendered=sum(e["rendered_pixels"] for e in elements)
    intersections=sum(e["intersection_pixels"] for e in elements)
    record={k:s[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    record.update(width_px=w,height_px=h,coordinate_system="native_source_pixels",review_status="candidate",
        scope="all selected neutral dark source regions on surface A; red lines, small unreviewed marks and confirmed modern annotations kept separate",
        complete_panel_claim=False,threshold_gray=130,channel_spread_lt=60,minimum_component_area=55,
        excluded_annotations=excluded,unreviewed_small_components=small,exclusion_windows=EXCLUSIONS,
        evidence="Visual comparison with checksum-matched source. Connected ink regions are not authenticated motif boundaries. Red boundary lines, edge marks, touching boats and wheel contacts require specialist interpretation.",
        elements=elements,composition_sha256=hashlib.sha256(composition).hexdigest(),
        qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_element_iou":intersections/(source_pixels+rendered-intersections),"total_differing_pixels":sum(e["differing_pixels"] for e in elements)})
    (OUT/"scene.json").write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    png=cairosvg.svg2png(bytestring=composition,output_width=1800,output_height=1281)
    (OUT/"preview.png").write_bytes(png)
    batches=[];current=[];length=0
    for e in elements:
        item=[e["id"],e["d"]]
        size=len(json.dumps(item,separators=(",",":")))
        assert size<36000,(e["id"],size)
        if current and length+size>33000:
            batches.append(current);current=[];length=0
        current.append(item);length+=size
    if current:batches.append(current)
    for i,part in enumerate(batches,1):
        (OUT/f"figma-part-{i:02d}.json").write_text(json.dumps(part,separators=(",",":")),encoding="utf8")
    summary={k:record[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url","width_px","height_px","composition_sha256","qa","scope")}
    summary.update(regions=len(elements),excluded_annotations=len(excluded),small_unreviewed=len(small),chunks=len(batches),svg_bytes=len(composition),element_ids=[e["id"] for e in elements])
    (OUT/"sync-manifest.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items() if k!="element_ids"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
