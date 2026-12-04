"""Group the strokes of thin-line plates into candidate figures, without a model.

    python group_strokes.py <ranked json> [workers]       # writes <plate folder>/groups.json for plates flagged thin_lines

Strokes closer than a gap, given in plate stroke widths, are joined. A group that grows past a plate-relative size or
member count is split again at a smaller gap, so crack networks and neighbouring figures are not swallowed. Solid shapes
and very large sparse line networks stay on their own. spec.json is not changed: `merge` in groups.json uses the schema 2
meaning (lists of component ids that become one path). Needs numpy, scipy and Pillow.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_trace as at  # noqa: E402

GAPS = (3.5, 2.0, 1.0)       # join distance in stroke widths, largest first
MAX_SIDE = .1                # largest group, as a share of the plate's long side
MAX_MEMBERS = 40


def stroke_width(labels):
    mask = labels > 0
    distance = ndimage.distance_transform_edt(mask)
    ridge = distance[mask & (distance >= ndimage.maximum_filter(distance, 3))]
    return max(1.0, 2 * float(np.median(ridge)) - 1) if ridge.size else 1.0


def gaps(labels, ids):
    """Clear distance between components whose Voronoi regions touch: {(a, b): pixels}."""
    kept = np.where(np.isin(labels, list(ids)), labels, 0)
    if not kept.any():
        return {}
    distance, (rows, cols) = ndimage.distance_transform_edt(kept == 0, return_indices=True)
    near = kept[rows, cols]
    found = []
    for a, b, da, db in ((near[:, :-1], near[:, 1:], distance[:, :-1], distance[:, 1:]),
                         (near[:-1], near[1:], distance[:-1], distance[1:])):
        edge = a != b
        found.append(np.stack([np.minimum(a[edge], b[edge]), np.maximum(a[edge], b[edge]), da[edge] + db[edge]]))
    table = np.concatenate(found, axis=1)
    table = table[:, np.lexsort((table[2], table[1], table[0]))]
    first = np.ones(table.shape[1], bool)
    first[1:] = (table[0, 1:] != table[0, :-1]) | (table[1, 1:] != table[1, :-1])
    return {(int(a), int(b)): float(d) for a, b, d in table[:, first].T}


def union(members, pairs, limit):
    parent = {i: i for i in members}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for (a, b), gap in pairs.items():
        if gap <= limit and a in parent and b in parent:
            parent[find(a)] = find(b)
    out = {}
    for i in members:
        out.setdefault(find(i), []).append(i)
    return list(out.values())


def box(boxes, members):
    b = np.array([boxes[i] for i in members])
    return [int(b[:, 0].min()), int(b[:, 1].min()), int(b[:, 2].max()), int(b[:, 3].max())]


def group(components, labels, left_out, gap_widths=GAPS, max_side=MAX_SIDE, max_members=MAX_MEMBERS):
    """Groups of component ids (singletons included) and the plate stroke width."""
    long_side = max(labels.shape)
    step = max(1, int(np.ceil(long_side / 6000)))
    small = ndimage.maximum_filter(labels, step)[::step, ::step] if step > 1 else labels
    width = stroke_width(small) * step
    usable = [c for c in components if c["id"] not in left_out and c["guess"] != "edge" and c["pixels"] >= max(20, width * width)]
    boxes = {c["id"]: c["bbox"] for c in usable}
    slices = ndimage.find_objects(labels)
    alone, strokes = [], []
    for c in usable:
        x0, y0, x1, y1 = c["bbox"]
        side, fill = max(x1 - x0, y1 - y0), c["pixels"] / ((x1 - x0) * (y1 - y0))
        solid = False
        if c["pixels"] >= .00035 * labels.size:
            mask = np.pad(labels[slices[c["id"] - 1]] == c["id"], 1)
            solid = stroke_width(mask) >= 2.2 * width
        network = side > .25 * long_side and fill < .08
        (alone if solid or network else strokes).append(c["id"])
    pairs = {k: v * step for k, v in gaps(small, strokes).items()}

    def split(members, level):
        out = []
        for part in union(members, pairs, gap_widths[level] * width):
            x0, y0, x1, y1 = box(boxes, part)
            if len(part) > 1 and (max(x1 - x0, y1 - y0) > max_side * long_side or len(part) > max_members):
                out.extend(split(part, level + 1) if level + 1 < len(gap_widths) else [[i] for i in part])
            else:
                out.append(sorted(part))
        return out

    return split(strokes, 0) + [[i] for i in alone], width


def load(folder):
    info = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))
    image = at.ts.source_record(info["source_id"], at.ts.shared_root())[1]
    labels, components, inventory = at.ts.ink_components(image, info["mask"])
    if inventory != info["inventory_sha256"]:
        raise SystemExit("Component inventory changed: " + info["source_id"])
    at.ts.classify(components, *image.size)
    left_out = at.text_like(components, *image.size) | at.structural_annotations(components, labels, *image.size)
    return info, image, labels, components, left_out


def plate(folder):
    try:
        info, image, labels, components, left_out = load(folder)
        groups, width = group(components, labels, left_out)
        pixels = {c["id"]: c["pixels"] for c in components}
        boxes = {c["id"]: c["bbox"] for c in components}
        figures = []
        for members in groups:
            x0, y0, x1, y1 = box(boxes, members)
            ink = sum(pixels[i] for i in members)
            # a candidate figure has real size for its plate, in extent and in ink
            if min(x1 - x0, y1 - y0) >= 3 * width and (x1 - x0) * (y1 - y0) >= .0004 * labels.size and ink >= .00012 * labels.size:
                figures.append({"ids": members, "bbox": [x0, y0, x1, y1], "pixels": ink})
        out = {"source_id": info["source_id"], "inventory_sha256": info["inventory_sha256"], "stroke_width": round(width, 1),
               "merge": [f["ids"] for f in figures if len(f["ids"]) > 1], "candidates": figures}
        (folder / "groups.json").write_text(json.dumps(out) + "\n", encoding="utf8")
        return {"source_id": info["source_id"], "candidates": len(figures), "merged": len(out["merge"])}
    except (Exception, SystemExit) as error:
        return {"source_id": folder.name, "error": str(error)[:160]}


def main():
    ranked = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    todo = [Path(e["folder"]) for e in ranked if e["flag"] == "thin_lines"]
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 6) as executor:
        rows = list(executor.map(plate, todo))
    ok = [r for r in rows if "error" not in r]
    print(json.dumps({"plates": len(rows), "failed": len(rows) - len(ok), "candidates": sum(r["candidates"] for r in ok),
                      "merged": sum(r["merged"] for r in ok), "errors": [r for r in rows if "error" in r][:3]}))


if __name__ == "__main__":
    main()
