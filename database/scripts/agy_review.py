"""Review contact sheets with a model of the local Antigravity CLI: one fresh headless call per plate, resumable.

Usage: python agy_review.py <sheets dir> <answers dir> [workers] [limit]
REVIEW_MODEL picks the model (default gemini-4-neon-high), REVIEW_KIND=groups asks the figure-group question for sheets
from group_sheets.py, REVIEW_FIRST is a comma list of plates to take first. The call runs with <sheets dir> as its
working folder, so the model can open nothing else.
<sheets dir> holds <alias>.ids.json, <alias>-plate.jpg and <alias>-NN.jpg. Writes <answers dir>/<alias>.json.
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AGY = str(Path.home() / ".gemini/bin/agy.exe")
MODEL = os.environ.get("REVIEW_MODEL", "gemini-4-neon-high")
SCHEMA = {"type": "object", "required": ["kept", "reject"],
          "properties": {"kept": {"type": "array", "items": {"type": "integer"}},
                         "reject": {"type": "array", "items": {"type": "object", "required": ["id", "reason"],
                                                               "properties": {"id": {"type": "integer"}, "reason": {"type": "string"}}}}}}
PROMPT = """You review candidate figures traced from one documentation drawing of prehistoric rock carvings.
Open these image files in this folder with your file viewer and look at them: {files}.
{plate} is the whole drawing. The others are contact sheets: every cell shows one candidate with its surroundings, and the number in the cell's top left corner is that candidate's id. In a cell the numbered candidate is dark green, other candidates are light green, other traced ink is orange, and ink already left out as text or annotation is blue.
Decide for every numbered candidate whether it is one complete, separate carved figure.
Reject printed text, digits, letters, scale bars, arrows, frame lines, cracks or flake outlines, single strokes of a figure drawn in outline, boundary dashes, a fragment of a larger figure, and two figures fused into one. Do not upgrade anything that is not green. Use only ids you can read on the sheet.
The candidate ids are: {ids}. Every one of them must appear exactly once, either in "kept" or in "reject" with a reason of a few words.
Do not run commands, do not write files, do not open any other file. Answer with the JSON object only."""

GROUPS = """You review candidate figures traced from documentation drawings of prehistoric rock carvings.
Open these image files in this folder with your file viewer and look at them: {files}.
{context}Every cell of a contact sheet shows one candidate figure with its surroundings, and the number in the cell's top left corner is that candidate's id. In a cell the strokes of the candidate are dark green, strokes of other candidates light green, other ink orange, and ink already left out as text or annotation blue.
Decide for every numbered candidate whether its dark green strokes together are one complete, separate carved figure, with nothing of the figure missing and nothing foreign included.
Reject printed text, digits, letters, scale bars, arrows, frame lines, cracks or flake outlines, single strokes of a figure drawn in outline, boundary dashes, a fragment of a larger figure, two figures fused into one, and a group that mixes strokes of different figures. When in doubt, reject. Use only ids you can read on the sheet.
The candidate ids are: {ids}. Every one of them must appear exactly once, either in "kept" or in "reject" with a reason of a few words.
Do not run commands, do not write files, do not open any other file. Answer with the JSON object only."""

sheets, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
workers = int(sys.argv[3]) if len(sys.argv) > 3 else 4
limit = int(sys.argv[4]) if len(sys.argv) > 4 else 10 ** 6
out.mkdir(parents=True, exist_ok=True)
schema = out / "schema.json"
schema.write_text(json.dumps(SCHEMA), encoding="utf8")


def find(value):
    """The first object with both lists, wherever the CLI put it."""
    if isinstance(value, dict):
        if isinstance(value.get("kept"), list) and isinstance(value.get("reject"), list):
            return value
        for inner in value.values():
            hit = find(inner)
            if hit:
                return hit
    elif isinstance(value, list):
        for inner in value:
            hit = find(inner)
            if hit:
                return hit
    elif isinstance(value, str) and '"kept"' in value:
        try:
            return find(json.loads(value[value.index("{"):value.rindex("}") + 1]))
        except ValueError:
            return None
    return None


def one(listing):
    alias = listing.name.split(".")[0]
    done = out / f"{alias}.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf8"))
    info = json.loads(listing.read_text(encoding="utf8"))
    ids = [i for s in info["sheets"] for i in s["ids"]]
    files = ([info["plate"]] if info.get("plate") else []) + [s["file"] for s in info["sheets"]]
    if os.environ.get("REVIEW_KIND") == "groups":
        context = f"{info['plate']} is the whole drawing, for context. " if info.get("plate") else "The cells come from many different drawings. "
        prompt = GROUPS.format(files=", ".join(files), context=context, ids=", ".join(map(str, ids)))
    else:
        prompt = PROMPT.format(files=", ".join(files), plate=info["plate"], ids=", ".join(map(str, ids)))
    started = time.time()
    run = subprocess.run([AGY, "--model", MODEL, "--output-format", "json", "--print-timeout", "900s", "--json-schema", str(schema), "-p", prompt],
                         cwd=sheets, capture_output=True, text=True, encoding="utf8", errors="replace")
    row = {"alias": alias, "model": MODEL, "ids": ids, "seconds": round(time.time() - started, 1)}
    try:
        whole = json.loads(run.stdout)
    except ValueError:
        whole = run.stdout
    answer = find(whole)
    if isinstance(whole, dict):
        row["usage"] = whole.get("usage") or whole.get("stats")
    if not answer:
        row["error"] = (run.stderr or run.stdout or "no output")[-300:]
        if "RESOURCE_EXHAUSTED" in row["error"]:
            return row
        (out / f"{alias}.failed.txt").write_text(run.stdout[-4000:] + "\n---\n" + run.stderr[-2000:], encoding="utf8")
        return row
    row["kept"] = [int(i) for i in answer["kept"]]
    row["reject"] = {str(int(r["id"])): r.get("reason", "") for r in answer["reject"]}
    done.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf8")
    return row


first = set(filter(None, os.environ.get("REVIEW_FIRST", "").split(",")))
listings = sorted(sheets.glob("*.ids.json"), key=lambda p: (p.name.split(".")[0] not in first, p.name))[:limit]
with ThreadPoolExecutor(workers) as executor:
    rows = list(executor.map(one, listings))
ok = [r for r in rows if "error" not in r]
print(json.dumps({"plates": len(rows), "answered": len(ok), "failed": len(rows) - len(ok), "candidates": sum(len(r["ids"]) for r in ok),
                  "kept": sum(len(r["kept"]) for r in ok), "errors": [r["error"][-160:] for r in rows if "error" in r][:2]}))
