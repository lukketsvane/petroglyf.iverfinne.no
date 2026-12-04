"""Upload traced candidates and their original plates to Figma through single-use upload URLs.

Usage: python figma_upload.py <shared root> <urls json> <source folder>...
urls json: a list of submit URLs, two per source folder in order (candidate SVG, original image).
Request URLs with currentPageId=3:2. Writes <folder>/uploads.json after each successful upload.
On retry, use JSON null for completed placements and fresh URLs for missing assets.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

root, urls = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf8"))
folders = [Path(p) for p in sys.argv[3:]]
if len(urls) != 2 * len(folders):
    raise SystemExit("Need exactly two upload URLs per source")
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def post(url, path, content_type):
    if not isinstance(url, str) or not url.startswith("https://mcp.figma.com/mcp/upload/"):
        raise SystemExit("Unexpected upload host")
    request = urllib.request.Request(url, data=path.read_bytes(), method="POST", headers={"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf8"))


def placed(answer, size):
    node_id = answer.get("placedOnNodeId")
    if not answer.get("success") or not node_id or answer.get("sizeBytes") != size:
        raise SystemExit("Figma did not confirm the expected upload")
    return node_id


def save(path, record):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(record, indent=1) + "\n", encoding="utf8")
    pending.replace(path)


for index, folder in enumerate(folders):
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    original = root / "helleristninger" / scene["raw_path"]
    if original.stat().st_size > 10 * 1024 * 1024:
        raise SystemExit("Original is larger than the 10 MB upload limit: " + scene["source_id"])
    candidate = folder / "build/candidate.svg"
    candidate_bytes = candidate.read_bytes()
    candidate_sha = hashlib.sha256(candidate_bytes).hexdigest()
    if candidate_sha != scene["verify"]["candidate_svg_sha256"]:
        raise SystemExit("Candidate does not match the prepared scene: " + scene["source_id"])
    path = folder / "uploads.json"
    record = json.loads(path.read_text(encoding="utf8")) if path.is_file() else {"source_id": scene["source_id"]}
    if (record["source_id"] != scene["source_id"]
            or record.get("candidate_sha256", candidate_sha) != candidate_sha
            or record.get("candidate_bytes", len(candidate_bytes)) != len(candidate_bytes)
            or record.get("original_sha256", scene["source_sha256"]) != scene["source_sha256"]):
        raise SystemExit("Existing upload receipt belongs to a different source or candidate: " + scene["source_id"])
    if not record.get("candidate_node") or record.get("candidate_ok") is False:
        answer = post(urls[2 * index], candidate, "image/svg+xml")
        record.update(candidate_node=placed(answer, len(candidate_bytes)), candidate_bytes=len(candidate_bytes),
                      candidate_ok=True, candidate_sha256=candidate_sha)
        save(path, record)
    if not record.get("original_node") or record.get("original_ok") is False:
        if hashlib.sha256(original.read_bytes()).hexdigest() != scene["source_sha256"]:
            raise SystemExit("Original does not match the prepared scene: " + scene["source_id"])
        answer = post(urls[2 * index + 1], original, TYPES[original.suffix.lower()])
        record.update(original_node=placed(answer, original.stat().st_size), original_bytes=original.stat().st_size,
                      original_ok=True, original_sha256=scene["source_sha256"])
        save(path, record)
    print(json.dumps(record))
