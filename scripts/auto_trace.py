"""Trace clean black-and-white plates without an agent in the loop.

Text-like clusters and what hangs on them (scale bar, arrow) are left out, every other ink component becomes a path,
and a path is eligible by rule: a substantial, compact-enough component with no other ink within three pixels.
Whole plates are then accepted or rejected on the QA sheets; nothing is decided path by path.

    python scripts/auto_trace.py <out dir for QA sheets> <source folder>...

Each source folder comes from scripts/new_source_prepare.py (inspect/components.json). Needs numpy, scipy and Pillow.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trace_source as ts  # noqa: E402


def text_like(components, width, height):
    """Ids of glyph-sized components standing in a row, plus low components inside the grown box of such a row."""
    limit = 0.02 * max(width, height) + 12
    size = lambda c: (c["bbox"][2] - c["bbox"][0], c["bbox"][3] - c["bbox"][1])
    glyphs = [c for c in components if 5 <= size(c)[1] <= limit and size(c)[0] <= 2.5 * limit]
    parent = {c["id"]: c["id"] for c in glyphs}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for k, a in enumerate(glyphs):
        for b in glyphs[k + 1:]:
            ha, hb = size(a)[1], size(b)[1]
            gap = max(a["bbox"][0] - b["bbox"][2], b["bbox"][0] - a["bbox"][2], 0)
            if abs((a["bbox"][1] + a["bbox"][3]) - (b["bbox"][1] + b["bbox"][3])) / 2 < 0.6 * max(ha, hb) and gap < 1.5 * max(ha, hb) and 0.4 < ha / hb < 2.5:
                parent[find(a["id"])] = find(b["id"])
    rows = {}
    for c in glyphs:
        rows.setdefault(find(c["id"]), []).append(c)
    out = set()
    for members in rows.values():
        if len(members) < 4:
            continue
        ids = {c["id"] for c in members}
        glyph = float(np.median([size(c)[1] for c in members]))
        for _ in range(3):
            chosen = [c for c in components if c["id"] in ids]
            x0, y0 = min(c["bbox"][0] for c in chosen) - 2.5 * glyph, min(c["bbox"][1] for c in chosen) - 2.5 * glyph
            x1, y1 = max(c["bbox"][2] for c in chosen) + 2.5 * glyph, max(c["bbox"][3] for c in chosen) + 2.5 * glyph
            grown = {c["id"] for c in components if size(c)[1] <= 6 * glyph and x0 <= (c["bbox"][0] + c["bbox"][2]) / 2 <= x1 and y0 <= (c["bbox"][1] + c["bbox"][3]) / 2 <= y1}
            if grown <= ids:
                break
            ids |= grown
        out |= ids
    return out


def eligible_by_rule(components, labels, left_out):
    """Substantial figure components that keep three pixels of clear paper to every other traced component."""
    traced = {c["id"] for c in components if c["id"] not in left_out and c["guess"] in ("figure", "dot")}
    out = []
    for c in components:
        x0, y0, x1, y1 = c["bbox"]
        w, h = x1 - x0, y1 - y0
        if c["id"] not in traced or c["guess"] != "figure" or c["pixels"] < 250 or min(w, h) < 18 or max(w, h) / min(w, h) > 5:
            continue
        a, b = max(0, y0 - 4), max(0, x0 - 4)
        window = labels[a:y1 + 4, b:x1 + 4]
        near = ndimage.binary_dilation(window == c["id"], iterations=3)
        if not (set(np.unique(window[near])) - {0, c["id"]}) & traced:
            out.append(c["id"])
    return out


def trace(folder):
    info = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))
    record, image, _ = ts.source_record(info["source_id"], ts.shared_root())
    labels, components, inventory = ts.ink_components(image, info["mask"])
    if inventory != info["inventory_sha256"]:
        raise SystemExit("Component inventory changed: " + info["source_id"])
    width, height = image.size
    ts.classify(components, width, height)
    gray = np.asarray(image.convert("L"))
    clean = float((gray > 215).mean() + (labels > 0).mean())
    left_out = text_like(components, width, height)
    chosen = eligible_by_rule(components, labels, left_out)
    delta = {"schema_version": 2, **{k: info[k] for k in ("source_id", "source_sha256", "frame", "mask", "inventory_sha256")},
             "exclude": [{"ids": sorted(left_out), "reason": "left out by scripts/auto_trace.py: text-like row or a low component beside one (caption, scale, arrow); may include small carving marks near the caption"}] if left_out else [],
             "merge": [], "eligible": chosen}
    (folder / "spec.json").write_text(json.dumps(delta) + "\n", encoding="utf8")
    built = subprocess.run([sys.executable, str(Path(__file__).with_name("trace_source.py")), "build", "--spec", str(folder / "spec.json"), "--out", str(folder / "build")], capture_output=True, text=True)
    if built.returncode != 0:
        return {"source_id": info["source_id"], "error": (built.stderr or built.stdout).strip().splitlines()[-1][:160]}, None
    guess = {c["id"]: c["guess"] for c in components}
    colour = np.full((len(components) + 1, 3), (235, 120, 0), dtype=np.uint8)
    colour[0] = 255
    for c in components:
        if c["id"] in left_out:
            colour[c["id"]] = (120, 140, 230)
        elif guess[c["id"]] in ("edge", "small"):
            colour[c["id"]] = (200, 200, 200)
    colour[chosen] = (0, 150, 60)
    thumb = Image.fromarray(colour[labels])
    thumb.thumbnail((760, 560))
    (folder / "note.txt").write_text("Eligibility by rule (substantial separate ink component); the plate was accepted as a whole on a QA sheet, paths were not reviewed one by one.\n", encoding="utf8")
    row = {"source_id": info["source_id"], "site": record["site"], "paths": json.loads(built.stdout.strip().splitlines()[-1])["paths"], "eligible": len(chosen),
           "left_out_text": len(left_out), "clean": round(clean, 3), "folder": str(folder)}
    return row, thumb


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rows, thumbs = [], []
    for folder in (Path(p) for p in sys.argv[2:]):
        row, thumb = trace(folder)
        rows.append(row)
        if thumb is not None:
            thumbs.append((row, thumb))
    for start in range(0, len(thumbs), 6):
        sheet = Image.new("RGB", (2 * 770, 3 * 600), "white")
        pen = ImageDraw.Draw(sheet)
        for k, (row, thumb) in enumerate(thumbs[start:start + 6]):
            x, y = (k % 2) * 770, (k // 2) * 600
            sheet.paste(thumb, (x + 5, y + 30))
            pen.text((x + 5, y + 4), f"{start + k + 1}. {row['source_id']} · {row['paths']} paths · {row['eligible']} eligible (green) · text left out {row['left_out_text']} (blue) · clean {row['clean']}", fill="black")
        sheet.save(out / f"qa-{start // 6 + 1:02d}.jpg", quality=85)
    (out / "auto.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    for i, r in enumerate(rows, 1):
        print(i, json.dumps({k: v for k, v in r.items() if k != "folder"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
