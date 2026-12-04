import hashlib
import io
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from reconstruct import masks

BASE = Path(subprocess.check_output(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()).resolve().parent / "database/data"
SHA="d0ba9ebaec4bbc975b57c6ed46ed7e7e96d5732cdb6ae09b8ed96cf5a63c06cc"
SID="hs-"+SHA[:24]
SOURCE=BASE/"helleristninger-com/raw/6cc9cca127ae-image034.jpg"
OUT=BASE/"nordic-scenes/tessem-review-001"
ARCHIVE=BASE/"nordic-scenes/batch-002"/SID
OLD_C=OUT/"figma-base-candidate.svg"
OLD_U=OUT/"figma-base-unresolved.svg"
C_SHA="44c9d2066a75086ba2ff79e3ff706457a1ecc68e6bcfe5761fc013fed61fc06f"
U_SHA="8b923ce53ba3a26e24c938f27e21a45fe879f0f5040b591fc41bb3b0a3f93b4f"
NS="http://www.w3.org/2000/svg"
TAG="{"+NS+"}"
BOX="0 0 1342 936"
ET.register_namespace("",NS)

GROUPS=[
    ("upper-touching-group","Upper connected group with intersecting outlines",[10],False),
    ("upper-angular-mark","Isolated open angular outline",[12],False),
    ("upper-right-animal","Upper-right animal-like form",[14],True),
    ("upper-branched-line","Upper open branching contour",[15],False),
    ("upright-bent-form","Bent upright form with adjacent dot retained separately",[17],False),
    ("crossed-figure","Small crossed figure at right",[20],True),
    ("upper-left-oval","Small oval consisting of two visible strokes",[21,23],True),
    ("central-right-branching-figure","Prominent branching figure",[25],True),
    ("right-lower-animal","Animal-like outline below the right upper group",[27],True),
    ("small-open-curve","Small open curved mark",[29],False),
    ("left-upright-figure","Left of the two independent central upright figures",[31],True),
    ("right-upright-figure","Right of the two independent central upright figures",[32],True),
    ("right-comb-form","Right open comb-like contour",[37],False),
    ("central-crossbar","Central transverse bar and upright stroke",[38],False),
    ("long-boat","Long curved vessel outline with upright strokes",[40],True),
    ("central-looped-form","Central looped outline below crossbar",[41],False),
    ("right-looped-form","Right isolated looped form",[45],True),
    ("lower-right-animal","Lower-right animal-like form; adjacent dot withheld",[49],True),
    ("spiral-and-stem","Concentric outline joined to a curved stem; identity unresolved",[51],False),
    ("left-branching-mark","Isolated lower-left branching contour",[52],True),
    ("small-lower-animal","Small lower animal-like figure",[55],True),
    ("lower-zigzag","Open lower zigzag contour",[58],False),
    ("lower-left-vessel-group","Lower-left vessel-like contour and attached strokes, counted as one group",[61],True),
    ("lower-open-u","Lower open U-shaped mark",[63],False),
    ("lower-divided-ring","Lower ring with intersecting internal divisions",[64],True),
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def paths(p):
    root=ET.parse(p).getroot()
    assert root.get("viewBox")==BOX
    parent={c:n for n in root.iter() for c in n}
    out=[]
    for n in root.iter(TAG+"path"):
        assert n.get("id") and n.get("d") and n.get("fill-rule")=="evenodd"
        q=n
        while q is not None:
            assert not q.get("transform"),q.attrib
            q=parent.get(q)
        out.append({"element_id":n.get("id"),"path_d":n.get("d"),"fill":n.get("fill")})
    assert len(out)==len({r["element_id"] for r in out})
    return out

def svg(records):
    root=ET.Element(TAG+"svg",{"width":"1342","height":"936","viewBox":BOX})
    for r in records:
        ET.SubElement(root,TAG+"path",{"id":r["element_id"],"d":r["path_d"],"fill":r["fill"],"fill-rule":"evenodd"})
    return ET.tostring(root,encoding="utf8")

def mask(data):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA"))[:,:,3]>=128

def compare(a,b):
    return {"iou":float((a&b).sum()/(a|b).sum()),"different_pixels":int((a^b).sum()),"a_pixels":int(a.sum()),"b_pixels":int(b.sum())}

def build():
    assert sha(SOURCE)==SHA and sha(OLD_C)==C_SHA and sha(OLD_U)==U_SHA
    old=json.loads((ARCHIVE/"elements.json").read_text(encoding="utf8"))
    orig_c=paths(OLD_C)
    orig_u=paths(OLD_U)
    assert len(orig_c)==8 and len(orig_u)==1
    local_c=[e for e in old if e["status"]=="candidate_element"]
    residual=[e for e in old if e["status"]=="unresolved_stroke"]
    assert len(local_c)==8 and len(residual)==48
    assert {e["element_id"] for e in orig_c}=={e["element_id"] for e in local_c}
    lookup={int(e["element_id"].rsplit("-",1)[-1]):e for e in residual}
    rgb=np.array(Image.open(SOURCE).convert("RGB"))
    assert rgb.shape==(936,1342,3)
    recipe=next(p for p in json.loads(Path(__file__).with_name("helleristninger-recipes.json").read_text(encoding="utf8"))["plates"] if p["file"]=="image034.jpg")
    _,labels,stats,_=cv2.connectedComponentsWithStats(masks(rgb,recipe)["neutral"],connectivity=8)
    for i,e in lookup.items():
        assert list(map(int,stats[i,:4]))==e["bbox"] and int(stats[i,4])==e["raster_pixels"], i
    used=set()
    new=[]
    for name,desc,ids,eligible in GROUPS:
        assert not used.intersection(ids) and all(i in lookup for i in ids)
        used.update(ids)
        r={"element_id":SID+"-new-"+name,"scene_id":SID,"source_id":"source:"+SHA,"description":desc,"status":"candidate_element","review_status":"candidate_not_approved","eligible_for_milestone":eligible,"source_component_ids":[lookup[i]["element_id"] for i in ids],"path_d":"".join(lookup[i]["path_d"] for i in ids),"fill":"#755337" if not eligible else "#161616","fill_rule":"evenodd","transform":[1,0,0,1,0,0]}
        r["source_mask_comparison"]=compare(mask(svg([r])),np.isin(labels,ids))
        assert r["source_mask_comparison"]["iou"]>=.95,(name,r["source_mask_comparison"])
        new.append(r)
    remaining=[e for i,e in lookup.items() if i not in used]
    u=[{"element_id":SID+"-unresolved-001","path_d":"".join(e["path_d"] for e in remaining),"fill":"#969696","status":"unresolved_stroke","source_component_ids":[e["element_id"] for e in remaining]}]
    base_cmp=compare(mask(svg(orig_u)),mask(svg([{"element_id":e["element_id"],"path_d":e["path_d"],"fill":"#969696"} for e in residual])))
    union=compare(mask(svg(orig_c+orig_u)),mask(svg(orig_c+new+u)))
    assert base_cmp["different_pixels"]<=1 and union["different_pixels"]==0,(base_cmp,union)
    for name,records in (("new-candidates",new),("unresolved",u),("candidate",orig_c+new),("composition",orig_c+new+u)):
        (OUT/(name+".svg")).write_bytes(svg(records))
    overlay=rgb.copy()
    for r in new:
        overlay[mask(svg([r]))]=(22,110,190) if r["eligible_for_milestone"] else (193,91,30)
    Image.fromarray(overlay).save(OUT/"source-overlay.png")
    report={"source_sha256":SHA,"scene_id":SID,"source_url":"https://helleristninger.com/helleristninger.fld/image034.jpg","reference":"Grønnesby (1997), tracing as captioned","native_viewbox":BOX,"base_candidate_sha256":C_SHA,"base_unresolved_sha256":U_SHA,"prior_candidate_regions":8,"new_candidate_regions":len(new),"candidate_regions":8+len(new),"assigned_source_components":len(used),"unresolved_source_components":len(remaining),"eligible_ids":[r["element_id"] for r in new if r["eligible_for_milestone"]],"new_records":new,"prior_records":orig_c,"unresolved_records":u,"base_residual_comparison":base_cmp,"full_comparison":union,"status":"pending_figma_sync"}
    (OUT/"partition.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("new_records","prior_records","unresolved_records")},indent=2))
    print([(r["element_id"],round(r["source_mask_comparison"]["iou"],6)) for r in new])

if __name__=="__main__":
    build()
