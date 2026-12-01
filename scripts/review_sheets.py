"""Render review sheets of a candidate SVG over its source image, for source-based review.

Reviewers judge each traced path against the original, never from its silhouette alone.
This writes an overview, contact sheets with one enlarged crop per path, and paths.json.
Needs Pillow; the catalogue environment does not ship it, so run it with an interpreter that does.

    python scripts/review_sheets.py --source <original image> --svg <candidate.svg> --out <directory>
"""
import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.ingest import TOKEN, candidate_paths, path_geometry  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
CELL, COLUMNS, ROWS = 384, 4, 3


def subpaths(d):
    """Vertex lists of an absolute M/L/H/V/Z path that path_geometry has already accepted."""
    out, x, y, command, pos = [], 0.0, 0.0, None, 0
    values = []
    while pos < len(d):
        m = TOKEN.match(d, pos)
        values.append(m.group(1) or float(m.group(2)))
        pos = m.end()
    i = 0
    while i < len(values):
        v = values[i]
        if isinstance(v, str):
            command, i = v, i + 1
            continue
        if command in ("M", "L"):
            x, y, i = v, values[i + 1], i + 2
            if command == "M":
                out.append([])
                command = "L"
        elif command == "H":
            x, i = v, i + 1
        else:
            y, i = v, i + 1
        out[-1].append((x, y))
    return out


def outline(draw, polygons, scale, dx, dy, colour, width):
    for p in polygons:
        points = [((x - dx) * scale, (y - dy) * scale) for x, y in p]
        draw.line(points + points[:1], fill=colour, width=width, joint="curve")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--svg", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    box, paths = candidate_paths(args.svg.read_bytes())
    image = Image.open(args.source).convert("RGB")
    if [0, 0, *image.size] != box:
        raise SystemExit(f"Source image is {image.size}, candidate frame is {box[2:]}: not the native frame")
    args.out.mkdir(parents=True, exist_ok=True)
    records = []
    for index, (name, p) in enumerate(sorted(paths.items()), 1):
        measured = path_geometry(p["d"])
        left, top, right, bottom = measured["bounds"]
        records.append({"index": index, "path_id": name, "bounds": [left, top, right, bottom], "width": right - left, "height": bottom - top,
                        "area_px": round(measured["area"], 1), "subpaths": measured["subpaths"], "vertices": measured["vertices"],
                        "polygons": subpaths(p["d"])})
    scale = min(1.0, 2400 / max(image.size))
    overview = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    draw = ImageDraw.Draw(overview)
    palette = [(220, 30, 30), (20, 110, 230), (0, 150, 70), (200, 0, 180), (230, 120, 0)]
    for r in records:
        colour = palette[r["index"] % len(palette)]
        outline(draw, r["polygons"], scale, 0, 0, colour, 2)
        draw.text((r["bounds"][0] * scale + 2, max(0, r["bounds"][1] * scale - 11)), str(r["index"]), fill=colour)
    overview.save(args.out / "overview.jpg", quality=88)
    sheets = []
    for start in range(0, len(records), COLUMNS * ROWS):
        chunk = records[start:start + COLUMNS * ROWS]
        sheet = Image.new("RGB", (COLUMNS * CELL, ROWS * (CELL + 18)), "white")
        pen = ImageDraw.Draw(sheet)
        for k, r in enumerate(chunk):
            left, top, right, bottom = r["bounds"]
            pad = max(24, 0.35 * max(right - left, bottom - top))
            x0, y0 = max(0, int(left - pad)), max(0, int(top - pad))
            x1, y1 = min(image.width, int(right + pad) + 1), min(image.height, int(bottom + pad) + 1)
            zoom = min(CELL / (x1 - x0), CELL / (y1 - y0), 6)
            crop = image.crop((x0, y0, x1, y1)).resize((max(1, round((x1 - x0) * zoom)), max(1, round((y1 - y0) * zoom))), Image.LANCZOS if zoom < 1 else Image.NEAREST)
            outline(ImageDraw.Draw(crop), r["polygons"], zoom, x0, y0, (230, 20, 20), 2)
            cx, cy = (k % COLUMNS) * CELL, (k // COLUMNS) * (CELL + 18)
            sheet.paste(crop, (cx, cy + 18))
            pen.text((cx + 3, cy + 3), f"#{r['index']} {r['path_id']}"[:62], fill="black")
        name = f"sheet-{start // (COLUMNS * ROWS) + 1:03d}.jpg"
        sheet.save(args.out / name, quality=88)
        sheets.append({"file": name, "indexes": [r["index"] for r in chunk]})
    for r in records:
        del r["polygons"]
    (args.out / "paths.json").write_text(json.dumps({"frame": box[2:], "overview_scale": scale, "paths": records, "sheets": sheets}, indent=1) + "\n", encoding="utf8")
    print(json.dumps({"paths": len(records), "sheets": len(sheets), "overview": str(args.out / "overview.jpg")}))


if __name__ == "__main__":
    main()
