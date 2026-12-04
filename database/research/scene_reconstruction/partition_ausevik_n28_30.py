import json
from pathlib import Path

import numpy as np
from PIL import Image
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from partition_ausevik_n18_25 import BASE, SOURCE, SOURCE_SHA, sha, parse, polygons, path, svg, mask
from verify_ausevik_n33_proposal import paths

OUT = BASE / "nordic-scenes/ausevik-review/partition-006"
BASE_EXPORT = OUT.parent / "partition-005/figma-26-157-current-run006.svg"
BASE_SHA = "047225c367e8818361bedad9b24721c43b084be0973f3d8c99e9b9e0625a6757"
PARENT = "hs-306072b720f914f35c243af7-n28-30"

CONTACTS = [
    ("neck-junction", [1150,430,1196,535], "Uncertain junction between branching contours and patterned torso."),
    ("lower-foreleg-junction", [1250,550,1310,595], "Contact between descending leg-like strokes and the lower transverse form."),
    ("detached-upper-marks", [1210,335,1290,431], "Detached marks above the patterned torso; attribution uncertain."),
    ("detached-right-marks", [1436,474,1475,710], "Adjacent right-edge ink; attribution uncertain."),
    ("branch-lower-junction", [1080,535,1178,571], "Shared or adjacent linework between branching and lower forms."),
    ("detached-lower-fleck", [1230,623,1249,644], "Detached mark beside the descending foreleg-like contours; association uncertain."),
    ("detached-rear-fleck", [1431,625,1445,675], "Detached mark beside the rear leg-like contours; association uncertain."),
]
CANDIDATES = [
    ("n30-visible-patterned-body-legs", [(1196,430),(1300,430),(1300,375),(1475,375),(1475,480),(1436,500),(1436,710),(1375,710),(1375,555),(1320,555),(1325,710),(1235,710),(1235,640),(1251,598),(1251,555),(1196,555)], "#161616", "Visible patterned torso and descending leg-like contours beside printed label 30; no independent claim about adjoining branch strokes."),
    ("upper-branching-contours", [(1045,332),(1205,332),(1205,444),(1167,445),(1167,535),(1080,535),(1045,510)], "#755337", "Visible branching contours; possible relationship to region 30 remains unresolved."),
]

def main():
    assert sha(SOURCE) == SOURCE_SHA and sha(BASE_EXPORT) == BASE_SHA
    parent = paths(BASE_EXPORT)[PARENT]
    g = parse(parent.get("d"))
    remain = g
    pieces, records = [], []

    def take(name, window, color, description, status):
        nonlocal remain
        part = unary_union(polygons(remain.intersection(window)))
        remain = remain.difference(window)
        assert part.area > 0
        pieces.append(part)
        records.append({"element_id":PARENT+"-"+name,"parent_element_id":PARENT,"description":description,"status":status,"fill":color,"area":part.area,"bbox":list(part.bounds),"d":path(part)})

    for name, coords, desc in CONTACTS:
        take(name, box(*coords), "#969696", desc, "unresolved_stroke")
    for name, coords, color, desc in CANDIDATES:
        take(name, Polygon(coords), color, desc, "candidate_element")
    take("n28-29-remaining-touching-group", remain, "#755337", "Remaining linework around printed labels 28–29; no unsupported separation.", "candidate_element")
    assert remain.area < 1e-8
    merged = unary_union(pieces)
    delta = g.symmetric_difference(merged).area
    overlap = sum(p.area for p in pieces) - merged.area
    assert delta < 1e-6 and abs(overlap) < 1e-6
    a = mask(svg([{"element_id":PARENT,"d":parent.get("d"),"fill":"#755337"}]))
    b = mask(svg(records))
    iou = float((a & b).sum() / (a | b).sum())
    assert iou > .999
    OUT.mkdir(parents=True, exist_ok=True)
    for name, items in (("candidate",[r for r in records if r["status"]=="candidate_element"]),("unresolved",[r for r in records if r["status"]=="unresolved_stroke"]),("partition",records)):
        (OUT / (name+".svg")).write_bytes(svg(items))
    image = np.array(Image.open(SOURCE).convert("RGB"))
    for r,color in zip(records, [(145,145,145)]*len(CONTACTS)+[(22,110,190),(28,150,90),(117,83,55)]):
        m = mask(svg([r]))
        r["render_pixels"] = int(m.sum())
        image[m] = color
    Image.fromarray(image).crop((990,325,1480,720)).resize((980,790)).save(OUT/"source-overlay.png")
    report = {"source_sha256":SOURCE_SHA,"base_figma_export_sha256":BASE_SHA,"source_url":"https://helleristninger.com/helleristninger.fld/image032c.jpg","source_parent":PARENT,"native_viewbox":"0 0 2226 884","parent_area":g.area,"partition_area":merged.area,"symmetric_difference_area":delta,"overlap_area":overlap,"native_raster_iou":iou,"native_raster_different_pixels":int((a^b).sum()),"parent_render_pixels":int(a.sum()),"partition_render_pixels":int(b.sum()),"candidates":CANDIDATES,"contacts":CONTACTS,"elements":records,"status":"pending_figma_sync"}
    (OUT/"partition.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("elements","candidates","contacts")},indent=2))
    print([(r["element_id"],r["render_pixels"],r["bbox"]) for r in records])

if __name__ == "__main__":
    main()
