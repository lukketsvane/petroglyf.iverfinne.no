from contextlib import closing
import hashlib
import json
import re
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = Path(subprocess.check_output(
    ["git", "-C", str(HERE), "rev-parse", "--path-format=absolute", "--git-common-dir"],
    text=True, encoding="utf8").strip()).parent / "database"
OUT = ROOT / "data/coordination"
FLEET = ROOT / "data/astra-fleet"
CATALOGUE = ROOT / "data/catalog.sqlite3"
FILE_KEY = "dOPvaWA8tmgTXTdrdirHKz"
PAGE = "3:2"
HEX = re.compile(r"^[0-9a-f]{64}$")
GOAL = 10000

def now():
    return datetime.now(timezone.utc).isoformat()

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def latest(pattern):
    current=datetime.now(timezone.utc)
    observations=[]
    for p in OUT.glob(pattern):
        try:
            checked=datetime.fromisoformat(read(p)["checked_at"])
            if checked.tzinfo is not None and checked<=current:
                observations.append((checked,p))
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return max(observations,default=(None,None))[1]

def valid_sha(s):
    return isinstance(s, str) and bool(HEX.fullmatch(s))

def catalogue():
    with closing(sqlite3.connect(CATALOGUE.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        return {sid:sha for sid,sha in db.execute("select source_id,sha256 from sources where quarantined=0") if valid_sha(sha)}

def board_sha(board, known):
    sid = board["source_id"]
    hashes = set(board.get("source_hashes", []))
    if sid in known:
        return known[sid] if known[sid] in hashes else None
    prefix = sid.removeprefix("hs-").removeprefix("source:")
    matching = [h for h in hashes if valid_sha(h) and h.startswith(prefix)]
    if len(matching) == 1:
        return matching[0]
    if len(hashes) == 1:
        sha = next(iter(hashes))
        return sha if valid_sha(sha) else None
    return None

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], encoding="utf8")

def milestone_records():
    refs = ["main"]
    records = {}
    for ref in refs:
        for path in git("ls-tree","-r","--name-only",ref,"docs/milestone-candidates").splitlines():
            for r in json.loads(git("show",ref+":"+path).removeprefix(chr(65279)))["records"]:
                key = (r["source_sha256"],r["figma_candidate"],r["figma_export_sha256"],
                       tuple(sorted(r["eligible_ids"])))
                if key not in records:
                    records[key] = dict(r, record_paths=[], branches=[])
                records[key]["record_paths"].append(path)
                records[key]["branches"].append(ref)
    return list(records.values())

def evidence_file(record):
    manifest = ROOT / record.get("local_manifest","")
    paths = []
    submission = record.get("submission_id")
    if submission:
        folder = ROOT / "data/figma-review/submissions" / record["source_sha256"] / submission
        revision = folder / "revision.json"
        if not revision.is_file():
            return None
        r = read(revision)
        if r.get("source_sha256") != record["source_sha256"] or r.get("candidate_svg_sha256") != record["figma_export_sha256"]:
            return None
        paths = [folder/"candidate.svg"]
    elif manifest.is_file():
        paths = sorted(manifest.parent.glob("*.svg"))
    for p in paths:
        if p.is_file() and digest(p)==record["figma_export_sha256"]:
            return p.relative_to(ROOT).as_posix()
    return None

def reconcile_milestones(records, checks):
    live={(r["source_sha256"],r["candidate_id"],r["board_id"]):r for r in checks}
    eligible = set()
    rows = []
    revisions = {}
    for r in records:
        revisions.setdefault(r["source_sha256"],set()).add((r["figma_candidate"],r["figma_export_sha256"],tuple(sorted(r["eligible_ids"]))))
    for r in records:
        sha = r["source_sha256"]
        ids = set(r["eligible_ids"])
        check=live.get((sha,r["figma_candidate"],r["figma_board"]),{})
        source_ok=bool(check.get("source_confirmed") and check.get("inside_board"))
        confirmed=ids.intersection(check.get("confirmed_ids",[])) if source_ok else set()
        proof=evidence_file(r)
        roundtrip=r.get("roundtrip_differing_pixels")==0
        ids_valid=bool(ids) and len(ids)==len(r["eligible_ids"]) and not ids.intersection(r.get("excluded_from_count",[]))
        accepted=confirmed if proof and roundtrip and ids_valid and len(revisions[sha])==1 else set()
        eligible.update((sha,i) for i in accepted)
        rows.append({
            "source_sha256":sha,"source_id":r["source_id"],
            "candidate_id":r["figma_candidate"],"board_id":r["figma_board"],
            "record_paths":sorted(set(r["record_paths"])),"branches":sorted(set(r["branches"])),
            "recorded_export_sha256":r["figma_export_sha256"],"evidence_file":proof,"submission_id":r.get("submission_id"),
            "recorded_eligible_ids":sorted(ids),"live_confirmed_ids":sorted(confirmed),
            "counted_ids":sorted(accepted),"roundtrip_recorded_zero_differences":roundtrip,
            "status":"stored_export_verified_and_live_ids_present" if accepted==ids and ids else "needs_reconciliation",
            "integration_blocker":r.get("integration_blocker"),
        })
    return eligible,rows

def reconcile(active_claims):
    known=catalogue()
    path=ROOT/"data/figma-review/shared-live-inventory.json"
    inventory=read(path)
    boards=[]
    for b in inventory["boards"]:
        sha=b.get("sha")
        hashes=[sha] if valid_sha(sha) else ([known[b["source_id"]]] if b["source_id"] in known else [])
        frames=[]
        for f in b["frames"]:
            if not re.search(r"\bCANDIDATE\b",f["name"],re.I):continue
            frames.append({"id":f["id"],"name":f["name"],"w":f["w"],"h":f["h"],"vectors":f["paths"],"configured":f["configured"]})
        boards.append({"source_id":b["source_id"],"board_id":b["board_id"],"source_hashes":hashes,"candidates":frames})
    records={}
    conflicts=[]
    def source(sid,sha):
        if not valid_sha(sha):
            return None
        entry=records.setdefault(sha,{"source_sha256":sha,"source_ids":[],"boards":[],"candidate_frames":[],"staging":[],"fleet":None,"submissions":[],"public_variants":[],"milestone_ids":[]})
        if sid and sid not in entry["source_ids"]:
            entry["source_ids"].append(sid)
        return entry
    for b in boards:
        sha=board_sha(b,known)
        if not sha:
            conflicts.append({"source_id":b["source_id"],"board_id":b["board_id"],"reason":"unresolved_board_hash"})
            continue
        e=source(b["source_id"],sha)
        e["boards"].append(b["board_id"])
        for c in b.get("candidates",[]):
            e["candidate_frames"].append(dict(c,board_id=b["board_id"],transfer_only=bool(re.match(r"^(Transfer |Batch )",c["name"],re.I))))
    for sha,e in records.items():
        if len(e["boards"])>1:
            conflicts.append({"sha256":sha,"boards":e["boards"],"reason":"duplicate_source_boards_preserved_for_review"})
    for p in (FLEET/"jobs").glob("*/job.json"):
        j=read(p);e=source(j["source_id"],j["sha256"])
        if e is None: continue
        result=read(p.parent/"result.json") if (p.parent/"result.json").is_file() else {}
        corrections=[]
        for q in p.parent.glob("*/figma-roundtrip.json"):
            o=read(q)
            if o.get("source_sha256")==j["sha256"]:
                corrections.append({k:o.get(k) for k in ("candidate_id","board_id","candidate_count","svg_sha256","full_mask_different_pixels","review_status")})
        e["fleet"]={"prepared_regions":len(j["components"]),"attempted":(p.parent/"attempt.json").exists(),"status":result.get("status","prepared"),"model_candidate_groups":result.get("candidate_groups",0),"corrections":corrections}
    for file,key,label in [
        (FLEET/"scale-queue.json","sources","scale_queue"),
        (ROOT/"data/nordic-scenes/parallel-preflight-001/manifest.json","ready","manual_preflight"),
        (FLEET/"source-frame-registration-proposals-20261201.json","source_frames","frame_registration_pending"),
        (ROOT/"research/source-frame-proposals/helleristninger-com.json","source_frames","frame_registration_pending")
    ]:
        if file.is_file():
            for r in read(file).get(key,[]):
                e=source(r["source_id"],r.get("sha256") or r.get("source_sha256"))
                if e and label not in e["staging"]:e["staging"].append(label)
    for p in (ROOT/"data/figma-review/submissions").glob("*/*/revision.json"):
        r=read(p)
        e=source(r["source_id"],r["source_sha256"])
        if e:
            svg=p.parent/"candidate.svg"
            e["submissions"].append({"id":p.parent.name,"status":r.get("status"),"figma_url":r.get("figma_url"),"svg_sha256":r.get("candidate_svg_sha256"),"stored_export_verified":svg.is_file() and digest(svg)==r.get("candidate_svg_sha256")})
    index=ROOT.parent/"website/public/reconstruction-data/index.json"
    public=read(index)
    for r in public["sources"]:
        e=source(r["source_id"],r.get("source_sha256"))
        if not e:continue
        for v in r.get("variants",[]):
            if not v.get("public"):continue
            asset=(ROOT.parent/"website/public"/str(v.get("svg_url","")).lstrip("/")).resolve()
            safe=asset.is_relative_to((ROOT.parent/"website/public/reconstruction-data").resolve())
            e["public_variants"].append({"id":v["id"],"count":v.get("element_count",0),"sha256":v.get("svg_sha256"),"asset_verified":safe and asset.is_file() and digest(asset)==v.get("svg_sha256")})
    live_path=latest("milestone-live-*.json")
    live=read(live_path)["records"] if live_path else []
    eligible,milestones=reconcile_milestones(milestone_records(),live)
    for sha,mid in sorted(eligible):
        source(None,sha)["milestone_ids"].append(mid)
    for e in records.values():
        e["source_ids"].sort()
        e["staging"].sort()
    active=active_claims
    usage={}
    for p in (FLEET/"jobs").glob("*/model-response.json"):
        r=read(p)
        rid=r.get("id")
        if rid and r.get("usage"):
            usage[rid]=r["usage"]
    tokens_in=sum(x.get("prompt_tokens",0) for x in usage.values())
    tokens_out=sum(x.get("completion_tokens",0) for x in usage.values())
    reservations=read(FLEET/"kimi-reservations.json") if (FLEET/"kimi-reservations.json").is_file() else []
    variants=[v for e in records.values() for v in e["public_variants"]]
    jobs=[e["fleet"] for e in records.values() if e["fleet"]]
    summary={
        "live_figma_source_boards":len(boards),
        "source_hashes_in_register":len(records),
        "identity_conflicts":len(conflicts),
        "candidate_frames_excluding_transfer_wrappers":sum(not c["transfer_only"] for e in records.values() for c in e["candidate_frames"]),
        "fleet_prepared_jobs":len(jobs),"fleet_prepared_regions":sum(j["prepared_regions"] for j in jobs),
        "fleet_attempted_jobs":sum(j["attempted"] for j in jobs),
        "fleet_model_proposals_before_review":sum(j["model_candidate_groups"] for j in jobs),
        "unique_reported_model_responses":len(usage),"reported_input_tokens":tokens_in,"reported_output_tokens":tokens_out,
        "estimated_kimi_usd_at_recorded_rates":round((tokens_in*.72+tokens_out*3.6)/1000000,8),
        "reserved_batch_usd":round(sum(float(r["reserved_usd"]) for r in reservations),2),
        "public_index_sources":len(public["sources"]),"public_candidate_variants":len(variants),
        "public_candidate_groups_including_revisions":sum(v["count"] for v in variants),
        "public_svg_assets_hash_verified":sum(v["asset_verified"] for v in variants),
        "strict_recorded_milestone_pairs_with_stored_export_and_live_ids":len(eligible),
        "milestone_remaining":max(0,GOAL-len(eligible)),
        "active_source_claims":len(active),"milestone_records_needing_reconciliation":sum(r["status"]=="needs_reconciliation" for r in milestones)
    }
    report={"schema_version":1,"generated_at":now(),"figma_snapshot":path.name,"milestone_live_snapshot":live_path.name if live_path else None,
        "git_main":git("rev-parse","main").strip(),"workspace":f"https://www.figma.com/design/{FILE_KEY}/petroglyf.iverfinne.no?node-id=3-2",
        "authority":"Figma working geometry; primary archive evidence; Git main validated publication snapshot; one canonical source claim per SHA-256.",
        "count_definition":"Unique recorded source-hash/element-ID pairs with prior zero-difference round-trip, matching stored export SHA-256 and currently present unique Figma vector IDs. Not a new live export checksum or authenticated distinct carvings.",
        "summary":summary,"identity_conflicts":conflicts,"active_claims":active,
        "milestone_evidence":milestones,"sources":sorted(records.values(),key=lambda e:(e["source_ids"] or [""])[0])}
    return report
