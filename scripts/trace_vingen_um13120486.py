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
SOURCE = "unimus:UM:13120486"
SHA = "ab332242d8d937378a3fa26deb6965db6a353d9953b06d01b92f27af4286953f"
OUT = ROOT / "data/nordic-scene-candidates/VINGEN-UM-13120486" / SHA
W, H = 3000, 2068
REF = (1500, 1034)
GROUPS = [['349a', [20, 95, 255, 250], [[76, 244, 113, 252]]], ['401', [480, 22, 809, 189], [[663, 165, 694, 183], [745, 181, 789, 189], [805, 145, 809, 189]]], ['472', [830, 25, 1140, 255], [[878, 230, 1027, 265]]], ['202', [1180, 20, 1450, 239], [[1245, 188, 1348, 220]]], ['523', [45, 378, 245, 481], [[132, 464, 163, 481]]], ['541', [386, 295, 808, 532], [[386, 394, 410, 438], [386, 496, 395, 532]]], ['635', [872, 293, 1075, 449], [[945, 441, 975, 449]]], ['509', [1160, 276, 1454, 493], [[1288, 469, 1325, 486], [1225, 485, 1391, 493]]], ['530', [31, 573, 402, 774], [[200, 770, 232, 774]]], ['636', [441, 573, 651, 741], []], ['632', [747, 602, 961, 735], [[867, 730, 901, 735]]], ['537', [1023, 560, 1216, 693], [[1090, 674, 1120, 691]]], ['536', [1261, 576, 1465, 782], [[1345, 728, 1465, 782], [1461, 620, 1465, 737]]], ['507', [57, 879, 181, 970], []], ['207', [235, 857, 416, 990], [[397, 905, 416, 945], [235, 857, 241, 864]]], ['208', [531, 916, 562, 944], []], ['542', [754, 845, 873, 920], []], ['192-upper', [1106, 770, 1183, 790], []], ['553', [1310, 859, 1407, 962], []]]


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
        e = {"id":"new-vingen-um13120486-"+label,"source_label":label,"bbox":box,"selection_window_native":[x0,y0,x1,y1],"annotation_exclusion_windows_native":[rect(ex) for ex in exclusions],"source_pixels":int(crop.sum()),"rendered_pixels":int(rendered.sum()),"intersection_pixels":int((crop&rendered).sum()),"mask_iou":score,"unreviewed_small_components":int(n-1-len(keep)),"d":d,"review_status":"candidate_pending_figma_sync"}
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
    summary.update(width_px=W,height_px=H,review_status="pending_figma_sync",complete_panel_claim=False,coordinate_system="native_source_pixels",scope="Nineteen source-label groups on an archival assembly of separate Vingen rubbings. Not physical rock-surface placement. Printed labels and scales excluded; withheld unassigned upper-left vertical stroke, dashed outlines on 208, and the previously excluded parallel bars of 192 (atlas decision hr_ab332242d8d9_019, native crop 2173,1803,216,147). The upper 192 stroke is a provisional separate observation, not an authenticated motif.",unresolved_contacts=[{"labels":["349a"],"status":"unassigned adjacent stroke withheld"},{"labels":["208"],"status":"dashed outlines withheld as uncertain documentation marks; solid dot provisional"},{"labels":["192-upper"],"status":"upper stroke provisional; lower parallel bars excluded per prior atlas decision"},{"labels":["635","541","530"],"status":"within group fragment and contact boundaries unresolved; thin incidental lines touching strokes remain provisional"}],threshold_gray=105,minimum_component_area=22,composition_sha256=hashlib.sha256(composition).hexdigest(),qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"area_weighted_element_iou":sum(e["intersection_pixels"] for e in elements)/sum(e["source_pixels"]+e["rendered_pixels"]-e["intersection_pixels"] for e in elements)},elements=elements)
    (OUT/"scene.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="elements"},ensure_ascii=True),flush=True)
    print(json.dumps([{k:e[k] for k in ("id","bbox","source_pixels","mask_iou","unreviewed_small_components")} for e in elements]),flush=True)

if __name__=="__main__":
    main()