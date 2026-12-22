"""Export original-coordinate SVGs from the public tables and reviewed drawings."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

import pyarrow.parquet as pq

if __package__:
    from .vector_archive import PATH_CHARS
else:
    from vector_archive import PATH_CHARS


GROUPS = {
    "figures": "Archive tracings",
    "outlines": "Catalogue outlines",
    "illustrations": "Reviewed historical illustrations",
}
WAVES = ("wave5_reviewed", "wave5_additional_reviewed", "wave5_americas_reviewed")


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def read_svg(path, expected_hash, archive_figure=False):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        # Some Windows wave manifests hashed CRLF before the archive normalized to LF.
        original = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        if not archive_figure or hashlib.sha256(original).hexdigest() != expected_hash:
            raise ValueError(f"SVG checksum mismatch: {path}")
    root = ET.fromstring(data)
    if archive_figure:
        group = root.find("{*}g[@id='figures']")
        if group is None or group.get("transform"):
            raise ValueError(f"Unexpected figure group: {path}")
        nodes = list(group)
    else:
        nodes = list(root)
        if len(nodes) == 1 and nodes[0].tag == "{http://www.w3.org/2000/svg}g" and set(nodes[0].attrib) <= {"id"}:
            nodes = list(nodes[0])
    if len(nodes) != 1 or not nodes[0].tag.endswith("}path"):
        raise ValueError(f"Expected a single SVG path: {path}")
    node = nodes[0]
    if any(n.get("transform") or n.get("style") for n in (root, node)) or node.get("stroke") not in (None, "none"):
        raise ValueError(f"Unsupported SVG appearance: {path}")
    return root.attrib["viewBox"], node.attrib["d"], node.get("fill-rule", root.get("fill-rule", "nonzero"))


def eligible_archive_ids(atlas, archived):
    listing = json.loads((atlas / "figures.json").read_bytes())
    position = listing["fields"].index("id")
    accepted = {row[position] for row in listing["rows"]}
    for name in ("excluded-figures.json", "review-figures.json"):
        accepted.difference_update(json.loads((atlas / name).read_bytes()))
    for name in ("qa_drop_ids_wave_a.json", "qa_drop_ids_wave_b.json"):
        accepted.difference_update(json.loads((archived / name).read_bytes())["drop_ids"])
    annotations = archived / "display_glyphs" / "audit" / "printed-annotation-review.json"
    accepted.difference_update(row["figure_id"] for row in json.loads(annotations.read_bytes()))
    return accepted


def traces(tables, archived, supplements, accepted):
    columns = [
        "figure_id", "motif_class", "motif_family", "svg_figures_d", "view_box", "fill_rule", "atlas_decision"
    ]
    for batch in pq.ParquetFile(tables / "figures.parquet").iter_batches(batch_size=256, columns=columns):
        for row in batch.to_pylist():
            if row["figure_id"] not in accepted or row["atlas_decision"] in ("review", "exclude"):
                continue
            label = (row["motif_class"] or row["motif_family"] or "Archive tracing").replace("_", " ")
            yield row["figure_id"], label, "figures", (row["view_box"], row["svg_figures_d"], row["fill_rule"])
    outlines = pq.read_table(tables / "registry_outlines.parquet")
    for row in outlines.to_pylist():
        box = f"0 0 {row['width_px']} {row['height_px']}"
        yield row["record_id"], "Catalogue outline", "outlines", (box, row["path_d"], row["fill_rule"])

    for wave in WAVES:
        folder = archived / wave
        assets = json.loads((folder / "manifest.json").read_bytes())["assets"]
        for asset in assets:
            if asset.get("license", asset.get("licence")) != "Public Domain":
                continue
            if asset["review_status"] != "visually_reviewed_archival_glyph":
                continue
            geometry = read_svg(folder / asset["source_svg"], asset["source_svg_sha256"], archive_figure=True)
            yield asset["figure_id"], "Historical rock-art illustration", "illustrations", geometry

    for manifest in sorted(supplements.glob("*.json")):
        for asset in json.loads(manifest.read_bytes()):
            if asset.get("duplicate_of"):
                continue
            geometry = read_svg(manifest.parent / asset["svg"], asset["svg_sha256"])
            yield asset["id"], asset["label"], "illustrations", geometry


def export(tables, archived, supplements, output, atlas):
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Build into an empty directory")
    records, chunks, pending = [], [], {}
    seen, additional_paths = set(), set()
    counts = Counter()
    size = 0

    def flush():
        name = f"paths-{len(chunks):03d}.json.gz"
        (output / name).write_bytes(gzip.compress(json_bytes(pending), compresslevel=6, mtime=0))
        chunks.append({"file": name, "count": len(pending)})
        pending.clear()

    with zipfile.ZipFile(output / "tracings.zip", "w") as archive:
        for identity, label, group, geometry in traces(tables, archived, supplements, eligible_archive_ids(atlas, archived)):
            box, path, rule = geometry
            if identity in seen or not re.fullmatch(r"[a-zA-Z0-9_.-]+", identity):
                raise ValueError(f"Duplicate or invalid tracing ID: {identity}")
            coords = [float(v) for v in box.split()]
            if len(coords) != 4 or not all(map(math.isfinite, coords)) or min(coords[2:]) <= 0:
                raise ValueError(f"Invalid viewBox: {identity}")
            if not path.lstrip().startswith(("M", "m")) or not PATH_CHARS.fullmatch(path) or rule not in {"evenodd", "nonzero"}:
                raise ValueError(f"Invalid path or fill rule: {identity}")
            digest = hashlib.sha256(path.encode()).digest()
            if group == "illustrations" and digest in additional_paths:
                continue
            additional_paths.add(digest)
            if pending and size + len(path) > 2_000_000:
                flush()
                size = 0
            pending[identity] = geometry
            records.append((identity, label, group, len(chunks)))
            seen.add(identity)
            counts[group] += 1
            size += len(path)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}"><path fill-rule="{rule}" d="{path}"/></svg>\n'
            entry = zipfile.ZipInfo(f"{group}/{identity}.svg")
            archive.writestr(entry, svg, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        if pending:
            flush()
    groups = [{"key": k, "label": v, "count": counts[k]} for k, v in GROUPS.items()]
    index = dict(total=len(records), groups=groups, chunks=chunks, records=records, archive="tracings.zip")
    (output / "index.json").write_bytes(json_bytes(index))
    return {"total": len(records), "groups": dict(counts)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables", type=Path, help="Validated public Parquet release directory")
    parser.add_argument("archived", type=Path, help="Recovered figma_assets directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--supplements", type=Path, default=Path(__file__).resolve().parents[1] / "research" / "tracing-sources")
    parser.add_argument("--atlas", type=Path, default=Path(__file__).resolve().parents[2] / "website" / "atlas")
    args = parser.parse_args()
    print(json.dumps(export(args.tables, args.archived, args.supplements, args.output, args.atlas)))
