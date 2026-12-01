import json
from pathlib import Path
from xml.sax.saxutils import escape

import cv2
import numpy as np
from PIL import Image

from trace_helleristninger_candidates import masks

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"data/helleristninger-com"
BASE=SOURCE/"candidates"
OUT=SOURCE/"interpreted-pilots"

ALTA="e060c149b2ea129d"
HOLTAS="a3a114dc16f073e8"
GROUPS={
    ALTA:[
        ("upper-left-deer-1","quadruped",["dark-00002"]),
        ("upper-left-archer-and-animal","motif_group",["dark-00003"]),
        ("upper-left-deer-2","quadruped",["dark-00006","dark-00009"]),
        ("upper-left-deer-3","quadruped",["dark-00013"]),
        ("upper-left-deer-4","quadruped",["dark-00014"]),
        ("upper-middle-animal-1","quadruped",["dark-00008"]),
        ("upper-middle-animal-2","quadruped",["dark-00015"]),
        ("upper-middle-animal-3","quadruped",["dark-00017"]),
        ("upper-middle-animal-4","quadruped",["dark-00018"]),
        ("middle-antlered-animal","quadruped",["dark-00019","dark-00022"]),
        ("upper-middle-boat","boat_with_occupant",["dark-00004"]),
        ("upper-right-boat","boat_with_occupant",["dark-00007","dark-00011","dark-00012"]),
        ("middle-right-boat","boat_with_occupants",["dark-00024"]),
        ("lower-blue-animal-1","quadruped",["blue-00001","blue-00002"]),
        ("lower-blue-animal-2","quadruped",["blue-00003"]),
        ("lower-anthropomorph-with-object","anthropomorph_with_object",["dark-00041"]),
        ("lower-right-object","unclassified_object",["dark-00042","dark-00056"])
    ],
    HOLTAS:[
        ("blue-animal-central","quadruped",["blue-00001","blue-00002","blue-00003","blue-00004","blue-00005","blue-00006"]),
        ("blue-animal-lower","quadruped",["blue-00007","blue-00008"])
    ]
}
SCENES={
    ALTA:[
        ("upper-animal-cluster",["upper-left-deer-1","upper-left-archer-and-animal","upper-left-deer-2","upper-left-deer-3","upper-left-deer-4","upper-middle-animal-1","upper-middle-animal-2","upper-middle-animal-3","upper-middle-animal-4","middle-antlered-animal"]),
        ("upper-boat-cluster",["upper-middle-boat","upper-right-boat"]),
        ("middle-boat-group",["middle-right-boat"]),
        ("lower-animal-and-human-cluster",["lower-blue-animal-1","lower-blue-animal-2","lower-anthropomorph-with-object","lower-right-object"])
    ],
    HOLTAS:[("highlighted-animal-observations",["blue-animal-central","blue-animal-lower"])]
}
SPLIT_POLYGONS={
    "bow-and-archer":[(576,423),(626,423),(627,495),(571,495)],
    "raised-object":[(627,387),(763,387),(763,426),(725,433),(668,431),(627,420)],
    "standing-anthropomorph":[(658,420),(733,420),(734,453),(717,490),(712,501),(685,501),(688,478),(683,455),(658,440)]
}


def write_svg(path,w,h,items):
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" fill-rule="evenodd">']
    for item in items:
        parts.append(f'<g id="{escape(item["id"])}"><title>{escape(item["motif_class"])}</title>')
        for d in item["paths"]:
            parts.append(f'<path fill="black" d="{d}"/>')
        parts.append('</g>')
    parts.append('</svg>')
    path.write_text("\n".join(parts),encoding="utf-8")


def split_boat(folder, source, lookup, items):
    inventory=json.loads((SOURCE/"inventory.json").read_text(encoding="utf-8"))
    raw=next(x for x in inventory["images"] if x["sha256"]==source["source_sha256"])
    rgb=np.array(Image.open(SOURCE/raw["file"]).convert("RGB"))
    mask=masks(rgb,"image030b.jpg")["dark"]
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    target=lookup["dark-00024"]
    idx=next(i for i,x in enumerate(stats) if list(x[:4])==target["bbox"] and int(x[4])==target["pixel_area"])
    region=(labels==idx).astype(np.uint8)*255
    remaining=region.copy()
    parent=next(i for i in items if i["id"]=="middle-right-boat")
    parts=[]
    masks_used=[]
    for name,polygon in SPLIT_POLYGONS.items():
        selection=np.zeros_like(region)
        cv2.fillPoly(selection,[np.array(polygon,np.int32)],255)
        fragment=cv2.bitwise_and(remaining,selection)
        remaining=cv2.bitwise_and(remaining,cv2.bitwise_not(fragment))
        masks_used.append((name,fragment))
    masks_used.append(("boat-hull-and-unassigned-contact-regions",remaining))
    combined=np.zeros_like(region)
    for name,part in masks_used:
        assert np.count_nonzero(part)>0
        assert not np.any(cv2.bitwise_and(combined,part))
        combined=cv2.bitwise_or(combined,part)
        contours,_=cv2.findContours(part,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        paths=[]
        for c in contours:
            pts=c.reshape(-1,2)
            if len(pts)>=3:
                paths.append("M"+" L".join(f"{x},{y}" for x,y in pts)+" Z")
        assert paths
        item={"id":name,"motif_class":name,"review_status":"candidate","parent_id":parent["id"],
              "paths":[" ".join(paths)],"pixel_area":int(np.count_nonzero(part)),
              "evidence":"Manually selected source pixels; cut boundaries at contacts are provisional, not inferred missing geometry."}
        parts.append(item)
        write_svg(folder/(name+".svg"),source["width_px"],source["height_px"],[item])
    assert np.array_equal(combined,region)
    parent["parts"]=parts
    print("Boat partition:",len(parts),"non-overlapping component masks; exact pixel union.",flush=True)


def main():
    for key,groups in GROUPS.items():
        source=json.loads((BASE/key/"elements.json").read_text(encoding="utf-8"))
        lookup={x["element_id"].split("-",1)[1]:x for x in source["elements"]}
        folder=OUT/key
        folder.mkdir(parents=True,exist_ok=True)
        w,h=source["width_px"],source["height_px"]
        assigned=set()
        items=[]
        for name,kind,ids in groups:
            assert not assigned.intersection(ids)
            assigned.update(ids)
            paths=[lookup[i]["d"] for i in ids]
            item={"id":name,"motif_class":kind,"review_status":"candidate",
                  "source_fragments":[lookup[i]["element_id"] for i in ids],
                  "paths":paths,"evidence":"Visual inspection of the supplied source tracing; motif identity and grouping are provisional."}
            items.append(item)
            write_svg(folder/(name+".svg"),w,h,[item])
        remaining=[x for k,x in lookup.items() if k not in assigned]
        for x in remaining:
            items.append({"id":x["element_id"],"motif_class":"unclassified_fragment",
                          "review_status":"unreviewed","source_fragments":[x["element_id"]],
                          "paths":[x["d"]]})
        assert sum(len(i["source_fragments"]) for i in items)==len(lookup)
        if key==ALTA:
            split_boat(folder,source,lookup,items)
        write_svg(folder/"composition.svg",w,h,items)
        scenes=[{"id":i,"member_ids":members,"review_status":"candidate",
                 "evidence":"Spatial group in this source frame only; contemporaneity and narrative relationship are not established."}
                for i,members in SCENES[key]]
        (folder/"scene.json").write_text(json.dumps({"source_url":source["source_url"],
             "source_sha256":source["source_sha256"],"width_px":w,"height_px":h,
             "source_composition_id":key,"review_status":"candidate","scenes":scenes,
             "elements":items},indent=2),encoding="utf-8")
        print(key,len(groups),"candidate motif groups;",len(scenes),"spatial groupings;",len(remaining),"unclassified fragments",flush=True)


if __name__=="__main__":
    main()
