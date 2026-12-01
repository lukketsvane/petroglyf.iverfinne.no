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
SOURCE="shfa_135288"
SHA="886669ca830dc0c4bac2e858390c8f0eee2fa824e9d6b8c78c83831693c61522"
W,H=3000,2215
OUT=ROOT/"data/nordic-scene-candidates/BERGHEIM-135288"/SHA
GUIDES={
    "left-upper-register":[(42,"M17 126 Q65 142 111 148 T204 151 T318 157 T439 161 T545 166"),(38,"M66 64 Q75 87 92 115 L112 145 L87 177 L80 196 L57 217 L47 222 M131 61 L127 94 L130 120 L155 148 L174 174 L165 202 L143 219 L118 240 M232 51 Q213 68 211 90 L215 132 L226 151 L241 152 M251 60 Q249 96 268 130 L289 152 L304 177 L292 208 L278 239 M295 86 L298 113 L299 148 M342 76 L337 100 L331 142 L348 175 L345 198 L341 226 M386 74 L383 107 L386 149 L396 172 L401 195 L394 226 M428 74 L426 109 L429 152 L450 171 L462 200 L456 238 M520 89 L522 111 L512 148 L515 166 L523 183 L515 210 L503 235 M558 97 L554 124 L546 145 L541 164"),(39,"M28 257 Q83 247 145 247 T274 260 T401 257 T519 260"),(33,"M203 158 L217 172 L224 191 L209 220 L190 242"),(33,"M106 155 L109 178 L102 204 L94 227 M266 161 L272 183 L268 210 L257 239 M316 159 L322 184 L320 216 L316 244")],
    "left-middle-register":[(39,"M31 257 Q95 253 145 253 T267 260 T397 260 T520 264 M42 360 Q101 363 157 354 T275 348 T408 350 T532 356"),(39,"M42 255 L46 289 L49 320 L54 347 M89 260 L91 284 L104 305 L106 332 L111 357 M137 249 L143 285 L146 326 L151 358 M183 263 L191 294 L185 319 L192 351 M230 266 L237 295 L233 324 L243 349 M283 266 L285 294 L294 320 L284 349 M330 264 L332 297 L324 327 L337 351 M382 266 L385 294 L376 325 L381 351 M429 264 L428 296 L433 322 L441 350 M485 264 L486 294 L500 320 L502 351 M519 275 L527 309 L526 345"),(29,"M166 267 L171 297 L169 333 M340 267 L348 293 L349 334 M458 267 L457 297 L465 333")],
    "left-lower-register":[(40,"M50 363 Q123 354 190 354 T311 349 T425 351 T534 357 M62 467 Q119 469 176 467 T304 460 T417 452 T548 436"),(36,"M68 365 L70 397 L80 425 L77 458 L83 487 L90 526 M123 363 L122 402 L129 425 L131 459 L129 489 L139 521 M175 362 L179 392 L188 427 L182 461 L196 486 L203 527 M222 362 L218 391 L233 425 L238 458 L247 490 L259 534 M264 361 L275 389 L281 424 L280 457 L283 493 L294 544 M315 355 L317 388 L323 417 L335 448 L342 477 L345 530 M366 352 L372 379 L361 402 L357 427 L361 451 L376 485 L385 526 M414 351 L402 380 L385 400 L371 422 M437 354 L449 383 L437 410 L442 441 L438 477 L451 515 M481 355 L476 381 L457 399 L466 420 L482 439 L488 465 L494 503 M522 356 L531 379 L535 406 L535 437 L535 468 L548 488"),(31,"M451 402 L476 400 L503 386 M499 423 L520 408 M499 445 L518 461"),(32,"M104 472 L105 501 L115 530 L124 543 M150 470 L157 500 L167 536 M216 474 L221 508 L228 537 M316 472 L318 501 L325 537 M398 460 L407 486 L416 523 M509 455 L515 482 L524 511")],
    "right-ladder-register":[(47,"M654 -10 L642 42 L645 77 L634 111 L626 139 L610 169 L604 210 L590 246 M628 137 Q679 135 724 151 Q765 164 813 184 Q859 203 912 214 Q945 221 978 208 Q993 177 1009 139 L1015 93 L1021 41 L1028 -10"),(44,"M600 247 Q652 244 699 265 Q758 298 803 334 Q853 366 899 391 Q924 412 950 430"),(40,"M682 142 L672 174 L648 200 L642 241 M724 156 L718 182 L687 208 L689 254 M775 174 L764 197 L744 222 L741 282 M820 192 L808 220 L787 244 L786 310 M869 205 L856 238 L835 267 L833 347 M918 218 L906 250 L886 278 L883 365 M968 220 L963 254 L949 290 L940 325 L931 392"),(34,"M819 203 L809 230 L806 262 L804 289 L803 315 M916 243 L905 276 L899 313 L897 351")],
    "right-descending-branch":[(54,"M930 394 Q944 414 964 431 L987 455 L1009 482 L1033 511 L1076 535 L1107 541"),(36,"M975 495 L960 535 L953 581 L940 616 L927 657 L917 688 L903 724 L900 765 L904 785")],
    "lower-edge-broad-fragment":[(53,"M90 717 Q118 714 153 725 T238 758 Q292 782 359 810 L403 837")],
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
    def render(data):
        return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA"))[:,:,3]>127
    for name,strokes in GUIDES.items():
        paths="".join(f'<path d="{d}" stroke-width="{width}"/>' for width,d in strokes)
        g=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 1100 812" preserveAspectRatio="none"><g fill="none" stroke="black" stroke-linecap="round" stroke-linejoin="round">{paths}</g></svg>'
        selected=render(g.encode())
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
        identifier="new-bergheim-135288-"+name
        e={"id":identifier,"d":d,"bbox":box,"review_status":"provisional_outline","source_pixels":int(mask.sum()),"mask_iou":score,"manual_guide_pixels":int(selected.sum()),"source_support_fraction":float(mask.sum()/selected.sum())}
        for old,oldmask in zip(elements,masks):
            n=int((oldmask&full).sum())
            if n:contacts.append({"first":old["id"],"second":identifier,"overlap_pixels":n,"status":"unresolved_selection_contact"})
        (OUT/"elements"/(identifier+".svg")).write_bytes(svg(box,[e]))
        elements.append(e);masks.append(full);union|=full;source_union|=mask
    comp=svg([0,0,W,H],elements)
    composite=render(comp)
    diff=int(np.count_nonzero(composite^union))
    union_iou=iou(composite,union)
    assert union_iou>=.999,(diff,union_iou)
    (OUT/"composition.svg").write_bytes(comp)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(22,65,240)),(0,0),Image.fromarray(np.where(composite,150,0).astype(np.uint8)))
    overlay.thumbnail((1100,812));overlay.save(OUT/"overlay.jpg",quality=94)
    summary={"source_id":SOURCE,"source_sha256":SHA,"source_url":s["source_url"],"rights_holder":s["rights_holder"],"licence":s["licence"],"width_px":W,"height_px":H,"review_status":"pending_figma_sync","scope":"Source-guided pale groove corridors; division into registers is for review, not archaeological motif separation. Right-hand ascending and descending marks and the broad bottom-edge fragment are uncertain. No stitching or physical panel completeness claimed.","method":"Manual centerline corridors at 1100 x 812 reference resolution, native raster intersection with gray >=158 and local contrast >=-12 after Gaussian smoothing; 9px close and components >=100 native pixels; vector raster comparisons against selected masks.","groups":len(elements),"source_pixels":int(source_union.sum()),"rendered_pixels":int(composite.sum()),"minimum_group_iou":min(e["mask_iou"] for e in elements),"composition_iou":iou(source_union,composite),"composition_union_iou":union_iou,"composition_union_differing_pixels":diff,"svg_sha256":hashlib.sha256(comp).hexdigest(),"unresolved_contacts":contacts}
    (OUT/"scene.json").write_text(json.dumps({**summary,"elements":elements},ensure_ascii=False,indent=2),encoding="utf8")
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(summary,ensure_ascii=True))

if __name__=="__main__":
    main()
