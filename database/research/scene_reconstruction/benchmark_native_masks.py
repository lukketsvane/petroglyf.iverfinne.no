import argparse
import hashlib
import io
import json
import subprocess
import platform
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
import numpy as np
from PIL import Image

from native_mask_compare import native_pair, metrics, reference_mask, compare_native_paths, UnsupportedPath

BASE = Path(subprocess.check_output(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()).resolve().parent / "database/data"
NS = "{http://www.w3.org/2000/svg}"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def paths(p, width, height):
    root = ET.parse(p).getroot()
    assert [float(x) for x in root.get("viewBox").split()] == [0,0,width,height]
    result = {}
    def visit(n):
        if n.tag == NS+"path":
            assert n.get("id") and n.get("d") and n.get("id") not in result
            assert n.get("fill-rule") == "evenodd" and set(n.attrib) <= {"id","d","fill","fill-rule","clip-rule"}
            result[n.get("id")] = n.get("d")
        else:
            assert n.tag in (NS+"svg",NS+"g")
            assert set(n.attrib) <= {"id","width","height","viewBox","fill"}
            for k in n:
                visit(k)
    visit(root)
    return result


def exact_embedding(m, reference, box, outer):
    x,y,w,h = box
    ox,oy,ow,oh = outer
    assert ox<=x and oy<=y and x+w<=ox+ow and y+h<=oy+oh
    expected = reference[y-oy:y-oy+h,x-ox:x-ox+w]
    assert np.array_equal(m,expected)
    assert int(m.sum()) == int(reference.sum()), "Pixels outside calculated crop"


def run_case(name, a, b, width, height, bboxes=None, full_sample=None):
    ids = list(a)
    assert set(a)==set(b)
    w,h=width,height
    native = {}
    fast_seconds=0.0
    cropped_seconds=0.0
    full_seconds=0.0
    full_fast_seconds=0.0
    if bboxes is not None:
        order=sorted(ids,key=lambda k:(bboxes[k][2]*bboxes[k][3],k))
    else:
        order=ids
    if full_sample is None:
        sample=set(ids)
    else:
        sample={order[i] for i in np.linspace(0,len(order)-1,full_sample,dtype=int)}
    for k in ids:
        t=time.perf_counter()
        box,x,y=native_pair(a[k],b[k],w,h)
        score=metrics(x,y)
        seconds=time.perf_counter()-t
        fast_seconds+=seconds
        native[k]={"id":k,"native_box":box,"metrics":score}
        if bboxes is not None:
            bx,by,bw,bh=bboxes[k]
            left,top=max(0,bx-4),max(0,by-4)
            outer=(left,top,min(w,bx+bw+4)-left,min(h,by+bh+4)-top)
            t=time.perf_counter()
            rx=reference_mask(a[k],outer)
            ry=reference_mask(b[k],outer)
            rs=metrics(rx,ry)
            cropped_seconds+=time.perf_counter()-t
            exact_embedding(x,rx,box,outer)
            exact_embedding(y,ry,box,outer)
            assert score==rs
        if k in sample:
            full_fast_seconds+=seconds
            t=time.perf_counter()
            rx=reference_mask(a[k],(0,0,w,h))
            ry=reference_mask(b[k],(0,0,w,h))
            rs=metrics(rx,ry)
            full_seconds+=time.perf_counter()-t
            exact_embedding(x,rx,box,(0,0,w,h))
            exact_embedding(y,ry,box,(0,0,w,h))
            assert score==rs
            native[k]["full_reference_verified"]=True
            del rx,ry
            if sum("full_reference_verified" in n for n in native.values())%4==0:
                print(name,"full-reference pairs checked",sum("full_reference_verified" in n for n in native.values()),flush=True)
    result={"name":name,"native_size":[w,h],"path_pairs":len(ids),"full_reference_pairs":len(sample),"direct_seconds_all":fast_seconds,"full_reference_seconds_sample":full_seconds,"direct_seconds_same_sample":full_fast_seconds,"full_reference_speedup":full_seconds/full_fast_seconds,"all_mask_comparisons_exact":True,"full_reference_ids":sorted(sample)}
    if bboxes is not None:
        result.update(cropped_reference_seconds_all=cropped_seconds,cropped_reference_speedup=cropped_seconds/fast_seconds)
    print(json.dumps(result),flush=True)
    return result


def edge_checks():
    tests=[
        ("M2 2H18V18H2ZM6 6H14V14H6Z","M2 2L18 2L18 18L2 18ZM6 6L14 6L14 14L6 14Z"),
        ("M-4 -4H10V10H-4Z","M-4 -4H11V10H-4Z"),
        ("M1.25 1.25L8.75 1.25L8.75 9.25Z","M1.25 1.25L8.75 1.25L8.25 9.25Z"),
        ("M18 18H25V25H18Z","M18 18H25V24H18Z"),
        ("M1 1H5V5H1ZM20 20H22V22H20Z","M1 1H5V5H1Z"),
    ]
    for a,b in tests:
        box,x,y=native_pair(a,b,24,24)
        rx,ry=reference_mask(a,(0,0,24,24)),reference_mask(b,(0,0,24,24))
        exact_embedding(x,rx,box,(0,0,24,24))
        exact_embedding(y,ry,box,(0,0,24,24))
        assert metrics(x,y)==metrics(rx,ry)
    curve="M1 1C2 1 3 3 5 5L1 5Z"
    assert compare_native_paths(curve,curve,24,24)==metrics(reference_mask(curve,(0,0,24,24)),reference_mask(curve,(0,0,24,24)))
    try:
        native_pair(curve,curve,24,24)
    except UnsupportedPath:
        pass
    else:
        raise AssertionError("Curves must use the reference renderer")
    return len(tests)+1


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    tests=edge_checks()
    print("Synthetic regression cases passed:",tests,flush=True)
    import tessem_regions as t
    draft=json.loads((t.OUT/"partition.json").read_text(encoding="utf8"))
    expected={r["element_id"]:r["path_d"] for r in t.paths(t.OLD_C)+draft["new_records"]+draft["unresolved_records"]}
    actual={r["element_id"]:r["path_d"] for r in t.paths(t.OUT/"figma-candidate.svg")+t.paths(t.OUT/"figma-unresolved.svg")}
    tcase=run_case("Tessem: existing full-frame validator",expected,actual,1342,936)
    tcase["input_sha256"]={f.name:sha(f) for f in (t.OLD_C,t.OUT/"partition.json",t.OUT/"figma-candidate.svg",t.OUT/"figma-unresolved.svg")}
    folder=BASE/"nordic-scene-candidates/VALLA-23-1-A/8e9665770efa2d29951f91938155dd01948db0b7f118725161e91669f7afece8"
    scene=json.loads((folder/"scene.json").read_text(encoding="utf8"))
    w,h=scene["width_px"],scene["height_px"]
    local,figma=folder/"composition.svg",folder/"figma-export.svg"
    a,b=paths(local,w,h),paths(figma,w,h)
    vcase=run_case("Valla: existing cropped validator and full-frame reference",a,b,w,h,{e["id"]:e["bbox"] for e in scene["elements"]},12)
    vcase["input_sha256"]={f.name:sha(f) for f in (local,figma,folder/"scene.json")}
    now=time.perf_counter()
    def full_mask(p):
        with Image.open(io.BytesIO(cairosvg.svg2png(bytestring=p.read_bytes()))) as im:
            return np.array(im.convert("RGBA"))[:,:,3]>=128
    composition=metrics(full_mask(local),full_mask(figma))
    vcase["unchanged_full_composition_seconds"]=time.perf_counter()-now
    vcase["unchanged_full_composition_metrics"]=composition
    assert composition["different_pixels"]==0
    report={"machine":platform.node(),"python":platform.python_version(),"synthetic_regression_cases":tests,"cases":[tcase,vcase],"scope":"Independent isolated opaque filled paths only; old full-scene render and structural, source and archaeological review gates remain. Valla's actual prior validator used crops; its full-frame comparison is a reference benchmark, not its prior production time."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print("Benchmark written",args.output,flush=True)


if __name__=="__main__":
    main()
