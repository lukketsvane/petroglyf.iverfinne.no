import csv
import gzip
import hashlib
import json
import math
import re
import sys
import unittest
from collections import Counter
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "database" / "scripts"))
from build_vector_rich_metadata import NORDIC, NORDIC_PERIODS, normalize_period, published_point, withdrawn_names  # noqa: E402

VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
SUPPLEMENTS_DIR = REPO_ROOT / "website" / "public" / "vector-supplements"
EXCLUSIONS_PATH = Path(__file__).with_name("fixtures") / "confirmed_exclusions.json"
PRIVATE_EXCLUSIONS_PATH = (
    REPO_ROOT / "database" / ".local" / "swarm-dataset-v2" / "quality-auditor" / "confirmed_exclusions.json"
)

MIN_EXPECTED_TOTAL = 84264
EXPECTED_FIGURES_COUNT = 19170
EXPECTED_ARCHIVE_COUNT = 20302
MIN_EXPECTED_GROUPS_COUNT = 150
MIN_EXPECTED_CHUNKS_COUNT = 278
MAX_METADATA_GZIP_BYTES = 1_500_000

PROMOTED_WAVES = {
    "central-asia-sher1980-wave1": {
        "count": 252,
        "sha256": "44652333aed89f1f9fdeea92a0ebc2e0e4d1147a4fc68e44c5e035b36f2bff98",
    },
    "fezzan-ekade-ektab-1937-wave1": {
        "count": 152,
        "sha256": "c41cf839a71dd675fad78d0d5051e37f058868defb1c8fc067fecfa37047cbcb",
    },
    "na-schaafsma-1963-wave1": {
        "count": 226,
        "sha256": "c35cc3428d765d806a5c9ae93d97aac31835150bffee599b0c72e8671baafbe0",
    },
}

POLICY_RE = re.compile(
    r"creative\s*commons|\bcc\s*by\b|\bcc0\b|public\s+domain|contributor:|licen[cs]|attribution|credit|europeana",
    re.I,
)
DISALLOWED_SVG_ATTRS = ("transform", "style", "mask", "clip-path", "filter")
SVG_NS = "{http://www.w3.org/2000/svg}"


def _extract_svg_geometry(svg_bytes: bytes) -> list[str]:
    root = ET.fromstring(svg_bytes)
    nodes = list(root)
    appearance = [root]
    if len(nodes) == 1 and nodes[0].tag == f"{SVG_NS}g":
        appearance.append(nodes[0])
        nodes = list(nodes[0])
    if len(nodes) != 1 or nodes[0].tag != f"{SVG_NS}path":
        raise AssertionError("Expected a single-<path> SVG")
    path = nodes[0]
    for node in (*appearance, path):
        for attr in DISALLOWED_SVG_ATTRS:
            if node.get(attr) is not None:
                raise AssertionError(f"Disallowed SVG attribute {attr!r}")
    fill_rule = path.get("fill-rule", "nonzero")
    if fill_rule != "evenodd":
        raise AssertionError(f"Expected fill-rule='evenodd', got {fill_rule!r}")
    return [root.attrib["viewBox"], path.attrib["d"], fill_rule]


class WavePromotionEnrichmentAcceptanceTests(unittest.TestCase):
    @classmethod
    def _load_index(cls) -> dict:
        return json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))

    @classmethod
    def _load_metadata(cls) -> dict:
        gz_bytes = (VECTOR_DATA_DIR / "metadata.json.gz").read_bytes()
        return json.loads(gzip.decompress(gz_bytes).decode("utf-8"))

    def test_index_json_consistency(self):
        index = self._load_index()
        records = index["records"]
        groups = index["groups"]
        chunks = index["chunks"]

        total = index["total"]
        self.assertGreaterEqual(total, MIN_EXPECTED_TOTAL)
        self.assertEqual(index["archive_count"], EXPECTED_ARCHIVE_COUNT)
        self.assertEqual(len(records), total)
        self.assertGreaterEqual(len(groups), MIN_EXPECTED_GROUPS_COUNT)
        self.assertGreaterEqual(len(chunks), MIN_EXPECTED_CHUNKS_COUNT)
        self.assertEqual(sum(g["count"] for g in groups), total)
        self.assertEqual(sum(c["count"] for c in chunks), total)

        ids = [r[0] for r in records]
        self.assertEqual(len(set(ids)), total, "Duplicate IDs found in index.json")

        groups_by_key = {g["key"]: g for g in groups}
        self.assertIn("figures", groups_by_key)
        self.assertEqual(groups_by_key["figures"]["count"], EXPECTED_FIGURES_COUNT)
        for wave_key, spec in PROMOTED_WAVES.items():
            self.assertIn(wave_key, groups_by_key)
            self.assertEqual(groups_by_key[wave_key]["count"], spec["count"])

        chunk_counts_from_records = [0] * len(chunks)
        for _rec_id, _label, _group, chunk_idx in records:
            self.assertGreaterEqual(chunk_idx, 0)
            self.assertLess(chunk_idx, len(chunks))
            chunk_counts_from_records[chunk_idx] += 1
        self.assertEqual(chunk_counts_from_records, [c["count"] for c in chunks])

    def test_promoted_wave_zips_and_geometries(self):
        index = self._load_index()
        groups_by_key = {g["key"]: g for g in index["groups"]}
        promoted_geoms = {}
        promoted_d_to_ids: dict[str, list[str]] = {}

        for wave_key, spec in PROMOTED_WAVES.items():
            zip_path = SUPPLEMENTS_DIR / f"{wave_key}.zip"
            self.assertTrue(zip_path.is_file(), f"Missing companion ZIP: {zip_path}")

            disk_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            self.assertEqual(disk_sha, spec["sha256"], f"ZIP SHA-256 mismatch for {wave_key}")

            archive_meta = groups_by_key[wave_key].get("archive")
            self.assertIsNotNone(archive_meta, f"Missing archive metadata for {wave_key}")
            self.assertEqual(archive_meta["url"], f"/vector-supplements/{wave_key}.zip")
            self.assertEqual(archive_meta["sha256"], spec["sha256"])
            self.assertEqual(archive_meta["count"], spec["count"])
            self.assertEqual(archive_meta["panels"], 0)

            zip_geoms = {}
            with zipfile.ZipFile(zip_path) as zf:
                names = zf.namelist()
                self.assertEqual(sum(n.startswith("panels/") for n in names), 0)
                svg_names = [n for n in names if n.endswith(".svg")]
                self.assertEqual(len(svg_names), spec["count"])
                for name in svg_names:
                    motif_id = Path(name).stem
                    self.assertNotIn(motif_id, zip_geoms)
                    zip_geoms[motif_id] = _extract_svg_geometry(zf.read(name))

            shard_path = VECTOR_DATA_DIR / f"supplement-{wave_key}.json.gz"
            self.assertTrue(shard_path.is_file(), f"Missing shard: {shard_path}")
            shard_data = json.loads(gzip.decompress(shard_path.read_bytes()).decode("utf-8"))
            self.assertEqual(len(shard_data), spec["count"])
            self.assertEqual(set(shard_data.keys()), set(zip_geoms.keys()))
            for motif_id, geom in zip_geoms.items():
                self.assertEqual(shard_data[motif_id], geom, f"Geometry mismatch for {motif_id}")
                self.assertNotIn(motif_id, promoted_geoms, f"Duplicate promoted ID: {motif_id}")
                promoted_geoms[motif_id] = geom
                promoted_d_to_ids.setdefault(geom[1], []).append(motif_id)

        self.assertEqual(len(promoted_geoms), sum(s["count"] for s in PROMOTED_WAVES.values()))
        self.assertTrue(
            all(len(v) == 1 for v in promoted_d_to_ids.values()),
            "Geometry collision within promoted waves",
        )

        # Verify 0 ID and geometry collisions against all other live shards
        promoted_shards = {f"supplement-{k}.json.gz" for k in PROMOTED_WAVES}
        for chunk in index["chunks"]:
            if chunk["file"] in promoted_shards:
                continue
            shard = json.loads(gzip.decompress((VECTOR_DATA_DIR / chunk["file"]).read_bytes()).decode("utf-8"))
            for existing_id, geom in shard.items():
                self.assertNotIn(existing_id, promoted_geoms, f"ID collision with {chunk['file']}: {existing_id}")
                self.assertNotIn(geom[1], promoted_d_to_ids, f"Geometry collision with {existing_id} in {chunk['file']}")

    def test_confirmed_exclusions_absent(self):
        self.assertTrue(EXCLUSIONS_PATH.is_file(), f"Missing exclusions file: {EXCLUSIONS_PATH}")
        payload = json.loads(EXCLUSIONS_PATH.read_text(encoding="utf-8"))
        excluded_ids = {item["id"] for item in payload["confirmed_non_motif_exclusions"]}
        self.assertEqual(len(excluded_ids), 31)
        if PRIVATE_EXCLUSIONS_PATH.is_file():
            original = json.loads(PRIVATE_EXCLUSIONS_PATH.read_text(encoding="utf-8"))
            self.assertEqual(excluded_ids, {item["id"] for item in original["confirmed_non_motif_exclusions"]})

        index = self._load_index()
        index_ids = {r[0] for r in index["records"]}
        self.assertEqual(index_ids & excluded_ids, set(), "Excluded IDs still in index.json")

        for shard_path in sorted(VECTOR_DATA_DIR.glob("*.json.gz")):
            if shard_path.name == "metadata.json.gz":
                continue
            shard_data = json.loads(gzip.decompress(shard_path.read_bytes()).decode("utf-8"))
            if isinstance(shard_data, dict):
                overlap = set(shard_data.keys()) & excluded_ids
                self.assertEqual(overlap, set(), f"Excluded IDs still in {shard_path.name}: {overlap}")

        metadata = self._load_metadata()
        self.assertEqual(set(metadata["items"].keys()) & excluded_ids, set(), "Excluded IDs still in metadata.json.gz")

    def test_material_that_is_not_rock_art_stays_out(self):
        self._assert_stays_out("not-rock-art", 2_216)

    def test_drawings_that_wait_for_their_custodians_stay_out(self):
        self._assert_stays_out("custodians", 825)

    def _assert_stays_out(self, name, count):
        load = lambda path: json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
        held = load(f"database/research/tracing-holds/{name}.json")
        ids = {key for entry in held for key in entry["ids"]}
        self.assertEqual(sum(len(entry["ids"]) for entry in held), count)
        self.assertEqual(len(ids), count)
        self.assertTrue(ids.isdisjoint(r[0] for r in self._load_index()["records"]))
        self.assertTrue(ids.isdisjoint(self._load_metadata()["items"]))
        decided = {**load("website/atlas/excluded-figures.json"), **load("website/atlas/review-figures.json")}
        for entry in held:
            if entry["group"] == "figures":
                self.assertLessEqual(set(entry["ids"]), decided.keys())
                continue
            source = REPO_ROOT / f"database/research/tracing-sources/{entry['group']}.json"
            if source.is_file():
                self.assertTrue(ids.isdisjoint(r["id"] for r in json.loads(source.read_bytes())))
            archive = SUPPLEMENTS_DIR / f"{entry['group']}.zip"
            if archive.is_file():
                with zipfile.ZipFile(archive) as zf:
                    self.assertTrue(ids.isdisjoint(Path(name).stem for name in zf.namelist()))

    def test_settled_places_are_the_published_ones(self):
        meta = self._load_metadata()
        record = json.loads((REPO_ROOT / "database/research/results/places-settled-20270101.json").read_bytes())
        seen = set()
        for figure in record["figures"]:
            point = list(published_point(figure["country"], figure["lat"], figure["lon"]))
            for rec_id in figure["ids"]:
                self.assertNotIn(rec_id, seen)
                seen.add(rec_id)
                row = meta["items"][rec_id]
                self.assertEqual([meta["countries"][row[0]], meta["sites"][row[2]], row[9:11]], [figure["country"], figure["site"], point], rec_id)
        self.assertEqual(len(seen), record["changed"]["drawings_read_again"])

    def test_settled_dates_are_the_published_ones(self):
        load = lambda path: json.loads((REPO_ROOT / path).read_bytes())
        meta, group_of = self._load_metadata(), {r[0]: r[2] for r in self._load_index()["records"]}
        dated = lambda row: (meta["periods"][row[5]], row[7], row[8])
        have = Counter((group_of[i], meta["countries"][row[0]], meta["regions"][row[1]], *dated(row)) for i, row in meta["items"].items())
        for entry in load("database/research/results/dates-settled-20270101.json")["rows"]:
            now = (entry["now"]["period"], entry["now"]["from"], entry["now"]["to"])
            self.assertGreaterEqual(have[(entry["collection"], entry["country"], entry["region"], *now)], entry["drawings"])
            for rec_id in entry.get("ids", ()):
                self.assertEqual(dated(meta["items"][rec_id]), now, rec_id)
        # The map gives a picture drawing the same years as the library. It has no years after the Iron Age.
        figures = load("website/atlas/figures.json")
        at = [figures["fields"].index(name) for name in ("id", "period", "date_from", "date_to")]
        for rec_id, period, *years in ([row[n] for n in at] for row in figures["rows"]):
            if rec_id in meta["items"]:
                name, *published = dated(meta["items"][rec_id])
                self.assertEqual(years, published if (published[1] or 0) <= 0 else [None, None], rec_id)
                if years[0] is not None:
                    self.assertEqual(NORDIC_PERIODS.get(tuple(years), normalize_period(figures["periods"][period])), name, rec_id)

    def test_points_outside_the_nordic_countries_are_about_a_kilometre(self):
        meta = self._load_metadata()
        fine = {meta["countries"][row[0]] for row in meta["items"].values() if row[9] is not None and [round(v, 2) for v in row[9:11]] != row[9:11]}
        self.assertLessEqual(fine, NORDIC)

    def test_boman_plate_places_and_hodar_classes(self):
        meta = self._load_metadata()
        plate = {k: v for k, v in meta["items"].items() if k.startswith("bom08-p375-")}
        countries = [meta["countries"][row[0]] for row in plate.values()]
        self.assertEqual({c: countries.count(c) for c in countries}, {"AR": 10, "PE": 1, "CL": 2, "US": 12, "CO": 1, "BR": 4})
        for key, row in plate.items():
            self.assertRegex(row[11], rf"^Boman 1908 vol\. 2, p\. 375, fig\. 152 no\. \d+, motif {int(key[-2:])}$")
            self.assertNotEqual(meta["sites"][row[2]], "NW Argentina (Boman 1908, p. 375)")
        classes = {k: meta["classes"][meta["items"][f"manp3-{k}"][4]] for k in ("t064-06", "t064-11", "t065-09", "t066-09")}
        self.assertEqual(classes, {"t064-06": "architecture", "t064-11": "architecture", "t065-09": "architecture", "t066-09": "floral_vase"})

    def test_hodar_classes_follow_the_book(self):
        classes = {
            "Tier": "quadruped_other", "Pferd": "horse", "Hund": "canid", "Wolf": "canid", "Felide": "feline_predator",
            "Löwe": "feline_predator", "Raubtier": "feline_predator", "Vogel": "bird", "Greifvogel": "bird", "Schlange": "snake",
            "Echse": "lizard", "Kamel": "camel", "Cervide": "deer", "Buckelrind": "bovid", "Bovide": "bovid", "Caprinus": "caprid",
            "Drache": "zoomorph", "Fabeltier": "zoomorph", "Anthropomorphes Symbol": "anthropomorph", "Axt": "weapon", "Baum": "tree",
            "Bauwerk": "architecture", "Blume": "floral_vase", "Blüte": "floral_vase", "Gefäß": "floral_vase", "Dreizack": "trident",
            "Svastika": "swastika", "Scheibe": "solar_symbol", "Kreis": "circle", "Kreuz": "cross", "Spirale": "geometric_spiral",
            "Ornament": "geometric", "Punkt": "geometric", "Wagen": "chariot_plough", "Unklar": "unclassified_motif",
            "Markhor": "caprid", "Reiter": "rider", "Krieger": "hunter_warrior", "Jäger": "hunter_warrior",
            "Mensch": "anthropomorph", "Gehörntes(?) anthrop. Wesen": "anthropomorph",
        }
        path = REPO_ROOT / "database/research/source-inventories/hodar-heidelberg-manp3.csv"
        with path.open(encoding="utf-8", newline="") as handle:
            register = {row["source_code"]: row["reported_motif_class"] for row in csv.DictReader(handle)}
        meta = self._load_metadata()
        found = {k: re.search(r", engraving (\d+:\d+) \((.+)\)$", row[11]) for k, row in meta["items"].items() if k.startswith("manp3-")}
        named = {k: match.groups() for k, match in found.items() if match}
        self.assertEqual(len(named), 365)
        self.assertEqual(sum(number in register for number, _ in named.values()), 277)
        for key, (number, word) in named.items():
            with self.subTest(key):
                self.assertEqual(meta["classes"][meta["items"][key][4]], classes[word.rstrip("?")])
                self.assertEqual(register.get(number, word), word)

    def test_guessed_names_are_not_published(self):
        figures = json.loads((REPO_ROOT / "website/atlas/figures.json").read_text(encoding="utf-8"))
        records, meta = self._load_index()["records"], self._load_metadata()
        withdrawn = withdrawn_names(records, figures)
        self.assertEqual(len(withdrawn), 52_485)
        unnamed = {"unclassified_motif", "fragment_unreadable", "non_motif_artifact"}
        guess = re.compile(r"(?:\) | — )(?!(?:unclassified )?motif)[a-z ]+ #\d+$| — (?:human figure|anthropomorph|quadruped|caprid|bronze age ship)\b[^—]* \[", re.I)
        named = 0
        for rec_id, label, group, _chunk in records:
            row = meta["items"][rec_id]
            family, motif_class = meta["families"][row[3]], meta["classes"][row[4]]
            named += motif_class not in unnamed
            if rec_id in withdrawn:
                self.assertIn(motif_class, unnamed, rec_id)
                self.assertEqual(family, "scene_or_unclassified", rec_id)
                self.assertNotRegex(label, guess)
                self.assertTrue(group != "figures" or label == "unclassified motif", rec_id)
        self.assertEqual(named, 41_741)

    def test_metadata_enrichment_policy_and_spot_checks(self):
        index = self._load_index()
        total = index["total"]
        meta_path = VECTOR_DATA_DIR / "metadata.json.gz"
        self.assertTrue(meta_path.is_file(), f"Missing {meta_path}")
        self.assertLess(meta_path.stat().st_size, MAX_METADATA_GZIP_BYTES)

        meta = self._load_metadata()
        self.assertEqual(meta["version"], 1)
        self.assertGreaterEqual(meta["total"], MIN_EXPECTED_TOTAL)
        self.assertEqual(meta["total"], total)
        items = meta["items"]
        self.assertEqual(len(items), total)
        self.assertEqual(set(items.keys()), {r[0] for r in index["records"]})

        # 0 POLICY_RE hits across index labels, metadata dictionaries, and locators
        for rec_id, label, _group, _chunk_idx in index["records"]:
            self.assertIsNone(POLICY_RE.search(label), f"Policy hit in index label for {rec_id}: {label!r}")

        for dict_name in ("countries", "regions", "sites", "families", "classes", "periods", "techniques"):
            for val in meta[dict_name]:
                self.assertIsNone(POLICY_RE.search(val), f"Policy hit in {dict_name}: {val!r}")

        # A country or a technique is empty only where the book itself does not say.
        record = json.loads((REPO_ROOT / "database/research/results/places-settled-20270101.json").read_bytes())
        silent = {key: {rec_id for figure in record["figures"] if figure[key] == word for rec_id in figure["ids"]} for key, word in (("country", ""), ("made", "unknown"))}
        dates = json.loads((REPO_ROOT / "database/research/results/dates-settled-20270101.json").read_bytes())
        silent["made"] |= {rec_id for row in dates["rows"] if row["now"].get("technique") == "unknown" for rec_id in row["ids"]}
        for rec_id, row in items.items():
            country_i, region_i, site_i, family_i, class_i, period_i, tech_i, d_from, d_to, _lat, _lon, locator = row
            self.assertTrue(country_i or rec_id in silent["country"], f"Empty country for {rec_id}")
            self.assertGreater(family_i, 0, f"Empty family for {rec_id}")
            self.assertGreater(class_i, 0, f"Empty motif_class for {rec_id}")
            self.assertGreater(region_i, 0, f"Empty region for {rec_id}")
            self.assertGreater(site_i, 0, f"Empty site for {rec_id}")
            self.assertGreater(period_i, 0, f"Empty period for {rec_id}")
            self.assertTrue(tech_i or rec_id in silent["made"], f"Empty technique for {rec_id}")
            if d_from is not None and d_to is not None:
                self.assertLessEqual(d_from, d_to, f"Inverted date range for {rec_id}: {d_from} > {d_to}")
            if locator:
                self.assertIsNone(POLICY_RE.search(locator), f"Policy hit in locator for {rec_id}: {locator!r}")

        def decode(rec_id: str) -> dict:
            r = items[rec_id]
            return {
                "country": meta["countries"][r[0]],
                "region": meta["regions"][r[1]],
                "site": meta["sites"][r[2]],
                "family": meta["families"][r[3]],
                "motif_class": meta["classes"][r[4]],
                "period": meta["periods"][r[5]],
                "technique": meta["techniques"][r[6]],
                "date_from": r[7],
                "date_to": r[8],
                "lat": r[9],
                "lon": r[10],
                "locator": r[11],
            }

        # Spot-checks across all 3 promoted waves
        ca = decode("ca-sher1980-p082-01")
        self.assertEqual((ca["country"], ca["family"], ca["motif_class"]), ("TJ", "human", "anthropomorph"))
        self.assertEqual((ca["date_from"], ca["date_to"]), (-8000, -4000))
        self.assertAlmostEqual(ca["lat"], 38.02, places=4)
        self.assertAlmostEqual(ca["lon"], 73.95, places=4)
        self.assertIn("Fig. 18", ca["locator"])

        fez = decode("ekade-1937-p005-05")
        self.assertEqual((fez["country"], fez["family"], fez["motif_class"]), ("DZ", "animal", "camel"))
        self.assertEqual((fez["date_from"], fez["date_to"]), (-1000, 1900))
        self.assertAlmostEqual(fez["lat"], 25.5, places=4)
        self.assertAlmostEqual(fez["lon"], 9.5, places=4)
        self.assertIn("Fig. 6-12", fez["locator"])

        na = decode("schaafsma1963-fig03-01")
        self.assertEqual((na["country"], na["family"], na["motif_class"]), ("US", "human", "anthropomorph"))
        self.assertEqual((na["date_from"], na["date_to"]), (700, 1050))
        self.assertAlmostEqual(na["lat"], 36.8, places=4)
        self.assertAlmostEqual(na["lon"], -107.64, places=4)
        self.assertIn("Schaafsma", na["locator"])

        # Spot-checks on enriched figures locators and country fixes
        self.assertEqual(decode("hr_8091246f28fc_001")["locator"], "Askeladden:102659")
        self.assertEqual(decode("hr_009a563ccc28_000")["locator"], "L1935:5803 (Ådals-Liden 193:1)")
        self.assertEqual(decode("global-scand-wellcome-m0015074-upper-whale-elks")["country"], "NO/SE")
        self.assertEqual(decode("global-scand-wellcome-m0015074-lower-reindeer-group")["country"], "NO/SE")

    def test_similarity_manifest_alignment(self):
        index = self._load_index()
        sim_dir = VECTOR_DATA_DIR / "similarity"
        manifest_path = sim_dir / "manifest.json"
        self.assertTrue(manifest_path.is_file(), f"Missing {manifest_path}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        total = index["total"]
        self.assertEqual(manifest["version"], 1)
        self.assertGreaterEqual(manifest["total"], MIN_EXPECTED_TOTAL)
        self.assertEqual(manifest["total"], total)

        expected_sha = hashlib.sha256(
            "\n".join(str(r[0]) for r in index["records"]).encode("utf-8")
        ).hexdigest()
        self.assertEqual(manifest["ids_sha256"], expected_sha)

        shard_size = int(manifest["shard_size"])
        self.assertEqual(len(manifest["shards"]), math.ceil(total / shard_size))
        self.assertEqual(sum(int(s["count"]) for s in manifest["shards"]), total)
        self.assertTrue((sim_dir / manifest["embeddings"]["file"]).is_file())
        self.assertTrue((sim_dir / manifest["pca_model"]["file"]).is_file())
        for shard_entry in manifest["shards"]:
            self.assertTrue((sim_dir / shard_entry["file"]).is_file(), f"Missing similarity shard: {shard_entry['file']}")


if __name__ == "__main__":
    unittest.main()
