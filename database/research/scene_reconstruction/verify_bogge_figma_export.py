import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cairosvg
import numpy as np
from PIL import Image

NS="http://www.w3.org/2000/svg"
ET.register_namespace("",NS)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def decode(s):
    a=base64.b64decode(s,validate=True)
    i=x=y=0
    parts=[]
    def varint():
        nonlocal i
        shift=n=0
        while True:
            b=a[i];i+=1
            n|=(b&127)<<shift
            if b<128:return (n>>1)^-(n&1)
            shift+=7
            assert shift<32
    def num(v):
        return f"{v/4:g}"
    while i<len(a):
        c=a[i];i+=1
        if c==2:parts.append("Z");continue
        assert c in (0,1)
        x+=varint();y+=varint()
        parts.append(("M" if c==0 else "L")+num(x)+" "+num(y))
    return "".join(parts)

def svg(rows,box):
    r=ET.Element("{"+NS+"}svg",{"width":str(box[2]),"height":str(box[3]),"viewBox":" ".join(map(str,box))})
    for name,d,fill in rows:
        ET.SubElement(r,"{"+NS+"}path",{"id":name,"d":d,"fill":fill,"fill-rule":"evenodd"})
    return ET.tostring(r,encoding="utf-8",xml_declaration=True)

def mask(data):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA"))[:,:,3]>=128

def iou(a,b):
    assert a.shape==b.shape
    n=np.count_nonzero(a|b)
    return float(np.count_nonzero(a&b)/n) if n else 1.0

def check(folder):
    meta=json.loads((folder/"scene.json").read_text(encoding="utf8"))
    elements=json.loads((folder/"elements.json").read_text(encoding="utf8"))
    transfer=json.loads((folder/"figma-transfer-00.json").read_text(encoding="utf8"))
    want={e["element_id"]:e for e in elements}
    known={r["name"]:r["id"] for g in transfer["groups"] for r in g["verified"]}
    assert set(known)==set(want) and len(want)==133
    assert all(not g["errors"] and g["count"]==len(g["verified"]) for g in transfer["groups"])
    pages=sorted((json.loads(p.read_text(encoding="utf8")) for p in folder.glob("figma-vector-export-*.json")),key=lambda p:p["start"])
    rows=[]
    cursor=0
    for p in pages:
        assert p["start"]==cursor and p["next"]-cursor==len(p["records"]) and p["total"]==len(want)
        assert p["compositionId"]==transfer["compositionId"] and [p["width"],p["height"]]==[2486,836]
        for name,d,fill,node in p["records"]:
            e=want[name]
            assert node==known[name]
            color="#969696" if e["status"]=="unresolved_stroke" else "#755337" if e["touching_group"] else "#1d4bc0" if e["source_ink"]=="blue" else "#161616"
            assert color==fill,(name,color,fill)
            rows.append((name,decode(d),fill))
        cursor=p["next"]
    assert cursor==len(want) and len(set(r[0] for r in rows))==len(want)
    assert set(r[0] for r in rows)==set(want)
    box=[0,0,2486,836]
    scores={}
    for name,d,fill in rows:
        e=want[name]
        a=svg([(name,d,fill)],e["bbox"])
        b=svg([(name,e["path_d"],fill)],e["bbox"])
        score=iou(mask(a),mask(b))
        assert score>=.99999,(name,score)
        scores[name]=score
    full=svg(rows,box)
    candidate=svg([r for r in rows if want[r[0]]["status"]=="candidate_element"],box)
    f=iou(mask(full),mask((folder/"scene.svg").read_bytes()))
    c=iou(mask(candidate),mask((folder/"candidate.svg").read_bytes()))
    assert min(f,c)>=.99999,(f,c)
    (folder/"figma-clean-composition.svg").write_bytes(full)
    (folder/"figma-clean-candidate.svg").write_bytes(candidate)
    report={"source_sha256":meta["source_sha256"],"source_image_url":meta["source_image_url"],"revision":meta["revision"],"figma_board_id":transfer["boardId"],"figma_revision_id":transfer["revisionId"],"figma_composition_id":transfer["compositionId"],"native_frame_px":box[2:],"candidate_groups":meta["candidate_elements"],"unresolved_vectors":meta["unresolved_strokes"],"touching_groups":meta["touching_groups"],"source_numbers":meta["source_numbers"],"excluded_label_pixels":meta["excluded_pixels"],"native_export_method":"Read current editable Figma vector paths and absolute transforms in five bounded responses, then serialise in the native frame; direct SVG export exceeded the service response limit.","full_raster_iou":f,"candidate_raster_iou":c,"minimum_vector_raster_iou":min(scores.values()),"figma_composition_sha256":hashlib.sha256(full).hexdigest(),"figma_candidate_sha256":hashlib.sha256(candidate).hexdigest(),"local_source_mask_render_iou":meta["render_iou"],"element_ids_to_figma_nodes":known,"status":"verified_geometry_candidate_not_archaeological_approval"}
    (folder/"figma-export-check.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="element_ids_to_figma_nodes"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    check(a.folder)
