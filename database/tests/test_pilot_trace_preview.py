"""Unit and integration tests for scripts/pilot_trace_preview.py."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import pilot_trace_preview as preview  # noqa: E402


def _make_clean_solid_plate(path: Path) -> bytes:
    """Create a synthetic clean white plate with two solid dark figures."""
    im = Image.new("RGB", (600, 400), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle((60, 80, 170, 170), fill=(15, 15, 15))
    draw.ellipse((280, 140, 400, 260), fill=(20, 20, 20))
    im.save(path, format="JPEG", quality=95)
    return path.read_bytes()


def _make_thin_line_plate(path: Path) -> bytes:
    """Create a synthetic clean white plate with grouped thin strokes."""
    im = Image.new("RGB", (600, 400), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.arc((100, 100, 200, 200), 10, 320, fill=(10, 10, 10), width=2)
    draw.arc((115, 115, 185, 185), 20, 340, fill=(10, 10, 10), width=2)
    draw.line((150, 150, 210, 210), fill=(10, 10, 10), width=2)
    im.save(path, format="JPEG", quality=95)
    return path.read_bytes()


class PilotTracePreviewSyntheticTests(unittest.TestCase):
    def test_synthetic_era_and_unimus_preview_and_ranking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            era_dir = root / "era"
            uni_dir = root / "unimus"
            out_dir = root / "preview"
            (era_dir / "raw").mkdir(parents=True)
            (uni_dir / "raw").mkdir(parents=True)

            solid_bytes = _make_clean_solid_plate(era_dir / "raw/solid.jpg")
            thin_bytes = _make_thin_line_plate(uni_dir / "raw/thin.jpg")

            (era_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "source_id": "era_test_1",
                                "panel_name": "Solid Rock",
                                "licence": "ads_terms_of_use",
                                "commercial_ok": 0,
                                "raw_path": "raw/solid.jpg",
                                "sha256": hashlib.sha256(solid_bytes).hexdigest(),
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (uni_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "source_id": "unimus:KHM:999",
                                "site": "Thin Line Rock",
                                "licence": "cc-by-sa-4.0",
                                "commercial_ok": 1,
                                "raw_path": "raw/thin.jpg",
                                "sha256": hashlib.sha256(thin_bytes).hexdigest(),
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            res = preview.run_preview(era_dir, uni_dir, out_dir, workers=1)
            self.assertEqual(res["total_plates"], 2)
            self.assertEqual(res["by_corpus"]["era"]["plates"], 1)
            self.assertEqual(res["by_corpus"]["unimus"]["plates"], 1)

            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            by_id = {r["source_id"]: r for r in summary["ranked_plates"]}
            self.assertEqual(by_id["era_test_1"]["tracing_mode"], "solid_ready")
            self.assertEqual(by_id["era_test_1"]["eligible_by_rule_count"], 2)
            self.assertGreaterEqual(by_id["era_test_1"]["clean"], 0.95)
            self.assertEqual(by_id["unimus:KHM:999"]["tracing_mode"], "thin_line_grouped")
            self.assertTrue(by_id["unimus:KHM:999"]["is_thin_line"])
            self.assertGreaterEqual(by_id["unimus:KHM:999"]["grouped_candidates_count"], 1)
            # Solid-ready plate ranks ahead of thin-line grouped plate
            self.assertEqual(summary["ranked_plates"][0]["source_id"], "era_test_1")

            self.assertEqual(preview.check_preview(out_dir), {"status": "ok", "plates_verified": 2})


class PilotTracePreviewLiveTests(unittest.TestCase):
    def test_live_60_plate_preview_summary_if_present(self) -> None:
        if not (preview.DEFAULT_OUT_DIR / "summary.json").is_file():
            self.skipTest("Live traced_preview/summary.json not generated yet")
        chk = preview.check_preview(preview.DEFAULT_OUT_DIR)
        self.assertEqual(chk, {"status": "ok", "plates_verified": 60})
        summary = json.loads((preview.DEFAULT_OUT_DIR / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["by_corpus"]["era"]["plates"], 30)
        self.assertEqual(summary["by_corpus"]["unimus"]["plates"], 30)


if __name__ == "__main__":
    unittest.main()
