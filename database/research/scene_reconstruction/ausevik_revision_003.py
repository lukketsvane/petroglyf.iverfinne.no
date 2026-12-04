import hashlib
import io
import json
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from reconstruct import masks, contour_path

ROOT = Path(__file__).resolve().parents[5]
SHA = "306072b720f914f35c243af7a2728184ba64defaa4aa8f65326b4dd0e4092cad"
SCENE = "hs-" + SHA[:24]
SOURCE = ROOT / "data/helleristninger-com/raw/97d41c9931ae-image032c.jpg"
OLD = ROOT / "data/nordic-scenes/batch-002" / SCENE
OUT = ROOT / "data/nordic-scenes/ausevik-review/pending-figma-revision-003"
GROUPS = {
    27: ("small outlined animal-like form", [101]),
    31: ("upper vessel-like outline and upright marks", [14,15,16,17,18,20,21,27,30,31]),
    32: ("nested U-shaped lines", [34,35,36,37,38]),
    33: ("parallel curving lines with tapered end", [54,66,70,72,76]),
    34: ("bowl-like divided outline", [104]),
    36: ("forked horizontal form", [80]),
    44: ("upper striped form", [23,29]),
    43: ("corrected upper concentric form", [3,4]),
    40: ("corrected right concentric form", [128,129,130,135,137,145,152,155,160,195]),
}

CORRECTIONS = {43: 2, 40: 3}

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def render(svg):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode()))).convert("RGBA"))[:,:,3] >= 128

def svg(elements):
    return '<svg xmlns="http://www.w3.org/2000/svg" width="2226" height="884" viewBox="0 0 2226 884">' + ''.join(f'<path id="{e["element_id"]}" d="{e["path_d"]}" fill="#161616" fill-rule="evenodd"/>' for e in elements) + '</svg>'

assert sha(SOURCE) == SHA
rgb = np.asarray(Image.open(SOURCE).convert("RGB"))
assert rgb.shape == (884,2226,3)
old = json.loads((OLD/"elements.json").read_text(encoding="utf8"))
recipes = json.loads(Path(__file__).with_name("helleristninger-recipes.json").read_text(encoding="utf8"))
def seek(obj):
    if isinstance(obj,dict):
        if obj.get("site") == "Ausevik" and "threshold" in obj:
            return obj
        for v in obj.values():
            result=seek(v)
            if result is not None: return result
    elif isinstance(obj,list):
        for v in obj:
            result=seek(v)
            if result is not None: return result
recipe=seek(recipes)
assert recipe is not None
mask=masks(rgb,recipe)["neutral"]
_, labels, stats, _ = cv2.connectedComponentsWithStats(mask,connectivity=8)
byid={e["element_id"]:e for e in old}
selected=[]
coverage=np.zeros(labels.shape,bool)
OUT.mkdir(parents=True,exist_ok=True)
(OUT/"elements").mkdir(exist_ok=True)
for number,(description,ids) in GROUPS.items():
    parents=[]
    for i in ids:
        key=f"{SCENE}-stroke-neutral-{i:05d}"
        if key in byid:
            e=byid[key]
            assert e["bbox"] == stats[i,:4].tolist()
            assert e["raster_pixels"] == int(stats[i,4])
            parents.append(key)
        else:
            assert number in CORRECTIONS
            parents.append(f"{SCENE}-motif-{CORRECTIONS[number]:03d}")
    local=np.isin(labels,ids)
    assert not np.any(local & coverage)
    coverage |= local
    ys,xs=np.where(local)
    x,y,x1,y1=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
    path,n,replay=contour_path(local[y:y1,x:x1].astype(np.uint8),x,y)
    e={"element_id":f"{SCENE}-motif-{CORRECTIONS[number]:03d}" if number in CORRECTIONS else f"new-{SCENE}-plate-{number:02d}","scene_id":SCENE,"source_id":"source:"+SHA,"source_label":number,"motif_class":"unclassified","description":description,"status":"pending_figma_sync","source_ink":"neutral","bbox":[x,y,x1-x,y1-y],"path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],"source_component_ids":sorted(set(parents)),"raster_pixels":int(local.sum()),"contour_count":n,"contour_replay_iou":replay,"evidence":"Source-plate numbered region, visually selected ink components. Number label excluded; semantic boundaries and missing faint strokes remain uncertain."}
    candidate=svg([e])
    replay_mask=render(candidate)
    e["render_iou"]=float(np.count_nonzero(replay_mask&local)/np.count_nonzero(replay_mask|local))
    assert replay>=0.999999 and e["render_iou"]>=0.95
    (OUT/"elements"/(e["element_id"]+".svg")).write_text(candidate,encoding="utf8")
    selected.append(e)
    print(number,e["raster_pixels"],round(e["render_iou"],5))
candidate=svg(selected)
union=render(candidate)
iou=float(np.count_nonzero(union&coverage)/np.count_nonzero(union|coverage))
assert iou>=0.95
(OUT/"additional-candidate.svg").write_text(candidate,encoding="utf8")
previous=[e for e in old if e["status"]=="candidate_element" and e["element_id"] not in {f"{SCENE}-motif-{i:03d}" for i in CORRECTIONS.values()}]
combined=svg(previous+selected)
(OUT/"proposed-composition.svg").write_text(combined,encoding="utf8")
overlay=rgb.copy()
overlay[coverage]=[26,112,190]
Image.fromarray(overlay).save(OUT/"source-overlay.png")
Image.fromarray(np.where(render(combined),0,255).astype(np.uint8)).save(OUT/"candidate-preview.png")
meta={"scene_id":SCENE,"source_sha256":SHA,"source_image_url":"https://helleristninger.com/helleristninger.fld/image032c.jpg","native_viewbox":[0,0,2226,884],"reference":"Anders Hagen (1970), numbered panel tracing","status":"pending_figma_sync","figma_board_node":"9:110","prior_candidate_node":"9:116","new_elements":len(selected)-len(CORRECTIONS),"corrected_elements":len(CORRECTIONS),"unchanged_previous_local_candidates":len(previous),"excluded_modern_number_components":[1,2,208,214],"selected_source_pixels":int(coverage.sum()),"combined_new_render_iou":iou,"source_component_count":sum(len(v[1]) for v in GROUPS.values()),"elements":selected,"files":{p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob("*")) if p.is_file() and p.name!="manifest.json"}}
(OUT/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")
print("DRAFT ONLY",len(selected)-len(CORRECTIONS), "new regions and",len(CORRECTIONS),"corrections",meta["source_component_count"],"selected components",iou,sha(OUT/"manifest.json"))
