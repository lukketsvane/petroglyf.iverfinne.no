import hashlib
import json
import sqlite3

import cv2
import numpy as np
from PIL import Image

from trace_leirfall_upper import compact, markup, render, ROOT

SOURCE_ID="shfa_134062"
SHA="fc1ddada445763d475b0e74339599ceabfad77785563b47f7d8fca37299bba59"
OUT=ROOT/"data/nordic-scene-candidates/NR-EVENHUS-001"/SHA
W,H=2750,2047
GROUPS=[
    ("broad-outline-upper-left",[(64,"M754 310 C700 318 680 340 623 340 C540 341 456 340 390 331 C301 323 219 316 168 337 C137 347 121 367 129 395 C134 429 147 451 145 494 C148 538 139 581 139 630")]),
    ("broad-outline-lower",[(80,"M139 624 C179 654 208 670 258 695 C327 730 401 752 473 753 C524 761 556 761 603 739 C669 700 722 672 764 638 C790 614 803 588 817 550")]),
    ("left-outer-descending",[(48,"M140 620 C146 668 125 692 135 739 C141 786 151 830 152 878 C155 905 166 928 172 951")]),
    ("left-inner-descending",[(43,"M178 654 C191 701 183 744 191 789 C197 836 204 880 207 922 C210 944 217 956 225 965")]),
    ("internal-loop-and-link",[(45,"M785 475 C745 483 716 476 676 466 C641 456 621 470 601 494 C584 514 569 538 591 557 C615 582 644 590 669 580 C700 569 718 544 729 521 C746 493 759 484 785 475")]),
    ("central-inner-descending",[(48,"M733 288 C754 321 757 360 775 393 C794 427 801 464 812 504 C824 551 839 589 862 625 C884 659 891 698 887 739 C884 788 890 827 897 874 L904 957")]),
    ("central-outer-descending",[(61,"M790 303 C809 328 829 362 838 398 C853 436 870 468 879 509 C887 550 891 584 923 624 C949 661 954 706 949 756 C944 803 961 859 964 903 C966 947 982 977 1000 985")]),
    ("upper-branch",[(53,"M794 302 C857 258 895 234 945 203 C982 184 1008 165 1022 133 C1033 99 1029 61 1032 35"),(46,"M1015 165 C1050 148 1086 123 1099 91")]),
    ("upper-right-curve",[(51,"M1024 162 C1067 160 1117 176 1168 187 C1218 204 1251 211 1271 236 C1291 263 1289 291 1292 308")]),
    ("middle-right-curve",[(50,"M851 433 C884 395 925 356 973 324 C1016 291 1052 263 1098 254 C1157 243 1215 253 1263 274")]),
    ("lower-right-curve",[(49,"M906 468 C938 431 968 401 1010 365 C1050 330 1095 304 1142 295 C1194 283 1251 293 1293 310")]),
]

def guide(strokes):
    paths="".join(f'<path stroke-width="{width}" d="{d}"/>' for width,d in strokes)
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><g transform="scale(2 1.9990234375)" fill="none" stroke="black" stroke-linecap="round" stroke-linejoin="round">{paths}</g></svg>'
    return render(svg)

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where source_id=?",(SOURCE_ID,)).fetchone())
    source=ROOT/"helleristninger"/row["raw_path"]
    assert hashlib.sha256(source.read_bytes()).hexdigest()==row["sha256"]==SHA
    image=Image.open(source).convert("RGB")
    assert image.size==(W,H)==(row["width_px"],row["height_px"])
    gray=np.asarray(image.convert("L"))
    blurred=cv2.GaussianBlur(gray,(0,0),3)
    bg=cv2.GaussianBlur(gray,(0,0),32)
    contrast=blurred.astype(np.float32)-bg.astype(np.float32)
    pale=(blurred>=181)&(contrast>=-3)
    OUT.mkdir(parents=True,exist_ok=True)
    items=[]
    masks=[]
    total=np.zeros((H,W),bool)
    contacts=[]
    for name,strokes in GROUPS:
        mask=guide(strokes)&pale
        n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        mask=(stats[:,4]>=80)[labels]&mask
        ys,xs=np.nonzero(mask)
        assert len(xs)>1000,name
        x,y=int(xs.min()),int(ys.min())
        bw,bh=int(xs.max()-x+1),int(ys.max()-y+1)
        sub=mask[y:y+bh,x:x+bw]
        identifier="new-evenhus-"+name
        item={"element_id":identifier,"bbox":[x,y,bw,bh],"d":compact(sub,x,y),"source_pixels":int(mask.sum()),"review_status":"candidate_group"}
        assert np.array_equal(render(markup([x,y,bw,bh],[item])),sub),identifier
        for old,oldmask in zip(items,masks):
            n=int((oldmask&mask).sum())
            if n:
                contacts.append({"first":old["element_id"],"second":identifier,"overlap_pixels":n,"status":"unresolved_selection_contact"})
        (OUT/(identifier+".svg")).write_text(markup([x,y,bw,bh],[item]),encoding="utf-8")
        total|=mask
        masks.append(mask)
        items.append(item)
    svg=markup([0,0,W,H],items)
    assert np.array_equal(render(svg),total)
    (OUT/"composition.svg").write_text(svg,encoding="utf-8")
    overlay=image.copy()
    overlay.paste(Image.new("RGB",image.size,(20,65,240)),(0,0),Image.fromarray(np.where(total,165,0).astype(np.uint8)))
    overlay.thumbnail((1375,1024))
    overlay.save(OUT/"overlay.jpg",quality=94)
    preview=Image.fromarray(np.where(total,0,255).astype(np.uint8))
    preview.thumbnail((1375,1024))
    preview.save(OUT/"preview.png")
    manifest={"source_id":SOURCE_ID,"source_sha256":SHA,"source_url":row["source_url"],"rights_holder":row["rights_holder"],"licence":row["licence"],"width_px":W,"height_px":H,"review_status":"candidate","scope":"Prominent overlapping groove structures in the source rubbing; not a complete or authenticated archaeological interpretation.","method":"Manually selected groove corridors intersected with source grayscale >=181 and local contrast >=-3, Gaussian sigma 3 and 32 native px, connected regions >=80 native pixels; exact pixel-cell vector boundaries.","elements":items,"unresolved_contacts":contacts,"source_pixels":int(total.sum()),"mask_iou":1.0,"svg_sha256":hashlib.sha256(svg.encode()).hexdigest()}
    (OUT/"scene.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"groups":len(items),"source_pixels":int(total.sum()),"overlap_pixels":sum(i["source_pixels"] for i in items)-int(total.sum()),"contacts":len(contacts),"svg_bytes":len(svg.encode()),"sha256":manifest["svg_sha256"],"individual_mask_checks":len(items),"mask_iou":1.0}),flush=True)

if __name__=="__main__":
    main()
