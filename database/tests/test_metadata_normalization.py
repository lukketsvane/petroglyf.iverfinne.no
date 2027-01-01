"""Regression tests for canonical taxonomy normalization and live metadata.json.gz invariants."""

import gzip
import json
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "database" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_vector_rich_metadata as meta_builder  # noqa: E402

VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
ATLAS_DIR = REPO_ROOT / "website" / "atlas"


class NormalizationUnitTests(unittest.TestCase):
    def test_normalize_country(self):
        cases = {
            "SE": "SE",
            "se": "SE",
            "NA": "NA",  # Namibia must never be confused with N/A
            "na": "NA",
            "Russia": "RU",
            "Russian Federation": "RU",
            "RUS": "RU",
            "Australia": "AU",
            "AUS": "AU",
            "India": "IN",
            "Ireland": "IE",
            "Republic of Ireland": "IE",
            "Argentina": "AR",
            "Chile": "CL",
            "Easter Island": "CL",
            "Rapa Nui": "CL",
            "Saudi Arabia": "SA",
            "Iran": "IR",
            "UK": "GB",
            "United Kingdom": "GB",
            "Scotland": "GB",
            "USA": "US",
            "United States": "US",
            "Hawaii": "US",
            "New Zealand": "NZ",
            "South Korea": "KR",
            "NO/SE": "NO/SE",
            "NO / SE": "NO/SE",
            "Norway/Sweden": "NO/SE",
            "SE/SE": "SE",
            "NON_NORDIC": "NON_NORDIC",
            "": "",
            "   ": "",
            "N/A": "",
            "unknown": "",
            "null": "",
            "XX": "",
            "123": "",
            "NO/XX": "",
            None: "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(meta_builder.normalize_country(raw), expected)

    def test_normalize_family(self):
        c2f = meta_builder.CLASS_TO_FAMILY
        for fam in meta_builder.CANONICAL_FAMILIES:
            self.assertEqual(meta_builder.normalize_family(fam), fam)
        self.assertEqual(meta_builder.normalize_family("Animal"), "animal")
        self.assertEqual(meta_builder.normalize_family("artifact"), "symbol")
        self.assertEqual(meta_builder.normalize_family("artefact"), "symbol")
        self.assertEqual(meta_builder.normalize_family("weapon"), "symbol")
        self.assertEqual(meta_builder.normalize_family("boat"), "vessel")
        self.assertEqual(meta_builder.normalize_family("fauna"), "animal")
        self.assertEqual(meta_builder.normalize_family("anthropomorph"), "human")
        self.assertEqual(meta_builder.normalize_family("unclassified"), "scene_or_unclassified")
        # Derive from normalized motif_class when family is blank or unrecognized
        self.assertEqual(meta_builder.normalize_family("", motif_class="ibex_caprid", class_to_family=c2f), "animal")
        self.assertEqual(meta_builder.normalize_family("", motif_class="object_weapon", class_to_family=c2f), "symbol")
        self.assertEqual(meta_builder.normalize_family("", motif_class="boat", class_to_family=c2f), "vessel")
        self.assertEqual(meta_builder.normalize_family("", motif_class="pictish_symbol", class_to_family=c2f), "symbol")
        self.assertEqual(meta_builder.normalize_family("bogus", motif_class="bogus", class_to_family=c2f), "scene_or_unclassified")

    def test_normalize_motif_class(self):
        cases = {
            "ibex_caprid": "caprid",
            "stupa_buddhist": "stupa",
            "tamga_symbol": "tamga",
            "mask_face": "mask",
            "geometric_symbol": "geometric",
            "spiral": "geometric_spiral",
            "serpent": "snake",
            "dog_wolf": "canid",
            "felid": "feline_predator",
            "hand": "handprint",
            "elk_cervid": "elk_moose",
            "object_weapon": "weapon",
            "chariot": "chariot_plough",
            "Bronze-Age Ship": "bronze_age_ship",
            "anthropomorph": "anthropomorph",
            "camel": "camel",
            "pictish_symbol": "pictish_symbol",
            "boat": "boat",
            "solar_symbol": "solar_symbol",
            "sun_wheel": "sun_wheel",
            "": "",
            None: "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(meta_builder.normalize_motif_class(raw), expected)

    def test_normalize_technique(self):
        cases = {
            "engraving": "engraving",
            "ENGRAVED": "engraving",
            "petroglyphs": "engraving",
            "rock carving": "engraving",
            "pecked": "pecking",
            "pecking": "pecking",
            "pecked_and_engraved": "pecking",
            "pecked engraving": "pecking",
            "pecked petroglyph": "pecking",
            "Pecked rock art drawing": "pecking",
            "Pecked / engraved rock art drawing": "pecking",
            "Pecked megalithic carving": "pecking",
            "Pecked petroglyph drawing": "pecking",
            "Pecked rock engraving drawing": "pecking",
            "Pecked / engraved petroglyph drawing": "pecking",
            "painted": "painting",
            "painting": "painting",
            "rock painting": "painting",
            "pictograph": "painting",
            "Rock painting / ochre tracing": "painting",
            "Ochre painted rock art drawing": "painting",
            "Painted rock art tracing": "painting",
            "Rock painting / petroglyph drawing": "engraved_and_painted",
            "Pecked / painted rock art drawing": "engraved_and_painted",
            "Painted / bruised rock art drawing": "engraved_and_painted",
            "Ochre painted / pecked rock art drawing": "engraved_and_painted",
            "incised": "incised",
            "filiform engraving": "incised",
            "scratched": "incised",
            "pecked_and_incised": "pecked_and_incised",
            "abraded": "abraded",
            "rubbed": "abraded",
            "bas-relief": "bas_relief",
            "low relief": "bas_relief",
            "hand stencil": "stencil",
            "stenciled": "stencil",
            "charcoal_drawing": "charcoal_drawing",
            "charcoal": "charcoal_drawing",
            "geoglyph": "geoglyph",
            "intaglio": "geoglyph",
            "cupule": "cupule",
            "unlisted_exotic_method": "other",
            "": "",
            "N/A": "",
            None: "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(meta_builder.normalize_technique(raw), expected)

    def test_normalize_period(self):
        # Casing, snake_case, and dash/punctuation duplicates collapse
        for variant in ("Bronze Age", "bronze age", "Bronze age", "BRONZE AGE", "bronze_age"):
            self.assertEqual(meta_builder.normalize_period(variant), "Bronze Age")

        self.assertEqual(meta_builder.normalize_period("bronze_age_agrarian"), "Nordic Bronze Age")
        self.assertEqual(meta_builder.normalize_period("Nordic Bronze Age"), "Nordic Bronze Age")
        self.assertEqual(meta_builder.normalize_period("stone_age_hunter"), "Nordic Stone Age (Hunter-Gatherer)")

        self.assertEqual(
            meta_builder.normalize_period("Bronze Age - Early Iron Age"),
            meta_builder.normalize_period("Bronze Age – Early Iron Age"),
        )
        self.assertEqual(
            meta_builder.normalize_period("Bronze Age - Historic"),
            meta_builder.normalize_period("Bronze Age – Historic"),
        )
        self.assertEqual(
            meta_builder.normalize_period("bronze_age_to_iron_age"),
            meta_builder.normalize_period("Bronze Age – Iron Age"),
        )
        self.assertEqual(
            meta_builder.normalize_period("Bronze Age - Iron Age"),
            "Bronze Age – Iron Age",
        )
        self.assertEqual(
            meta_builder.normalize_period("neolithic_to_bronze_age"),
            meta_builder.normalize_period("Neolithic - Bronze Age"),
        )
        self.assertEqual(
            meta_builder.normalize_period("Neolithic - Early Iron Age"),
            meta_builder.normalize_period("Neolithic – Early Iron Age"),
        )
        self.assertEqual(
            meta_builder.normalize_period("iron_age_to_historical"),
            meta_builder.normalize_period("Iron Age – Historic"),
        )
        self.assertEqual(
            meta_builder.normalize_period("Bronze Age (Okunev - Karasuk)"),
            meta_builder.normalize_period("Bronze Age (Okunev / Karasuk)"),
        )
        self.assertEqual(
            meta_builder.normalize_period("Predynastic / Neolithic Egypt (c. 4500-3000 BCE)"),
            meta_builder.normalize_period("Predynastic / Neolithic Egypt (c. 4500–3000 BCE)"),
        )
        self.assertEqual(meta_builder.normalize_period("Greek and Roman Periods"), "Graeco-Roman Period")
        self.assertEqual(meta_builder.normalize_period("upper_palaeolithic"), "Upper Paleolithic")
        self.assertEqual(meta_builder.normalize_period("Neolithic-Eneolithic"), "Neolithic – Eneolithic")
        self.assertEqual(
            meta_builder.normalize_period("Iron Age (Camunian Style IV2, late 7th-mid 5th c. BCE)"),
            "Iron Age (Camunian Style IV2, late 7th–mid 5th c. BCE)",
        )
        self.assertEqual(
            meta_builder.normalize_period("Iron Age (Camunian Style IV4-IV5, 4th-1st c. BCE)"),
            "Iron Age (Camunian Style IV4–IV5, 4th–1st c. BCE)",
        )
        # Regional chronology stays distinct
        self.assertNotEqual(
            meta_builder.normalize_period("Neolithic-Eneolithic"),
            meta_builder.normalize_period("Neolithic – Eneolithic (c. 4200–2000 BCE)"),
        )
        self.assertNotEqual(
            meta_builder.normalize_period("Upper Paleolithic (Magdalenian)"),
            meta_builder.normalize_period("Upper Paleolithic (Franco-Cantabrian)"),
        )
        # Future unknown snake_case period formats cleanly
        self.assertEqual(
            meta_builder.normalize_period("late_neolithic_to_chalcolithic"),
            "Late Neolithic – Chalcolithic",
        )
        self.assertEqual(meta_builder.normalize_period(""), "")
        self.assertEqual(meta_builder.normalize_period(None), "")

    def test_a_place_name_is_a_place(self):
        for name, place in (
            ("Shishkino Cliffs (Okladnikov 1959, p. 49)", "Shishkino Cliffs"),
            ("Syunik / Ukhtasar (Karakhanian & Safian 1970, pl. 12)", "Syunik / Ukhtasar"),
            ("Mugur-Sargol (Devlet 1980, p. 31), stone 4", "Mugur-Sargol, stone 4"),
            ("Oakley Springs (Tutuveni)", "Oakley Springs (Tutuveni)"),
            ("Naquane — Grande Roccia (Roccia 1)", "Naquane — Grande Roccia (Roccia 1)"),
        ):
            self.assertEqual(meta_builder.without_reference(name), place)

    def test_clean_date_and_valid_coords(self):
        self.assertEqual(meta_builder.clean_date(-30000), -30000)
        self.assertEqual(meta_builder.clean_date(-28000), -28000)
        self.assertEqual(meta_builder.clean_date(-9000), -9000)
        self.assertIsNone(meta_builder.clean_date(-9000, min_year=-8999))
        self.assertIsNone(meta_builder.clean_date(-9999))
        self.assertIsNone(meta_builder.clean_date(-99999))
        self.assertIsNone(meta_builder.clean_date(3000))
        self.assertIsNone(meta_builder.clean_date(None))
        self.assertEqual(meta_builder.valid_coords(56.8, -3.4), (56.8, -3.4))
        self.assertIsNone(meta_builder.valid_coords(0.0, 0.0))
        self.assertIsNone(meta_builder.valid_coords(95.0, 10.0))

    def test_default_period_dates_validity(self):
        defaults = meta_builder.DEFAULT_PERIOD_DATES
        self.assertNotIn("Unknown", defaults)
        self.assertNotIn("unknown", defaults)
        for period, entry in defaults.items():
            with self.subTest(period=period):
                self.assertEqual(meta_builder.normalize_period(period), period)
                df, dt = entry["date_from"], entry["date_to"]
                self.assertIsInstance(df, int)
                self.assertIsInstance(dt, int)
                self.assertLessEqual(df, dt)
                self.assertGreaterEqual(df, -100000)
                self.assertLessEqual(dt, 2050)


class LiveMetadataBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
        gz_bytes = (VECTOR_DATA_DIR / "metadata.json.gz").read_bytes()
        cls.meta_gz_size = len(gz_bytes)
        cls.meta = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
        cls.review_figures = json.loads((ATLAS_DIR / "review-figures.json").read_text(encoding="utf-8"))

    def _decode(self, rec_id):
        row = self.meta["items"][rec_id]
        return {
            "country": self.meta["countries"][row[0]],
            "region": self.meta["regions"][row[1]],
            "site": self.meta["sites"][row[2]],
            "family": self.meta["families"][row[3]],
            "motif_class": self.meta["classes"][row[4]],
            "period": self.meta["periods"][row[5]],
            "technique": self.meta["techniques"][row[6]],
            "date_from": row[7],
            "date_to": row[8],
            "lat": row[9],
            "lon": row[10],
            "locator": row[11],
        }

    def test_index_parity_and_size(self):
        self.assertEqual(self.meta["version"], 1)
        self.assertLess(self.meta_gz_size, meta_builder.MAX_GZIP_BYTES)
        self.assertEqual(self.meta["total"], self.index["total"])
        self.assertEqual(len(self.meta["items"]), self.index["total"])
        self.assertEqual(set(self.meta["items"].keys()), {r[0] for r in self.index["records"]})

    def test_policy_cleanliness_zero_hits(self):
        policy_re = meta_builder.POLICY_RE
        for rec_id, label, _group, _chunk in self.index["records"]:
            self.assertIsNone(policy_re.search(label), f"Policy hit in index label for {rec_id}: {label!r}")
        for dict_name in ("countries", "regions", "sites", "families", "classes", "periods", "techniques"):
            for val in self.meta[dict_name]:
                self.assertIsNone(policy_re.search(val), f"Policy hit in {dict_name}: {val!r}")
        for rec_id, row in self.meta["items"].items():
            if row[11]:
                self.assertIsNone(policy_re.search(row[11]), f"Policy hit in locator for {rec_id}: {row[11]!r}")

    def test_canonical_dictionaries_and_idempotency(self):
        countries = self.meta["countries"][1:]
        families = self.meta["families"][1:]
        classes = self.meta["classes"][1:]
        periods = self.meta["periods"][1:]
        techniques = self.meta["techniques"][1:]

        # Exact canonical families (at most 5)
        self.assertLessEqual(len(families), len(meta_builder.CANONICAL_FAMILIES))
        self.assertTrue(set(families).issubset(meta_builder.CANONICAL_FAMILY_SET), f"Unexpected families: {families}")

        # Crisp canonical techniques (<= 12)
        self.assertLessEqual(len(techniques), len(meta_builder.CANONICAL_TECHNIQUES))
        self.assertTrue(
            set(techniques).issubset(meta_builder.CANONICAL_TECHNIQUE_SET),
            f"Unexpected techniques: {techniques}",
        )

        # Clean ISO-2 / slash-joined ISO-2 countries only
        for c in countries:
            self.assertEqual(meta_builder.normalize_country(c), c, f"Non-canonical country: {c!r}")
            if c != "NON_NORDIC":
                parts = c.split("/")
                self.assertTrue(
                    all(p in meta_builder.VALID_ISO2_COUNTRIES for p in parts),
                    f"Invalid ISO-2 country code: {c!r}",
                )

        # Idempotency: normalizing any dictionary entry must return itself with zero duplicates
        for cls_name in classes:
            self.assertEqual(meta_builder.normalize_motif_class(cls_name), cls_name, f"Non-canonical class: {cls_name!r}")
        for period in periods:
            self.assertEqual(meta_builder.normalize_period(period), period, f"Non-canonical period: {period!r}")
        for tech in techniques:
            self.assertEqual(meta_builder.normalize_technique(tech), tech, f"Non-canonical technique: {tech!r}")
        for site in self.meta["sites"]:
            self.assertEqual(meta_builder.without_reference(site), site, f"A book in a place name: {site!r}")

    def test_row_invariants_and_spot_checks(self):
        # A country or a technique is empty only where the book itself does not say.
        record = json.loads((REPO_ROOT / "database/research/results/places-settled-20270101.json").read_bytes())
        silent = {key: {rec_id for figure in record["figures"] if figure[key] == word for rec_id in figure["ids"]} for key, word in (("country", ""), ("made", "unknown"))}
        dates = json.loads((REPO_ROOT / "database/research/results/dates-settled-20270101.json").read_bytes())
        silent["made"] |= {rec_id for row in dates["rows"] if row["now"].get("technique") == "unknown" for rec_id in row["ids"]}
        for rec_id, row in self.meta["items"].items():
            c_i, r_i, s_i, f_i, cl_i, p_i, t_i, d_from, d_to, lat, lon, _loc = row
            self.assertTrue(c_i or rec_id in silent["country"], f"Empty country on {rec_id}")
            self.assertGreater(r_i, 0, f"Empty region on {rec_id}")
            self.assertGreater(s_i, 0, f"Empty site on {rec_id}")
            self.assertGreater(f_i, 0, f"Empty family on {rec_id}")
            self.assertGreater(cl_i, 0, f"Empty motif_class on {rec_id}")
            self.assertGreater(p_i, 0, f"Empty period on {rec_id}")
            self.assertTrue(t_i or rec_id in silent["made"], f"Empty technique on {rec_id}")
            if d_from is not None and d_to is not None:
                self.assertLessEqual(d_from, d_to, f"Inverted date range on {rec_id}: {d_from} > {d_to}")
            if lat is not None or lon is not None:
                self.assertIsNotNone(lat)
                self.assertIsNotNone(lon)
                self.assertTrue(-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0)

        for rec_id in self.review_figures:
            if rec_id in self.meta["items"]:
                self.assertEqual(self._decode(rec_id)["family"], "scene_or_unclassified")

        # Spot-checks across regions & newly recovered fields
        ca = self._decode("ca-sher1980-p082-01")
        self.assertEqual((ca["country"], ca["family"], ca["motif_class"]), ("TJ", "human", "anthropomorph"))
        self.assertEqual((ca["date_from"], ca["date_to"]), (-8000, -4000))

        fez = self._decode("ekade-1937-p005-05")
        self.assertEqual((fez["country"], fez["family"], fez["motif_class"]), ("DZ", "animal", "camel"))

        na = self._decode("schaafsma1963-fig03-01")
        self.assertEqual((na["country"], na["family"], na["motif_class"]), ("US", "human", "anthropomorph"))

        wellcome = self._decode("global-scand-wellcome-m0015074-upper-whale-elks")
        self.assertEqual(wellcome["country"], "NO/SE")

        # Top-level lat/lon recovery spot-check (scotland-pictish-wave2)
        if "sc3-p009-01" in self.meta["items"]:
            pict = self._decode("sc3-p009-01")
            self.assertEqual((pict["country"], pict["technique"]), ("GB", ""))
            self.assertAlmostEqual(pict["lat"], 56.8, places=4)
            self.assertAlmostEqual(pict["lon"], -3.4, places=4)

        # Pleistocene date_from recovery spot-check (arnhem-gabarnmang-wave1)
        gab = self._decode("gabarnmang-a5-p323-m001")
        self.assertEqual((gab["country"], gab["date_from"]), ("AU", -28000))

        # The original corpus had 100,123 date pairs and 151 undated entries.
        # Survey illustration years are not archaeological dates.
        missing = set()
        for rec_id, row in self.meta["items"].items():
            if row[7] is None or row[8] is None:
                missing.add(rec_id)
                self.assertEqual(
                    self.meta["periods"][row[5]],
                    "Unknown",
                    f"Undated non-Unknown record {rec_id}: period={self.meta['periods'][row[5]]!r}",
                )
        held = json.loads((REPO_ROOT / "database/research/tracing-holds/raa-images.json").read_bytes())
        self.assertEqual(len(held), 17)
        self.assertEqual({r["rights"] for r in held}, {"http://rightsstatements.org/vocab/InC/1.0/"})
        held_ids = {key for image in held for key in image["ids"]}
        self.assertEqual(len(held_ids), 53)
        for name in ("not-rock-art", "custodians"):
            held_ids |= {key for entry in json.loads((REPO_ROOT / f"database/research/tracing-holds/{name}.json").read_bytes()) for key in entry["ids"]}
        self.assertEqual(len(held_ids), 53 + 2_224 + 825)
        self.assertTrue(held_ids.isdisjoint(self.meta["items"]))
        # Arcà records D157 as style XX (undetermined).
        missing.remove("naquane-naq1-d157")
        self.assertGreaterEqual(self.meta["total"] - len(missing), 100123 - len(held_ids))
        sources = REPO_ROOT / "database" / "research" / "tracing-sources"
        for group in {row[2] for row in self.index["records"] if row[0] in missing}:
            manifest = sources / f"{group}.json"
            if not manifest.is_file():
                continue
            for record in json.loads(manifest.read_bytes()):
                if record.get("mask_iou") != 1 or record.get("period") != "Unknown":
                    continue
                rec_id = record["id"]
                self.assertTrue(record["source_id"] and record["source_locator"])
                self.assertEqual([record["date_from"], record["date_to"]], [None, None])
                self.assertEqual(self.meta["items"][rec_id][7:9], [None, None])
                missing.remove(rec_id)
        # On 1 January 2027 the years that no source gives were taken away.
        taken_away = sum(row["drawings"] for row in dates["rows"] if row["now"]["from"] is None)
        self.assertLessEqual(len(missing), 151 + taken_away)

    def test_naquane_phase_and_size_alignment(self):
        path = REPO_ROOT / "database/research/tracing-sources/valcamonica-wave1.json"
        records = json.loads(path.read_bytes())
        self.assertEqual(len(records), 703)
        sizes = self.meta["sizes_mm"]
        self.assertEqual(sum(r["id"] in sizes for r in records), 697)
        self.assertEqual(sum(r["reported_style"].startswith("VII") for r in records), 19)
        for rec in records:
            key = rec["id"]
            row = self.meta["items"][key]
            self.assertEqual(sizes.get(key), rec.get("reported_size_mm"))
            self.assertEqual(self.meta["periods"][row[5]], rec["period"])
            self.assertEqual(row[7:9], [rec["date_from"], rec["date_to"]])
            if rec["reported_style"].startswith("VII"):
                self.assertGreater(row[7], 1500)
            if rec["reported_style"] == "V1":
                self.assertEqual(row[7:9], [101, 500])


if __name__ == "__main__":
    unittest.main()
