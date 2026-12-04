import argparse
import io
import json
from pathlib import Path
import cairosvg
import numpy as np
from PIL import Image

def render_check(output):
    manifest=json.loads((output/"MANIFEST.json").read_text(encoding="utf8"))
    report=[]
    for scene in manifest["scenes"]:
        folder=output/scene["scene_id"]
        with Image.open(folder/"preview.png") as im:
            source=np.any(np.asarray(im.convert("RGB"))<255,axis=2)
        w,h=scene["source_width_px"],scene["source_height_px"]
        rendered=cairosvg.svg2png(url=str(folder/"scene.svg"),output_width=w,output_height=h)
        with Image.open(io.BytesIO(rendered)) as im:
            mask=np.asarray(im.convert("RGBA"))[:,:,3]>=128
        intersection=int(np.count_nonzero(source&mask))
        union=int(np.count_nonzero(source|mask))
        iou=intersection/max(1,union)
        report.append({"scene_id":scene["scene_id"],"site":scene["site"],"native_render_iou":iou,"retained_pixels":int(source.sum())})
        print(f'{scene["site"]}: rendered SVG IoU {iou:.5f}',flush=True)
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args()
    report=render_check(a.output)
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Minimum rendered IoU:",min(r["native_render_iou"] for r in report))
