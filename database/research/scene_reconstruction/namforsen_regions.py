import argparse
import hashlib
import io
import json
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from reconstruct import contour_path, masks, svg

SHA = "20eec1b93018a9087f48cab66ccbf150eed9b49b3696044644f32f69c0732034"
SID = "hs-" + SHA[:24]
REFERENCE_SIZE = (1980, 1248)
GROUPS = [
    ("upper-left-animal","animal","neutral",[21,25,38],(643,263,750,341)),
    ("upper-middle-fragment-a","animal fragment","neutral",[6],(901,222,955,276)),
    ("upper-middle-fragment-b","animal fragment","neutral",[14],(841,239,905,278)),
    ("upper-middle-animal","animal","neutral",[23],(844,273,943,336)),
    ("upper-right-contact","touching motif group","neutral",[15,24],(957,242,1054,307)),
    ("upper-right-fragment","fragment","neutral",[20],(1210,265,1246,296)),
    ("far-right-animal","animal","neutral",[51],(1777,420,1842,478)),
    ("far-right-outline","fragment","neutral",[47,52],(1651,408,1728,451)),
    ("left-upper-animal-fragment","animal fragment","neutral",[54],(352,429,447,460)),
    ("left-upper-animal","animal","neutral",[84],(328,457,420,511)),
    ("left-upper-outline-animal","animal","neutral",[72],(435,446,524,505)),
    ("left-tree-animal-contact","touching motif group","neutral",[110,197],(210,482,339,665)),
    ("left-middle-animal","animal","neutral",[135],(352,502,439,570)),
    ("left-lower-animal","animal","neutral",[150],(284,530,378,612)),
    ("left-right-animal","animal","neutral",[130],(474,502,574,555)),
    ("middle-upper-animal","animal","neutral",[67],(794,443,878,510)),
    ("middle-large-animal","animal","neutral",[119],(659,491,781,569)),
    ("middle-touching-animals","touching motif group","neutral",[146],(775,514,930,584)),
    ("middle-slim-animal","animal","neutral",[129],(984,499,1082,543)),
    ("middle-angular-outline","symbol","neutral",[141],(1131,504,1194,557)),
    ("middle-animal-above-boat","animal","neutral",[162],(669,562,786,628)),
    ("middle-curved-animal","animal","neutral",[184],(750,588,839,638)),
    ("middle-small-animal","animal","neutral",[180,205],(857,586,903,650)),
    ("middle-short-boat","boat","neutral",[189,203],(579,595,751,677)),
    ("middle-small-figure","uncertain figure","neutral",[247],(715,665,794,749)),
    ("middle-left-small-animal","animal","neutral",[260],(630,678,699,715)),
    ("middle-left-animal","animal","neutral",[304],(600,712,676,774)),
    ("middle-horizontal-figure","animal fragment","neutral",[254],(829,670,930,710)),
    ("middle-right-animal-a","animal","neutral",[200,240],(921,604,1023,672)),
    ("middle-right-animal-b","animal","neutral",[208],(1102,611,1197,688)),
    ("middle-right-animal-c","animal","neutral",[211],(1225,619,1320,688)),
    ("middle-right-large-animal","animal","neutral",[253,334],(922,668,1053,762)),
    ("middle-right-animal-head","animal fragment","neutral",[281],(1087,697,1150,760)),
    ("middle-right-contact","touching motif group","neutral",[231],(1265,647,1373,764)),
    ("right-hook-large","symbol","neutral",[138],(1460,503,1536,596)),
    ("right-hook-small-a","symbol","neutral",[149],(1401,525,1432,562)),
    ("right-hook-small-b","symbol","neutral",[158],(1420,551,1460,595)),
    ("right-hook-small-c","symbol","neutral",[168],(1437,570,1479,617)),
    ("right-animal-a","animal","neutral",[230],(1413,646,1497,711)),
    ("right-animal-b","animal","neutral",[222],(1495,637,1570,703)),
    ("far-left-small-animal","animal","neutral",[236,266],(107,657,158,711)),
    ("lower-left-touching-animals","touching motif group","neutral",[315],(271,724,439,785)),
    ("lower-left-boat","boat","neutral",[410,408,454],(353,791,728,869)),
    ("lower-right-boat","boat","neutral",[421,404,427,436],(944,787,1476,872)),
    ("lower-left-small-animal-a","animal","neutral",[478],(408,857,451,899)),
    ("lower-left-small-animal-b","animal","neutral",[479,480],(449,858,501,904)),
    ("lower-middle-animal-a","animal","neutral",[489],(881,877,950,918)),
    ("lower-middle-contact","touching motif group","neutral",[505],(919,896,1015,958)),
    ("lower-middle-fragment","animal fragment","neutral",[499],(1077,892,1126,928)),
    ("blue-middle-right-animal","animal","blue",[1],(1246,625,1317,665)),
    ("blue-central-animal","animal","blue",[2],(1137,671,1223,764)),
    ("blue-central-adjacent-outline","animal fragment","blue",[3],(1227,674,1284,740)),
    ("blue-boat-side-animal","animal","blue",[6],(890,790,954,856)),
    ("blue-small-boat-a","boat","blue",[7],(1125,854,1181,883)),
    ("blue-lower-left-animal-a","animal","blue",[8],(477,857,556,912)),
    ("blue-lower-left-animal-b","animal","blue",[9],(609,875,701,952)),
    ("blue-lower-middle-animal","animal","blue",[15],(1002,904,1081,968)),
    ("blue-small-boat-b","boat","blue",[16],(1110,914,1190,953)),
    ("blue-bottom-animal-a","animal","blue",[17],(487,954,589,1021)),
    ("blue-bottom-animal-b","animal","blue",[19],(706,1057,779,1111)),
    ("blue-bottom-animal-c","animal","blue",[21],(1113,1113,1189,1168)),
]
EXCLUDE = [
    (1350,437,1584,475),
    (700,750,914,823),
    (1144,883,1245,916),
    (1307,370,1332,446),
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def build(source,out):
    assert sha(source)==SHA
    assert not out.exists()
    out.mkdir(parents=True)
    (out/"elements").mkdir()
    rgb=np.array(Image.open(source).convert("RGB"))
    h,w=rgb.shape[:2]
    assert (w,h)==(2326,1466)
    layers=masks(rgb,{"threshold":165,"crop":[0,216/1248,1,1176/1248]})
    r,g,b=rgb.astype(np.int16).transpose(2,0,1)
    layers["blue"] &= ((b-r>35)&(b-g>24)).astype(np.uint8)
    layers["neutral"] &= ~(((r-g>11)&(r-b>14))|((r-g>15)&(b-g>15))).astype(np.uint8)
    lab,stats={},{}
    for color,mask in layers.items():
        n,lab[color],stats[color],_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    assert len(stats["neutral"])==640 and len(stats["blue"])==22
    def bounds(c,i):
        x,y,bw,bh,_=map(int,stats[c][i])
        return x*1980/w,y*1248/h,(x+bw)*1980/w,(y+bh)*1248/h
    def inside(b,r):
        return b[0]>=r[0] and b[1]>=r[1] and b[2]<=r[2] and b[3]<=r[3]
    excluded={c:set() for c in layers}
    for c in layers:
        for i in range(1,len(stats[c])):
            if any(inside(bounds(c,i),rect) for rect in EXCLUDE):
                excluded[c].add(i)
    excluded["blue"].update([10,11,12,13,14])
    owner={}
    for name,kind,c,ids,rect in GROUPS:
        for i in ids:
            assert i not in excluded[c] and (c,i) not in owner,(name,c,i)
            assert inside(bounds(c,i),rect),(name,i,bounds(c,i),rect)
            owner[c,i]=name
    for c in layers:
        for i in range(1,len(stats[c])):
            if i in excluded[c] or (c,i) in owner:continue
            if int(stats[c][i,4])<3:continue
            matches=[name for name,kind,color,ids,rect in GROUPS if color==c and inside(bounds(c,i),rect)]
            if len(matches)==1:owner[c,i]=matches[0]
    retained={c:layers[c]&~np.isin(lab[c],list(excluded[c])).astype(np.uint8) for c in layers}
    used=np.zeros((h,w),np.uint8)
    records=[]
    preview=np.full_like(rgb,255)
    def add(name,kind,c,ids,candidate):
        if not ids:return
        m=np.isin(lab[c],ids).astype(np.uint8)&retained[c]
        ys,xs=np.where(m)
        if not len(xs):return
        x,y,rr,bb=int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
        path,nc,iou=contour_path(m[y:bb,x:rr],x,y)
        assert path and iou>=.999999 and not np.any(used&m)
        used[:]|=m
        touch=kind=="touching motif group"
        e={"element_id":SID+"-"+name,"scene_id":SID,"motif_class":kind,
           "description":name.replace("-"," "),"source_numbers":[],"status":"candidate_element" if candidate else "unresolved_stroke",
           "source_ink":c,"touching_group":touch,"bbox":[x,y,rr-x,bb-y],
           "path_d":path,"fill_rule":"evenodd","transform":[1,0,0,1,0,0],
           "component_ids":ids,"component_count":len(ids),"contour_count":nc,
           "raster_pixels":int(m.sum()),"contour_replay_iou":iou}
        records.append(e)
        preview[m.astype(bool)]=[155,155,155] if not candidate else ([117,83,55] if touch else [29,75,192] if c=="blue" else [22,22,22])
    for name,kind,c,ids,rect in GROUPS:
        add(name,kind,c,sorted(i for color,i in owner if color==c and owner[color,i]==name),True)
    for c in layers:
        buckets={}
        for i in range(1,len(stats[c])):
            if i in excluded[c] or (c,i) in owner:continue
            x0,y0,x1,y1=bounds(c,i)
            key=(int((x0+x1)/2//500),int((y0+y1)/2//400))
            buckets.setdefault(key,[]).append(i)
        for (x,y),ids in sorted(buckets.items()):
            add(f"review-{c}-{x}-{y}","unclassified",c,ids,False)
    expected=retained["neutral"]|retained["blue"]
    assert np.array_equal(expected,used)
    assert len({e["element_id"] for e in records})==len(records)
    svg(out/"scene.svg",f"0 0 {w} {h}",records,"Namforsen G:1 source composition")
    svg(out/"candidate.svg",f"0 0 {w} {h}",records,"Namforsen G:1 candidate motifs",unresolved=False)
    for e in records:
        if e["status"]=="candidate_element":
            svg(out/"elements"/(e["element_id"]+".svg")," ".join(map(str,e["bbox"])),[e],e["description"])
    png=cairosvg.svg2png(url=str(out/"scene.svg"),output_width=w,output_height=h)
    actual=np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))[:,:,3]>=128
    iou=float(np.count_nonzero(actual&used)/np.count_nonzero(actual|used))
    assert iou>=.95,iou
    Image.fromarray(preview).save(out/"preview.png")
    annotated=rgb.copy()
    removed=(layers["neutral"]|layers["blue"])&~used
    annotated[removed.astype(bool)]=[218,45,55]
    Image.fromarray(annotated).save(out/"annotation-review.png")
    meta={"scene_id":SID,"site":"Nämforsen G:1","country":"SE","source_sha256":SHA,
          "source_image_url":"https://helleristninger.com/helleristninger.fld/image058c.jpg",
          "reference":"Gustaf Hallström (1960), source plate with editorial recolouring",
          "source_width_px":w,"source_height_px":h,"revision":"namforsen-regions-001",
          "coverage_status":"partial_or_unknown","review_status":"candidate",
          "candidate_elements":sum(e["status"]=="candidate_element" for e in records),
          "unresolved_strokes":sum(e["component_count"] for e in records if e["status"]=="unresolved_stroke"),
          "unresolved_vector_groups":sum(e["status"]=="unresolved_stroke" for e in records),
          "touching_groups":sum(e["touching_group"] for e in records),
          "excluded_components":sum(len(v) for v in excluded.values()),
          "excluded_pixels":int(removed.sum()),"retained_pixels":int(used.sum()),
          "render_iou":iou,
          "note":"Visible plate regions, not authenticated archaeological motifs. Source colours are editorial, not chronology. The heading/footer, chromatic boardwalk and brown annotations are removed by crop/colour selection; explicit caption and compass exclusions are logged separately. Faint residual marks and ambiguous contacts remain separate."}
    save(out/"elements.json",records)
    save(out/"scene.json",meta)
    save(out/"MANIFEST.json",{"scene":meta,"files":{p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*")) if p.is_file()}})
    print(json.dumps(meta,ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.output)
