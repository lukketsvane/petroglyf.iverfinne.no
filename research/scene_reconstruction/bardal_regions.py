import hashlib
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from reconstruct import masks

BASE = Path(__file__).resolve().parents[5] / "data"
SHA = "e1c6ee5dee7c1bc68cc84f5776fcb530de525a23472bdb0c38b977eabbaadb30"
SID = "hs-" + SHA[:24]
SOURCE = BASE / "helleristninger-com/raw/61bb21714848-image010c.jpg"
OUT = BASE / "nordic-scenes/bardal-review-001"
ARCHIVE = BASE / "nordic-scenes/batch-002" / SID
EXPORT = OUT / "figma-base-unresolved.svg"
EXPORT_SHA = "269f84d889636a15a0be0c868d86b185a066e7438724e79ef45d273a2e0b0119"
NS = "http://www.w3.org/2000/svg"
TAG = "{" + NS + "}"
BOX = "0 0 1468 964"
ET.register_namespace("", NS)

GROUPS = [
    ("n13", "Partial animal-like outline near printed 13", [695,699,710,720,749,762,767,805], False),
    ("n19", "Partial animal-like outline near printed 19", [593,602,603,610,653,668,669,681], False),
    ("n20", "Large partial outline near printed 20", [26,47,64,82], False),
    ("n21", "Short paired curved mark near printed 21", [12], False),
    ("n30", "Separate small diamond-shaped outline beside printed 30", [815], True),
    ("n31", "Paired upright strokes beside printed 31", [812], False),
    ("n32", "Separate closed curved outline beside printed 32", [816], True),
    ("n37", "Incomplete angled outline beside printed 37", [74,76,80,106,115,124,126,150], False),
    ("n38", "Cluster of patterned marks beside printed 38", [426,427,429,453,455], False),
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def svg(records):
    root = ET.Element(TAG + "svg", {"width":"1468","height":"964","viewBox":BOX})
    for r in records:
        ET.SubElement(root, TAG+"path", {"id":r["element_id"],"d":r["path_d"],"fill":r["fill"],"fill-rule":"evenodd"})
    return ET.tostring(root, encoding="utf-8")

def mask(data):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA"))[:,:,3] >= 128

def compare(a,b):
    return {"iou":float((a&b).sum()/(a|b).sum()),"different_pixels":int((a^b).sum()),"a_pixels":int(a.sum()),"b_pixels":int(b.sum())}

def export_paths(p):
    root = ET.parse(p).getroot()
    assert root.get("viewBox")==BOX
    parent={c:n for n in root.iter() for c in n}
    nodes=list(root.iter(TAG+"path"))
    assert len(nodes)==len({n.get("id") for n in nodes})
    result=[]
    for n in nodes:
        assert n.get("id") and n.get("d") and n.get("fill-rule")=="evenodd"
        q=n
        while q is not None:
            assert not q.get("transform")
            q=parent.get(q)
        result.append({"element_id":n.get("id"),"path_d":n.get("d"),"fill":n.get("fill")})
    return result

def build():
    assert sha(SOURCE)==SHA and sha(EXPORT)==EXPORT_SHA
    old=json.loads((ARCHIVE/"elements.json").read_text(encoding="utf8"))
    assert len(old)==729 and all(e["status"]=="unresolved_stroke" and e["source_ink"]=="neutral" for e in old)
    lookup={int(e["element_id"].rsplit("-",1)[-1]):e for e in old}
    rgb=np.array(Image.open(SOURCE).convert("RGB"))
    assert rgb.shape==(964,1468,3)
    recipes=json.loads(Path(__file__).with_name("helleristninger-recipes.json").read_text(encoding="utf8"))
    recipe=next(p for p in recipes["plates"] if p["file"]=="image010c.jpg")
    _,labels,stats,_=cv2.connectedComponentsWithStats(masks(rgb,recipe)["neutral"],connectivity=8)
    for n,e in lookup.items():
        assert list(map(int,stats[n,:4]))==e["bbox"] and int(stats[n,4])==e["raster_pixels"], n
    used=set()
    candidate=[]
    for label,desc,ids,eligible in GROUPS:
        assert not used.intersection(ids) and all(i in lookup for i in ids)
        used.update(ids)
        r={"element_id":SID+"-"+label,"scene_id":SID,"source_id":"source:"+SHA,"source_numbers":label[1:].split("-"),"description":desc,"status":"candidate_element","review_status":"candidate_not_approved","eligible_for_milestone":eligible,"source_component_ids":[lookup[i]["element_id"] for i in ids],"path_d":"".join(lookup[i]["path_d"] for i in ids),"fill":"#755337" if "-" in label else "#161616","fill_rule":"evenodd","transform":[1,0,0,1,0,0],"source_pixels":int(np.isin(labels,ids).sum())}
        selected=np.isin(labels,ids)
        rendered=mask(svg([r]))
        r["source_mask_comparison"]=compare(rendered,selected)
        print(label,r["source_mask_comparison"],flush=True)
        assert r["source_mask_comparison"]["iou"]>=.95
        candidate.append(r)
    remaining=[e for n,e in lookup.items() if n not in used]
    unresolved=[]
    for k in range(0,len(remaining),400):
        chunk=remaining[k:k+400]
        unresolved.append({"element_id":SID+f"-unresolved-{k//400:02}","status":"unresolved_stroke","path_d":"".join(e["path_d"] for e in chunk),"fill":"#969696","source_component_ids":[e["element_id"] for e in chunk]})
    assert len(used)+len(remaining)==729
    prior=export_paths(EXPORT)
    assert len(prior)==2
    base_mask=mask(svg(prior))
    local_old=mask(svg([{"element_id":e["element_id"],"path_d":e["path_d"],"fill":"#777777"} for e in old]))
    base_compare=compare(base_mask,local_old)
    union_compare=compare(base_mask,mask(svg(candidate+unresolved)))
    assert base_compare["iou"]>=.99999 and union_compare["iou"]>=.99999
    for name,records in (("candidate",candidate),("unresolved",unresolved),("composition",candidate+unresolved)):
        (OUT/(name+".svg")).write_bytes(svg(records))
    overlay=rgb.copy()
    colors=[(22,110,190),(28,150,90),(193,91,30)]
    for i,r in enumerate(candidate):
        overlay[mask(svg([r]))]=colors[i%3]
    Image.fromarray(overlay).save(OUT/"source-overlay.png")
    report={"source_sha256":SHA,"scene_id":SID,"source_url":"https://helleristninger.com/helleristninger.fld/image010c.jpg","reference":"Gutorm Gjessing (1936), source plate excerpt","native_viewbox":BOX,"base_figma_export_sha256":EXPORT_SHA,"candidate_regions":len(candidate),"source_components_assigned":len(used),"source_components_unresolved":len(remaining),"milestone_eligible_ids":[r["element_id"] for r in candidate if r["eligible_for_milestone"]],"candidate_records":candidate,"unresolved_records":unresolved,"base_comparison":base_compare,"union_comparison":union_compare,"status":"pending_figma_sync"}
    (OUT/"partition.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("candidate_records","unresolved_records")},indent=2))
    print([(r["element_id"],r["source_mask_comparison"]) for r in candidate])

if __name__=="__main__":
    build()
