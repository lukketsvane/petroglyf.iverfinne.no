import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_valla_tossene import exact_runs, iou, path_for, raster, svg

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "shfa_122445"
SHA = "00c6dd2c0be46acc4e82c54711ff3c6cacc402ca18579a0cb6b907b0069a95e5"
OUT = ROOT / "data/nordic-scene-candidates/RISHED-ASKUM-67-1" / SHA
GROUPS = [
    ("ladder-like-mark", [551,552,554], "unclassified_composite_candidate"),
    ("central-double-line-boat", [606,607], "boat_composite_candidate"),
    ("lower-left-human", [877,885], "human_composite_candidate"),
    ("lower-double-line-boat", [887,895], "boat_composite_candidate"),
    ("far-right-double-line-boat", [866,881,882,884,888], "boat_composite_candidate"),
    ("bottom-long-boat", [914,916], "boat_damage_contact_candidate"),
]
HUMANS = [310,353,466,474,553,560,561,577,581,588,593,596,597,610,640,783,795,799,801,834,875,886,890,906]
BOATS = [469,568,572,574,575,584,631,641,727,771,778,781,902]
ROUND = [555,559,565,569,586,598,611,634,635,638,639,696,698,720,763,764,765,767,768,770,774,775,780,784,789,790,791,792,793,794,807,808,817,819,872,873,876,905,915]
OTHER = [467,482,556,557,558,570,571,573,580,587,595,599,604,609,633,636,642,644,655,766,772,776,779,786,788,796,798,800,802,805,844,854,862,871,879,880,892,894,897,900,901,903]
DOCUMENTATION = [1,2,80,145,389,465,480,481,518,526,562,563,566,579,582,592,605,637,643,708,732,769,896,913,927,969,994,1001]


def main():
    with sqlite3.connect(ROOT / "data/catalog.sqlite3") as db:
        db.row_factory = sqlite3.Row
        source = dict(db.execute("SELECT * FROM sources WHERE source_id=?", (SOURCE,)).fetchone())
    raw = ROOT / "helleristninger" / source["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest() == source["sha256"] == SHA
    image = np.asarray(Image.open(raw).convert("RGB"))
    h, w = image.shape[:2]
    assert (w,h) == (6006,6743)
    mask = (cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)<125)&((image.max(axis=2).astype("int16")-image.min(axis=2).astype("int16"))<60)
    n,labels,stats,_ = cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    assert n-1 == 1256
    groups = GROUPS + [(f"region-{i:04d}",[i],kind) for ids,kind in [
        (HUMANS,"human_like_candidate"),(BOATS,"boat_like_candidate"),(ROUND,"round_mark_candidate"),(OTHER,"unclassified_candidate")
    ] for i in ids]
    members = [i for _,ids,_ in groups for i in ids]
    assert len(members)==len(set(members)) and all(0<i<n for i in members)
    assert not set(members)&set(DOCUMENTATION)
    chosen = np.zeros((h,w),dtype=bool)
    expected = np.zeros((h,w),dtype=bool)
    elements = []
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    for name,ids,kind in groups:
        rects = stats[ids]
        x,y = map(int,rects[:,:2].min(axis=0))
        right,bottom = map(int,(rects[:,:2]+rects[:,2:4]).max(axis=0))
        box = [x,y,right-x,bottom-y]
        target = np.isin(labels[y:bottom,x:right],ids)
        assert target.sum()==rects[:,4].sum()
        assert not (chosen[y:bottom,x:right]&target).any()
        chosen[y:bottom,x:right] |= target
        for eps in (.75,.4,.15,0):
            d = path_for(target,x,y,eps)
            if d and iou(target,raster(box,d))>=.99:
                method="contour"
                break
        else:
            d = exact_runs(target,x,y)
            eps=None
            method="pixel_runs"
        rendered = raster(box,d)
        score = iou(target,rendered)
        assert score>=.99
        expected[y:bottom,x:right] |= rendered
        e = dict(id="new-rished-67-1-"+name,source_components=ids,bbox=box,d=d,motif_class=kind,review_status="candidate",
            geometry_method=method,epsilon_px=eps,mask_iou=score,source_pixels=int(target.sum()),rendered_pixels=int(rendered.sum()),
            intersection_pixels=int(np.logical_and(target,rendered).sum()))
        elements.append(e)
        (OUT/"elements"/(e["id"]+".svg")).write_bytes(svg(box,[e]))
    content=svg([0,0,w,h],elements)
    (OUT/"composition.svg").write_bytes(content)
    full=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=content,output_width=w,output_height=h))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(full,expected),"Composition differs from rendered element union"
    Image.fromarray(chosen.astype("uint8")*255).save(OUT/"selected-mask.png")
    im=Image.fromarray(np.where(full,0,255).astype("uint8"))
    im.thumbnail((1600,1800))
    im.save(OUT/"preview.png")
    record={k:source[k] for k in ("source_id","site","country","sha256","rights_holder","licence","licence_url","source_url")}
    record.update(width_px=w,height_px=h,coordinate_system="native_source_pixels",review_status="candidate",
        complete_panel_claim=False,source_components_total=n-1,source_components_selected=len(members),
        threshold_gray=125,channel_spread_lt=60,withheld_documentation_component_ids=DOCUMENTATION,
        unselected_component_ids=sorted(set(range(1,n))-set(members)),elements=elements,
        scope="Visually selected motif-like ink across the archival plate. Survey border, title, scale, direction arrow, thin boundary lines, stippled damage, and unresolved small ink remain in the original. Lower long boat has a retained damage-outline contact. No gap bridging.",
        evidence="Source and numbered component overlay inspected. Six source-based composite groups preserve separated visible parts in native coordinates. Wheel-bearing forms and uncertain contacts are kept intact; their constituent archaeological identities remain unreviewed. Labels are provisional visual descriptions.",
        composition_sha256=hashlib.sha256(content).hexdigest(),
        qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"selected_mask_iou":iou(chosen,full),"composition_union_differing_pixels":int(np.count_nonzero(full!=expected))})
    (OUT/"scene.json").write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    summary={k:v for k,v in record.items() if k not in ("elements","unselected_component_ids","withheld_documentation_component_ids")}
    summary.update(regions=len(elements),grouped_regions=len(GROUPS),svg_bytes=len(content),element_ids=[e["id"] for e in elements])
    (OUT/"sync-manifest.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items() if k!="element_ids"},ensure_ascii=False,indent=2),flush=True)


if __name__ == "__main__":
    main()
