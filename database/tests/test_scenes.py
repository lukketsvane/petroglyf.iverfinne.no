import json
import math
from pathlib import Path
import sqlite3
import tempfile
import unittest

from research.scenes import build_scenes, frame_dimensions, normalized_transform, validate_scenes
from research.workbench import check_public

ROOT = Path(__file__).resolve().parents[1]


class SceneTests(unittest.TestCase):
    def test_dimensions_do_not_invent_missing_extent(self):
        self.assertEqual(frame_dimensions((120,80), {(150,100)}), (150,100,"reported_dimensions"))
        self.assertEqual(frame_dimensions((120,80), {(100,100)}), (120,80,"reported_extent_conflict"))
        self.assertEqual(frame_dimensions((120,80), set()), (120,80,"observed_extent_only"))
        self.assertEqual(frame_dimensions((120,80), {(150,100),(160,100)}), (120,80,"conflicting_dimensions"))

    def test_inverse_normalization_preserves_original_geometry(self):
        native = "M10 20L30 20L30 30Z"
        thumb = "M4 27L96 27L96 73Z"
        scale,x,y = normalized_transform(native,thumb)
        self.assertAlmostEqual(scale*4+x,10)
        self.assertAlmostEqual(scale*27+y,20)
        self.assertAlmostEqual(scale*96+x,30)
        self.assertAlmostEqual(scale*73+y,30)
        self.assertIsNone(normalized_transform(native,"M4 27L96 28L96 73Z"))
        self.assertIsNone(normalized_transform(native,"M4 27L96 27Z"))

    def test_source_composition_and_nested_scene_elements(self):
        with tempfile.TemporaryDirectory() as tmp, sqlite3.connect(":memory:") as db:
            archive=Path(tmp)
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE sources(source_id TEXT PRIMARY KEY,sha256 TEXT);
                CREATE TABLE figures(figure_id TEXT PRIMARY KEY,source_id TEXT,sha256 TEXT,crop_x INTEGER,crop_y INTEGER,crop_w INTEGER,crop_h INTEGER,scale_calibrated INTEGER,motif_class TEXT,svg_figures_d TEXT,svg_path TEXT,dual_trace_qa_status TEXT);
                CREATE TABLE figure_audit(figure_id TEXT PRIMARY KEY,view_box TEXT,svg_sha256 TEXT);
                CREATE TABLE atlas_decisions(figure_id TEXT PRIMARY KEY,decision TEXT);
                INSERT INTO sources VALUES ('source_a','hash_a'),('source_b','hash_b');
                INSERT INTO figures VALUES ('boat','source_a','hash_a',10,20,100,50,0,'boat','M0 0L10 0L10 10Z','boat.svg','not_dual_traced');
                INSERT INTO figures VALUES ('other','source_b','hash_b',0,0,40,40,0,'animal','M0 0L10 0L10 10Z','other.svg','not_dual_traced');
                INSERT INTO figure_audit VALUES ('boat','0 0 100 50','svg_a'),('other','0 0 40 40','svg_b');
            """)
            annotations={
                "schema_version":1,
                "scenes":[{"scene_id":"scene_boat","frame_id":"frame:hash_a","parent_scene_id":"composition:hash_a","kind":"observed_scene","review_status":"candidate","description":"Boat and crew example","evidence":"Fixture: explicit observation, not inferred from proximity"}],
                "elements":[{"element_id":"crew","frame_id":"frame:hash_a","figure_id":None,"kind":"manual_trace","motif_class":"human","review_status":"candidate","path_d":"M20 25L24 25L24 32Z","fill_rule":"evenodd","a":1,"b":0,"c":0,"d":1,"e":0,"f":0,"evidence":"Fixture: independently delineated component"}],
                "scene_members":[{"scene_id":"scene_boat","element_id":"boat","evidence":"Fixture observation"},{"scene_id":"scene_boat","element_id":"crew","evidence":"Fixture observation"}],
                "element_relations":[{"parent_element_id":"boat","child_element_id":"crew","relation":"part_of","review_status":"candidate","evidence":"Fixture observation"}],
                "scene_relations":[],
            }
            p=archive/"annotations.json";p.write_text(json.dumps(annotations),encoding="utf8")
            summary=build_scenes(db,archive,p)
            self.assertEqual(summary["source_frames"],2)
            self.assertEqual(summary["scenes"],3)
            self.assertEqual(summary["elements"],3)
            self.assertEqual(summary["reviewed_archaeological_scenes"],0)
            self.assertEqual(db.execute("SELECT e,f FROM elements WHERE element_id='boat'").fetchone(),(10.0,20.0))
            self.assertEqual(db.execute("SELECT count(*) FROM scene_members WHERE element_id='crew'").fetchone()[0],2)
            db.execute("INSERT INTO scene_members VALUES ('scene_boat','other','invalid cross-frame assertion')")
            with self.assertRaisesRegex(ValueError,"Cross-frame"):
                validate_scenes(db)
            db.execute("DELETE FROM scene_members WHERE scene_id='scene_boat' AND element_id='other'")
            db.execute("INSERT INTO element_relations VALUES ('crew','boat','part_of','candidate','invalid cycle')")
            with self.assertRaisesRegex(ValueError,"Cycle"):
                validate_scenes(db)

    def test_web_scene_index_preserves_all_eligible_figures(self):
        p=ROOT.parent/"website/atlas"
        load=lambda name:json.loads((p/name).read_text(encoding="utf8"))
        f=load("figures.json")
        excluded=load("excluded-figures.json")
        junk=f["motif_classes"].index("non_motif_artifact")
        expected={i for i,r in enumerate(f["rows"]) if r[7]!=junk and r[17] not in excluded}
        index=load("scenes.json")
        self.assertEqual(index["coverage"],"partial_source_compositions")
        self.assertEqual(index["unmatched_figures"],0)
        members=[m for s in index["scenes"] for m in s["members"]]
        self.assertEqual(len(members),len(expected))
        self.assertEqual({m[0] for m in members},expected)
        self.assertTrue(all(m[1]>0 and all(math.isfinite(v) for v in m[1:]) for m in members))
        self.assertTrue(all(s["width"]>0 and s["height"]>0 for s in index["scenes"]))

    def test_native_scene_payloads(self):
        result=check_public(ROOT.parent/"website/atlas")
        index=json.loads((ROOT.parent/"website/atlas/scenes.json").read_text(encoding="utf8"))
        self.assertEqual(result["native_payloads"],len(index["scenes"]))
        self.assertEqual(result["native_elements"],sum(len(s["members"]) for s in index["scenes"]))
