import argparse
import io
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"data/helleristninger-com/candidates"
NORDIC=ROOT/"data/nordic-scene-candidates"
NS={"svg":"http://www.w3.org/2000/svg"}


def check_plate(folder):
    data=json.loads((folder/"elements.json").read_text(encoding="utf-8"))
    tree=ET.parse(folder/"composition.svg").getroot()
    w,h=data["width_px"],data["height_px"]
    assert tree.attrib["viewBox"]==f"0 0 {w} {h}"
    elements=data["elements"]
    paths=tree.findall("svg:path",NS)
    assert len(paths)==len(elements)
    assert len({x["element_id"] for x in elements})==len(elements)
    for path,item in zip(paths,elements):
        assert path.attrib["id"]==item["element_id"]
        assert path.attrib["d"]==item["d"]
        x,y,bw,bh=item["bbox"]
        assert 0<=x<w and 0<=y<h and bw>0 and bh>0 and x+bw<=w and y+bh<=h
    return data


def render_check(folder):
    data=check_plate(folder)
    raw=cairosvg.svg2png(url=str(folder/"composition.svg"))
    actual=np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"))[:,:,3]>127
    expected=np.asarray(Image.open(folder/"mask.png").convert("L"))>127
    assert expected.shape==actual.shape
    intersection=int(np.count_nonzero(expected&actual))
    union=int(np.count_nonzero(expected|actual))
    score=intersection/max(1,union)
    return {"folder":folder.name,"iou":round(score,5),"fragments":len(data["elements"])}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sample-only",action="store_true")
    args=parser.parse_args()
    website=sorted(p.parent for p in WEB.glob("*/elements.json"))
    nordic=sorted(p.parent for p in (NORDIC/"plates").glob("*/elements.json"))
    folders=website+nordic
    if not args.sample_only:
        errors=[]
        for folder in folders:
            try:
                check_plate(folder)
            except Exception as exc:
                errors.append({"folder":folder.name,"error":str(exc)})
        print(json.dumps({"checked":len(folders),"structural_errors":errors}),flush=True)
        assert not errors
    sample=[WEB/"e060c149b2ea129d",WEB/"a3a114dc16f073e8"]
    if nordic:
        sample+=nordic[::max(1,len(nordic)//4)][:4]
    results=[render_check(folder) for folder in sample]
    print(json.dumps({"raster_sample":results,"minimum_iou":min(x["iou"] for x in results)}),flush=True)
    (NORDIC/"render-qa-sample.json").write_text(json.dumps(results,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
