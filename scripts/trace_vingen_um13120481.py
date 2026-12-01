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

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "unimus:UM:13120481"
SHA = "3f4619ed9136e01526cb968cb97a94891c3cee786a3c3a1d2a4f01b83d923711"
OUT = ROOT / "data/nordic-scene-candidates/VINGEN-UM-13120481" / SHA
W, H = 2730, 1967
REF = (1856, 1337)
GROUPS = [
    ("395", (22, 14, 218, 158), []),
    ("396", (360, 10, 746, 335), [(480, 265, 746, 320)]),
    ("397", (748, 94, 940, 247), []),
    ("398-400", (975, 16, 1615, 355), [(987, 237, 1032, 280), (1154, 164, 1200, 201), (1395, 294, 1440, 331), (1385, 335, 1425, 366)]),
    ("191", (1660, 90, 1842, 369), [(1799, 239, 1842, 349), (1775, 278, 1800, 316)]),
    ("725", (106, 400, 529, 596), []),
    ("371", (590, 399, 1060, 730), [(704, 640, 925, 684), (995, 710, 1060, 730)]),
    ("403", (1170, 405, 1611, 627), [(1329, 599, 1385, 617), (1266, 618, 1480, 637)]),
    ("538", (1660, 432, 1836, 624), []),
    ("200", (65, 693, 458, 974), [(246, 910, 283, 932), (218, 943, 349, 975)]),
    ("478", (533, 780, 871, 989), []),
    ("506", (1012, 747, 1248, 1000), [(1080, 989, 1123, 1010)]),
    ("199", (1325, 705, 1810, 1035), [(1425, 959, 1570, 1014)]),
    ("726", (33, 1072, 527, 1254), []),
    ("391", (648, 1076, 886, 1258), [(777, 1237, 811, 1260)]),
    ("543", (975, 1087, 1423, 1297), [(1191, 1268, 1238, 1298), (1288, 1283, 1330, 1315)]),
    ("539", (1535, 1125, 1840, 1238), []),
]

def rect(box):
    x0, y0, x1, y1 = box
    return tuple(round(v * s) for v, s in zip(box, (W / REF[0], H / REF[1], W / REF[0], H / REF[1])))

def main():
    with sqlite3.connect(ROOT / "data/catalog.sqlite3") as db:
        db.row_factory = sqlite3.Row
        source = dict(db.execute("select * from sources where source_id=?", (SOURCE,)).fetchone())
    raw = ROOT / "helleristninger" / source["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest() == source["sha256"] == SHA
    im = Image.open(raw).convert("RGB")
    assert im.size == (W, H)
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "elements").mkdir(exist_ok=True)
    union = np.zeros((H, W), bool)
    elements = []
    for label, window, exclusions in GROUPS:
        x0, y0, x1, y1 = rect(window)
        mask = gray[y0:y1, x0:x1] < 105
        for ex in exclusions:
            a, b, c, d = rect(ex)
            mask[max(b-y0, 0):max(d-y0, 0), max(a-x0, 0):max(c-x0, 0)] = False
        if label == "398-400":
            a = tuple(round(v*s) for v,s in zip((1300,224),(W/REF[0],H/REF[1])))
            b = tuple(round(v*s) for v,s in zip((1413,352),(W/REF[0],H/REF[1])))
            exclusion = np.zeros(mask.shape, np.uint8)
            cv2.line(exclusion, (a[0]-x0,a[1]-y0), (b[0]-x0,b[1]-y0), 1, 14)
            mask &= exclusion == 0
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
        keep = np.flatnonzero(stats[:,cv2.CC_STAT_AREA] >= 22)
        keep = keep[keep != 0]
        target = np.isin(labels, keep)
        assert target.any(), label
        ys, xs = np.nonzero(target)
        xx, yy, ww, hh = int(xs.min()), int(ys.min()), int(xs.max()-xs.min()+1), int(ys.max()-ys.min()+1)
        box = [x0+xx,y0+yy,ww,hh]
        crop = target[yy:yy+hh,xx:xx+ww]
        for eps in (1.0,.65,.35,0):
            d = path_for(crop,box[0],box[1],eps)
            if d:
                rendered = raster(box,d)
                score = iou(crop,rendered)
                if score >= .985:
                    break
        else:
            d = exact_runs(crop,box[0],box[1])
            rendered = raster(box,d)
            score = iou(crop,rendered)
            assert score == 1.0
        e = {"id":"new-vingen-um13120481-"+label,"source_label":label,"bbox":box,"selection_window_native":[x0,y0,x1,y1],"annotation_exclusion_windows_native":[rect(ex) for ex in exclusions],"source_pixels":int(crop.sum()),"rendered_pixels":int(rendered.sum()),"intersection_pixels":int((crop&rendered).sum()),"mask_iou":score,"unreviewed_small_components":int(n-1-len(keep)),"d":d,"review_status":"candidate_pending_figma_sync"}
        elements.append(e)
        union[box[1]:box[1]+hh,box[0]:box[0]+ww] |= rendered
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(box,[e]))
    composition=svg([0,0,W,H],elements)
    (OUT/"composition.svg").write_bytes(composition)
    comp=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(comp,union)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(18,65,240)),(0,0),Image.fromarray(np.where(union,185,0).astype(np.uint8)))
    overlay.thumbnail((1500,1100))
    overlay.save(OUT/"overlay.jpg",quality=93)
    summary={k:source[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    summary.update(width_px=W,height_px=H,review_status="pending_figma_sync",complete_panel_claim=False,coordinate_system="native_source_pixels",scope="Seventeen source-label groups (19 printed numbers) on a photographed assembly of separate Vingen rubbings. Source sheet positions are not the physical rock surface. 398-400 are retained together due to unresolved crossing/contact and attribution boundaries. Printed numbers and scales excluded by source-inspected windows; dark paper, fine marks and clipped edges require further review.",unresolved_contacts=[{"labels":["398","399","400"],"status":"unresolved_source_contact_and_group_boundaries"}],threshold_gray=105,minimum_component_area=22,composition_sha256=hashlib.sha256(composition).hexdigest(),qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_element_iou":sum(e["intersection_pixels"] for e in elements)/sum(e["source_pixels"]+e["rendered_pixels"]-e["intersection_pixels"] for e in elements)},elements=elements)
    (OUT/"scene.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="elements"},ensure_ascii=True),flush=True)
    print(json.dumps([{k:e[k] for k in ("id","bbox","source_pixels","mask_iou","unreviewed_small_components")} for e in elements]),flush=True)

if __name__=="__main__":
    main()