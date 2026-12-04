import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as pq

from research.catalog import coordinate_status, geometry, load_table, raw_status, safe_path, sha256
from research.release import KEYS, PUBLIC_COLUMNS, public_url, validate_export, write_registry_records
from scripts.build_register import export

ROOT = Path(__file__).resolve().parents[1]


class ResearchTests(unittest.TestCase):
    def test_coordinate_status(self):
        self.assertEqual(coordinate_status({"lat": 60.0, "lon": 10.0, "country": "NO"}), "reported")
        self.assertEqual(coordinate_status({"lat": None, "lon": None}), "missing")
        self.assertEqual(coordinate_status({"lat": 91, "lon": 10}), "invalid")
        self.assertEqual(coordinate_status({"lat": 60, "lon": None}), "invalid")
        self.assertEqual(coordinate_status({"lat": float("nan"), "lon": 10}), "invalid")
        self.assertEqual(coordinate_status({"lat": 46, "lon": 9, "country": "FI"}), "outside_country_bounds")

    def test_safe_path_and_raw_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "source.bin"
            path.write_bytes(b"example")
            record = {"raw_path": "source.bin", "sha256": sha256(path)}
            self.assertEqual(raw_status(root, record), "matched")
            path.write_bytes(b"changed")
            self.assertEqual(raw_status(root, record), "hash_mismatch")
            path.unlink()
            self.assertEqual(raw_status(root, record), "missing")
            with self.assertRaises(ValueError):
                safe_path(root, "../outside")

    def test_svg_geometry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            row = {"figure_id": "f1", "svg_path": "f1.svg", "svg_figures_d": "M0 0L10 10Z"}
            self.assertEqual(geometry(root, row)["status"], "missing")
            path = root / "f1.svg"
            path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" data-figure-id="f1"><g id="figures"><path fill-rule="evenodd" d="M0 0L10 10Z"/></g></svg>', encoding="utf-8")
            result = geometry(root, row)
            self.assertEqual(result["status"], "matched")
            self.assertEqual(result["svg_sha256"], sha256(path))
            self.assertEqual(result["view_box"], "0 0 10 10")
            self.assertEqual(geometry(root, {**row, "svg_figures_d": "M0 0L5 5Z"})["status"], "geometry_mismatch")
            path.write_text("<svg>", encoding="utf-8")
            self.assertEqual(geometry(root, row)["status"], "invalid_svg")

    def test_primary_and_foreign_keys(self):
        db = sqlite3.connect(":memory:")
        try:
            db.execute("PRAGMA foreign_keys=ON")
            load_table(db, "sources", pa.table({"source_id": ["s1"]}))
            load_table(db, "figures", pa.table({"figure_id": ["f1"], "source_id": ["s1"]}))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO figures VALUES ('f1','s1')")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO figures VALUES ('f2','missing')")
        finally:
            db.close()

    def test_release_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            names = ["README.md", *(k+".parquet" for k in KEYS)]
            for name in names:
                (p / name).write_bytes(b"example")
            manifest = {"status": "draft_not_published", "files": {n: sha256(p / n) for n in names}}
            (p / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
            (p / "README.md").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                validate_export(p)

    def test_public_url(self):
        self.assertTrue(public_url("https://example.org/record/1"))
        self.assertTrue(public_url(None))
        self.assertFalse(public_url("file:///private/data"))
        self.assertFalse(public_url("https://name:password@example.org/record"))

    def test_registry_release_filters_and_links_records(self):
        with sqlite3.connect(":memory:") as db, tempfile.TemporaryDirectory() as temp:
            db.execute("CREATE TABLE source_observations(source_id, record_id, parent_id, identity_status, attributes)")
            rows = [
                ("kmr_rock_art_se", "confirmed", "", "unique", {"aktualitetsstatus": "Bekräftad i fält", "lamningstyp": "Hällristning", "record_url": "https://example.org/private"}),
                ("kmr_rock_art_se", "unconfirmed", "", "unique", {"aktualitetsstatus": "Uppgift om lämning, ej bekräftad i fält"}),
                ("ff_rock_art_dk", "danish", "", "unique", {"anlaegstype": "Skåltegn"}),
                ("kmr_ostergotland_motifs", "cup", "confirmed", "unique", {"motif_class": "cup_mark"}),
                ("kmr_ostergotland_motifs", "disputed", "unconfirmed", "conflict", {}),
                ("kmr_uppsala_motifs", "uppsala", "confirmed", "unique", {"motif_class": "cup_mark"}),
                ("kmr_sodermanland_motifs", "sodermanland", "confirmed", "unique", {"motif_class": "cup_mark"}),
                ("kmr_vastmanland_motifs", "vastmanland", "confirmed", "unique", {"motif_class": "cup_mark"}),
                ("other_source", "withheld", "", "unique", {}),
                ("raraa_meijapao", "MJ001-001", "MJ001", "unique", {}),
                ("raraa_meijapao_xml", "MJ001-001", "MJ001", "unique", {}),
                ("raraa_meijapao", "MJ001-002", "MJ001", "conflict", {}),
                ("raraa_meijapao_xml", "MJ001-002", "MJ001", "unique", {}),
            ]
            db.executemany("INSERT INTO source_observations VALUES (?,?,?,?,?)", [(*row[:4], json.dumps(row[4])) for row in rows])
            out = Path(temp) / "registry_records.parquet"
            self.assertEqual(write_registry_records(db, out), 8)
            table = pq.read_table(out)
            self.assertEqual(table.column_names, PUBLIC_COLUMNS["registry_records"])
            records = {r["classification"]: r for r in table.to_pylist()}
            self.assertEqual([r["parent_record_id"] for r in table.to_pylist() if r["classification"] == "cup_mark"],
                             [records["rock_carving"]["record_id"]] * 4)
            self.assertEqual(records["cup_mark_site"]["country"], "DK")
            portuguese = {row["record_kind"]: row for row in table.to_pylist() if row["country"] == "PT"}
            self.assertEqual(set(portuguese), {"rock_art_outcrop", "individual_motif"})
            self.assertEqual(portuguese["individual_motif"]["parent_record_id"], portuguese["rock_art_outcrop"]["record_id"])
            db.execute("UPDATE source_observations SET parent_id='unconfirmed' WHERE record_id='cup'")
            with self.assertRaisesRegex(ValueError, "unlinked register motif"):
                write_registry_records(db, out)

    def test_register_filter(self):
        base = {"site_uid": "s", "country": "NO", "lat": 60, "lon": 10, "geo_level": "site_centroid",
                "source_url": "https://example.org/site", "motif_summary": "Helleristning, Skålgrop"}
        out = export([base, {**base, "site_uid": "outside", "lat": 20},
                      {**base, "site_uid": "unknown", "geo_level": "unverified"},
                      {**base, "site_uid": "private", "source_url": "file:///private"}])
        self.assertEqual(len(out["rows"]), 1)
        self.assertEqual(out["rows"][0][6], 3)
        self.assertEqual(out["excluded"], {"outside_country_bounds": 1, "missing_or_unverified_coordinates": 1, "missing_public_source": 1})


class AtlasDataTests(unittest.TestCase):
    def test_public_data_alignment(self):
        atlas = ROOT.parent / "website/atlas"
        def load(name):
            return json.loads((atlas / name).read_text(encoding="utf-8"))
        figures = load("figures.json")
        rows = figures["rows"]
        ids = [r[17] for r in rows]
        self.assertEqual(len(set(ids)), len(ids))
        paths = [path for i in range(-(-len(rows) // 1000)) for path in load(f"thumbs-{i}.json")]
        self.assertEqual(len(paths), len(rows))
        self.assertEqual(len(load("shape-metrics.json")["rows"]), len(rows))
        excluded, review = set(load("excluded-figures.json")), set(load("review-figures.json"))
        self.assertFalse(excluded & review)
        self.assertTrue(excluded | review <= set(ids))
        register = load("register.json")
        self.assertEqual(len(register["rows"]), len({r[3] for r in register["rows"]}))
        self.assertEqual(len(register["rows"]), sum(v["total"] for v in register["summary"].values()))
        self.assertTrue(all(-90 <= r[0] <= 90 and -180 <= r[1] <= 180 for r in register["rows"]))


if __name__ == "__main__":
    unittest.main()
