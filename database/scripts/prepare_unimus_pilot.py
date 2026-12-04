"""Reproducible net-new drawing/tracing preparer for #8 UniMus (KHM/UM/VM).

Reads the local -foto.zip metadata dumps in .local/pilots/unimus/, separates
CC BY-SA 4.0 museums (KHM, UM, VM; commercial_ok=1) from CC BY-NC-ND 3.0
museums (AM, UMAK; commercial_ok=0, counted in report only and never mixed),
deduplicates against all existing unimus:* sources and SHA-256 checksums in
read-only data/catalog.sqlite3, downloads up to N verified net-new drawing/
tracing JPEGs via web_hent_bilde.php?id={mediagruppe_id}&type=jpeg into
.local/pilots/unimus/staging/raw/, and writes manifest.json and report.json.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Callable
import urllib.error
import urllib.request
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UNIMUS_DIR = ROOT / ".local/pilots/unimus"
DEFAULT_STAGING_DIR = ROOT / ".local/pilots/unimus/staging"
DEFAULT_CATALOG_DB = ROOT / "data/catalog.sqlite3"

SOURCE_ARCHIVE = "unimus"
LICENCE_BY_SA = "cc-by-sa-4.0"
LICENCE_BY_SA_LABEL = "CC BY-SA 4.0"
LICENCE_BY_SA_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
COMMERCIAL_OK = 1

CC_BY_SA_ZIPS = ("khm-foto.zip", "um-foto.zip", "vm-foto.zip")
CC_BY_NC_ND_ZIPS = ("am-foto.zip", "umak-foto.zip")

ROCK_ART_RE = re.compile(r"helleristning|bergkunst|bergmal|bergm[aå]ling|sk[aå]lgrop|petroglyf", re.I)
DRAWING_RE = re.compile(r"kalkering|tegning|teikning|skisse|avtegning|tracing|drawing", re.I)
TRACING_PRIORITY_RE = re.compile(r"kalkering|avtegning|tegning|teikning", re.I)
EXCLUDE_PHOTO_RE = re.compile(
    r"oppmaling\s+f[øo]r\s+kalkering|forberedelse\s+til\s+kalkering|arbeidsbilde|"
    r"ikke\s+p[aå]\s+.*kalkering|kalkerer\b|i\s+arbeid\s+med|under\s+kalkering|"
    r"utstyr\s+for\s+kalkering|plast\s+for\s+kalkering|oppkrittet|skj[øo]tsel|etter\s+kalkering",
    re.I,
)
ACCESSION_RE = re.compile(r"^([A-Za-z]{1,4}[_-]?[A-Za-z]?\d{3,6})")
ASKELADDEN_RE = re.compile(r"(?:askeladden|lok(?:alitet)?(?:\s*id|\s*nr)?)\s*[:#]?\s*(\d{4,7}(?:-\d+)?)", re.I)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_image_url(mediagruppe_id: int | str) -> str:
    return f"https://www.unimus.no/felles/bilder/web_hent_bilde.php?id={mediagruppe_id}&type=jpeg"


def build_portal_url(media_uuid: str) -> str:
    return f"https://www.unimus.no/portal/#/photos/{media_uuid}"


class OversizeImageError(ValueError):
    """Image exceeds Pillow's decompression-bomb pixel limit; it is skipped, never decoded."""


def inspect_jpeg(path: Path) -> tuple[int, int]:
    try:
        with Image.open(path) as im:
            fmt = im.format
            im.verify()
        if fmt != "JPEG":
            raise ValueError(f"Expected JPEG image for {path}, got {fmt}")
        with Image.open(path) as im:
            w, h = im.size
    except Image.DecompressionBombError as exc:
        raise OversizeImageError(str(exc)) from exc
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid image dimensions for {path}: {(w, h)}")
    return int(w), int(h)


def default_fetcher(url: str, timeout: int = 30, max_retries: int = 5) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Petroglyf-UniMus-Pilot/1.0 (open research staging)"},
    )
    for attempt in range(max_retries):
        if attempt > 0:
            time.sleep(min(2.0 * (2 ** (attempt - 1)), 20.0))
        else:
            time.sleep(0.6)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if getattr(resp, "status", 200) != 200:
                    raise RuntimeError(f"HTTP {resp.status} for {url}")
                data = resp.read()
                content_len = resp.headers.get("Content-Length") if getattr(resp, "headers", None) else None
                if content_len is not None and int(content_len) != len(data):
                    raise RuntimeError(f"Truncated download for {url}: got {len(data)}, Content-Length={content_len}")
                return data
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt + 1 < max_retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.isdigit():
                    time.sleep(min(float(retry_after), 20.0))
                continue
            raise
    raise RuntimeError(f"Exhausted retries for {url}")


def read_foto_zip(zip_path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(zip_path) as zf:
        json_names = [n for n in zf.namelist() if n.lower().endswith(".json")]
        if not json_names:
            raise ValueError(f"No JSON payload in {zip_path}")
        return json.loads(zf.read(json_names[0]).decode("utf-8"))


def load_catalog_existing(catalog_db_path: Path) -> dict[str, Any]:
    """Load existing unimus:* source IDs, source URLs, SHA-256s, and NO sites (read-only)."""
    db_uri = catalog_db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(db_uri, uri=True)) as db:
        unimus_source_ids: set[str] = set()
        unimus_uuids: set[str] = set()
        for sid, url in db.execute(
            "SELECT source_id, source_url FROM sources WHERE source_archive='unimus'"
        ):
            unimus_source_ids.add(sid)
            if url and "/photos/" in url:
                unimus_uuids.add(url.rsplit("/photos/", 1)[-1].strip())
        all_source_shas = {r[0] for r in db.execute("SELECT sha256 FROM sources WHERE sha256 IS NOT NULL")}
        no_sites_by_place: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for uid, ask_id, sname, kommune, fylke in db.execute(
            "SELECT site_uid, askeladden_id, site_name, parish_or_kommune, region_or_fylke "
            "FROM sites WHERE country='NO'"
        ):
            if sname and kommune:
                no_sites_by_place[(kommune.strip().lower(), sname.strip().lower())].append(
                    {"site_uid": uid, "askeladden_id": ask_id, "site_name": sname, "kommune": kommune, "fylke": fylke}
                )
    return {
        "unimus_source_ids": unimus_source_ids,
        "unimus_uuids": unimus_uuids,
        "all_source_shas": all_source_shas,
        "no_sites_by_place": no_sites_by_place,
    }


def extract_accession(filename: str) -> str | None:
    m = ACCESSION_RE.match(filename.strip())
    return m.group(1) if m else None


def extract_askeladden_id(text: str) -> str | None:
    m = ASKELADDEN_RE.search(text)
    return m.group(1) if m else None


def classify_record(rec: dict[str, Any]) -> tuple[bool, bool]:
    """Return (is_rock_art, is_strict_drawing)."""
    blob = " ".join(
        [
            str(rec.get("title") or ""),
            str(rec.get("motif") or ""),
            " ".join(rec.get("keywords") or []),
        ]
    )
    if not ROCK_ART_RE.search(blob):
        return False, False
    is_drawing = bool(DRAWING_RE.search(blob)) and not bool(EXCLUDE_PHOTO_RE.search(blob))
    return True, is_drawing


def scan_unimus_dumps(
    unimus_dir: Path,
    catalog_db_path: Path,
    include_nc_nd_stats: bool = True,
) -> dict[str, Any]:
    """Scan local -foto.zip dumps, deduplicate against catalog.sqlite3, and rank CC BY-SA 4.0 candidates."""
    unimus_dir = Path(unimus_dir)
    existing = load_catalog_existing(catalog_db_path)

    cc_by_sa_candidates: list[dict[str, Any]] = []
    museum_stats: dict[str, dict[str, int]] = {}
    nc_nd_summary: dict[str, dict[str, Any]] = {}

    zip_files = list(CC_BY_SA_ZIPS)
    if include_nc_nd_stats:
        for z in CC_BY_NC_ND_ZIPS:
            if (unimus_dir / z).is_file():
                zip_files.append(z)

    for zname in zip_files:
        zpath = unimus_dir / zname
        records = read_foto_zip(zpath)
        rock_total = 0
        all_overlap_total = 0
        overlap_total = 0
        draw_total = 0
        draw_new = 0
        draw_overlap = 0
        licenses: Counter[str] = Counter()

        for rec in records:
            museum = str(rec.get("museum") or "").strip()
            mgid = int(rec["mediagruppe_id"])
            uuid = str(rec.get("mediaObjectUuid") or "").strip()
            sid = f"unimus:{museum}:{mgid}"
            in_cat = sid in existing["unimus_source_ids"] or uuid in existing["unimus_uuids"]
            if in_cat:
                all_overlap_total += 1

            is_rock, is_draw = classify_record(rec)
            if not is_rock:
                continue
            rock_total += 1
            lic = str(rec.get("license") or "").strip()
            licenses[lic] += 1

            if in_cat:
                overlap_total += 1
            if not is_draw:
                continue
            draw_total += 1
            if in_cat:
                draw_overlap += 1
                continue
            draw_new += 1

            if zname not in CC_BY_SA_ZIPS or lic != LICENCE_BY_SA_LABEL:
                continue

            places = rec.get("places") or []
            primary_place = places[0] if places else {}
            kommune = str(primary_place.get("municipality") or "").strip()
            place_name = str(primary_place.get("placeName") or primary_place.get("cadastralName") or "").strip()
            county = str(primary_place.get("county") or "").strip()
            blob = " ".join(
                [
                    str(rec.get("title") or ""),
                    str(rec.get("motif") or ""),
                    " ".join(rec.get("keywords") or []),
                ]
            )
            ask_id = extract_askeladden_id(blob)
            site_matches = (
                existing["no_sites_by_place"].get((kommune.lower(), place_name.lower()), [])
                if kommune and place_name
                else []
            )
            fname = str(rec.get("filename") or "").strip()
            cc_by_sa_candidates.append(
                {
                    "source_id": sid,
                    "museum": museum,
                    "mediagruppe_id": mgid,
                    "media_object_uuid": uuid,
                    "filename": fname,
                    "accession_code": extract_accession(fname),
                    "askeladden_id": ask_id,
                    "site_candidates": site_matches,
                    "title": rec.get("title"),
                    "motif": rec.get("motif"),
                    "keywords": rec.get("keywords") or [],
                    "places": places,
                    "site": place_name or None,
                    "municipality": kommune or None,
                    "region": county or None,
                    "country": "NO",
                    "persons": rec.get("persons") or [],
                    "photographers": rec.get("photographers") or [],
                    "licence": LICENCE_BY_SA,
                    "licence_label": LICENCE_BY_SA_LABEL,
                    "licence_url": LICENCE_BY_SA_URL,
                    "commercial_ok": COMMERCIAL_OK,
                    "source_url": build_portal_url(uuid),
                    "download_url": build_image_url(mgid),
                    "_priority": (
                        0 if TRACING_PRIORITY_RE.search(blob) else 1,
                        0 if places else 1,
                        0 if "kalkering" in blob.lower() else 1,
                        museum,
                        mgid,
                    ),
                }
            )

        stats = {
            "total_media": len(records),
            "all_catalog_overlap_in_zip": all_overlap_total,
            "rock_art_records": rock_total,
            "overlap_with_catalog": overlap_total,
            "strict_drawing_total": draw_total,
            "strict_drawing_already_in_catalog": draw_overlap,
            "strict_drawing_net_new": draw_new,
        }
        if zname in CC_BY_SA_ZIPS:
            museum_stats[zname] = stats
        else:
            nc_nd_summary[zname] = {**stats, "licenses": dict(sorted(licenses.items())), "commercial_ok": 0}

    cc_by_sa_candidates.sort(key=lambda c: c["_priority"])
    for c in cc_by_sa_candidates:
        c.pop("_priority", None)

    return {
        "existing_unimus_sources_count": len(existing["unimus_source_ids"]),
        "existing_source_shas": existing["all_source_shas"],
        "cc_by_sa_museum_stats": museum_stats,
        "cc_by_nc_nd_report_only": nc_nd_summary,
        "cc_by_sa_net_new_drawings": cc_by_sa_candidates,
    }


def prepare_pilot(
    unimus_dir: Path = DEFAULT_UNIMUS_DIR,
    staging_dir: Path = DEFAULT_STAGING_DIR,
    catalog_db_path: Path = DEFAULT_CATALOG_DB,
    limit: int = 30,
    fetcher: Callable[[str], bytes] = default_fetcher,
    force_download: bool = False,
    include_nc_nd_stats: bool = True,
) -> dict[str, Any]:
    """Download up to N verified net-new CC BY-SA 4.0 UniMus drawing JPEGs and emit manifest + report."""
    unimus_dir = Path(unimus_dir)
    staging_dir = Path(staging_dir)
    catalog_db_path = Path(catalog_db_path)

    scanned = scan_unimus_dumps(unimus_dir, catalog_db_path, include_nc_nd_stats=include_nc_nd_stats)
    candidates = scanned["cc_by_sa_net_new_drawings"]
    if len(candidates) < limit:
        raise ValueError(f"Requested {limit} candidates, found only {len(candidates)} net-new CC BY-SA 4.0 drawings")

    raw_dir = staging_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    items: list[dict[str, Any]] = []
    seen_shas = set(scanned["existing_source_shas"])
    skipped_sha_duplicates: list[dict[str, Any]] = []
    skipped_oversize: list[dict[str, Any]] = []
    skipped_fetch_or_format_errors: list[dict[str, Any]] = []
    downloaded_new = 0
    reused_cached = 0

    for cand in candidates:
        if len(items) >= limit:
            break
        fname = f"{cand['museum']}_{cand['mediagruppe_id']}.jpg"
        dest = raw_dir / fname

        if not force_download and dest.is_file() and dest.stat().st_size > 0:
            payload = dest.read_bytes()
            was_cached = True
        else:
            try:
                payload = fetcher(cand["download_url"])
            except Exception as exc:
                skipped_fetch_or_format_errors.append(
                    {"source_id": cand["source_id"], "url": cand["download_url"], "reason": str(exc)}
                )
                continue
            if not payload:
                skipped_fetch_or_format_errors.append(
                    {"source_id": cand["source_id"], "url": cand["download_url"], "reason": "Empty JPEG response"}
                )
                continue
            dest.write_bytes(payload)
            was_cached = False

        file_sha = sha256_bytes(payload)
        if file_sha in seen_shas:
            if not was_cached and dest.is_file():
                dest.unlink()
            skipped_sha_duplicates.append({"source_id": cand["source_id"], "sha256": file_sha})
            continue

        try:
            width_px, height_px = inspect_jpeg(dest)
        except OversizeImageError as exc:
            dest.unlink()
            skipped_oversize.append({"source_id": cand["source_id"], "bytes": len(payload), "reason": str(exc)})
            continue
        except Exception as exc:
            dest.unlink()
            skipped_fetch_or_format_errors.append(
                {"source_id": cand["source_id"], "url": cand["download_url"], "reason": str(exc)}
            )
            continue
        seen_shas.add(file_sha)
        if was_cached:
            reused_cached += 1
        else:
            downloaded_new += 1

        rank = len(items) + 1
        items.append(
            {
                "rank": rank,
                "source_id": cand["source_id"],
                "source_archive": SOURCE_ARCHIVE,
                "museum": cand["museum"],
                "mediagruppe_id": cand["mediagruppe_id"],
                "media_object_uuid": cand["media_object_uuid"],
                "original_filename": cand["filename"],
                "accession_code": cand["accession_code"],
                "askeladden_id": cand["askeladden_id"],
                "site_candidates": cand["site_candidates"],
                "site": cand["site"],
                "municipality": cand["municipality"],
                "region": cand["region"],
                "country": cand["country"],
                "title": cand["title"],
                "motif": cand["motif"],
                "keywords": cand["keywords"],
                "places": cand["places"],
                "persons": cand["persons"],
                "photographers": cand["photographers"],
                "media_type": "bw_tracing",
                "licence": LICENCE_BY_SA,
                "licence_label": LICENCE_BY_SA_LABEL,
                "licence_url": LICENCE_BY_SA_URL,
                "commercial_ok": COMMERCIAL_OK,
                "source_url": cand["source_url"],
                "download_url": cand["download_url"],
                "raw_path": f"raw/{fname}",
                "file_name": fname,
                "bytes": len(payload),
                "sha256": file_sha,
                "width_px": width_px,
                "height_px": height_px,
            }
        )

    if len(items) < limit:
        raise ValueError(f"Could only stage {len(items)} unique net-new JPEGs (requested {limit})")

    expected_files = {it["file_name"] for it in items}
    for stale in raw_dir.glob("*.jpg"):
        if stale.name not in expected_files:
            stale.unlink()

    manifest = {
        "schema_version": 1,
        "source_archive": SOURCE_ARCHIVE,
        "included_museums": ["KHM", "UM", "VM"],
        "excluded_noncommercial_museums": ["AM", "UMAK"],
        "licence": LICENCE_BY_SA,
        "licence_label": LICENCE_BY_SA_LABEL,
        "licence_url": LICENCE_BY_SA_URL,
        "commercial_ok": COMMERCIAL_OK,
        "country": "NO",
        "items": items,
    }
    manifest_bytes = canonical_json_bytes(manifest)
    (staging_dir / "manifest.json").write_bytes(manifest_bytes)

    report = {
        "source_archive": SOURCE_ARCHIVE,
        "licence": LICENCE_BY_SA,
        "commercial_ok": COMMERCIAL_OK,
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "counts": {
            "existing_unimus_sources_in_catalog": scanned["existing_unimus_sources_count"],
            "cc_by_sa_net_new_drawing_candidates": len(candidates),
            "selected_items": len(items),
            "downloaded_new": downloaded_new,
            "reused_cached": reused_cached,
            "skipped_sha_duplicates": len(skipped_sha_duplicates),
            "skipped_oversize_images": len(skipped_oversize),
            "skipped_fetch_or_format_errors": len(skipped_fetch_or_format_errors),
            "total_bytes": sum(it["bytes"] for it in items),
            "selected_with_accession_code": sum(1 for it in items if it["accession_code"]),
            "selected_with_places": sum(1 for it in items if it["places"]),
            "selected_with_site_candidates": sum(1 for it in items if it["site_candidates"]),
        },
        "selected_by_museum": dict(sorted(Counter(it["museum"] for it in items).items())),
        "cc_by_sa_museum_stats": scanned["cc_by_sa_museum_stats"],
        "cc_by_nc_nd_report_only": scanned["cc_by_nc_nd_report_only"],
        "skipped_sha_duplicates": skipped_sha_duplicates,
        "skipped_oversize_images": skipped_oversize,
        "skipped_fetch_or_format_errors": skipped_fetch_or_format_errors,
        "selected_sha256s": [
            {
                "rank": it["rank"],
                "source_id": it["source_id"],
                "museum": it["museum"],
                "mediagruppe_id": it["mediagruppe_id"],
                "media_object_uuid": it["media_object_uuid"],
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
    """Independently verify staged UniMus JPEGs, SHA-256s, dimensions, and CC BY-SA 4.0 terms."""
    staging_dir = Path(staging_dir)
    manifest = json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_archive"] == SOURCE_ARCHIVE
    assert manifest["licence"] == LICENCE_BY_SA
    assert manifest["commercial_ok"] == 1
    assert set(manifest["included_museums"]) == {"KHM", "UM", "VM"}

    seen_ids: set[str] = set()
    seen_uuids: set[str] = set()
    seen_shas: set[str] = set()
    for it in manifest["items"]:
        assert it["museum"] in ("KHM", "UM", "VM")
        assert it["licence"] == LICENCE_BY_SA
        assert it["commercial_ok"] == 1
        assert it["source_id"] not in seen_ids
        assert it["media_object_uuid"] not in seen_uuids
        seen_ids.add(it["source_id"])
        seen_uuids.add(it["media_object_uuid"])

        raw_file = staging_dir / it["raw_path"]
        assert raw_file.is_file(), f"Missing staged file: {raw_file}"
        raw_bytes = raw_file.read_bytes()
        assert len(raw_bytes) == it["bytes"] and len(raw_bytes) > 0
        sha = sha256_bytes(raw_bytes)
        assert sha == it["sha256"]
        assert sha not in seen_shas
        seen_shas.add(sha)

        w, h = inspect_jpeg(raw_file)
        assert (w, h) == (it["width_px"], it["height_px"])

    return {
        "status": "ok",
        "items_verified": len(manifest["items"]),
        "total_bytes": sum(it["bytes"] for it in manifest["items"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare net-new CC BY-SA 4.0 UniMus drawing pilot.")
    parser.add_argument("action", choices=["prepare", "check"], default="prepare", nargs="?")
    parser.add_argument("--unimus-dir", type=Path, default=DEFAULT_UNIMUS_DIR)
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING_DIR)
    parser.add_argument("--catalog-db", type=Path, default=DEFAULT_CATALOG_DB)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.action == "prepare":
        report = prepare_pilot(
            unimus_dir=args.unimus_dir,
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
