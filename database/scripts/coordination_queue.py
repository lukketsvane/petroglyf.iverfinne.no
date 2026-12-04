import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA = re.compile(r"[0-9a-f]{64}")
INVENTORY = Path("data/figma-review/shared-live-inventory.json")
PREFLIGHT = Path("research/scene_reconstruction/parallel-preflight-001-handoff.json")
QUEUE = Path("data/coordination/work-queue.json")
REGISTRY = Path(".local/coordination.sqlite3")
LEGACY_REGISTRY = Path("data/coordination/leases.sqlite3")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def shared_root():
    common = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        text=True,
    ).strip()
    return Path(common).resolve().parent / "database"


def valid_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def catalogue(root):
    with sqlite3.connect((root / "data/catalog.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("""
            SELECT s.source_id,s.sha256,s.raw_path,s.source_url,s.site,s.country,
                   s.media_type,s.quarantined,s.licence,f.width_px,f.height_px,a.raw_status
            FROM sources s LEFT JOIN source_frames f USING(source_id)
            LEFT JOIN source_audit a USING(source_id)
        """)]


def read_claims(root):
    path = root / REGISTRY
    if not path.is_file():
        raise RuntimeError("Shared claim registry is missing; run project_coordination.py status first")
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT resource,source_id,owner,run_id,acquired_at FROM claims")]


def read_legacy_claims(root):
    path = root / LEGACY_REGISTRY
    if not path.is_file():
        return []
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT sha256,source_id,owner,mode,acquired_at FROM leases")]


def collect_jobs(root):
    jobs = []
    for p in sorted((root / "data/astra-fleet/jobs").glob("*/job.json")):
        job = read(p)
        result = p.with_name("result.json")
        jobs.append({
            **{k: job.get(k) for k in ("source_id","sha256","raw_path","source_url","site","country","licence","width_px","height_px")},
            "job_path": p.relative_to(root).as_posix(),
            "attempted": p.with_name("attempt.json").is_file(),
            "result_status": read(result).get("status") if result.is_file() else None,
        })
    return jobs


def build(rows, boards, jobs, claims, triage, fresh=True):
    by_id = {r["source_id"]: r for r in rows}
    by_hash = defaultdict(list)
    board_by_hash = defaultdict(list)
    job_by_hash = defaultdict(list)
    claim_by_hash = {}
    bad_ids = set()
    bad_hashes = set()
    issues = []
    board_ids = {b["source_id"] for b in boards}
    for r in rows:
        if valid_sha(r.get("sha256")):
            by_hash[r["sha256"]].append(r)

    def identity(sid, recorded):
        known = by_id.get(sid, {}).get("sha256")
        prefix = sid.removeprefix("source:").removeprefix("hs-")
        if valid_sha(known):
            if recorded and known != recorded:
                return None
            return known
        if valid_sha(recorded):
            if re.fullmatch(r"[a-f0-9]{16,64}", prefix) and not recorded.startswith(prefix):
                return None
            return recorded
        if re.fullmatch(r"[a-f0-9]{16,64}", prefix):
            matches = [h for h in by_hash if h.startswith(prefix)]
            if len(matches) == 1:
                return matches[0]
        return None

    for b in boards:
        sid = b["source_id"]
        h = identity(sid, b.get("sha") or b.get("source_sha256"))
        if not h:
            issues.append({"source_id":sid,"reason":"unresolved or conflicting Figma source identity"})
            bad_ids.add(sid)
            known = by_id.get(sid, {}).get("sha256")
            if valid_sha(known):
                bad_hashes.add(known)
            continue
        board_by_hash[h].append(b)

    for j in jobs:
        sid,h = j["source_id"],j.get("sha256")
        r = by_id.get(sid)
        if not valid_sha(h):
            issues.append({"source_id":sid,"reason":"invalid fleet source hash"})
            bad_ids.add(sid)
            continue
        job_by_hash[h].append(j)
        if not r or r.get("quarantined") or r.get("raw_status") != "matched" or any(r.get(k)!=j.get(k) for k in ("sha256","raw_path","source_url","licence","country","width_px","height_px")):
            issues.append({"source_id":sid,"source_sha256":h,"reason":"fleet job differs from canonical source metadata"})
            bad_ids.add(sid)
            bad_hashes.add(h)
            if r and valid_sha(r.get("sha256")):
                bad_hashes.add(r["sha256"])

    for c in claims:
        resource = c["resource"]
        if resource.startswith("source:") and valid_sha(resource[7:]):
            claim_by_hash[resource[7:]] = c
        elif resource != "release":
            issues.append({"resource":resource,"reason":"unrecognized active claim"})

    priority = {(r["source_id"],r["source_sha256"]):r for r in triage}
    states = []
    for h in sorted(set(by_hash)|set(board_by_hash)|set(job_by_hash)|set(claim_by_hash)):
        alternatives = by_hash[h]
        bs,js = board_by_hash[h],job_by_hash[h]
        claim = claim_by_hash.get(h)
        available = [r for r in alternatives if not r["quarantined"] and r["raw_status"]=="matched" and r["raw_path"] and r["width_px"] and r["height_px"] and r["media_type"] in ("bw_tracing","rubbing_frottage") and r["country"] in ("NO","SE","DK","FI","IS")]
        available.sort(key=lambda r: (priority.get((r["source_id"],h),{}).get("position",999999),r["source_id"]))
        selected = available[0] if available else (alternatives[0] if alternatives else {})
        sid = selected.get("source_id") or (bs[0]["source_id"] if bs else js[0]["source_id"] if js else claim["source_id"])
        if js:
            sid = js[0]["source_id"]
            selected = by_id.get(sid, selected)
        elif bs:
            sid = bs[0]["source_id"]
        observation = priority.get((sid,h),{})
        statuses = {j["result_status"] for j in js}
        if claim:
            stage = "claimed"
        elif h in bad_hashes or any(r["source_id"] in bad_ids for r in alternatives) or len(bs)>1 or len(js)>1:
            stage = "identity_conflict"
        elif js:
            j = js[0]
            if j["attempted"] and not j["result_status"]:
                stage = "attempt_unresolved"
            elif "pending_figma_review" in statuses:
                stage = "existing_board_check" if bs else "fleet_review"
            elif j["attempted"] or j["result_status"]:
                stage = "attempt_recorded"
            else:
                stage = "existing_board" if bs else "fleet_prepared"
        elif bs or sid in board_ids:
            stage = "existing_board"
        elif not available:
            continue
        elif observation.get("triage") == "priority_linework_review":
            stage = "manual_priority"
        elif observation.get("triage") == "cross_observation_comparison_first":
            stage = "cross_observation_review"
        elif observation.get("triage") == "photographic_reference_manual_review":
            stage = "reference_only"
        else:
            stage = "visual_triage"
        states.append({
            "source_id":sid,"source_sha256":h,"aliases":sorted({r["source_id"] for r in alternatives}),
            "site":selected.get("site"),"country":selected.get("country"),"stage":stage,
            "triage":observation.get("triage"),"priority_position":observation.get("position"),
            "boards":[b["board_id"] for b in bs],
            "fleet_jobs":[{k:j.get(k) for k in ("source_id","job_path","attempted","result_status")} for j in js],
            "claim":claim,
        })
    states.sort(key=lambda r:(r["priority_position"] or 999999,r["source_id"],r["source_sha256"]))
    offered = {}
    for stage in ("fleet_review","existing_board_check","manual_priority","cross_observation_review","visual_triage","fleet_prepared"):
        offered[stage] = [r["source_sha256"] for r in states if r["stage"]==stage] if fresh else []
    assert len({r["source_sha256"] for r in states}) == len(states)
    assert not set(claim_by_hash).intersection(h for group in offered.values() for h in group)
    return {"states":states,"counts":dict(sorted(Counter(r["stage"] for r in states).items())),"next_by_stage":offered,"identity_issues":issues}


def inventory_age(inventory, now):
    try:
        checked = datetime.fromisoformat(inventory["checked_at"])
        if checked.tzinfo is None:
            return None
        return (now-checked).total_seconds()
    except (KeyError, TypeError, ValueError):
        return None


def refresh(root):
    inventory_file = root / INVENTORY
    inventory = read(inventory_file)
    if inventory.get("page") != "3:2":
        raise RuntimeError("Expected Figma tracing review page 3:2")
    age = inventory_age(inventory,datetime.now(timezone.utc))
    fresh = age is not None and 0 <= age <= 600
    preflight = read(root / PREFLIGHT)
    legacy = read_legacy_claims(root)
    claims = read_claims(root)
    data = build(catalogue(root),inventory["boards"],collect_jobs(root),claims,preflight["records"],fresh and not legacy)
    status = {
        "schema_version":1,
        "checked_at":datetime.now(timezone.utc).isoformat(),
        "figma_inventory":INVENTORY.as_posix(),
        "figma_inventory_sha256":hashlib.sha256(inventory_file.read_bytes()).hexdigest(),
        "inventory_age_seconds":round(age,1) if age is not None else None,
        "fresh":fresh,
        "dispatch_ready":fresh and not legacy,
        "legacy_claim_conflicts":legacy,
        "claim_registry":REGISTRY.as_posix(),
        "canonical_audit":".local/project-status.json",
        "stored_export_and_live_id_evidence":"data/coordination/register.json",
        "milestone_evidence":"docs/milestone-candidates/",
        "fleet_usage_ledger":"data/astra-fleet/kimi-reservations.json",
        "scope":"Derived queue only. Not a claim, approval, or authorization for inference; acquire the shared registry claim before acting.",
        **data,
    }
    output = root / QUEUE
    temp = output.with_name("queue-"+uuid.uuid4().hex+".tmp")
    temp.write_text(json.dumps(status,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    temp.replace(output)
    return status


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--limit",type=int,default=5,choices=range(1,21))
    args=p.parse_args()
    root=shared_root()
    data=refresh(root)
    by_hash={r["source_sha256"]:r for r in data["states"]}
    output={"queue":str(root/QUEUE),"fresh":data["fresh"],"dispatch_ready":data["dispatch_ready"],"legacy_claim_conflicts":data["legacy_claim_conflicts"],"counts":data["counts"],"identity_issues":data["identity_issues"],"next":{k:[{x:by_hash[h][x] for x in ("source_id","source_sha256","site","boards")} for h in v[:args.limit]] for k,v in data["next_by_stage"].items()}}
    print(json.dumps(output,ensure_ascii=True))
    if data["legacy_claim_conflicts"]:
        raise SystemExit("A competing registry has active leases; resolve ownership before claiming new work")
    if not data["fresh"]:
        raise SystemExit("Figma inventory older than ten minutes; refresh live inventory before claiming new work")


if __name__=="__main__":
    main()
