import hashlib
import io
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"data/nordic-scene-candidates/NR-002"
NS="http://www.w3.org/2000/svg"
SOURCE_ID="shfa_134051"
MOTIFS=[
    ("boat-hull","boat",[
        (15,"M199 479 C280 486 376 480 476 480 S681 478 757 487 S921 494 1017 498 Q1100 507 1160 480"),
        (19,"M211 480 Q218 524 207 562 Q310 570 405 562 Q558 573 708 570 Q866 583 1008 563 Q1133 556 1213 510 Q1284 465 1307 404 Q1323 368 1324 321"),
        (15,"M204 479 Q181 442 199 405 Q221 362 214 343 Q210 319 193 322 Q164 324 159 360"),
        (17,"M1112 491 Q1141 469 1134 439 Q1125 402 1098 357 Q1077 319 1097 305 Q1116 285 1142 309")
    ]),
    ("occupant-1","anthropomorph_candidate",[
        (25,"M281 298 Q280 286 282 280"),
        (21,"M275 313 Q266 342 273 380 Q276 397 301 399 Q333 399 346 415 Q356 430 336 444 Q309 457 300 478"),
        (16,"M285 337 Q313 327 340 329 Q360 324 359 302 Q358 250 349 218 L347 165"),
        (19,"M282 378 Q324 369 354 366 Q373 363 375 384 L381 422 Q385 441 398 446")
    ]),
    ("occupant-2","anthropomorph_candidate",[
        (32,"M439 260 L438 278"),
        (20,"M437 278 Q430 313 434 349 Q435 366 440 381 Q424 411 432 435 L447 466"),
        (19,"M449 365 Q472 374 480 396 Q487 421 510 439"),
        (15,"M442 330 L487 318 L497 298 L503 259"),
        (15,"M441 350 L494 335"),
        (13,"M459 244 Q478 202 506 204 Q532 204 553 233"),
        (13,"M483 255 Q500 225 519 240 Q528 248 536 263")
    ]),
    ("occupant-3","anthropomorph_candidate",[
        (30,"M698 286 L697 301"),
        (22,"M692 302 Q678 335 683 354 Q675 370 649 380 Q638 390 635 399"),
        (16,"M693 326 Q713 321 733 319 Q766 316 774 296 L773 216"),
        (18,"M689 357 Q718 363 710 389 Q705 405 721 421 L741 448"),
        (18,"M653 384 Q677 403 671 420 Q664 435 635 455"),
        (16,"M701 346 Q716 330 729 343")
    ]),
    ("occupant-4","anthropomorph_candidate",[
        (32,"M870 300 L871 316"),
        (19,"M878 314 Q886 345 883 374 Q888 408 906 435 Q918 452 918 480"),
        (20,"M885 353 Q911 326 920 307 Q944 274 935 245 Q926 213 918 185"),
        (18,"M878 372 Q870 403 880 427 Q893 452 898 480")
    ]),
    ("occupant-5","anthropomorph_candidate",[
        (24,"M974 295 L976 315"),
        (19,"M976 315 Q982 341 978 373 Q981 410 998 445 L1019 480"),
        (17,"M979 353 Q1003 345 1023 332 Q1041 312 1030 286 Q1024 257 1013 228 L1003 197")
    ]),
    ("upper-animal","quadruped_candidate",[
        (8,"M398 106 Q420 103 433 116 Q458 123 485 121 Q526 119 555 110 Q584 110 603 122 Q622 143 635 162"),
        (8,"M483 123 L485 163"),
        (7,"M504 122 L511 152"),
        (8,"M578 116 L587 150 L586 166"),
        (7,"M417 112 Q415 92 419 78"),
        (7,"M432 118 Q434 104 434 91")
    ]),
    ("left-edge-curved-mark","unclassified_partial",[
        (21,"M3 75 Q32 118 23 171 Q14 218 34 254 Q54 291 81 299 Q113 282 143 243 Q171 201 182 149 L185 64"),
        (17,"M6 357 Q30 382 67 384 Q96 388 114 419 L146 469"),
        (14,"M6 400 Q45 415 72 431 Q90 454 111 502")
    ]),
    ("lower-u-shaped-mark","unclassified",[
        (17,"M417 574 Q422 641 424 687 Q424 727 459 739 Q510 760 537 730 Q552 705 544 674 L532 573"),
        (12,"M528 482 Q530 532 535 570")
    ]),
    ("lower-right-partial-mark","unclassified_partial",[
        (13,"M904 580 Q905 612 894 631 Q880 645 851 652 Q812 662 781 651"),
        (12,"M776 683 Q818 683 851 697 Q879 713 915 741")
    ]),
    ("lower-left-partial-mark","unclassified_partial",[
        (13,"M2 679 Q49 659 81 649 Q126 632 170 611"),
        (10,"M98 645 L107 681"),
        (10,"M123 636 L136 667")
    ])
]


def render_svg(path):
    return Image.open(io.BytesIO(cairosvg.svg2png(url=str(path)))).convert("RGBA")


def create():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        record=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE_ID,)).fetchone())
    raw=ROOT/"helleristninger"/record["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==record["sha256"]
    source=Image.open(raw).convert("RGB")
    w,h=source.size
    assert (w,h)==(record["width_px"],record["height_px"])==(1377,770)
    folder=OUT/record["sha256"]
    folder.mkdir(parents=True,exist_ok=True)
    root=ET.Element("svg",xmlns=NS,viewBox=f"0 0 {w} {h}",width=str(w),height=str(h))
    ET.SubElement(root,"title").text="Kalnes 1: manually traced candidate composition"
    groups=[]
    for name,kind,strokes in MOTIFS:
        group=ET.SubElement(root,"g",id=name,fill="none",stroke="black",attrib={"stroke-linecap":"round","stroke-linejoin":"round"})
        ET.SubElement(group,"title").text=kind
        for width,path in strokes:
            ET.SubElement(group,"path",d=path,attrib={"stroke-width":str(width)})
        item={"element_id":name,"motif_class":kind,"review_status":"candidate","geometry_method":"manual centerline approximation with estimated groove width","strokes":[{"width":width,"d":path} for width,path in strokes]}
        if name.startswith("occupant"):
            item["possible_relation"]={"type":"depicted_above_boat","target":"boat-hull","review_status":"candidate"}
        groups.append(item)
        separate=ET.Element("svg",xmlns=NS,viewBox=f"0 0 {w} {h}",width=str(w),height=str(h))
        separate.append(group)
        ET.ElementTree(separate).write(folder/(name+".svg"),encoding="utf-8",xml_declaration=True)
    target=folder/"composition.svg"
    ET.ElementTree(root).write(target,encoding="utf-8",xml_declaration=True)
    composite=np.asarray(render_svg(target))[:,:,3]
    union=np.zeros((h,w),np.uint8)
    for name,_,_ in MOTIFS:
        rendered=np.asarray(render_svg(folder/(name+".svg")))[:,:,3]
        assert np.count_nonzero(rendered)>0
        union=np.maximum(union,rendered)
    assert np.array_equal(composite>127,union>127) or np.count_nonzero((composite>127)!=(union>127))<0.002*w*h
    mask=Image.fromarray(composite)
    mask.save(folder/"manual-mask.png")
    overlay=source.copy()
    overlay.paste(Image.new("RGB",source.size,(30,70,230)),(0,0),mask.point(lambda x:int(x*.60)))
    overlay.save(folder/"overlay.jpg",quality=94)
    Image.alpha_composite(Image.new("RGBA",(w,h),"white"),render_svg(target)).convert("RGB").save(folder/"preview.png")
    source_fields={k:record[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    manifest={**source_fields,"width_px":w,"height_px":h,"coordinate_system":"native_source_pixels","review_status":"candidate","source_media":"rubbing_frottage","source_inspected":True,"complete_panel_claim":False,"evidence":"Manually traced visible pale groove marks on the checked SHFA rubbing; pale texture and less certain fragments omitted. Estimated stroke widths and contact boundaries remain provisional.","elements":groups,"scene":{"scene_id":"kalnes-boat-composition-candidate","review_status":"candidate","members":[x["element_id"] for x in groups],"spatial_relationships_only":True}}
    (folder/"scene.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"source_id":SOURCE_ID,"folder":str(folder),"candidate_elements":len(groups),"strokes":sum(len(x["strokes"]) for x in groups),"separate_svgs":len(groups),"composition_svg":True,"source_checksum_verified":True,"rendered_union_difference_pixels":int(np.count_nonzero((composite>127)!=(union>127)))}),flush=True)


if __name__=="__main__":
    create()
