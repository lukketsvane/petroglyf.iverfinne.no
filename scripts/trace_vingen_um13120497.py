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
SOURCE = "unimus:UM:13120497"
SHA = "73128ae21fdbcbca00d3f69acbec78473fa9c847e16e25d9970eed11d8175e54"
OUT = ROOT / "data/nordic-scene-candidates/VINGEN-UM-13120497" / SHA
W, H = 3000, 1998
REF = (1500, 999)
GROUPS = [['291', [75, 55, 332, 162], [[173, 48, 205, 63]]], ['224', [350, 29, 451, 246], [[413, 178, 451, 226]]], ['521', [620, 24, 906, 173], [[706, 152, 738, 173]]], ['524', [985, 43, 1476, 379], [[1150, 319, 1331, 356]]], ['347', [39, 192, 260, 342], [[117, 328, 144, 342]]], ['232', [340, 357, 572, 457], [[438, 357, 467, 362]]], ['274-upper', [719, 231, 929, 414], [[785, 407, 818, 420]]], ['274-left', [43, 419, 246, 611], [[108, 594, 138, 611], [176, 599, 219, 611]]], ['253', [328, 494, 522, 647], [[377, 634, 402, 647]]], ['290', [595, 479, 728, 607], [[695, 478, 729, 575]]], ['229', [826, 504, 967, 608], [[952, 553, 967, 575]]], ['602', [1081, 449, 1427, 700], [[1190, 671, 1218, 691]]], ['185b', [71, 675, 201, 814], [[120, 799, 157, 814]]], ['768b', [260, 725, 449, 807], [[322, 790, 353, 807], [359, 801, 449, 807]]], ['163', [622, 673, 774, 775], [[613, 697, 641, 775]]], ['248', [880, 667, 996, 761], []], ['350', [1029, 788, 1141, 840], [[1120, 794, 1141, 820]]], ['452', [1242, 765, 1371, 831], []], ['263', [601, 847, 738, 913], [[646, 905, 671, 913]]]]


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
        e = {"id":"new-vingen-um13120497-"+label,"source_label":label,"bbox":box,"selection_window_native":[x0,y0,x1,y1],"annotation_exclusion_windows_native":[rect(ex) for ex in exclusions],"source_pixels":int(crop.sum()),"rendered_pixels":int(rendered.sum()),"intersection_pixels":int((crop&rendered).sum()),"mask_iou":score,"unreviewed_small_components":int(n-1-len(keep)),"d":d,"review_status":"candidate_pending_figma_sync"}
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
    summary.update(width_px=W,height_px=H,review_status="pending_figma_sync",complete_panel_claim=False,coordinate_system="native_source_pixels",scope="Nineteen source-label groups on an archival assembly of separate Vingen rubbings. Printed label 274 occurs twice; the separate sheet positions do not establish physical placement or motif identity. Printed numbers, scales and identified annotation windows withheld; ambiguous fine marks and contacts remain unreviewed.",unresolved_contacts=[{"labels":["274-upper","274-left"],"status":"repeated_printed_number_identity_unresolved"},{"labels":["524","602"],"status":"within_group_fragment_or_contact_boundaries_unresolved"}],threshold_gray=105,minimum_component_area=22,composition_sha256=hashlib.sha256(composition).hexdigest(),qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_element_iou":sum(e["intersection_pixels"] for e in elements)/sum(e["source_pixels"]+e["rendered_pixels"]-e["intersection_pixels"] for e in elements)},elements=elements)
    (OUT/"scene.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="elements"},ensure_ascii=True),flush=True)
    print(json.dumps([{k:e[k] for k in ("id","bbox","source_pixels","mask_iou","unreviewed_small_components")} for e in elements]),flush=True)

if __name__=="__main__":
    main()