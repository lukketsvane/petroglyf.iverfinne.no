import argparse
from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FRAME_FILE = re.compile(r"(?:candidate-)?[0-9a-f]{64}\.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf8")


def bounds(path):
    require(re.fullmatch(r"[MLZ0-9.,+\-\s]+", path), "Unsupported native SVG path")
    values = np.fromstring(re.sub(r"[MLZ,]", " ", path), sep=" ")
    require(len(values) >= 6 and len(values) % 2 == 0 and np.isfinite(values).all(), "Invalid native SVG path")
    coords = values.reshape(-1, 2)
    lo, hi = coords.min(axis=0), coords.max(axis=0)
    return [float(lo[0]), float(lo[1]), float(hi[0]-lo[0]), float(hi[1]-lo[1])]


def queue_rows(db, source_ids=None):
    sql = """
    SELECT sf.frame_id,s.source_id,s.site,s.country,s.source_url,sf.dimensions_status,
        sa.raw_status,count(f.figure_id) AS archived_regions,
        sum(CASE WHEN ad.decision='exclude' OR f.motif_class='non_motif_artifact' THEN 1 ELSE 0 END) AS excluded_regions,
        sum(CASE WHEN ad.decision='review' THEN 1 ELSE 0 END) AS flagged_regions,
        sum(CASE WHEN f.dual_trace_qa_status='disagreement_major' THEN 1 ELSE 0 END) AS major_disagreements,
        sum(CASE WHEN f.dual_trace_qa_status='verified_pass' THEN 1 ELSE 0 END) AS trace_agreements,
        sum(CASE WHEN f.dual_trace_qa_status='not_dual_traced' THEN 1 ELSE 0 END) AS not_dual_traced
    FROM source_frames sf JOIN sources s USING(source_id) JOIN source_audit sa USING(source_id)
    LEFT JOIN elements e ON e.frame_id=sf.frame_id AND e.kind='archive_trace'
    LEFT JOIN figures f USING(figure_id)
    LEFT JOIN atlas_decisions ad USING(figure_id)
    """
    params = ()
    if source_ids is not None:
        params = tuple(sorted(set(source_ids)))
        if not params:
            return []
        sql += " WHERE sf.source_id IN (" + ",".join("?" for _ in params) + ")"
    sql += " GROUP BY sf.frame_id ORDER BY sf.frame_id"
    cols = ["frame_id","source_id","site","country","source_url","dimensions_status","raw_status","archived_regions","excluded_regions","flagged_regions","major_disagreements","trace_agreements","not_dual_traced"]
    rows = []
    for r in db.execute(sql, params):
        row = dict(zip(cols, r))
        row["legacy_crop_cap"] = row["archived_regions"] >= 24
        flagged = row["legacy_crop_cap"] or row["dimensions_status"] != "reported_dimensions" or row["excluded_regions"] or row["flagged_regions"] or row["major_disagreements"]
        row["next_action"] = "recover_source" if row["raw_status"] != "matched" else "review_flagged" if flagged else "review_available"
        rows.append(row)
    order = {"review_flagged":0, "review_available":1, "recover_source":2}
    return sorted(rows, key=lambda r:(order[r["next_action"]],-int(r["legacy_crop_cap"]),-r["major_disagreements"],-r["archived_regions"],r["frame_id"]))


def export_workbench(db, atlas, index):
    atlas = Path(atlas)
    root = atlas.parent
    target = root.parent / "website/public/scene-data"
    target.mkdir(parents=True, exist_ok=True)
    figures = load(atlas/"figures.json")["rows"]
    review = load(atlas/"review-figures.json")
    queue = queue_rows(db)
    frame_records = {r["frame_id"]:r for r in queue}
    expected = set()
    total = 0
    sql = """SELECT f.figure_id,f.svg_figures_d,f.view_box,f.fill_rule,f.crop_x,f.crop_y,
    f.svg_sha256,f.geometry_status,f.atlas_decision,f.atlas_reason,f.dual_trace_qa_status,
    f.trace_iou,f.motif_class,f.date_from_year,f.date_to_year,f.geo_level,
    f.geo_precision_m,f.source_id,f.rights_holder,f.licence,e.frame_id
    FROM figure_catalog f JOIN elements e USING(figure_id) WHERE f.figure_id=?"""
    from .scenes import path_thumb
    for scene in index["scenes"]:
        candidate = scene.get("kind") == "candidate_composition"
        frame = "frame:"+scene["id"].split(":",1)[1]
        info = frame_records[frame]
        filename = ("candidate-" if candidate else "")+frame.removeprefix("frame:")+".json"
        require(FRAME_FILE.fullmatch(filename), "Unsafe scene filename")
        elements = []
        extents = []
        for i, *_ in scene["members"]:
            r = figures[i]
            if candidate:
                path, rule, *matrix = db.execute("SELECT geometry_d,fill_rule,a,b,c,d,e,f FROM element_geometry WHERE element_id=? AND frame_id=?",(r[17],frame)).fetchone()
                box = path_thumb(path)[2]
                extents.append([box[0]+matrix[4],box[1]+matrix[5],box[0]+box[2]+matrix[4],box[1]+box[3]+matrix[5]])
                elements.append({"id":r[17],"index":i,"family":r[6],"motif_class":"unclassified_motif","path":path,"view_box":None,"bounds":box,
                    "fill_rule":rule,"matrix":matrix,"svg_sha256":hashlib.sha256(path.encode("utf8")).hexdigest(),"qa_status":"not_dual_traced",
                    "trace_iou":None,"review_status":"candidate","review_reason":None,"date_from":r[13],"date_to":r[14],"geo_level":"site_context","geo_precision_m":r[16]})
                continue
            record = db.execute(sql,(r[17],))
            columns = [c[0] for c in record.description]
            raw = record.fetchone()
            require(raw is not None, "Missing canonical element")
            a = dict(zip(columns,raw))
            require(a["frame_id"]==frame and a["source_id"]==scene["source_id"] and a["geometry_status"]=="matched", "Source membership mismatch")
            require(a["atlas_decision"]!="exclude" and a["motif_class"]!="non_motif_artifact", "Excluded figure in scene")
            path = a["svg_figures_d"]
            box = bounds(path)
            x,y = a["crop_x"],a["crop_y"]
            extents.append([box[0]+x,box[1]+y,box[0]+x+box[2],box[1]+y+box[3]])
            elements.append({
                "id":a["figure_id"],"index":i,"family":0 if a["figure_id"] in review else r[6],
                "motif_class":a["motif_class"],"path":path,"view_box":a["view_box"],"bounds":box,
                "fill_rule":a["fill_rule"],"matrix":[1,0,0,1,x,y],"svg_sha256":a["svg_sha256"],
                "qa_status":a["dual_trace_qa_status"],"trace_iou":a["trace_iou"],
                "review_status":a["atlas_decision"],"review_reason":a["atlas_reason"],
                "date_from":a["date_from_year"],"date_to":a["date_to_year"],
                "geo_level":a["geo_level"],"geo_precision_m":a["geo_precision_m"],
            })
        left,top,right,bottom = min(b[0] for b in extents),min(b[1] for b in extents),max(b[2] for b in extents),max(b[3] for b in extents)
        payload = {
            "schema_version":1,"id":scene["id"],"source_id":scene["source_id"],"source_url":scene["source_url"],
            "source_sha256":frame.removeprefix("frame:"),**({} if candidate else {"rights_holder":a["rights_holder"],"licence":a["licence"]}),
            "frame":[0,0,scene["width"],scene["height"]],"dimensions_status":info["dimensions_status"],
            "coverage":"partial_or_unknown","bounds":[left,top,right-left,bottom-top],
            "elements":elements,
        }
        blob = encode(payload)
        (target/filename).write_bytes(blob)
        expected.add(filename)
        scene.update({
            "geometry_url":"/scene-data/"+filename,
            "geometry_sha256":hashlib.sha256(blob).hexdigest(),
            "figure_ids":[e["id"] for e in elements],
            "dimensions_status":info["dimensions_status"],"archived_regions":info["archived_regions"],
            "raw_status":info["raw_status"],"legacy_crop_cap":info["legacy_crop_cap"],
            "qa_counts":dict(Counter(e["qa_status"] for e in elements)),
            "review_count":sum(e["review_status"]=="review" for e in elements),
            "families":sorted({e["family"] for e in elements}),
        })
        total += len(elements)
    for file in target.glob("*.json"):
        if FRAME_FILE.fullmatch(file.name) and file.name not in expected:
            file.unlink()
    data = root/"data"
    data.mkdir(exist_ok=True)
    queue_path = data/"scene-review-queue.csv"
    with queue_path.open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(queue[0]))
        writer.writeheader()
        writer.writerows(queue)
    index["native_geometry_version"]=1
    (atlas/"scenes.json").write_bytes(encode(index))
    result = {
        "native_payloads":len(expected),"native_elements":total,
        "native_bytes":sum((target/n).stat().st_size for n in expected),
        "review_queue_frames":len(queue),"review_actions":dict(Counter(r["next_action"] for r in queue)),
        "queue_sha256":hashlib.sha256(queue_path.read_bytes()).hexdigest(),
    }
    (data/"scene-workbench-audit.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    return result


def check_public(atlas):
    atlas=Path(atlas)
    index=load(atlas/"scenes.json")
    figures=load(atlas/"figures.json")["rows"]
    target=atlas.parent/"public/scene-data"
    expected=set()
    ids=set()
    for s in index["scenes"]:
        name=s["geometry_url"].removeprefix("/scene-data/")
        require(FRAME_FILE.fullmatch(name) and s["id"]==("candidate:"+name[10:-5] if name.startswith("candidate-") else "frame:"+name[:-5]), "Invalid geometry URL")
        require(name not in expected, "Duplicate frame")
        expected.add(name)
        blob=(target/name).read_bytes()
        require(hashlib.sha256(blob).hexdigest()==s["geometry_sha256"], "Scene payload checksum mismatch")
        p=json.loads(blob)
        require(p["id"]==s["id"] and p["source_id"]==s["source_id"] and p["frame"]==[0,0,s["width"],s["height"]], "Frame mismatch")
        require(p["coverage"]=="partial_or_unknown", "Unsubstantiated coverage")
        require([e["id"] for e in p["elements"]]==s["figure_ids"]==[figures[m[0]][17] for m in s["members"]], "Element membership mismatch")
        for e,m in zip(p["elements"],s["members"]):
            require(e["id"] not in ids and e["index"]==m[0] and e["path"] and e["matrix"][:4]==[1,0,0,1], "Invalid native element")
            require(e["fill_rule"] in ("evenodd","nonzero") and e["review_status"]!="exclude", "Excluded or invalid geometry")
            require(all(math.isfinite(v) for v in e["matrix"]+e["bounds"]), "Invalid geometry coordinates")
            ids.add(e["id"])
    require(expected=={f.name for f in target.glob("*.json") if FRAME_FILE.fullmatch(f.name)}, "Unexpected or missing scene payloads")
    return {"native_payloads":len(expected),"native_elements":len(ids)}


def check_native(db,atlas):
    index=load(atlas/"scenes.json")
    target=atlas.parent/"public/scene-data"
    count=0
    for s in index["scenes"]:
        p=load(target/s["geometry_url"].split("/")[-1])
        for e in p["elements"]:
            if s.get("kind")=="candidate_composition":
                row=db.execute("SELECT geometry_d,fill_rule,a,b,c,d,e,f FROM element_geometry WHERE element_id=?",(e["id"],)).fetchone()
                require(row and [row[0],row[1],list(row[2:])]==[e["path"],e["fill_rule"],e["matrix"]],"Native candidate geometry mismatch: "+e["id"])
                count+=1
                continue
            row=db.execute("SELECT svg_figures_d,view_box,crop_x,crop_y,svg_sha256,fill_rule FROM figure_catalog WHERE figure_id=?",(e["id"],)).fetchone()
            require(row and row[0]==e["path"] and row[1]==e["view_box"] and e["matrix"]==[1,0,0,1,row[2],row[3]] and e["svg_sha256"]==row[4] and e["fill_rule"]==row[5],"Native archive geometry mismatch: "+e["id"])
            count+=1
    return count


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["build","check"],default="check",nargs="?")
    args=parser.parse_args()
    atlas=ROOT.parent/"website/atlas"
    with closing(sqlite3.connect((ROOT/"data/catalog.sqlite3").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if args.action=="build":
            print(json.dumps(export_workbench(db,atlas,load(atlas/"scenes.json")),indent=2))
        result=check_public(atlas)
        result["exact_archive_paths"]=check_native(db,atlas)
        print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
