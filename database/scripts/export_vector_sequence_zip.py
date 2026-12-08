#!/usr/bin/env python3
"""Export all 25,624 verified SVG vectors and numbered walk/match sequences to a self-contained ZIP."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
import random
import shutil
import sys
import time
from typing import Any
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import zipfile

import numpy as np
import pyarrow.parquet as pq

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from vector_similarity_walk import load_corpus  # noqa: E402


DEFAULT_SIM_DIR = REPO_ROOT / "database" / ".local" / "vector-similarity-v4"
DEFAULT_RESULTS_DIR = REPO_ROOT / "database" / "research" / "results" / "vector-similarity-v4"
DEFAULT_OUT_ZIP = DEFAULT_SIM_DIR / "petroglyf-vectors-v4-sequences.zip"

WALK_NAMES = [
    "entire_corpus",
    "entire_corpus_highlight",
    "animals",
    "ships",
    "humans",
    "symbols",
    "new_global",
]

GIF_SLICE_WALKS = ["animals", "ships", "humans", "symbols", "new_global"]

MEDIA_MAP = {
    "entire_corpus": ("nn-walk-entire-corpus-v4.mp4", 25),
    "entire_corpus_highlight": ("nn-walk-entire-corpus-v4-highlight.gif", 14),
    "animals": ("nn-walk-animals-v4.mp4", 25),
    "ships": ("nn-walk-ships-v4.mp4", 25),
    "humans": ("nn-walk-humans-v4.mp4", 25),
    "symbols": ("nn-walk-symbols-v4.mp4", 25),
    "new_global": ("nn-walk-new-global-v4.mp4", 25),
    "animals_gif_420": ("nn-walk-animals-v4.gif", 14),
    "ships_gif_420": ("nn-walk-ships-v4.gif", 14),
    "humans_gif_420": ("nn-walk-humans-v4.gif", 14),
    "symbols_gif_420": ("nn-walk-symbols-v4.gif", 14),
    "new_global_gif_420": ("nn-walk-new-global-v4.gif", 14),
    "cross_corpus_matches": ("cross-corpus-matches-v4.gif / cross-corpus-matches-sheet.png", 0.8),
}


def select_gif_slice_with_start(
    walk_ids: list[str], step_sims: list[float] | None = None, target_max: int = 420
) -> tuple[int, list[str]]:
    """Select the smoothest contiguous window (matching render_similarity_media.select_gif_slice)."""
    n = len(walk_ids)
    if n <= target_max:
        return 0, walk_ids
    if step_sims and len(step_sims) >= n - 1:
        arr = np.asarray(step_sims[: n - 1], dtype=np.float64)
        w = target_max - 1
        csum = np.concatenate([[0.0], np.cumsum(arr)])
        win_means = (csum[w:] - csum[:-w]) / w
        best_start = int(np.argmax(win_means))
        return best_start, walk_ids[best_start : best_start + target_max]
    start = max(0, (n - target_max) // 2)
    return start, walk_ids[start : start + target_max]


def _xml_attr(val: str) -> str:
    return escape(val, {'"': "&quot;"})


def _svg_document(vb: str, d: str, fill_rule: str) -> bytes:
    fr = fill_rule if fill_rule in ("evenodd", "nonzero") else "evenodd"
    text = (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{_xml_attr(vb)}">'
        f'<path d="{_xml_attr(d)}" fill="#000000" fill-rule="{fr}"/>'
        "</svg>\n"
    )
    return text.encode("utf-8")


def _csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _load_top1_neighbors(parquet_path: Path) -> dict[str, dict[str, Any]]:
    tbl = pq.read_table(
        parquet_path,
        columns=["id", "rank", "neighbor_id", "combined_sim", "is_cross_group"],
        filters=[("rank", "=", 1)],
    )
    cols = tbl.to_pydict()
    out: dict[str, dict[str, Any]] = {}
    for i, vid in enumerate(cols["id"]):
        out[str(vid)] = {
            "neighbor_id": str(cols["neighbor_id"][i]),
            "combined_sim": round(float(cols["combined_sim"][i]), 6),
            "is_cross_group": bool(cols["is_cross_group"][i]),
        }
    return out


def _build_walk_records(
    ids: list[str],
    step_sims: list[float],
    by_id: dict[str, dict[str, Any]],
    start_offset: int = 0,
    include_walk_frame: bool = False,
) -> tuple[list[dict[str, Any]], list[list[Any]]]:
    json_frames: list[dict[str, Any]] = []
    csv_rows: list[list[Any]] = []
    for idx, vid in enumerate(ids):
        rec = by_id[vid]
        frame_num = idx + 1
        walk_frame = start_offset + idx + 1
        sim_idx = start_offset + idx
        sim_val = round(float(step_sims[sim_idx]), 5) if sim_idx < len(step_sims) else None

        frame_obj: dict[str, Any] = {
            "frame": frame_num,
            "number": rec["number"],
            "file": rec["file"],
            "id": vid,
            "group": rec["group"],
            "category": rec["category"],
            "step_sim_to_next": sim_val,
        }
        if include_walk_frame:
            frame_obj["walk_frame"] = walk_frame
        json_frames.append(frame_obj)

        row = [
            frame_num,
            f"{frame_num:05d}",
            rec["number"],
            rec["number_padded"],
            rec["file"],
            vid,
            rec["group"],
            rec["category"],
            rec["country"],
            rec["site"],
            rec["label"],
            "" if sim_val is None else f"{sim_val:.5f}",
        ]
        if include_walk_frame:
            row.append(walk_frame)
        csv_rows.append(row)
    return json_frames, csv_rows


def _build_readme(total_vectors: int, seq_counts: dict[str, int]) -> bytes:
    def _c(name: str) -> str:
        return f"{seq_counts.get(f'sequences/{name}.csv', 0):,}"

    text = f"""Petroglyf Corpus Vector Sequence Archive (v4)
===========================================

Contents
--------
vectors/
    All {total_vectors:,} single-<path> SVG silhouettes, numbered 00001..{total_vectors:05d} in canonical
    entire-corpus nearest-neighbor walk order:
        vectors/{{number:05d}}__{{id}}.svg
    Sorting vectors/ lexicographically reproduces the full {total_vectors:,}-frame walk.

vectors_index.csv
    Master table ({total_vectors:,} rows) mapping each vector number, filename, and ID to
    its group, category, country, site, viewBox, fill-rule, 1-based frame
    position in every walk (empty if absent), and rank-1 nearest neighbor.

sequences.json
    Structured JSON containing all 7 full walks, the 5 smoothed 420-frame GIF
    windows, and all {_c('cross_corpus_matches')} top cross-corpus match pairs with exact vector numbers
    and ZIP file paths.

sequences/*.csv
    Individual frame-ordered CSV tables for every walk, GIF slice, and the
    cross-corpus matches:
      - entire_corpus.csv ({_c('entire_corpus')})
      - entire_corpus_highlight.csv ({_c('entire_corpus_highlight')})
      - animals.csv ({_c('animals')}) / animals_gif_420.csv ({_c('animals_gif_420')})
      - ships.csv ({_c('ships')}) / ships_gif_420.csv ({_c('ships_gif_420')})
      - humans.csv ({_c('humans')}) / humans_gif_420.csv ({_c('humans_gif_420')})
      - symbols.csv ({_c('symbols')}) / symbols_gif_420.csv ({_c('symbols_gif_420')})
      - new_global.csv ({_c('new_global')}) / new_global_gif_420.csv ({_c('new_global_gif_420')})
      - cross_corpus_matches.csv ({_c('cross_corpus_matches')})

manifest.json
    Archive totals, file paths, FPS defaults, and walk smoothness metrics.

Quick Python Example
--------------------
import csv, io, zipfile

with zipfile.ZipFile("petroglyf-vectors-v4-sequences.zip") as zf:
    rows = csv.DictReader(io.TextIOWrapper(zf.open("sequences/animals_gif_420.csv"), "utf-8"))
    for r in rows:
        svg_bytes = zf.read(r["file"])  # vectors/{{vector_number_padded}}__{{id}}.svg
"""
    return text.encode("utf-8")


def build_zip(out_zip: Path, sim_dir: Path, results_dir: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    meta_rows, svg_items = load_corpus()
    walks_raw = json.loads((sim_dir / "walks.json").read_text(encoding="utf-8"))
    matches_raw = json.loads((results_dir / "cross_corpus_matches.json").read_text(encoding="utf-8"))
    summary_raw = json.loads((results_dir / "summary.json").read_text(encoding="utf-8"))
    top1_map = _load_top1_neighbors(sim_dir / "nearest_neighbors_all.parquet")

    corpus_ids = [m["id"] for m in meta_rows]
    if len(corpus_ids) != len(set(corpus_ids)):
        raise ValueError("Duplicate IDs detected in corpus")

    entire_ids = [str(x) for x in walks_raw["entire_corpus"]["ids"]]
    if len(entire_ids) != len(corpus_ids) or set(entire_ids) != set(corpus_ids):
        raise ValueError(
            f"entire_corpus walk mismatch: walk={len(entire_ids)} vs corpus={len(corpus_ids)}"
        )

    svg_by_id = {meta_rows[i]["id"]: svg_items[i] for i in range(len(meta_rows))}
    meta_by_id = {m["id"]: m for m in meta_rows}

    # Assign canonical 1-based numbering following entire_corpus order
    by_id: dict[str, dict[str, Any]] = {}
    ordered_records: list[dict[str, Any]] = []
    for num, vid in enumerate(entire_ids, start=1):
        m = meta_by_id[vid]
        vb, d, fr = svg_by_id[vid]
        num_pad = f"{num:05d}"
        rel_file = f"vectors/{num_pad}__{vid}.svg"
        rec = {
            "number": num,
            "number_padded": num_pad,
            "file": rel_file,
            "id": vid,
            "group": m["group"],
            "category": m["category"],
            "label": m["label"],
            "country": m["country"],
            "site": m["site_panel_id"],
            "view_box": vb,
            "d": d,
            "fill_rule": fr if fr in ("evenodd", "nonzero") else "evenodd",
        }
        by_id[vid] = rec
        ordered_records.append(rec)

    # Precompute 1-based position in each walk for vectors_index.csv
    walk_pos: dict[str, dict[str, int]] = {}
    for wname in WALK_NAMES:
        w_ids = [str(x) for x in walks_raw[wname]["ids"]]
        walk_pos[wname] = {vid: pos for pos, vid in enumerate(w_ids, start=1)}

    # Build vectors_index.csv
    idx_headers = [
        "number",
        "number_padded",
        "file",
        "id",
        "group",
        "category",
        "label",
        "country",
        "site",
        "view_box",
        "fill_rule",
        "pos_entire_corpus",
        "pos_entire_corpus_highlight",
        "pos_animals",
        "pos_ships",
        "pos_humans",
        "pos_symbols",
        "pos_new_global",
        "top1_neighbor_number",
        "top1_neighbor_id",
        "top1_neighbor_file",
        "top1_combined_sim",
        "top1_is_cross_group",
    ]
    idx_rows: list[list[Any]] = []
    for rec in ordered_records:
        vid = rec["id"]
        nb = top1_map[vid]
        nb_rec = by_id[nb["neighbor_id"]]
        idx_rows.append(
            [
                rec["number"],
                rec["number_padded"],
                rec["file"],
                vid,
                rec["group"],
                rec["category"],
                rec["label"],
                rec["country"],
                rec["site"],
                rec["view_box"],
                rec["fill_rule"],
                walk_pos["entire_corpus"].get(vid, ""),
                walk_pos["entire_corpus_highlight"].get(vid, ""),
                walk_pos["animals"].get(vid, ""),
                walk_pos["ships"].get(vid, ""),
                walk_pos["humans"].get(vid, ""),
                walk_pos["symbols"].get(vid, ""),
                walk_pos["new_global"].get(vid, ""),
                nb_rec["number"],
                nb_rec["id"],
                nb_rec["file"],
                f"{nb['combined_sim']:.6f}",
                str(nb["is_cross_group"]).lower(),
            ]
        )

    # Build walks & GIF slices
    walk_csv_headers = [
        "frame",
        "frame_padded",
        "vector_number",
        "vector_number_padded",
        "file",
        "id",
        "group",
        "category",
        "country",
        "site",
        "label",
        "step_sim_to_next",
    ]
    gif_csv_headers = walk_csv_headers + ["walk_frame"]

    sequences_json: dict[str, Any] = {"walks": {}, "gif_slices": {}, "cross_corpus_matches": []}
    csv_files: dict[str, bytes] = {}
    manifest_sequences: list[dict[str, Any]] = []

    for wname in WALK_NAMES:
        w_entry = walks_raw[wname]
        w_ids = [str(x) for x in w_entry["ids"]]
        step_sims = w_entry.get("step_sims") or []
        frames_json, rows_csv = _build_walk_records(w_ids, step_sims, by_id)
        csv_rel = f"sequences/{wname}.csv"
        csv_files[csv_rel] = _csv_bytes(walk_csv_headers, rows_csv)

        mean_sim = w_entry.get("mean_step_sim_after", w_entry.get("optimized_mean_adj_sim"))
        is_loop = bool(w_entry.get("is_closed_loop", False))
        sequences_json["walks"][wname] = {
            "count": len(frames_json),
            "is_closed_loop": is_loop,
            "baseline_mean_adj_sim": w_entry.get("baseline_mean_adj_sim"),
            "greedy_mean_adj_sim": w_entry.get("greedy_mean_adj_sim"),
            "optimized_mean_adj_sim": mean_sim,
            "csv_path": csv_rel,
            "frames": frames_json,
        }
        media_name, fps = MEDIA_MAP[wname]
        manifest_sequences.append(
            {
                "name": wname,
                "kind": "walk",
                "csv_path": csv_rel,
                "frames": len(frames_json),
                "fps": fps,
                "corresponding_media": media_name,
                "is_closed_loop": is_loop,
                "mean_step_sim": mean_sim,
            }
        )

    for wname in GIF_SLICE_WALKS:
        w_entry = walks_raw[wname]
        w_ids = [str(x) for x in w_entry["ids"]]
        step_sims = w_entry.get("step_sims") or []
        start_idx, slice_ids = select_gif_slice_with_start(w_ids, step_sims, target_max=420)
        frames_json, rows_csv = _build_walk_records(
            slice_ids, step_sims, by_id, start_offset=start_idx, include_walk_frame=True
        )
        sname = f"{wname}_gif_420"
        csv_rel = f"sequences/{sname}.csv"
        csv_files[csv_rel] = _csv_bytes(gif_csv_headers, rows_csv)
        slice_sims = [f["step_sim_to_next"] for f in frames_json[:-1] if f["step_sim_to_next"] is not None]
        mean_slice_sim = round(float(sum(slice_sims) / max(1, len(slice_sims))), 6)
        sequences_json["gif_slices"][sname] = {
            "source_walk": wname,
            "start_frame_in_walk": start_idx + 1,
            "count": len(frames_json),
            "mean_step_sim": mean_slice_sim,
            "csv_path": csv_rel,
            "frames": frames_json,
        }
        media_name, fps = MEDIA_MAP[sname]
        manifest_sequences.append(
            {
                "name": sname,
                "kind": "gif_slice",
                "csv_path": csv_rel,
                "frames": len(frames_json),
                "fps": fps,
                "corresponding_media": media_name,
                "is_closed_loop": False,
                "mean_step_sim": mean_slice_sim,
            }
        )

    # Cross-corpus matches (200)
    match_headers = [
        "rank",
        "number_a",
        "file_a",
        "id_a",
        "group_a",
        "country_a",
        "site_a",
        "label_a",
        "number_b",
        "file_b",
        "id_b",
        "group_b",
        "country_b",
        "site_b",
        "label_b",
        "combined_sim",
        "cosine_sim",
        "soft_iou",
        "chamfer_sim",
        "in_top40_gif",
        "in_top36_sheet",
    ]
    match_rows: list[list[Any]] = []
    for m in matches_raw:
        rank = int(m["rank"])
        ra = by_id[str(m["id_a"])]
        rb = by_id[str(m["id_b"])]
        in_gif = rank <= 40
        in_sheet = rank <= 36
        sequences_json["cross_corpus_matches"].append(
            {
                "rank": rank,
                "number_a": ra["number"],
                "file_a": ra["file"],
                "id_a": ra["id"],
                "group_a": ra["group"],
                "country_a": m.get("country_a", ra["country"]),
                "number_b": rb["number"],
                "file_b": rb["file"],
                "id_b": rb["id"],
                "group_b": rb["group"],
                "country_b": m.get("country_b", rb["country"]),
                "combined_sim": m["combined_sim"],
                "cosine_sim": m["cosine_sim"],
                "soft_iou": m["soft_iou"],
                "chamfer_sim": m["chamfer_sim"],
                "in_top40_gif": in_gif,
                "in_top36_sheet": in_sheet,
            }
        )
        match_rows.append(
            [
                rank,
                ra["number"],
                ra["file"],
                ra["id"],
                ra["group"],
                m.get("country_a", ra["country"]),
                m.get("site_a", ra["site"]),
                m.get("label_a", ra["label"]),
                rb["number"],
                rb["file"],
                rb["id"],
                rb["group"],
                m.get("country_b", rb["country"]),
                m.get("site_b", rb["site"]),
                m.get("label_b", rb["label"]),
                m["combined_sim"],
                m["cosine_sim"],
                m["soft_iou"],
                m["chamfer_sim"],
                str(in_gif).lower(),
                str(in_sheet).lower(),
            ]
        )

    csv_files["sequences/cross_corpus_matches.csv"] = _csv_bytes(match_headers, match_rows)
    media_name, fps = MEDIA_MAP["cross_corpus_matches"]
    manifest_sequences.append(
        {
            "name": "cross_corpus_matches",
            "kind": "matches",
            "csv_path": "sequences/cross_corpus_matches.csv",
            "frames": len(match_rows),
            "fps": fps,
            "corresponding_media": media_name,
            "is_closed_loop": False,
            "mean_step_sim": None,
        }
    )

    manifest = {
        "version": "v4",
        "total_vectors": len(ordered_records),
        "numbering_order": f"entire_corpus (1-based: 00001..{len(ordered_records):05d})",
        "svg_path_pattern": "vectors/{number:05d}__{id}.svg",
        "group_count": summary_raw.get("group_count"),
        "countries_represented": summary_raw.get("countries_represented"),
        "category_counts": summary_raw.get("category_counts"),
        "embedding_dim": summary_raw.get("embedding_dim"),
        "pca_explained_variance_ratio_sum": summary_raw.get("pca_explained_variance_ratio_sum"),
        "sequences": manifest_sequences,
    }

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    seq_counts = {s["csv_path"]: int(s["frames"]) for s in manifest_sequences}
    with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr("README.txt", _build_readme(len(ordered_records), seq_counts))
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"))
        zf.writestr("vectors_index.csv", _csv_bytes(idx_headers, idx_rows))
        zf.writestr("sequences.json", json.dumps(sequences_json, ensure_ascii=False).encode("utf-8"))
        for rel_path, data in csv_files.items():
            zf.writestr(rel_path, data)
        for rec in ordered_records:
            zf.writestr(rec["file"], _svg_document(rec["view_box"], rec["d"], rec["fill_rule"]))

    tmp_zip.replace(out_zip)
    dt = time.perf_counter() - t0
    return {
        "zip_path": str(out_zip),
        "zip_size_mb": round(out_zip.stat().st_size / 1e6, 2),
        "vectors": len(ordered_records),
        "sequence_csvs": len(csv_files),
        "seconds": round(dt, 2),
        "free_gb_after": round(shutil.disk_usage(REPO_ROOT).free / 1e9, 2),
    }


def verify_zip(out_zip: Path, sample_n: int = 200) -> dict[str, Any]:
    with zipfile.ZipFile(out_zip, mode="r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            raise RuntimeError(f"ZIP CRC check failed at {bad_member}")

        names = set(zf.namelist())
        if "manifest.json" not in names:
            raise AssertionError("Missing manifest.json in ZIP")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        expected_total = int(manifest["total_vectors"])
        if expected_total <= 0:
            raise AssertionError(f"Invalid manifest total_vectors={expected_total}")
        expected_counts = {s["csv_path"]: int(s["frames"]) for s in manifest["sequences"]}

        vector_files = sorted(n for n in names if n.startswith("vectors/") and n.endswith(".svg"))
        if len(vector_files) != expected_total:
            raise AssertionError(f"Expected {expected_total} SVGs under vectors/, got {len(vector_files)}")

        # Check vectors_index.csv
        idx_rows = list(csv.DictReader(io.TextIOWrapper(zf.open("vectors_index.csv"), "utf-8")))
        if len(idx_rows) != expected_total:
            raise AssertionError(f"vectors_index.csv rows={len(idx_rows)} != {expected_total}")
        nonzero_files: list[str] = []
        for row in idx_rows:
            if row["file"] not in names:
                raise AssertionError(f"Missing SVG referenced in vectors_index.csv: {row['file']}")
            if row["top1_neighbor_file"] not in names:
                raise AssertionError(f"Missing neighbor SVG: {row['top1_neighbor_file']}")
            if row["fill_rule"] == "nonzero":
                nonzero_files.append(row["file"])

        # Check all 13 sequences/*.csv
        actual_counts: dict[str, int] = {}
        for rel_csv, exp_n in expected_counts.items():
            if rel_csv not in names:
                raise AssertionError(f"Missing {rel_csv}")
            rows = list(csv.DictReader(io.TextIOWrapper(zf.open(rel_csv), "utf-8")))
            actual_counts[rel_csv] = len(rows)
            if len(rows) != exp_n:
                raise AssertionError(f"{rel_csv}: rows={len(rows)} != {exp_n}")
            for row in rows:
                if "file" in row and row["file"] not in names:
                    raise AssertionError(f"{rel_csv} missing {row['file']}")
                if "file_a" in row:
                    if row["file_a"] not in names or row["file_b"] not in names:
                        raise AssertionError(f"{rel_csv} missing pair files {row['file_a']}, {row['file_b']}")

        # Check sequences.json
        seq_data = json.loads(zf.read("sequences.json").decode("utf-8"))
        for wname, entry in seq_data["walks"].items():
            for f in entry["frames"]:
                if f["file"] not in names:
                    raise AssertionError(f"sequences.json walk {wname} missing {f['file']}")
        for sname, entry in seq_data["gif_slices"].items():
            if len(entry["frames"]) != 420:
                raise AssertionError(f"gif_slice {sname} len={len(entry['frames'])} != 420")
            for f in entry["frames"]:
                if f["file"] not in names:
                    raise AssertionError(f"sequences.json slice {sname} missing {f['file']}")
        if len(seq_data["cross_corpus_matches"]) != 200:
            raise AssertionError(f"cross_corpus_matches len != 200")
        for m in seq_data["cross_corpus_matches"]:
            if m["file_a"] not in names or m["file_b"] not in names:
                raise AssertionError("sequences.json match missing file")

        # XML parse 200 sampled SVGs (guarantee first, last, and nonzero samples)
        rng = random.Random(42)
        must_check = [vector_files[0], vector_files[-1]]
        if nonzero_files:
            must_check.extend(nonzero_files[:5])
        pool = [vf for vf in vector_files if vf not in set(must_check)]
        sampled = must_check + rng.sample(pool, max(0, sample_n - len(must_check)))
        for vf in sampled:
            root = ET.fromstring(zf.read(vf))
            if not root.attrib.get("viewBox"):
                raise AssertionError(f"{vf}: missing viewBox")
            paths = list(root)
            if len(paths) != 1 or not paths[0].attrib.get("d"):
                raise AssertionError(f"{vf}: expected single non-empty <path>")

    return {
        "crc_ok": True,
        "svg_count": len(vector_files),
        "xml_verified_samples": len(sampled),
        "sequence_counts": actual_counts,
        "total_zip_entries": len(names),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim-dir", type=Path, default=DEFAULT_SIM_DIR)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_ZIP)
    parser.add_argument("--no-verify", action="store_true")
    args = parser.parse_args()

    build_report = build_zip(args.out, args.sim_dir, args.results_dir)
    report: dict[str, Any] = {"build": build_report}
    if not args.no_verify:
        report["verify"] = verify_zip(args.out)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
