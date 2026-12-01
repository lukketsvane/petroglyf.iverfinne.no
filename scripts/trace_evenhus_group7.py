import json
import hashlib
import sqlite3
from pathlib import Path
import astra_fleet as a

ROOT=Path(__file__).resolve().parents[1]
SHA="47622b24f2270b4e90b23104570575cf7244fa78e3b9434213a9c5b3d47f6d57"
SOURCE="wikimedia_112452596"
PILOT=ROOT/"data/astra-fleet/jobs"/SHA
OUT=ROOT/"data/nordic-scene-candidates/EVENHUS-GROUP-7"/SHA
GROUPS=[("a-1",[5]),("a-2",[12]),("a-3",[11]),("b-1",[14,16,17,18,19,20,21,22]),("b-2",[23,24]),("b-3",list(range(28,38)))]
EXCLUDED={1,2,3,4,6,7,8,9,10,13,15,25,26,27,38,39,40,41}

def main():
    job=a.load(PILOT/"job.json")
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE,)).fetchone()
    assert row is not None and not row["quarantined"]
    assert all(job[k]==row[k] for k in ("source_id","sha256","raw_path","source_url","site","country","licence","width_px","height_px"))
    assert job["sha256"]==SHA and job["country"]=="NO" and job["licence"]=="Public domain"
    a.source_path(job)
    ids={x["component_id"] for x in job["components"]}
    selected=[i for _,g in GROUPS for i in g]
    assert len(selected)==len(set(selected)) and not set(selected)&EXCLUDED and set(selected)|EXCLUDED==ids
    proposal=a.parse_proposal(json.dumps({"groups":[{"components":g,"kind":"other_motif","uncertain":True} for _,g in GROUPS]}),ids)
    OUT.mkdir(parents=True,exist_ok=True)
    a.materialize(OUT,job,proposal)
    m=a.load(OUT/"scene.json")
    for e,(label,_) in zip(m["elements"],GROUPS):
        e.update(source_label=label,review_status="source_checked_candidate")
    m.update(review_status="candidate_not_approved",scope="Six numbered source groups, preserving separate a/b plate areas; no inferred physical relationship. Excluded printed numbers, scale and direction marks. Cross-source motif deduplication remains unresolved.",excluded_components=sorted(EXCLUDED),count_toward_milestone=0,model="moonshotai.kimi-k2.5; source-based manual correction")
    a.save(OUT/"scene.json",m)
    print(json.dumps({"source_id":SOURCE,"groups":len(m["elements"]),"retained":len(selected),"excluded":len(EXCLUDED),"min_iou":min(e["mask_iou"] for e in m["elements"]),"sha256":m["composition_sha256"]}))
if __name__=="__main__":
    main()
