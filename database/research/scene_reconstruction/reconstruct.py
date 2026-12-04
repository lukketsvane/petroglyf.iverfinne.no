import argparse
from collections import Counter, defaultdict
import hashlib
from html import escape
import json
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
RECIPES = HERE / "helleristninger-recipes.json"
SVG = "http://www.w3.org/2000/svg"

PHOTO = {0,1,2,26,28,29,31,32,33,34,36,37,51,59,64,67,89}
PENDING = {12,13,25,30,45,48,58,71,75,80}
COMPARISON = {3,7,8,9,23,24,35,38,40,41,42,46,49,52,53,54,55,56,65,66,69,73,81,82,91}
MAP = {4,5,6,10,11,14,15,16,17,18,19,20,21,22,50,70,83,85,87,88,90,92}
OTHER = {39,43,44,47}


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rect_pixels(rect, width, height):
    x0,y0,x1,y1 = rect
    return (max(0, int(x0*width)), max(0, int(y0*height)), min(width, int(np.ceil(x1*width))), min(height, int(np.ceil(y1*height))))


def masks(rgb, recipe):
    h,w = rgb.shape[:2]
    r,g,b = rgb.astype(np.int16).transpose(2,0,1)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    blue = (b-r>27)&(b-g>19)&(r<175)&(g<190)
    neutral = (gray<recipe["threshold"])&((np.maximum.reduce([r,g,b])-np.minimum.reduce([r,g,b])<45)|((r<75)&(g<75)&(b<75)))&~blue
    if recipe.get("brown"):
        neutral |= (gray<recipe["threshold"]) & (r>g) & (g>b) & (r-b<110) & ~blue
    crop = np.zeros((h,w),dtype=bool)
    x,y,x1,y1=rect_pixels(recipe["crop"],w,h)
    crop[y:y1,x:x1]=True
    return {"neutral": (neutral&crop).astype(np.uint8), "blue": (blue&crop).astype(np.uint8)}


def contour_path(mask, x, y):
    if not np.any(mask):
        return "", 0, 1.0
    scaled = cv2.resize(mask, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    contours,_ = cv2.findContours(scaled,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    result = np.zeros_like(scaled)
    cv2.drawContours(result, contours, -1, 1, cv2.FILLED)
    union=np.count_nonzero(result|scaled)
    iou=np.count_nonzero(result&scaled)/max(1,union)
    def number(n):
        return str(int(n)) if n==int(n) else f"{n:.2f}".rstrip("0")
    paths=[]
    for c in contours:
        points=c.reshape(-1,2)
        if len(points)<3:
            raise ValueError("Degenerate contour after twofold raster expansion")
        pts=[f"{number(x+(a+.5)/2)} {number(y+(b+.5)/2)}" for a,b in points]
        paths.append("M"+"L".join(pts)+"Z")
    return "".join(paths), len(contours), iou


def svg(path, view_box, elements, title, *, unresolved=True):
    parts=[f'<svg xmlns="{SVG}" viewBox="{view_box}"><title>{escape(title)}</title>']
    for status in ("candidate_element","unresolved_stroke"):
        if status=="unresolved_stroke" and not unresolved:
            continue
        parts.append(f'<g id="{status}" fill="'+("#161616" if status=="candidate_element" else "#777777")+'">')
        for e in elements:
            if e["status"]!=status:
                continue
            parts.append(f'<path id="{e["element_id"]}" data-layer="{e["source_ink"]}" d="{e["path_d"]}" fill-rule="evenodd"/>')
        parts.append("</g>")
    parts.append("</svg>")
    path.write_text("\n".join(parts)+"\n",encoding="utf-8")


def classify_component(bbox, area, color, recipe, width, height):
    x,y,bw,bh=bbox
    def contains(rect, padding=0):
        x0,y0,x1,y1=rect_pixels(rect,width,height)
        return x>=x0-padding and y>=y0-padding and x+bw<=x1+padding and y+bh<=y1+padding
    for rect in recipe.get("exclude",[]):
        if contains(rect,2):
            return "excluded",None
    lx,ly=recipe.get("labelSize",[0,0])
    for cx,cy in recipe.get("labels",[]):
        if contains([cx-lx,cy-ly,cx+lx,cy+ly],2) and bw<width*.032 and bh<height*.031:
            return "excluded",None
    matches=[i for i,(kind,name,rect,ink) in enumerate(recipe.get("regions",[])) if color==ink and contains(rect)]
    if len(matches)==1 and area>=3:
        return "candidate", matches[0]
    return "unresolved", None


def trace(raw, record, recipe, output):
    with Image.open(raw) as image:
        rgb=np.array(image.convert("RGB"))
    h,w=rgb.shape[:2]
    source_sha=digest(raw.read_bytes())
    if source_sha!=record["sha256"]:
        raise ValueError("Source hash mismatch: "+str(raw))
    scene_id="hs-"+source_sha[:24]
    dest=output/scene_id
    dest.mkdir()
    (dest/"elements").mkdir()
    layers=masks(rgb,recipe)
    groups=defaultdict(list)
    masks_by_color={}
    excluded_pixels=0
    input_pixels=0
    for color,mask in layers.items():
        n,labels,stats,centroids=cv2.connectedComponentsWithStats(mask,connectivity=8)
        masks_by_color[color]=labels
        input_pixels+=int(mask.sum())
        for i in range(1,n):
            x,y,bw,bh,area=map(int,stats[i])
            status,index=classify_component((x,y,bw,bh),area,color,recipe,w,h)
            if status=="excluded":
                excluded_pixels+=area
                continue
            key=(color,status,index if status=="candidate" else i)
            groups[key].append((i,x,y,bw,bh,area))
    elements=[]
    retained=np.zeros((h,w),np.uint8)
    preview=np.full((h,w,3),255,np.uint8)
    total_pixels=0
    for (color,status,index),components in sorted(groups.items(),key=lambda t:t[0]):
        x=min(c[1] for c in components); y=min(c[2] for c in components)
        right=max(c[1]+c[3] for c in components); bottom=max(c[2]+c[4] for c in components)
        labels=masks_by_color[color][y:bottom,x:right]
        crop=np.isin(labels,[c[0] for c in components]).astype(np.uint8)
        pixels=int(crop.sum())
        assert pixels==sum(c[5] for c in components)
        assert not np.any(retained[y:bottom,x:right]&crop)
        retained[y:bottom,x:right]|=crop
        total_pixels+=pixels
        path,contours,iou=contour_path(crop,x,y)
        assert path and iou>=.999999, (scene_id,index,iou)
        if status=="candidate":
            kind,name,_,_=recipe["regions"][index]
            eid=f"{scene_id}-motif-{index+1:03d}"
            evidence="Visually selected source-image region; retained connected ink components fit the region. Semantic interpretation and motif boundaries remain candidates."
            state="candidate_element"
            preview[y:bottom,x:right][crop.astype(bool)]=[18,18,18] if color=="neutral" else [27,79,184]
        else:
            kind="unclassified"
            name="Unassigned connected ink component"
            eid=f"{scene_id}-stroke-{color}-{index:05d}"
            evidence="Connected ink only. May be a motif, part of a motif, crossing trace, label, page mark or noise. Not a distinct carving."
            state="unresolved_stroke"
            preview[y:bottom,x:right][crop.astype(bool)]=[145,145,145] if color=="neutral" else [93,131,191]
        elements.append({"element_id":eid,"scene_id":scene_id,"motif_class":kind,"description":name,"status":state,"source_ink":color,"bbox":[x,y,right-x,bottom-y],"path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],"component_count":len(components),"contour_count":contours,"raster_pixels":pixels,"contour_replay_iou":iou,"evidence":evidence})
    assert total_pixels+excluded_pixels==input_pixels
    assert int(retained.sum())==total_pixels
    # Individual candidate motifs are standalone SVGs. Unresolved components remain
    # individually addressable in the JSON without thousands of tiny files.
    for e in elements:
        if e["status"]=="candidate_element":
            svg(dest/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    svg(dest/"scene.svg",f"0 0 {w} {h}",elements,"Source composition: "+recipe["site"])
    svg(dest/"candidate-motifs.svg",f"0 0 {w} {h}",elements,"Candidate motif regions: "+recipe["site"],unresolved=False)
    Image.fromarray(preview).save(dest/"preview.png")
    write_json(dest/"elements.json",elements)
    selected=sum(e["status"]=="candidate_element" for e in elements)
    missing=[recipe["regions"][i][1] for i in range(len(recipe.get("regions",[]))) if not any(e["element_id"].endswith(f"-motif-{i+1:03d}") for e in elements)]
    info={"scene_id":scene_id,"frame_id":"frame:"+source_sha,"source_id":"source:"+source_sha,"site":recipe["site"],"country":recipe["country"],"source_page":"https://helleristninger.com/","source_image_url":record["url"],"source_sha256":source_sha,"reference":recipe["reference"],"source_width_px":w,"source_height_px":h,"coordinate_system":"source_image_px_x_right_y_down","coverage_status":"partial_or_unknown","composition_note":recipe.get("composition_note","Source-frame arrangement, not an inferred archaeological event."),"review_status":"candidate","method":"Visually selected plate, colour-separated native-pixel thresholding and component vectorisation; candidate element regions manually specified; unassigned ink kept separately.","input_ink_pixels":input_pixels,"explicitly_excluded_pixels":excluded_pixels,"retained_ink_pixels":total_pixels,"candidate_elements":selected,"unresolved_strokes":len(elements)-selected,"candidate_region_misses":missing,"scene_svg":f"{scene_id}/scene.svg","element_records":f"{scene_id}/elements.json"}
    write_json(dest/"scene.json",info)
    return info


def inventory_disposition(i):
    for indices,status in [(PHOTO,"photographic_source_needs_trace"),(PENDING,"scene_or_plate_needs_review"),(COMPARISON,"comparison_not_single_scene"),(MAP,"map_or_geographic_document"),(OTHER,"other_non_scene_material")]:
        if i in indices:
            return status
    return "needs_visual_review"


def verify(output):
    manifest=json.loads((output/"MANIFEST.json").read_text(encoding="utf8"))
    seen=set()
    for scene in manifest["scenes"]:
        sid=scene["scene_id"];folder=output/sid
        assert sid not in seen
        seen.add(sid)
        elements=json.loads((folder/"elements.json").read_text(encoding="utf8"))
        assert len({e["element_id"] for e in elements})==len(elements)
        assert sum(e["raster_pixels"] for e in elements)==scene["retained_ink_pixels"]
        assert sum(e["status"]=="candidate_element" for e in elements)==scene["candidate_elements"]
        assert all(e["scene_id"]==sid and e["contour_replay_iou"]>=.999999 and e["transform"]==[1,0,0,1,0,0] for e in elements)
        for e in elements:
            x,y,w,h=e["bbox"]
            assert 0<=x<x+w<=scene["source_width_px"] and 0<=y<y+h<=scene["source_height_px"]
            assert re.fullmatch(r"[MLZ0-9. \-]+",e["path_d"])
        tree=ElementTree.parse(folder/"scene.svg").getroot()
        paths=list(tree.iter("{"+SVG+"}path"))
        assert {p.get("id"):p.get("d") for p in paths}=={e["element_id"]:e["path_d"] for e in elements}
        for e in elements:
            if e["status"]=="candidate_element":
                t=ElementTree.parse(folder/"elements"/(e["element_id"]+".svg"))
                assert next(t.iter("{"+SVG+"}path")).get("d")==e["path_d"]
    for file,sha in manifest["files"].items():
        assert digest((output/file).read_bytes())==sha, file
    return manifest


def build(source,output):
    recipes=json.loads(RECIPES.read_text(encoding="utf8"))
    inventory=json.loads((source/"inventory.json").read_text(encoding="utf8"))
    assert digest((source/"index.html").read_bytes())==inventory["source_sha256"]
    assert inventory["source_sha256"]==recipes["source_snapshot_sha256"], "Source snapshot changed; re-review recipes"
    assert digest(json.dumps([r["url"] for r in inventory["images"]],separators=(",",":")).encode())==recipes["inventory_url_order_sha256"], "Inventory order changed; re-review coverage dispositions"

    by_name={Path(r["url"]).name:r for r in inventory["images"]}
    chosen={r["file"] for r in recipes["plates"]}
    assert chosen<=by_name.keys()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scene-stage-",dir=output.parent) as temp:
        stage=Path(temp)/"result";stage.mkdir()
        scenes=[]
        for recipe in recipes["plates"]:
            record=by_name[recipe["file"]]
            scene=trace(source/record["file"],record,recipe,stage)
            scenes.append(scene)
            print(f'{scene["site"]}: {scene["candidate_elements"]} candidate motifs, {scene["unresolved_strokes"]} unresolved components, {len(scene["candidate_region_misses"])} region misses',flush=True)
        coverage=[{"source_image_url":r["url"],"source_sha256":r.get("sha256"),"disposition":"candidate_scene_reconstructed" if Path(r["url"]).name in chosen else inventory_disposition(i)} for i,r in enumerate(inventory["images"])]
        write_json(stage/"coverage.json",{"source_page":inventory["source_url"],"snapshot_sha256":inventory["source_sha256"],"images":coverage,"linked_site_entries_pending":len(inventory["site_entries"]),"note":"The dispositions describe this snapshot, not a comprehensive Nordic archaeological inventory."})
        # A single review board shows every generated composition without source image files.
        sheet=Image.new("RGB",(1440,((len(scenes)+2)//3)*315),"white");draw=ImageDraw.Draw(sheet)
        for i,scene in enumerate(scenes):
            img=Image.open(stage/scene["scene_id"]/"preview.png");img.thumbnail((464,280))
            x=i%3*480;y=i//3*315
            sheet.paste(img,(x+(480-img.width)//2,y))
            draw.text((x+8,y+281),f'{scene["site"]} | {scene["candidate_elements"]} candidate regions',fill="#111")
            draw.text((x+8,y+296),"Grey: unassigned ink, not separate verified motifs",fill="#555")
        sheet.save(stage/"review-board.png")
        summary={"source_images":len(coverage),"scene_candidates":len(scenes),"countries":dict(Counter(s["country"] for s in scenes)),"candidate_elements":sum(s["candidate_elements"] for s in scenes),"unresolved_strokes":sum(s["unresolved_strokes"] for s in scenes),"region_misses":sum(len(s["candidate_region_misses"]) for s in scenes),"dispositions":dict(Counter(r["disposition"] for r in coverage)),"linked_site_entries_pending":len(inventory["site_entries"])}
        manifest={"schema_version":1,"summary":summary,"source_snapshot_sha256":inventory["source_sha256"],"scenes":scenes,"files":{p.relative_to(stage).as_posix():digest(p.read_bytes()) for p in sorted(stage.rglob("*")) if p.is_file()}}
        write_json(stage/"MANIFEST.json",manifest)
        verify(stage)
        stage.rename(output)
    return summary


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["build","check"])
    parser.add_argument("--source",type=Path,required=False)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    if a.action=="build":
        if a.source is None:
            parser.error("--source is required for build")
        result=build(a.source,a.output)
    else:
        result=verify(a.output)["summary"]
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
