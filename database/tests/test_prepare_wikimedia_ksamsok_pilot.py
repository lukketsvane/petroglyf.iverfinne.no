"""Unit and integration tests for scripts/prepare_wikimedia_ksamsok_pilot.py."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_wikimedia_ksamsok_pilot as pilot  # noqa: E402


class WikimediaKsamsokSyntheticTests(unittest.TestCase):
    def test_svg_normalization_flattens_transforms_curves_and_strips_foreign_tags(self) -> None:
        raw_svg = (
            b'<?xml version="1.0" encoding="utf-8"?>'
            b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            b'viewBox="10, 20, 100, 80">'
            b'<metadata><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></metadata>'
            b'<rect x="10" y="20" width="100" height="80" fill="#ffffff"/>'
            b'<g transform="translate(10, 20) scale(2)">'
            b'  <path d="M 5 5 C 10 0 20 0 25 5 L 25 15 Z" fill="#000"/>'
            b'  <circle cx="35" cy="10" r="4" fill="#111"/>'
            b'  <line x1="2" y1="20" x2="20" y2="20" stroke="#000" stroke-width="2" fill="none"/>'
            b'</g>'
            b'</svg>'
        )
        res = pilot.normalize_wikimedia_svg(raw_svg, "wikimedia_test", "CC0 1.0", commercial_ok=1)
        self.assertEqual(res["view_box"], "0 0 100.000 80.000")
        self.assertEqual(res["path_count"], 3)
        self.assertEqual(res["fill_rule"], "evenodd")
        self.assertTrue(res["zero_foreign_tags"])
        self.assertTrue(res["zero_transforms"])
        self.assertTrue(res["zero_embedded_images"])

        tree = ET.fromstring(res["svg_bytes"])
        for el in tree.iter():
            self.assertNotIn("transform", el.attrib)
            self.assertIn(el.tag.removeprefix(f"{{{pilot.SVG_NS}}}"), {"svg", "g", "path"})
        for p in tree.findall(f".//{{{pilot.SVG_NS}}}path"):
            self.assertEqual(p.get("fill-rule"), "evenodd")
            pilot.validate_closed_mlz_path(p.get("d", ""))

    def test_embedded_raster_svg_rejected(self) -> None:
        bad_svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><image href="x.png"/></svg>'
        with self.assertRaises(ValueError):
            pilot.normalize_wikimedia_svg(bad_svg, "wikimedia_bad", "CC BY-SA 4.0")

    def test_end_to_end_pipeline_excludes_raster_and_checks_batch_trace_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wave4 = root / "wave4"
            out = root / "normalized"
            (wave4 / "wikimedia_svgs").mkdir(parents=True)
            (root / "ksamsok_raw").mkdir(parents=True)
            batch_trace = root / "batch-trace"
            (batch_trace / "20261201" / "aaaaaaaaaaaa").mkdir(parents=True)

            good_svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50"><polygon points="5,5 45,5 45,45 5,45" fill="#000"/></svg>'
            bad_svg = b'<svg xmlns="http://www.w3.org/2000/svg"><image href="raster.jpg"/></svg>'
            (wave4 / "wikimedia_svgs/good.svg").write_bytes(good_svg)
            (wave4 / "wikimedia_svgs/bad.svg").write_bytes(bad_svg)

            (wave4 / "wikimedia_svgs_manifest.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "source_id": "wikimedia_1",
                                "pageid": 1,
                                "title": "File:Good.svg",
                                "licence": "CC0",
                                "commercial_ok": 1,
                                "description_url": "https://commons.wikimedia.org/wiki/File:Good.svg",
                                "local_path": "wave4/wikimedia_svgs/good.svg",
                                "sha256": hashlib.sha256(good_svg).hexdigest(),
                                "viewBox": "0 0 50 50",
                                "embedded_raster_image_tags": 0,
                            },
                            {
                                "source_id": "wikimedia_60338915",
                                "pageid": 60338915,
                                "title": "File:Bad.svg",
                                "licence": "CC BY-SA 4.0",
                                "commercial_ok": 1,
                                "description_url": "https://commons.wikimedia.org/wiki/File:Bad.svg",
                                "local_path": "wave4/wikimedia_svgs/bad.svg",
                                "sha256": hashlib.sha256(bad_svg).hexdigest(),
                                "viewBox": None,
                                "embedded_raster_image_tags": 1,
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            buf = io.BytesIO()
            Image.new("L", (120, 80), 255).save(buf, format="JPEG")
            jpg_bytes = buf.getvalue()
            jpg_path = root / "ksamsok_raw/test_ks.jpg"
            jpg_path.write_bytes(jpg_bytes)
            (wave4 / "ksamsok_pdm_manifest.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "source_id": "ksamsok_1",
                                "organization_short": "RAÄ",
                                "title": "Test",
                                "site": "Tanum",
                                "media_type": "bw_tracing",
                                "licence": "Public Domain Mark 1.0",
                                "commercial_ok": True,
                                "source_url": "https://pub.raa.se/visa/dokumentation/1",
                                "resolved_path": "ksamsok_raw/test_ks.jpg",
                                "bytes": len(jpg_bytes),
                                "sha256": hashlib.sha256(jpg_bytes).hexdigest(),
                                "width_px": 120,
                                "height_px": 80,
                                "mean_hsv_saturation_0_255": 0.0,
                                "likely_bw_or_monochrome_drawing": True,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            db_path = root / "catalog.sqlite3"
            con = sqlite3.connect(db_path)
            con.executescript(
                """
                CREATE TABLE sources (source_id TEXT PRIMARY KEY, source_url TEXT, sha256 TEXT);
                CREATE TABLE figure_audit (figure_id TEXT PRIMARY KEY, svg_sha256 TEXT);
                """
            )
            con.commit()
            con.close()

            report = pilot.run_pilot(wave4, out, db_path, batch_trace, repo_root=root)
            self.assertEqual(report["wikimedia"]["normalized_pure_vector_svgs"], 1)
            self.assertEqual(report["wikimedia"]["excluded_ids"], ["wikimedia_60338915"])
            self.assertEqual(report["ksamsok"]["total_audited"], 1)
            self.assertEqual(report["ksamsok"]["catalog_overlaps"], 0)
            self.assertEqual(report["ksamsok"]["batch_trace_overlaps"], 0)
            self.assertEqual(pilot.validate_normalized(out, repo_root=root)["status"], "ok")


class WikimediaKsamsokLiveTests(unittest.TestCase):
    def test_live_normalized_outputs_if_present(self) -> None:
        if not (pilot.DEFAULT_OUTPUT_DIR / "report.json").is_file():
            self.skipTest("Live wave4 normalized outputs not generated yet")
        check = pilot.validate_normalized(pilot.DEFAULT_OUTPUT_DIR, repo_root=ROOT)
        self.assertEqual(check["status"], "ok")
        self.assertEqual(check["wikimedia_svgs_verified"], 16)
        self.assertEqual(check["wikimedia_excluded"], 1)
        self.assertEqual(check["ksamsok_verified"], 43)


if __name__ == "__main__":
    unittest.main()
