import contextlib
import hashlib
import io
import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import export_figma_reconstructions as exporter


class PublicationGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.work = self.root / "data" / "handoff"
        self.out = self.root / "public"
        self.work.mkdir(parents=True)
        self.sha = "a" * 64
        with contextlib.closing(sqlite3.connect(self.root / "data/catalog.sqlite3")) as db:
            db.execute("create table sources (source_id,site,country,source_url,sha256,rights_holder,licence,licence_url)")
            db.execute("insert into sources values (?,?,?,?,?,?,?,?)", ("source", "Site", "NO", "https://example.org/source", self.sha, "Source", "Public domain", ""))
            db.commit()
        self.frame = {"id":"1:2","name":"CANDIDATE | source","w":10,"h":10,"count":1,"configured":True}
        self.native = self.work / "1-2.svg"
        self.native.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g id="CANDIDATE | source"><path id="one" d="M1 1H4V4Z" fill="black"/></g></svg>', encoding="utf8")
        self.proof = self.root / "proof.json"
        self.proof.write_text("{}", encoding="utf8")
        self.previous = {}
        self.board = {"source":"source","board":"1:1","site":"Site","text":[],"frames":[self.frame]}
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for name,value in (("ROOT",self.root),("committed_manifest",self.baseline)):
            self.stack.enter_context(patch.object(exporter,name,value))
        self.stack.enter_context(patch.object(exporter.coordination,"registry",return_value=self.root/"claims.sqlite3"))
        self.stack.enter_context(patch.object(exporter.coordination,"require_release"))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def baseline(self):
        return {"sources":[{"source_id":source,"source_sha256":source_sha,
                            "variants":[{"id":frame,"public":True,"svg_sha256":svg_sha}]}
                           for (source,frame),(source_sha,svg_sha) in self.previous.items()]}

    def export_inventory(self, boards, **fields):
        data={"results":boards, **fields}
        (self.work/"inventory.json").write_text(json.dumps(data),encoding="utf8")
        exporter.main(["--handoff",str(self.work),"--output",str(self.out)])
        return json.loads((self.out/"index.json").read_text(encoding="utf8"))

    def run_export(self, frames=None):
        board=self.board if frames is None else dict(self.board, frames=frames)
        return self.export_inventory([board])["sources"][0]["variants"]

    def approve(self):
        self.frame["publication_review"]={"source_sha256":self.sha,"native_sha256":hashlib.sha256(self.native.read_bytes()).hexdigest(),"evidence":"proof.json"}

    def test_configured_without_review_is_not_published(self):
        self.native.unlink()
        variant=self.run_export()[0]
        self.assertFalse(variant["public"])
        self.assertIn("review pending",variant["reason"])
        self.assertFalse((self.out/"1-2.svg").exists())

    def test_review_bound_to_source_and_native_export(self):
        self.approve()
        variant=self.run_export()[0]
        self.assertTrue(variant["public"])
        self.assertEqual(hashlib.sha256((self.out/"1-2.json").read_bytes()).hexdigest(),variant["geometry_sha256"])
        self.previous={("source","1-2"):(self.sha,variant["svg_sha256"])}
        self.frame.pop("publication_review")
        self.assertTrue(self.run_export()[0]["public"])
        before=(self.out/"index.json").read_bytes()
        self.assertTrue(before.endswith(b"\n"))
        self.assertNotIn(b"\r\n",before)
        self.native.write_text(self.native.read_text(encoding="utf8").replace("H4","H5"),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"fresh publication review"):
            self.run_export()
        self.assertEqual((self.out/"index.json").read_bytes(),before)
        self.assertEqual(hashlib.sha256((self.out/"1-2.svg").read_bytes()).hexdigest(),variant["svg_sha256"])
        with self.assertRaisesRegex(ValueError,"missing or withheld"):
            self.run_export([])
        self.assertEqual((self.out/"index.json").read_bytes(),before)

    def test_explicit_hold_overrides_matching_review(self):
        self.approve()
        self.frame["publication_hold"]="Unresolved ink"
        variant=self.run_export()[0]
        self.assertFalse(variant["public"])
        self.assertEqual(variant["reason"],"Unresolved ink")

    def test_reviewed_withdrawal_removes_old_downloads_and_blocks_republication(self):
        self.approve()
        variant=self.run_export()[0]
        self.previous={("source","1-2"):(self.sha,variant["svg_sha256"])}
        path=self.root/"docs/reconstruction-withdrawals.json"
        path.parent.mkdir()
        record={"source_id":"source","variant_id":"1-2","source_sha256":self.sha,
                "svg_sha256":"b"*64,"reason":"Superseded ink","evidence":"proof.json"}
        path.write_text(json.dumps([record]),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"withdrawal"):
            self.run_export()
        self.assertTrue((self.out/"1-2.svg").exists())
        record["svg_sha256"]=variant["svg_sha256"]
        path.write_text(json.dumps([record]),encoding="utf8")
        self.assertFalse(self.run_export()[0]["public"])
        self.assertFalse((self.out/"1-2.svg").exists())
        self.assertFalse((self.out/"1-2.json").exists())
        self.previous={}
        self.assertFalse(self.run_export()[0]["public"])

    def test_mismatched_review_is_withheld(self):
        self.approve()
        self.frame["publication_review"]["source_sha256"]="b"*64
        self.assertFalse(self.run_export()[0]["public"])
        self.approve()
        self.frame["publication_review"]["native_sha256"]="b"*64
        self.assertFalse(self.run_export()[0]["public"])

    def test_moving_boards_between_pages_preserves_replay_bytes(self):
        self.approve()
        other={"source":"other","board":"2:1","site":"Other","text":[],"frames":[]}
        self.export_inventory([self.board,other], file_key=exporter.FILE_KEY)
        before={p.name:p.read_bytes() for p in self.out.iterdir()}
        moved=dict(self.board, board="1-1", page_id="9:1", section_id="9:2",
                   source_sha256=self.sha,frames=[dict(self.frame,id="1-2")])
        self.export_inventory([other,moved], file_key=exporter.FILE_KEY)
        self.assertEqual({p.name:p.read_bytes() for p in self.out.iterdir()},before)

    def test_ambiguous_stable_ids_and_source_mismatch_fail_before_writing(self):
        self.approve()
        variant=self.run_export()[0]
        self.previous={('source','1-2'):(self.sha,variant["svg_sha256"])}
        before={p.name:p.read_bytes() for p in self.out.iterdir()}
        invalid=[([self.board,dict(self.board,board="3:1")],{},"duplicate Figma source board"),
                 ([self.board,dict(self.board,source="other",board="1-1")],{},"Duplicate Figma node ID"),
                 ([self.board,dict(self.board,source="other",board="3:1",frames=[dict(self.frame,id="1-2")])],{},"Duplicate Figma node ID"),
                 ([dict(self.board,source="other")],{},"belongs to source"),
                 ([dict(self.board,source_sha256="b"*64)],{},"mismatched Figma source checksum"),
                 ([dict(self.board,board="../1-1")],{},"Invalid Figma node ID"),
                 ([self.board],{"file_key":"different"},"different Figma file")]
        for boards,fields,error in invalid:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError,error):
                self.export_inventory(boards, **fields)
            self.assertEqual({p.name:p.read_bytes() for p in self.out.iterdir()},before)

    def test_publication_review_and_parser_use_the_same_bytes(self):
        self.approve()
        reviewed_svg=exporter.reviewed_native
        def replace_input(frame, source_sha, payload):
            approved=reviewed_svg(frame, source_sha, payload)
            self.native.write_bytes(payload.replace(b"H4", b"H5"))
            return approved
        with patch.object(exporter,"reviewed_native",side_effect=replace_input):
            variant=self.run_export()[0]
        self.assertTrue(variant["public"])
        self.assertIn(b"H4",(self.out/"1-2.svg").read_bytes())
        self.assertIn(b"H5",self.native.read_bytes())

    def test_write_and_switch_errors_leave_previous_export_intact_and_retryable(self):
        self.approve()
        variant=self.run_export()[0]
        self.previous={('source','1-2'):(self.sha,variant["svg_sha256"])}
        (self.out/"unrelated").mkdir()
        unrelated=self.out/"unrelated"/"keep.txt"
        unrelated.write_bytes(b"keep")
        unrelated.chmod(stat.S_IREAD)
        original_mode=stat.S_IMODE(unrelated.stat().st_mode)
        def contents():
            return {p.relative_to(self.out):p.read_bytes() for p in self.out.rglob('*') if p.is_file()}
        before=contents()
        self.native.write_bytes(self.native.read_bytes().replace(b"H4", b"H5"))
        self.approve()
        stage,previous=exporter.output_paths(self.out)
        with patch.object(exporter.os,"fsync",side_effect=OSError("staged write failed")):
            with self.assertRaisesRegex(OSError,"staged write failed"):
                self.run_export()
        self.assertEqual(contents(),before)
        replace=os.replace
        def fail_switch(source, destination):
            if source==stage:
                self.assertFalse(self.out.exists())
                self.assertTrue(previous.is_dir())
                raise OSError("directory switch failed")
            return replace(source,destination)
        with patch.object(exporter.os,"replace",side_effect=fail_switch):
            with self.assertRaisesRegex(OSError,"directory switch failed"):
                self.run_export()
        self.assertEqual(contents(),before)
        self.assertFalse(stage.exists())
        self.assertFalse(previous.exists())
        installed=self.run_export()[0]
        self.assertNotEqual(installed["svg_sha256"],variant["svg_sha256"])
        self.assertEqual(hashlib.sha256((self.out/"1-2.svg").read_bytes()).hexdigest(),installed["svg_sha256"])
        self.assertEqual(unrelated.read_bytes(),b"keep")
        self.assertEqual(stat.S_IMODE(unrelated.stat().st_mode),original_mode)
        after=contents()
        self.run_export()
        self.assertEqual(contents(),after)

    def test_restart_recovers_interrupted_switch_before_validating_handoff(self):
        self.approve()
        self.run_export()
        before={p.name:p.read_bytes() for p in self.out.iterdir()}
        stage,previous=exporter.output_paths(self.out)
        stage.mkdir()
        (stage/"1-2.svg").write_bytes(b"incomplete")
        os.replace(self.out,previous)
        with self.assertRaisesRegex(ValueError,"Invalid Figma node ID"):
            self.export_inventory([dict(self.board,board="invalid")])
        self.assertEqual({p.name:p.read_bytes() for p in self.out.iterdir()},before)
        self.assertFalse(stage.exists())
        self.assertFalse(previous.exists())


if __name__=="__main__":
    unittest.main()
