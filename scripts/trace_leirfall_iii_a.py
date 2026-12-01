import hashlib
import io
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import cv2
import numpy as np
from PIL import Image
from trace_valla_tossene import path_for, exact_runs, svg, raster, iou

ROOT=Path(__file__).resolve().parents[1]
SOURCE="wikimedia_122019442"
SHA="8b26b1ca889f159628fe307b53913f8195072e4a1882312365168a2a6469b5f8"
OUT=ROOT/"data/nordic-scene-candidates/LEIRFALL-III-A"/SHA
W,H=2068,2795
GROUPS={
"2":[18],"3":[83],"5":[1],"6-8-contact":[9,6],"7":[16],"9":[15],"10":[5],"11":[14],
"13":[44],"14":[49],"15":[52],"16":[59],"17":[73],"18":[71],"19":[55],"20":[82],"21":[154],"22":[127],"23":[117],"24":[63],"25":[114],"26":[148],"27":[158],"28":[161],"29":[186],"30":[183],"31":[195],"32":[201],"33-34-contact":[231],"35":[196],"36":[204],"37":[275],"38":[326],"39":[351,386],"40":[409],"41":[376],"42":[336],"43":[280,302],"44":[266],"45":[344],"46":[305],"47":[378],"48":[397],"49":[408],"50":[414],"51":[430],"52":[435],"53":[483],"54":[480],"55":[437,463],"56":[402],"57":[519],"58":[535],"59":[559,561,564],"60":[544],
"62":[506],"63":[560],"64":[539,541],"65":[542,546],"66":[530],"67":[502],"68":[481],"69":[495,499],"70":[444],"71":[448],"72":[427],"73":[426],"74":[454],"75":[459],"76":[421],"77":[369],"78":[309],"79":[321],"80":[343],"81":[97,121],"82":[134],"83":[155],"84":[200],"85":[239,252],"86":[199],"87":[189],"89":[128],"90":[261],"91":[260,255],"92":[278],"93":[359],"94":[324,367],"95":[320,308],"96":[349],"97":[403],"98":[432],"99":[458],
"101":[479],"102":[467],"103":[490],"104":[469],"105":[507],"106":[478],"107":[547],"108":[562],"109":[538],"110":[522],"111":[540],"112":[572],"113":[571],"114":[607,614],"115":[592],"116":[601,606],"117":[598],"118":[609],"119":[608,625],"120":[637],"121":[634],"122":[636],"123":[643],"124":[682],"125":[684,714],"126":[694],"127":[699],"128":[703],"129":[693],"130-131-contact":[680],"132":[674],"133":[648],"134":[681],"135":[690],"136":[704],"137":[675],"138":[705],"139":[745,748],"140":[814],"141":[802],"142":[821],"143":[832],"144":[815],"145":[803],"146":[787],"147":[775],"148":[742],"149":[730,734],
"150":[615,622,627,629,630,631],"151":[708,713],"152":[728],"153":[761],"154":[796],"155":[831],"156":[840,843,847,848,849,850],"157":[833],"158":[851,852,856],"159":[857,858,859,863,864],"160":[868],
"unlabelled-1":[21],"unlabelled-edge":[147],"unlabelled-small-outline":[482],"unlabelled-lower":[871]
}
UNCERTAIN={"6-8-contact","33-34-contact","39","43","55","59","64","65","69","81","85","86","87","89","91","94","95","108","114","116","119","125","130-131-contact","139","149","150","151","156","158","159","unlabelled-1","unlabelled-edge","unlabelled-small-outline","unlabelled-lower"}
GROUPS.update({"12":[20,22,23,24,25,26,31,32,35,36,37,39,41,45,46,47,48],"88":[85,86,87,88,89,90,91,98,101,102,104,108,109,110,111,112,113,116,118,122,123,125],"100":[431,433,434,436,438,439]})
UNCERTAIN.update({"12","88","100","41","77","112","121","122","123","124","126","127","128"})
EXCLUDED_LABELS=[1,4,61]
def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        rec=dict(db.execute("select * from sources where source_id=?",(SOURCE,)).fetchone())
    raw=ROOT/"helleristninger"/rec["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==rec["sha256"]==SHA
    im=Image.open(raw).convert("RGB")
    assert im.size==(W,H)
    gray=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2GRAY)
    dark=gray<150
    n,labels,stats,_=cv2.connectedComponentsWithStats(dark.astype(np.uint8),8)
    all_ids=[k for group in GROUPS.values() for k in group]
    assert len(all_ids)==len(set(all_ids)) and min(all_ids)>0 and max(all_ids)<n
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"elements").mkdir(exist_ok=True)
    total=np.zeros((H,W),bool)
    selected=np.zeros((H,W),bool)
    items=[]
    for label,group in GROUPS.items():
        ss=stats[group]
        x,y=ss[:,0].min(),ss[:,1].min()
        bw=(ss[:,0]+ss[:,2]).max()-x;bh=(ss[:,1]+ss[:,3]).max()-y
        b=list(map(int,(x,y,bw,bh)))
        target=np.isin(labels[y:y+bh,x:x+bw],group)
        best=None
        for epsilon in (.55,.25,0.0):
            d=path_for(target,x,y,epsilon)
            if d:
                rendered=raster(b,d);score=iou(target,rendered)
                if score>=.985:
                    best=(d,rendered,score,"contour");break
        if best is None:
            d=exact_runs(target,x,y);rendered=raster(b,d);score=iou(target,rendered)
            assert score==1.0
            best=(d,rendered,score,"pixel_runs")
        d,rendered,score,method=best
        identifier="new-leirfall-iii-a-"+label
        item={"id":identifier,"source_label":label,"source_components":group,"bbox":b,"source_pixels":int(target.sum()),"d":d,"review_status":"candidate_group_needs_contact_or_boundary_review" if label in UNCERTAIN else "source_label_candidate","milestone_eligible_candidate":label not in UNCERTAIN,"mask_iou":score,"geometry_method":method}
        items.append(item)
        selected[y:y+bh,x:x+bw]|=target
        total[y:y+bh,x:x+bw]|=rendered
        (OUT/"elements"/(identifier+".svg")).write_bytes(svg(b,[item]))
    composition=svg([0,0,W,H],items)
    (OUT/"composition.svg").write_bytes(composition)
    m=np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=composition))).convert("RGBA"))[:,:,3]>127
    assert np.array_equal(m,total)
    overlay=im.copy()
    overlay.paste(Image.new("RGB",im.size,(25,65,230)),(0,0),Image.fromarray(np.where(total,180,0).astype(np.uint8)))
    overlay.thumbnail((1400,1400))
    overlay.save(OUT/"overlay.jpg",quality=94)
    manifest={k:rec[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    manifest.update(width_px=W,height_px=H,coordinate_system="native_source_pixels",review_status="candidate",complete_panel_claim=False,source_threshold=150,scope="Visually selected numbered source groups; merged contacts and incompletely selected outlines remain provisional. Omitted labels require further inspection. Printed numbers and scale bar excluded.",unresolved_labels=EXCLUDED_LABELS,elements=items,composition_sha256=hashlib.sha256(composition).hexdigest(),minimum_mask_iou=min(e["mask_iou"] for e in items),composition_mask_iou=iou(total,selected))
    (OUT/"scene.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    batches=[];batch=[]
    for e in items:
        if batch and len(svg([0,0,W,H],batch+[e]))>35000:
            batches.append(batch);batch=[]
        batch.append(e)
    if batch:batches.append(batch)
    for i,b in enumerate(batches):
        (OUT/f"import-{i:02d}.svg").write_bytes(svg([0,0,W,H],b))
    print(json.dumps({"source":SOURCE,"groups":len(items),"conservative_source_label_candidates":sum(e["milestone_eligible_candidate"] for e in items),"batches":[len(b) for b in batches],"minimum_iou":manifest["minimum_mask_iou"],"composition_mask_iou":manifest["composition_mask_iou"],"sha256":manifest["composition_sha256"]}),flush=True)
if __name__=="__main__":
    main()
