import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWNERS = ("manual-primary", "manual-nordic", "kimi-fleet", "fidelity-release", "database")

def now():
    return datetime.now(timezone.utc).isoformat()

def shared_root():
    path = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        text=True,
    ).strip()
    return Path(path).resolve().parent / "database"

def registry():
    return shared_root() / ".local" / "coordination.sqlite3"

@contextmanager
def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS claims (
        resource TEXT PRIMARY KEY, source_id TEXT UNIQUE, owner TEXT NOT NULL,
        run_id TEXT NOT NULL, token TEXT NOT NULL UNIQUE, acquired_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS claim_history (
        resource TEXT NOT NULL, source_id TEXT, owner TEXT NOT NULL,
        run_id TEXT NOT NULL, token TEXT NOT NULL, acquired_at TEXT NOT NULL,
        released_at TEXT NOT NULL, outcome TEXT NOT NULL
    )""")
    try:
        with db:
            yield db
    finally:
        db.close()

def acquire(path, owner, run_id, source_id=None, sha256=None):
    if owner not in OWNERS or not run_id.strip():
        raise ValueError("Valid owner and run ID required")
    if source_id is None and sha256 is None:
        if owner != "fidelity-release":
            raise ValueError("Only fidelity-release may acquire the release claim")
        resource = "release"
    else:
        if not source_id or not sha256 or not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise ValueError("Source ID and lowercase SHA-256 required")
        resource = "source:" + sha256
    token = uuid.uuid4().hex
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT * FROM claims WHERE resource=? OR source_id=?", (resource, source_id)).fetchone()
        if existing:
            raise RuntimeError("Already claimed: " + json.dumps({k: existing[k] for k in ("resource", "source_id", "owner", "run_id", "acquired_at")}))
        row = {"resource": resource, "source_id": source_id, "owner": owner, "run_id": run_id, "token": token, "acquired_at": now()}
        db.execute("INSERT INTO claims VALUES (:resource,:source_id,:owner,:run_id,:token,:acquired_at)", row)
    return row

def release(path, token, outcome):
    if not outcome.strip():
        raise ValueError("Outcome required")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM claims WHERE token=?", (token,)).fetchone()
        if row is None:
            raise RuntimeError("No active claim for token")
        db.execute("INSERT INTO claim_history VALUES (?,?,?,?,?,?,?,?)", (*tuple(row), now(), outcome))
        db.execute("DELETE FROM claims WHERE token=?", (token,))
    return {"resource": row["resource"], "released": True, "outcome": outcome}

def active(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("SELECT * FROM claims ORDER BY acquired_at")]

def require_release(path, token):
    if not token:
        raise RuntimeError("Acquire the shared release claim and set PETROGLYF_RELEASE_TOKEN")
    with connect(path) as db:
        row = db.execute("SELECT * FROM claims WHERE resource='release' AND owner='fidelity-release' AND token=?", (token,)).fetchone()
        if row is None:
            raise RuntimeError("Invalid or released publication claim")

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def geometry_checkpoint(root, rows):
    path = root / "data/coordination/live-geometry-verification.json"
    if not path.is_file():
        return {"status": "no_live_geometry_checkpoint"}
    report = read_json(path)
    current = {(r["source_sha256"], r["candidate_id"], r["board_id"], r["recorded_export_sha256"]): r for r in rows}
    accepted = {}
    for r in report["records"]:
        key = (r["source_sha256"], r["figma_candidate"], r["figma_board"], r["recorded_export_sha256"])
        match = current.get(key)
        if not match or r["status"] != "verified_current_candidate_geometry":
            continue
        if r["verification"] == "exact_live_export_sha256":
            valid = r["live_export_sha256"] == key[3]
        elif r["verification"] == "native_path_raster_equivalence":
            c = r["comparison"]
            valid = c["individual_differing_pixels"] == c["composition_differing_pixels"] == 0
        else:
            valid = False
        if not valid:
            continue
        for ident in set(r["eligible_ids"]) & set(match["counted_ids"]):
            accepted[(key[0], ident)] = bool(match.get("submission_id"))
    return {
        "status": "dated_live_geometry_checkpoint",
        "checked_at": report["checked_at"],
        "evidence": path.relative_to(root).as_posix(),
        "verified_pairs": len(accepted),
        "submission_backed_pairs": sum(accepted.values()),
        "equivalent_independent_pairs": len(accepted)-sum(accepted.values()),
        "remaining_geometry_pairs": max(0, 10000-len(accepted)),
        "note": "Historical live SVG hash or native path-mask verification intersected with current reconciled evidence; refresh after edits."
    }


def ingestion_geometry_checkpoint(root, rows):
    candidates=[]
    for path in (root/"data/coordination").glob("ingestion-live-figma-*.json"):
        try:
            report=read_json(path)
            checked=datetime.fromisoformat(report["checked_at"])
            if checked.tzinfo is not None and checked<=datetime.now(timezone.utc) and report.get("file_key")=="dOPvaWA8tmgTXTdrdirHKz" and report.get("page_id")=="3:2":
                required={"source_sha256","source_id","figma_candidate","figma_board","recorded_export_sha256","live_export_sha256","submission_id","eligible_ids","matches_evidence_and_stored_submission"}
                if report["records"] and all(required <= r.keys() for r in report["records"]):
                    candidates.append((checked,path,report))
        except (OSError, KeyError, TypeError, ValueError):
            continue
    if not candidates:
        return {"status":"no_ingestion_geometry_checkpoint"}
    _,path,report=max(candidates,key=lambda item:(item[0],item[1]))
    current={(r["source_sha256"],r["candidate_id"],r["board_id"],r["recorded_export_sha256"]):r for r in rows}
    accepted=set()
    for r in report["records"]:
        key=(r["source_sha256"],r["figma_candidate"],r["figma_board"],r["recorded_export_sha256"])
        match=current.get(key)
        if (match and r["matches_evidence_and_stored_submission"] is True and r["live_export_sha256"]==key[3]
                and match.get("submission_id") and r["submission_id"]==match["submission_id"]
                and r["source_id"]==match["source_id"] and r["eligible_ids"]==len(match["recorded_eligible_ids"])):
            accepted.update((key[0],ident) for ident in set(match["counted_ids"]) & set(match["recorded_eligible_ids"]))
    return {"status":"dated_ingestion_geometry_checkpoint","checked_at":report["checked_at"],
            "evidence":path.relative_to(root).as_posix(),"verified_pairs":len(accepted),
            "note":"Previously observed exact live export hashes reconciled with current eligible submission evidence. Overlaps other geometry checkpoints; never add their totals."}


def audit(root):
    inventory = read_json(root / "data/figma-review/shared-live-inventory.json")
    boards = inventory["boards"]
    board_ids = {b["source_id"]: b for b in boards}
    manifest = read_json(root.parent / "website/public/reconstruction-data/index.json")
    pub = [(s,v) for s in manifest["sources"] for v in s["variants"] if v["public"]]
    frames = {f["id"]: (b,f) for b in boards for f in b["frames"]}
    duplicates = sorted({b["source_id"] for b in boards if sum(x["source_id"] == b["source_id"] for x in boards) > 1})
    published_frames = {v["id"].replace("-", ":") for _,v in pub}
    failures = []
    for source,variant in pub:
        path = root.parent / "website/public/reconstruction-data" / (variant["id"] + ".svg")
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != variant["svg_sha256"]:
            failures.append(variant["id"])
    evidence = {}
    withheld = []
    for file in sorted((root / "docs/milestone-candidates").glob("*.json")):
        for r in read_json(file)["records"]:
            sha = r.get("source_sha256")
            sid = r.get("source_id")
            ids = r.get("eligible_ids", [])
            excluded = set(r.get("excluded_from_count", []))
            submission = r.get("submission_id")
            key = (sha, r.get("figma_candidate"))
            reason = None
            if not sha or not re.fullmatch(r"[a-f0-9]{64}", sha) or not ids or len(ids) != len(set(ids)) or excluded.intersection(ids):
                reason = "invalid eligibility IDs"
            elif r.get("roundtrip_differing_pixels") != 0:
                reason = "round-trip not verified"
            elif r.get("figma_candidate") not in frames or frames[r["figma_candidate"]][0]["source_id"] != sid:
                reason = "candidate missing or mismatched in live inventory"
            elif not submission:
                reason = "no validated submission ID"
            else:
                revision = root / "data/figma-review/submissions" / sha / submission / "revision.json"
                if not revision.is_file():
                    reason = "submission not available locally"
                else:
                    rev = read_json(revision)
                    if rev.get("source_sha256") != sha or rev.get("source_id") != sid or rev.get("candidate_svg_sha256") != r.get("figma_export_sha256") or not set(ids) <= set(rev.get("paths", [])):
                        reason = "submission identity or geometry mismatch"
            if reason:
                withheld.append({"source_id": sid, "candidate": r.get("figma_candidate"), "groups": len(ids), "reason": reason})
            elif key in evidence and set(evidence[key]["eligible_ids"]) != set(ids):
                withheld.append({"source_id": sid, "candidate": r.get("figma_candidate"), "groups": len(ids), "reason": "conflicting eligibility records"})
                evidence[key]["conflict"] = True
            else:
                evidence[key] = r
    grouped = {}
    for (sha,node),r in evidence.items():
        if not r.get("conflict"):
            grouped.setdefault(sha, []).append(r)
    strict = set()
    for sha,records in grouped.items():
        if len(records) != 1:
            withheld.extend({"source_id":r["source_id"],"candidate":r["figma_candidate"],"groups":len(r["eligible_ids"]),"reason":"multiple primary candidates for one source hash"} for r in records)
            continue
        r = records[0]
        strict.update((sha,i) for i in r["eligible_ids"])
    result = {
        "checked_at": now(),
        "figma": {"boards":len(boards),"review_frames":len(frames),"duplicate_source_ids":duplicates,"configured_frames":sum(f["configured"] for _,f in frames.values()),"candidate_frames_not_public":sum(f["id"] not in published_frames and not f["name"].startswith("UNRESOLVED INK") for _,f in frames.values())},
        "git_snapshot": {"source_boards":len(manifest["sources"]),"public_variants":len(pub),"exportable_groups":sum(v["element_count"] for _,v in pub),"invalid_asset_hashes":failures},
        "milestone": {"goal":10000,"submission_backed_eligible_groups":len(strict),"remaining":max(0,10000-len(strict)),"note":"Deduplicated source-hash/element IDs with verified submission records and current board membership. Not an archaeological census; fresh live SVG hash comparison is still required for release.","withheld_records":withheld},
        "claims":[{k:v for k,v in r.items() if k!="token"} for r in active(registry())],
    }
    import project_inventory
    combined = project_inventory.reconcile(result["claims"])
    rows = combined["milestone_evidence"]
    recorded = {(r["source_sha256"], i) for r in rows for i in r["recorded_eligible_ids"]}
    live = {(r["source_sha256"], i) for r in rows for i in r["live_confirmed_ids"]}
    verified = {(r["source_sha256"], i) for r in rows if r.get("submission_id") for i in r["counted_ids"]}
    equivalent = {(r["source_sha256"], i) for r in rows if not r.get("submission_id") for i in r["counted_ids"]}
    strict &= verified
    result["milestone"].update(
        submission_backed_eligible_groups=len(strict),
        remaining=max(0,10000-len(strict)),
        recorded_eligible_pairs=len(recorded),
        live_id_pairs_at_checkpoint=len(live),
        equivalent_verified_pairs_pending_submission=len(equivalent-verified),
        live_id_checkpoint=combined["milestone_live_snapshot"],
        note="Strict count intersects validated submission evidence, stored SVG checksums and the latest live ID checkpoint. Equivalent verified evidence is separate; refresh live SVG hashes before release."
    )
    result["inventory"]={k:v for k,v in combined["summary"].items() if not k.startswith("strict_recorded_") and k!="milestone_remaining"}
    result["source_register"]=combined["sources"]
    result["source_identity_conflicts"]=combined["identity_conflicts"]
    result["milestone_evidence"]=rows
    result["milestone"]["live_geometry_checkpoint"] = geometry_checkpoint(root, rows)
    result["milestone"]["ingestion_geometry_checkpoint"] = ingestion_geometry_checkpoint(root, rows)
    result["figma_inventory"]=combined["figma_snapshot"]
    return result

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("claim")
    p.add_argument("--owner", choices=OWNERS, required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--source-id")
    p.add_argument("--sha256")
    p = sub.add_parser("release")
    p.add_argument("--token", required=True)
    p.add_argument("--outcome", required=True)
    sub.add_parser("status")
    sub.add_parser("audit")
    args = parser.parse_args()
    path = registry()
    if args.command == "claim":
        if args.source_id:
            with sqlite3.connect(shared_root() / "data/catalog.sqlite3") as db:
                row = db.execute("SELECT sha256 FROM sources WHERE source_id=?", (args.source_id,)).fetchone()
            if row and row[0] != args.sha256:
                raise RuntimeError("Source checksum conflicts with catalogue")
        result = acquire(path,args.owner,args.run,args.source_id,args.sha256)
    elif args.command == "release":
        result = release(path,args.token,args.outcome)
    elif args.command == "status":
        result = [{k:v for k,v in r.items() if k!="token"} for r in active(path)]
    else:
        result = audit(shared_root())
        target = shared_root() / ".local/project-status.json"
        temp = target.with_name("project-status-" + uuid.uuid4().hex + ".tmp")
        temp.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
        temp.replace(target)
    print(json.dumps(result,ensure_ascii=True))

if __name__ == "__main__":
    main()
