import argparse
from collections import defaultdict
from contextlib import closing
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
import sqlite3

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "research/scene_annotations.json"
SCHEMA = """
CREATE TABLE source_frames (
    frame_id TEXT PRIMARY KEY, source_id TEXT NOT NULL UNIQUE REFERENCES sources(source_id),
    width_px INTEGER NOT NULL CHECK(width_px>0), height_px INTEGER NOT NULL CHECK(height_px>0),
    dimensions_status TEXT NOT NULL, coordinate_system TEXT NOT NULL,
    coverage_status TEXT NOT NULL
);
CREATE TABLE scenes (
    scene_id TEXT PRIMARY KEY, frame_id TEXT NOT NULL REFERENCES source_frames(frame_id),
    parent_scene_id TEXT REFERENCES scenes(scene_id), kind TEXT NOT NULL
        CHECK(kind IN ('source_composition','candidate_composition','observed_scene','motif_group')),
    review_status TEXT NOT NULL CHECK(review_status IN ('unreviewed','candidate','reviewed','rejected')),
    description TEXT NOT NULL, evidence TEXT NOT NULL
);
CREATE TABLE elements (
    element_id TEXT PRIMARY KEY, frame_id TEXT NOT NULL REFERENCES source_frames(frame_id),
    figure_id TEXT UNIQUE REFERENCES figures(figure_id),
    kind TEXT NOT NULL CHECK(kind IN ('archive_trace','manual_trace','figma_trace')),
    motif_class TEXT NOT NULL, review_status TEXT NOT NULL
        CHECK(review_status IN ('unreviewed','candidate','reviewed','rejected')),
    path_d TEXT, fill_rule TEXT NOT NULL CHECK(fill_rule IN ('evenodd','nonzero')),
    a REAL NOT NULL, b REAL NOT NULL, c REAL NOT NULL, d REAL NOT NULL, e REAL NOT NULL, f REAL NOT NULL,
    evidence TEXT NOT NULL,
    CHECK((kind='archive_trace' AND figure_id IS NOT NULL AND path_d IS NULL)
       OR (kind IN ('manual_trace','figma_trace') AND figure_id IS NULL AND path_d IS NOT NULL))
);
CREATE TABLE scene_members (
    scene_id TEXT NOT NULL REFERENCES scenes(scene_id), element_id TEXT NOT NULL REFERENCES elements(element_id),
    evidence TEXT NOT NULL, PRIMARY KEY(scene_id,element_id)
);
CREATE TABLE element_relations (
    parent_element_id TEXT NOT NULL REFERENCES elements(element_id),
    child_element_id TEXT NOT NULL REFERENCES elements(element_id),
    relation TEXT NOT NULL CHECK(relation IN ('part_of','same_motif_as')),
    review_status TEXT NOT NULL CHECK(review_status IN ('candidate','reviewed','rejected')),
    evidence TEXT NOT NULL, PRIMARY KEY(parent_element_id,child_element_id,relation),
    CHECK(parent_element_id != child_element_id)
);
CREATE TABLE scene_relations (
    scene_id TEXT NOT NULL REFERENCES scenes(scene_id), related_scene_id TEXT NOT NULL REFERENCES scenes(scene_id),
    relation TEXT NOT NULL CHECK(relation='same_scene_as'),
    review_status TEXT NOT NULL CHECK(review_status IN ('candidate','reviewed','rejected')),
    evidence TEXT NOT NULL, PRIMARY KEY(scene_id,related_scene_id,relation),
    CHECK(scene_id != related_scene_id)
);
CREATE INDEX scenes_frame ON scenes(frame_id);
CREATE INDEX elements_frame ON elements(frame_id);
CREATE INDEX members_element ON scene_members(element_id);
CREATE VIEW element_geometry AS
SELECT e.*,coalesce(e.path_d,f.svg_figures_d) AS geometry_d,
    f.svg_path,fa.svg_sha256,ad.decision AS atlas_decision,f.dual_trace_qa_status
FROM elements e LEFT JOIN figures f USING(figure_id)
LEFT JOIN figure_audit fa USING(figure_id) LEFT JOIN atlas_decisions ad USING(figure_id);
"""
SCENE_KEYS = {
    "source_frames": ("frame_id",),
    "scenes": ("scene_id",),
    "elements": ("element_id",),
    "scene_members": ("scene_id","element_id"),
    "element_relations": ("parent_element_id","child_element_id","relation"),
    "scene_relations": ("scene_id","related_scene_id","relation"),
}
SCENE_COLUMNS = {
    "source_frames": "frame_id source_id width_px height_px dimensions_status coordinate_system coverage_status",
    "scenes": "scene_id frame_id parent_scene_id kind review_status description evidence",
    "elements": "element_id frame_id figure_id kind motif_class review_status path_d fill_rule a b c d e f evidence",
    "scene_members": "scene_id element_id evidence",
    "element_relations": "parent_element_id child_element_id relation review_status evidence",
    "scene_relations": "scene_id related_scene_id relation review_status evidence",
}
SCENE_COLUMNS = {k:v.split() for k,v in SCENE_COLUMNS.items()}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source_dimensions(archive):
    dims = defaultdict(set)
    for file in sorted((archive/"sources").glob("*/manifest.jsonl")):
        with file.open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                w,h = r.get("width_px"),r.get("height_px")
                if type(w) is int and type(h) is int and w>0 and h>0 and r.get("sha256"):
                    dims[r["sha256"]].add((w,h))
    return dims


def frame_dimensions(extent, reported):
    w,h = extent
    if len(reported)==1:
        rw,rh = next(iter(reported))
        if w<=rw and h<=rh:
            return rw,rh,"reported_dimensions"
        return w,h,"reported_extent_conflict"
    return w,h,"conflicting_dimensions" if reported else "observed_extent_only"


def insert(db,table,row):
    cols=SCENE_COLUMNS[table]
    require(set(row)<=set(cols),f"Unexpected {table} fields: {set(row)-set(cols)}")
    db.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",tuple(row.get(c) for c in cols))


def validate_hierarchy(edges, label):
    graph=defaultdict(list)
    for parent,child in edges:
        graph[parent].append(child)
    done,active=set(),set()
    def visit(node):
        require(node not in active,f"Cycle in {label}: {node}")
        if node in done:
            return
        active.add(node)
        for child in graph.get(node,()):
            visit(child)
        active.remove(node)
        done.add(node)
    for node in list(graph):
        visit(node)


def validate_scenes(db):
    require(not db.execute("PRAGMA foreign_key_check").fetchall(),"Scene foreign key failure")
    require(not db.execute("SELECT 1 FROM scene_members m JOIN scenes s USING(scene_id) JOIN elements e USING(element_id) WHERE s.frame_id != e.frame_id LIMIT 1").fetchone(),"Cross-frame scene membership")
    require(not db.execute("SELECT 1 FROM scenes s JOIN scenes p ON s.parent_scene_id=p.scene_id WHERE s.frame_id!=p.frame_id LIMIT 1").fetchone(),"Cross-frame nesting")
    require(not db.execute("SELECT 1 FROM element_relations r JOIN elements p ON p.element_id=r.parent_element_id JOIN elements c ON c.element_id=r.child_element_id WHERE relation='part_of' AND p.frame_id!=c.frame_id LIMIT 1").fetchone(),"Cross-frame component relationship")
    validate_hierarchy(db.execute("SELECT parent_scene_id,scene_id FROM scenes WHERE parent_scene_id IS NOT NULL"),"scene nesting")
    validate_hierarchy(db.execute("SELECT parent_element_id,child_element_id FROM element_relations WHERE relation='part_of' AND review_status!='rejected'"),"motif nesting")
    require(not db.execute("SELECT 1 FROM figures f LEFT JOIN elements e USING(figure_id) WHERE e.element_id IS NULL LIMIT 1").fetchone(),"Unplaced archived figure")
    require(not db.execute("SELECT 1 FROM elements e LEFT JOIN scene_members m ON e.element_id=m.element_id LEFT JOIN scenes s ON m.scene_id=s.scene_id AND s.kind IN ('source_composition','candidate_composition') GROUP BY e.element_id HAVING count(s.scene_id)!=1 OR max(s.kind)!=CASE WHEN e.kind='figma_trace' THEN 'candidate_composition' ELSE 'source_composition' END LIMIT 1").fetchone(),"Element must belong to exactly one composition of its own representation")
    for e in db.execute("SELECT a,b,c,d,e,f FROM elements"):
        require(all(math.isfinite(x) for x in e) and abs(e[0]*e[3]-e[1]*e[2])>1e-12,"Invalid affine transform")
    require(not db.execute("SELECT 1 FROM elements e JOIN figures f USING(figure_id) JOIN source_frames sf USING(frame_id) WHERE sf.source_id!=f.source_id OR e.a!=1 OR e.b!=0 OR e.c!=0 OR e.d!=1 OR e.e!=crop_x OR e.f!=crop_y LIMIT 1").fetchone(),"Archive placement mismatch")
    require(not db.execute("SELECT 1 FROM elements e JOIN figures f USING(figure_id) JOIN source_frames sf USING(frame_id) WHERE crop_x<0 OR crop_y<0 OR crop_w<=0 OR crop_h<=0 OR crop_x+crop_w>sf.width_px OR crop_y+crop_h>sf.height_px LIMIT 1").fetchone(),"Invalid crop extent")
    return scene_summary(db)


def scene_summary(db):
    return {k:db.execute(f"SELECT count(*) FROM {k}").fetchone()[0] for k in SCENE_KEYS} | {
        "multi_element_compositions":db.execute("SELECT count(*) FROM (SELECT s.scene_id FROM scenes s JOIN scene_members m USING(scene_id) WHERE s.kind='source_composition' GROUP BY s.scene_id HAVING count(*)>1)").fetchone()[0],
        "reviewed_archaeological_scenes":db.execute("SELECT count(*) FROM scenes WHERE kind='observed_scene' AND review_status='reviewed'").fetchone()[0],
        "elements_by_kind":dict(db.execute("SELECT kind,count(*) FROM elements GROUP BY kind ORDER BY kind")),
        "source_frames_at_legacy_crop_cap":db.execute("SELECT count(*) FROM (SELECT frame_id FROM elements WHERE kind='archive_trace' GROUP BY frame_id HAVING count(*)>=24)").fetchone()[0],
        "frame_dimensions":dict(db.execute("SELECT dimensions_status,count(*) FROM source_frames GROUP BY dimensions_status")),
    }


def build_scenes(db,archive,annotations=ANNOTATIONS,before_annotations=None):
    db.executescript(SCHEMA)
    dims=source_dimensions(Path(archive))
    frames={}
    for source_id,sha,w,h in db.execute("SELECT source_id,sha256,max(crop_x+crop_w),max(crop_y+crop_h) FROM figures GROUP BY source_id,sha256 ORDER BY source_id"):
        require(w>0 and h>0,"Invalid source extent")
        frame="frame:"+sha
        root="composition:"+sha
        fw,fh,status=frame_dimensions((w,h),dims.get(sha,set()))
        db.execute("INSERT INTO source_frames VALUES (?,?,?,?,?,?,?)",(frame,source_id,fw,fh,status,"source_image_px_x_right_y_down","partial_or_unknown"))
        db.execute("INSERT INTO scenes VALUES (?,?,?,?,?,?,?)",(root,frame,None,"source_composition","unreviewed","Reassembly of existing traced regions","Shared source SHA-256 and native crop coordinates; no archaeological scene membership inferred."))
        frames[source_id]=(frame,root)
    for fid,source_id,x,y,w,h,vb,scale,motif in db.execute("SELECT f.figure_id,f.source_id,crop_x,crop_y,crop_w,crop_h,view_box,scale_calibrated,motif_class FROM figures f JOIN figure_audit USING(figure_id) ORDER BY f.figure_id"):
        require(not scale and vb and tuple(map(float,vb.split()))==(0,0,w,h),f"Unverified native crop transform: {fid}")
        frame,root=frames[source_id]
        db.execute("INSERT INTO elements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(fid,frame,fid,"archive_trace",motif,"unreviewed",None,"evenodd",1,0,0,1,x,y,"Native source-image crop recorded by the scientific tracing pipeline."))
        db.execute("INSERT INTO scene_members VALUES (?,?,?)",(root,fid,"Recorded source-frame placement"))
    if before_annotations:
        before_annotations()
    authored=json.loads(Path(annotations).read_text(encoding="utf-8"))
    require(authored["schema_version"]==1,"Unsupported scene annotation version")
    for table in ("scenes","elements","scene_members","element_relations","scene_relations"):
        for r in authored.get(table,[]):
            require(r.get("evidence","").strip(),f"Missing annotation evidence in {table}")
            if table=="elements":
                require(r.get("kind")=="manual_trace" and r.get("path_d"),"Manual element requires its own geometry")
            insert(db,table,r)
            if table=="elements":
                root=db.execute("SELECT scene_id FROM scenes WHERE frame_id=? AND kind='source_composition'",(r["frame_id"],)).fetchone()
                require(root,"Manual element needs a source frame")
                db.execute("INSERT INTO scene_members VALUES (?,?,?)",(root[0],r["element_id"],"Authored component in source coordinates"))
    return validate_scenes(db)


def allowed_elements(db):
    return db.execute("""
SELECT e.element_id,e.frame_id,e.figure_id,e.geometry_d,e.fill_rule,e.a,e.b,e.c,e.d,e.e,e.f,e.motif_class
FROM element_geometry e
WHERE coalesce(e.atlas_decision,'')!='exclude' AND coalesce(e.motif_class,'')!='non_motif_artifact'
AND e.review_status!='rejected' AND e.kind!='figma_trace' ORDER BY e.frame_id,e.element_id
""")


def export_compositions(db,output):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    rows=defaultdict(list)
    for r in allowed_elements(db):
        rows[r[1]].append(r)
    manifest=[]
    for frame,w,h,scene in db.execute("SELECT f.frame_id,width_px,height_px,s.scene_id FROM source_frames f JOIN scenes s USING(frame_id) WHERE s.kind='source_composition' ORDER BY f.frame_id"):
        parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" data-scene-id="{escape(scene,quote=True)}">']
        parts.append("<title>Partial source composition</title>")
        for r in rows[frame]:
            eid,_,_,path,rule,*tail=r
            matrix=" ".join(str(x) for x in tail[:6])
            parts.append(f'<path id="{escape(eid,quote=True)}" transform="matrix({matrix})" d="{escape(path,quote=True)}" fill="#171717" fill-rule="{rule}"/>')
        parts.append("</svg>")
        payload="\n".join(parts).encode("utf8")
        filename=frame.removeprefix("frame:")+".svg"
        (output/filename).write_bytes(payload)
        manifest.append({"scene_id":scene,"file":filename,"elements":len(rows[frame]),"sha256":hashlib.sha256(payload).hexdigest()})
    (output/"MANIFEST.json").write_text(json.dumps({"coverage":"partial_or_unknown","compositions":manifest},indent=2)+"\n",encoding="utf8")
    return len(manifest)


COMMANDS=re.compile(r"[MLZ]")

def normalized_transform(native,thumb):
    if COMMANDS.findall(native)!=COMMANDS.findall(thumb):
        return None
    n=np.fromstring(re.sub(r"[MLZ,]"," ",native),sep=" ")
    t=np.fromstring(re.sub(r"[MLZ,]"," ",thumb),sep=" ")
    if len(n)!=len(t) or not len(n) or len(n)%2:
        return None
    n=n.reshape(-1,2)
    t=t.reshape(-1,2)
    lo=n.min(axis=0);extent=n.max(axis=0)-lo
    scale=92/max(float(extent.max()),1e-9)
    offset=(100-extent*scale)/2
    if np.max(np.abs((n-lo)*scale+offset-t))>.002:
        return None
    tx,ty=lo-offset/scale
    return [1/scale,float(tx),float(ty)]


def export_web(db,atlas):
    atlas=Path(atlas)
    read=lambda f:json.loads((atlas/f).read_text(encoding="utf8"))
    F=read("figures.json")
    thumbs=[d for i in range(8) for d in read(f"thumbs-{i}.json")]
    excluded=read("excluded-figures.json")
    junk=F["motif_classes"].index("non_motif_artifact")
    frames={}
    misses=[]
    for i,(r,d) in enumerate(zip(F["rows"],thumbs)):
        fid=r[17]
        if r[7]==junk or fid in excluded or not d:
            continue
        record=db.execute("""SELECT e.frame_id,e.geometry_d,e.e,e.f,s.source_id,s.site,s.country,s.source_url,f.width_px,f.height_px
FROM element_geometry e JOIN source_frames f USING(frame_id) JOIN sources s USING(source_id) WHERE e.figure_id=?""",(fid,)).fetchone()
        if not record:
            misses.append(fid)
            continue
        frame,native,x,y,source,site,country,url,w,h=record
        transform=normalized_transform(native,d)
        if not transform:
            misses.append(fid)
            continue
        scale,tx,ty=transform
        if frame not in frames:
            frames[frame]={"id":frame,"source_id":source,"site":site or "Unnamed site","country":country,"source_url":url,"width":w,"height":h,"members":[]}
        frames[frame]["members"].append([i,scale,x+tx,y+ty])
    require(frames,"No web scene matches")
    rows=sorted(frames.values(),key=lambda v:(-len(v["members"]),v["id"]))
    payload={"schema_version":1,"coverage":"partial_source_compositions","scenes":rows,"unmatched_figures":len(misses)}
    from .workbench import export_workbench
    report=export_workbench(db,atlas,payload)
    return {"web_compositions":len(rows),"web_elements":sum(len(r["members"]) for r in rows),"unmatched_figures":len(misses),**report}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["export","check"],default="export",nargs="?")
    parser.add_argument("--database",type=Path,default=ROOT/"data/catalog.sqlite3")
    args=parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        report=validate_scenes(db)
        if args.action=="export":
            report["svg_compositions"]=export_compositions(db,ROOT/"data/scenes")
            report.update(export_web(db,ROOT/"atlas"))
        print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
