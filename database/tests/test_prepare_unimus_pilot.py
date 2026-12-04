"""Unit and integration tests for scripts/prepare_unimus_pilot.py."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_unimus_pilot as uni  # noqa: E402


def _write_foto_zip(zip_path: Path, inner_name: str, records: list[dict[str, object]]) -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(inner_name, json.dumps(records, ensure_ascii=False))


def _make_jpeg_bytes(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


class UniMusSyntheticTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, Path, Path, dict[str, bytes]]:
        udir = root / "unimus"
        sdir = root / "staging"
        udir.mkdir(parents=True)

        jpg_existing = _make_jpeg_bytes(100, 100, (1, 1, 1))
        sha_existing = hashlib.sha256(jpg_existing).hexdigest()
        jpg_khm = _make_jpeg_bytes(320, 240, (20, 20, 20))
        jpg_um = _make_jpeg_bytes(400, 300, (40, 40, 40))

        blobs = {
            uni.build_image_url(1002): jpg_existing,
            uni.build_image_url(1003): jpg_khm,
            uni.build_image_url(2001): jpg_um,
        }

        _write_foto_zip(
            udir / "khm-foto.zip",
            "khm_foto.json",
            [
                {
                    "museum": "KHM",
                    "mediagruppe_id": 1001,
                    "mediaObjectUuid": "uuid-existing-1001",
                    "motif": "Helleristninger (kalkering)",
                    "filename": "Cf10001.tif",
                    "license": "CC BY-SA 4.0",
                },
                {
                    "museum": "KHM",
                    "mediagruppe_id": 1002,
                    "mediaObjectUuid": "uuid-dup-sha-1002",
                    "motif": "Kalkering av helleristning",
                    "filename": "Cf10002.tif",
                    "license": "CC BY-SA 4.0",
                },
                {
                    "museum": "KHM",
                    "mediagruppe_id": 1003,
                    "mediaObjectUuid": "uuid-new-khm-1003",
                    "title": "Kalkering Begby",
                    "motif": "Helleristninger. Kalkering.",
                    "filename": "Cf53293_65.jpg",
                    "places": [{"municipality": "Fredrikstad", "placeName": "Begby", "county": "Østfold"}],
                    "license": "CC BY-SA 4.0",
                },
                {
                    "museum": "KHM",
                    "mediagruppe_id": 1004,
                    "mediaObjectUuid": "uuid-photo-skip-1004",
                    "motif": "Helleristninger, oppkrittet felt",
                    "filename": "Cf99999.jpg",
                    "license": "CC BY-SA 4.0",
                },
            ],
        )
        _write_foto_zip(
            udir / "um-foto.zip",
            "um_foto.json",
            [
                {
                    "museum": "UM",
                    "mediagruppe_id": 2001,
                    "mediaObjectUuid": "uuid-new-um-2001",
                    "title": "Skisseblokk",
                    "motif": "Helleristninger skisse",
                    "filename": "Bf_By_09986_01.tif",
                    "license": "CC BY-SA 4.0",
                }
            ],
        )
        _write_foto_zip(udir / "vm-foto.zip", "vm_foto.json", [])
        _write_foto_zip(
            udir / "am-foto.zip",
            "am_foto.json",
            [
                {
                    "museum": "AM",
                    "mediagruppe_id": 3001,
                    "mediaObjectUuid": "uuid-am-ncnd-3001",
                    "motif": "Helleristninger tegning",
                    "filename": "Sf13507.tif",
                    "license": "CC BY-NC-ND 3.0",
                }
            ],
        )
        _write_foto_zip(udir / "umak-foto.zip", "umak_foto.json", [])

        db_path = root / "catalog.sqlite3"
        con = sqlite3.connect(db_path)
        con.executescript(
            """
            CREATE TABLE sources (source_id TEXT PRIMARY KEY, source_archive TEXT, source_url TEXT, sha256 TEXT);
            CREATE TABLE sites (site_uid TEXT PRIMARY KEY, askeladden_id TEXT, site_name TEXT, parish_or_kommune TEXT, region_or_fylke TEXT, country TEXT);
            """
        )
        con.execute(
            "INSERT INTO sources VALUES ('unimus:KHM:1001', 'unimus', 'https://www.unimus.no/portal/#/photos/uuid-existing-1001', 'other_sha')"
        )
        con.execute(
            "INSERT INTO sources VALUES ('other_1', 'shfa', 'https://example.org', ?)",
            (sha_existing,),
        )
        con.execute(
            "INSERT INTO sites VALUES ('askeladden:1000-1', '1000-1', 'Begby', 'Fredrikstad', 'Østfold', 'NO')"
        )
        con.commit()
        con.close()
        return udir, sdir, db_path, blobs

    def test_dedup_licence_separation_and_download_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            udir, sdir, db_path, blobs = self._build_fixture(root)

            report = uni.prepare_pilot(
                unimus_dir=udir,
                staging_dir=sdir,
                catalog_db_path=db_path,
                limit=2,
                fetcher=lambda url: blobs[url],
            )
            self.assertEqual(report["commercial_ok"], 1)
            self.assertEqual(report["licence"], "cc-by-sa-4.0")
            self.assertEqual(report["counts"]["selected_items"], 2)
            self.assertEqual(report["counts"]["skipped_sha_duplicates"], 1)
            self.assertEqual(report["cc_by_nc_nd_report_only"]["am-foto.zip"]["strict_drawing_net_new"], 1)
            self.assertEqual(report["cc_by_nc_nd_report_only"]["am-foto.zip"]["commercial_ok"], 0)

            manifest = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual([it["source_id"] for it in manifest["items"]], ["unimus:KHM:1003", "unimus:UM:2001"])
            self.assertEqual(manifest["items"][0]["accession_code"], "Cf53293")
            self.assertEqual(manifest["items"][0]["site_candidates"][0]["site_uid"], "askeladden:1000-1")
            self.assertEqual(uni.validate_staging(sdir)["status"], "ok")


class UniMusLiveMetadataTests(unittest.TestCase):
    def test_live_unimus_zips_deduplicate_all_748_catalog_sources(self) -> None:
        if not uni.DEFAULT_UNIMUS_DIR.is_dir() or not uni.DEFAULT_CATALOG_DB.is_file():
            self.skipTest("UniMus -foto.zip dumps or catalog.sqlite3 not present")
        scanned = uni.scan_unimus_dumps(uni.DEFAULT_UNIMUS_DIR, uni.DEFAULT_CATALOG_DB, include_nc_nd_stats=False)
        self.assertEqual(scanned["existing_unimus_sources_count"], 748)
        total_overlap = sum(v["all_catalog_overlap_in_zip"] for v in scanned["cc_by_sa_museum_stats"].values())
        self.assertEqual(total_overlap, 748)
        self.assertGreaterEqual(len(scanned["cc_by_sa_net_new_drawings"]), 170)


if __name__ == "__main__":
    unittest.main()
