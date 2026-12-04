"""Unit and integration tests for scripts/prepare_era_pilot.py."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_era_pilot as era  # noqa: E402


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _make_jpeg_bytes(width: int, height: int, color: tuple[int, int, int] = (20, 20, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _create_empty_catalog_db(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE sites (site_uid TEXT PRIMARY KEY, country TEXT);
        CREATE TABLE sources (source_id TEXT PRIMARY KEY, source_archive TEXT, sha256 TEXT);
        """
    )
    con.commit()
    con.close()


class EraPilotSyntheticTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, Path, Path, dict[str, bytes]]:
        era_dir = root / "era"
        staging_dir = root / "staging"
        era_dir.mkdir(parents=True)

        jpg_a = _make_jpeg_bytes(320, 240, (10, 10, 10))
        jpg_b = _make_jpeg_bytes(400, 300, (50, 50, 50))
        jpg_c = _make_jpeg_bytes(200, 200, (90, 90, 90))
        blobs = {
            "https://archaeologydataservice.ac.uk/catalogue/adsdata/arch-836-1/dissemination/jpg/p1_beck.jpg": jpg_a,
            "https://archaeologydataservice.ac.uk/catalogue/adsdata/arch-836-1/dissemination/jpg/p2_plan.jpg": jpg_b,
            "https://archaeologydataservice.ac.uk/catalogue/adsdata/arch-836-1/dissemination/jpg/p3_priv.jpg": jpg_c,
        }

        _write_csv(
            era_dir / "ERA_PANELS.csv",
            ["PANEL_ID", "ERA_ID", "BECKENSALL_ID", "VERSION", "PANEL_NAME", "PANEL_NUMBER", "IS_PUBLIC", "UPDATED_BY", "UPDATED", "ARCHIVE_FOLDER"],
            [
                {"PANEL_ID": "101", "ERA_ID": "101", "BECKENSALL_ID": "11", "VERSION": "1", "PANEL_NAME": "Alpha Crag", "PANEL_NUMBER": "1a", "IS_PUBLIC": "1", "UPDATED_BY": "0", "UPDATED": "", "ARCHIVE_FOLDER": "836"},
                {"PANEL_ID": "102", "ERA_ID": "102", "BECKENSALL_ID": "", "VERSION": "1", "PANEL_NAME": "Beta Moor", "PANEL_NUMBER": "2", "IS_PUBLIC": "1", "UPDATED_BY": "0", "UPDATED": "", "ARCHIVE_FOLDER": "836"},
                {"PANEL_ID": "103", "ERA_ID": "103", "BECKENSALL_ID": "13", "VERSION": "1", "PANEL_NAME": "Private Rock", "PANEL_NUMBER": "", "IS_PUBLIC": "0", "UPDATED_BY": "0", "UPDATED": "", "ARCHIVE_FOLDER": "836"},
                {"PANEL_ID": "104", "ERA_ID": "104", "BECKENSALL_ID": "14", "VERSION": "1", "PANEL_NAME": "Cups Only", "PANEL_NUMBER": "", "IS_PUBLIC": "1", "UPDATED_BY": "0", "UPDATED": "", "ARCHIVE_FOLDER": "836"},
            ],
        )
        _write_csv(
            era_dir / "ERA_MOTIF_GROUPS.csv",
            ["MOTIF_GROUP_ID", "NAME", "DESCRIPTION", "BECKENSALL_ID"],
            [
                {"MOTIF_GROUP_ID": "1", "NAME": "Cups", "DESCRIPTION": "", "BECKENSALL_ID": ""},
                {"MOTIF_GROUP_ID": "11", "NAME": "Cups at the centre of curved grooves", "DESCRIPTION": "", "BECKENSALL_ID": "2"},
            ],
        )
        _write_csv(
            era_dir / "ERA_MOTIF_TYPES.csv",
            ["MOTIF_TYPE_ID", "NAME", "DESCRIPTION", "BECKENSALL_ID", "BECKENSALL_ORDER"],
            [
                {"MOTIF_TYPE_ID": "1", "NAME": "Cups Single", "DESCRIPTION": "", "BECKENSALL_ID": "", "BECKENSALL_ORDER": ""},
                {"MOTIF_TYPE_ID": "57", "NAME": "Cup and ring", "DESCRIPTION": "", "BECKENSALL_ID": "", "BECKENSALL_ORDER": ""},
            ],
        )
        _write_csv(
            era_dir / "ERA_MOTIF_TYPE_GROUP_ASSIGN.csv",
            ["MOTIF_TYPE_ID", "MOTIF_GROUP_ID"],
            [
                {"MOTIF_TYPE_ID": "1", "MOTIF_GROUP_ID": "1"},
                {"MOTIF_TYPE_ID": "57", "MOTIF_GROUP_ID": "11"},
            ],
        )
        _write_csv(
            era_dir / "ERA_MOTIFS.csv",
            ["PANEL_ID", "MOTIF_TYPE_ID", "VALUE"],
            [
                {"PANEL_ID": "101", "MOTIF_TYPE_ID": "57", "VALUE": "8"},
                {"PANEL_ID": "101", "MOTIF_TYPE_ID": "1", "VALUE": "12"},
                {"PANEL_ID": "102", "MOTIF_TYPE_ID": "57", "VALUE": "15"},
                {"PANEL_ID": "102", "MOTIF_TYPE_ID": "1", "VALUE": ""},
                {"PANEL_ID": "103", "MOTIF_TYPE_ID": "57", "VALUE": "20"},
                {"PANEL_ID": "104", "MOTIF_TYPE_ID": "1", "VALUE": "30"},
            ],
        )
        _write_csv(
            era_dir / "ERA_IDENTIFIERS.csv",
            ["PANEL_ID", "NMR", "SAM", "HER_1", "HER_1_SRC", "HER_2", "HER_2_SRC", "MUSEUM_NAME", "MUSEUM_ACC_NUMBER"],
            [
                {"PANEL_ID": "101", "NMR": "NU02SW 10", "SAM": "23100", "HER_1": "N1234", "HER_1_SRC": "Northumberland", "HER_2": "", "HER_2_SRC": "", "MUSEUM_NAME": "", "MUSEUM_ACC_NUMBER": ""},
                {"PANEL_ID": "102", "NMR": "", "SAM": "23200", "HER_1": "", "HER_1_SRC": "", "HER_2": "", "HER_2_SRC": "", "MUSEUM_NAME": "", "MUSEUM_ACC_NUMBER": ""},
            ],
        )
        _write_csv(
            era_dir / "ERA_OTHER_IDENTIFIERS.csv",
            ["PANEL_ID", "IDENTIFIER", "SOURCE"],
            [{"PANEL_ID": "101", "IDENTIFIER": "ALT-101", "SOURCE": "Local"}],
        )
        _write_csv(
            era_dir / "ERA_SPATIAL.csv",
            ["PANEL_ID", "COUNTY", "DISTRICT", "PARISH", "OSGB_TILE", "OSGB_X", "OSGB_Y", "OSGB_METHOD", "EASTING", "NORTHING", "LATITUDE", "LONGITUDE", "ALTITUDE", "ALTITUDE_METHOD"],
            [
                {"PANEL_ID": "101", "COUNTY": "Northumberland", "DISTRICT": "Alnwick", "PARISH": "Eglingham", "OSGB_TILE": "NU", "OSGB_X": "10000", "OSGB_Y": "20000", "OSGB_METHOD": "GPS", "EASTING": "410000", "NORTHING": "620000", "LATITUDE": "55", "LONGITUDE": "-2", "ALTITUDE": "120", "ALTITUDE_METHOD": "GPS"},
                {"PANEL_ID": "102", "COUNTY": "Northumberland", "DISTRICT": "Alnwick", "PARISH": "Bewick", "OSGB_TILE": "NU", "OSGB_X": "11000", "OSGB_Y": "21000", "OSGB_METHOD": "GPS", "EASTING": "411000", "NORTHING": "621000", "LATITUDE": "55", "LONGITUDE": "-2", "ALTITUDE": "140", "ALTITUDE_METHOD": "GPS"},
            ],
        )
        _write_csv(
            era_dir / "ERA_MEDIA_TYPES.csv",
            ["MEDIA_TYPE_ID", "NAME", "DESCRIPTION"],
            [
                {"MEDIA_TYPE_ID": "5", "NAME": "General Sketch", "DESCRIPTION": ""},
                {"MEDIA_TYPE_ID": "7", "NAME": "Plan Sketch", "DESCRIPTION": ""},
                {"MEDIA_TYPE_ID": "13", "NAME": "Beckensall Drawing", "DESCRIPTION": ""},
            ],
        )
        _write_csv(
            era_dir / "ERA_MEDIA.csv",
            ["MEDIA_ID", "PANEL_ID", "FILE_NAME", "FILE_PATH", "FILE_SIZE", "MEDIA_TYPE_ID", "IS_GALLERY", "TITLE", "DESCRIPTION", "LEGACY_FILE_NAME", "LEGACY_ID", "UPDATED", "CREATED", "SERVER_PATH"],
            [
                {"MEDIA_ID": "1", "PANEL_ID": "101", "FILE_NAME": "p1_beck.jpg", "FILE_PATH": "", "FILE_SIZE": str(len(jpg_a)), "MEDIA_TYPE_ID": "13", "IS_GALLERY": "0", "TITLE": "", "DESCRIPTION": "", "LEGACY_FILE_NAME": "", "LEGACY_ID": "", "UPDATED": "", "CREATED": "", "SERVER_PATH": "/arch-836-1/dissemination/"},
                {"MEDIA_ID": "2", "PANEL_ID": "102", "FILE_NAME": "p2_plan.jpg", "FILE_PATH": "", "FILE_SIZE": str(len(jpg_b)), "MEDIA_TYPE_ID": "7", "IS_GALLERY": "0", "TITLE": "", "DESCRIPTION": "", "LEGACY_FILE_NAME": "", "LEGACY_ID": "", "UPDATED": "", "CREATED": "", "SERVER_PATH": "/arch-836-1/dissemination/"},
                {"MEDIA_ID": "3", "PANEL_ID": "103", "FILE_NAME": "p3_priv.jpg", "FILE_PATH": "", "FILE_SIZE": str(len(jpg_c)), "MEDIA_TYPE_ID": "13", "IS_GALLERY": "0", "TITLE": "", "DESCRIPTION": "", "LEGACY_FILE_NAME": "", "LEGACY_ID": "", "UPDATED": "", "CREATED": "", "SERVER_PATH": "/arch-836-1/dissemination/"},
            ],
        )
        db_path = root / "catalog.sqlite3"
        _create_empty_catalog_db(db_path)
        return era_dir, staging_dir, db_path, blobs

    def test_ranking_download_checksums_and_terms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            era_dir, staging_dir, db_path, blobs = self._build_fixture(root)

            report = era.prepare_pilot(
                era_dir=era_dir,
                staging_dir=staging_dir,
                catalog_db_path=db_path,
                limit=2,
                fetcher=lambda url: blobs[url],
            )
            self.assertEqual(report["counts"]["eligible_drawing_panels_with_non_cup_motifs"], 2)
            self.assertEqual(report["counts"]["selected_panels"], 2)
            self.assertEqual(report["counts"]["downloaded_new"], 2)
            self.assertEqual(report["commercial_ok"], 0)
            self.assertEqual(report["licence"], "ads_terms_of_use")

            manifest = json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["commercial_ok"], 0)
            # Panel 101 (Beckensall Drawing type 13) ranks ahead of Panel 102 (Plan Sketch type 7)
            self.assertEqual([it["panel_id"] for it in manifest["items"]], ["101", "102"])
            self.assertEqual(manifest["items"][0]["width_px"], 320)
            self.assertEqual(manifest["items"][0]["height_px"], 240)
            self.assertEqual(manifest["items"][0]["identifiers"]["nmr"], "NU02SW 10")
            self.assertEqual(
                manifest["items"][0]["sha256"],
                hashlib.sha256((staging_dir / "raw/p1_beck.jpg").read_bytes()).hexdigest(),
            )
            self.assertEqual(era.validate_staging(staging_dir)["status"], "ok")

            # Second run reuses cached files cleanly with zero re-downloads and same manifest hash
            report2 = era.prepare_pilot(
                era_dir=era_dir,
                staging_dir=staging_dir,
                catalog_db_path=db_path,
                limit=2,
                fetcher=lambda url: (_ for _ in ()).throw(AssertionError("should not refetch")),
            )
            self.assertEqual(report2["counts"]["reused_cached"], 2)
            self.assertEqual(report["manifest_sha256"], report2["manifest_sha256"])


class EraLiveMetadataTests(unittest.TestCase):
    def test_live_csv_ranking_and_zero_catalog_overlap(self) -> None:
        if not era.DEFAULT_ERA_DIR.is_dir() or not era.DEFAULT_CATALOG_DB.is_file():
            self.skipTest("ERA pilot CSVs or catalog.sqlite3 not present")
        loaded = era.load_era_candidates(era.DEFAULT_ERA_DIR)
        self.assertEqual(loaded["total_panels"], 2103)
        self.assertEqual(loaded["eligible_panels_count"], 891)
        overlap = era.check_catalog_overlap(era.DEFAULT_CATALOG_DB)
        self.assertEqual(overlap["existing_era_archive_sources"], 0)
        self.assertEqual(overlap["existing_gb_uk_sites"], 0)


if __name__ == "__main__":
    unittest.main()
