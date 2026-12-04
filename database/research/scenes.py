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


def register_source_only_frames(db, records, dimensions):
    for record in records:
        source_id, sha = record["source_id"], record["sha256"]
        width, height = record["width_px"], record["height_px"]
        source = db.execute("SELECT s.sha256,sa.raw_status FROM sources s JOIN source_audit sa USING(source_id) "
                            "WHERE s.source_id=? AND s.quarantined=0", (source_id,)).fetchone()
        require(source and tuple(source) == (sha,"matched"), f"Source-only frame requires a verified original: {source_id}")
        require(type(width) is int and type(height) is int and dimensions.get(sha) == {(width,height)},
                f"Source-only frame requires unique native dimensions: {source_id}")
        require(not db.execute("SELECT 1 FROM source_frames WHERE source_id=? OR frame_id=?",
                               (source_id,"frame:"+sha)).fetchone(), f"Source-only frame already registered: {source_id}")
        db.execute("INSERT INTO source_frames VALUES (?,?,?,?,?,?,?)", ("frame:"+sha,source_id,width,height,"reported_dimensions",
                   "source_image_px_x_right_y_down","partial_or_unknown"))


def build_scenes(db,archive,annotations=ANNOTATIONS,before_annotations=None):
    db.executescript(SCHEMA)
    dims=source_dimensions(Path(archive))
    authored=json.loads(Path(annotations).read_text(encoding="utf-8"))
    require(authored["schema_version"]==1,"Unsupported scene annotation version")
    frames={}
    for source_id,sha,w,h in db.execute("SELECT source_id,sha256,max(crop_x+crop_w),max(crop_y+crop_h) FROM figures GROUP BY source_id,sha256 ORDER BY source_id"):
        require(w>0 and h>0,"Invalid source extent")
        frame="frame:"+sha
        root="composition:"+sha
        fw,fh,status=frame_dimensions((w,h),dims.get(sha,set()))
        db.execute("INSERT INTO source_frames VALUES (?,?,?,?,?,?,?)",(frame,source_id,fw,fh,status,"source_image_px_x_right_y_down","partial_or_unknown"))
        db.execute("INSERT INTO scenes VALUES (?,?,?,?,?,?,?)",(root,frame,None,"source_composition","unreviewed","Reassembly of existing traced regions","Shared source SHA-256 and native crop coordinates; no archaeological scene membership inferred."))
        frames[source_id]=(frame,root)
    register_source_only_frames(db, authored.get("source_only_frames", []), dims)
    for fid,source_id,x,y,w,h,vb,scale,motif in db.execute("SELECT f.figure_id,f.source_id,crop_x,crop_y,crop_w,crop_h,view_box,scale_calibrated,motif_class FROM figures f JOIN figure_audit USING(figure_id) ORDER BY f.figure_id"):
        require(not scale and vb and tuple(map(float,vb.split()))==(0,0,w,h),f"Unverified native crop transform: {fid}")
        frame,root=frames[source_id]
        db.execute("INSERT INTO elements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(fid,frame,fid,"archive_trace",motif,"unreviewed",None,"evenodd",1,0,0,1,x,y,"Native source-image crop recorded by the scientific tracing pipeline."))
        db.execute("INSERT INTO scene_members VALUES (?,?,?)",(root,fid,"Recorded source-frame placement"))
    if before_annotations:
        before_annotations()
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
CANDIDATE="fg_"
PAGE=1000


def thumb_pages(atlas,rows):
    return [d for i in range(math.ceil(rows/PAGE)) for d in json.loads((Path(atlas)/f"thumbs-{i}.json").read_text(encoding="utf8"))]


THUMB_DIGITS=1
thumb_number=lambda v:f"{round(float(v),THUMB_DIGITS)+0:g}"


def path_thumb(native):
    """Absolute M/L/H/V/Z path -> thumbnail fitted to 4..96, its placement [s,tx,ty] and native extent."""
    native=native.replace(","," ")
    require(re.fullmatch(r"[MLHVZ0-9.\-\s]+",native),"Unsupported native path")
    steps=[];x=y=0.0
    for cmd,args in re.findall(r"([MLHVZ])([^MLHVZ]*)",native):
        v=[float(t) for t in args.split()]
        if cmd=="Z":
            steps.append(None);continue
        pts=[(h,y) for h in v] if cmd=="H" else [(x,w) for w in v] if cmd=="V" else list(zip(v[::2],v[1::2]))
        for k,(x,y) in enumerate(pts):
            steps.append(("M" if cmd=="M" and k==0 else "L",x,y))
    xy=np.array([t[1:] for t in steps if t])
    lo=xy.min(axis=0);extent=xy.max(axis=0)-lo
    scale=92/max(float(extent.max()),1e-9);offset=(100-extent*scale)/2
    out=["Z" if t is None else t[0]+" ".join(thumb_number(c) for c in (np.array(t[1:])-lo)*scale+offset) for t in steps]
    tx,ty=lo-offset/scale
    return "".join(out),[1/scale,float(tx),float(ty)],[float(lo[0]),float(lo[1]),float(extent[0]),float(extent[1])]


def candidate_metrics(thumb,extent):
    from PIL import Image,ImageDraw
    from scipy import ndimage
    from scipy.spatial import ConvexHull
    n=400
    mask=np.zeros((n,n),bool)
    for part in thumb.split("Z"):
        pts=[(float(a)*n/100,float(b)*n/100) for a,b in re.findall(r"[ML](-?[\d.e-]+) (-?[\d.e-]+)",part)]
        if len(pts)>2:
            im=Image.new("1",(n,n));ImageDraw.Draw(im).polygon(pts,fill=1);mask^=np.array(im,bool)
    ratio=round(extent[2]/max(extent[3],1e-9),5);area=int(mask.sum())
    if not area:
        return [ratio,0,0,0,0,0,"not_dual_traced"]
    ys,xs=np.nonzero(mask)
    corners=np.concatenate([np.stack([xs+dx,ys+dy],1) for dx in (0,1) for dy in (0,1)])
    edge=int((mask&~ndimage.binary_erosion(mask)).sum())
    return [ratio,round(area/ConvexHull(corners).volume,4),round(4*math.pi*area/edge**2,4),int(ndimage.label(~np.pad(mask,1))[1]-1),
        int(ndimage.label(mask)[1]),round(area/((np.ptp(xs)+1)*(np.ptp(ys)+1)),5),"not_dual_traced"]


def raster(thumb, n=24):
    from PIL import Image, ImageDraw
    mask = np.zeros((n, n), bool)
    for part in thumb.split("Z"):
        pts = [(float(a)*n/100, float(b)*n/100) for a, b in re.findall(r"[ML](-?[\d.e-]+) (-?[\d.e-]+)", part)]
        if len(pts) > 2:
            im = Image.new("1", (n, n)); ImageDraw.Draw(im).polygon(pts, fill=1); mask ^= np.array(im, bool)
    return mask


def simplify(points, tolerance):
    """Douglas-Peucker on one closed ring."""
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    d = b - a
    norm = np.hypot(*d)
    dist = np.abs(np.cross(d, points - a))/norm if norm else np.hypot(*(points - a).T)
    k = int(np.argmax(dist))
    if dist[k] <= tolerance:
        return np.array([a, b])
    return np.vstack([simplify(points[:k+1], tolerance)[:-1], simplify(points[k:], tolerance)])


def lite_outline(thumb, tolerance=4.0, smallest=6, rings=8):
    """A light silhouette for overviews: the largest rings, simplified, integer coordinates in the 0..100 box."""
    out = []
    for part in thumb.split("Z"):
        pts = np.array([(float(a), float(b)) for a, b in re.findall(r"[ML](-?[\d.e-]+) (-?[\d.e-]+)", part)])
        if len(pts) < 3 or np.ptp(pts, axis=0).max() < smallest:
            continue
        ring = []
        for x, y in np.rint(simplify(pts, tolerance)).astype(int):
            if not ring or ring[-1] != (x, y):
                ring.append((x, y))
        if len(ring) >= 3:
            out.append((np.ptp(pts, axis=0).max(), "M" + "L".join(f"{x} {y}" for x, y in ring) + "Z"))
    out.sort(key=lambda r: -r[0])
    return "".join(r for _, r in out[:rings])


def similarity(thumbs):
    """Shape similarity in two dimensions: silhouettes -> 40 principal components -> t-SNE, scaled to 0..1000."""
    from sklearn.manifold import TSNE
    x = np.array([raster(t).ravel() if t else np.zeros(576, bool) for t in thumbs], np.float32)
    x -= x.mean(axis=0)
    components = np.linalg.svd(x, full_matrices=False)[2][:40]
    y = TSNE(n_components=2, init="pca", random_state=0, perplexity=40).fit_transform(x @ components.T)
    y = (y - y.min(axis=0))/np.maximum(y.max(axis=0) - y.min(axis=0), 1e-9)*1000
    return np.round(y, 1)


def eligible_candidates(db):
    return db.execute("""
SELECT c.element_id,c.source_id,c.site_context_date_from_year,c.site_context_date_to_year,
    g.geometry_d,g.fill_rule,g.a,g.b,g.c,g.d,g.e,g.f,m.scene_id
FROM element_catalog c JOIN element_geometry g USING(element_id) JOIN scene_members m USING(element_id)
JOIN scenes s ON s.scene_id=m.scene_id AND s.kind='candidate_composition'
WHERE c.representation='figma_candidate' AND c.count_status='eligible' AND g.review_status!='rejected'
ORDER BY c.element_id""").fetchall()


def export_candidates(db,atlas):
    """Site figure rows, thumbnails and shape metrics: every eligible archived figure and catalogue candidate, sorted by place."""
    atlas=Path(atlas)
    read=lambda f:json.loads((atlas/f).read_text(encoding="utf8"))
    F=read("figures.json");M=read("shape-metrics.json")
    keep=[i for i,r in enumerate(F["rows"]) if not r[17].startswith(CANDIDATE)]
    every=thumb_pages(atlas,len(F["rows"]))
    rows,metrics,thumbs=[F["rows"][i] for i in keep],[M["rows"][i] for i in keep],[every[i] for i in keep]
    base=len(rows)
    def code(key,value):
        if value not in F[key]:
            F[key].append(value)
        return F[key].index(value)
    first={}
    for fid,sid in db.execute("SELECT figure_id,source_id FROM figures ORDER BY figure_id"):
        first.setdefault(sid,[]).append(fid)
    by_id={r[17]:r for r in rows}
    unclassified=F["motif_classes"].index("unclassified_motif")
    on={r[17] for r in rows}
    archived=0
    for fc in db.execute("SELECT * FROM figure_catalog WHERE geometry_status='matched' AND coalesce(atlas_decision,'')!='exclude' AND lat IS NOT NULL ORDER BY figure_id"):
        if fc[0] in on:
            continue
        c=dict(zip([d[0] for d in db.execute("SELECT * FROM figure_catalog LIMIT 0").description],fc))
        url=c["source_url"] or ""
        prefix=next((k for k,v in enumerate(F["url_prefixes"]) if v and url.startswith(v)),None)
        rows.append([round(c["lat"],5),round(c["lon"],5),code("periods",c["period"] or "unknown"),code("countries",c["country"]),c["site"],code("regions",c["region"]),
            code("families",c["motif_family"]),code("motif_classes",c["motif_class"]),code("archives",c["source_archive"]),code("licences",""),code("rights_holders",""),
            code("url_prefixes","") if prefix is None else prefix,url if prefix is None else url[len(F["url_prefixes"][prefix]):],c["date_from_year"],c["date_to_year"],
            code("media_types",c["media_type"]),c["geo_precision_m"],c["figure_id"],0,0])
        thumbs.append(path_thumb(c["svg_figures_d"])[0])
        w,h=c["width_px"],c["height_px"]
        metrics.append([c["aspect_ratio"],c["solidity"],c["compactness"],c["hole_count"],c["component_count"],round(c["area_px2"]/(w*h),5) if w and h else 0,c["dual_trace_qa_status"]])
        archived+=1
    def catalogue_context(sid):
        # A source with no archived figure on the site yet: its site context straight from the catalogue.
        r=db.execute("SELECT fc.lat,fc.lon,fc.period,fc.country,fc.site,fc.region,fc.source_archive,fc.date_from_year,fc.date_to_year,fc.media_type,fc.geo_precision_m,s.source_url FROM figure_catalog fc JOIN sources s USING(source_id) WHERE fc.source_id=? AND fc.lat IS NOT NULL ORDER BY fc.figure_id LIMIT 1",(sid,)).fetchone()
        if not r:
            return None
        lat,lon,period,country,site,region,archive,start,end,media,precision,url=r
        return [lat,lon,code("periods",period or "unknown"),code("countries",country),site,code("regions",region),0,unclassified,code("archives",archive),code("licences",""),code("rights_holders",""),code("url_prefixes",""),url or "",start,end,code("media_types",media),precision,None,0,0]
    unplaced=set()
    # Families assigned from contact sheets (atlas/candidate-motifs.json), flagged like the atlas's own visual classifications.
    motifs=json.loads((atlas/"candidate-motifs.json").read_text(encoding="utf8")) if (atlas/"candidate-motifs.json").exists() else {}
    for eid,sid,start,end,native,rule,a,b,c,d,e,f,scene in eligible_candidates(db):
        require((a,b,c,d)==(1,0,0,1) and rule in ("evenodd","nonzero"),"Unsupported candidate transform")
        context=next((by_id[i] for i in first.get(sid,()) if i in by_id),None) or catalogue_context(sid)
        if not context:
            unplaced.add(eid)
            continue
        thumb,_,extent=path_thumb(native)
        row=list(context)
        row[6],row[7],row[17],row[18],row[19]=0,unclassified,eid,0,0
        if eid in motifs:
            row[6],row[18],row[19]=F["families"].index(motifs[eid]),F["motif_sources"].index("ai_visual_contact_sheet"),2
        row[13]=context[13] if start is None else start
        row[14]=context[14] if end is None else end
        rows.append(row);thumbs.append(thumb);metrics.append(candidate_metrics(thumb,extent))
    # One decimal in the 0..100 thumbnail box is sharper than any drawn size; places share pages so the map loads by area.
    thumbs=[re.sub(r"-?\d+(?:\.\d+)?",lambda m:thumb_number(m.group()),t) if t else t for t in thumbs]
    order=sorted(range(len(rows)),key=lambda i:(math.floor(rows[i][0]*2),math.floor(rows[i][1]*2),rows[i][4] or "",rows[i][17]))
    rows,thumbs,metrics=[rows[i] for i in order],[thumbs[i] for i in order],[metrics[i] for i in order]
    # The form explorer: light outlines for every form, and a shape-similarity position.
    lite=[lite_outline(t) if t else "" for t in thumbs]
    xy=similarity(thumbs)
    M["fields"]=M["fields"][:7]+["similarity_x","similarity_y"]
    metrics=[list(m[:7])+[float(a),float(b)] for m,(a,b) in zip(metrics,xy)]
    F["rows"],M["rows"]=rows,metrics
    dump=lambda v:json.dumps(v,ensure_ascii=False,separators=(",",":"))
    (atlas/"forms-lite.json").write_text(dump(lite),encoding="utf8")
    (atlas/"figures.json").write_text(dump(F),encoding="utf8")
    (atlas/"shape-metrics.json").write_text(dump(M),encoding="utf8")
    pages=math.ceil(len(rows)/PAGE)
    for i in range(pages):
        (atlas/f"thumbs-{i}.json").write_text(dump(thumbs[i*PAGE:(i+1)*PAGE]),encoding="utf8")
    for extra in atlas.glob("thumbs-*.json"):
        if int(extra.stem.split("-")[1])>=pages:
            extra.unlink()
    return {"web_archived_added":archived,"web_candidates":len(rows)-base-archived,"web_candidates_without_coordinates":len(unplaced),"web_figures":len(rows),"thumb_pages":pages}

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
    if np.max(np.abs((n-lo)*scale+offset-t))>.5*10**-THUMB_DIGITS+.002:
        return None
    tx,ty=lo-offset/scale
    return [1/scale,float(tx),float(ty)]


def export_unmapped_candidates(db, atlas, candidates):
    from .workbench import encode
    root = Path(atlas).parent / "public"
    target = root / "scene-data/unmapped"
    target.mkdir(parents=True, exist_ok=True)
    curated = json.loads((root / "reconstruction-data/index.json").read_text(encoding="utf8"))
    reserved = {s["source_id"] for s in curated["sources"]}
    index = []
    expected = set()
    for scene, rows in sorted(candidates.items()):
        source, site, url, sha, width, height = db.execute(
            "SELECT s.source_id,s.site,s.source_url,s.sha256,f.width_px,f.height_px "
            "FROM scenes c JOIN source_frames f USING(frame_id) JOIN sources s USING(source_id) WHERE c.scene_id=?",
            (scene,),
        ).fetchone()
        if source in reserved:
            continue
        require(scene == "candidate:" + sha and re.fullmatch(r"[0-9a-f]{64}", sha), "Invalid candidate frame")
        elements = []
        for eid, sid, _, _, path, rule, *matrix, _scene in rows:
            require(sid == source and _scene == scene, "Candidate source mismatch")
            elements.append({"id":eid,"path":path,"fill_rule":rule,"matrix":matrix,
                             "svg_sha256":hashlib.sha256(path.encode("utf8")).hexdigest()})
        payload = {"id":scene,"source_id":source,"source_url":url,"source_sha256":sha,
                   "frame":[0,0,width,height],"coverage":"partial_or_unknown","elements":elements}
        blob = encode(payload)
        filename = sha + ".json"
        (target / filename).write_bytes(blob)
        expected.add(filename)
        index.append({"id":scene,"kind":"candidate_composition","source_id":source,"source_url":url,
                      "site":site or "Unnamed site","width":width,"height":height,
                      "figure_ids":[e["id"] for e in elements],"geometry_url":"/scene-data/unmapped/"+filename,
                      "geometry_sha256":hashlib.sha256(blob).hexdigest()})
    (target / "index.json").write_bytes(encode(index))
    for file in target.glob("*.json"):
        if re.fullmatch(r"[0-9a-f]{64}\.json", file.name) and file.name not in expected:
            file.unlink()


def export_web(db,atlas):
    atlas=Path(atlas)
    read=lambda f:json.loads((atlas/f).read_text(encoding="utf8"))
    F=read("figures.json")
    thumbs=thumb_pages(atlas,len(F["rows"]))
    excluded=read("excluded-figures.json")
    junk=F["motif_classes"].index("non_motif_artifact")
    frames={}
    misses=[]
    for i,(r,d) in enumerate(zip(F["rows"],thumbs)):
        fid=r[17]
        if r[7]==junk or fid in excluded or not d or fid.startswith(CANDIDATE):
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
    index={r[17]:i for i,r in enumerate(F["rows"])}
    candidates=defaultdict(list)
    unmapped=defaultdict(list)
    for candidate in eligible_candidates(db):
        eid,*_,native,_r,_a,_b,_c,_d,e,f,scene=candidate
        if eid not in index:
            unmapped[scene].append(candidate)
            continue
        _,(scale,tx,ty),_=path_thumb(native)
        candidates[scene].append([index[eid],scale,e+tx,f+ty])
    require(not candidates.keys() & unmapped.keys(), "Partial map membership for a candidate composition")
    export_unmapped_candidates(db,atlas,unmapped)
    for scene,members in sorted(candidates.items()):
        source,site,country,url,w,h=db.execute("SELECT s.source_id,s.site,s.country,s.source_url,f.width_px,f.height_px FROM scenes c JOIN source_frames f USING(frame_id) JOIN sources s USING(source_id) WHERE c.scene_id=?",(scene,)).fetchone()
        rows.append({"id":scene,"kind":"candidate_composition","source_id":source,"site":site or "Unnamed site","country":country,"source_url":url,"width":w,"height":h,"members":members})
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
            report.update(export_candidates(db,ROOT.parent/"website/atlas"))
            report.update(export_web(db,ROOT.parent/"website/atlas"))
        print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
