import io
import json
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
NORDIC=ROOT/"data/nordic-scene-candidates"
WEB=ROOT/"data/helleristninger-com/candidates"


def exact_svg(mask,folder):
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    paths=[[] for _ in range(count)]
    for y,row in enumerate(labels):
        edges=np.flatnonzero(np.diff(np.r_[0,row,0]))
        for x1,x2 in zip(edges[:-1],edges[1:]):
            label=int(row[x1])
            if label:
                w=x2-x1
                paths[label].append(f"M{x1} {y}h{w}v1h{-w}Z")
    h,w=mask.shape
    items=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">']
    for i,path in enumerate(paths[1:],1):
        if path:
            items.append(f'<path id="pixel-component-{i:05}" d="{" ".join(path)}"/>')
    items.append("</svg>")
    target=folder/"pixel-exact-composition.svg"
    target.write_text("\n".join(items),encoding="utf-8")
    result=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(url=str(target)))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(result,mask)
    return {"folder":folder.name,"components":count-1,"mask_iou":1.0}


def main():
    sample=json.loads((NORDIC/"render-qa-sample.json").read_text(encoding="utf-8"))
    results=[]
    for r in sample:
        folder=WEB/r["folder"] if (WEB/r["folder"]).exists() else NORDIC/"plates"/r["folder"]
        mask=np.asarray(Image.open(folder/"mask.png").convert("L"))>127
        results.append(exact_svg(mask,folder))
    (NORDIC/"pixel-exact-qa.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps({"pixel_exact_samples":results}),flush=True)


if __name__=="__main__":
    main()
