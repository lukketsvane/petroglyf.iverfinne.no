import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import numpy as np
from PIL import Image
from shapely.geometry import box, Polygon
from shapely import union_all

from trace_leirfall_scene import extract, ROOT, SOURCE_ID

OUT = ROOT / "data/nordic-scene-candidates/NR-005"
ORIGINS = [(1300,155),(1100,520),(670,575),(0,830),(660,850),(1090,500),(1480,515),(690,925),(1050,800),(1400,830),(1100,320)]
REGIONS = [
    (0,"upper-hook","unclassified",[(235,52),(272,52),(282,83),(318,99),(324,112),(240,112)]),
    (0,"2","outline",[(323,33),(391,33),(391,114),(322,114),(318,103)]),
    (0,"3","spiral",(175,99,225,150)),
    (0,"4","outline",[(136,149),(209,149),(226,158),(236,124),(249,124),(249,137),(230,173),(226,218),(136,219)]),
    (0,"5","outline",(232,150,273,195)),
    (0,"6","comb_like",(257,117,303,148),[(280,137,295,154)]),
    (0,"7","divided_outline",[(298,108),(326,108),(346,143),(350,182),(359,199),(359,212),(292,212),(292,147)],[(340,130,357,151)]),
    (0,"8","short_strokes",[(361,157),(402,157),(402,181),(387,181),(387,197),(361,197)]),
    (0,"9","outline",(463,109,507,155)),
    (0,"10","outline",(104,221,166,287)),
    (0,"11","line",(175,217,192,276)),
    (0,"12","line",[(128,330),(182,319),(222,311),(226,297),(235,298),(236,337),(211,343),(128,350)]),
    (0,"13","line",[(224,273),(252,273),(252,283),(244,285),(247,345),(254,396),(243,400),(235,365),(232,322),(229,286)]),
    (0,"14","ring",(217,360,233,379)),
    (0,"15","outline_and_mark",(265,284,300,319)),
    (0,"16","outline",[(252,318),(274,328),(275,316),(314,316),(314,354),(271,354),(253,362)]),
    (0,"17","curve",(350,234,383,256)),
    (0,"18","outline",(325,262,365,295),[(362,258,381,273)]),
    (0,"19","oval",(380,273,403,306)),
    (0,"20","angle",(324,307,344,332)),
    (0,"21","line",[(312,317),(322,317),(326,339),(329,350),(329,374),(312,377),(312,352)]),
    (0,"22","outline",(340,327,379,365)),
    (0,"23","ring",(366,309,384,327)),
    (0,"24","human_like_mark",(447,323,471,363)),
    (0,"25","outline",(475,321,513,356)),
    (0,"upper-bent-line","line",(501,304,516,324)),
    (0,"26","oval",(524,327,554,363)),
    (0,"27","outline",[(495,170),(520,170),(522,186),(562,186),(575,203),(575,285),(504,285),(495,246)]),
    (0,"28","outline",[(557,171),(646,171),(646,246),(574,250),(570,197),(557,180)]),
    (0,"29","divided_outline",(576,245,645,329)),
    (0,"30","elongated_outline",(25,409,123,430)),
    (0,"31","outline",(122,395,151,430)),
    (0,"32","outline",(150,389,173,418)),
    (0,"33","strokes",[(216,398),(240,398),(240,429),(211,429),(216,416)]),
    (0,"34","comb_like",(1,442,89,476),[(40,437,61,452)]),
    (0,"35","comb_like",(102,437,173,481),[(125,437,151,451)]),
    (0,"36","comb_like",[(170,450),(250,450),(250,484),(170,484)]),
    (0,"37","comb_like",[(168,415),(183,415),(183,425),(244,425),(244,453),(168,453)]),

    (2,"38","line",[(121,204),(149,144),(145,137),(167,137),(168,149),(157,149),(132,218),(122,218)]),
    (2,"39","curve",(108,207,150,260)),
    (2,"40","outline",(163,192,202,227)),
    (2,"41","comb_like",(157,228,246,266),[(230,251,250,266)]),
    (2,"42","strokes",(175,260,206,282)),
    (2,"43","paired_outlines",[(200,131),(233,131),(233,165),(251,165),(251,203),(200,203)]),
    (2,"44","curve",(236,108,278,161)),
    (2,"45","comb_like",[(251,159),(279,135),(304,118),(315,120),(315,142),(286,151),(268,179),(268,189),(251,189)],[(309,133,327,153)]),
    (2,"46","outline",[(269,174),(280,151),(295,145),(311,145),(311,167),(296,205),(273,205)]),
    (2,"47","outline",(281,200,311,262)),
    (2,"48","concentric_outline",(304,174,360,231)),
    (2,"49","radial_mark",[(325,127),(364,127),(364,169),(319,176),(309,176),(309,164),(323,153)],[(308,133,326,153)]),
    (2,"50","divided_outline",(350,30,438,129)),
    (2,"51","divided_outline",(423,117,457,147)),
    (2,"52","angle",(459,47,485,84)),
    (2,"53","divided_oval",(382,248,417,299)),
    (2,"54","divided_oval",(451,222,485,278)),
    (2,"55","concentric_outline",(430,278,481,325)),
    (2,"56","line_and_outline",[(482,265),(514,265),(514,298),(493,298),(493,340),(482,340)]),
    (5,"57","ring_and_stem",[(114,241),(140,241),(139,286),(112,286)]),
    (5,"58","outline",[(91,151),(195,151),(195,251),(140,257),(133,243),(108,233),(96,244),(76,244),(76,231),(90,215)]),
    (5,"59","ring",(195,153,218,177)),
    (5,"60","line",[(182,251),(190,218),(224,156),(222,146),(235,143),(239,155),(231,163),(199,224),(190,255)]),
    (5,"61","line",[(225,238),(228,197),(242,151),(239,145),(256,145),(256,156),(245,158),(234,218),(233,244)]),
    (5,"62","oval",(116,300,138,326)),
    (5,"63","comb_like",(134,271,182,324),[(173,271,191,288)]),
    (5,"64","spiral",(130,322,194,388)),
    (5,"65","concentric_outline",(214,335,254,369)),
    (5,"upper-radial-mark","radial_mark",(63,267,98,296)),

    (6,"90","strokes",(387,43,450,76)),
    (6,"91","strokes",(464,47,511,78)),
    (6,"92","curve",(271,130,315,147)),
    (6,"93","comb_like",[(268,154),(308,154),(308,148),(331,148),(331,175),(316,189),(268,189)],[(249,153,277,173)]),
    (6,"94","comb_like",(376,132,426,161),[(409,124,433,140)]),
    (6,"95","ring",(438,152,460,173)),
    (6,"96","comb_like",(462,135,510,156)),
    (6,"97","comb_like",(271,211,375,257)),
    (6,"98","comb_like",(312,175,372,219),[(343,169,367,184)]),
    (6,"99","comb_like",[(379,184),(463,184),(481,192),(481,228),(380,228)],[(425,173,450,189)]),
    (6,"100","comb_like",[(369,221),(482,221),(482,257),(369,257)]),
    (6,"101","dot_cluster",(307,304,371,366),[(329,336,363,354)]),
    (6,"102","line",(417,272,437,351)),
    (6,"103","angular_mark",(490,293,541,356),[(519,289,549,307)]),
    (6,"upper-small-ring","ring",(477,208,497,231)),
    (6,"upper-short-curve","curve",(373,355,384,380)),

    (3,"105","outline",[(293,105),(358,105),(358,140),(333,151),(303,149),(292,141)]),
    (3,"106","dotted_curved_mark",[(230,91),(257,91),(257,113),(271,131),(310,133),(310,155),(230,155)]),
    (3,"107","oval",(172,73,206,124)),
    (3,"108","divided_outline",(305,144,346,204)),
    (3,"109","line",(200,143,224,194)),
    (3,"110","dot_or_short_mark",(213,184,227,203)),
]

def ring_data(ring):
    points = [(int(x), int(y)) for x, y in list(ring.coords)[:-1]]
    keep = [p for i,p in enumerate(points) if not ((points[i-1][0]==p[0]==points[(i+1)%len(points)][0]) or (points[i-1][1]==p[1]==points[(i+1)%len(points)][1]))]
    a,b = keep[0]
    out = [f"M{a},{b}"]
    for x,y in keep[1:]:
        out.append(f"v{y-b}" if x==a else f"h{x-a}" if y==b else f"L{x},{y}")
        a,b=x,y
    return "".join(out)+"Z"

def compact(mask, x, y):
    cells=[]
    for j,row in enumerate(mask):
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        cells.extend(box(x+int(a),y+j,x+int(b),y+j+1) for a,b in zip(edges[::2],edges[1::2]))
    shape=union_all(cells)
    polys=[shape] if isinstance(shape,Polygon) else list(shape.geoms)
    return "".join(ring_data(p.exterior)+"".join(ring_data(r) for r in p.interiors) for p in polys)

def markup(viewbox, items):
    x,y,w,h=viewbox
    paths="".join(f'<path id="{p["element_id"]}" d="{p["d"]}" fill="black" fill-rule="evenodd"/>' for p in items)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{x} {y} {w} {h}">{paths}</svg>'

def render(svg):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode()))).convert("RGBA"))[:,:,3]>127

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        rec=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE_ID,)).fetchone())
    raw=ROOT/"helleristninger"/rec["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==rec["sha256"]
    source=Image.open(raw).convert("RGB")
    w,h=source.size
    assert (w,h)==(2073,2414)
    binary=np.asarray(source.convert("L"))<165
    folder=OUT/rec["sha256"]
    folder.mkdir(parents=True,exist_ok=True)
    total=np.zeros((h,w),bool)
    owner=np.zeros((h,w),np.int16)
    items=[]
    contacts=[]
    for crop,label,kind,region,*holes in REGIONS:
        x,y,mask=extract(binary,ORIGINS[crop],region,holes[0] if holes else [])
        bh,bw=mask.shape
        name="new-leirfall-iii-c-"+label
        item={"element_id":name,"source_label":label,"motif_class":kind,"review_status":"candidate","bbox":[x,y,bw,bh],"source_pixels":int(mask.sum()),"d":compact(mask,x,y)}
        assert np.array_equal(render(markup([x,y,bw,bh],[item])),mask),name
        area=owner[y:y+bh,x:x+bw]
        previous=area[mask&(area>0)]
        for n in np.unique(previous):
            contacts.append({"first":items[int(n)-1]["element_id"],"second":name,"overlap_pixels":int((previous==n).sum()),"status":"unresolved_selection_contact"})
        area[mask]=len(items)+1
        total[y:y+bh,x:x+bw]|=mask
        items.append(item)
    assert len({i["element_id"] for i in items})==len(items)
    full=markup([0,0,w,h],items)
    assert np.array_equal(render(full),total)
    (folder/"candidate.svg").write_text(full,encoding="utf-8")
    batches=[]
    batch=[]
    for item in items:
        if len(markup([0,0,w,h],batch+[item]))>36000 and batch:
            batches.append(batch);batch=[]
        batch.append(item)
    if batch:batches.append(batch)
    for i,batch in enumerate(batches):
        (folder/f"import-{i:02}.svg").write_text(markup([0,0,w,h],batch),encoding="utf-8")
    overlay=source.copy()
    overlay.paste(Image.new("RGB",(w,h),(18,65,240)),(0,0),Image.fromarray(np.where(total,190,0).astype(np.uint8)))
    overlay.save(folder/"overlay.png")
    for i in (0,2,3,5,6):
        x,y=ORIGINS[i]
        dims={0:(725,620),2:(580,545),3:(390,270),5:(420,630),6:(593,595)}[i]
        overlay.crop((x,y,x+dims[0],y+dims[1])).save(folder/f"review-{i}.png")
    result={"source_id":SOURCE_ID,"source_sha256":rec["sha256"],"source_url":rec["source_url"],"width_px":w,"height_px":h,"review_status":"candidate","scope":"partial upper and middle regions","elements":items,"unresolved_contacts":contacts,"batches":[len(b) for b in batches],"svg_sha256":hashlib.sha256(full.encode()).hexdigest(),"mask_iou":1.0}
    (folder/"scene.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("elements","unresolved_contacts")}|{"elements":len(items),"contacts":len(contacts),"overlap_pixels":sum(c["overlap_pixels"] for c in contacts)}),flush=True)

if __name__=="__main__":
    main()
