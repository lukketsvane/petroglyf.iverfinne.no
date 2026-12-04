import collections
import concurrent.futures
import csv
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import warnings

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/astra-fleet"
ARCHIVE = (ROOT / "helleristninger").resolve()
COUNTRIES = ("NO", "SE", "DK", "FI", "IS")
PILOT_TERMS = {"CC BY 4.0", "CC BY-SA 4.0", "CC0 1.0", "Public domain", "Public Domain Mark 1.0"}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def stamp():
    return datetime.now(timezone.utc).isoformat()

def snapshot():
    claims = read(OUT / "figma-claims.json")
    ids = {r["source_id"] for r in claims}
    jobs = {}
    for p in (OUT/"jobs").glob("*/job.json"):
        try:
            j=read(p)
        except FileNotFoundError:
            continue
        jobs[j["source_id"]] = (j["sha256"], len(j["components"]), (p.parent/"attempt.json").is_file())
    for p in (ROOT/"docs/milestone-candidates").glob("*.json"):
        ids.update(r["source_id"] for r in read(p)["records"])
    public=ROOT.parent/"website/public/reconstruction-data/index.json"
    if public.is_file():
        ids.update(r["source_id"] for r in read(public)["sources"])
    for p in (ROOT/"data/nordic-scene-candidates").glob("*/*/scene.json"):
        try:
            j=read(p)
        except FileNotFoundError:
            continue
        if j.get("source_id"): ids.add(j["source_id"])
    scale = OUT / "scale-queue.json"
    queued = {}
    if scale.is_file():
        for r in read(scale)["sources"]:
            queued[r["source_id"]] = r["sha256"]
    return ids,jobs,queued

def verify(row):
    try:
        path=(ARCHIVE/row["raw_path"]).resolve()
        if not path.is_relative_to(ARCHIVE):
            return {"state":"unsafe_path"}
        if not path.is_file():
            return {"state":"missing_registered_file"}
        if not re.fullmatch("[0-9a-f]{64}",row["sha256"] or ""):
            return {"state":"missing_source_digest"}
        before=path.stat()
        with path.open("rb") as f:
            digest=hashlib.file_digest(f,"sha256").hexdigest()
        if digest != row["sha256"]:
            return {"state":"digest_mismatch"}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            try:
                with Image.open(path) as im:
                    w,h=im.size
            except Image.DecompressionBombError:
                return {"state":"digest_verified_large_decoder_review","bytes":before.st_size}
        after=path.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            return {"state":"changed_during_audit"}
        facts={"bytes":after.st_size,"file_mtime_ns":after.st_mtime_ns,"native_width":w,"native_height":h}
        if (w,h)!=(row["width_px"],row["height_px"]):
            return facts | {"state":"digest_verified_dimension_review"}
        if row["licence"] not in PILOT_TERMS:
            return facts | {"state":"digest_verified_source_terms_review"}
        if min(w,h)<400:
            return facts | {"state":"digest_verified_small_source_review"}
        if w*h>20000000:
            return facts | {"state":"digest_verified_large_panel_review"}
        return facts | {"state":"digest_verified_component_preflight"}
    except (OSError,ValueError,KeyError) as e:
        return {"state":"read_error","error_type":type(e).__name__}

def main():
    started=stamp()
    claimed,jobs,queued=snapshot()
    priority={}
    with (ROOT/"data/scene-review-queue.csv").open(encoding="utf-8-sig",newline="") as f:
        for i,r in enumerate(csv.DictReader(f)):
            priority.setdefault(r["source_id"],i)
    db=(ROOT/"data/catalog.sqlite3").resolve()
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as c:
        c.row_factory=sqlite3.Row
        rows=[dict(r) for r in c.execute("""select s.source_id,s.sha256,s.raw_path,s.source_archive,s.country,s.site,s.source_url,s.rights_holder,s.licence,s.licence_url,f.width_px,f.height_px from sources s left join source_frames f using(source_id) where s.quarantined=0 and s.media_type='bw_tracing' and s.raw_path is not null and s.country in ('NO','SE','DK','FI','IS')""")]
    assert len({r["source_id"] for r in rows})==len(rows)
    rows.sort(key=lambda r:(r["country"] not in ("NO","SE"),priority.get(r["source_id"],999999),r["source_id"]))
    print("START "+json.dumps({"records":len(rows),"existing_queue":len(queued),"existing_jobs":len(jobs),"claimed_sources":len(claimed),"paid_calls":0}),flush=True)
    states=collections.Counter()
    records=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for i,(r,result) in enumerate(zip(rows,pool.map(verify,rows)),1):
            src=r["source_id"]
            r.update(result)
            r["claimed"]=src in claimed
            r["previous_scale_queue"]=queued.get(src)==r["sha256"]
            r["prepared_job"]=src in jobs and jobs[src][0]==r["sha256"]
            if r["prepared_job"]:
                r["prepared_regions"]=jobs[src][1]
                r["attempted"]=jobs[src][2]
            states[r["state"]]+=1
            records.append(r)
            if i%500==0:
                print("AUDIT "+json.dumps({"checked":i,"states":dict(states)}),flush=True)
    current_claims,current_jobs,current_queued=snapshot()
    seen=set()
    new=[]
    for r in records:
        src=r["source_id"]
        r["claimed"]=src in current_claims
        r["previous_scale_queue"]=current_queued.get(src)==r["sha256"]
        r["prepared_job"]=src in current_jobs and current_jobs[src][0]==r["sha256"]
        if r["prepared_job"]:
            r["prepared_regions"]=current_jobs[src][1]
            r["attempted"]=current_jobs[src][2]
        if (r["state"]=="digest_verified_component_preflight" and not r["claimed"] and not r["prepared_job"] and not r["previous_scale_queue"] and r["sha256"] not in seen):
            new.append(r["source_id"])
            seen.add(r["sha256"])
    assert sum(states.values())==len(records)
    assert len(new)==len(set(new))
    summary={"source_records":len(records),"source_hashes_verified":sum(n for state,n in states.items() if state.startswith("digest_verified_")),"states":dict(states),"prior_scale_queue":len(current_queued),"prepared_jobs":len(current_jobs),"new_nonoverlapping_preflight_sources":len(new),"prepared_regions":sum(j[1] for j in current_jobs.values()),"source_terms_are_not_contribution_licences":True,"model_calls":0,"new_motifs_verified":0}
    report={"started_at":started,"finished_at":stamp(),"summary":summary,"new_priority_source_ids":new,"sources":records}
    name=OUT/("scale-inventory-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".json")
    with name.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,separators=(",",":"))
    loaded=read(name)
    assert loaded["summary"]==summary and len(loaded["sources"])==len(rows)
    assert len(loaded["new_priority_source_ids"])==len(new)
    print("COMPLETE "+json.dumps({"path":str(name),"size_bytes":name.stat().st_size,**summary},ensure_ascii=True),flush=True)

if __name__=="__main__":
    main()
