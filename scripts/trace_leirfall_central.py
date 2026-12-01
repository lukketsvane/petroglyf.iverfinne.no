import hashlib
import json
import sqlite3
from pathlib import Path

import numpy as np
from PIL import Image

from trace_leirfall_scene import ROOT, SOURCE_ID, extract
from trace_leirfall_upper import compact, markup, render

OUT=ROOT/"data/nordic-scene-candidates/NR-006"
SHA="a6d66848ef42f996e79d95839197aea364325d50c3cb3e9801c5dc8c7b238133"
CROPS=[(1300,620,1590,1020),(1100,720,1630,1140),(590,850,1100,1320),(940,840,1500,1245),(1350,820,1720,1160),(1250,610,1510,830),(540,1020,885,1240),(1540,690,1750,955),(1120,870,1470,1180),(1350,760,1600,970),(1535,680,1700,950),(1100,810,1440,1080),(1310,930,1600,1245)]
REGIONS=[
    (5,"66","angular_lines",[(48,170),(82,170),(84,158),(98,158),(98,185),(48,185)]),
    (5,"67","intersecting_lines",[(146,23),(159,23),(159,32),(151,32),(110,154),(145,176),(145,182),(79,143),(76,132),(84,130),(91,139),(106,151)]),
    (5,"68","small_marks",(110,27,145,45)),
    (5,"69","ring_and_short_lines",(94,67,117,108)),
    (5,"70","short_line",(148,83,157,104)),
    (5,"71","parallel_lines",[(158,27),(183,27),(183,36),(177,36),(171,64),(158,72)]),
    (5,"72","line",[(188,31),(229,31),(229,41),(211,40),(184,122),(177,122),(201,43)]),
    (9,"73","incomplete_curve",(31,121,52,144)),
    (9,"74","small_curves",(62,121,76,145)),
    (9,"75","small_curve",(54,108,72,122)),
    (9,"76","comb_like",(84,121,111,143)),
    (9,"78","parallel_curves",[(60,55),(94,49),(93,63),(62,84),(58,80)]),
    (9,"79","angular_mark",(70,92,86,110)),
    (9,"80","branching_curve",[(76,76),(83,48),(92,27),(105,13),(127,12),(152,28),(153,35),(140,35),(114,18),(116,35),(139,53),(134,56),(106,33),(95,55),(82,80)]),
    (9,"81","short_curved_line",(131,62,148,78)),
    (9,"82","short_curved_lines",(123,79,147,99)),
    (9,"83","spiral",(111,103,190,183)),
    (9,"84","short_parallel_strokes",(203,117,221,143)),
    (9,"85","comb_like",(181,78,224,102)),
    (9,"86","comb_like_and_curve",[(173,48),(199,48),(203,44),(227,45),(241,47),(243,70),(228,71),(228,79),(174,79)],[(201,35,224,52)]),
    (10,"87","incomplete_outline",(3,54,43,111),[(6,69,28,87)]),
    (10,"88","ring",(10,21,34,52)),
    (10,"89","outline",(46,0,138,102)),

    (2,"111","oval",(161,34,198,93)),
    (2,"112","comb_like_and_dot",[(201,53),(218,53),(229,36),(259,36),(259,62),(239,94),(219,98),(221,126),(190,130),(190,93),(202,80)],[(205,38,235,56)]),
    (2,"113","comb_like",[(260,16),(337,15),(337,43),(308,65),(296,93),(275,102),(256,101),(258,77),(272,46)],[(253,5,276,25)]),
    (2,"114","oval",(304,57,343,110),[(337,94,367,113)]),
    (2,"115","oval",(235,102,275,154)),
    (2,"116","divided_oval",(195,131,249,174)),
    (2,"117","divided_oval",(214,170,254,223)),
    (2,"118","divided_oval",(172,174,226,207)),
    (2,"119","incomplete_outline",(188,216,223,249)),
    (6,"120","divided_outline",(114,18,153,77)),
    (6,"121","radial_mark",(97,59,123,83)),
    (6,"122","divided_outlines",[(94,84),(148,83),(155,112),(181,96),(185,134),(164,151),(94,152)]),
    (6,"123","incomplete_outline_and_dots",(57,123,97,187)),
    (6,"124","angular_mark",(105,144,139,172)),
    (6,"125","curved_lines",(183,76,280,150),[(242,139,278,153)]),
    (2,"126","divided_oval",(249,216,277,265)),
    (2,"127","oval",(248,263,289,320)),
    (2,"128","radial_mark",(140,135,193,181)),
    (2,"129","radial_mark",(91,143,135,189)),
    (2,"central-unlabelled-01","fragmented_marks",(272,151,302,193)),

    (3,"130","curve",(56,60,92,98)),
    (3,"131","curve",(110,36,147,94),[(102,54,128,73)]),
    (3,"132","oval_and_internal_stroke",(116,90,155,149)),
    (3,"133","comb_like",(185,58,215,83)),
    (3,"134","comb_like",(233,47,334,112),[(247,48,280,65),(311,50,337,70)]),
    (3,"135","angular_mark",(67,101,96,139)),
    (3,"136","angular_mark",(80,126,116,158),[(102,100,118,125)]),
    (3,"137","curve_and_short_marks",[(194,107),(216,107),(223,117),(239,116),(243,137),(225,146),(195,136)],[(210,102,239,121)]),
    (3,"138","small_curves",(243,99,267,129)),
    (3,"139","paired_outlines",(30,149,86,202)),
    (3,"140","paired_outlines",(83,161,141,220)),
    (3,"141","divided_outline",[(166,102),(184,102),(184,133),(203,142),(226,142),(242,166),(241,205),(222,211),(209,193),(187,211),(166,204)]),
    (3,"142","incomplete_outline",(245,139,284,159),[(254,132,284,146)]),
    (3,"143","paired_ovals",(0,238,75,307)),
    (3,"144","curve",(97,241,120,270)),
    (3,"145","oval",(84,260,113,318),[(72,246,91,280)]),
    (3,"146","paired_outlines",(111,247,156,320),[(138,235,152,256),(139,307,166,323)]),
    (3,"147","oval",(41,303,81,359),[(69,331,92,365)]),
    (3,"148","incomplete_curve",(78,316,102,344),[(77,335,98,360)]),
    (3,"149","incomplete_curve",(111,324,138,348)),
    (3,"150","short_curve",(137,246,154,266)),
    (3,"151","divided_outline",(163,221,208,307)),
    (3,"152","angular_mark",(125,355,156,385)),
    (3,"153","incomplete_divided_outline",(153,324,181,377)),
    (3,"154","angle",(224,267,251,294)),
    (3,"155","line",(263,202,281,259)),
    (3,"156","divided_oval",(280,202,320,281)),
    (3,"157","oval",(302,138,337,194)),
    (3,"158","divided_outline_and_line",[(320,224),(343,224),(359,239),(361,258),(344,271),(320,281),(320,255)]),
    (3,"159","line",(366,189,384,253)),
    (3,"160","line",(388,175,402,226)),
    (3,"161","divided_outline",(390,180,421,232),[(413,222,432,247)]),
    (3,"162","fragmented_marks",(418,171,448,211),[(435,193,466,222)]),
    (3,"163","comb_like",[(335,125),(351,125),(360,139),(424,139),(433,170),(409,179),(337,168)]),
    (3,"central-unlabelled-02","curved_line",[(152,58),(167,58),(168,144),(162,171),(144,191),(132,193),(131,179),(148,169),(153,143)]),
    (3,"central-unlabelled-03","curved_line",[(204,82),(220,82),(215,99),(194,108),(185,131),(175,131),(175,111),(190,94)]),
    (12,"164","short_strokes",(60,17,105,32)),
    (12,"165","incomplete_concentric_outline",(72,39,101,66),[(98,29,123,46)]),
    (12,"166","spiral",(90,44,162,107)),
    (12,"167","concentric_outline",(164,55,198,85)),
    (4,"168","three_lobed_outline",(207,103,296,166)),
    (12,"169","incomplete_outline",[(147,100),(198,100),(198,110),(171,112),(169,143),(161,153),(146,153)],[(115,124,145,145)]),
    (4,"170","oval",(149,215,183,275)),
    (12,"171","divided_oval",(42,200,93,258)),
    (12,"172","oval_with_dot",(112,197,151,263)),
    (12,"173","oval",(244,155,280,222)),
]

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        rec=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE_ID,)).fetchone())
    raw=ROOT/"helleristninger"/rec["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==rec["sha256"]==SHA
    source=Image.open(raw).convert("RGB")
    w,h=source.size
    assert (w,h)==(2073,2414)
    binary=np.asarray(source.convert("L"))<165
    folder=OUT/SHA
    folder.mkdir(parents=True,exist_ok=True)
    prior_path=ROOT/"data/nordic-scene-candidates/NR-005"/SHA/"figma-export.svg"
    prior=render(prior_path.read_text(encoding="utf-8"))
    assert prior.shape==binary.shape
    total=np.zeros((h,w),bool)
    owner=np.zeros((h,w),np.int16)
    items=[]
    contacts=[]
    cross=[]
    for crop,label,kind,region,*holes in REGIONS:
        x,y,mask=extract(binary,CROPS[crop][:2],region,holes[0] if holes else [])
        bh,bw=mask.shape
        identifier="new-leirfall-iii-c-"+label
        item={"element_id":identifier,"source_label":label,"motif_class":kind,"review_status":"candidate","bbox":[x,y,bw,bh],"source_pixels":int(mask.sum()),"d":compact(mask,x,y)}
        assert np.array_equal(render(markup([x,y,bw,bh],[item])),mask),identifier
        area=owner[y:y+bh,x:x+bw]
        previous=area[mask&(area>0)]
        for n in np.unique(previous):
            contacts.append({"first":items[int(n)-1]["element_id"],"second":identifier,"overlap_pixels":int((previous==n).sum()),"status":"unresolved_selection_contact"})
        n=int((prior[y:y+bh,x:x+bw]&mask).sum())
        if n:cross.append({"element_id":identifier,"previous_mask_overlap_pixels":n,"status":"unresolved_cross_batch_contact"})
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
    for i in (2,3,4,5,6,9,10,12):
        overlay.crop(CROPS[i]).save(folder/f"review-{i}.png")
    result={"source_id":SOURCE_ID,"source_sha256":SHA,"source_url":rec["source_url"],"width_px":w,"height_px":h,"review_status":"candidate","scope":"additional central regions","elements":items,"unresolved_contacts":contacts,"cross_batch_contacts":cross,"batches":[len(b) for b in batches],"svg_sha256":hashlib.sha256(full.encode()).hexdigest(),"mask_iou":1.0}
    (folder/"scene.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("elements","unresolved_contacts","cross_batch_contacts")}|{"elements":len(items),"contacts":len(contacts),"cross_contacts":len(cross),"cross_pixels":int((prior&total).sum()),"overlap_pixels":sum(c["overlap_pixels"] for c in contacts)}),flush=True)

if __name__=="__main__":
    main()
