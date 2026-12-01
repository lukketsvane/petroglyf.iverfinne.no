import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/"helleristninger"
OUT=ROOT/"data/nordic-scene-candidates"


def recover(item):
    record,source=item
    dest=ARCHIVE/record["raw_path"]
    try:
        with urlopen(Request(source["download_url"],headers={"User-Agent":"Petroglyf research atlas"}),timeout=25) as response:
            raw=response.read(40000001)
        if len(raw)>40000000:
            raise ValueError("Source exceeds retrieval size limit")
        if hashlib.sha256(raw).hexdigest()!=record["sha256"]:
            raise ValueError("Remote bytes differ from archived checksum")
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
        return {"source_id":record["source_id"],"status":"recovered","bytes":len(raw)}
    except Exception as exc:
        return {"source_id":record["source_id"],"status":"failed","error":str(exc)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=40)
    args=parser.parse_args()
    records=json.loads((OUT/"inventory.json").read_text(encoding="utf-8"))
    sources={}
    for manifest in sorted((ARCHIVE/"sources").glob("*/manifest.jsonl")):
        for line in manifest.open(encoding="utf-8-sig"):
            if line.strip():
                s=json.loads(line)
                if s.get("sha256") and s.get("download_url") and s.get("source_archive")=="shfa" and s.get("license")=="CC BY 4.0":
                    sources[s["sha256"]]=s
    pending=[(r,sources[r["sha256"]]) for r in records if r["status"]=="pending" and r["media_type"]=="bw_tracing"
             and r["raw_path"] and not (ARCHIVE/r["raw_path"]).is_file() and r["sha256"] in sources]
    pending.sort(key=lambda x:(x[0]["country"]=="SE",x[0]["country"],x[0]["source_id"]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=list(pool.map(recover,pending[:args.limit]))
    (OUT/"recovery.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({"recoverable_sources":len(pending),"attempted":len(result),
                      "recovered":sum(r["status"]=="recovered" for r in result),
                      "failed":sum(r["status"]=="failed" for r in result)}),flush=True)


if __name__=="__main__":
    main()
