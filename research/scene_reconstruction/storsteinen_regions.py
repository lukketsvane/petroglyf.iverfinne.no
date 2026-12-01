import hashlib, io, json, xml.etree.ElementTree as ET
from pathlib import Path
import cairosvg, cv2, numpy as np
from PIL import Image
from reconstruct import masks

BASE=Path(__file__).resolve().parents[5]/"data"
SHA="f593d5d16813cca2b5506141912889b40c6e093ecbb03cde9bcdbdbb45792194"
SID="hs-"+SHA[:24]
TAN="28bfbc88b213395a14dea639d31b71bf64480421ca8fe68d61153c524717894f"
TID="hs-"+TAN[:24]
NS="{http://www.w3.org/2000/svg}"
GROUPS=[
("left-upper-animal",[103],"Isolated outlined animal-like form"),
("left-mid-animal",[209],"Isolated upper outline near left edge"),
("left-lower-animal",[235],"Isolated outlined animal-like form"),
("central-left-animal",[210],"Isolated outlined quadruped-like form"),
("lower-left-solid-animal",[539],"Large solid animal-like figure"),
("lower-left-small-animal",[573],"Small animal-like figure below large solid form"),
("central-solid-figure",[289],"Isolated solid figure with projecting strokes"),
("right-upright-figure",[430],"Separate upright figure"),
("right-lower-boat",[537],"Separate curved hull with internal strokes"),
("central-upper-animal",[188],"Separate outlined animal-like figure"),
("left-upper-human",[147],"Small solid upright figure"),
("left-mid-human",[168],"Small upright figure below left animal"),
("left-lower-human",[384],"Small upright figure below dark animal"),
("lower-left-human",[543],"Small dark upright figure")]
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def svg(records,w,h):
    root=ET.Element(NS+"svg",{"width":str(w),"height":str(h),"viewBox":f"0 0 {w} {h}"})
    for r in records:
        ET.SubElement(root,NS+"path",{"id":r["element_id"],"d":r["path_d"],"fill":r.get("fill","#161616"),"fill-rule":"evenodd"})
    return ET.tostring(root,encoding="utf-8")
def mask(b): return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=b))).convert("RGBA"))[:,:,3]>=128
def iou(a,b): return float((a&b).sum()/(a|b).sum())
def main():
    out=BASE/"nordic-scenes/storsteinen-regions-001";out.mkdir(exist_ok=True)
    source=BASE/"helleristninger-com/raw/0d8fa02c3160-image127.jpg"
    assert digest(source)==SHA
    old=json.loads((BASE/"nordic-scenes/batch-002"/SID/"elements.json").read_text(encoding="utf8"))
    lookup={int(e["element_id"].rsplit("-",1)[-1]):e for e in old if e["source_ink"]=="neutral"}
    rgb=np.array(Image.open(source).convert("RGB"))
    recipe=next(p for p in json.loads(Path(__file__).with_name("helleristninger-recipes.json").read_text(encoding="utf8"))["plates"] if p["file"]=="image127.jpg")
    _,labels,stats,_=cv2.connectedComponentsWithStats(masks(rgb,recipe)["neutral"],connectivity=8)
    used=set(); records=[]; overlay=rgb.copy()
    for name,ids,desc in GROUPS:
        assert not used.intersection(ids)
        used.update(ids)
        for i in ids:
            assert list(stats[i,:4])==lookup[i]["bbox"] and stats[i,4]==lookup[i]["raster_pixels"]
        r={"element_id":SID+"-"+name,"scene_id":SID,"source_id":"source:"+SHA,"description":desc,"status":"candidate_element","review_status":"pending_figma_sync","source_component_ids":[lookup[i]["element_id"] for i in ids],"path_d":"".join(lookup[i]["path_d"] for i in ids),"fill":"#161616","transform":[1,0,0,1,0,0]}
        m=mask(svg([r],2360,778));r["source_mask_iou"]=iou(m,np.isin(labels,ids))
        print(name,r["source_mask_iou"],flush=True)
        assert r["source_mask_iou"]>=.90
        overlay[m]=[0,140,190];records.append(r)
    remaining=[e for e in old if e["element_id"] not in {lookup[i]["element_id"] for i in used}]
    assert len(remaining)+len(used)==len(old)
    (out/"candidate.svg").write_bytes(svg(records,2360,778))
    Image.fromarray(overlay).save(out/"source-overlay.png")
    report={"source_sha256":SHA,"scene_id":SID,"source_image_url":"https://helleristninger.com/helleristninger.fld/image127.jpg","figma_board":"9:366","prior_candidate":"9:372","native_viewbox":"0 0 2360 778","status":"pending_figma_sync","candidate_records":records,"unresolved_components":len(remaining),"eligibility":"No milestone credit pending live candidate export and independent review. Partial source plate; blue overlay, panel boundary, ambiguous contacts and all other marks withheld."}
    (out/"partition.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print("draft",len(records),"unresolved",len(remaining),flush=True)
    t=BASE/"nordic-scenes/tanum-eligibility-001"; archive=BASE/"nordic-scenes/batch-002"/TID
    assert digest(BASE/"helleristninger-com/raw/7749a15a9e90-image079.jpg")==TAN
    root=ET.parse(t/"figma.svg").getroot(); assert root.get("viewBox")=="0 0 1110 1294"
    paths=list(root.iter(NS+"path")); local=list(ET.parse(archive/"candidate-motifs.svg").getroot().iter(NS+"path"))
    print("Tanum paths",[(p.get("id"),p.get("fill-rule")) for p in paths],flush=True)
    assert len(paths)==len(local)==3 and {p.get("id") for p in paths}=={p.get("id") for p in local}
    def one(p):
        return svg([{"element_id":p.get("id"),"path_d":p.get("d")}],1110,1294)
    comparison={p.get("id"):iou(mask(one(p)),mask(one(next(q for q in local if q.get("id")==p.get("id"))))) for p in paths}
    assert min(comparison.values())>=.999
    print("Tanum geometry",comparison,flush=True)
    (t/"verification.json").write_text(json.dumps({"source_sha256":TAN,"figma_export_sha256":digest(t/"figma.svg"),"element_iou":comparison,"native_viewbox":root.get("viewBox")},indent=2)+"\n")
if __name__=="__main__": main()
