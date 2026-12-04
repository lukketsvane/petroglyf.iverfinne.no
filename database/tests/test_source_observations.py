import collections
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from research import numbered_surveys, public_catalogue, source_observations

ARCHIVE = Path(__file__).resolve().parents[1] / "helleristninger"


class SourceObservationsTest(unittest.TestCase):
    def test_numbered_survey_registration_loads_and_preserves_csv_checksum(self):
        source_id = "onega_poikalainen_ernits_2019"
        with TemporaryDirectory() as temporary:
            source_files = dict(source_observations.inputs(Path(temporary)))[source_id]
        csv_name, = source_files
        registration_name = csv_name.removesuffix(".csv") + ".survey.json"
        fingerprints = source_observations.fingerprint({source_id: source_files})
        self.assertEqual(fingerprints[source_id], {csv_name: hashlib.sha256(source_files[csv_name]).hexdigest()})
        self.assertEqual(source_observations.fingerprint({source_id: source_files}, include_registrations=True)[source_id].keys(),
                         {csv_name, registration_name})
        rows = list(numbered_surveys.observations(source_files))
        self.assertEqual(len(rows), 61)
        self.assertEqual({json.loads(row[-1])["technique"] for row in rows}, {"engraving"})
        with self.assertRaisesRegex(ValueError, "Unexpected numbered survey inventory"):
            list(numbered_surveys.observations({csv_name: source_files[csv_name] + b"\n"}))

    def test_numbered_survey_registration_rejects_duplicates_and_invalid_fields(self):
        fields = {"source_id": "new_survey", "url": "https://example.com", "sha256": "0" * 64, "technique": "painting"}
        entry = tuple(fields.values())
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            sidecar = directory / "new.survey.json"
            (directory / "new.csv").touch()
            sidecar.write_text(json.dumps(fields), encoding="utf-8")
            for legacy in ({"New.csv": ("different_source", *entry[1:])}, {"other.csv": entry}):
                with self.subTest(legacy=legacy), self.assertRaisesRegex(ValueError, "Duplicate numbered survey"):
                    numbered_surveys.load_registrations(directory, legacy)
            for key, value in (("source_id", "bad/id"), ("url", "example.com"),
                               ("sha256", "invalid"), ("technique", "invalid")):
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"invalid {key}"):
                    sidecar.write_text(json.dumps(dict(fields, **{key: value})), encoding="utf-8")
                    numbered_surveys.load_registrations(directory, {})

    def test_numbered_survey_classes_have_public_labels(self):
        for source in numbered_surveys.SOURCES:
            with self.subTest(source=source):
                rows = numbered_surveys.observations(numbered_surveys.inventory(source))
                classes = {json.loads(row[-1])["motif_class"] for row in rows}
                self.assertEqual(classes - {None} - public_catalogue.MOTIFS.keys(), set())

    def test_raraa_rock_19_retains_each_sheet_with_a_conflicting_printed_id(self):
        manifest = Path(source_observations.__file__).parent / "source-inventories/raraa-jose-esteves-rocha-19.json"
        records = json.loads(manifest.read_bytes())["records"]
        files = {row["filename"]: row["filename"].encode() for row in records}
        for row in records:
            row["sha256"] = hashlib.sha256(files[row["filename"]]).hexdigest()
        files["sheets.json"] = json.dumps({"records": records}).encode()
        with sqlite3.connect(":memory:") as db:
            source_observations.apply(db, {"raraa_jose_esteves_19": files})
            summary = source_observations.summary(db)["raraa_jose_esteves_19"]
            self.assertEqual((summary["unique_records"], summary["conflicted_rows"]), (58, 5))
            rows = db.execute("SELECT record_id,attributes FROM source_observations WHERE identity_status='conflict'").fetchall()
            self.assertEqual(sorted((r[0], json.loads(r[1])["dataverse_file_id"]) for r in rows),
                             [("VZE019-023", 4021), ("VZE019-023", 4030), ("VZE019-023", 4045),
                              ("VZE019-030", 4028), ("VZE019-030", 4046)])

    def test_bohuslan_retains_panel_counts_and_printed_pages(self):
        source = Path(source_observations.__file__).parent / "source-inventories/bohuslan-report-16.csv"
        files = {"panels.csv": source.read_bytes()}
        with sqlite3.connect(":memory:") as db:
            source_observations.apply(db, {"bohuslan_report_16": files})
            self.assertEqual(db.execute("SELECT count(*),sum(reported_count) FROM source_observations").fetchone(), (18, 106))
            parent, count, attrs = db.execute("SELECT parent_id,reported_count,attributes FROM source_observations WHERE record_code='L1959:4196'").fetchone()
            self.assertEqual((parent, count, json.loads(attrs)["report_printed_page"]), ("raa:L1959:4196", 17, 40))
        files["measurements.csv"] = b"unverified"
        with self.assertRaisesRegex(ValueError, "reviewed transcription"):
            list(source_observations.bohuslan_report_16(files))

    def test_raraa_sheets_use_printed_ids_and_check_source_bytes(self):
        manifest = Path(source_observations.__file__).parent / "source-inventories/raraa-jose-esteves-rocha-8.json"
        records = json.loads(manifest.read_bytes())["records"]
        files = {row["filename"]: row["filename"].encode() for row in records}
        for row in records:
            row["sha256"] = hashlib.sha256(files[row["filename"]]).hexdigest()
        files["sheets.json"] = json.dumps({"records": records}).encode()
        with sqlite3.connect(":memory:") as db:
            source_observations.apply(db, {"raraa_jose_esteves_8": files})
            self.assertEqual(source_observations.summary(db)["raraa_jose_esteves_8"]["unique_records"], 21)
            result = db.execute("SELECT attributes FROM source_observations WHERE record_id='VZE008-002'").fetchone()
            self.assertEqual(json.loads(result[0])["filename"], "VZE-rocha08_11.jpeg")
        files[records[0]["filename"]] += b"changed"
        with self.assertRaisesRegex(ValueError, "Invalid RARAA inventory sheet"):
            list(source_observations.raraa_jose_esteves_8(files))

    def test_raraa_xml_adds_only_verified_ids_and_checks_the_outcrop(self):
        ids = ("MJ001-017", "MJ001-018", "MJ002-001", "MJ002-002", "MJ003-001", "MJ003-002", "MJ003-003")
        rocks, motifs = ET.Element("RECORDS"), ET.Element("RECORDS")
        for code in ("MJ001", "MJ002", "MJ003"):
            ET.SubElement(rocks, "RECORD", id_mon="1", id_ed="2", id_material=code[-1], n_inventario=code)
        fields = dict.fromkeys(("descricao", "cronologia", "estilo", "tecnica", "patine",
                                "grupo", "tipo", "sub_tipo", "motivo_figura"), "NULL")
        for i, code in enumerate(ids):
            ET.SubElement(motifs, "RECORD", id_mon="1", id_ed="2", id_material=code[4],
                          n_inventario_mot=code, id_motivo=str(i), **fields)
        files = {"motivo.xml": ET.tostring(motifs), "afloramento.xml": ET.tostring(rocks)}
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, {"raraa_meijapao_xml": files})
            rows = db.execute("SELECT record_id, parent_id, attributes FROM source_observations ORDER BY record_id").fetchall()
            self.assertEqual([(row[0], row[1]) for row in rows], [(i, i.split("-")[0]) for i in ids[1:]])
            self.assertIsNone(json.loads(rows[0][2])["sub_tipo"])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        rocks[0].set("n_inventario", "MJ003")
        files["afloramento.xml"] = ET.tostring(rocks)
        with self.assertRaisesRegex(ValueError, "mislinked"):
            list(source_observations.raraa_meijapao_xml(files))

    def test_hirada_keeps_conflicting_links_and_flags_code_collisions(self):
        def motif(number, code, scene=None):
            return {
                "id": f"5b6155c4-66a9-4931-9068-{number:012d}",
                "motif_code": f"IND-LAD-SNR-Zo01-Ro0007-Su01{code}",
                "surface_id": "52bd5c91-ff95-41ca-917c-d4a9424e5fe0",
                "scene_id": scene,
                "height": -999,
                "width": 12,
                "motif_size_id": 1,
                "motif_direction_id": 2,
                "motif_drawing_id": 1,
                "production_technique_id": 3,
                "uncertain_technique": False,
                "patina_id": 2,
                "motif_category_id": 1,
                "uncertain_category": False,
                "motif_identification_id": 12,
                "uncertain_motif": False,
                "number_in_group": None,
                "motif_style_id": 11,
                "uncertain_style": False,
                "period_id": 4,
                "uncertain_period": False,
                "comments_motif": "source comment",
            }

        unique = motif(1, ".Mo001")
        rows = [unique, unique, motif(2, "-Mo002"), motif(3, "-Mo002"), motif(4, "-Mo003"),
                motif(4, "-Mo003", "da6aecef-c246-4f40-926d-9402dd1cf0a1")]
        files = {"motifs.json": json.dumps(rows).encode()}
        surface = {"record_id": unique["surface_id"], "source_id": "hirada", "record_kind": "rock_art_surface",
                   "observed_surface_code_prefix": "IND-LAD-SNR-Zo01-Ro0007-Su01",
                   "accepted_motif_links": 1, "conflicting_motif_links": 4}
        rock = {"source_id": "hirada", "record_kind": "rock_art_rock", "observed_rock_code_prefix": "IND-LAD-SNR-Zo01-Ro0007",
                "child_surface_ids": [unique["surface_id"]]}
        scene = {"source_id": "hirada", "record_kind": "rock_art_scene", "record_id": rows[-1]["scene_id"],
                 "parent_surface_id": unique["surface_id"], "observed_rock_code_prefix": rock["observed_rock_code_prefix"],
                 "motif_link_count": 1}
        site = {"record_kind": "rock_art_site", "record_code": "IND-LAD-SNR", "region_code": "IND-LAD",
                "site_name": "Site", "map_class": 3, "source_url": "https://www.hirada.org/sites/IND-LAD-SNR"}
        zone = {"record_kind": "rock_art_zone", "record_code": "IND-LAD-SNR-Zo01", "site_code": site["record_code"],
                "record_id": "4ab08f78-65fe-4979-9a67-ec7a0954fe64", "zone_name": "Zone", "source_url": site["source_url"]}
        link = {"observed_rock_code_prefix": rock["observed_rock_code_prefix"], "zone_id": zone["record_id"]}
        sources = {"hirada": files, "hirada_surfaces": {"surfaces.jsonl": json.dumps(surface).encode()},
                   "hirada_rocks": {"rocks.jsonl": json.dumps(rock).encode(), "rock-zone-links.jsonl": json.dumps(link).encode()},
                   "hirada_scenes": {"scenes.jsonl": json.dumps(scene).encode()},
                   "hirada_sites": {"sites.jsonl": json.dumps(site).encode()},
                   "hirada_zones": {"zones.jsonl": json.dumps(zone).encode()}}
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, sources)
            self.assertEqual(source_observations.summary(db)["hirada"], {
                "record_kind": "individual_motif", "unique_records": 1, "conflicted_rows": 4,
            })
            attributes, count = db.execute(
                "SELECT attributes,reported_count FROM source_observations WHERE source_id='hirada' AND identity_status='unique'"
            ).fetchone()
            self.assertIsNone(count)
            self.assertIsNone(json.loads(attributes)["height"])
            self.assertNotIn("comments_motif", json.loads(attributes))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(source_observations.summary(db)["hirada_rocks"]["unique_records"], 1)
            self.assertEqual(source_observations.summary(db)["hirada_scenes"]["unique_records"], 1)
            self.assertEqual(db.execute("SELECT parent_id FROM source_observations WHERE source_id='hirada_rocks'").fetchone()[0], zone["record_id"])
        link["zone_id"] = unique["surface_id"]
        sources["hirada_rocks"]["rock-zone-links.jsonl"] = json.dumps(link).encode()
        with sqlite3.connect(":memory:") as db, self.assertRaisesRegex(ValueError, "links differ"):
            source_observations.apply(db, sources)
        link["zone_id"] = zone["record_id"]
        sources["hirada_rocks"]["rock-zone-links.jsonl"] = json.dumps(link).encode()
        scene["motif_link_count"] = 2
        sources["hirada_scenes"]["scenes.jsonl"] = json.dumps(scene).encode()
        with sqlite3.connect(":memory:") as db, self.assertRaisesRegex(ValueError, "rock snapshot differs"):
            source_observations.apply(db, sources)
        surface["accepted_motif_links"] = 2
        sources["hirada_surfaces"]["surfaces.jsonl"] = json.dumps(surface).encode()
        with sqlite3.connect(":memory:") as db, self.assertRaisesRegex(ValueError, "surface snapshot differs"):
            source_observations.apply(db, sources)

    def test_wadi_links_original_pdf_without_inventing_an_svg(self):
        pdf = b"%PDF-1.4\n"
        digest = hashlib.sha256(pdf).hexdigest()
        path = f"sources/{digest}.pdf"
        original = {"pdf_sha256": digest, "source_pdf_file": path, "scope": "source_pdf_only",
                    "surface_ids": ["TAG:165A"], "source_entry": "TAG_165A.pdf"}
        bundle = io.BytesIO()
        with ZipFile(bundle, "w") as archive:
            archive.writestr(path, pdf)
            archive.writestr("manifest.json", json.dumps([original]))
        entries = {"TAG:165A": ("TAG", {})}
        source_observations.bind_wadi_drawings(entries, bundle.getvalue())
        self.assertEqual(entries["TAG:165A"][1], {"source_pdfs": [original]})

    def test_lower_amur_preserves_object_context_and_refuses_duplicate_ids(self):
        row = {"record_id": "PN-M53-011-001", "site_code": "PN-M53-012", "site_name": "Test site",
               "record_type": "documented_object_or_surface", "physical_context": "detached_or_displaced_block",
               "publisher_source_url": "https://aurockart.ru/catalog/", "publisher_rows": [1], "aliases": {},
               "publisher_observation_status": None, "object_character": None, "publisher_image_references": [],
               "surface_model_url": None, "publisher_physical_type": None}
        files = {"surface-inventory.json": json.dumps([row]).encode()}
        record_id, _, site, _, count, attributes = next(source_observations.lower_amur(files))
        self.assertEqual((record_id, site, count), (row["record_id"], row["site_code"], None))
        self.assertEqual(json.loads(attributes)["physical_context"], "detached_or_displaced_block")
        self.assertEqual(json.loads(attributes)["identifier_site_code"], "PN-M53-011")
        files["surface-inventory.json"] = json.dumps([row, row]).encode()
        with self.assertRaisesRegex(ValueError, "repeated Lower Amur"):
            list(source_observations.lower_amur(files))

    def test_era_preserves_the_reported_count_without_expanding_it(self):
        files = {
            "ERA_PANELS.csv": b"PANEL_ID,ERA_ID,IS_PUBLIC,VERSION\n1,31,1,2\n2,32,0,1\n",
            "ERA_MOTIF_TYPES.csv": b"MOTIF_TYPE_ID,NAME\n3,Cups\n4,Circles\n5,Lines\n",
            "ERA_MOTIFS.csv": b"PANEL_ID,MOTIF_TYPE_ID,VALUE\n1,3,7\n1,4,0\n1,5,\n2,3,9\n",
        }
        with sqlite3.connect(":memory:") as db:
            source_observations.apply(db, {"era": files})
            self.assertEqual(db.execute("SELECT record_id,parent_id,reported_count FROM source_observations").fetchall(),
                             [("1:3", "31", 7)])
            self.assertEqual(source_observations.summary(db)["era"]["record_kind"], "panel_motif_count")

    def test_irish_nms_parses_coordinates_omits_notes_and_rejects_duplicates(self):
        csv_body = (
            "OBJECTID,ENTITY_ID,CLASS_CODE,SMRS,COUNTY,TOWNLAND,COUNTY_ID,ZONE_ID,ITM_E,ITM_N,"
            "LATITUDE,LONGITUDE,MONUMENT_T,FIRST_EDIT,LATEST_EDI,WEBSITE_LI,WebNotes\n"
            "2,CL07971,ROCA,CL005-133002-,CLARE,GLENINSHEEN,4,R126542,522943,702190,"
            "53.064776421,-9.149703118,Rock art,,,https://maps.archaeology.ie/?SMRS=CL005-133002-,Narrative note\n"
            "1,KE04028,CUMS,KE045-013005-,KERRY,MAUMNAHALTORA,12,R184767,468063,606666,"
            "52.195976811,-9.929970191,Cupmarked stone,,,https://maps.archaeology.ie/?SMRS=KE045-013005-,Another note\n"
        ).encode("utf-8")
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, {"irish_nms": {"irish_nms_prehistoric_rock_art.csv": csv_body}})
            self.assertEqual(source_observations.summary(db)["irish_nms"], {
                "record_kind": "rock_art_surface", "unique_records": 2, "conflicted_rows": 0,
            })
            rows = db.execute(
                "SELECT record_id,record_code,parent_id,reported_count,attributes "
                "FROM source_observations ORDER BY record_id"
            ).fetchall()
            self.assertEqual([(r[0], r[1], r[2], r[3]) for r in rows], [
                ("CL07971", "CL005-133002-", "CLARE", None),
                ("KE04028", "KE045-013005-", "KERRY", None),
            ])
            attrs = json.loads(rows[1][4])
            self.assertEqual(attrs["objectid"], 1)
            self.assertEqual(attrs["itm_e"], 468063)
            self.assertAlmostEqual(attrs["latitude"], 52.195976811)
            self.assertNotIn("WebNotes", attrs)
            self.assertNotIn("web_notes", attrs)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

        dup_body = csv_body + (
            b"3,KE04028,ROCA,KE045-999999-,KERRY,TEST,12,,468063,606666,52.1,-9.9,Rock art,,,,\n"
        )
        with self.assertRaises(ValueError):
            list(source_observations.irish_nms({"irish_nms_prehistoric_rock_art.csv": dup_body}))

    def test_rings_in_the_rock_filters_atlantic_europe_and_omits_page_coords(self):
        csv_body = (
            "region,record_type,source,record_id,record_url,name,area,possible,page_x,page_y\n"
            "Ireland,cup,National Monuments Service,KE04028,,Maumnahaltora,Kerry,False,38.9,563.5\n"
            "Scotland,rock,ScRAP,1001,,Test Scot,Argyll,False,10.0,20.0\n"
            "England,rock,ERA,500,,Test Eng,Northumberland,False,11.0,21.0\n"
            "Galicia,rock,Wikidata,Q20021884,https://www.wikidata.org/wiki/Q20021884,Caeira,,False,12.3,45.6\n"
            "Northern Portugal,cup,OpenStreetMap,node/42,https://osm.org/node/42,Valenca,Minho,True,14.0,55.0\n"
            "Wales,ring,OpenStreetMap,way/7,,Cader,Gwynedd,False,15.0,56.0\n"
            "Brittany,rock,Wikidata,Q999,,Morbihan,,False,16.0,57.0\n"
        ).encode("utf-8")
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, {"rings_in_the_rock": {"carved_rocks.csv": csv_body}})
            self.assertEqual(source_observations.summary(db)["rings_in_the_rock"], {
                "record_kind": "rock_art_surface", "unique_records": 4, "conflicted_rows": 0,
            })
            rows = db.execute(
                "SELECT record_id,record_code,parent_id,reported_count,attributes "
                "FROM source_observations ORDER BY record_id"
            ).fetchall()
            self.assertEqual([(r[0], r[1], r[2], r[3]) for r in rows], [
                ("OpenStreetMap:node/42", "node/42", "Northern Portugal:Minho", None),
                ("OpenStreetMap:way/7", "way/7", "Wales:Gwynedd", None),
                ("Wikidata:Q20021884", "Q20021884", "Galicia", None),
                ("Wikidata:Q999", "Q999", "Brittany", None),
            ])
            attrs = json.loads(rows[0][4])
            self.assertTrue(attrs["possible"])
            self.assertNotIn("page_x", attrs)
            self.assertNotIn("page_y", attrs)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

        bad_region = csv_body + b"UnknownLand,rock,Wikidata,Q1,,,,False,1,2\n"
        with self.assertRaises(ValueError):
            list(source_observations.rings_in_the_rock({"carved_rocks.csv": bad_region}))

    def test_canonical_archive_irish_nms_and_rings_in_the_rock_counts_and_determinism(self):
        irish_file = ARCHIVE / "metadata/source-observations/irish_nms/irish_nms_prehistoric_rock_art.csv"
        rings_file = ARCHIVE / "metadata/source-observations/rings_in_the_rock/carved_rocks.csv"
        if not irish_file.is_file() or not rings_file.is_file():
            self.skipTest("Canonical irish_nms or rings_in_the_rock CSV not staged in archive")

        self.assertEqual(
            hashlib.sha256(irish_file.read_bytes()).hexdigest(),
            "7e33b8358ecb43701bb863b8e9664128be702abbb8dac12d9e474696d8256116",
        )
        self.assertEqual(
            hashlib.sha256(rings_file.read_bytes()).hexdigest(),
            "f49a775dbe62f185768777964c57ade680e0bf56209214f8a4f9b7486097b7f6",
        )

        selected = {
            sid: files
            for sid, files in source_observations.inputs(ARCHIVE)
            if sid in ("irish_nms", "rings_in_the_rock")
        }
        self.assertEqual(set(selected), {"irish_nms", "rings_in_the_rock"})

        first_irish = list(source_observations.irish_nms(selected["irish_nms"]))
        second_irish = list(source_observations.irish_nms(selected["irish_nms"]))
        self.assertEqual(first_irish, second_irish)

        first_rings = list(source_observations.rings_in_the_rock(selected["rings_in_the_rock"]))
        second_rings = list(source_observations.rings_in_the_rock(selected["rings_in_the_rock"]))
        self.assertEqual(first_rings, second_rings)

        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, selected)
            self.assertEqual(source_observations.summary(db), {
                "irish_nms": {"record_kind": "rock_art_surface", "unique_records": 950, "conflicted_rows": 0},
                "rings_in_the_rock": {"record_kind": "rock_art_surface", "unique_records": 578, "conflicted_rows": 0},
            })
            regions = collections.Counter(
                json.loads(attr)["region"]
                for (attr,) in db.execute(
                    "SELECT attributes FROM source_observations WHERE source_id='rings_in_the_rock'"
                )
            )
            self.assertEqual(dict(regions), {
                "Galicia": 464,
                "Northern Portugal": 95,
                "Wales": 13,
                "Brittany": 6,
            })
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_canonical_archive_registers_and_inventories_counts(self):
        expected = {
            "askeladden_bergkunst": 4211, "ff_rock_art_dk": 1204, "kmr_rock_art_se": 21614, "lindosa": 16,
            "museovirasto_kalliotaide": 847, "raraa_vermelhosa_outcrops": 6, "raraa_vermelhosa_scenes": 7,
            "raraa_vermelhosa_sites": 1, "seradina_r12": 23, "sicg_iphan_rupestre": 2091, "unesco_iberian_sites": 775,
        }
        selected = {sid: files for sid, files in source_observations.inputs(ARCHIVE) if sid in expected}
        if set(selected) != set(expected):
            self.skipTest("Canonical register and inventory inputs not staged in archive")
        fingerprint = source_observations.canonical(source_observations.fingerprint(selected))
        self.assertEqual(hashlib.sha256(fingerprint.encode()).hexdigest(),
                         "27e1721c6b5e926b0a3f5f5e352de90d101d1ac9efe538af849e66004d11640c")
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, selected)
            summary = source_observations.summary(db)
            self.assertEqual({sid: s["unique_records"] for sid, s in summary.items()}, expected)
            self.assertEqual(sum(s["conflicted_rows"] for s in summary.values()), 0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
