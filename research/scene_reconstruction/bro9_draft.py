import hashlib, io, json, os, sqlite3
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import cairosvg

root=Path(r"C:\Users\Iver\Documents\GitHub\petroglyf.iverfinne.no")
out=root/"data/nordic-scenes/bro9-20261201T1024/revision-002"
source=root/"helleristninger/sources/nordic_archives/raw/shfa_109852.jpg"
sha=hashlib.sha256(source.read_bytes()).hexdigest()
assert sha=="74429a62cbce4fbaeb7c1f8f8e9eb2e9db0c5192c5ebd7545bb9a18f74e1881c"
im=Image.open(source).convert("RGB")
w,h=im.size
assert (w,h)==(2589,1562)
a=np.asarray(im)
dark=(a.max(axis=2)<175)&((a.max(axis=2)-a.min(axis=2))<45)
for ex in [(760,307,779,328),(936,417,951,434),(945,401,965,419),(989,368,1009,388)]:
    x,y,x2,y2=[round(v*w/1300) if k%2==0 else round(v*h/784) for k,v in enumerate(ex)]
    dark[y:y2,x:x2]=False
boxes=[
("upper-raised-arms",(741,48,806,192)),
("upper-rectangular-with-head",(831,82,879,143)),
("upper-small-human-like",(871,158,910,235)),
("central-raised-arms",(768,199,850,344)),
("right-central-human-like",(880,293,951,423)),
("right-middle-human-like",(990,279,1067,402)),
("rightmost-human-like",(1096,309,1183,432)),
("left-human-like",(157,253,220,350)),
("left-central-quadruped-like",(363,289,481,357)),
("central-curved-line",(574,226,674,350)),
("lower-central-left-human-like",(484,425,542,536)),
("lower-central-right-human-like",(542,412,606,559)),
("central-quadruped-like",(665,360,797,452)),
]
def path_for(mask,x,y):
    live={}
    rects=[]
    for iy,row in enumerate(mask):
        e=np.flatnonzero(np.diff(np.r_[False,row,False]))
        runs=set(zip(e[::2],e[1::2]))
        for k in list(live):
            if k not in runs:
                rects.append((*k,live.pop(k),iy))
        for k in runs:
            live.setdefault(k,iy)
    rects.extend((*k,start,mask.shape[0]) for k,start in live.items())
    return "".join(f"M{x+l} {y+t}h{r-l}v{b-t}h{l-r}Z" for l,r,t,b in rects)
def svg(paths,view):
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+view+'">'+"".join(f'<path id="{i}" fill="#161616" d="{p}"/>' for i,p in paths)+'</svg>\n'
def rendered(s,width,height):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=s.encode(),output_width=width,output_height=height))).convert("RGBA"))[:,:,3]>=128
union=np.zeros((h,w),bool)
paths=[]
records=[]
for n,(label,box) in enumerate(boxes,1):
    x,y,x2,y2=[round(v*w/1300) if k%2==0 else round(v*h/784) for k,v in enumerate(box)]
    mask=dark[y:y2,x:x2]
    assert mask.any() and not np.any(union[y:y2,x:x2]&mask)
    union[y:y2,x:x2]|=mask
    eid=f"new-bro9-74429a62-{n:02d}"
    p=path_for(mask,x,y)
    individual=svg([(eid,p)],f"{x} {y} {x2-x} {y2-y}")
    got=rendered(individual,x2-x,y2-y)
    diff=int(np.count_nonzero(got!=mask))
    assert diff==0,(eid,diff)
    (out/f"{eid}.svg").write_text(individual,encoding="utf8")
    paths.append((eid,p))
    records.append(dict(element_id=eid,label=label,selection_bbox=[x,y,x2,y2],source_pixels=int(mask.sum()),render_differing_pixels=diff,status="local_draft_pending_figma_sync"))
full=svg(paths,f"0 0 {w} {h}")
(out/"candidate.svg").write_text(full,encoding="utf8")
got=rendered(full,w,h)
diff=int(np.count_nonzero(got!=union))
assert diff==0,diff
overlay=a.copy()
overlay[union]=[0,105,255]
preview=Image.fromarray(overlay); preview.thumbnail((1300,1300))
preview.save(out/"selection-overlay.png")
Image.fromarray((union*255).astype("uint8")).save(out/"selection-mask.png")
db=sqlite3.connect((root/"data/catalog.sqlite3").as_uri()+"?mode=ro",uri=True)
db.row_factory=sqlite3.Row
row=dict(db.execute("select source_id,sha256,source_url,site,rights_holder,licence,licence_url from sources where source_id='shfa_109852'").fetchone())
assert row["sha256"]==sha
report={**row,"schema_version":1,"native_dimensions":[w,h],"status":"pending_figma_sync_not_submitted","figma_blocker":"Required figma-use skill unavailable; skills list returned empty; live review metadata showed no existing board for source.","source_selection":"Manually selected native-coordinate boxes around visually separated dark stippled observations. Neutral dark ink selected using maximum channel <175 and channel range <45. No interpolation, topology repair or invented infill. Red documentation boundaries, modern orange marking, printed labels, black dot clusters and ambiguous or edge-truncated shapes withheld. First overlay exposed four adjacent solid-dot inclusions; these were excluded using explicit native-coordinate windows in revision 002. Selected stipple is not a set of separate motifs; observations remain provisional.","source_sha256":sha,"composition_svg_sha256":hashlib.sha256((out/"candidate.svg").read_bytes()).hexdigest(),"composition_render_differing_pixels":diff,"selected_pixels":int(union.sum()),"candidate_count":len(records),"milestone_credited":0,"local_path":out.relative_to(root).as_posix(),"records":records}
(out/"draft-manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n",encoding="utf8")
print(json.dumps({"candidate_count":len(records),"selected_pixels":int(union.sum()),"composition_differing_pixels":diff,"svg_bytes":(out/"candidate.svg").stat().st_size,"local_path":report["local_path"]}))
