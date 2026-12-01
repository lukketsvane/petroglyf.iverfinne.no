import hashlib
import io
import json
import sqlite3
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image

from trace_valla_tossene import path_for, exact_runs, svg, raster, iou

ROOT=Path(__file__).resolve().parents[1]
SOURCE="shfa_134048"
SHA="a624eb2da77666325d46a4c02528b08704942dbbb8fa3f14a230cadbcb171300"
W,H=769,940
OUT=ROOT/"data/nordic-scene-candidates/LILLEBORGE-134048"/SHA
GROUPS={'left-human-like': 'M258 98 Q273 96 286 111 Q302 131 302 152 Q299 163 285 163 L265 152 Q246 161 232 184 Q220 203 223 225 Q225 252 249 279 L271 299 Q267 285 270 272 Q278 254 295 257 Q310 260 315 276 Q319 290 306 301 Q317 315 316 337 L316 381 Q316 396 310 406 L332 420 L362 436 L386 450 L378 465 Q365 463 343 449 L313 434 L298 429 Q315 453 320 478 Q326 509 308 541 Q295 565 297 584 Q301 607 316 636 Q328 668 325 703 L318 735 Q325 744 317 760 Q303 780 275 789 Q253 799 240 789 Q230 779 242 765 L272 742 L281 720 Q280 692 272 671 Q262 645 263 618 Q263 593 268 571 L278 537 Q286 508 282 485 Q278 470 266 476 Q258 489 252 513 L242 549 Q237 577 235 599 Q247 624 239 659 L230 699 Q231 728 221 748 Q211 769 183 777 Q159 780 151 769 Q144 758 162 746 L184 732 Q195 712 195 689 L196 652 Q193 626 197 602 L202 576 Q194 555 200 534 L209 497 Q220 470 212 450 Q198 434 183 419 Q168 402 175 386 Q181 373 195 376 Q210 379 217 397 Q222 414 238 425 L258 430 Q238 410 238 390 L242 347 Q242 322 235 306 Q216 285 202 257 Q191 235 193 211 Q193 186 208 159 Q223 133 243 118 Z', 'right-human-like': 'M370 215 Q387 207 407 219 Q426 230 450 235 Q467 241 473 254 Q478 268 462 276 L442 280 Q431 288 433 303 Q439 326 455 342 L474 360 Q483 369 489 366 Q475 353 473 338 Q471 320 483 310 Q497 298 512 306 Q526 311 528 328 Q533 344 520 355 L517 369 Q535 379 538 399 Q541 420 535 442 L551 469 Q559 489 569 511 L586 550 Q605 557 627 550 Q645 549 657 560 Q666 575 663 597 L650 628 Q641 643 622 641 Q605 637 589 626 Q569 612 557 596 Q547 572 537 556 Q548 577 549 596 Q550 613 538 638 Q527 661 535 682 Q548 700 556 722 Q568 747 560 774 L550 812 Q547 835 543 858 Q539 874 526 869 Q514 860 515 839 Q516 813 522 784 L526 758 Q520 739 510 719 Q499 695 500 670 Q500 646 511 621 Q520 601 516 580 Q510 559 501 553 Q486 570 479 594 Q470 620 456 641 Q447 656 453 672 Q464 701 460 730 L456 760 Q452 783 452 805 Q449 823 432 834 Q416 834 406 823 Q394 807 405 796 L421 782 Q428 763 427 742 L423 711 Q422 690 417 671 Q412 647 421 626 L441 588 Q449 564 454 545 Q457 532 447 523 L425 518 Q412 507 411 493 Q413 480 424 479 Q436 481 445 491 L466 500 Q480 504 484 493 Q461 480 458 463 Q455 441 466 413 L468 391 Q452 380 438 365 Q420 344 412 325 Q401 306 402 285 Q400 264 420 252 L396 243 Q378 240 370 230 Z'}


def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        s=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/s["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==s["sha256"]==SHA
    im=Image.open(raw).convert("RGB")
    assert im.size==(W,H)
    gray=np.asarray(im.convert("L"))
    blurred=cv2.GaussianBlur(gray,(0,0),1.4)
    bg=cv2.GaussianBlur(gray,(0,0),14)
    pale=(blurred>=175)&(blurred.astype(np.float32)-bg.astype(np.float32)>=-10)
    pale=cv2.morphologyEx(pale.astype(np.uint8),cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5)))>0
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    elements=[];masks=[];contacts=[];union=np.zeros((H,W),bool);source_union=union.copy()
    for name,guide in GROUPS.items():
        g=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 769 940" preserveAspectRatio="none"><path d="{guide}" fill-rule="evenodd"/></svg>'
        selected=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=g.encode()))).convert("RGBA"))[:,:,3]>127
        mask=selected&pale
        n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        mask=(stats[:,4]>=30)[lab]&mask
        ys,xs=np.nonzero(mask)
        assert len(xs)>1000,name
        x,y=int(xs.min()),int(ys.min())
        box=[x,y,int(xs.max()-x+1),int(ys.max()-y+1)]
        sub=mask[y:y+box[3],x:x+box[2]]
        for epsilon in (1,.65,.35,0):
            d=path_for(sub,x,y,epsilon)
            rendered=raster(box,d)
            score=iou(sub,rendered)
            if score>=.985:break
        else:
            d=exact_runs(sub,x,y);rendered=raster(box,d);score=iou(sub,rendered)
            assert score==1
        full=np.zeros_like(mask);full[y:y+box[3],x:x+box[2]]=rendered
        identifier="new-lilleborge-134048-"+name
        e={"id":identifier,"d":d,"bbox":box,"review_status":"provisional_outline","source_pixels":int(mask.sum()),"mask_iou":score,"manual_guide_pixels":int(selected.sum()),"source_support_fraction":float(mask.sum()/selected.sum())}
        for old,oldmask in zip(elements,masks):
            n=int((oldmask&full).sum())
            if n:contacts.append({"first":old["id"],"second":identifier,"overlap_pixels":n,"status":"unresolved_selection_contact"})
        (OUT/"elements"/(identifier+".svg")).write_bytes(svg(box,[e]))
        elements.append(e);masks.append(full);union|=full;source_union|=mask
    comp=svg([0,0,W,H],elements)
    composite=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=comp))).convert("RGBA"))[:,:,3]>127
    composite_difference=int(np.count_nonzero(composite^union))
    composite_union_iou=iou(composite,union)
    assert composite_union_iou>=.999, (composite_difference,composite_union_iou)
    (OUT/"composition.svg").write_bytes(comp)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(22,65,240)),(0,0),Image.fromarray(np.where(union,150,0).astype(np.uint8)))
    overlay.thumbnail((769,940));overlay.save(OUT/"overlay.jpg",quality=94)
    summary={"source_id":SOURCE,"source_sha256":SHA,"source_url":s["source_url"],"rights_holder":s["rights_holder"],"licence":s["licence"],"width_px":W,"height_px":H,"review_status":"pending_figma_sync","scope":"Two prominent human-like source-supported groove group proposals. The head, raised arms, lateral protrusions and leg outlines remain provisional; faint upper marks and intervening texture are withheld. No relationship, physical registration or full-panel completeness claimed.","method":"Manual guide outlines at native 769 x 940 resolution; gray >=175 and local contrast >=-10 after Gaussian smoothing (sigma 1.4 and 14); 5px close and components >=30 native pixels; vector comparison to selected masks.","groups":len(elements),"source_pixels":int(source_union.sum()),"rendered_pixels":int(union.sum()),"minimum_group_iou":min(e["mask_iou"] for e in elements),"composition_iou":iou(source_union,composite),"composition_union_iou":composite_union_iou,"composition_union_differing_pixels":composite_difference,"svg_sha256":hashlib.sha256(comp).hexdigest(),"unresolved_contacts":contacts}
    (OUT/"scene.json").write_text(json.dumps({**summary,"elements":elements},ensure_ascii=False,indent=2),encoding="utf8")
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(summary,ensure_ascii=True))

if __name__=="__main__":
    main()
