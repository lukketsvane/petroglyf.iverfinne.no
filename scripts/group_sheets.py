"""Contact sheets of candidate figure groups (groups.json) on thin-line plates.

    python group_sheets.py cal <labels json> <batch dir> <out dir> <key json> [workers]   # hand-labelled groups, mixed and blind
    python group_sheets.py plates <out dir> <workers> <plate folder | @file>...   # every candidate of each plate

<labels json> maps "<plate folder name>/<group key>" to 1 or 0; the labels go to <key json> only. GROUP_ONLY names a json
list of "<plate folder name>/<group key>" that restricts `plates` to those candidates. In a cell the candidate's strokes
are dark green, strokes of other candidates light green, other ink orange and ink left out as text or annotation blue.
Thin strokes are thickened to stay visible at cell size. Needs numpy, scipy and Pillow.
"""
import json
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import group_strokes  # noqa: E402

CELL, COLS, ROWS = 300, 5, 5
COLOURS = np.array([(255, 255, 255), (40, 100, 230), (240, 140, 0), (150, 215, 150), (0, 130, 40)], dtype=np.uint8)


def key_of(c):
    return f"g{c['ids'][0]}-{len(c['ids'])}"


def cells(folder, wanted=None):
    """{group key: CELL x CELL RGB array} for the wanted candidates of one plate (all when wanted is None)."""
    folder = Path(folder)
    found = json.loads((folder / "groups.json").read_text(encoding="utf8"))["candidates"]
    info, image, labels, components, left_out = group_strokes.load(folder)
    kind = np.full(labels.max() + 1, 2, dtype=np.uint8)
    kind[0] = 0
    kind[list(left_out)] = 1
    for c in found:
        kind[c["ids"]] = 3
    height, width = labels.shape
    out = {}
    for c in found:
        if wanted is not None and key_of(c) not in wanted:
            continue
        x0, y0, x1, y1 = c["bbox"]
        side = int(max(x1 - x0, y1 - y0, max(width, height) / 40) * 1.7)
        left, top = (x0 + x1 - side) // 2, (y0 + y1 - side) // 2
        crop = np.zeros((side, side), dtype=np.int32)
        sx, sy, ex, ey = max(left, 0), max(top, 0), min(left + side, width), min(top + side, height)
        crop[sy - top:ey - top, sx - left:ex - left] = labels[sy:ey, sx:ex]
        colour = kind[crop]
        colour[np.isin(crop, c["ids"])] = 4
        grow = int(np.ceil(side / CELL))
        if grow > 1:
            colour = ndimage.maximum_filter(colour, size=grow)
        out[key_of(c)] = np.asarray(Image.fromarray(COLOURS[colour]).resize((CELL, CELL), Image.LANCZOS))
    plate = image.convert("L")
    plate.thumbnail((1568, 1568), Image.LANCZOS)
    return info["source_id"], out, plate


def sheet(pairs):
    """One sheet from [(number, cell array)]."""
    font = ImageFont.load_default(size=22)
    page = Image.new("RGB", (CELL * COLS, CELL * -(-len(pairs) // COLS)), "white")
    draw = ImageDraw.Draw(page)
    for n, (number, cell) in enumerate(pairs):
        x, y = n % COLS * CELL, n // COLS * CELL
        page.paste(Image.fromarray(cell), (x, y))
        draw.rectangle([x, y, x + CELL - 1, y + CELL - 1], outline=(120, 120, 120))
        draw.text((x + 4, y + 2), str(number), fill=(0, 0, 0), font=font, stroke_width=3, stroke_fill=(255, 255, 255))
    return page


def cal_job(job):
    folder, wanted = job
    try:
        return folder, cells(folder, set(wanted))[1], None
    except (Exception, SystemExit) as error:
        return folder, {}, f"{Path(folder).name}: {error}"[:160]


def plate_job(job):
    folder, out = Path(job[0]), Path(job[1])
    try:
        only = os.environ.get("GROUP_ONLY")
        wanted = {k.split("/")[1] for k in json.loads(Path(only).read_text(encoding="utf8")) if k.split("/")[0] == folder.name} if only else None
        source_id, found, plate = cells(folder, wanted)
        if not found:
            return folder.name, 0, None
        order = list(found)
        listing = []
        for start in range(0, len(order), COLS * ROWS):
            chunk = order[start:start + COLS * ROWS]
            name = f"{folder.name}-{len(listing) + 1:02d}.jpg"
            sheet([(start + n + 1, found[k]) for n, k in enumerate(chunk)]).save(out / name, quality=84)
            listing.append({"file": name, "ids": [start + n + 1 for n in range(len(chunk))]})
        plate.save(out / f"{folder.name}-plate.jpg", quality=80)
        (out / f"{folder.name}.ids.json").write_text(json.dumps({"plate": f"{folder.name}-plate.jpg", "sheets": listing, "keys": order,
                                                                  "folder": folder.as_posix(), "source_id": source_id}) + "\n", encoding="utf8")
        return folder.name, len(order), None
    except (Exception, SystemExit) as error:
        return folder.name, 0, f"{folder.name}: {error}"[:160]


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "cal":
        own, batch, out, key = json.loads(Path(sys.argv[2]).read_text(encoding="utf8")), Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5])
        workers = int(sys.argv[6]) if len(sys.argv) > 6 else 3
        out.mkdir(parents=True, exist_ok=True)
        by = {}
        for k in own:
            if (batch / k.split("/")[0] / "groups.json").exists():
                by.setdefault(str(batch / k.split("/")[0]), []).append(k.split("/")[1])
        got, errors = {}, []
        with ProcessPoolExecutor(workers) as executor:
            for folder, found, error in executor.map(cal_job, sorted(by.items())):
                for group, cell in found.items():
                    got[f"{Path(folder).name}/{group}"] = cell
                errors += [error] if error else []
        order = sorted(got)
        random.Random(20261202).shuffle(order)
        listing, keys = [], {}
        for start in range(0, len(order), COLS * ROWS):
            chunk = order[start:start + COLS * ROWS]
            name = f"groups-{len(listing) + 1:02d}"
            sheet([(start + n + 1, got[k]) for n, k in enumerate(chunk)]).save(out / f"{name}-01.jpg", quality=84)
            (out / f"{name}.ids.json").write_text(json.dumps({"plate": None, "sheets": [{"file": f"{name}-01.jpg", "ids": [start + n + 1 for n in range(len(chunk))]}]}) + "\n", encoding="utf8")
            keys[name] = {"labels": {str(start + n + 1): int(own[k]) for n, k in enumerate(chunk)}, "keys": {str(start + n + 1): k for n, k in enumerate(chunk)}}
            listing.append(name)
        key.write_text(json.dumps(keys), encoding="utf8")
        print(json.dumps({"groups": len(order), "kept": sum(own[k] for k in order), "sheets": len(listing), "missing": len(own) - len(order), "errors": errors[:3]}))
    else:
        out, workers = Path(sys.argv[2]), int(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        folders = []
        for arg in sys.argv[4:]:
            folders += Path(arg[1:]).read_text(encoding="utf8").split("\n") if arg.startswith("@") else [arg]
        jobs = [(f.strip(), str(out)) for f in folders if f.strip()]
        with ProcessPoolExecutor(workers) as executor:
            rows = list(executor.map(plate_job, jobs))
        print(json.dumps({"plates": len(rows), "with_candidates": sum(1 for r in rows if r[1]), "candidates": sum(r[1] for r in rows),
                          "errors": [r[2] for r in rows if r[2]][:3]}))
