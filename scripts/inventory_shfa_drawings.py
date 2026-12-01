import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"helleristninger/sources"
OUT=ROOT/"data/nordic-scene-candidates"


def lines(path):
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def main():
    archived=set()
    archived_urls=set()
    for manifest in SOURCE.glob("*/manifest.jsonl"):
        for r in lines(manifest):
            if r.get("source_id"):
                archived.add(r["source_id"])
            if r.get("download_url"):
                archived_urls.add(r["download_url"])
    unique={}
    for r in lines(SOURCE/"shfa_full/catalog_all.jsonl"):
        if r.get("source_id"):
            unique[r["source_id"]]=r
    eligible=[r for r in unique.values() if r.get("country") in {"NO","SE","DK","FI","IS","GL","FO","AX"} and r.get("media_type")=="bw_tracing" and r.get("download_url") and not r.get("is_painted_tagged") and r.get("license")=="CC BY 4.0"]
    pending=[r for r in eligible if r["source_id"] not in archived and r["download_url"] not in archived_urls]
    pending.sort(key=lambda r:(-len(r.get("motif_hints",[])), -(r.get("width_px") or 0)*(r.get("height_px") or 0),r["source_id"]))
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"shfa-unarchived-drawings.json").write_text(json.dumps(pending,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"catalogue_unique_records":len(unique),"eligible_drawings":len(eligible),
                      "unarchived_drawings":len(pending),"pending_by_country":dict(Counter(r["country"] for r in pending))}),flush=True)


if __name__=="__main__":
    main()
