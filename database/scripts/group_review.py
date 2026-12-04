"""Make the figure groups a contact-sheet review kept eligible on thin-line plates, and rank the plates.

Usage: python group_review.py <sheets dir> <answers dir> <out ranked json> [dry]
<sheets dir> holds <plate>.ids.json from group_sheets.py plates; <answers dir> holds <plate>.json with "kept" and
"reject" by sheet id. Plates that are reviewed, uploaded, ingested or claimed are left alone. With "dry" nothing is
written; the counts are printed only. REVIEW_METHOD replaces the recorded method line, whose default records the blind test of 2026-12-02 (.local/antigravity/group-cal).
"""
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import group_specs as gs  # noqa: E402

METHOD = os.environ.get("REVIEW_METHOD") or ("contact-sheet review of grouped strokes by Claude Opus 5.5 (High) in Antigravity, on candidates with an AWS rule score of at least 0.35; "
          "precision 0.91, recall 0.58 against 144 hand-labelled groups")

sheets, answers, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
dry = "dry" in sys.argv[4:]
why = gs.blocked()
rows, skipped, kept_total, shown_total = [], {}, 0, 0
for answer in sorted(answers.glob("*.json")):
    listing = sheets / f"{answer.stem}.ids.json"
    if not listing.exists():
        continue
    info, got = gs.read(listing), json.loads(answer.read_text(encoding="utf-8-sig"))
    folder, keys = Path(info["folder"]), info["keys"]
    kept, rejected = {int(i) for i in got.get("kept", [])}, {int(i) for i in got.get("reject", {})}
    if kept & rejected or (kept | rejected) != set(range(1, len(keys) + 1)):
        skipped[answer.stem] = "ids do not match the sheets"
        continue
    blocked = why(folder)
    if blocked:
        skipped[answer.stem] = blocked
        continue
    by_key = {gs.key(c): c["ids"] for c in gs.read(folder / "groups.json")["candidates"]}
    accepted = [by_key[keys[i - 1]] for i in sorted(kept)]
    shown_total += len(keys)
    kept_total += len(accepted)
    if dry or not accepted:
        continue
    try:
        count = gs.apply_groups(folder, accepted)
    except ValueError as error:
        skipped[answer.stem] = str(error)
        continue
    (folder / "review.json").write_text(json.dumps({"model": str(got.get("model") or "Claude Opus 5.5 (High)"), "method": METHOD,
                                                    "tiles": len(info["sheets"]), "reject": {}}, indent=1) + "\n", encoding="utf8")
    names = sorted(min(ids) for ids in accepted)
    (folder / "audit.txt").write_text(" ".join(map(str, sorted(random.Random(folder.name).sample(names, max(1, round(.02 * len(names))))))) + "\n", encoding="utf8")
    rows.append({"source_id": info["source_id"], "folder": str(folder), "paths": gs.read(folder / "row.json").get("paths", 0), "eligible_v2": count, "flag": ""})
rows.sort(key=lambda r: (-r["eligible_v2"], r["source_id"]))
if not dry:
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
print(json.dumps({"answered": len(list(answers.glob("*.json"))), "candidates_shown": shown_total, "kept": kept_total, "plates_written": len(rows),
                  "eligible_paths": sum(r["eligible_v2"] for r in rows), "skipped": skipped}, ensure_ascii=False))
