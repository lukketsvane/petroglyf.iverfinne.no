import hashlib
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_valla_tossene import exact_runs, iou, path_for, raster, svg

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "shfa_115523"
SHA = "2bdce3134995c471d316310137c907463ea5de39ac9ae755d57ca704ff8c8f39"
OUT = ROOT / "data/nordic-scene-candidates/BORG-PLATE-7-2" / SHA
GROUPS = [
    ("spear-bearing-human", [13], "human_with_object_candidate"),
    ("upper-mark", [11], "unclassified"),
    ("upper-round-mark", [19], "round_mark_candidate"),
    ("upper-human", [27], "human_candidate"),
    ("forked-mark", [24], "unclassified"),
    ("upper-long-boat", [55, 57], "boat_candidate"),
    ("double-line-boat", [58], "boat_candidate"),
    ("looped-boat-region", [64], "boat_like_region_candidate"),
    ("adjacent-short-mark", [67], "unclassified"),
    ("damaged-boat", [89], "boat_damage_contact_candidate"),
    ("left-forked-mark", [96], "unclassified"),
    ("right-region-059", [59], "animal_like_candidate"),
    ("right-region-061", [61], "animal_like_candidate"),
    ("right-region-063", [63], "animal_like_candidate"),
    ("right-region-066", [66], "animal_like_candidate"),
    ("right-region-069", [69], "animal_like_candidate"),
    ("right-region-071", [71], "animal_like_candidate"),
    ("right-region-072", [72], "animal_like_candidate"),
    ("right-region-073", [73], "touching_animal_like_region"),
    ("right-region-077", [77], "animal_like_candidate"),
    ("right-region-081", [81], "animal_like_candidate"),
    ("right-region-083", [83], "animal_like_candidate"),
    ("right-region-084", [84], "unresolved_contact_mark"),
    ("right-region-085", [85], "animal_like_candidate"),
    ("right-region-088", [88], "animal_like_candidate"),
    ("right-region-090", [90], "human_or_animal_like_candidate"),
    ("right-region-091", [91], "animal_like_candidate"),
    ("right-region-092", [92], "animal_like_candidate"),
    ("right-region-093", [93], "unresolved_contact_mark"),
    ("right-region-107", [107], "animal_like_candidate"),
    ("right-region-117", [117], "unclassified"),
    ("right-region-121", [121], "unclassified"),
    ("right-region-124", [124], "animal_like_candidate"),
    ("right-region-132", [132], "human_or_animal_like_candidate"),
    ("right-region-133", [133], "unclassified"),
    ("right-region-136", [136], "animal_like_candidate"),
    ("right-region-140", [140], "animal_like_candidate"),
    ("right-region-145", [145], "animal_like_candidate"),
    ("right-round-mark", [176], "round_mark_candidate"),
    ("right-region-178", [178], "animal_like_candidate"),
    ("right-region-188", [188], "unclassified"),
    ("right-region-222", [222], "human_or_animal_like_candidate"),
    ("right-region-225", [225], "unclassified"),
    ("right-region-239", [239], "animal_like_candidate"),
    ("lower-boat-262", [262], "boat_candidate"),
    ("lower-boat-280", [280], "boat_candidate"),
    ("lower-boat-282", [282], "boat_candidate"),
    ("lower-mark-283", [283], "unclassified"),
    ("lower-boat-286", [286], "boat_candidate"),
    ("lower-boat-adjacent-mark", [287], "possible_boat_component"),
    ("lower-boat-294", [294], "boat_candidate"),
    ("lower-mark-293", [293], "unclassified"),
    ("lower-mark-295", [295], "unclassified"),
    ("lower-mark-324", [324], "unclassified"),
    ("lower-mark-326", [326], "unclassified"),
    ("edge-mark-460", [460], "unclassified_edge_mark"),
    ("edge-mark-461", [461], "unclassified_edge_mark"),
]


def main():
    with sqlite3.connect(ROOT / "data/catalog.sqlite3") as db:
        db.row_factory = sqlite3.Row
        source = dict(db.execute("SELECT * FROM sources WHERE source_id=?", (SOURCE,)).fetchone())
    raw = ROOT / "helleristninger" / source["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest() == source["sha256"] == SHA
    image = np.asarray(Image.open(raw).convert("RGB"))
    h, w = image.shape[:2]
    assert (w, h) == (2445, 3543)
    selected = (cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) < 125) & ((image.max(axis=2).astype("int16") - image.min(axis=2).astype("int16")) < 60)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(selected.astype("uint8"), 8)
    members = [i for _, ids, _ in GROUPS for i in ids]
    assert len(members) == len(set(members)) and all(0 < i < n for i in members)
    elements = []
    mask = np.zeros((h, w), dtype=bool)
    for name, ids, motif in GROUPS:
        rectangles = stats[ids]
        x, y = map(int, rectangles[:, :2].min(axis=0))
        right, bottom = map(int, (rectangles[:, :2] + rectangles[:, 2:4]).max(axis=0))
        bw, bh = right-x, bottom-y
        box = [x,y,bw,bh]
        m = np.isin(labels[y:bottom,x:right], ids)
        assert m.sum() == rectangles[:,4].sum()
        mask[y:bottom,x:right] |= m
        for eps in (.75,.4,.15,0):
            d = path_for(m,x,y,eps)
            if d and iou(m,raster(box,d)) >= .99:
                method = "contour"
                break
        else:
            d = exact_runs(m,x,y)
            eps = None
            method = "pixel_runs"
        r = raster(box,d)
        score = iou(m,r)
        assert score >= .99
        elements.append(dict(id="new-borg-plate-"+name,source_components=ids,bbox=box,source_pixels=int(m.sum()),d=d,
            motif_class=motif,review_status="candidate",geometry_method=method,epsilon_px=eps,mask_iou=score,
            rendered_pixels=int(r.sum()),intersection_pixels=int(np.logical_and(m,r).sum())))
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    for e in elements:
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(e["bbox"],[e]))
    content = svg([0,0,w,h],elements)
    (OUT/"composition.svg").write_bytes(content)
    Image.fromarray(mask.astype("uint8")*255).save(OUT/"selected-mask.png")
    (OUT/"preview.png").write_bytes(cairosvg.svg2png(bytestring=content,output_width=w,output_height=h,background_color="#ffffff"))
    intersection = sum(e["intersection_pixels"] for e in elements)
    union = sum(e["source_pixels"]+e["rendered_pixels"]-e["intersection_pixels"] for e in elements)
    record = {k:source[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    record.update(plate_label="Borg S:N RAÄ NR 7:2",catalogue_label=source["site"],
        identity_status="conflicting_site_identifier_requires_review",width_px=w,height_px=h,coordinate_system="native_source_pixels",
        review_status="candidate",complete_panel_claim=False,source_inspected=True,
        threshold_gray=125,channel_spread_lt=60,source_components_total=n-1,source_components_selected=len(members),
        unselected_component_ids=sorted(set(range(1,n))-set(members)),
        scope="Visually selected motif-like ink regions; survey axes, printed labels, frame, scale and dotted damage-boundary marks withheld. Some boundary contacts and tiny marks remain unresolved.",
        evidence="Inspected whole source and magnified crops. Two long-boat components grouped because the plate shows a continuous horizontal hull interrupted by a narrow scan gap; no invented bridge. Plate arrangement is not assumed to be one physical panel. Damage contact on boat 89 retained as uncertain, not repaired by invention.",
        elements=elements,composition_sha256=hashlib.sha256(content).hexdigest(),
        qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_iou":intersection/union})
    (OUT/"scene.json").write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    summary={k:record[k] for k in record if k not in ("elements","unselected_component_ids")}
    summary.update(regions=len(elements),svg_bytes=len(content),element_ids=[e["id"] for e in elements])
    (OUT/"sync-manifest.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items() if k!="element_ids"},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
