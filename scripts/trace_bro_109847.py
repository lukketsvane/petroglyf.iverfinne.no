import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_valla_tossene import exact_runs, iou, path_for, raster, svg

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "shfa_109847"
SHA = "7efbefcf536ee96a19fec8a38f0f164e2961e04149914ab1cbd3f051dbab4364"
W,H = 9798,5936
REF = (1800,1091)
OUT = ROOT/"data/nordic-scene-candidates/BRO-7-1"/SHA
GROUPS = [["upper-left-crew-boat",[92,65,435,259],[[336,128,371,162]],True],["upper-left-round-mark",[336,128,371,162],[],True],["upper-left-right-round-mark",[435,208,454,234],[],True],["left-faint-boat",[188,278,435,352],[],False],["left-detached-slant",[390,352,418,381],[],False],["upper-middle-boat",[531,252,677,338],[],True],["upper-middle-spiral",[676,307,735,367],[[676,356,704,367]],True],["spiral-adjacent-curve",[665,356,704,379],[],False],["central-left-spiral-boat",[595,413,870,505],[],True],["central-left-spiral-human-contact",[643,556,792,666],[],False],["central-upright-human",[875,535,939,712],[],True],["lower-left-ring-cross",[336,770,436,868],[],False],["lower-left-boat-like",[458,850,606,902],[],False],["lower-left-short-u",[669,777,738,823],[],False],["lower-central-faint-curve",[750,768,792,820],[],False],["lower-center-long-boat",[792,737,1095,825],[],True],["lower-edge-boat-like",[862,884,966,932],[],False],["lower-edge-animal",[996,826,1131,919],[],True],["upper-mid-round-mark-a",[936,77,958,98],[],True],["upper-mid-round-mark-b",[932,125,958,150],[],True],["central-spiral-human-complex",[885,256,1061,414],[[909,373,948,398],[948,368,971,394],[1018,388,1061,414]],False],["central-small-arc",[909,373,948,398],[],False],["central-small-round-mark",[948,368,971,394],[],True],["central-arc-complex",[1018,388,1090,437],[],False],["central-right-round-mark-a",[1087,240,1109,267],[],True],["central-right-round-mark-b",[1109,242,1131,269],[],True],["central-right-round-mark-c",[1089,323,1113,346],[],True],["upper-right-animal-like",[1147,141,1271,280],[[1183,180,1201,200],[1204,168,1227,192]],False],["upper-right-inner-round-mark-a",[1183,180,1201,200],[],True],["upper-right-inner-round-mark-b",[1204,168,1227,192],[],True],["upper-right-round-mark",[1275,160,1299,185],[],True],["upper-right-small-mark",[1279,268,1301,304],[],False],["far-upper-right-curve",[1372,182,1427,248],[],False],["far-upper-right-small-round",[1427,184,1450,205],[],False],["far-upper-right-ring",[1427,225,1451,255],[],False],["middle-right-faint-boat",[1136,320,1259,395],[],False],["middle-long-boat",[1102,333,1410,442],[[1136,320,1259,395],[1089,323,1113,346]],True],["small-upright-human",[1410,349,1443,442],[],True],["small-two-part-shape",[1443,358,1497,432],[],False],["dumbbell-upper",[1423,446,1504,481],[],True],["dumbbell-lower",[1433,482,1503,519],[],True],["short-hook",[1458,520,1505,550],[],False],["right-two-human-contact",[1481,341,1647,535],[[1481,446,1504,481],[1481,482,1503,519],[1481,520,1505,535],[1481,358,1497,432]],False],["right-thin-human",[1658,376,1694,499],[],True],["right-edge-human-fragment",[1721,478,1771,553],[],False],["right-edge-round-mark-a",[1746,553,1769,569],[],True],["right-edge-round-mark-b",[1695,568,1722,594],[],True],["middle-right-human-contact",[1182,486,1265,584],[[1257,483,1286,513]],False],["middle-right-round-mark",[1257,483,1286,513],[],True],["middle-round-mark",[1077,518,1105,545],[],True],["middle-right-animal",[1295,455,1426,568],[],True],["lower-upright-human",[1136,666,1195,798],[],True],["lower-animal-left",[1195,622,1356,762],[],True],["lower-animal-middle",[1356,577,1479,707],[],True],["lower-animal-right",[1480,545,1628,689],[[1458,520,1505,550]],True],["lower-right-boat-like",[1357,753,1499,800],[],False]]

def rect(box):
    x0,y0,x1,y1 = box
    return tuple(round(v*s) for v,s in zip(box,(W/REF[0],H/REF[1],W/REF[0],H/REF[1])))

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        s=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/s["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==s["sha256"]==SHA
    im=Image.open(raw).convert("RGB")
    assert im.size==(W,H)
    a=np.asarray(im)
    neutral=(cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)<160)&((a.max(axis=2).astype(np.int16)-a.min(axis=2))<65)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    elements=[];source_union=np.zeros((H,W),bool);union=source_union.copy();contacts=[]
    for name,window,exclusions,eligible in GROUPS:
        x0,y0,x1,y1=rect(window)
        mask=neutral[y0:y1,x0:x1].copy()
        for ex in exclusions:
            a0,b0,c0,d0=rect(ex)
            mask[max(0,b0-y0):max(0,d0-y0),max(0,a0-x0):max(0,c0-x0)]=False
        n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        target=(stats[:,4]>=6)[labels]&mask
        if not target.any():
            print("Empty group",name,flush=True)
            continue
        ys,xs=np.nonzero(target)
        x,y=int(xs.min()),int(ys.min())
        w,h=int(xs.max()-x+1),int(ys.max()-y+1)
        box=[x0+x,y0+y,w,h]
        crop=target[y:y+h,x:x+w]
        previous=source_union[y0:y1,x0:x1]
        overlap=int((previous&target).sum())
        if overlap:
            contacts.append({"group":name,"overlap_pixels":overlap,"status":"unresolved_selection_overlap"})
        for eps in (.65,.35,0):
            d=path_for(crop,box[0],box[1],eps)
            if not d:continue
            rendered=raster(box,d);score=iou(crop,rendered)
            if score>=.985:break
        else:
            d=exact_runs(crop,box[0],box[1]);rendered=raster(box,d);score=iou(crop,rendered);assert score==1
        eid="new-bro-7-1-"+name
        e={"id":eid,"bbox":box,"d":d,"source_pixels":int(crop.sum()),"rendered_pixels":int(rendered.sum()),"intersection_pixels":int((crop&rendered).sum()),"mask_iou":score,"eligible_provisional":eligible and overlap==0,"review_status":"candidate","selection_window_native":[x0,y0,x1,y1],"exclusion_windows_native":[rect(ex) for ex in exclusions],"unreviewed_small_components":int(np.count_nonzero(stats[1:,4]<6))}
        elements.append(e);previous|=target
        union[box[1]:box[1]+h,box[0]:box[0]+w]|=rendered
        (OUT/"elements"/(eid+".svg")).write_bytes(svg(box,[e]))
        print(name,int(crop.sum()),round(score,6),len(d),"overlap",overlap,flush=True)
    assert not contacts,contacts
    composition=svg([0,0,W,H],elements)
    (OUT/"composition.svg").write_bytes(composition)
    comp=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert iou(comp,union)>=.9999
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(22,65,240)),(0,0),Image.fromarray(np.where(comp,185,0).astype(np.uint8)))
    overlay.thumbnail((1800,1091));overlay.save(OUT/"overlay.jpg",quality=95)
    residual=neutral&~source_union
    residual_image=im.copy()
    residual_image.paste(Image.new("RGB",im.size,(238,103,25)),(0,0),Image.fromarray(np.where(residual,170,0).astype(np.uint8)))
    residual_image.thumbnail((1800,1091));residual_image.save(OUT/"residual.jpg",quality=95)
    s={k:s[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    s.update(width_px=W,height_px=H,review_status="pending_figma_sync",complete_panel_claim=False,scope="Source-guided groups on the Bro 7:1 tracing; red survey lines, title, scale, compass, credit and Exf. notation excluded from candidates. Small or faint marks and unselected residual ink retained in source comparison, not counted. Composite and contact boundaries remain provisional.",threshold_gray=160,channel_spread_lt=65,minimum_component_pixels=6,groups=len(elements),unresolved_contacts=contacts,source_pixels=int(source_union.sum()),rendered_pixels=int(comp.sum()),source_mask_iou=iou(source_union,comp),composition_union_iou=iou(comp,union),minimum_element_iou=min(e["mask_iou"] for e in elements),composition_sha256=hashlib.sha256(composition).hexdigest(),unassigned_neutral_ink_pixels=int(residual.sum()),elements=elements)
    (OUT/"scene.json").write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in s.items() if k!="elements"},ensure_ascii=True),flush=True)

if __name__=="__main__":
    main()
