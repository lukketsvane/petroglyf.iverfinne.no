import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from research import source_observations, sulawesi


class SulawesiTest(unittest.TestCase):
    def test_inventory_import_groups_samples_by_motif(self):
        with tempfile.TemporaryDirectory() as directory:
            files = dict(source_observations.inputs(Path(directory)))[sulawesi.SOURCE]
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, {sulawesi.SOURCE: files})
            self.assertEqual(source_observations.summary(db)[sulawesi.SOURCE], {
                "record_kind": "individual_motif", "unique_records": 11, "conflicted_rows": 0,
            })
            rows = dict(db.execute("SELECT record_id, attributes FROM source_observations"))
            self.assertNotIn("MBK2", rows)
            self.assertEqual(json.loads(rows["MBK1"])["alternate_sample_id"], "MBK2")
            self.assertEqual(json.loads(rows["LMET2"])["minimum_age_ka"], 67.8)
            older_stencil = json.loads(rows["LMET1"])
            self.assertNotIn("minimum_age_ka", older_stencil)
            self.assertNotIn("maximum_age_ka", older_stencil)
            self.assertEqual(older_stencil["pigment_layers"], {
                "older": {"minimum_age_ka": 60.9},
                "second": {"minimum_age_ka": 21.5, "maximum_age_ka": 32.8},
            })
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_unreviewed_inventory_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "reviewed Sulawesi"):
            list(sulawesi.observations({sulawesi.SNAPSHOT: sulawesi.inventory() + b"\n"}))
