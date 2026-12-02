import json
import sqlite3
import unittest

from research import source_observations


class SourceObservationsTest(unittest.TestCase):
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
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            source_observations.apply(db, {"hirada": files})
            self.assertEqual(source_observations.summary(db)["hirada"], {
                "record_kind": "individual_motif", "unique_records": 1, "conflicted_rows": 4,
            })
            attributes, count = db.execute(
                "SELECT attributes,reported_count FROM source_observations WHERE identity_status='unique'"
            ).fetchone()
            self.assertIsNone(count)
            self.assertIsNone(json.loads(attributes)["height"])
            self.assertNotIn("comments_motif", json.loads(attributes))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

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


if __name__ == "__main__":
    unittest.main()
