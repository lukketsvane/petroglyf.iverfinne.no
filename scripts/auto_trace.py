"""Trace clean black-and-white plates without an agent in the loop.

Probable text rows, page frames and rulers are excluded without expanding into nearby ink.
Eligibility is provisional until source review confirms each motif and exclusion.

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


def glyph_like(c, width, height):
    x0, y0, x1, y1 = c["bbox"]
    w, h = x1 - x0, y1 - y0
    return (c["guess"] not in ("dot", "edge") and 5 <= h <= .0125 * max(width, height) + 8
            and .12 * h <= w <= 1.4 * h and .1 <= c["pixels"] / (w * h) <= .85)


def text_like(components, width, height):
    glyphs = [c for c in components if glyph_like(c, width, height)]
    parent = {c["id"]: c["id"] for c in glyphs}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for k, a in enumerate(glyphs):
        ax0, ay0, ax1, ay1 = a["bbox"]
        ha = ay1 - ay0
        for b in glyphs[k + 1:]:
            bx0, by0, bx1, by1 = b["bbox"]
            hb = by1 - by0
            gap = max(ax0 - bx1, bx0 - ax1)
            if (0 <= gap <= .85 * max(ha, hb) and .67 <= ha / hb <= 1.5
                    and abs(ay1 - by1) <= .25 * max(ha, hb)):
                parent[find(a["id"])] = find(b["id"])
    rows = {}
    for c in glyphs:
        rows.setdefault(find(c["id"]), []).append(c)
    out = set()
    for members in rows.values():
        if len(members) < 3:
            continue
        baseline = np.median([c["bbox"][3] for c in members])
        glyph = np.median([c["bbox"][3] - c["bbox"][1] for c in members])
        if all(abs(c["bbox"][3] - baseline) <= .25 * glyph for c in members):
            out.update(c["id"] for c in members)
    return out


def structural_annotations(components, labels, width, height):
    out = set()
    for c in components:
        x0, y0, x1, y1 = c["bbox"]
        w, h = x1 - x0, y1 - y0
        if min(x0/width, y0/height, (width-x1)/width, (height-y1)/height) > .06:
            continue
        ratio = max(w,h) / min(w,h)
        fill = c["pixels"] / (w*h)
        frame = w >= .35*width and h >= .25*height and fill <= .035
        ruler = ratio >= 10 and max(w,h) >= .08*max(width,height)
        if not (frame or ruler):
            continue
        mask = labels[y0:y1,x0:x1] == c["id"]
        row = mask.sum(axis=1).max()/w
        col = mask.sum(axis=0).max()/h
        if frame and row >= .55 and col >= .8:
            out.add(c["id"])
        elif ruler:
            coverage = mask.any(axis=0 if w>=h else 1).mean()
            straight = row if w>=h else col
            if coverage >= .95 and (straight >= .85 or (ratio >= 15 and fill <= .35)):
                out.add(c["id"])
    return out


def thin_line_plate(components, labels, ids):
    """Plate drawn in thin lines (outline figures, cracks, dashes): most candidates are mostly boundary pixels."""
    edges = []
    for c in components:
        if c["id"] in ids:
            x0, y0, x1, y1 = c["bbox"]
            mask = labels[y0:y1, x0:x1] == c["id"]
            edges.append((mask & ~ndimage.binary_erosion(mask)).sum() / c["pixels"])
    return bool(edges) and float(np.median(edges)) > .15


def isolated_figures(components, labels, left_out):
    """Substantial figure components that keep three pixels of clear paper to every other traced component."""
    traced = {c["id"] for c in components if c["id"] not in left_out and c["guess"] in ("figure", "dot")}
    out = []
    for c in components:
        x0, y0, x1, y1 = c["bbox"]
        w, h = x1 - x0, y1 - y0
        if c["id"] not in traced or c["guess"] != "figure" or glyph_like(c, labels.shape[1], labels.shape[0]) or c["pixels"] < 250 or min(w, h) < 18 or max(w, h) / min(w, h) > 5:
            continue
        a, b = max(0, y0 - 4), max(0, x0 - 4)
        window = labels[a:y1 + 4, b:x1 + 4]
        near = ndimage.binary_dilation(window == c["id"], iterations=3)
        if not (set(np.unique(window[near])) - {0, c["id"]}) & traced:
            out.append(c["id"])
    return out


def eligible_by_rule(components, labels, left_out):
    """Large, not too sparse isolated figures; none on a thin-line plate."""
    ids = set(isolated_figures(components, labels, left_out))
    if thin_line_plate(components, labels, ids):
        return []
    return [c["id"] for c in components if c["id"] in ids and c["pixels"] >= .00035 * labels.size
            and c["pixels"] >= .12 * (c["bbox"][2] - c["bbox"][0]) * (c["bbox"][3] - c["bbox"][1])]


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
    text_rows = text_like(components, width, height)
    structures = structural_annotations(components, labels, width, height)
    left_out = text_rows | structures
    chosen = eligible_by_rule(components, labels, left_out)
    delta = {"schema_version": 2, **{k: info[k] for k in ("source_id", "source_sha256", "frame", "mask", "inventory_sha256")},
             "exclude": [{"ids": sorted(ids), "reason": reason} for ids, reason in ((text_rows-structures, "Probable printed glyph row; verify against source"), (structures, "Probable page frame or scale bar; verify against source")) if ids],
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
    (folder / "note.txt").write_text("Provisional eligibility by rule. Verify annotations, complete motifs and grouping against the actual plate before acceptance.\n", encoding="utf8")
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
