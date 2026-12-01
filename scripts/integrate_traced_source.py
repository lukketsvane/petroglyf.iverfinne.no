"""Local half of integrating one traced source after its Figma export was verified against the local candidate.

Usage: python integrate_traced_source.py <shared root> <source folder> <batch label> <figma board id> <figma candidate id> <live export sha256>
Run with the interpreter that has numpy, scipy and Pillow. Steps: keep the local manifest under data/nordic-scene-candidates/,
submit the candidate as a validated revision, and check the stored submission against the traced masks.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

root, folder, label, board, candidate, live_sha = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
venv = root / ".venv/Scripts/python.exe"
build = folder / "build"
scene = json.loads((build / "scene.json").read_text(encoding="utf8"))
svg = build / "candidate.svg"
sha = hashlib.sha256(svg.read_bytes()).hexdigest()
if sha != scene["verify"]["candidate_svg_sha256"] or sha != live_sha:
    raise SystemExit("The local candidate, its scene record and the live Figma export do not agree; nothing done")
source_sha, sid = scene["source_sha256"], scene["source_id"]
manifest = root / "data/nordic-scene-candidates" / label / source_sha
manifest.mkdir(parents=True, exist_ok=True)
for name in ("candidate.svg", "scene.json", "verify.json", "residual.jpg"):
    shutil.copy2(build / name, manifest / name)
shutil.copy2(folder / "spec.json", manifest / "spec.json")
inspect = folder / ("inspect2" if (folder / "inspect2/components.json").exists() and json.loads((folder / "inspect2/components.json").read_text(encoding="utf8"))["inventory_sha256"] == scene["inventory_sha256"] else "inspect")
shutil.copy2(inspect / "components.json", manifest / "components.json")
shutil.copy2(build / "review/overview.jpg", manifest / "review-overview.jpg")
pack = folder / "pack"
shutil.rmtree(pack, ignore_errors=True)
run = lambda *args, **kw: subprocess.run(list(args), cwd=root, capture_output=True, text=True, encoding="utf8", **kw)
out = run(str(venv), "-m", "research.figma_review", "pack", "--source-id", sid, "--output", str(pack))
if out.returncode != 0:
    raise SystemExit("pack failed: " + (out.stderr or out.stdout).strip()[-400:])
url = "https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=" + candidate.replace(":", "-")
reason = (f"{scene['site']}: new candidate traced from the original plate with scripts/trace_source.py. Each of the {scene['verify']['paths']} paths is the exact outline "
          f"of the ink components that the tracing spec assigns to one figure ({scene['verify']['excluded_components']} components excluded as printed annotation, "
          f"{scene['verify']['unassigned_components']} left unassigned). Uploaded to Figma as editable vectors; the configured SVG export of frame {candidate} equals this file by SHA-256. Candidate only.")
out = run(str(venv), "-m", "research.figma_review", "submit", "--pack", str(pack / source_sha), "--svg", str(svg),
          "--reviewer", "Petroglyf database fleet (tracing spec by Claude Sonnet, geometry by scripts/trace_source.py)", "--reason", reason, "--figma-url", url)
if out.returncode != 0:
    raise SystemExit("submit failed: " + (out.stderr or out.stdout).strip()[-600:])
stored = Path(out.stdout.strip().splitlines()[-1])
submission = stored.name
stored_svg = stored / "candidate.svg"
if hashlib.sha256(stored_svg.read_bytes()).hexdigest() != sha:
    raise SystemExit("The stored submission differs from the candidate")
check = subprocess.run([sys.executable, str(root / "scripts/trace_source.py"), "roundtrip", "--build", str(build), "--svg", str(stored_svg)], capture_output=True, text=True)
if check.returncode != 0:
    raise SystemExit("round trip check failed: " + (check.stderr or check.stdout).strip()[-400:])
result = json.loads(check.stdout.strip().splitlines()[-1])
shutil.copy2(build / "figma-roundtrip.json", manifest / "figma-roundtrip.json")
record = {"source_id": sid, "source_sha256": source_sha, "figma_board": board, "figma_candidate": candidate, "figma_url": url, "submission_id": submission,
          "candidate_svg_sha256": sha, "paths": scene["verify"]["paths"], "roundtrip": result, "local_manifest": (manifest / "scene.json").relative_to(root).as_posix(),
          "roundtrip_file": (manifest / "figma-roundtrip.json").relative_to(root).as_posix()}
(folder / "integration.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf8")
print(json.dumps(record))
