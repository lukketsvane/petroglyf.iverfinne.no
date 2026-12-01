import json
import sqlite3
from pathlib import Path
import astra_fleet as a

ROOT=Path(__file__).resolve().parents[1]
SHA="1dc01c12fee4c7ff328689a01c17d31c6e61aa7be7b3f9768c483d493efe3623"
SOURCE="wikimedia_112452597"
PILOT=ROOT/"data/astra-fleet/jobs"/SHA
OUT=ROOT/"data/nordic-scene-candidates/EVENHUS-GROUP-2"/SHA
GROUPS=[("1-contact-complex",[1]),("2-partial-animal",[17,56,66]),("3-animal",[2,4,50]),("4-animal",[54,158])]
LABELS={3,5,7,10,38,106}
DIRECTION={129,157,199,217,232,247,248,265}
SCALE={304,305,306,307,308,310,311,312}
WITHHELD={6,8,64,80,81,88,123,127,135,257,273}

def main():
    job=a.load(PILOT/"job.json")
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE,)).fetchone()
    assert row is not None and not row["quarantined"]
    assert all(job[k]==row[k] for k in ("source_id","sha256","raw_path","source_url","site","country","licence","width_px","height_px"))
    a.source_path(job)
    ids={x["component_id"] for x in job["components"]}
    selected=[i for _,g in GROUPS for i in g]
    omitted=LABELS|DIRECTION|SCALE|WITHHELD
    assert len(selected)==len(set(selected)) and not set(selected)&omitted and set(selected)|omitted==ids
    proposal=a.parse_proposal(json.dumps({"groups":[{"components":g,"kind":"animal","uncertain":True} for _,g in GROUPS]}),ids)
    if OUT.exists():raise RuntimeError("Candidate already exists; preserve existing work")
    OUT.mkdir(parents=True)
    a.materialize(OUT,job,proposal)
    m=a.load(OUT/"scene.json")
    for e,(label,_) in zip(m["elements"],GROUPS):
        e.update(source_label=label,review_status="source_checked_candidate")
    m.update(review_status="candidate_not_approved",scope="Four source-numbered animal observations, preserving their native positions and incomplete contours. Number 1 includes unresolved top-right contact complex; number 2 is partial. Number 5 and its contact with editorial hatching are withheld. Printed numbers, compass and scale excluded. No inferred missing outlines or cross-source identities.",excluded_components=sorted(LABELS|DIRECTION|SCALE),withheld_components=sorted(WITHHELD),count_toward_milestone=0,model="moonshotai.kimi-k2.5; source-based manual correction")
    a.save(OUT/"scene.json",m)
    print(json.dumps({"source_id":SOURCE,"groups":len(m["elements"]),"retained":len(selected),"excluded":len(LABELS|DIRECTION|SCALE),"withheld":len(WITHHELD),"min_iou":min(e["mask_iou"] for e in m["elements"]),"sha256":m["composition_sha256"]}))
if __name__=="__main__":
    main()
