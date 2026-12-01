import hashlib, io, json, sqlite3
from pathlib import Path
import numpy as np
from PIL import Image
import cairosvg

root=Path(r"C:\Users\Iver\Documents\GitHub\petroglyf.iverfinne.no")
out=root/"data/nordic-scenes/bro10-20261201T1119Z/revision-003"
out.mkdir(exist_ok=False)
source=root/"helleristninger/sources/nordic_archives/raw/shfa_109854.jpg"
sha=hashlib.sha256(source.read_bytes()).hexdigest()
assert sha=="c01c4497fd696bb0d986a896379b52270758f9c4a9a8dc5ca17c35ffb54b8349"
im=Image.open(source).convert("RGB")
w,h=im.size
assert (w,h)==(2343,2255)
a=np.asarray(im)
dark=(a.max(axis=2)<175)&((a.max(axis=2)-a.min(axis=2))<45)
boxes=[
("upper-short-boat",(624,15,704,71)),
("upper-right-boat",(885,8,1016,57)),
("central-long-boat",(413,368,755,442)),
("right-upper-quadruped-like",(893,327,982,394)),
("middle-lower-boat",(532,582,679,660)),
("lower-left-quadruped-like",(179,696,234,740)),

("lower-left-quadruped-like-3",(289,720,338,765)),
("far-lower-left-quadruped-like",(131,787,183,844)),
("lower-middle-quadruped-like",(294,837,368,905)),
("lower-middle-quadruped-like-2",(406,776,479,833)),

("lower-right-quadruped-like",(570,754,639,796)),

("right-lower-quadruped-like",(715,759,788,821)),
]
def path_for(mask,x,y):
    live={}
    rects=[]
    for iy,row in enumerate(mask):
        e=np.flatnonzero(np.diff(np.r_[False,row,False]))
        runs=set(zip(e[::2],e[1::2]))
        for k in sorted(live.keys()-runs):
            rects.append((*k,live.pop(k),iy))
        for k in sorted(runs):
            live.setdefault(k,iy)
    rects.extend((*k,start,mask.shape[0]) for k,start in sorted(live.items()))
    return "".join(f"M{x+l} {y+t}h{r-l}v{b-t}h{l-r}Z" for l,r,t,b in rects)
def svg(paths,view):
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+view+'">'+"".join(f'<path id="{i}" fill="#161616" d="{p}"/>' for i,p in paths)+'</svg>\n'
def rendered(s,width,height):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=s.encode(),output_width=width,output_height=height))).convert("RGBA"))[:,:,3]>=128
union=np.zeros((h,w),bool)
paths=[]
records=[]
for n,(label,box) in enumerate(boxes,1):
    x,y,x2,y2=[round(v*w/1100) if k%2==0 else round(v*h/1059) for k,v in enumerate(box)]
    mask=dark[y:y2,x:x2].copy()
    if label=="middle-lower-boat":
        mask[:round(592*h/1059)-y,round(590*w/1100)-x:round(619*w/1100)-x]=False
    assert mask.any() and not np.any(union[y:y2,x:x2]&mask),label
    union[y:y2,x:x2]|=mask
    eid=f"new-bro10-c01c4497-{n:02d}"
    p=path_for(mask,x,y)
    individual=svg([(eid,p)],f"{x} {y} {x2-x} {y2-y}")
    diff=int(np.count_nonzero(rendered(individual,x2-x,y2-y)!=mask))
    assert diff==0,(eid,diff)
    (out/f"{eid}.svg").write_text(individual,encoding="utf8")
    paths.append((eid,p))
    records.append(dict(element_id=eid,label=label,selection_bbox=[x,y,x2,y2],source_pixels=int(mask.sum()),render_differing_pixels=diff,status="local_draft_pending_figma_sync"))
full=svg(paths,f"0 0 {w} {h}")
(out/"candidate.svg").write_text(full,encoding="utf8")
diff=int(np.count_nonzero(rendered(full,w,h)!=union))
assert diff==0,diff
overlay=a.copy()
overlay[union]=[0,105,255]
preview=Image.fromarray(overlay); preview.thumbnail((1100,1100))
preview.save(out/"selection-overlay.png")
Image.fromarray((union*255).astype("uint8")).save(out/"selection-mask.png")
db=sqlite3.connect((root/"data/catalog.sqlite3").as_uri()+"?mode=ro",uri=True)
db.row_factory=sqlite3.Row
row=dict(db.execute("select source_id,sha256,source_url,site,rights_holder,licence,licence_url from sources where source_id='shfa_109854'").fetchone())
assert row["sha256"]==sha
report={**row,"schema_version":1,"native_dimensions":[w,h],"status":"pending_figma_sync_not_submitted","figma_blocker":"Required figma-use skill absent from installed skills; live metadata showed no source board; configuration-aware queue stale.","source_selection":"Manually selected native-coordinate boxes around separated boat-like and quadruped-like observations; neutral dark pixels only. Excluded central touching complex, red survey marks, lower scale, isolated dots and uncertain or truncated traces. First attempt failed overlap validation; three overlapping selections withheld. Revision 003 removes incidental pixels from adjacent boat and animal observations after overlay inspection. No interpolation or chronology inferred; selected groups remain provisional, not authenticated motifs.","source_sha256":sha,"composition_svg_sha256":hashlib.sha256((out/"candidate.svg").read_bytes()).hexdigest(),"composition_render_differing_pixels":diff,"selected_pixels":int(union.sum()),"candidate_count":len(records),"milestone_credited":0,"local_path":out.relative_to(root).as_posix(),"records":records}
(out/"draft-manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n",encoding="utf8")
print(json.dumps({"candidate_count":len(records),"selected_pixels":int(union.sum()),"composition_differing_pixels":diff,"svg_bytes":(out/"candidate.svg").stat().st_size}))
