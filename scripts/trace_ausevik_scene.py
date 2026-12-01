import hashlib, io, json
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image
from shapely.geometry import box
from shapely import union_all

ROOT=Path(__file__).resolve().parents[1]
SHA="8ed60a3ee0d7fdb5aa438617a10c6d81837a2d4194862777fe743f4bfbd99928"
SOURCE=ROOT/"helleristninger/sources/nordic_archives/raw/shfa_134020.jpg"
OUT=ROOT/"data/nordic-scene-candidates/NR-AUSEVIK-001"/SHA
W,H=2500,2141
S=2500/1400
NS="http://www.w3.org/2000/svg"
GROUPS=[
("upper-branched-mark",[(22,"M651 391 Q654 320 671 274 Q680 246 664 220"),(24,"M641 279 Q611 252 584 225 L560 211"),(22,"M656 243 Q622 202 591 179"),(21,"M663 211 Q644 180 616 154"),(23,"M682 205 Q734 174 779 166"),(22,"M683 220 Q737 203 782 193"),(21,"M680 246 Q738 239 785 233"),(21,"M682 270 Q730 268 788 259"),(20,"M675 291 Q738 289 789 281")]),
("upper-long-wave",[(30,"M457 475 Q465 430 517 416 Q581 389 631 403 Q716 440 791 443 Q882 445 933 399 Q974 353 1000 319 Q1041 285 1100 304 Q1156 323 1210 362")]),
("middle-long-wave",[(26,"M564 449 Q609 443 670 470 Q745 503 800 500 Q885 501 941 444 Q992 388 1028 359 Q1057 338 1107 353 Q1151 368 1191 387")]),
("lower-parallel-wave",[(25,"M737 520 Q787 543 850 518 Q921 490 963 447 Q1001 403 1045 396 Q1088 391 1152 416")]),
("left-uprights",[(25,"M650 478 Q629 535 619 603 Q609 666 603 732 L608 793"),(26,"M702 484 Q685 556 668 622 Q647 695 649 762 L649 805")]),
("right-uprights",[(28,"M1098 417 Q1082 464 1090 514 Q1103 582 1094 655 Q1090 738 1105 810"),(27,"M1146 416 Q1156 464 1155 530 Q1153 608 1152 675 Q1151 752 1146 866")]),
("upper-row-ovals",[(23,"M739 548 Q745 567 739 590"),(33,"M803 553 Q811 569 801 594"),(29,"M879 548 Q891 565 881 580"),(28,"M951 519 Q955 547 946 580"),(30,"M1024 507 Q1038 544 1034 583")]),
("middle-transverse-band",[(27,"M700 618 Q758 621 810 627 Q907 630 975 622 Q1032 620 1073 616")]),
("lower-row-marks",[(24,"M724 646 L716 662"),(31,"M775 656 Q782 668 776 682"),(23,"M818 658 Q823 676 817 689"),(23,"M863 674 Q868 690 857 700"),(31,"M903 687 Q908 709 900 722"),(26,"M973 678 Q963 700 976 716"),(23,"M1017 659 L1036 675")]),
("lower-bent-bands",[(31,"M688 709 Q749 701 804 737 Q857 775 900 778 Q953 739 1001 728 L1066 706"),(28,"M684 729 Q745 757 796 772 Q842 786 898 808 Q952 822 1008 779 L1063 739")]),
]

def markup(paths):
    return f'<svg xmlns="{NS}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'+''.join(paths)+'</svg>'

def render(svg):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode()))).convert("RGBA"))[:,:,3]>127

def ring(coords):
    pts=[(int(x),int(y)) for x,y in list(coords)[:-1]]
    return "M"+" L".join(f"{x} {y}" for x,y in pts)+" Z"

def path(mask):
    cells=[]
    for y,row in enumerate(mask):
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        cells.extend(box(int(a),y,int(b),y+1) for a,b in zip(edges[::2],edges[1::2]))
    shape=union_all(cells)
    polygons=[shape] if shape.geom_type=="Polygon" else list(shape.geoms)
    return " ".join(ring(p.exterior.coords)+" "+" ".join(ring(r.coords) for r in p.interiors) for p in polygons)

def main():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SHA
    im=Image.open(SOURCE).convert("RGB")
    assert im.size==(W,H)
    gray=np.asarray(im.convert("L"))
    blurred=cv2.GaussianBlur(gray,(0,0),2)
    bg=cv2.GaussianBlur(gray,(0,0),22)
    contrast=blurred.astype(np.float32)-bg.astype(np.float32)
    pale=(blurred>=190)&(contrast>=-2)
    OUT.mkdir(parents=True,exist_ok=True)
    items=[]
    paths=[]
    total=np.zeros((H,W),bool)
    for name,strokes in GROUPS:
        guide=render(markup([f'<g transform="scale({S})" fill="none" stroke="black" stroke-linecap="round" stroke-linejoin="round">'+''.join(f'<path stroke-width="{width}" d="{d}"/>' for width,d in strokes)+'</g>']))
        mask=guide&pale
        n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        mask=(stats[:,4]>=20)[labels]&mask
        assert mask.sum()>1000,name
        d=path(mask)
        identifier="new-ausevik-"+name
        node=f'<path id="{identifier}" fill="black" fill-rule="evenodd" d="{d}"/>'
        single=markup([node])
        assert np.array_equal(render(single),mask),name
        (OUT/(identifier+".svg")).write_text(single,encoding="utf-8")
        overlap=int((total&mask).sum())
        total|=mask
        paths.append(node)
        items.append({"id":identifier,"source_pixels":int(mask.sum()),"overlap_pixels":overlap,"review_status":"candidate_group","geometry_method":"source pale ink within manually selected groove corridor"})
    full=markup(paths)
    assert np.array_equal(render(full),total)
    (OUT/"composition.svg").write_text(full,encoding="utf-8")
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(20,65,240)),(0,0),Image.fromarray(np.where(total,165,0).astype(np.uint8)))
    overlay.thumbnail((1400,1400))
    overlay.save(OUT/"overlay.jpg",quality=91)
    manifest={"source_id":"shfa_134020","source_sha256":SHA,"source_url":"https://shfa.dh.gu.se/image/134020","rights_holder":"Dietrich Evers / RockCare/THu via SHFA / University of Gothenburg","licence":"CC BY 4.0","width_px":W,"height_px":H,"scope":"selected prominent upper and middle groove structures; incomplete panel; boundaries and groupings provisional","review_status":"candidate","source_mask_iou":1.0,"elements":items}
    (OUT/"scene.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps({"groups":len(items),"pixels":int(total.sum()),"overlap":sum(i["overlap_pixels"] for i in items),"svg_bytes":len(full),"mask_iou":1.0,"folder":str(OUT)}),flush=True)

if __name__=="__main__":
    main()