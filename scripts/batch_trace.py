"""Trace many plates in parallel with no model in the loop: inspect, auto-trace, one summary row per plate.

Usage: python batch_trace.py <out dir> <workers> <pool json> [limit]
The pool file lists sources as [{"source_id", "source_sha256", "archived_regions", ...}]. Plates are taken in descending
archived_regions; ingested and claimed sources are skipped. Nothing is claimed here: claim a plate when it goes to Figma.
A finished plate keeps its row.json, so a rerun only does what is missing. The label image, review sheets and numbered
tiles are removed after each plate to save disk; trace_source.py build recreates them from spec.json.
Needs numpy, scipy and Pillow.
"""
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out, workers, pool = Path(sys.argv[1]), int(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text(encoding="utf8"))
limit = int(sys.argv[4]) if len(sys.argv) > 4 else len(pool)
ingested = {p.stem for p in (ROOT / "research/ingestions").glob("*.json")}
status = subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "scripts/project_coordination.py", "status"], cwd=ROOT, capture_output=True, text=True, check=True)
claimed = {c.get("source_id") for c in json.loads(status.stdout)}
todo = [s for s in sorted(pool, key=lambda s: -s["archived_regions"]) if s["source_sha256"] not in ingested and s["source_id"] not in claimed][:limit]


def run(source):
    folder = out / source["source_sha256"][:12]
    done = folder / "row.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf8"))
    started = time.time()
    row = {"source_id": source["source_id"], "archived_regions": source["archived_regions"]}
    step = subprocess.run([sys.executable, str(ROOT / "scripts/trace_source.py"), "inspect", "--source-id", source["source_id"], "--out", str(folder / "inspect")], capture_output=True, text=True)
    if step.returncode == 0:
        step = subprocess.run([sys.executable, str(ROOT / "scripts/auto_trace.py"), str(folder / "qa"), str(folder)], capture_output=True, text=True)
    if step.returncode != 0:
        row["error"] = ((step.stderr or step.stdout).strip().splitlines() or ["no output"])[-1][:200]
    else:
        row.update(json.loads((folder / "qa/auto.json").read_text(encoding="utf8"))[0])
        for heavy in (folder / "build/labels.npy", folder / "build/residual.jpg", *(folder / "inspect").glob("*.jpg")):
            heavy.unlink(missing_ok=True)
        shutil.rmtree(folder / "build/review", ignore_errors=True)
    row["seconds"] = round(time.time() - started, 1)
    folder.mkdir(parents=True, exist_ok=True)
    done.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf8")
    return row


with ThreadPoolExecutor(workers) as executor:
    rows = list(executor.map(run, todo))
(out / "summary.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
ok = [r for r in rows if "error" not in r]
print(json.dumps({"plates": len(rows), "traced": len(ok), "failed": len(rows) - len(ok), "paths": sum(r["paths"] for r in ok), "eligible_by_rule": sum(r["eligible"] for r in ok)}))
