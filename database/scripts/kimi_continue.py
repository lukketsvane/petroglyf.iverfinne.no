import argparse
import concurrent.futures
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import astra_fleet as a
import kimi_fleet as k
import project_coordination as coordination

BATCH_LIMIT=Decimal("3")
MONTH_LIMIT=Decimal("20")
CALL_RESERVE=Decimal("0.35")
FLOOR=Decimal("5")
LEDGER=a.OUT/"kimi-reservations.json"
LOCK=a.OUT/"kimi-continuation.lock"

def usd(value):
    return Decimal(str(value))

def reserve(credit, posted, history, jobs, month):
    if not 1<=jobs<=8:
        raise ValueError("Batch must contain 1–8 jobs")
    cost=CALL_RESERVE*jobs
    prior=sum((usd(x["reserved_usd"]) for x in history if x["month"]==month),Decimal(0))
    all_prior=sum((usd(x["reserved_usd"]) for x in history),Decimal(0))
    if cost>BATCH_LIMIT or max(Decimal(0),posted)+prior+Decimal("3")+cost>MONTH_LIMIT:
        raise RuntimeError("Monthly or batch ceiling reached")
    if credit-all_prior-Decimal("3")-cost<FLOOR:
        raise RuntimeError("Credit reserve reached")
    return cost

def verify_job(job):
    with sqlite3.connect(a.ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        row=db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(job["source_id"],)).fetchone()
    if row is None or any(row[x]!=job[x] for x in ("sha256","source_id","raw_path","source_url","licence","country","width_px","height_px")) or row["quarantined"] or job["licence"] not in a.LICENSES:
        raise ValueError("Source catalogue mismatch")
    a.source_path(job)

def run(workers, jobs_per_batch=None):
    if jobs_per_batch is None:
        jobs_per_batch=workers
    if not 1<=workers<=4 or not 1<=jobs_per_batch<=8:
        raise ValueError("Worker or batch limit exceeded")
    with LOCK.open("x",encoding="utf8") as f:
        f.write(a.now())
    claims_held=[]
    batch_id=uuid.uuid4().hex
    try:
        claim_db=coordination.registry()
        now=datetime.now(timezone.utc)
        month=now.strftime("%Y-%m")
        claims=a.OUT/"figma-claims.json"
        if now.timestamp()-claims.stat().st_mtime>600:
            raise RuntimeError("Figma claims must be refreshed")
        if a.aws("sts","get-caller-identity")["Account"]!=a.ACCOUNT:
            raise RuntimeError("Unexpected AWS account")
        state=a.aws("freetier","get-account-plan-state")
        credit=state["accountPlanRemainingCredits"]
        if state.get("accountId")!=a.ACCOUNT or state.get("accountPlanStatus")!="ACTIVE" or credit["unit"]!="USD":
            raise RuntimeError("Unexpected credit/account state")
        available=usd(credit["amount"])
        model=a.aws("bedrock","get-foundation-model-availability","--model-id",k.MODEL,"--region",k.REGION)
        region_status=model["regionAvailability"]
        if isinstance(region_status,dict):
            region_status=region_status["status"]
        if model["authorizationStatus"]!="AUTHORIZED" or region_status!="AVAILABLE":
            raise RuntimeError("Model authorization unavailable")
        posted=Decimal(0)
        billing="not_yet_available"
        try:
            ce=a.aws("ce","get-cost-and-usage","--time-period",f"Start={month}-01,End={now.date().isoformat()}" if now.day>1 else f"Start={month}-01,End={month}-02","--granularity","MONTHLY","--metrics","UnblendedCost")
            posted=sum((usd(r["Total"]["UnblendedCost"]["Amount"]) for r in ce["ResultsByTime"]),Decimal(0))
            billing="cost_explorer_estimate"
        except RuntimeError as e:
            if "DataUnavailableException" not in str(e):
                raise
        existing=a.claimed()
        records=[(p,a.load(p)) for p in sorted((a.OUT/"jobs").glob("*/job.json"))]
        existing.update(job["source_id"] for p,job in records if (p.parent/"attempt.json").exists())
        hashes={job["sha256"] for p,job in records if job["source_id"] in existing}
        jobs=[]
        rejected=[]
        for p,job in records:
            if job["source_id"] in existing or job["sha256"] in hashes:
                continue
            try:
                verify_job(job)
            except (ValueError,OSError) as e:
                rejected.append({"source_id":job["source_id"],"sha256":job["sha256"],"error":str(e)[:300]})
                continue
            try:
                claim=coordination.acquire(claim_db,"kimi-fleet",batch_id,job["source_id"],job["sha256"])
            except RuntimeError as e:
                rejected.append({"source_id":job["source_id"],"sha256":job["sha256"],"error":str(e)[:300]})
                continue
            claims_held.append(claim["token"])
            jobs.append((p.parent,job))
            existing.add(job["source_id"])
            hashes.add(job["sha256"])
            if len(jobs)==jobs_per_batch:
                break
        if not jobs:
            result={"status":"no_unclaimed_jobs","preflight_rejected":rejected}
            print("SUMMARY "+json.dumps(result),flush=True)
            return result
        history=a.load(LEDGER) if LEDGER.is_file() else []
        cost=reserve(available,posted,history,len(jobs),month)
        record={"batch_id":batch_id,"month":month,"started_at":a.now(),"model":k.MODEL,"credit_usd":str(available),"posted_cost_usd":str(posted),"billing_status":billing,"reserved_usd":str(cost),"source_ids":[j["source_id"] for _,j in jobs],"status":"reserved","preflight_rejected":rejected}
        history.append(record)
        a.save(LEDGER,history)
        print("START "+json.dumps(record),flush=True)
        stop=threading.Event()
        def execute(pair):
            folder,job=pair
            out={"source_id":job["source_id"]}
            if stop.is_set():
                return out|{"status":"not_started"}
            try:
                with (folder/"attempt.json").open("x",encoding="utf8") as f:
                    json.dump({"model":k.MODEL,"batch_id":batch_id,"started_at":a.now()},f)
                out.update(k.work(folder,job))
            except FileExistsError:
                return out|{"status":"already_claimed"}
            except Exception as e:
                out.update(status="failed",error=str(e)[:900])
                if any(x in str(e).lower() for x in ("denied","permission","throttl","insufficient","quota","payment","credit","billing")):
                    stop.set()
            if (folder/"model-response.json").is_file():
                u=a.load(folder/"model-response.json").get("usage",{})
                out["usage"]=u
                out["estimated_usd"]=float((usd(u.get("prompt_tokens",0))*usd(".72")+usd(u.get("completion_tokens",0))*usd("3.60"))/usd(1000000))
            a.save(folder/"result.json",out)
            print("JOB "+json.dumps(out,ensure_ascii=True),flush=True)
            return out
        first=execute(jobs[0])
        results=[first]
        if first.get("status")=="pending_figma_review" and not stop.is_set() and len(jobs)>1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                results.extend(pool.map(execute,jobs[1:]))
        record.update(status="finished",completed_at=a.now(),results=results,estimated_usd=sum(x.get("estimated_usd",0) for x in results),candidate_groups=sum(x.get("candidate_groups",0) for x in results),milestone_additions=0)
        a.save(LEDGER,history)
        a.save(a.OUT/f"kimi-batch-{batch_id}.json",record)
        print("SUMMARY "+json.dumps({x:y for x,y in record.items() if x!="results"}),flush=True)
        return record
    finally:
        try:
            for token in claims_held:
                coordination.release(claim_db,token,"dispatch finished or aborted; inspect immutable attempt/result")
        finally:
            LOCK.unlink()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,choices=range(1,5),default=4)
    p.add_argument("--jobs",type=int,choices=range(1,9))
    args=p.parse_args()
    run(args.workers,args.jobs)
