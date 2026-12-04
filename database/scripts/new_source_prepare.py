"""Prepare new sources for tracing: claim them for the database owner, list their ink components, write a briefing.

Usage: python new_source_prepare.py <shared root> <batch dir> <claims json> <source_id>...
Run with an interpreter that has numpy, scipy and Pillow. Claim tokens go to <claims json> under .local/ and are never printed.
"""
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

root, batch, claims_file = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
venv = root / ".venv/Scripts/python.exe"
db = sqlite3.connect((root / "data/catalog.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
claims = json.loads(claims_file.read_text(encoding="utf8")) if claims_file.exists() else []
held = {c["source_id"] for c in claims}
batch.mkdir(parents=True, exist_ok=True)
items = []
for sid in sys.argv[4:]:
    row = db.execute("""SELECT s.sha256,s.raw_path,s.site,s.country,s.source_url,s.rights_holder,s.licence,s.media_type,s.source_archive,f.width_px,f.height_px,
        (SELECT count(*) FROM figures g WHERE g.source_id=s.source_id) FROM sources s JOIN source_frames f USING(source_id) WHERE s.source_id=?""", (sid,)).fetchone()
    if not row:
        print("skip", sid, "not in the catalogue with a frame")
        continue
    sha, raw, site, country, url, holder, licence, media, title, w, h, regions = row
    if (root / "research/ingestions" / (sha + ".json")).is_file() or db.execute(
        "SELECT 1 FROM ingestions i JOIN source_frames f USING(frame_id) JOIN sources s USING(source_id) WHERE s.sha256=? LIMIT 1",
        (sha,),
    ).fetchone():
        print("skip", sid, "already ingested")
        continue
    key = sha[:12]
    if sid not in held:
        out = subprocess.run([str(venv), "scripts/project_coordination.py", "claim", "--owner", "database", "--run", "database-trace-" + key, "--source-id", sid, "--sha256", sha],
                             cwd=root, capture_output=True, text=True)
        if out.returncode != 0:
            print("skip", sid, "claim refused:", out.stderr.strip().splitlines()[-1][:160])
            continue
        claims.append(json.loads(out.stdout))
        claims_file.write_text(json.dumps(claims, indent=1) + "\n", encoding="utf8")
    folder = batch / key
    inspect = subprocess.run([sys.executable, str(root / "scripts/trace_source.py"), "inspect", "--source-id", sid, "--out", str(folder / "inspect")], capture_output=True, text=True)
    if inspect.returncode != 0:
        print("skip", sid, "inspect failed:", (inspect.stderr or inspect.stdout).strip().splitlines()[-1][:200])
        continue
    info = json.loads(inspect.stdout.strip().splitlines()[-1])
    slug = re.sub(r"[^a-z0-9]+", "-", sid.lower()).strip("-")
    (folder / "source.md").write_text(f"""# {sid}

- Site: {site} ({country})
- Archive on record: {title}
- Source URL: {url}
- Rights holder: {holder}
- Licence on record: {licence}
- Media type: {media}
- SHA-256 of the original: {sha}
- Native frame: {w} x {h} px. All geometry stays in these pixel coordinates.
- Archived regions from the earlier automatic extraction (reference only, not reviewed): {regions}
- Original image (read-only): {root / 'helleristninger' / raw}
- Component inventory: {folder / 'inspect' / 'components.json'} ({info['components']} ink components, inventory {info['inventory_sha256'][:16]}…)
- Mask used: {json.dumps(info['mask'])}
- Path ids will be `new-{slug}-<group name>`.
""", encoding="utf8")
    items.append({"key": key, "source_id": sid, "source_sha256": sha, "site": site, "frame": [w, h], "components": info["components"], "tiles": info["tiles"], "licence": licence,
                  "folder": str(folder).replace("\\", "/")})
    print("ready", sid, key, f"{w}x{h}", info["components"], "components", info["tiles"], "tiles")
(batch / "batch.json").write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
print(json.dumps({"prepared": len(items), "batch": str(batch / "batch.json")}))
