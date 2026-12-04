"""P0 pilot downloader and manifest preparer for England's Rock Art (ERA).

Joins ERA_PANELS.csv, ERA_MOTIFS.csv, ERA_MOTIF_TYPES.csv,
ERA_MOTIF_TYPE_GROUP_ASSIGN.csv, ERA_IDENTIFIERS.csv, ERA_OTHER_IDENTIFIERS.csv,
ERA_SPATIAL.csv, ERA_MEDIA.csv, and ERA_MEDIA_TYPES.csv downloaded into
.local/pilots/era/, verifies zero overlap against read-only data/catalog.sqlite3,
ranks public panels with primary drawings/plans/sketches and non-cupmark motifs,
downloads the top N primary drawing JPGs into .local/pilots/era/staging/raw/,
and emits deterministic manifest.json and report.json.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable
import urllib.request

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ERA_DIR = ROOT / ".local/pilots/era"
DEFAULT_STAGING_DIR = ROOT / ".local/pilots/era/staging"
DEFAULT_CATALOG_DB = ROOT / "data/catalog.sqlite3"

SOURCE_ARCHIVE = "era"
COLLECTION_DOI = "https://doi.org/10.5284/1138794"
COLLECTION_URL = "https://archaeologydataservice.ac.uk/archives/collections/view/era_eh_2009/"
ADS_DATA_BASE = "https://archaeologydataservice.ac.uk/catalogue/adsdata"
LICENCE = "ads_terms_of_use"
LICENCE_LABEL = "ADS Terms of Use and Access"
LICENCE_URL = "https://archaeologydataservice.ac.uk/about/policies/use-access-to-data/ads-terms-of-use-and-access/"
COMMERCIAL_OK = 0

# Primary drawing/plan/sketch media types ordered by tracing suitability.
DRAWING_MEDIA_PREFERENCE: dict[str, int] = {
    "13": 0,  # Beckensall Drawing
    "7": 1,   # Plan Sketch
    "5": 2,   # General Sketch
}
CUP_ONLY_GROUP_IDS = {"1", "10"}
EXCLUDED_NON_CUP_TYPE_IDS = {"118"}  # Random peck marks


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_media_url(server_path: str, file_name: str) -> str:
    sp = "/" + server_path.strip().strip("/")
    return f"{ADS_DATA_BASE}{sp}/jpg/{file_name.strip()}"


def inspect_jpeg(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        fmt = im.format
        im.verify()
    if fmt != "JPEG":
        raise ValueError(f"Expected JPEG image for {path}, got {fmt}")
    with Image.open(path) as im:
        w, h = im.size
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid image dimensions for {path}: {(w, h)}")
    return int(w), int(h)


def default_fetcher(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Petroglyf-ERA-Pilot/1.0 (open research staging)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if getattr(resp, "status", 200) != 200:
            raise RuntimeError(f"HTTP {resp.status} for {url}")
        data = resp.read()
        content_len = resp.headers.get("Content-Length") if getattr(resp, "headers", None) else None
        if content_len is not None and int(content_len) != len(data):
            raise RuntimeError(f"Truncated download for {url}: got {len(data)} bytes, Content-Length={content_len}")
        return data


def check_catalog_overlap(
    catalog_db_path: Path,
    candidate_source_ids: list[str] | None = None,
    candidate_sha256s: list[str] | None = None,
) -> dict[str, Any]:
    """Query read-only data/catalog.sqlite3 for any existing ERA/GB/source overlap."""
    db_uri = catalog_db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(db_uri, uri=True)) as db:
        era_sources = db.execute(
            "SELECT count(*) FROM sources WHERE lower(coalesce(source_archive,'')) LIKE '%era%'"
        ).fetchone()[0]
        gb_sites = db.execute(
            "SELECT count(*) FROM sites WHERE country IN ('GB', 'UK')"
        ).fetchone()[0]

        matched_sources: list[str] = []
        if candidate_source_ids:
            placeholders = ",".join("?" for _ in candidate_source_ids)
            matched_sources = [
                r[0]
                for r in db.execute(
                    f"SELECT source_id FROM sources WHERE source_id IN ({placeholders})",
                    tuple(candidate_source_ids),
                ).fetchall()
            ]

        matched_shas: list[str] = []
        if candidate_sha256s:
            placeholders = ",".join("?" for _ in candidate_sha256s)
            matched_shas = [
                r[0]
                for r in db.execute(
                    f"SELECT sha256 FROM sources WHERE sha256 IN ({placeholders})",
                    tuple(candidate_sha256s),
                ).fetchall()
            ]

    return {
        "existing_era_archive_sources": int(era_sources),
        "existing_gb_uk_sites": int(gb_sites),
        "matched_source_ids": sorted(matched_sources),
        "matched_sha256s": sorted(matched_shas),
    }


def load_era_candidates(era_dir: Path) -> dict[str, Any]:
    """Join ERA CSV tables and rank eligible public drawing panels with non-cup motifs."""
    era_dir = Path(era_dir)
    panels_rows = _load_csv(era_dir / "ERA_PANELS.csv")
    motif_types = {r["MOTIF_TYPE_ID"].strip(): r for r in _load_csv(era_dir / "ERA_MOTIF_TYPES.csv")}
    motif_groups = {r["MOTIF_GROUP_ID"].strip(): r["NAME"].strip() for r in _load_csv(era_dir / "ERA_MOTIF_GROUPS.csv")}
    mt_to_group = {
        r["MOTIF_TYPE_ID"].strip(): r["MOTIF_GROUP_ID"].strip()
        for r in _load_csv(era_dir / "ERA_MOTIF_TYPE_GROUP_ASSIGN.csv")
    }
    media_types = {r["MEDIA_TYPE_ID"].strip(): r["NAME"].strip() for r in _load_csv(era_dir / "ERA_MEDIA_TYPES.csv")}

    identifiers = {r["PANEL_ID"].strip(): r for r in _load_csv(era_dir / "ERA_IDENTIFIERS.csv")}
    other_ids: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in _load_csv(era_dir / "ERA_OTHER_IDENTIFIERS.csv"):
        other_ids[r["PANEL_ID"].strip()].append(
            {
                "identifier": r.get("IDENTIFIER", "").strip(),
                "source": r.get("SOURCE", "").strip(),
            }
        )

    spatial = {r["PANEL_ID"].strip(): r for r in _load_csv(era_dir / "ERA_SPATIAL.csv")}

    motifs_by_panel: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in _load_csv(era_dir / "ERA_MOTIFS.csv"):
        pid = r["PANEL_ID"].strip()
        mtid = r["MOTIF_TYPE_ID"].strip()
        raw_val = r["VALUE"].strip()
        count = int(raw_val) if raw_val else 0
        if count <= 0:
            continue
        gid = mt_to_group.get(mtid, "")
        is_cup_only = gid in CUP_ONLY_GROUP_IDS or mtid in EXCLUDED_NON_CUP_TYPE_IDS
        motifs_by_panel[pid].append(
            {
                "motif_type_id": mtid,
                "motif_type_name": motif_types.get(mtid, {}).get("NAME", "").strip(),
                "motif_group_id": gid or None,
                "motif_group_name": motif_groups.get(gid) if gid else None,
                "count": count,
                "is_cup_only": is_cup_only,
            }
        )

    drawing_media_by_panel: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in _load_csv(era_dir / "ERA_MEDIA.csv"):
        mtype = r["MEDIA_TYPE_ID"].strip()
        if mtype not in DRAWING_MEDIA_PREFERENCE:
            continue
        fname = r["FILE_NAME"].strip()
        if Path(fname).suffix.lower() not in (".jpg", ".jpeg"):
            continue
        pid = r["PANEL_ID"].strip()
        drawing_media_by_panel[pid].append(
            {
                "media_id": r["MEDIA_ID"].strip(),
                "media_type_id": mtype,
                "media_type_name": media_types.get(mtype, ""),
                "file_name": fname,
                "file_size": int(r["FILE_SIZE"]) if r["FILE_SIZE"].strip() else 0,
                "server_path": r["SERVER_PATH"].strip(),
                "title": r.get("TITLE", "").strip(),
                "description": r.get("DESCRIPTION", "").strip(),
                "created": r.get("CREATED", "").strip(),
                "download_url": build_media_url(r["SERVER_PATH"], fname),
            }
        )

    candidates: list[dict[str, Any]] = []
    for p in panels_rows:
        pid = p["PANEL_ID"].strip()
        if p["IS_PUBLIC"].strip() != "1":
            continue
        d_media = drawing_media_by_panel.get(pid, [])
        if not d_media:
            continue
        m_list = motifs_by_panel.get(pid, [])
        non_cup = sum(m["count"] for m in m_list if not m["is_cup_only"])
        cup_only = sum(m["count"] for m in m_list if m["is_cup_only"])
        total = non_cup + cup_only
        if non_cup <= 0:
            continue

        best_media = min(
            d_media,
            key=lambda m: (
                DRAWING_MEDIA_PREFERENCE[m["media_type_id"]],
                -m["file_size"],
                int(m["media_id"]),
            ),
        )
        ident = identifiers.get(pid, {})
        sp = spatial.get(pid, {})
        candidates.append(
            {
                "panel_id": pid,
                "era_id": p["ERA_ID"].strip() or None,
                "beckensall_id": p["BECKENSALL_ID"].strip() or None,
                "panel_name": p["PANEL_NAME"].strip(),
                "panel_number": p["PANEL_NUMBER"].strip() or None,
                "archive_folder": p["ARCHIVE_FOLDER"].strip() or None,
                "non_cup_motif_count": non_cup,
                "cup_motif_count": cup_only,
                "total_motif_count": total,
                "motifs": sorted(m_list, key=lambda m: (-m["count"], int(m["motif_type_id"]))),
                "best_media": best_media,
                "drawing_media_count": len(d_media),
                "identifiers": {
                    "era_panel_id": pid,
                    "era_id": p["ERA_ID"].strip() or None,
                    "beckensall_id": p["BECKENSALL_ID"].strip() or None,
                    "nmr": ident.get("NMR", "").strip() or None,
                    "sam": ident.get("SAM", "").strip() or None,
                    "her_1": ident.get("HER_1", "").strip() or None,
                    "her_1_src": ident.get("HER_1_SRC", "").strip() or None,
                    "her_2": ident.get("HER_2", "").strip() or None,
                    "her_2_src": ident.get("HER_2_SRC", "").strip() or None,
                    "museum_name": ident.get("MUSEUM_NAME", "").strip() or None,
                    "museum_acc_number": ident.get("MUSEUM_ACC_NUMBER", "").strip() or None,
                    "other_identifiers": other_ids.get(pid, []),
                },
                "spatial": {
                    "county": sp.get("COUNTY", "").strip() or None,
                    "district": sp.get("DISTRICT", "").strip() or None,
                    "parish": sp.get("PARISH", "").strip() or None,
                    "osgb_tile": sp.get("OSGB_TILE", "").strip() or None,
                    "osgb_x": sp.get("OSGB_X", "").strip() or None,
                    "osgb_y": sp.get("OSGB_Y", "").strip() or None,
                    "easting": int(sp["EASTING"]) if sp.get("EASTING", "").strip() else None,
                    "northing": int(sp["NORTHING"]) if sp.get("NORTHING", "").strip() else None,
                    "latitude": float(sp["LATITUDE"]) if sp.get("LATITUDE", "").strip() else None,
                    "longitude": float(sp["LONGITUDE"]) if sp.get("LONGITUDE", "").strip() else None,
                    "altitude_m": float(sp["ALTITUDE"]) if sp.get("ALTITUDE", "").strip() else None,
                },
            }
        )

    candidates.sort(
        key=lambda c: (
            DRAWING_MEDIA_PREFERENCE[c["best_media"]["media_type_id"]],
            -c["non_cup_motif_count"],
            -c["total_motif_count"],
            int(c["panel_id"]),
        )
    )
    return {
        "total_panels": len(panels_rows),
        "eligible_panels_count": len(candidates),
        "eligible_by_best_media_type": dict(
            sorted(Counter(c["best_media"]["media_type_name"] for c in candidates).items())
        ),
        "candidates": candidates,
    }


def prepare_pilot(
    era_dir: Path = DEFAULT_ERA_DIR,
    staging_dir: Path = DEFAULT_STAGING_DIR,
    catalog_db_path: Path = DEFAULT_CATALOG_DB,
    limit: int = 30,
    fetcher: Callable[[str], bytes] = default_fetcher,
    force_download: bool = False,
) -> dict[str, Any]:
    """Select top N eligible ERA drawing panels, download raw JPGs, and emit manifest + report."""
    era_dir = Path(era_dir)
    staging_dir = Path(staging_dir)
    catalog_db_path = Path(catalog_db_path)

    loaded = load_era_candidates(era_dir)
    selected = loaded["candidates"][:limit]
    if len(selected) < limit:
        raise ValueError(f"Requested {limit} panels, found only {len(selected)} eligible candidates")

    raw_dir = staging_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    expected_filenames = {c["best_media"]["file_name"] for c in selected}
    for stale in raw_dir.glob("*.jpg"):
        if stale.name not in expected_filenames:
            stale.unlink()

    items: list[dict[str, Any]] = []
    downloaded_new = 0
    reused_cached = 0

    for rank, cand in enumerate(selected, start=1):
        media = cand["best_media"]
        fname = media["file_name"]
        dest = raw_dir / fname
        expected_size = media["file_size"]

        if not force_download and dest.is_file() and dest.stat().st_size > 0:
            payload = dest.read_bytes()
            reused_cached += 1
        else:
            payload = fetcher(media["download_url"])
            if not payload:
                raise ValueError(f"Empty download payload for {fname}")
            dest.write_bytes(payload)
            downloaded_new += 1

        width_px, height_px = inspect_jpeg(dest)
        file_sha = sha256_bytes(payload)
        source_id = f"era_{cand['panel_id']}_{media['media_id']}"

        items.append(
            {
                "rank": rank,
                "source_id": source_id,
                "source_archive": SOURCE_ARCHIVE,
                "collection_doi": COLLECTION_DOI,
                "panel_id": cand["panel_id"],
                "era_id": cand["era_id"],
                "beckensall_id": cand["beckensall_id"],
                "panel_name": cand["panel_name"],
                "panel_number": cand["panel_number"],
                "site": cand["panel_name"],
                "country": "GB",
                "region": cand["spatial"]["county"],
                "licence": LICENCE,
                "licence_label": LICENCE_LABEL,
                "licence_url": LICENCE_URL,
                "commercial_ok": COMMERCIAL_OK,
                "media_id": media["media_id"],
                "media_type_id": media["media_type_id"],
                "media_type_name": media["media_type_name"],
                "media_type": "bw_tracing",
                "source_url": COLLECTION_URL,
                "download_url": media["download_url"],
                "raw_path": f"raw/{fname}",
                "file_name": fname,
                "bytes": len(payload),
                "csv_file_size": expected_size,
                "file_size_matches_csv": len(payload) == expected_size,
                "sha256": file_sha,
                "width_px": width_px,
                "height_px": height_px,
                "non_cup_motif_count": cand["non_cup_motif_count"],
                "cup_motif_count": cand["cup_motif_count"],
                "total_motif_count": cand["total_motif_count"],
                "drawing_media_count": cand["drawing_media_count"],
                "motifs": cand["motifs"],
                "identifiers": cand["identifiers"],
                "spatial": cand["spatial"],
            }
        )

    overlap = check_catalog_overlap(
        catalog_db_path,
        candidate_source_ids=[it["source_id"] for it in items],
        candidate_sha256s=[it["sha256"] for it in items],
    )
    if overlap["matched_source_ids"] or overlap["matched_sha256s"]:
        raise ValueError(f"Unexpected catalog overlap for ERA pilot: {overlap}")

    manifest = {
        "schema_version": 1,
        "source_archive": SOURCE_ARCHIVE,
        "collection_doi": COLLECTION_DOI,
        "collection_url": COLLECTION_URL,
        "licence": LICENCE,
        "licence_label": LICENCE_LABEL,
        "licence_url": LICENCE_URL,
        "commercial_ok": COMMERCIAL_OK,
        "country": "GB",
        "selection_policy": {
            "public_only": True,
            "require_non_cup_motifs": True,
            "media_preference_order": ["13_beckensall_drawing", "7_plan_sketch", "5_general_sketch"],
            "limit": limit,
        },
        "catalog_overlap": overlap,
        "items": items,
    }
    manifest_bytes = canonical_json_bytes(manifest)
    (staging_dir / "manifest.json").write_bytes(manifest_bytes)

    report = {
        "source_archive": SOURCE_ARCHIVE,
        "collection_doi": COLLECTION_DOI,
        "licence": LICENCE,
        "commercial_ok": COMMERCIAL_OK,
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "counts": {
            "total_era_panels": loaded["total_panels"],
            "eligible_drawing_panels_with_non_cup_motifs": loaded["eligible_panels_count"],
            "selected_panels": len(items),
            "downloaded_new": downloaded_new,
            "reused_cached": reused_cached,
            "total_bytes": sum(it["bytes"] for it in items),
            "selected_non_cup_motifs_sum": sum(it["non_cup_motif_count"] for it in items),
            "selected_cup_motifs_sum": sum(it["cup_motif_count"] for it in items),
            "selected_total_motifs_sum": sum(it["total_motif_count"] for it in items),
            "selected_with_nmr": sum(1 for it in items if it["identifiers"]["nmr"]),
            "selected_with_sam": sum(1 for it in items if it["identifiers"]["sam"]),
            "selected_with_her1": sum(1 for it in items if it["identifiers"]["her_1"]),
        },
        "eligible_by_best_media_type": loaded["eligible_by_best_media_type"],
        "selected_by_media_type": dict(sorted(Counter(it["media_type_name"] for it in items).items())),
        "catalog_overlap": overlap,
        "selected_sha256s": [
            {
                "rank": it["rank"],
                "source_id": it["source_id"],
                "panel_id": it["panel_id"],
                "panel_name": it["panel_name"],
                "file_name": it["file_name"],
                "bytes": it["bytes"],
                "width_px": it["width_px"],
                "height_px": it["height_px"],
                "sha256": it["sha256"],
            }
            for it in items
        ],
    }
    (staging_dir / "report.json").write_bytes(canonical_json_bytes(report))
    return report


def validate_staging(staging_dir: Path = DEFAULT_STAGING_DIR) -> dict[str, Any]:
    """Independently verify staged ERA raw JPGs, dimensions, checksums, and licence fields."""
    staging_dir = Path(staging_dir)
    manifest = json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_archive"] == SOURCE_ARCHIVE
    assert manifest["licence"] == LICENCE
    assert manifest["commercial_ok"] == 0

    seen_ids: set[str] = set()
    seen_shas: set[str] = set()
    for item in manifest["items"]:
        assert item["commercial_ok"] == 0
        assert item["licence"] == LICENCE
        assert item["non_cup_motif_count"] > 0
        assert item["source_id"] not in seen_ids
        seen_ids.add(item["source_id"])

        raw_file = staging_dir / item["raw_path"]
        assert raw_file.is_file(), f"Missing staged file: {raw_file}"
        raw_bytes = raw_file.read_bytes()
        assert len(raw_bytes) == item["bytes"] and len(raw_bytes) > 0
        actual_sha = sha256_bytes(raw_bytes)
        assert actual_sha == item["sha256"]
        assert actual_sha not in seen_shas
        seen_shas.add(actual_sha)

        w, h = inspect_jpeg(raw_file)
        assert (w, h) == (item["width_px"], item["height_px"])

    return {
        "status": "ok",
        "items_verified": len(manifest["items"]),
        "total_bytes": sum(it["bytes"] for it in manifest["items"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare ERA (England's Rock Art) P0 drawing pilot.")
    parser.add_argument("action", choices=["prepare", "check"], default="prepare", nargs="?")
    parser.add_argument("--era-dir", type=Path, default=DEFAULT_ERA_DIR)
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING_DIR)
    parser.add_argument("--catalog-db", type=Path, default=DEFAULT_CATALOG_DB)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.action == "prepare":
        report = prepare_pilot(
            era_dir=args.era_dir,
            staging_dir=args.staging_dir,
            catalog_db_path=args.catalog_db,
            limit=args.limit,
            force_download=args.force,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        summary = validate_staging(args.staging_dir)
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
