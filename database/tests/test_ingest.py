from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from research import ingest
from research.figma_review import export_frame, frame_record, submit, svg_bytes
from research.workbench import queue_rows
from research.scenes import allowed_elements, build_scenes, validate_scenes


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Fixture:
    """A tiny catalogue, one stored Figma submission and its evidence record."""

    BOXES = {"source_a": (110, 70), "source_b": (40, 40)}

    def __init__(self, root):
        self.root = Path(root)
        self.archive = self.root / "archive"
        self.registry = self.root / "research/ingestions"
        self.submissions = self.root / "data/figma-review/submissions"
        (self.archive / "raw").mkdir(parents=True)
        (self.archive / "sources/fixture").mkdir(parents=True)
        self.sha = {}
        for name in self.BOXES:
            data = ("original bytes of " + name).encode()
            (self.archive / "raw" / (name + ".jpg")).write_bytes(data)
            self.sha[name] = sha(data)
        (self.archive / "sources/fixture/manifest.jsonl").write_text("".join(
            json.dumps({"sha256": self.sha[n], "width_px": w, "height_px": h}) + "\n" for n, (w, h) in self.BOXES.items()), encoding="utf8")
        self.frame = "frame:" + self.sha["source_a"]
        db = self.catalogue()
        self.archive_svg = {n: sha(svg_bytes([0, 0, *self.BOXES[n]], frame_record(db, "frame:" + self.sha[n])[1])) for n in self.BOXES}
        self.paths = {"new-a-boat": "M10 20H60V40H10Z", "new-a-crew": "M20 25L24 25L24 32Z", "new-a-fragment": "M70 50L72 50L72 52Z"}
        self.submission = self.submit(self.paths)
        self.evidence = self.write_evidence(self.submission, ["new-a-boat", "new-a-crew"], ["new-a-fragment"])

    def element(self, path_id, source="source_a"):
        return f"fg_{self.sha[source][:12]}_{path_id}"

    def catalogue(self, annotations=None, hook=None, blank_source=None):
        db = sqlite3.connect(":memory:")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE sources(source_id TEXT PRIMARY KEY,sha256 TEXT,raw_path TEXT,source_url TEXT,rights_holder TEXT,licence TEXT,
                source_archive TEXT,site TEXT,region TEXT,country TEXT,licence_url TEXT,commercial_ok INTEGER,quarantined INTEGER DEFAULT 0);
            CREATE TABLE source_audit(source_id TEXT PRIMARY KEY REFERENCES sources(source_id),raw_status TEXT);
            CREATE TABLE figures(figure_id TEXT PRIMARY KEY,source_id TEXT,sha256 TEXT,crop_x INTEGER,crop_y INTEGER,crop_w INTEGER,crop_h INTEGER,
                scale_calibrated INTEGER,motif_class TEXT,svg_figures_d TEXT,svg_path TEXT,dual_trace_qa_status TEXT,site_panel_id TEXT,lat REAL,lon REAL,
                geo_level TEXT,geo_precision_m REAL,coordinates_provenance TEXT,date_from_year INTEGER,date_to_year INTEGER,dating_method TEXT,
                dating_precision_years INTEGER,dating_citation TEXT);
            CREATE TABLE figure_audit(figure_id TEXT PRIMARY KEY,view_box TEXT,svg_sha256 TEXT,site_uid TEXT,site_link_status TEXT,coordinate_status TEXT);
            CREATE TABLE atlas_decisions(figure_id TEXT PRIMARY KEY,decision TEXT);
            CREATE VIEW figure_catalog AS SELECT figure_id,view_box,svg_sha256 FROM figure_audit;
        """)
        for name in self.BOXES:
            db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)", (name, self.sha[name], f"raw/{name}.jpg", "https://example.org/" + name,
                       "Fixture archive", "CC BY 4.0", "fixture", "Site of " + name, "Region", "NO", "https://creativecommons.org/licenses/by/4.0/", 1))
            db.execute("INSERT INTO source_audit VALUES (?,'matched')", (name,))
        place = ("panel-1", 60.5, 10.5, "site_centroid", 100.0, "gazetteer")
        db.executemany("INSERT INTO figures VALUES (?,?,?,?,?,?,?,0,?,'M0 0L10 0L10 10Z',?,'not_dual_traced',?,?,?,?,?,?,?,?,?,?,?)", [
            ("hr_boat", "source_a", self.sha["source_a"], 10, 20, 100, 50, "boat", "boat.svg", *place, -1700, -500, "period", 600, "Fixture 1990"),
            ("hr_scale", "source_a", self.sha["source_a"], 0, 0, 20, 10, "non_motif_artifact", "scale.svg", *place, None, None, None, None, None),
            ("hr_other", "source_b", self.sha["source_b"], 0, 0, 40, 40, "animal", "other.svg", None, None, None, "unverified", None, None, -5000, -4000, "period", 500, None),
        ])
        db.executemany("INSERT INTO figure_audit VALUES (?,?,?,?,?,?)", [
            ("hr_boat", "0 0 100 50", "a", "site-1", "exact", "reported"), ("hr_scale", "0 0 20 10", "b", "site-1", "exact", "reported"),
            ("hr_other", "0 0 40 40", "c", None, "unlinked", "missing")])
        db.execute("INSERT INTO atlas_decisions VALUES ('hr_scale','exclude')")
        if blank_source:
            db.execute("DELETE FROM figures WHERE source_id=?", (blank_source,))
        file = self.root / "annotations.json"
        file.write_text(json.dumps(annotations or {"schema_version": 1}), encoding="utf8")
        build_scenes(db, self.archive, file, hook and (lambda: hook(db)))
        return db

    def submit(self, paths, source="source_a", omitted=None, attributes="", url="https://www.figma.com/design/fixture?node-id=1-2"):
        box = self.BOXES[source]
        body = "".join(f'<path id="{i}" d="{d}" fill="#171717" fill-rule="evenodd" clip-rule="evenodd"{attributes}/>' for i, d in paths.items())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{box[0]}" height="{box[1]}" viewBox="0 0 {box[0]} {box[1]}" fill="none">'
               f'<g id="CANDIDATE | {source}">{body}</g></svg>').encode()
        archived = ["hr_boat"] if source == "source_a" else ["hr_other"]
        revision = {"schema_version": 1, "status": "candidate_pending_review", "frame_id": "frame:" + self.sha[source], "source_id": source,
                    "source_sha256": self.sha[source], "source_url": "https://example.org/" + source, "view_box": [0, 0, *box],
                    "archive_svg_sha256": self.archive_svg[source], "candidate_svg_sha256": sha(svg), "reviewer": "Fixture reviewer",
                    "reason": "Selected dark components of the fixture plate", "figma_url": url, "paths": sorted(paths),
                    "added": sorted(p for p in paths if p.startswith("new-")), "omitted": sorted(archived if omitted is None else omitted)}
        name = sha(json.dumps(revision, sort_keys=True).encode())[:24]
        folder = self.submissions / self.sha[source] / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "candidate.svg").write_bytes(svg)
        (folder / "revision.json").write_text(json.dumps(revision), encoding="utf8")
        return name

    def write_evidence(self, submission, eligible, excluded, source="source_a", name="fixture.json", **changes):
        folder = self.submissions / self.sha[source] / submission
        entry = {"source_id": source, "source_sha256": self.sha[source], "submission_id": submission, "figma_candidate": "1:2",
                 "figma_export_sha256": sha((folder / "candidate.svg").read_bytes()), "eligible_ids": eligible,
                 "excluded_from_count": excluded, "roundtrip_differing_pixels": 0, "review_status": "candidate_not_approved",
                 "eligibility_reason": "Fixture groups", "source_mask_iou": 1, "minimum_element_iou": 0.99, **changes}
        file = self.root / "docs/milestone-candidates" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"schema_version": 1, "unit": "fixture candidate group", "records": [entry]}), encoding="utf8")
        return file

    def record_file(self, source="source_a"):
        return self.registry / (self.sha[source] + ".json")


class IngestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.f = Fixture(tmp.name)

    def add(self, db, evidence=None, **options):
        return ingest.add(db, evidence or self.f.evidence, self.f.root, self.f.registry, self.f.submissions, self.f.archive, **options)

    def apply(self, db):
        return ingest.apply(db, self.f.registry, self.f.submissions)

    def ingested(self):
        db = self.f.catalogue()
        self.add(db)
        self.apply(db)
        return db

    def test_targeted_review_queue_matches_full_queue(self):
        db = self.f.catalogue()
        full = queue_rows(db)
        self.assertEqual(len(full), 2)
        self.assertEqual(queue_rows(db, ["source_a"]), [r for r in full if r["source_id"] == "source_a"])
        self.assertEqual(queue_rows(db, ["source_b", "source_a", "source_b"]), full)
        self.assertEqual(queue_rows(db, ["missing"]), [])
        self.assertEqual(queue_rows(db, []), [])
        db.close()

    def test_source_to_figma_to_catalogue_is_reproducible(self):
        f = self.f
        db = f.catalogue()
        self.assertEqual(self.add(db), [{"source_id": "source_a", "status": "added", "eligible": 2, "withheld": 1}])
        first = f.record_file().read_bytes()
        self.assertEqual(self.add(db), [{"source_id": "source_a", "status": "unchanged", "eligible": 2, "withheld": 1}])
        self.assertEqual(f.record_file().read_bytes(), first)
        self.assertEqual([p.name for p in f.registry.iterdir()], [f.record_file().name])
        self.assertNotIn(b"M10 20", first)

        self.assertEqual(self.apply(db), {"ingested_frames": 1, "eligible_candidate_groups": 2, "withheld_observations": 1, "archived_regions_beside_candidates": 2})
        stored = sha((f.submissions / f.sha["source_a"] / f.submission / "candidate.svg").read_bytes())
        identity = db.execute("""SELECT DISTINCT s.source_id,s.sha256,g.submission_id,g.candidate_svg_sha256,g.figma_candidate,g.reviewer,g.method,g.count_unit
            FROM ingested_elements i JOIN ingestions g USING(frame_id) JOIN source_frames sf USING(frame_id) JOIN sources s USING(source_id)""").fetchall()
        self.assertEqual(identity, [("source_a", f.sha["source_a"], f.submission, stored, "1:2", "Fixture reviewer", "Selected dark components of the fixture plate", "fixture candidate group")])
        rows = db.execute("""SELECT e.element_id,i.path_id,i.count_status,e.frame_id,e.figure_id,e.kind,e.review_status,e.motif_class,e.path_d,e.fill_rule,e.a,e.b,e.c,e.d,e.e,e.f
            FROM elements e JOIN ingested_elements i USING(element_id) ORDER BY i.path_id""").fetchall()
        self.assertEqual(rows, [(f.element(name), name, status, f.frame, None, "figma_trace", "candidate", "unclassified_motif", f.paths[name], "evenodd", 1, 0, 0, 1, 0, 0)
                                for name, status in (("new-a-boat", "eligible"), ("new-a-crew", "eligible"), ("new-a-fragment", "withheld"))])
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        validate_scenes(db)
        ingest.validate(db)
        self.assertEqual(db.execute("SELECT s.scene_id,s.kind,count(*) FROM scene_members m JOIN scenes s USING(scene_id) WHERE s.frame_id=? GROUP BY 1,2 ORDER BY 2", (f.frame,)).fetchall(),
                         [("candidate:" + f.sha["source_a"], "candidate_composition", 3), ("composition:" + f.sha["source_a"], "source_composition", 2)])
        self.assertEqual(db.execute("SELECT kind,count(*) FROM elements GROUP BY kind ORDER BY kind").fetchall(), [("archive_trace", 3), ("figma_trace", 3)])
        self.assertEqual(ingest.check(db, f.root, f.registry, f.submissions)["eligible_candidate_groups"], 2)

        tables = ("elements", "scenes", "scene_members", "ingestions", "ingested_elements")
        dump = lambda d: {t: d.execute(f"SELECT * FROM {t} ORDER BY 1,2").fetchall() for t in tables}
        rebuilt = f.catalogue()
        self.apply(rebuilt)
        self.assertEqual(dump(rebuilt), dump(db))
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO ingested_elements VALUES (?,?,'new-a-boat',?,'eligible')", ("fg_other", f.frame, "0" * 64))
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO ingestions SELECT * FROM ingestions")

    def test_atlas_exclusions_withhold_ingested_candidates(self):
        f = self.f
        with closing(f.catalogue()) as db:
            self.add(db)
            decisions = {f.element(name): ("exclude", "visible_printed_mark") for name in ("new-a-boat", "new-a-crew")}
            ingest.apply(db, f.registry, f.submissions, decisions)
            self.assertEqual(dict(db.execute("SELECT path_id,count_status FROM ingested_elements")),
                             dict.fromkeys(f.paths, "withheld"))
            self.assertEqual(dict(db.execute("SELECT element_id,reason FROM candidate_atlas_decisions")),
                             dict.fromkeys(decisions, "visible_printed_mark"))
            self.assertEqual(ingest.check(db, f.root, f.registry, f.submissions)["eligible_candidate_groups"], 0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            db.execute("UPDATE ingested_elements SET count_status='eligible' WHERE path_id='new-a-boat'")
            with self.assertRaisesRegex(ValueError, "Excluded candidate is eligible"):
                ingest.validate(db)
        with closing(f.catalogue()) as db, self.assertRaisesRegex(ValueError, "unknown figures or candidates"):
            ingest.apply(db, f.registry, f.submissions, {"fg_missing": ("exclude", "visible_printed_mark")})

    def test_source_only_frame_can_submit_and_replay_without_archived_geometry(self):
        f = self.f
        source = "source_b"
        record = {"source_id": source, "sha256": f.sha[source], "width_px": 40, "height_px": 40}
        annotations = {"schema_version": 1, "source_only_frames": [record]}
        db = f.catalogue(annotations, blank_source=source)
        frame = "frame:" + f.sha[source]
        self.assertEqual(queue_rows(db, [source])[0]["archived_regions"], 0)
        manifest = export_frame(db, f.root / "pack", frame)
        self.assertEqual(manifest["elements"], [])
        self.assertFalse(db.execute("SELECT 1 FROM scenes WHERE frame_id=?", (frame,)).fetchone())
        svg = f.root / "new.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><path id="new-b" d="M1 1H3V3Z" fill="#171717" fill-rule="evenodd"/></svg>', encoding="utf8")
        with patch("research.figma_review.ARCHIVE", f.archive):
            folder = submit(db, f.root / "pack", svg, "Reviewer", "Native tracing", "https://www.figma.com/design/fixture?node-id=1-2", f.submissions)
        evidence = f.write_evidence(folder.name, ["new-b"], [], source=source, name="blank.json")
        self.assertEqual(self.add(db, evidence)[0]["eligible"], 1)
        rebuilt = f.catalogue(annotations, self.apply, blank_source=source)
        self.assertEqual(ingest.summary(rebuilt)["archived_regions_beside_candidates"], 0)
        self.assertEqual(ingest.check(rebuilt, f.root, f.registry, f.submissions)["eligible_candidate_groups"], 1)
        self.assertEqual(rebuilt.execute("SELECT kind FROM scenes WHERE frame_id=?", (frame,)).fetchall(), [("candidate_composition",)])
        record["width_px"] = 41
        with self.assertRaisesRegex(ValueError, "unique native dimensions"):
            f.catalogue(annotations, blank_source=source)
        record["width_px"] = 40
        record["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "verified original"):
            f.catalogue(annotations, blank_source=source)

    def test_frame_with_catalogued_figures_still_rejects_missing_geometry(self):
        db = self.f.catalogue()
        db.execute("UPDATE figures SET svg_figures_d=NULL WHERE source_id='source_b'")
        with self.assertRaisesRegex(ValueError, "no vector geometry"):
            frame_record(db, "frame:" + self.f.sha["source_b"])

    def test_existing_outputs_do_not_contain_candidates(self):
        db = self.ingested()
        db.executescript("ALTER TABLE source_frames RENAME TO frames_table; CREATE VIEW source_frames AS SELECT * FROM frames_table;")
        _, elements = frame_record(db, self.f.frame)
        self.assertEqual([e["id"] for e in elements], ["hr_boat", "hr_scale"])
        self.assertEqual([r[0] for r in allowed_elements(db)], ["hr_boat", "hr_other"])

    def test_annotations_can_refer_to_ingested_elements(self):
        f = self.f
        self.add(f.catalogue())
        boat, crew = f.element("new-a-boat"), f.element("new-a-crew")
        annotations = {"schema_version": 1, "element_relations": [{"parent_element_id": boat, "child_element_id": crew, "relation": "part_of",
                                                                     "review_status": "candidate", "evidence": "Fixture: explicit observation"}]}
        db = f.catalogue(annotations, lambda d: ingest.apply(d, f.registry, f.submissions))
        self.assertEqual(db.execute("SELECT parent_element_id,child_element_id FROM element_relations").fetchall(), [(boat, crew)])
        forged = {"schema_version": 1, "elements": [{"element_id": "x", "frame_id": f.frame, "figure_id": None, "kind": "figma_trace", "motif_class": "boat",
                                                      "review_status": "candidate", "path_d": "M0 0H1V1Z", "fill_rule": "evenodd", "a": 1, "b": 0, "c": 0, "d": 1, "e": 0, "f": 0, "evidence": "x"}]}
        with self.assertRaisesRegex(ValueError, "Manual element"):
            f.catalogue(forged)

    def test_element_catalog_labels_inherited_context(self):
        db = self.ingested()
        db.executescript(ingest.VIEWS)
        columns = "representation,count_status,frame_has_candidate,site_context_basis,site_context_site_uid,site_context_lat,site_context_geo_level,site_context_date_from_year,source_licence,contribution_reviewer,contribution_licence"
        row = lambda name: db.execute(f"SELECT {columns} FROM element_catalog WHERE element_id=?", (name,)).fetchone()
        self.assertEqual(row(self.f.element("new-a-boat")), ("figma_candidate", "eligible", 1, "sibling_archived_figures", "site-1", 60.5, "site_centroid", None, "CC BY 4.0", "Fixture reviewer", None))
        self.assertEqual(row(self.f.element("new-a-fragment"))[:2], ("figma_candidate", "withheld"))
        self.assertEqual(row("hr_boat"), ("archive", None, 1, "archived_figure_record", "site-1", 60.5, "site_centroid", -1700, "CC BY 4.0", None, None))
        self.assertEqual(row("hr_other"), ("archive", None, 0, "archived_figure_record", None, None, "unverified", -5000, "CC BY 4.0", None, None))
        self.assertEqual(db.execute("SELECT element_id FROM archive_beside_candidate ORDER BY 1").fetchall(), [("hr_boat",), ("hr_scale",)])
        self.assertEqual(db.execute("SELECT count(*) FROM element_catalog").fetchone()[0], db.execute("SELECT count(*) FROM elements").fetchone()[0])

    def test_stored_geometry_cannot_change_unnoticed(self):
        f = self.f
        self.add(f.catalogue())
        svg = f.submissions / f.sha["source_a"] / f.submission / "candidate.svg"
        original = svg.read_bytes()
        svg.write_bytes(original.replace(b"M10 20H60", b"M10 20H61"))
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            self.apply(f.catalogue())
        svg.write_bytes(original)
        revision = svg.with_name("revision.json")
        kept = revision.read_bytes()
        revision.write_text(json.dumps({**json.loads(kept), "reviewer": "Someone else"}), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Submission record was altered"):
            self.apply(f.catalogue())
        revision.write_bytes(kept)
        record = json.loads(f.record_file().read_text(encoding="utf8"))
        record["paths"][0]["path_sha256"] = "0" * 64
        f.record_file().write_bytes(ingest.canonical(record))
        with self.assertRaisesRegex(ValueError, "Path geometry changed"):
            self.apply(f.catalogue())

    def test_source_identity_and_archive_state_are_exact(self):
        f = self.f
        self.add(f.catalogue())
        db = f.catalogue()
        db.execute("UPDATE sources SET sha256=? WHERE source_id='source_a'", ("f" * 64,))
        with self.assertRaisesRegex(ValueError, "Source identity mismatch"):
            self.apply(db)
        db = f.catalogue()
        db.execute("INSERT INTO atlas_decisions VALUES ('hr_boat','exclude')")
        self.assertEqual(self.apply(db)["eligible_candidate_groups"], 2)
        f.record_file().unlink()
        db = f.catalogue()
        db.execute("UPDATE figures SET svg_figures_d='M0 0L9 0L9 9Z' WHERE figure_id='hr_boat'")
        with self.assertRaisesRegex(ValueError, "Archival reference changed"):
            self.add(db)
        (f.archive / "raw/source_a.jpg").write_bytes(b"replaced original")
        with self.assertRaisesRegex(ValueError, "Original source bytes"):
            self.add(f.catalogue())

    def test_evidence_gates_fail_closed(self):
        f = self.f
        good = dict(eligible=["new-a-boat", "new-a-crew"], excluded=["new-a-fragment"])
        cases = [
            ("round trip", dict(good, roundtrip_differing_pixels=3)),
            ("review status", dict(good, review_status="approved")),
            ("disagree", dict(good, figma_export_sha256="0" * 64)),
            ("eligible or explicitly excluded", dict(eligible=["new-a-boat"], excluded=["new-a-fragment"])),
            ("eligible or explicitly excluded", dict(eligible=["new-a-boat", "new-a-crew", "new-a-ghost"], excluded=["new-a-fragment"])),
            ("Ambiguous eligibility", dict(eligible=["new-a-boat", "new-a-crew"], excluded=["new-a-crew", "new-a-fragment"])),
            ("no validated submission", dict(good, submission_id=None)),
            ("integration blocker", dict(good, integration_blocker="Reuse rights unverified")),
            ("different Figma candidates", dict(good, figma_candidate="9:9")),
            ("conflicts with the catalogue", dict(good, source_sha256="e" * 64)),
        ]
        for message, case in cases:
            with self.subTest(message=message, case=case):
                changes = {k: v for k, v in case.items() if k not in ("eligible", "excluded")}
                evidence = f.write_evidence(f.submission, case["eligible"], case["excluded"], **changes)
                with self.assertRaisesRegex(ValueError, message):
                    self.add(f.catalogue(), evidence)
                self.assertFalse(f.registry.exists())
        f.write_evidence(f.submission, **{"eligible": good["eligible"], "excluded": good["excluded"]})
        f.write_evidence(f.submission, good["eligible"], good["excluded"], name="duplicate.json")
        with self.assertRaisesRegex(ValueError, "More than one evidence record"):
            self.add(f.catalogue())
        (f.root / "docs/milestone-candidates/duplicate.json").unlink()
        claims = f.root / "claims.sqlite3"
        with sqlite3.connect(claims) as registry:
            registry.execute("CREATE TABLE claims (resource TEXT PRIMARY KEY, source_id TEXT, owner TEXT, run_id TEXT, token TEXT, acquired_at TEXT)")
            registry.execute("INSERT INTO claims VALUES (?,?,?,?,?,?)", ("source:" + f.sha["source_a"], "source_a", "manual-primary", "run-1", "t", "now"))
        registry.close()
        with self.assertRaisesRegex(ValueError, "claimed by manual-primary run-1"):
            self.add(f.catalogue(), claims=claims)
        self.assertEqual(self.add(f.catalogue(), f.write_evidence(f.submission, [], sorted(f.paths))), [{"source_id": "source_a", "status": "skipped_no_eligible_group"}])
        self.assertFalse(f.registry.exists())

    def test_unsupported_geometry_is_refused(self):
        f = self.f
        cases = [
            ("leaves the native source frame", {"new-a-wide": "M10 20H111V40H10Z"}, ""),
            ("Unclosed subpath", {"new-a-open": "M10 20H60V40H10"}, ""),
            ("only absolute M, L, H, V and Z", {"new-a-curve": "M10 20C20 20 30 30 40 40Z"}, ""),
            ("encloses no area", {"new-a-line": "M10 20L20 30L10 20Z"}, ""),
            ("Transformed geometry", {"new-a-moved": "M10 20H60V40H10Z"}, ' transform="matrix(1 0 0 1 5 5)"'),
        ]
        for message, paths, attributes in cases:
            with self.subTest(message=message):
                submission = f.submit(paths, attributes=attributes)
                with self.assertRaisesRegex(ValueError, message):
                    self.add(f.catalogue(), f.write_evidence(submission, sorted(paths), []))
        withheld = f.submit({"new-a-boat": "M10 20H60V40H10Z", "new-a-line": "M10 20L20 30L10 20Z"})
        with self.assertRaisesRegex(ValueError, "encloses no area"):
            self.add(f.catalogue(), f.write_evidence(withheld, ["new-a-boat"], ["new-a-line"]))
        archived = f.submit({"hr_boat": "M10 20H60V40H10Z"}, omitted=())
        with self.assertRaisesRegex(ValueError, "Only new-\\* paths"):
            self.add(f.catalogue(), f.write_evidence(archived, ["hr_boat"], []))
        svg = lambda body, head="": (head + '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9" viewBox="0 0 9 9" fill="none">' + body + "</svg>").encode()
        path = '<path id="new-x" d="M1 1H5V5Z" fill="#171717" fill-rule="evenodd" clip-rule="evenodd"/>'
        self.assertEqual(ingest.candidate_paths(svg('<g id="CANDIDATE | a b">' + path + "</g>"))[1], {"new-x": {"d": "M1 1H5V5Z", "fill_rule": "evenodd"}})
        for message, document in (
                ("DTD and entities", b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg"/>'),
                ("DTD and entities", svg(path, '<?xml version="1.0"?>')),
                ("DTD and entities", svg(path.replace("new-x", "new-\u00e5"))),
                ("Not a native Figma export", svg(path.replace("/>", ' opacity="0.5"/>'))),
                ("Not a native Figma export", svg('<g id="a" clip-path="url(#c)">' + path + "</g>")),
                ("Not a native Figma export", svg('<rect width="9" height="9" fill="white"/>' + path)),
                ("Not a native Figma export", svg("<svg>" + path + "</svg>")),
                ("own solid fill", svg(path.replace("#171717", "none"))),
                ("own solid fill", svg(path.replace(' fill="#171717"', ""))),
                ("duplicate path id", svg(path + path))):
            with self.subTest(message=message, document=document[:60]):
                with self.assertRaisesRegex(ValueError, message):
                    ingest.candidate_paths(document)

    def test_same_figma_names_in_two_sources_stay_distinct(self):
        f = self.f
        db = f.catalogue()
        self.add(db)
        other = f.submit({"new-a-boat": "M1 1H9V9H1Z"}, source="source_b")
        self.assertEqual(self.add(db, f.write_evidence(other, ["new-a-boat"], [], source="source_b", name="other.json")),
                         [{"source_id": "source_b", "status": "added", "eligible": 1, "withheld": 0}])
        self.apply(db)
        self.assertEqual(db.execute("SELECT element_id FROM ingested_elements WHERE path_id='new-a-boat' ORDER BY 1").fetchall(),
                         sorted([(f.element("new-a-boat"),), (f.element("new-a-boat", "source_b"),)]))
        clash = f.submit({"new-a-boat": "M10 20H60V40H10Z", "new-A-Boat": "M20 25L24 25L24 32Z"})
        with self.assertRaisesRegex(ValueError, "sorted and unique"):
            self.add(f.catalogue(), f.write_evidence(clash, ["new-a-boat", "new-A-Boat"], []), supersede=True)

    def test_superseding_a_submission_is_explicit(self):
        f = self.f
        db = f.catalogue()
        self.add(db)
        before = f.record_file().read_bytes()
        revised = f.submit({"new-a-boat": "M10 20H62V40H10Z", "new-a-mast": "M30 5L32 5L32 20L30 20Z"})
        evidence = f.write_evidence(revised, ["new-a-boat", "new-a-mast"], [])
        with self.assertRaisesRegex(ValueError, "--supersede"):
            self.add(db, evidence)
        self.assertEqual(f.record_file().read_bytes(), before)
        self.assertEqual(self.add(db, evidence, supersede=True), [{"source_id": "source_a", "status": "superseded", "eligible": 2, "withheld": 0}])
        rebuilt = f.catalogue()
        self.apply(rebuilt)
        self.assertEqual(rebuilt.execute("SELECT i.path_id,e.path_d FROM elements e JOIN ingested_elements i USING(element_id) ORDER BY 1").fetchall(),
                         [("new-a-boat", "M10 20H62V40H10Z"), ("new-a-mast", "M30 5L32 5L32 20L30 20Z")])
        after = f.record_file().read_bytes()
        f.record_file().write_bytes(before)
        stale = f.catalogue()
        self.apply(stale)
        f.record_file().write_bytes(after)
        with self.assertRaisesRegex(ValueError, "Catalogue is stale"):
            ingest.check(stale, f.root, f.registry, f.submissions)
        with self.assertRaisesRegex(ValueError, "Evidence changed after ingestion"):
            f.write_evidence(revised, ["new-a-boat"], ["new-a-mast"])
            ingest.check(rebuilt, f.root, f.registry, f.submissions)

    def test_registry_records_are_strict_and_line_ending_independent(self):
        f = self.f
        self.add(f.catalogue())
        before = ingest.fingerprint(f.registry)
        f.record_file().write_bytes(f.record_file().read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(ingest.fingerprint(f.registry), before)
        record = json.loads(f.record_file().read_text(encoding="utf8"))
        withheld = [{**p, "count_status": "withheld"} for p in record["paths"]]
        for message, change in (("Unexpected registry fields", {"note": "edited by hand"}), ("Only candidate status", {"review_status": "reviewed"}),
                                ("Invalid source identity", {"frame_id": "frame:" + "0" * 64}), ("without an eligible group", {"paths": withheld}),
                                ("Reviewer, method and count unit", {"method": " "}),
                                ("identical geometry", {"paths": [record["paths"][0], {**record["paths"][1], "path_sha256": record["paths"][0]["path_sha256"]}, record["paths"][2]]})):
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    ingest.check_record({**record, **change}, f.record_file().name)
        f.record_file().rename(f.registry / ("0" * 64 + ".json"))
        with self.assertRaisesRegex(ValueError, "file name"):
            ingest.load_registry(f.registry)
        self.assertEqual(ingest.fingerprint(f.root / "missing"), {})

    def test_json_inputs_are_hashed_by_content(self):
        from research.catalog import json_sha256
        a, b = self.f.root / "a.json", self.f.root / "b.json"
        a.write_bytes(b'{\n  "x": 1,\n  "y": [1, 2]\n}\n')
        b.write_bytes(b'{\r\n  "y": [1, 2],\r\n  "x": 1\r\n}\r\n')
        self.assertEqual(json_sha256(a), json_sha256(b))
        b.write_bytes(b'{"x": 1, "y": [2, 1]}')
        self.assertNotEqual(json_sha256(a), json_sha256(b))

    def test_cutover_waits_for_a_busy_catalogue(self):
        import os
        from unittest import mock
        from scripts import catalog_cutover
        new, live = self.f.root / "new.sqlite3", self.f.root / "live.sqlite3"
        new.write_bytes(b"new")
        live.write_bytes(b"old")
        real, calls = os.replace, []

        def busy(source, target):
            calls.append(source)
            if len(calls) < 3:
                raise PermissionError
            real(source, target)

        with mock.patch.object(catalog_cutover.os, "replace", busy):
            catalog_cutover.replace_with_retry(new, live, seconds=5, pause=0.01)
        self.assertEqual((live.read_bytes(), len(calls), new.exists()), (b"new", 3, False))
        with mock.patch.object(catalog_cutover.os, "replace", side_effect=PermissionError), self.assertRaises(SystemExit):
            catalog_cutover.replace_with_retry(live, new, seconds=0.05, pause=0.01)
        self.assertEqual(live.read_bytes(), b"new")

    def test_path_geometry(self):
        measured = ingest.path_geometry("M0 0H10V10H0Z M2 2 L4 2 4 4Z")
        self.assertEqual((measured["subpaths"], measured["vertices"], measured["area"], measured["bounds"]), (2, 7, 102.0, (0.0, 0.0, 10.0, 10.0)))
        self.assertEqual(ingest.path_geometry("M1.5.5L3 .5 3,2.5Z")["bounds"], (1.5, 0.5, 3.0, 2.5))
        for bad in ("", "M0 0L1 1", "m0 0l1 1z", "M0 0L1 1L2 2Z", "M0 0H10V10Z L5 5", "M 0 0 Z", "L0 0 1 1 2 0Z", "M0 0H10V10ZZ", "M0 0H10V10Z M", "M0 0 1 Z", "M0 0A5 5 0 0 1 9 9Z"):
            with self.subTest(path=bad):
                with self.assertRaises(ValueError):
                    ingest.path_geometry(bad)


class CommittedRegistryTests(unittest.TestCase):
    """Runs everywhere: the committed registry must be canonical and exactly what its evidence states."""

    def test_committed_records_are_canonical_and_supported_by_evidence(self):
        root = Path(__file__).resolve().parents[1]
        records = ingest.load_registry(root / "research/ingestions")
        for record in records:
            with self.subTest(source=record["source_id"]):
                data = (root / "research/ingestions" / (record["source_sha256"] + ".json")).read_bytes()
                self.assertEqual(data, ingest.canonical(record))
                self.assertNotIn(b"path_d", data)
                self.assertNotRegex(data.decode("utf8"), r"M\d")
                self.assertTrue(ingest.supported_by(record, ingest.read_json(root / record["evidence_record"])))
        ids = [ingest.element_id(r["source_sha256"], p["path_id"]).lower() for r in records for p in r["paths"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({r["source_sha256"][:12] for r in records}), len(records))


if __name__ == "__main__":
    unittest.main()
