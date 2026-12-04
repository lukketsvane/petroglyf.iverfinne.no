"""Contact sheets of the rule-eligible paths of traced plates, one cell per path with its surroundings.

Usage: python scripts/review_candidate_sheets.py <out dir> <source folder>...
Each folder holds spec.json and build/ (scene.json, decisions.json, labels.npy). In a cell the numbered path is
dark green, other rule-eligible paths light green, other traced ink orange and ink the spec leaves out blue.
Writes <out dir>/<folder name>-NN.jpg (42 cells, at most 1568 px) and prints one JSON summary line per plate.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CELL, COLS, ROWS = 222, 7, 6
# background, left out (blue), traced (orange), other eligible (light green), numbered path (green)
COLOURS = np.array([(255, 255, 255), (40, 100, 230), (240, 140, 0), (150, 215, 150), (0, 130, 40)], dtype=np.uint8)

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
font = ImageFont.load_default(size=18)
for folder in (Path(p) for p in sys.argv[2:]):
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    decisions = json.loads((folder / "build/decisions.json").read_text(encoding="utf8"))
    labels = np.load(folder / "build/labels.npy")
    kind = np.ones(labels.max() + 1, dtype=np.uint8)
    kind[0] = 0
    targets = []
    for e in scene["elements"]:
        eligible = decisions[e["path_id"]]["decision"] == "eligible"
        kind[e["components"]] = 3 if eligible else 2
        if eligible:
            targets.append(e)
    targets.sort(key=lambda e: min(e["components"]))
    height, width = labels.shape
    sheets = 0
    for start in range(0, len(targets), COLS * ROWS):
        chunk = targets[start:start + COLS * ROWS]
        sheet = Image.new("RGB", (CELL * COLS, CELL * -(-len(chunk) // COLS)), "white")
        draw = ImageDraw.Draw(sheet)
        for n, e in enumerate(chunk):
            x0, y0, x1, y1 = e["bounds"]
            side = int(max(x1 - x0, y1 - y0, max(width, height) / 40) * 1.7)
            left, top = (x0 + x1 - side) // 2, (y0 + y1 - side) // 2
            crop = np.zeros((side, side), dtype=np.int32)
            sx, sy, ex, ey = max(left, 0), max(top, 0), min(left + side, width), min(top + side, height)
            crop[sy - top:ey - top, sx - left:ex - left] = labels[sy:ey, sx:ex]
            colour = kind[crop]
            colour[np.isin(crop, e["components"])] = 4
            cell = Image.fromarray(COLOURS[colour]).resize((CELL, CELL), Image.LANCZOS)
            x, y = n % COLS * CELL, n // COLS * CELL
            sheet.paste(cell, (x, y))
            draw.rectangle([x, y, x + CELL - 1, y + CELL - 1], outline=(120, 120, 120))
            draw.text((x + 3, y + 1), str(min(e["components"])), fill=(0, 0, 0), font=font, stroke_width=3, stroke_fill=(255, 255, 255))
        sheets += 1
        sheet.save(out / f"{folder.name}-{sheets:02d}.jpg", quality=82)
    print(json.dumps({"folder": folder.name, "source_id": scene["source_id"], "eligible": len(targets), "sheets": sheets}))
