import io
import json
import re
import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
import numpy as np
from PIL import Image
from shapely.geometry import Polygon, box, GeometryCollection
from shapely.ops import unary_union
from shapely.validation import make_valid

BASE = Path(__file__).resolve().parents[5] / "data"
OUT = BASE / "nordic-scenes/ausevik-review/partition-005"
SOURCE = BASE / "helleristninger-com/raw/97d41c9931ae-image032c.jpg"
EXPORT = OUT.parent / "figma-22-1024-current-run005.svg"
SOURCE_SHA = "306072b720f914f35c243af7a2728184ba64defaa4aa8f65326b4dd0e4092cad"
EXPORT_SHA = "0d33801f47ce4e307c6b97f7356a5cab87c927b29e1612a874c0c08affdda3b8"
PARENT = "hs-306072b720f914f35c243af7-n18-25"
NS = "http://www.w3.org/2000/svg"
TAG = "{" + NS + "}"
ET.register_namespace("", NS)
BOX = "0 0 2226 884"

CANDIDATES = [
    ("n18-visible-concentric", [(200,348),(239,348),(241,355),(266,350),(303,350),(331,360),(347,380),(356,399),(358,413),(356,439),(353,456),(349,470),(341,485),(329,503),(260,509),(209,506),(207,440),(210,384)], "#161616", "Visible concentric contour near printed label 18."),
    ("n24-visible-right-figure", [(641,289),(735,289),(747,377),(646,377),(637,357),(635,332),(639,312)], "#161616", "Visible right-hand figure near printed label 24."),
    ("n25-visible-upper-figure", [(538,178),(708,178),(708,286),(660,290),(649,300),(641,318),(634,333),(591,334),(590,297),(538,290)], "#161616", "Visible upper figure near printed label 25.")
]
CONTACTS = [
    ("contact-18-upper", [233,344,260,387], "Upper contact between the concentric contour and adjoining linework."),
    ("contact-18-right", [333,403,368,441], "Right contact between the concentric contour and adjoining linework."),
    ("contact-24-25", [594,298,650,361], "Junction between the upper and right figures and the horizontal line."),
    ("detached-24-foot-marks", [707,373,730,390], "Detached marks below label 24 figure; association uncertain.")
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def polygons(g):
    if g.geom_type == "Polygon":
        return [] if g.is_empty else [g]
    if hasattr(g, "geoms"):
        return [p for n in g.geoms for p in polygons(n)]
    return []

def parse(d):
    tokens = re.findall(r"[MLHVZ]|-?\d+(?:\.\d+)?", d)
    rings, ring = [], []
    i = 0
    x = y = 0
    while i < len(tokens):
        c = tokens[i]
        i += 1
        if c in ("M","L"):
            x,y = map(float,tokens[i:i+2])
            i += 2
            ring.append((x,y))
        elif c == "H":
            x = float(tokens[i])
            i += 1
            ring.append((x,y))
        elif c == "V":
            y = float(tokens[i])
            i += 1
            ring.append((x,y))
        elif c == "Z":
            rings.append(unary_union(polygons(make_valid(Polygon(ring)))))
            ring = []
        else:
            raise ValueError(c)
    assert not ring
    geometry = GeometryCollection()
    for r in rings:
        geometry = geometry.symmetric_difference(r)
    return unary_union(polygons(geometry))

def fmt(n):
    return f"{n:.8f}".rstrip("0").rstrip(".")

def path(g):
    def ring(coords):
        return "M"+"L".join(fmt(x)+" "+fmt(y) for x,y in list(coords)[:-1])+"Z"
    return "".join(ring(p.exterior.coords)+"".join(ring(r.coords) for r in p.interiors) for p in polygons(g))

def svg(records):
    root = ET.Element(TAG+"svg", {"width":"2226","height":"884","viewBox":BOX})
    for r in records:
        ET.SubElement(root,TAG+"path",{"id":r["element_id"],"d":r["d"],"fill":r["fill"],"fill-rule":"evenodd"})
    return ET.tostring(root, encoding="utf-8")

def mask(data):
    return np.array(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA"))[:,:,3]>=128

def main():
    assert sha(SOURCE)==SOURCE_SHA and sha(EXPORT)==EXPORT_SHA
    root = ET.parse(EXPORT).getroot()
    assert root.get("viewBox")==BOX
    parent = next(n for n in root.iter(TAG+"path") if n.get("id")==PARENT)
    assert parent.get("fill-rule")=="evenodd"
    g = parse(parent.get("d"))
    parts, records = [], []
    remain = g
    def take(name, region, color, description, status):
        nonlocal remain
        p = remain.intersection(region)
        remain = remain.difference(region)
        p = unary_union(polygons(p))
        assert p.area>0
        parts.append(p)
        records.append({"element_id":PARENT+"-"+name,"parent_element_id":PARENT,"description":description,"status":status,"fill":color,"area":p.area,"bbox":list(p.bounds),"d":path(p)})
    for name,coords,description in CONTACTS:
        take(name,box(*coords),"#969696",description,"unresolved_stroke")
    for name,coords,fill,description in CANDIDATES:
        take(name,Polygon(coords),fill,description,"candidate_element")
    take("remaining-touching-group",remain,"#755337","Remaining connected and adjacent linework in the source-labeled 19–23 region; no further segmentation inferred.","candidate_element")
    assert remain.area<1e-8
    union = unary_union(parts)
    area_error = g.symmetric_difference(union).area
    overlap = sum(p.area for p in parts)-union.area
    assert area_error<1e-6 and abs(overlap)<1e-6
    a = mask(svg([{"element_id":PARENT,"d":parent.get("d"),"fill":"#755337"}]))
    b = mask(svg(records))
    iou = float((a&b).sum()/(a|b).sum())
    assert iou>.999
    OUT.mkdir(exist_ok=True,parents=True)
    files = {"candidate": [r for r in records if r["status"]=="candidate_element"],"unresolved":[r for r in records if r["status"]=="unresolved_stroke"],"partition":records}
    for name,items in files.items():
        (OUT/(name+".svg")).write_bytes(svg(items))
    for r in records:
        r["render_pixels"]=int(mask(svg([r])).sum())
    image = np.array(Image.open(SOURCE).convert("RGB"))
    colors=[(145,145,145)]*len(CONTACTS)+[(22,110,190),(193,91,30),(28,150,90),(117,83,55)]
    for r,color in zip(records,colors):
        image[mask(svg([r]))]=color
    Image.fromarray(image).crop((140,165,830,690)).save(OUT/"source-overlay.png")
    report={"source_sha256":SOURCE_SHA,"base_figma_export_sha256":EXPORT_SHA,"source_url":"https://helleristninger.com/helleristninger.fld/image032c.jpg","source_parent":PARENT,"native_viewbox":BOX,"parent_area":g.area,"partition_area":union.area,"symmetric_difference_area":area_error,"overlap_area":overlap,"native_raster_iou":iou,"native_raster_different_pixels":int((a^b).sum()),"parent_render_pixels":int(a.sum()),"partition_render_pixels":int(b.sum()),"candidates":CANDIDATES,"contacts":CONTACTS,"elements":records,"status":"pending_figma_sync"}
    (OUT/"partition.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("elements","candidates","contacts")},indent=2))
    print([(r["element_id"],r["render_pixels"],len(r["d"]),r["bbox"]) for r in records])

if __name__=="__main__":
    main()
