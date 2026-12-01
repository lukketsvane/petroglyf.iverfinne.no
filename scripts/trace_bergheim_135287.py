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
SOURCE="shfa_135287"
SHA="1bc78b86b168f7042b4a0c92a95d7a850b0c5499b0f5756d3cf12a59c7ff72ee"
W,H=3000,2227
OUT=ROOT/"data/nordic-scene-candidates/BERGHEIM-135287"/SHA
GROUPS={
    "upper-left-vertical":"M252 -5 L300 -5 Q273 12 267 43 L267 64 Q251 82 251 103 L246 128 Q259 151 247 176 Q243 195 244 220 Q244 253 227 286 Q209 310 206 334 Q194 367 177 376 Q164 375 160 362 Q163 331 176 309 Q155 285 159 259 Q164 236 178 215 Q190 196 207 176 Q215 155 218 135 L216 118 Q226 104 224 85 Q219 73 226 55 Q240 38 246 21 Z",
    "upper-central-loop-branch":"M260 132 Q276 116 300 119 Q322 117 348 132 Q371 143 371 164 Q376 184 357 197 L342 189 L349 174 Q349 160 337 154 Q318 145 312 158 Q304 171 318 189 L331 203 Q350 200 375 199 L391 208 L374 226 L338 223 Q329 247 330 265 L350 282 Q365 301 362 328 L365 359 L347 367 L330 341 L308 304 L296 307 L280 334 L261 358 L248 352 Q249 325 269 289 Q279 272 292 260 L293 224 Q274 210 265 194 L251 173 Q245 156 260 132 Z M289 147 Q275 153 281 169 L295 185 L300 164 Q301 153 289 147 Z",
    "upper-cross-branch":"M386 178 Q403 173 425 185 L456 194 L469 178 Q470 154 454 134 L437 111 L430 98 L445 80 L467 63 L484 72 L472 84 L496 84 L509 70 L513 87 L500 111 L477 117 Q485 131 493 151 Q504 165 501 189 L510 199 Q529 191 552 184 L582 179 L602 166 L622 164 Q629 177 617 192 L600 212 L572 224 L553 234 L562 245 Q579 254 590 270 L601 286 L596 299 L580 287 Q562 271 545 262 L521 246 L492 236 L482 247 L477 271 L462 286 L448 275 L445 255 Q452 235 456 221 L434 216 Q412 213 396 201 Z",
    "upper-right-arc":"M648 192 Q656 179 675 181 Q699 187 720 199 Q746 208 771 225 Q792 235 804 252 L796 265 L777 258 Q748 237 718 224 L684 208 L660 203 Z",
    "middle-left-cross":"M376 351 Q380 334 394 331 Q410 333 427 349 L453 369 L464 352 L468 326 Q474 310 486 311 Q499 315 501 332 L500 354 Q503 368 519 373 Q543 371 567 358 L603 335 L623 326 L630 341 Q615 356 590 367 L556 384 Q540 396 512 396 L510 421 Q510 448 522 469 L548 505 Q565 518 575 539 L578 554 L563 564 Q549 557 531 536 Q510 525 496 505 L481 474 L470 440 L457 411 L439 397 L413 399 L390 391 L376 382 L373 368 Z",
    "middle-right-arch-branch":"M589 343 Q603 330 616 314 L620 289 L616 275 L622 259 L635 248 Q648 255 657 270 L667 288 L683 291 L697 274 L710 249 Q724 236 736 246 Q753 263 766 273 Q784 294 800 320 L811 343 L823 357 L852 368 L881 370 L899 387 L900 407 L881 419 L861 410 L842 401 L817 401 L811 418 L816 439 L819 454 L809 490 L797 490 L790 471 L791 447 L783 427 L785 405 L773 393 L743 390 L710 404 L695 412 L685 397 L695 384 L717 379 L748 369 L759 354 L753 340 L739 333 L730 321 L737 315 L755 324 L772 341 L785 356 L788 346 Q774 315 756 293 L732 272 L719 272 L706 291 L689 311 L676 330 L672 352 L671 376 L674 398 L682 415 L707 431 L727 445 L742 464 L754 480 L747 498 L723 501 L703 499 L683 519 L668 536 L656 526 L658 499 Q659 480 657 463 L648 433 L639 403 L636 379 L626 361 L606 370 Z",
    "lower-left-branch":"M12 491 Q22 477 39 468 L56 450 L62 424 L72 407 L84 411 L82 438 L79 463 L96 480 L111 494 L122 481 L120 457 Q116 434 126 422 Q139 416 145 432 L150 456 L148 483 L160 498 L182 485 L204 477 L217 491 L208 512 L189 523 L165 538 L147 558 L143 577 L159 593 L184 603 L200 618 L223 631 L236 644 L228 659 L209 664 L188 650 L171 632 L145 618 L132 610 L120 629 L109 650 L97 664 L98 680 L85 691 L71 675 L66 660 L53 649 L51 632 L63 623 L82 605 L96 579 L111 549 L102 529 L82 521 L61 503 L47 485 L30 499 L17 511 Z",
    "lower-middle-overlapping":"M145 486 L180 470 L221 456 L262 449 L274 432 L271 413 Q261 397 267 381 Q279 365 294 364 Q311 369 314 388 L307 405 L310 425 L331 422 L353 405 L374 398 L390 406 L410 429 L421 457 L426 480 L447 504 L473 506 L483 488 L496 490 L508 515 L513 548 L524 576 L528 599 L515 623 L497 645 L479 650 L452 627 L424 617 L393 607 L375 599 L363 612 L367 638 L354 652 L338 645 L330 623 L320 598 L303 584 L290 588 L277 612 L271 637 L270 654 L260 672 L251 662 L251 635 L252 610 L260 586 L275 568 L262 550 L240 539 L214 529 L186 534 L162 543 L150 526 Z M318 438 L326 466 L344 484 L358 488 L368 474 L367 450 L350 430 L334 429 Z",
    "right-edge-branch":"M880 348 L897 337 L912 337 L936 349 L960 363 L971 349 L968 335 L979 319 L1003 326 L1016 341 L1005 356 L989 359 L989 376 L1005 391 L1030 399 L1064 404 L1100 402 L1100 425 L1077 425 L1050 418 L1025 415 L995 406 L980 416 Q972 435 970 454 L965 480 L952 510 L943 534 L949 550 L965 562 L981 576 L988 599 L1003 616 L1017 634 L1012 646 L998 650 L979 643 L965 627 L952 602 L936 593 L923 575 L912 577 L894 588 L871 579 L846 573 L819 578 L803 568 L794 557 L804 544 L817 520 L835 517 L860 526 L882 536 L909 548 L920 533 L926 507 L930 483 L945 451 L953 427 L956 401 L937 390 L920 379 L901 369 L883 366 Z",
    "bottom-edge-arc":"M610 817 Q624 785 649 758 Q669 738 695 733 Q719 730 742 744 Q776 766 791 788 L819 817 L785 817 L756 789 Q738 768 715 758 Q696 754 679 765 Q658 780 647 802 L641 817 Z",
}

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        s=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/s["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==s["sha256"]==SHA
    im=Image.open(raw).convert("RGB")
    assert im.size==(W,H)
    gray=np.asarray(im.convert("L"))
    blurred=cv2.GaussianBlur(gray,(0,0),3)
    bg=cv2.GaussianBlur(gray,(0,0),35)
    pale=(blurred>=158)&(blurred.astype(np.float32)-bg.astype(np.float32)>=-12)
    pale=cv2.morphologyEx(pale.astype(np.uint8),cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))>0
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    elements=[];masks=[];contacts=[];union=np.zeros((H,W),bool);source_union=union.copy()
    for name,guide in GROUPS.items():
        g=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 1100 817" preserveAspectRatio="none"><path d="{guide}" fill-rule="evenodd"/></svg>'
        selected=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=g.encode()))).convert("RGBA"))[:,:,3]>127
        mask=selected&pale
        n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        mask=(stats[:,4]>=100)[lab]&mask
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
        identifier="new-bergheim-135287-"+name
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
    overlay.thumbnail((1100,817));overlay.save(OUT/"overlay.jpg",quality=94)
    summary={"source_id":SOURCE,"source_sha256":SHA,"source_url":s["source_url"],"rights_holder":s["rights_holder"],"licence":s["licence"],"width_px":W,"height_px":H,"review_status":"pending_figma_sync","scope":"Source-guided approximate visible groove outlines. Contacts, edge truncation, faint marks, incidental texture, and any relation to SHFA 135288 are unresolved. No full physical panel or authenticated motif count claimed.","method":"Manual outline selection at 1100 x 817 reference resolution, native raster intersection with gray >=158 and local contrast >=-12 after Gaussian smoothing; 9px close and components >=100 native pixels; vector raster comparisons against selected masks.","groups":len(elements),"source_pixels":int(source_union.sum()),"rendered_pixels":int(union.sum()),"minimum_group_iou":min(e["mask_iou"] for e in elements),"composition_iou":iou(source_union,composite),"composition_union_iou":composite_union_iou,"composition_union_differing_pixels":composite_difference,"svg_sha256":hashlib.sha256(comp).hexdigest(),"unresolved_contacts":contacts}
    (OUT/"scene.json").write_text(json.dumps({**summary,"elements":elements},ensure_ascii=False,indent=2),encoding="utf8")
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(summary,ensure_ascii=True))

if __name__=="__main__":
    main()
