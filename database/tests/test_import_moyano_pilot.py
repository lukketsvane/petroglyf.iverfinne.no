"""Unit and integration tests for scripts/import_moyano_pilot.py."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import import_moyano_pilot as imp  # noqa: E402


def write_test_dbf(path: Path, field_specs: list[tuple[str, str, int]], rows: list[dict[str, object]]) -> None:
    """Write a minimal ESRI dBASE III file for unit tests."""
    num_records = len(rows)
    header_len = 32 + 32 * len(field_specs) + 1
    record_len = 1 + sum(flen for _, _, flen in field_specs)
    header = bytearray(32)
    header[0] = 0x03
    struct.pack_into("<IHH", header, 4, num_records, header_len, record_len)

    field_bytes = bytearray()
    for name, ftype, flen in field_specs:
        desc = bytearray(32)
        nb = name.encode("ascii")[:11]
        desc[: len(nb)] = nb
        desc[11] = ord(ftype)
        desc[16] = flen
        field_bytes.extend(desc)
    field_bytes.append(0x0D)

    rec_bytes = bytearray()
    for row in rows:
        rec_bytes.append(0x20)
        for name, ftype, flen in field_specs:
            val = row.get(name, "")
            s = "" if val is None else str(val)
            b = s.encode("utf-8")[:flen]
            rec_bytes.extend(b + b" " * (flen - len(b)))

    path.write_bytes(bytes(header) + bytes(field_bytes) + bytes(rec_bytes))
    path.with_suffix(".cpg").write_text("UTF-8", encoding="ascii")


def write_test_polygonz_shp(
    path: Path,
    geometries: list[list[list[tuple[float, float, float]]]],
    include_m: bool = True,
) -> None:
    """Write a minimal ESRI ShapeType 15 (PolygonZ) .shp file for unit tests."""
    records_bytes = bytearray()
    all_x: list[float] = []
    all_y: list[float] = []
    all_z: list[float] = []

    for rec_idx, rings in enumerate(geometries, start=1):
        parts: list[int] = []
        pts: list[tuple[float, float, float]] = []
        for ring in rings:
            parts.append(len(pts))
            pts.extend(ring)

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        all_x.extend(xs)
        all_y.extend(ys)
        all_z.extend(zs)

        content = bytearray()
        content.extend(struct.pack("<I", 15))
        content.extend(struct.pack("<4d", min(xs), min(ys), max(xs), max(ys)))
        content.extend(struct.pack("<II", len(parts), len(pts)))
        content.extend(struct.pack(f"<{len(parts)}i", *parts))
        for x, y, _ in pts:
            content.extend(struct.pack("<2d", x, y))
        content.extend(struct.pack("<2d", min(zs), max(zs)))
        content.extend(struct.pack(f"<{len(pts)}d", *zs))
        if include_m:
            content.extend(struct.pack("<2d", 0.0, 0.0))
            content.extend(struct.pack(f"<{len(pts)}d", *([0.0] * len(pts))))

        rec_hdr = struct.pack(">II", rec_idx, len(content) // 2)
        records_bytes.extend(rec_hdr)
        records_bytes.extend(content)

    total_bytes = 100 + len(records_bytes)
    shp_hdr = bytearray(100)
    struct.pack_into(">IIIIIII", shp_hdr, 0, 9994, 0, 0, 0, 0, 0, total_bytes // 2)
    struct.pack_into("<II", shp_hdr, 28, 1000, 15)
    struct.pack_into(
        "<8d",
        shp_hdr,
        36,
        min(all_x),
        min(all_y),
        max(all_x),
        max(all_y),
        min(all_z),
        max(all_z),
        0.0,
        0.0,
    )
    path.write_bytes(bytes(shp_hdr) + bytes(records_bytes))


def create_test_catalog_db(db_path: Path) -> None:
    """Create a minimal read-only-compatible catalog SQLite database."""
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE sites (
            site_uid TEXT PRIMARY KEY NOT NULL,
            site_panel_id TEXT,
            raa_id TEXT,
            lamning_id TEXT,
            shfa_site_id TEXT,
            country TEXT,
            lat REAL,
            lon REAL
        );
        CREATE TABLE figures (
            figure_id TEXT PRIMARY KEY NOT NULL,
            source_archive TEXT
        );
        CREATE TABLE figure_audit (
            figure_id TEXT PRIMARY KEY NOT NULL,
            site_uid TEXT
        );
        INSERT INTO sites VALUES (
            'raa:L1968:7610', 'L1968:7610 (Tanum 25:1)', 'Tanum 25:1', 'L1968:7610',
            '116945', 'SE', 58.7, 11.3
        );
        INSERT INTO figures VALUES ('hr_shfa_1', 'shfa');
        INSERT INTO figure_audit VALUES ('hr_shfa_1', 'raa:L1968:7610');
        """
    )
    con.commit()
    con.close()


class MoyanoImporterSyntheticTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, Path, Path]:
        extracted = root / "extracted"
        shp_dir = extracted / "data/shp"
        csv_dir = extracted / "data/csv"
        staging = root / "staging"
        shp_dir.mkdir(parents=True)
        csv_dir.mkdir(parents=True)

        aspe_fields = [
            ("DIGARVID", "C", 16),
            ("Lamningsnr", "C", 16),
            ("RAAnr", "C", 16),
            ("Socken", "C", 16),
            ("Type", "C", 16),
            ("Subtype", "C", 16),
            ("Phase", "C", 8),
            ("LowerDate", "F", 10),
            ("UpperDate", "F", 10),
            ("Update", "C", 8),
            ("Updating", "C", 16),
            ("Zmin", "F", 10),
            ("Zmax", "F", 10),
            ("Area", "F", 10),
            ("Volume", "F", 10),
            ("Orient", "F", 10),
            ("Direction", "F", 10),
            ("Depiction", "C", 16),
            ("Painted", "C", 8),
            ("Notes", "C", 16),
        ]
        aspe_rows = [
            {
                "DIGARVID": "ship_aspe_1",
                "Lamningsnr": "L1968:7610",
                "RAAnr": "Tanum 25:1",
                "Socken": "Tanum",
                "Type": "Ship",
                "Subtype": "",
                "Phase": "1",
                "LowerDate": 1700.0,
                "UpperDate": 1400.0,
                "Update": "No",
                "Updating": "",
                "Zmin": 25.1,
                "Zmax": 25.4,
                "Area": 0.12,
                "Volume": 0.001,
                "Orient": 90.0,
                "Direction": 45.0,
                "Depiction": "Complete",
                "Painted": "Yes",
                "Notes": "",
            },
            {
                "DIGARVID": "cup_unmatched",
                "Lamningsnr": "L1967:3416",
                "RAAnr": "Tanum 883:1",
                "Socken": "Tanum",
                "Type": "Cupmark",
                "Subtype": "",
                "Phase": "Indeterminate",
                "LowerDate": None,
                "UpperDate": None,
                "Update": "No",
                "Updating": "",
                "Zmin": 21.0,
                "Zmax": 21.05,
                "Area": 0.001,
                "Volume": 0.00001,
                "Orient": 0.0,
                "Direction": 0.0,
                "Depiction": "Complete",
                "Painted": "No",
                "Notes": "",
            },
        ]
        # 2x1 m rectangle (with a hole ring in ship_aspe_1) and a 0.1x0.1 m cupmark
        aspe_geoms = [
            [
                [(100.0, 200.0, 25.1), (102.0, 200.0, 25.2), (102.0, 201.0, 25.4), (100.0, 201.0, 25.3), (100.0, 200.0, 25.1)],
                [(100.5, 200.2, 25.2), (100.5, 200.8, 25.2), (101.5, 200.8, 25.2), (101.5, 200.2, 25.2), (100.5, 200.2, 25.2)],
            ],
            [
                [(150.0, 250.0, 21.0), (150.1, 250.0, 21.0), (150.1, 250.1, 21.05), (150.0, 250.1, 21.05), (150.0, 250.0, 21.0)]
            ],
        ]
        write_test_dbf(shp_dir / "AspebergetFigures.dbf", aspe_fields, aspe_rows)
        write_test_polygonz_shp(shp_dir / "AspebergetFigures.shp", aspe_geoms, include_m=True)

        bohu_fields = [
            ("DIGARVID", "C", 16),
            ("RAAnr", "C", 16),
            ("Lamningsnr", "C", 16),
            ("Kommun", "C", 16),
            ("Socken", "C", 16),
            ("X", "F", 10),
            ("Y", "F", 10),
            ("Scale", "C", 16),
            ("Phase", "C", 16),
            ("Period", "C", 8),
            ("Area", "F", 10),
            ("Perimeter", "F", 10),
            ("Hull", "C", 16),
            ("Crew", "C", 16),
            ("Notes", "C", 16),
            ("CrewN", "F", 6),
        ]
        bohu_rows = [
            {
                "DIGARVID": "ship_aspe_1",
                "RAAnr": "Tanum 25:1",
                "Lamningsnr": "L1968:7610",
                "Kommun": "Tanum",
                "Socken": "Tanum",
                "X": 101.0,
                "Y": 200.5,
                "Scale": "Aspeberget",
                "Phase": "Phase 1",
                "Period": "EBA",
                "Area": 0.12,
                "Perimeter": 6.0,
                "Hull": "Outlined",
                "Crew": "Crewed",
                "Notes": "",
                "CrewN": 5,
            },
            {
                "DIGARVID": "ship_bohu_1",
                "RAAnr": "Tanum 25:1",
                "Lamningsnr": "L1968:7610",
                "Kommun": "Tanum",
                "Socken": "Tanum",
                "X": 103.5,
                "Y": 201.5,
                "Scale": "Bohuslän",
                "Phase": "Phase 4",
                "Period": "LBA",
                "Area": 0.25,
                "Perimeter": 4.0,
                "Hull": "Hollowed",
                "Crew": "Uncrewed",
                "Notes": "",
                "CrewN": 0,
            },
        ]
        # Note: BohuslanShips copy of ship_aspe_1 deliberately differs in vertex count to prove 3D-derived AspebergetFigures wins
        bohu_geoms = [
            [[(100.0, 200.0, 0.0), (102.0, 200.0, 0.0), (102.0, 201.0, 0.0), (100.0, 201.0, 0.0), (100.0, 200.0, 0.0)]],
            [[(103.0, 201.0, 0.0), (104.0, 201.0, 0.0), (104.0, 201.0, 0.0), (104.0, 202.0, 0.0), (103.0, 202.0, 0.0), (103.0, 201.0, 0.0)]],
        ]
        write_test_dbf(shp_dir / "BohuslanShips.dbf", bohu_fields, bohu_rows)
        write_test_polygonz_shp(shp_dir / "BohuslanShips.shp", bohu_geoms, include_m=False)

        (csv_dir / "MotifsRockFeatures.csv").write_text(
            "DIGARVID,Slope,Aspect,VRM,TWI\nship_aspe_1,10.5,180.0,0.0012,5.4\n",
            encoding="utf-8",
        )
        (csv_dir / "PanelRockFeatures.csv").write_text(
            "RAAnr,Area,StdDist,Aspect_mean,Aspect_std\nTanum 25:1,42.8,2.5,106.0,15.3\n",
            encoding="utf-8",
        )
        (csv_dir / "SuperimpositionsAspe.csv").write_text(
            "Panel,Over,Under,OverType,UnderType,OverPhase,UnderPhase\n"
            "Tanum 25:1,ship_aspe_1,cup_unmatched,Ship,Cupmark,1,Indeterminate\n",
            encoding="utf-8",
        )

        db_path = root / "catalog.sqlite3"
        create_test_catalog_db(db_path)
        return extracted, staging, db_path

    def test_polygonz_dedup_svg_joins_sites_and_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extracted, staging, db_path = self._build_fixture(root)

            report1 = imp.run_import(extracted, staging, db_path)
            manifest_bytes_1 = (staging / "manifest.json").read_bytes()
            svg1_bytes = (staging / "panels/L1968_7610.svg").read_bytes()

            # Re-run to verify byte-for-byte determinism
            report2 = imp.run_import(extracted, staging, db_path)
            self.assertEqual(manifest_bytes_1, (staging / "manifest.json").read_bytes())
            self.assertEqual(svg1_bytes, (staging / "panels/L1968_7610.svg").read_bytes())
            self.assertEqual(report1["manifest_sha256"], report2["manifest_sha256"])

            # Verify counts and deduplication (kept 2-part 3D ship_aspe_1, dropped BohuslanShips copy)
            self.assertEqual(report1["counts"]["deduplicated_aspeberget_overlaps"], 1)
            self.assertEqual(report1["counts"]["unique_figures"], 2 + 1)  # ship_aspe_1, cup_unmatched, ship_bohu_1
            self.assertEqual(report1["counts"]["non_cupmark_figures"], 2)
            self.assertEqual(report1["counts"]["cupmarks"], 1)
            self.assertEqual(report1["counts"]["panels_matched_in_catalog"], 1)
            self.assertEqual(report1["counts"]["panels_unmatched_requiring_site_creation"], 1)

            manifest = json.loads(manifest_bytes_1.decode("utf-8"))
            self.assertEqual(manifest["commercial_ok"], 0)
            self.assertEqual(manifest["licence"], "cc-by-nc-sa-4.0")
            self.assertEqual(manifest["px_per_mm"], 1.0)

            figs = {f["digarvid"]: f for f in manifest["figures"]}
            self.assertEqual(figs["ship_aspe_1"]["part_count"], 2)  # kept AspebergetFigures 2-ring PolygonZ
            self.assertTrue(figs["ship_aspe_1"]["deduplicated_overlap_from_bohuslan_ships"])
            self.assertEqual(figs["ship_aspe_1"]["rock_features"]["slope_deg"], 10.5)
            self.assertEqual(figs["ship_aspe_1"]["date_from_year"], -1700)
            self.assertEqual(figs["ship_aspe_1"]["date_to_year"], -1400)
            self.assertEqual(len(figs["ship_aspe_1"]["superimposes"]), 1)
            self.assertEqual(figs["ship_bohu_1"]["vertex_count"], 4)  # consecutive duplicate removed
            self.assertEqual(figs["cup_unmatched"]["site_link_status"], "unmatched_requires_site_creation")
            self.assertIsNone(figs["cup_unmatched"]["site_uid"])

            # Verify North-up SVG coordinates, viewBox, closed paths, no transforms, and checksums
            tree = ET.fromstring(svg1_bytes)
            self.assertEqual(tree.attrib["viewBox"], "0 0 4000.000 2000.000")
            self.assertEqual(tree.attrib["data-px-per-mm"], "1.0")
            self.assertEqual(tree.attrib["data-commercial-ok"], "0")
            for el in tree.iter():
                self.assertNotIn("transform", el.attrib)

            # ship_bohu_1 is at y=[201, 202] (Northernmost => y_mm=[0, 1000] in North-up SVG)
            fig_layer = tree.find(f"{{{imp.SVG_NS}}}g[@id='figures']")
            self.assertIsNotNone(fig_layer)
            paths = {p.attrib["data-digarvid"]: p for p in fig_layer.findall(f"{{{imp.SVG_NS}}}path")}
            self.assertEqual(set(paths), {"ship_aspe_1", "ship_bohu_1"})
            bohu_geom = imp.validate_closed_mlz_path(paths["ship_bohu_1"].attrib["d"])
            self.assertEqual(bohu_geom["bounds_mm"], (3000.0, 0.0, 4000.0, 1000.0))
            self.assertEqual(
                hashlib.sha256(paths["ship_bohu_1"].attrib["d"].encode("utf-8")).hexdigest(),
                figs["ship_bohu_1"]["panel_path_sha256"],
            )

            # Non-double-counting provenance recorded on matched SHFA panel
            panels = {p["lamningsnr"]: p for p in manifest["panels"]}
            self.assertEqual(panels["L1968:7610"]["existing_catalog_figure_count"], 1)
            self.assertEqual(panels["L1968:7610"]["existing_source_archives"], {"shfa": 1})
            self.assertEqual(imp.validate_staging(staging)["status"], "ok")


class MoyanoLiveDatasetTests(unittest.TestCase):
    """Verify exact counts and read-only DB alignment against the real Moyano dataset."""

    def test_real_dataset_counts_and_site_resolution(self) -> None:
        if not imp.DEFAULT_EXTRACTED_DIR.is_dir() or not imp.DEFAULT_CATALOG_DB.is_file():
            self.skipTest("Moyano extracted dataset or catalog.sqlite3 not present")

        loaded = imp.load_moyano_records(imp.DEFAULT_EXTRACTED_DIR)
        self.assertEqual(loaded["aspe_raw_count"], 1235)
        self.assertEqual(loaded["bohu_raw_count"], 746)
        self.assertEqual(len(loaded["deduplicated_overlap_digarvids"]), 95)
        self.assertEqual(len(loaded["figures"]), 1886)
        self.assertEqual(sum(1 for f in loaded["figures"] if not f["is_cupmark"]), 1356)
        self.assertEqual(sum(1 for f in loaded["figures"] if f["is_cupmark"]), 530)

        panels = {(f["lamningsnr"], f["raanr"]): f for f in loaded["figures"]}
        self.assertEqual(len(panels), 159)
        resolved = imp.resolve_sites(panels, imp.DEFAULT_CATALOG_DB)
        unmatched = [k for k, v in resolved.items() if v["requires_site_creation"]]
        self.assertEqual(unmatched, [("L1967:3416", "Tanum 883:1")])
        self.assertEqual(sum(1 for v in resolved.values() if v["site_uid"] is not None), 158)


if __name__ == "__main__":
    unittest.main()
