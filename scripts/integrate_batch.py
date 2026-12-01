"""Integrate a batch of traced plates after their Figma boards were built and checked.

Usage: python scripts/integrate_batch.py <batch label> <boards json> <result json> <source folder>...
boards json: [[source_id, board id, candidate id, vectors, export matches local file, export sha256], ...] as returned by the board script.
Runs integrate_traced_source.py per plate (submission, round trip), then lean_result.py. Needs numpy, scipy and Pillow.
"""
import json
import subprocess
import sys
from pathlib import Path

label, boards, result = sys.argv[1], {b[0]: b for b in json.loads(Path(sys.argv[2]).read_text(encoding="utf8"))}, sys.argv[3]
root, here = Path(__file__).resolve().parents[1], Path(__file__).resolve().parent
done = []
for folder in (Path(p) for p in sys.argv[4:]):
    sid = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))["source_id"]
    board = boards.get(sid)
    if not board or board[4] is not True:
        print("skip", sid, "no verified board")
        continue
    run = subprocess.run([sys.executable, str(here / "integrate_traced_source.py"), str(root), str(folder), label, board[1], board[2], board[5]], capture_output=True, text=True)
    if run.returncode != 0:
        print("FAILED", sid, (run.stderr or run.stdout).strip()[-200:])
        continue
    record = json.loads(run.stdout.strip().splitlines()[-1])
    print("ok", sid, record["submission_id"], "round trip", record["roundtrip"]["roundtrip_differing_pixels"], record["roundtrip"]["verified"])
    done.append(str(folder))
subprocess.check_call([sys.executable, str(here / "lean_result.py"), result, *done])
