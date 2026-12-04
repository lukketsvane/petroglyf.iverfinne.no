import contextlib
import hashlib
import io
import json
import sqlite3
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
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for name,value in (("ROOT",self.root),("WORK",self.work),("OUT",self.out),("committed_public",lambda:self.previous)):
            self.stack.enter_context(patch.object(exporter,name,value))
        self.stack.enter_context(patch.object(exporter.coordination,"registry",return_value=self.root/"claims.sqlite3"))
        self.stack.enter_context(patch.object(exporter.coordination,"require_release"))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def run_export(self, frames=None):
        data={"results":[{"source":"source","board":"1:1","site":"Site","text":[],"frames":[self.frame] if frames is None else frames}]}
        (self.work/"inventory.json").write_text(json.dumps(data),encoding="utf8")
        exporter.main()
        return json.loads((self.out/"index.json").read_text(encoding="utf8"))["sources"][0]["variants"]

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


if __name__=="__main__":
    unittest.main()
