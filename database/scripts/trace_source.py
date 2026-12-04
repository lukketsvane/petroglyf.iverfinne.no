"""Spec-driven, pixel-exact tracing of one black-and-white source plate.

Decisions live in a small JSON spec (thresholds, excluded annotation ink, groups of ink components);
the geometry is derived from the original image and is exact: every path reproduces its mask pixel for pixel.

    inspect    verify the original, list ink components, write numbered images to decide from
    build      apply a spec: candidate.svg in native coordinates, scene.json, verify.json, residual and review sheets
    roundtrip  rasterise a Figma export of the candidate and compare it with the traced masks

Needs numpy, scipy and Pillow. Works for ink tracings and plates, not for rubbings or photographs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research.ingest import TOKEN, candidate_paths, path_geometry  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
INK = "#171717"


def shared_root():
    common = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()
    return Path(common).resolve().parent / "database"


def source_record(source_id, root):
    """Exact source identity: catalogue row, verified original bytes and native frame."""
    with sqlite3.connect((root / "data/catalog.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("""SELECT s.sha256,s.raw_path,s.site,s.country,s.source_url,s.rights_holder,s.licence,s.media_type,f.width_px,f.height_px
            FROM sources s LEFT JOIN source_frames f USING(source_id) WHERE s.source_id=? AND s.quarantined=0""", (source_id,)).fetchone()
    if not row or not row[1]:
        raise SystemExit("Unknown source, quarantined source or no original on record: " + source_id)
    path = root / "helleristninger" / row[1]
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row[0]:
        raise SystemExit("Original file is missing or does not match the catalogue checksum: " + source_id)
    image = Image.open(path).convert("RGB")
    if row[8] is not None and image.size != (row[8], row[9]):
        raise SystemExit(f"Image is {image.size} but the catalogue frame is {(row[8], row[9])}")
    keys = ("source_sha256", "raw_path", "site", "country", "source_url", "rights_holder", "licence", "media_type")
    return {"source_id": source_id, **dict(zip(keys, row)), "frame": list(image.size), "has_catalogue_frame": row[8] is not None}, image, path


def ink_components(image, mask):
    """Label dark, neutral ink with 8-connectivity. Component numbers depend on these exact settings."""
    rgb = np.asarray(image, dtype=np.int16)
    gray = np.asarray(image.convert("L"))
    ink = gray < mask["gray_lt"]
    if mask.get("spread_lt") is not None:
        ink &= (rgb.max(axis=2) - rgb.min(axis=2)) < mask["spread_lt"]
    labels, count = ndimage.label(ink, structure=np.ones((3, 3), dtype=bool))
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    small = np.flatnonzero(sizes < mask["min_component_px"])
    labels[np.isin(labels, small[small > 0])] = 0
    labels, count = ndimage.label(labels > 0, structure=np.ones((3, 3), dtype=bool))
    boxes = ndimage.find_objects(labels)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    components = [{"id": i, "bbox": [boxes[i - 1][1].start, boxes[i - 1][0].start, boxes[i - 1][1].stop, boxes[i - 1][0].stop], "pixels": int(sizes[i])} for i in range(1, count + 1)]
    inventory = hashlib.sha256(json.dumps([[c["id"], c["bbox"], c["pixels"]] for c in components], separators=(",", ":")).encode()).hexdigest()
    return labels, components, inventory


def exact_path(mask, dx, dy):
    """Boundary of a binary mask as closed axis-aligned loops; even-odd filling restores the mask exactly."""
    m = np.pad(mask, 1)
    edges = {}

    def add(xs, ys, xe, ye):
        for a, b, c, d in zip(xs.tolist(), ys.tolist(), xe.tolist(), ye.tolist()):
            edges.setdefault((a, b), []).append((c, d))

    r, c = np.nonzero(m[1:-1, 1:-1] & ~m[:-2, 1:-1])
    add(c, r, c + 1, r)
    r, c = np.nonzero(m[1:-1, 1:-1] & ~m[1:-1, 2:])
    add(c + 1, r, c + 1, r + 1)
    r, c = np.nonzero(m[1:-1, 1:-1] & ~m[2:, 1:-1])
    add(c + 1, r + 1, c, r + 1)
    r, c = np.nonzero(m[1:-1, 1:-1] & ~m[1:-1, :-2])
    add(c, r + 1, c, r)
    parts = []
    while edges:
        start = next(iter(edges))
        loop, here = [start], start
        while True:
            targets = edges[here]
            there = targets.pop()
            if not targets:
                del edges[here]
            if there == start:
                break
            loop.append(there)
            here = there
        corners = [p for k, p in enumerate(loop) if (loop[k - 1][0] == p[0]) != (p[0] == loop[(k + 1) % len(loop)][0])]
        x, y = corners[0]
        text = [f"M{x + dx} {y + dy}"]
        # Figma writes the closing segment explicitly; doing the same keeps this file identical to its export.
        for nx, ny in corners[1:] + corners[:1]:
            text.append(f"H{nx + dx}" if ny == y else f"V{ny + dy}")
            x, y = nx, ny
        parts.append("".join(text) + "Z")
    return "".join(parts)


def polygons(d):
    out, x, y, command, pos, values = [], 0.0, 0.0, None, 0, []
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


def rasterize(d, width, height):
    """Even-odd fill sampled at pixel centres, with the bounding box of the path."""
    path_geometry(d)
    loops = polygons(d)
    xs = [p[0] for loop in loops for p in loop]
    ys = [p[1] for loop in loops for p in loop]
    x0, y0 = max(0, int(np.floor(min(xs)))), max(0, int(np.floor(min(ys))))
    x1, y1 = min(width, int(np.ceil(max(xs)))), min(height, int(np.ceil(max(ys))))
    vertical = [(ax, ay, by) for loop in loops for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]) if ax == bx and ay != by]
    if all(ax == bx or ay == by for loop in loops for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1])):
        crossings = np.zeros((max(0, y1 - y0) + 1, max(0, x1 - x0) + 1), dtype=bool)
        if vertical:
            edges = np.asarray(vertical, dtype=float)
            starts = np.clip(np.ceil(np.minimum(edges[:, 1], edges[:, 2]) - .5).astype(np.int64), y0, y1) - y0
            ends = np.clip(np.ceil(np.maximum(edges[:, 1], edges[:, 2]) - .5).astype(np.int64), y0, y1) - y0
            columns = np.clip(np.ceil(edges[:, 0] - .5).astype(np.int64) - x0, 0, crossings.shape[1] - 1)
            np.bitwise_xor.at(crossings, (starts, columns), True)
            np.bitwise_xor.at(crossings, (ends, columns), True)
        return np.bitwise_xor.accumulate(np.bitwise_xor.accumulate(crossings[:-1], axis=0), axis=1)[:, :-1], (x0, y0, x1, y1)
    crossings = np.zeros((max(0, y1 - y0), max(0, x1 - x0) + 1), dtype=np.int32)
    for loop in loops:
        for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]):
            if ay == by:
                continue
            low, high = (ay, by) if ay < by else (by, ay)
            rows = np.arange(max(y0, int(np.ceil(low - 0.5))), min(y1, int(np.ceil(high - 0.5))))
            if not len(rows):
                continue
            at = ax + (rows + 0.5 - ay) * (bx - ax) / (by - ay)
            columns = np.clip(np.ceil(at - 0.5).astype(np.int64) - x0, 0, crossings.shape[1] - 1)
            np.add.at(crossings, (rows - y0, columns), 1)
    return (np.cumsum(crossings, axis=1)[:, :-1] % 2).astype(bool), (x0, y0, x1, y1)


def numbered_images(image, labels, components, out, excluded=()):
    """An overview and enlarged, overlapping tiles with every ink component tinted and numbered."""
    rng = np.random.default_rng(7)
    palette = rng.integers(40, 215, size=(len(components) + 1, 3), dtype=np.uint8)
    palette[0] = 255
    for i in excluded:
        palette[i] = (150, 150, 150)
    tinted = Image.fromarray(palette[labels])
    width, height = image.size
    scale = min(1.0, 2400 / max(width, height))
    overview = tinted.resize((round(width * scale), round(height * scale)), Image.LANCZOS)
    pen = ImageDraw.Draw(overview)
    for c in components:
        pen.text((c["bbox"][0] * scale, max(0, c["bbox"][1] * scale - 10)), str(c["id"]), fill="black")
    overview.save(out / "numbered.jpg", quality=88)
    image.resize(overview.size, Image.LANCZOS).save(out / "source.jpg", quality=88)
    # Enlarged tiles: the tinted components over the source, each id on a white label, readable also on small plates.
    columns, rows = min(3, max(1, -(-width // 900))), min(3, max(1, -(-height // 700)))
    step_x, step_y, overlap = -(-width // columns), -(-height // rows), 30
    zoom = max(1.0, min(4.0, 1500 / (step_x + overlap)))
    font = ImageFont.load_default(size=15)
    tiles = []
    for row in range(rows):
        for column in range(columns):
            x0, y0 = max(0, column * step_x - overlap), max(0, row * step_y - overlap)
            x1, y1 = min(width, (column + 1) * step_x + overlap), min(height, (row + 1) * step_y + overlap)
            inside = [c for c in components if c["bbox"][0] < x1 and c["bbox"][2] > x0 and c["bbox"][1] < y1 and c["bbox"][3] > y0]
            if not inside:
                continue
            box = (x0, y0, x1, y1)
            tile = Image.blend(image.crop(box), tinted.crop(box), 0.6).resize((round((x1 - x0) * zoom), round((y1 - y0) * zoom)), Image.NEAREST if zoom >= 2 else Image.LANCZOS)
            pen = ImageDraw.Draw(tile)
            for c in inside:
                cx, cy = (max(c["bbox"][0], x0) - x0) * zoom, (max(c["bbox"][1], y0) - y0) * zoom
                label = str(c["id"])
                left, top = max(0, cx - 2), max(0, cy - 17)
                pen.rectangle((left, top, left + 9 * len(label) + 4, top + 16), fill="white", outline=tuple(int(v) for v in palette[c["id"]]))
                pen.text((left + 2, top), label, fill="black", font=font)
            name = f"tile-r{row + 1}-c{column + 1}.jpg"
            tile.save(out / name, quality=90)
            tiles.append({"file": name, "source_box": [x0, y0, x1, y1], "zoom": round(zoom, 3), "components": [c["id"] for c in inside]})
    return {"overview_scale": scale, "tiles": tiles}


def classify(components, width, height):
    """A first guess per component, so a tracer only has to name the exceptions."""
    for c in components:
        x0, y0, x1, y1 = c["bbox"]
        w, h = x1 - x0, y1 - y0
        if x0 <= 2 or y0 <= 2 or x1 >= width - 2 or y1 >= height - 2 or (max(w, h) > 0.5 * max(width, height) and min(w, h) < 12):
            c["guess"] = "edge"
        elif c["pixels"] < 60 or max(w, h) < 14:
            c["guess"] = "small"
        elif c["pixels"] / (w * h) > 0.55 and max(w, h) < 0.04 * max(width, height) + 20 and max(w, h) / min(w, h) < 1.7:
            c["guess"] = "dot"
        else:
            c["guess"] = "figure"
    return components


def expand(delta, components, width, height):
    """A short decision file (schema_version 2) names only exceptions and what the tracer asserts; this makes the full spec."""
    guess = {c["id"]: c["guess"] for c in classify(components, width, height)}
    excluded = {i: e["reason"] for e in delta.get("exclude", []) for i in e["ids"]}
    merged = {}
    for group in delta.get("merge", []):
        for i in group:
            if i in merged or i in excluded or i not in guess:
                raise SystemExit(f"Component {i} is unknown, joined twice or also excluded")
            merged[i] = group[0]
    asserted = set(delta.get("eligible", []))
    groups, unassigned, decisions = [], [], {}
    for first in sorted(set(merged.values())):
        ids = sorted(i for i, f in merged.items() if f == first)
        groups.append({"name": f"g{first}", "components": ids, "note": "kept or joined by the tracer as one figure"})
        decisions[f"g{first}"] = bool(asserted & set(ids))
    for i in sorted(guess):
        if i in excluded or i in merged:
            continue
        if guess[i] == "figure":
            groups.append({"name": f"c{i}", "components": [i], "note": ""})
            decisions[f"c{i}"] = i in asserted
        elif guess[i] == "dot":
            groups.append({"name": f"dot-{i}", "components": [i], "note": "round mark"})
            decisions[f"dot-{i}"] = False
        else:
            unassigned.append({"component": i, "reason": "touches the image edge or is a long thin line" if guess[i] == "edge" else "below the size threshold"})
    bad = asserted - {i for g in groups if not g["name"].startswith("dot-") for i in g["components"]}
    if bad:
        raise SystemExit("Only figure components or joined groups can be eligible: " + str(sorted(bad)))
    reasons = sorted(set(excluded.values()))
    spec = {"schema_version": 1, **{k: delta[k] for k in ("source_id", "source_sha256", "frame", "mask", "inventory_sha256")},
            "exclusions": [{"components": sorted(i for i, r in excluded.items() if r == reason), "reason": reason} for reason in reasons],
            "groups": groups, "unassigned": unassigned}
    return spec, decisions


def inspect(args):
    root = shared_root()
    record, image, _ = source_record(args.source_id, root)
    mask = {"gray_lt": args.gray_lt, "spread_lt": args.spread_lt, "min_component_px": args.min_px}
    labels, components, inventory = ink_components(image, mask)
    classify(components, *image.size)
    args.out.mkdir(parents=True, exist_ok=True)
    extra = numbered_images(image, labels, components, args.out)
    (args.out / "figures.txt").write_text("id guess x0,y0 widthxheight pixels\n" + "\n".join(
        f"{c['id']} {c['guess']} {c['bbox'][0]},{c['bbox'][1]} {c['bbox'][2] - c['bbox'][0]}x{c['bbox'][3] - c['bbox'][1]} {c['pixels']}" for c in components if c["guess"] != "small") + "\n", encoding="utf8")
    (args.out / "components.json").write_text(json.dumps({**record, "mask": mask, "inventory_sha256": inventory, "components": components, **extra}, indent=1) + "\n", encoding="utf8")
    print(json.dumps({**record, "mask": mask, "components": len(components), "inventory_sha256": inventory, "tiles": len(extra["tiles"]), "out": str(args.out)}, ensure_ascii=False))


def load_spec(path, record, components, inventory):
    spec, decisions = json.loads(Path(path).read_text(encoding="utf8")), None
    if spec.get("schema_version") == 2:
        spec, decisions = expand(spec, components, *record["frame"])
    keys = {"schema_version", "source_id", "source_sha256", "frame", "mask", "inventory_sha256", "exclusions", "groups", "unassigned"}
    if set(spec) != keys or spec["schema_version"] != 1:
        raise SystemExit("Spec needs exactly these fields: " + ", ".join(sorted(keys)))
    if (spec["source_id"], spec["source_sha256"], spec["frame"]) != (record["source_id"], record["source_sha256"], record["frame"]) or spec["inventory_sha256"] != inventory:
        raise SystemExit("Spec does not match this source or its component inventory; run inspect again with the spec's mask settings")
    by_id = {c["id"]: c for c in components}
    excluded = {}
    for e in spec["exclusions"]:
        if not str(e.get("reason", "")).strip():
            raise SystemExit("Every exclusion needs a reason")
        ids = set(e.get("components", []))
        if "rect" in e:
            x0, y0, x1, y1 = e["rect"]
            ids |= {c["id"] for c in components if c["bbox"][0] >= x0 and c["bbox"][1] >= y0 and c["bbox"][2] <= x1 and c["bbox"][3] <= y1}
        for i in ids:
            excluded[i] = e["reason"]
    used, names = {}, set()
    for g in spec["groups"]:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(g.get("name", ""))) or g["name"] in names or not g.get("components"):
            raise SystemExit("Group names must be unique lower-case slugs and groups must list components: " + str(g.get("name")))
        names.add(g["name"])
        for i in g["components"]:
            if i not in by_id or i in used or i in excluded:
                raise SystemExit(f"Component {i} is unknown, excluded or used twice (group {g['name']})")
            used[i] = g["name"]
    unassigned = {u["component"]: u.get("reason", "") for u in spec["unassigned"]}
    missing = set(by_id) - set(used) - set(excluded) - set(unassigned)
    if missing or set(unassigned) & (set(used) | set(excluded)) or not all(str(r).strip() for r in unassigned.values()):
        raise SystemExit("Every component must be grouped, excluded or listed as unassigned with a reason; unaccounted: " + str(sorted(missing)[:40]))
    return spec, excluded, unassigned, decisions


def build(args):
    root = shared_root()
    spec_file = Path(args.spec)
    header = json.loads(spec_file.read_text(encoding="utf8"))
    record, image, _ = source_record(header["source_id"], root)
    labels, components, inventory = ink_components(image, header["mask"])
    spec, excluded, unassigned, decisions = load_spec(spec_file, record, components, inventory)
    width, height = record["frame"]
    slug = re.sub(r"[^a-z0-9]+", "-", record["source_id"].lower()).strip("-")
    args.out.mkdir(parents=True, exist_ok=True)
    paths, elements, union = [], [], np.zeros((height, width), dtype=bool)
    bounds = {c["id"]: c["bbox"] for c in components}
    for g in spec["groups"]:
        boxes = [bounds[i] for i in g["components"]]
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        target = np.isin(labels[y0:y1, x0:x1], g["components"])
        d = exact_path(target, x0, y0)
        drawn, (bx0, by0, bx1, by1) = rasterize(d, width, height)
        if (bx0, by0, bx1, by1) != (x0, y0, x1, y1) or not np.array_equal(drawn, target):
            raise SystemExit("Traced path does not reproduce its mask: " + g["name"])
        name = f"new-{slug}-{g['name']}"
        paths.append(f'<path id="{name}" d="{d}" fill-rule="evenodd" clip-rule="evenodd" fill="{INK}"/>')
        elements.append({"path_id": name, "components": g["components"], "pixels": int(target.sum()), "bounds": [x0, y0, x1, y1], "note": g.get("note", ""), "path_sha256": hashlib.sha256(d.encode()).hexdigest()})
        union[y0:y1, x0:x1] |= target
    svg = (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">\n'
           f'<g id="CANDIDATE | {record["source_id"]}">\n' + "\n".join(paths) + "\n</g>\n</svg>\n").encode("ascii")
    (args.out / "candidate.svg").write_bytes(svg)
    candidate_paths(svg)
    ink = labels > 0
    residual = np.asarray(image).copy()
    residual[ink & ~union] = (235, 120, 0)
    residual[union] = (30, 90, 220)
    Image.fromarray(residual).resize((round(width * min(1.0, 2400 / max(width, height))), round(height * min(1.0, 2400 / max(width, height)))), Image.LANCZOS).save(args.out / "residual.jpg", quality=88)
    np.save(args.out / "labels.npy", labels.astype(np.int32))
    verify = {"paths": len(elements), "path_mask_differing_pixels": 0, "composition_pixels": int(union.sum()), "ink_pixels": int(ink.sum()),
              "excluded_components": len(excluded), "unassigned_components": len(unassigned), "unassigned_pixels": int(np.isin(labels, list(unassigned)).sum()),
              "candidate_svg_sha256": hashlib.sha256(svg).hexdigest(), "candidate_svg_bytes": len(svg)}
    scene = {**record, "spec": spec_file.name, "mask": spec["mask"], "inventory_sha256": inventory, "method": "Pixel-exact contours of reviewer-selected ink components; spec-driven, scripts/trace_source.py",
             "elements": elements, "exclusions": [{"component": i, "reason": r} for i, r in sorted(excluded.items())],
             "unassigned": [{"component": i, "reason": r} for i, r in sorted(unassigned.items())], "verify": verify}
    (args.out / "scene.json").write_text(json.dumps(scene, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    (args.out / "verify.json").write_text(json.dumps(verify, indent=1) + "\n", encoding="utf8")
    if decisions is not None:
        told = lambda name: ("eligible", "asserted by the tracer as one complete, separate figure") if decisions[name] else ("withheld", "round mark" if name.startswith("dot-") else "not asserted as one complete, separate figure")
        (args.out / "decisions.json").write_text(json.dumps({f"new-{slug}-{g['name']}": dict(zip(("decision", "reason"), told(g["name"]))) for g in spec["groups"]}, indent=1) + "\n", encoding="utf8")
    sheets = subprocess.run([sys.executable, str(ROOT / "scripts/review_sheets.py"), "--source", str(root / "helleristninger" / record["raw_path"]), "--svg", str(args.out / "candidate.svg"), "--out", str(args.out / "review")], capture_output=True, text=True)
    print(json.dumps({"source_id": record["source_id"], **verify, "review_sheets": sheets.returncode == 0, "out": str(args.out)}))


def roundtrip(args):
    scene = json.loads((args.build / "scene.json").read_text(encoding="utf8"))
    labels = np.load(args.build / "labels.npy")
    width, height = scene["frame"]
    box, exported = candidate_paths(Path(args.svg).read_bytes())
    expected = {e["path_id"]: e for e in scene["elements"]}
    result = {"export_sha256": hashlib.sha256(Path(args.svg).read_bytes()).hexdigest(), "frame_matches": box == [0, 0, width, height],
              "missing_ids": sorted(set(expected) - set(exported)), "extra_ids": sorted(set(exported) - set(expected)), "paths": {}}
    if labels.shape != (height, width):
        raise SystemExit("Stored label dimensions do not match the native frame")
    sizes = np.bincount(labels.ravel())
    total = 0
    for name in sorted(set(expected) & set(exported)):
        drawn, (x0, y0, x1, y1) = rasterize(exported[name]["d"], width, height)
        ids = expected[name]["components"]
        target = np.isin(labels[y0:y1, x0:x1], ids)
        expected_pixels = sum(int(sizes[i]) for i in set(ids) if 0 <= i < len(sizes))
        differing = int(np.count_nonzero(drawn != target)) + expected_pixels - int(target.sum())
        result["paths"][name] = differing
        total += differing
    result["roundtrip_differing_pixels"] = total
    result["verified"] = result["frame_matches"] and not result["missing_ids"] and not result["extra_ids"] and total == 0
    (args.build / "figma-roundtrip.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf8")
    print(json.dumps({k: v for k, v in result.items() if k != "paths"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("--source-id", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--gray-lt", type=int, default=145)
    p.add_argument("--spread-lt", type=int, default=60)
    p.add_argument("--min-px", type=int, default=20)
    p = sub.add_parser("build")
    p.add_argument("--spec", required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("roundtrip")
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--svg", required=True)
    args = parser.parse_args()
    {"inspect": inspect, "build": build, "roundtrip": roundtrip}[args.command](args)


if __name__ == "__main__":
    main()
