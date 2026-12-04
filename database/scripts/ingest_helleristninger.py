import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://helleristninger.com/"
OUT = ROOT / "data" / "helleristninger-com"
AGENT = "Mozilla/5.0"


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as response:
        return response.read(), response.headers.get_content_type()


def inventory(raw):
    soup = BeautifulSoup(raw, "html.parser")
    images = {}
    for tag in soup.find_all("img", src=True):
        url = urljoin(BASE, tag["src"])
        if url not in images:
            images[url] = {"url": url, "alt": tag.get("alt", ""), "status": "unreviewed"}
    source = str(soup)
    section = source.split("Click on a site name to see some of the petroglyph images.", 1)[1].split("Internet resources.", 1)[0]
    sites = []
    for row in re.split(r"<br\s*/?>", section, flags=re.I):
        parsed = BeautifulSoup(row, "html.parser")
        links = [{"label": a.get_text(" ", strip=True), "url": urljoin(BASE, a["href"])}
                 for a in parsed.find_all("a", href=True)]
        if not links:
            continue
        if not links[0]["label"]:
            continue
        sites.append({"label": links[0]["label"], "links": links, "status": "unreviewed"})
    return {"source_url": BASE, "source_sha256": hashlib.sha256(raw).hexdigest(),
            "images": list(images.values()), "site_entries": sites}


def download(record):
    url = record["url"]
    name = Path(urlsplit(url).path).name
    key = hashlib.sha256(url.encode()).hexdigest()[:12]
    path = OUT / "raw" / (key + "-" + name)
    try:
        if path.exists():
            raw = path.read_bytes()
        else:
            raw, media = fetch(url)
            if not media.startswith("image/"):
                raise ValueError("Unexpected media type: " + media)
            path.write_bytes(raw)
        record.update({"retrieval": "downloaded", "file": str(path.relative_to(OUT)).replace("\\", "/"),
                       "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
    except Exception as exc:
        record.update({"retrieval": "failed", "error": str(exc)})
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "raw").mkdir(exist_ok=True)
    raw = args.snapshot.read_bytes() if args.snapshot else fetch(BASE)[0]
    (OUT / "index.html").write_bytes(raw)
    manifest = inventory(raw)
    if args.download:
        with ThreadPoolExecutor(max_workers=4) as pool:
            manifest["images"] = list(pool.map(download, manifest["images"]))
    target = OUT / "inventory.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    images = manifest["images"]
    print(json.dumps({"embedded_images": len(images), "site_entries": len(manifest["site_entries"]),
                      "downloaded": sum(x.get("retrieval") == "downloaded" for x in images),
                      "failed": sum(x.get("retrieval") == "failed" for x in images),
                      "inventory": str(target)}))


if __name__ == "__main__":
    main()
