"""Upload traced candidates and their original plates to Figma through single-use upload URLs.

Usage: python figma_upload.py <shared root> <urls json> <source folder>...
urls json: a list of submit URLs, two per source folder in order (candidate SVG, original image).
Bytes go from disk to Figma; nothing is printed but the placement ids. Writes <folder>/uploads.json.
"""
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
    if not url.startswith("https://mcp.figma.com/mcp/upload/"):
        raise SystemExit("Unexpected upload host")
    request = urllib.request.Request(url, data=path.read_bytes(), method="POST", headers={"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf8"))


for index, folder in enumerate(folders):
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    original = root / "helleristninger" / scene["raw_path"]
    if original.stat().st_size > 10 * 1024 * 1024:
        raise SystemExit("Original is larger than the 10 MB upload limit: " + scene["source_id"])
    candidate = post(urls[2 * index], folder / "build/candidate.svg", "image/svg+xml")
    image = post(urls[2 * index + 1], original, TYPES[original.suffix.lower()])
    record = {"source_id": scene["source_id"], "candidate_node": candidate.get("placedOnNodeId"), "original_node": image.get("placedOnNodeId"),
              "candidate_bytes": candidate.get("sizeBytes"), "original_bytes": image.get("sizeBytes"), "candidate_ok": candidate.get("success"), "original_ok": image.get("success")}
    (folder / "uploads.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf8")
    print(json.dumps(record))
