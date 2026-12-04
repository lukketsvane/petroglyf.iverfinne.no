"""Isolated local tracing & grouping preview harness for staged ERA and UniMus pilots.

Reuses the exact ink-extraction, classification, clean-score, rule-eligibility,
and stroke-grouping functions from scripts/trace_source.py, scripts/auto_trace.py,
and scripts/group_strokes.py without touching data/catalog.sqlite3 or .local/batch-trace/.

Writes outputs ONLY under .local/pilots/traced_preview/{era,unimus}/ and
.local/pilots/traced_preview/summary.json.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import auto_trace as at  # noqa: E402
import group_strokes as gs  # noqa: E402
import trace_source as ts  # noqa: E402

DEFAULT_ERA_STAGING = ROOT / ".local/pilots/era/staging"
DEFAULT_UNIMUS_STAGING = ROOT / ".local/pilots/unimus/staging"
DEFAULT_OUT_DIR = ROOT / ".local/pilots/traced_preview"
DEFAULT_MASK = {"gray_lt": 145, "spread_lt": 60, "min_component_px": 20}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def safe_slug(source_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", source_id).strip("_")


def analyze_plate_image(
    image_path: Path,
    source_id: str,
    corpus: str,
    expected_sha256: str | None = None,
    licence: str | None = None,
    commercial_ok: int | None = None,
    site: str | None = None,
    mask: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Run exact trace_source / auto_trace / group_strokes metrics on one local plate image."""
    mask = dict(DEFAULT_MASK if mask is None else mask)
    raw = image_path.read_bytes()
    actual_sha = sha256_bytes(raw)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {source_id}: {actual_sha} != {expected_sha256}")

    with Image.open(image_path) as im_raw:
        image = im_raw.convert("RGB")
    width, height = image.size
    labels, components, inventory = ts.ink_components(image, mask)
    ts.classify(components, width, height)

    gray = np.asarray(image.convert("L"))
    clean = float((gray > 215).mean() + (labels > 0).mean())
    ink_fraction = float((labels > 0).mean())

    text_rows = at.text_like(components, width, height)
    structures = at.structural_annotations(components, labels, width, height)
    left_out = text_rows | structures
    isolated = at.isolated_figures(components, labels, left_out)
    is_thin_line = bool(at.thin_line_plate(components, labels, set(isolated)))
    eligible_rule = at.eligible_by_rule(components, labels, left_out)

    groups, stroke_w = gs.group(components, labels, left_out)
    pixels = {c["id"]: c["pixels"] for c in components}
    boxes = {c["id"]: c["bbox"] for c in components}
    grouped_candidates: list[dict[str, Any]] = []
    for members in groups:
        x0, y0, x1, y1 = gs.box(boxes, members)
        ink = sum(pixels[i] for i in members)
        if (
            min(x1 - x0, y1 - y0) >= 3 * stroke_w
            and (x1 - x0) * (y1 - y0) >= 0.0004 * labels.size
            and ink >= 0.00012 * labels.size
        ):
            grouped_candidates.append({"ids": members, "bbox": [x0, y0, x1, y1], "pixels": int(ink)})

    merged_groups = [g["ids"] for g in grouped_candidates if len(g["ids"]) > 1]
    guess_counts = dict(sorted(Counter(c["guess"] for c in components).items()))

    if clean >= 0.80 and not is_thin_line and len(eligible_rule) > 0:
        tracing_mode = "solid_ready"
    elif clean >= 0.80 and len(grouped_candidates) > 0:
        tracing_mode = "thin_line_grouped"
    elif len(grouped_candidates) > 0 or len(eligible_rule) > 0:
        tracing_mode = "needs_preprocessing_low_clean"
    else:
        tracing_mode = "no_candidates"

    return {
        "corpus": corpus,
        "source_id": source_id,
        "site": site,
        "licence": licence,
        "commercial_ok": commercial_ok,
        "image_path": image_path.as_posix(),
        "sha256": actual_sha,
        "frame": [width, height],
        "mask": mask,
        "inventory_sha256": inventory,
        "components_count": len(components),
        "guess_counts": guess_counts,
        "clean": round(clean, 4),
        "ink_fraction": round(ink_fraction, 5),
        "left_out_text_count": len(text_rows - structures),
        "left_out_structure_count": len(structures),
        "left_out_total": len(left_out),
        "isolated_figure_count": len(isolated),
        "is_thin_line": is_thin_line,
        "stroke_width": round(float(stroke_w), 2),
        "eligible_by_rule_count": len(eligible_rule),
        "grouped_candidates_count": len(grouped_candidates),
        "merged_groups_count": len(merged_groups),
        "tracing_mode": tracing_mode,
        "grouped_candidates": grouped_candidates,
    }


def _worker_task(job: tuple[str, str, str, str, str | None, int | None, str | None, str]) -> dict[str, Any]:
    image_path, source_id, corpus, expected_sha, licence, commercial_ok, site, out_file = job
    result = analyze_plate_image(
        image_path=Path(image_path),
        source_id=source_id,
        corpus=corpus,
        expected_sha256=expected_sha,
        licence=licence,
        commercial_ok=commercial_ok,
        site=site,
    )
    out_path = Path(out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(canonical_json_bytes(result))
    compact = {k: v for k, v in result.items() if k != "grouped_candidates"}
    compact["preview_file"] = out_path.as_posix()
    return compact


def _load_manifest_jobs(
    staging_dir: Path,
    corpus: str,
    out_dir: Path,
) -> list[tuple[str, str, str, str, str | None, int | None, str | None, str]]:
    manifest = json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))
    jobs = []
    for item in manifest["items"]:
        img_path = staging_dir / item["raw_path"]
        sid = item["source_id"]
        preview_file = out_dir / corpus / safe_slug(sid) / "preview.json"
        jobs.append(
            (
                str(img_path),
                sid,
                corpus,
                item["sha256"],
                item.get("licence"),
                item.get("commercial_ok"),
                item.get("site") or item.get("panel_name"),
                str(preview_file),
            )
        )
    return jobs


def _rank_key(row: dict[str, Any]) -> tuple[Any, ...]:
    mode_rank = {
        "solid_ready": 0,
        "thin_line_grouped": 1,
        "needs_preprocessing_low_clean": 2,
        "no_candidates": 3,
    }[row["tracing_mode"]]
    return (
        mode_rank,
        -row["eligible_by_rule_count"],
        -row["grouped_candidates_count"],
        -row["clean"],
        -row["components_count"],
        row["source_id"],
    )


def run_preview(
    era_staging: Path = DEFAULT_ERA_STAGING,
    unimus_staging: Path = DEFAULT_UNIMUS_STAGING,
    out_dir: Path = DEFAULT_OUT_DIR,
    workers: int = 4,
) -> dict[str, Any]:
    """Run isolated preview metrics across all 30 ERA + 30 UniMus staged plates."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = _load_manifest_jobs(Path(era_staging), "era", out_dir) + _load_manifest_jobs(
        Path(unimus_staging), "unimus", out_dir
    )

    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(_worker_task, jobs))
    else:
        rows = [_worker_task(j) for j in jobs]

    for r in rows:
        p = Path(r["preview_file"])
        r["preview_rel_path"] = p.relative_to(out_dir).as_posix()
        r["preview_sha256"] = sha256_bytes(p.read_bytes())
        r.pop("preview_file", None)

    ranked = sorted(rows, key=_rank_key)
    for idx, r in enumerate(ranked, start=1):
        r["overall_rank"] = idx

    def _corpus_summary(corpus_name: str) -> dict[str, Any]:
        sub = [r for r in ranked if r["corpus"] == corpus_name]
        return {
            "plates": len(sub),
            "by_tracing_mode": dict(sorted(Counter(r["tracing_mode"] for r in sub).items())),
            "mean_clean": round(sum(r["clean"] for r in sub) / len(sub), 4) if sub else 0.0,
            "clean_ge_080": sum(1 for r in sub if r["clean"] >= 0.80),
            "total_components": sum(r["components_count"] for r in sub),
            "total_eligible_by_rule": sum(r["eligible_by_rule_count"] for r in sub),
            "total_grouped_candidates": sum(r["grouped_candidates_count"] for r in sub),
            "total_merged_groups": sum(r["merged_groups_count"] for r in sub),
            "top_5_source_ids": [r["source_id"] for r in sub[:5]],
        }

    summary = {
        "schema_version": 1,
        "mask": DEFAULT_MASK,
        "total_plates": len(ranked),
        "by_tracing_mode": dict(sorted(Counter(r["tracing_mode"] for r in ranked).items())),
        "by_corpus": {
            "era": _corpus_summary("era"),
            "unimus": _corpus_summary("unimus"),
        },
        "ranked_plates": ranked,
    }
    summary_bytes = canonical_json_bytes(summary)
    (out_dir / "summary.json").write_bytes(summary_bytes)
    return {
        "summary_sha256": sha256_bytes(summary_bytes),
        "total_plates": summary["total_plates"],
        "by_tracing_mode": summary["by_tracing_mode"],
        "by_corpus": summary["by_corpus"],
    }


def check_preview(out_dir: Path = DEFAULT_OUT_DIR) -> dict[str, Any]:
    out_dir = Path(out_dir)
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    ranked = summary["ranked_plates"]
    assert summary["total_plates"] == len(ranked)
    seen_ids: set[str] = set()
    for r in ranked:
        assert r["source_id"] not in seen_ids
        seen_ids.add(r["source_id"])
        pf = out_dir / r["preview_rel_path"]
        assert pf.is_file(), f"Missing preview file: {pf}"
        raw = pf.read_bytes()
        assert sha256_bytes(raw) == r["preview_sha256"]
        data = json.loads(raw.decode("utf-8"))
        assert data["source_id"] == r["source_id"]
        assert data["components_count"] == r["components_count"]
        assert data["grouped_candidates_count"] == r["grouped_candidates_count"]
    return {"status": "ok", "plates_verified": len(ranked)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run isolated trace/grouping preview over staged ERA & UniMus pilots.")
    parser.add_argument("action", choices=["run", "check"], default="run", nargs="?")
    parser.add_argument("--era-staging", type=Path, default=DEFAULT_ERA_STAGING)
    parser.add_argument("--unimus-staging", type=Path, default=DEFAULT_UNIMUS_STAGING)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    if args.action == "run":
        result = run_preview(args.era_staging, args.unimus_staging, args.out_dir, workers=args.workers)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(check_preview(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
