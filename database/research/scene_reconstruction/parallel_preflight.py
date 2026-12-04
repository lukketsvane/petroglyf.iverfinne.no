import argparse
import csv
import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[5]
DATA = ROOT / "data"
ARCHIVE = (ROOT / "helleristninger").resolve()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def preflight(row, output):
    row = dict(row)
    try:
        p = (ARCHIVE / row["raw_path"]).resolve()
        if not p.is_relative_to(ARCHIVE) or not p.is_file():
            raise ValueError("Archive path missing or outside archive")
        if sha(p) != row["sha256"]:
            raise ValueError("Source hash mismatch")
        with Image.open(p) as im:
            w, h = im.size
            if (w, h) != (row["width_px"], row["height_px"]):
                raise ValueError(f"Catalogue dimensions differ: {w}x{h}")
            if w * h > 60000000 or min(w, h) < 100:
                raise ValueError("Outside bounded preview dimensions")
            im.thumbnail((360, 250))
            preview = output / "previews" / (row["sha256"] + ".png")
            im.convert("RGB").save(preview)
        row.update(status="ready_for_visual_source_review", preview=preview.relative_to(output).as_posix(), preview_sha256=sha(preview))
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        row.update(status="blocked", reason=str(exc))
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 101))
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(DATA.resolve()):
        raise ValueError("Preflight outputs must remain under local data")
    boards_file = out / "live-boards.json"
    boards = json.loads(boards_file.read_text(encoding="utf-8"))
    ids = {b["source"] for b in boards["boards"]}
    jobs = []
    for p in (DATA / "astra-fleet/jobs").glob("*/job.json"):
        j = json.loads(p.read_text(encoding="utf-8-sig"))
        jobs.append((j["source_id"], j["sha256"]))
    ids.update(i for i, _ in jobs)
    hashes = {h for _, h in jobs}
    with sqlite3.connect((DATA / "catalog.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("""
            SELECT s.source_id,s.sha256,s.raw_path,s.media_type,s.country,s.site,
                   s.source_url,s.rights_holder,s.licence,f.width_px,f.height_px
            FROM sources s JOIN source_frames f USING(source_id)
            JOIN source_audit a USING(source_id)
            WHERE a.raw_status='matched' AND s.quarantined=0
              AND s.media_type IN ('bw_tracing','rubbing_frottage')
              AND s.country IN ('NO','SE','DK','FI','IS')
              AND s.raw_path IS NOT NULL AND s.sha256 IS NOT NULL
        """)]
    prefixes = [i.removeprefix("hs-") for i in ids if i.startswith("hs-") or (len(i) >= 16 and all(c in "0123456789abcdef" for c in i))]
    hashes.update(r["sha256"] for r in rows if r["source_id"] in ids or any(r["sha256"].startswith(p) for p in prefixes))
    with (DATA / "scene-review-queue.csv").open(encoding="utf-8-sig", newline="") as f:
        priority = {r["source_id"]: (i, int(r["archived_regions"])) for i, r in enumerate(csv.DictReader(f))}
    rows.sort(key=lambda r: (-priority.get(r["source_id"], (99999,0))[1], priority.get(r["source_id"], (99999,0))[0], -r["width_px"] * r["height_px"], r["source_id"]))
    eligible = []
    for r in rows:
        if r["source_id"] not in ids and r["sha256"] not in hashes:
            hashes.add(r["sha256"])
            eligible.append(r)
    (out / "previews").mkdir(parents=True, exist_ok=True)
    if (out / "manifest.json").exists():
        raise ValueError("Use a new output directory for a new immutable preflight")
    ready, blocked = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        offset = 0
        while len(ready) < args.limit and offset < len(eligible):
            n = min(args.limit - len(ready), 16, len(eligible) - offset)
            for r in pool.map(lambda row: preflight(row, out), eligible[offset:offset+n]):
                (ready if r["status"] == "ready_for_visual_source_review" else blocked).append(r)
            offset += n
    assert len({r["sha256"] for r in ready}) == len(ready)
    assert not {r["source_id"] for r in ready} & ids
    for offset in range(0, len(ready), 16):
        page = ready[offset:offset+16]
        sheet = Image.new("RGB", (4 * 390, 4 * 300), "#ececec")
        draw = ImageDraw.Draw(sheet)
        for i, r in enumerate(page):
            x, y = (i % 4) * 390, (i // 4) * 300
            with Image.open(out / r["preview"]) as im:
                sheet.paste(im, (x + (390-im.width)//2, y+3))
            draw.text((x+10,y+256), f"{offset+i+1:03} {r['source_id']}  {r['country']}", fill="#111111")
            draw.text((x+10,y+274), f"{r['width_px']} x {r['height_px']}", fill="#333333")
        sheet.save(out / f"review-{offset//16+1:02}.jpg", quality=88)
    manifest = {
        "status": "preflight_only_not_claimed_not_reconstructed",
        "figma_board_snapshot_sha256": sha(boards_file),
        "observed_boards": len(boards["boards"]),
        "fleet_jobs_excluded": len(jobs),
        "matched_nordic_sources": len(rows),
        "unclaimed_deduplicated_sources": len(eligible),
        "requested_limit": args.limit,
        "workers": args.workers,
        "ready": ready,
        "blocked": blocked,
        "review_gate": "Recheck current Figma and fleet claims before reconstruction. Source previews are triage only; no archaeological or milestone credit.",
    }
    p = out / "manifest.json"
    p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print(json.dumps({"boards":len(boards["boards"]),"fleet_jobs":len(jobs),"eligible":len(eligible),"ready":len(ready),"blocked":len(blocked),"manifest_sha256":sha(p),"sheets":(len(ready)+15)//16}))


if __name__ == "__main__":
    main()
