import argparse
import hashlib
import io
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_valla_tossene import exact_runs, iou, path_for, raster, svg

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "shfa_127479": {
        "name": "SAM-TOSSENE-92-6",
        "sha": "6f29e49b021421581da8a7e350ca8bb2e9a9aa061eca045759d0d7cbb20cffba",
        "size": (8331,5257),
        "components": 181,
        "groups": [
            ("upper-double-line-boat",[5,6],"boat_composite",True),
            ("upper-small-boat",[15],"boat",True),
            ("upper-right-boat",[16],"boat",True),
            ("upper-right-small-boat",[17],"boat",True),
            ("central-upper-boat",[18],"boat",True),
            ("upper-inverted-boat",[19],"boat",True),
            ("upper-round-mark",[20],"round_mark",True),
            ("upper-curved-line",[21],"fragment",False),
            ("upper-crew-boat",[24],"boat",True),
            ("spiral-hull",[25,35],"boat_composite",True),
            ("upper-curved-hull",[27],"boat_like_fragment",False),
            ("upper-detached-mark",[28],"fragment",False),
            ("left-round-mark",[29],"round_mark",True),
            ("right-curved-hull",[30],"boat_like_fragment",False),
            ("left-wheel-bearing-composite",[31],"wheel_bearing_composite",True),
            ("left-short-curve",[33],"fragment",False),
            ("left-diagonal-mark",[36],"fragment",False),
            ("left-upper-hull-line",[37],"boat_like_fragment",False),
            ("right-upper-boat",[38],"boat",True),
            ("left-large-crew-boat",[39,45,56],"boat_composite",True),
            ("left-curved-branch",[43],"fragment",False),
            ("right-short-curve",[44],"fragment",False),
            ("left-short-line",[46],"fragment",False),
            ("left-contact-complex",[48,54,62,63],"unresolved_contact_group",False),
            ("right-contact-complex",[50,60,67,73,74,77],"unresolved_contact_group",False),
            ("right-spiral-crew-boat",[51,57],"boat_composite",True),
            ("right-round-mark-52",[52],"round_mark",True),
            ("right-round-mark-53",[53],"round_mark",True),
            ("right-round-mark-55",[55],"round_mark",True),
            ("left-block-mark",[58],"unclassified_mark",False),
            ("right-large-boat",[61],"boat",True),
            ("right-round-mark-65",[65],"round_mark",True),
            ("left-detached-figure",[66],"unresolved_figure",False),
            ("right-outer-hull",[69],"boat_like_candidate",True),
            ("right-edge-curve",[71],"fragment",False),
            ("left-lower-curved-line",[83],"boat_like_fragment",False),
            ("central-lower-boat",[84],"boat",True),
            ("left-lower-curve",[89],"fragment",False),
            ("left-overlapping-hulls",[93,99,110,111],"unresolved_contact_group",False),
            ("left-vertical-crew-boat",[95],"boat",True),
            ("right-short-horizontal-mark",[98],"fragment",False),
            ("central-internal-curve",[101],"fragment",False),
            ("right-detached-block",[103],"unclassified_mark",False),
            ("left-lower-forked-curve",[104],"unclassified_mark",False),
            ("central-round-mark",[106],"round_mark",True),
            ("left-small-fork",[107],"unclassified_mark",False),
            ("left-small-arc",[108],"fragment",False),
            ("right-lower-round-mark",[109],"round_mark",True),
            ("central-lower-curve",[112],"fragment",False),
            ("bottom-hull-135",[135],"boat_like_candidate",True),
            ("bottom-hull-136",[136],"boat_like_candidate",True),
        ],
        "scope": "Source-selected neutral dark ink. Printed title, Hallkant labels, scale, direction arrow and credits withheld; red boundary lines retained only in the source. Composite regions retain visible separated parts. Unresolved contacts and fragments are not counted toward the strict milestone.",
    },
    "shfa_117543": {
        "name": "NAMFORSEN-LAXON-D5",
        "sha": "530ba98b37d308e802765a2972962954d7894581025ceb9dd5b81d3c028a8d0c",
        "size": (2054,1035),
        "components": 60,
        "groups": [
            ("d5a-boat",[4],"boat",True),
            ("upper-mark-1",[1],"fragment",False),
            ("upper-mark-5",[5],"fragment",False),
            ("upper-mark-11",[11],"fragment",False),
            ("upper-mark-13",[13],"fragment",False),
            ("upper-mark-14",[14],"fragment",False),
            ("upper-mark-17",[17],"fragment",False),
            ("upper-forked-mark",[18],"fragment",False),
            ("upper-animal-like-22",[22],"unresolved_figure",False),
            ("upper-animal-23",[23],"animal_like_candidate",True),
            ("upper-animal-like-24",[24],"unresolved_figure",False),
            ("upper-mark-25",[25],"fragment",False),
            ("central-human-animal-contact",[27],"unresolved_contact_group",False),
            ("central-mark-28",[28],"fragment",False),
            ("central-mark-29",[29],"fragment",False),
            ("central-mark-30",[30],"fragment",False),
            ("central-animal-31",[31],"animal_like_candidate",True),
            ("left-composite-34",[34],"unresolved_contact_group",False),
            ("central-mark-35",[35],"fragment",False),
            ("right-mark-38",[38],"unresolved_figure",False),
            ("left-composite-39",[39],"unresolved_contact_group",False),
            ("central-animal-42",[42],"animal_like_candidate",True),
            ("central-mark-43",[43],"fragment",False),
            ("central-animal-44",[44],"animal_like_candidate",True),
            ("central-mark-45",[45],"fragment",False),
            ("right-mark-46",[46],"fragment",False),
            ("lower-left-boat-47",[47],"boat_like_candidate",True),
            ("lower-left-mark-48",[48],"unresolved_figure",False),
            ("right-boat-contact-complex",[50],"unresolved_contact_group",False),
            ("lower-animal-52",[52],"animal_like_candidate",True),
            ("lower-animal-53",[53],"animal_like_candidate",True),
        ],
        "scope": "Source-selected ink on the printed Laxon D:5 and D:5a documentation sheet. Printed panel labels and orientation arrows excluded. The sheet is a source composition, not proof of a single physically registered panel. Unclassified marks and unresolved composites retained as candidates but excluded from strict milestone credit.",
    },
}


def trace(source_id):
    spec=SOURCES[source_id]
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        source=dict(db.execute("SELECT * FROM sources WHERE source_id=?",(source_id,)).fetchone())
    raw=ROOT/"helleristninger"/source["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==source["sha256"]==spec["sha"]
    image=np.asarray(Image.open(raw).convert("RGB"))
    h,w=image.shape[:2]
    assert (w,h)==spec["size"]
    selected=(cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)<125)&((image.max(axis=2).astype("int16")-image.min(axis=2).astype("int16"))<60)
    n,labels,stats,_=cv2.connectedComponentsWithStats(selected.astype("uint8"),8)
    assert n-1==spec["components"]
    ids=[k for _,members,_,_ in spec["groups"] for k in members]
    assert len(ids)==len(set(ids)) and all(0<k<n for k in ids)
    out=ROOT/"data/nordic-scene-candidates"/spec["name"]/spec["sha"]
    out.mkdir(parents=True,exist_ok=True)
    (out/"elements").mkdir(exist_ok=True)
    chosen=np.zeros((h,w),dtype=bool)
    expected=np.zeros_like(chosen)
    elements=[]
    for name,members,kind,eligible in spec["groups"]:
        rects=stats[members]
        x,y=map(int,rects[:,:2].min(axis=0))
        right,bottom=map(int,(rects[:,:2]+rects[:,2:4]).max(axis=0))
        box=[x,y,right-x,bottom-y]
        target=np.isin(labels[y:bottom,x:right],members)
        assert int(target.sum())==int(rects[:,4].sum())
        assert not (chosen[y:bottom,x:right]&target).any()
        chosen[y:bottom,x:right]|=target
        for eps in (.75,.4,.15,0):
            d=path_for(target,x,y,eps)
            if d and iou(target,raster(box,d))>=.99:
                method="contour"
                break
        else:
            d=exact_runs(target,x,y)
            eps=None
            method="pixel_runs"
        rendered=raster(box,d)
        score=iou(target,rendered)
        assert score>=.99
        expected[y:bottom,x:right]|=rendered
        e=dict(id="new-"+source_id.replace("_","-")+"-"+name,source_components=members,bbox=box,d=d,motif_class=kind,
               review_status="candidate",milestone_eligible=eligible,geometry_method=method,epsilon_px=eps,
               mask_iou=score,source_pixels=int(target.sum()),rendered_pixels=int(rendered.sum()),
               intersection_pixels=int(np.logical_and(target,rendered).sum()))
        elements.append(e)
        (out/"elements"/(e["id"]+".svg")).write_bytes(svg(box,[e]))
    content=svg([0,0,w,h],elements)
    (out/"composition.svg").write_bytes(content)
    full=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=content,output_width=w,output_height=h))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(full,expected)
    preview=Image.fromarray(np.where(full,0,255).astype("uint8"))
    preview.thumbnail((1800,1400))
    preview.save(out/"preview.png")
    record={k:source[k] for k in ("source_id","site","country","sha256","rights_holder","licence","licence_url","source_url")}
    record.update(width_px=w,height_px=h,coordinate_system="native_source_pixels",review_status="candidate",complete_panel_claim=False,
        threshold_gray=125,channel_spread_lt=60,source_components_total=n-1,source_components_selected=len(ids),
        unselected_component_ids=sorted(set(range(1,n))-set(ids)),elements=elements,scope=spec["scope"],
        evidence="Source image and numbered component overlay inspected. Explicit source-specific selection and grouping. Milestone eligibility marks only visually distinct, motif-like primary candidate groups; not archaeological authentication, and subject to source-identity deduplication.",
        composition_sha256=hashlib.sha256(content).hexdigest(),
        qa={"minimum_element_iou":min(e["mask_iou"] for e in elements),"selected_mask_iou":iou(chosen,full),"composition_union_differing_pixels":int(np.count_nonzero(full!=expected))})
    (out/"scene.json").write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    summary={k:v for k,v in record.items() if k not in ("elements","unselected_component_ids")}
    summary.update(regions=len(elements),milestone_eligible=sum(e["milestone_eligible"] for e in elements),svg_bytes=len(content),element_ids=[e["id"] for e in elements])
    (out/"sync-manifest.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items() if k!="element_ids"},ensure_ascii=False,indent=2),flush=True)


def verify(source_id,board,node):
    spec=SOURCES[source_id]
    out=ROOT/"data/nordic-scene-candidates"/spec["name"]/spec["sha"]
    scene=json.loads((out/"scene.json").read_text(encoding="utf8"))
    w,h=spec["size"]
    a=(out/"composition.svg").read_bytes()
    b=(out/"figma-export.svg").read_bytes()
    ns="{http://www.w3.org/2000/svg}"
    def paths(raw):
        root=ET.fromstring(raw)
        assert list(map(float,root.attrib["viewBox"].split()))==[0,0,w,h]
        assert all(n.tag in (ns+"svg",ns+"g",ns+"path") and "transform" not in n.attrib for n in root.iter())
        pp=list(root.iter(ns+"path"))
        assert len(pp)==len({n.get("id") for n in pp})
        assert all(n.get("fill-rule")=="evenodd" and n.get("fill")=="#171717" for n in pp)
        return {n.get("id"):n.get("d") for n in pp}
    aa,bb=paths(a),paths(b)
    assert aa.keys()==bb.keys()=={e["id"] for e in scene["elements"]}
    rows=[]
    for e in scene["elements"]:
        x,y,bw,bh=e["bbox"]
        box=[x-4,y-4,bw+8,bh+8]
        l,r=raster(box,aa[e["id"]]),raster(box,bb[e["id"]])
        rows.append(dict(id=e["id"],iou=iou(l,r),differing_pixels=int(np.count_nonzero(l!=r))))
    def full(raw):
        return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=raw,output_width=w,output_height=h))).convert("RGBA"))[:,:,3]>127
    l,r=full(a),full(b)
    report=dict(source_id=source_id,source_sha256=spec["sha"],native_size=[w,h],figma_board=board,figma_candidate=node,
                figma_export_sha256=hashlib.sha256(b).hexdigest(),paths=len(rows),minimum_roundtrip_iou=min(e["iou"] for e in rows),
                sum_element_differing_pixels=sum(e["differing_pixels"] for e in rows),
                full_frame_roundtrip=dict(iou=iou(l,r),differing_pixels=int(np.count_nonzero(l!=r))),elements=rows)
    assert report["sum_element_differing_pixels"]==0 and report["full_frame_roundtrip"]["differing_pixels"]==0
    (out/"figma-roundtrip-qa.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="elements"},indent=2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["trace","verify"])
    p.add_argument("source",choices=SOURCES)
    p.add_argument("--board")
    p.add_argument("--node")
    a=p.parse_args()
    if a.action=="trace":
        trace(a.source)
    else:
        assert a.board and a.node
        verify(a.source,a.board,a.node)
