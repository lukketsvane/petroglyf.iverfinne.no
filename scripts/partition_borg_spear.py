import hashlib
import json
from pathlib import Path

import cairosvg
import numpy as np
from PIL import Image

from trace_valla_tossene import exact_runs, raster, svg

ROOT = Path(__file__).resolve().parents[1]
SHA = "2bdce3134995c471d316310137c907463ea5de39ac9ae755d57ca704ff8c8f39"
PARENT = ROOT / "data/nordic-scene-candidates/BORG-PLATE-7-2" / SHA
OUT = PARENT / "spear-partition"
SOURCE = ROOT / "helleristninger/sources/nordic_archives/raw/shfa_115523.jpg"
PARENT_ID = "new-borg-plate-spear-bearing-human"
REPORT = "https://www.academia.edu/64366699"
REPORT_TITLE = "Hällristningar i Borg del 3: Raä nr 7 och 10"


def main():
    scene = json.loads((PARENT / "scene.json").read_text(encoding="utf8"))
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == scene["sha256"] == SHA
    parent = next(e for e in scene["elements"] if e["id"] == PARENT_ID)
    x, y, w, h = parent["bbox"]
    assert [x, y, w, h] == [134, 108, 534, 347]
    mask = raster(parent["bbox"], parent["d"])
    yy, xx = np.indices(mask.shape)
    xx += x
    yy += y
    spear = mask & (((xx < 279) & (yy < 212)) | ((xx >= 358) & (yy >= 238)))
    contact = mask & ~spear & (((xx >= 279) & (xx < 295) & (yy >= 194) & (yy < 217)) | ((xx >= 340) & (xx < 358) & (yy >= 241) & (yy < 263)))
    human = mask & ~(spear | contact)
    parts = [
        ("new-borg-spear-visible-segments", "spear_candidate", spear),
        ("new-borg-human-body", "human_candidate", human),
        ("new-borg-human-spear-unassigned-contacts", "unresolved_contact", contact),
    ]
    assert np.array_equal(np.logical_or.reduce([p[2] for p in parts]), mask)
    assert sum(int(p[2].sum()) for p in parts) == int(mask.sum())
    OUT.mkdir(exist_ok=True)
    elements = []
    preview = np.full((h,w,3),255,dtype=np.uint8)
    colors = [(28,102,163),(30,30,30),(220,110,30)]
    for (ident, kind, m), color in zip(parts, colors):
        assert m.any()
        d = exact_runs(m, x, y)
        assert np.array_equal(raster(parent["bbox"], d), m)
        preview[m] = color
        elements.append({"id": ident, "motif_class": kind, "parent_element_id": PARENT_ID, "d": d, "pixels": int(m.sum()), "review_status": "candidate"})
    content = svg([0,0,scene["width_px"],scene["height_px"]], elements)
    (OUT / "composition.svg").write_bytes(content)
    for e in elements:
        (OUT / (e["id"] + ".svg")).write_bytes(svg(parent["bbox"], [e]))
    Image.fromarray(preview).resize((w*2,h*2)).save(OUT/"partition-preview.png")
    report = {
        "source_id": scene["source_id"], "source_sha256": SHA, "parent_element_id": PARENT_ID,
        "parent_path_sha256": hashlib.sha256(parent["d"].encode()).hexdigest(),
        "native_size": [scene["width_px"],scene["height_px"]],
        "catalogue_label": scene["catalogue_label"], "plate_label": scene["plate_label"],
        "documented_panel": "Borg 7:2, panel B in the Broström/Ihrestam survey",
        "registry_mapping_status": "unresolved",
        "report_title": REPORT_TITLE, "report_url": REPORT,
        "reported_motif_counts": {"boats":11,"animals":25,"humans":1,"spears":1,"indeterminate_figures":5,"fragments":10,"cup_marks":4},
        "interpretation": "The report separately describes the human and spear. Partition only the visible source-derived parent mask. Contact strips retain unassigned ink; no hidden shaft or reconstructed body boundary is invented. Do not double-count parent and alternate parts. The report corroborates the historical panel designation, not a current register ID or exact coordinates.",
        "status": "alternate_partition_candidate", "elements": elements,
        "mask_qa": {"union_iou":1.0,"overlap_pixels":0,"parent_pixels":int(mask.sum()),"part_pixels":sum(e["pixels"] for e in elements)},
        "composition_sha256": hashlib.sha256(content).hexdigest()
    }
    (OUT/"scene.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="elements"},ensure_ascii=False,indent=2))
    print("Parts",[(e["id"],e["pixels"]) for e in elements])


if __name__ == "__main__":
    main()
