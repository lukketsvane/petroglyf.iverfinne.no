import json
import concurrent.futures
import tempfile
import unittest
from pathlib import Path

import project_coordination as c

class CoordinationTests(unittest.TestCase):
    def test_geometry_checkpoint_only_counts_matching_current_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "data/coordination/live-geometry-verification.json"
            path.parent.mkdir(parents=True)
            proof = {"source_sha256":"a"*64,"figma_candidate":"1:2","figma_board":"1:1","recorded_export_sha256":"b"*64,
                     "eligible_ids":["one","two"],"status":"verified_current_candidate_geometry","verification":"exact_live_export_sha256","live_export_sha256":"b"*64}
            path.write_text(json.dumps({"checked_at":"2026-12-01","records":[proof,proof]}),encoding="utf8")
            current = {"source_sha256":"a"*64,"candidate_id":"1:2","board_id":"1:1","recorded_export_sha256":"b"*64,"counted_ids":["one"],"submission_id":"submitted"}
            result = c.geometry_checkpoint(root,[current])
            self.assertEqual(result["verified_pairs"],1)
            self.assertEqual(result["submission_backed_pairs"],1)
            self.assertEqual(c.geometry_checkpoint(root,[dict(current,recorded_export_sha256="c"*64)])["verified_pairs"],0)

    def test_ingestion_geometry_evidence_is_dated_and_not_added_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"data/coordination/ingestion-live-figma-test.json"
            path.parent.mkdir(parents=True)
            proof={"source_sha256":"a"*64,"source_id":"s","figma_candidate":"1:2","figma_board":"1:1","submission_id":"sub","recorded_export_sha256":"b"*64,"live_export_sha256":"b"*64,"matches_evidence_and_stored_submission":True,"eligible_ids":2}
            row={"source_sha256":"a"*64,"source_id":"s","candidate_id":"1:2","board_id":"1:1","submission_id":"sub","recorded_export_sha256":"b"*64,"recorded_eligible_ids":["one","two"],"counted_ids":["one"]}
            report={"checked_at":"2026-01-01T12:00:00+00:00","file_key":"dOPvaWA8tmgTXTdrdirHKz","page_id":"3:2","records":[proof,proof]}
            path.write_text(json.dumps(report),encoding="utf8")
            path.with_name("ingestion-live-figma-paths-only.json").write_text(json.dumps(dict(report,checked_at="2026-01-02T12:00:00+00:00",records=[{"source_id":"s","paths":2,"matches_stored_submission":True}])),encoding="utf8")
            result=c.ingestion_geometry_checkpoint(root,[row])
            self.assertEqual(result["verified_pairs"],1)
            self.assertEqual(result["checked_at"],report["checked_at"])
            self.assertEqual(c.ingestion_geometry_checkpoint(root,[dict(row,submission_id="other")])["verified_pairs"],0)
            self.assertEqual(c.ingestion_geometry_checkpoint(root,[dict(row,recorded_export_sha256="c"*64)])["verified_pairs"],0)
            path.write_text(json.dumps(dict(report,checked_at="2999-01-01T00:00:00+00:00")),encoding="utf8")
            self.assertEqual(c.ingestion_geometry_checkpoint(root,[row])["status"],"no_ingestion_geometry_checkpoint")

    def test_parallel_alias_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"claims.sqlite3"
            def attempt(i):
                try:
                    return c.acquire(path,"manual-primary" if i%2==0 else "manual-nordic",str(i),"alias-"+str(i),"a"*64)
                except RuntimeError:
                    return None
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                wins=[r for r in pool.map(attempt,range(16)) if r]
            self.assertEqual(len(wins),1)
            self.assertEqual(len(c.active(path)),1)
            c.release(path,wins[0]["token"],"tested")
            self.assertEqual(c.active(path),[])
            claim=c.acquire(path,"kimi-fleet","next","new-alias","a"*64)
            self.assertEqual(claim["source_id"],"new-alias")

    def test_source_id_cannot_have_two_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"claims.sqlite3"
            c.acquire(path,"manual-primary","one","source","a"*64)
            with self.assertRaises(RuntimeError):
                c.acquire(path,"manual-nordic","two","source","b"*64)

    def test_release_requires_exclusive_valid_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"claims.sqlite3"
            with self.assertRaises(ValueError):
                c.acquire(path,"kimi-fleet","one")
            with self.assertRaises(RuntimeError):
                c.require_release(path,None)
            claim=c.acquire(path,"fidelity-release","one")
            c.require_release(path,claim["token"])
            with self.assertRaises(RuntimeError):
                c.acquire(path,"fidelity-release","two")
            with self.assertRaises(RuntimeError):
                c.require_release(path,"wrong")
            c.release(path,claim["token"],"finished")
            with self.assertRaises(RuntimeError):
                c.require_release(path,claim["token"])

class InventoryTests(unittest.TestCase):
    def test_latest_uses_observation_not_file_modification(self):
        import os
        import project_inventory as inventory
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            older=root/"milestone-live-older.json"
            newer=root/"milestone-live-newer.json"
            for path,stamp in [(older,"2026-01-01T00:00:00Z"),(newer,"2026-01-01T01:00:00Z"),(root/"milestone-live-invalid.json","2026-01-02"),(root/"milestone-live-future.json","2999-01-01T00:00:00Z")]:
                path.write_text(json.dumps({"checked_at":stamp}),encoding="utf8")
            os.utime(older,(2000000000,2000000000))
            with patch.object(inventory,"OUT",root):
                self.assertEqual(inventory.latest("milestone-live-*.json"),newer)

    def test_committed_milestone_records_accept_utf8_bom(self):
        import project_inventory as inventory
        from unittest.mock import patch
        record={"source_sha256":"a"*64,"figma_candidate":"1:2","figma_export_sha256":"b"*64,"eligible_ids":["one"]}
        with patch.object(inventory,"git",side_effect=["docs/milestone-candidates/example.json\n",chr(65279)+json.dumps({"records":[record]})]):
            self.assertEqual(inventory.milestone_records()[0]["eligible_ids"],["one"])

    def test_alternative_revisions_are_not_added(self):
        import project_inventory as inventory
        from unittest.mock import patch
        sha="a"*64
        base={"source_sha256":sha,"source_id":"s","figma_board":"1:1","figma_candidate":"1:2","figma_export_sha256":"b"*64,"eligible_ids":["one"],"roundtrip_differing_pixels":0,"record_paths":[],"branches":[]}
        other=dict(base,figma_candidate="1:3",eligible_ids=["two"])
        checks=[{"source_sha256":sha,"board_id":"1:1","candidate_id":r["figma_candidate"],"source_confirmed":True,"inside_board":True,"confirmed_ids":r["eligible_ids"]} for r in (base,other)]
        with patch.object(inventory,"evidence_file",return_value="verified.svg"):
            counted,_=inventory.reconcile_milestones([base,other],checks)
            self.assertEqual(counted,set())
            counted,_=inventory.reconcile_milestones([base],checks)
            self.assertEqual(counted,{(sha,"one")})

    def test_canonical_hash_resolves_board_alias(self):
        import project_inventory as inventory
        sha="a"*64
        self.assertEqual(inventory.board_sha({"source_id":"hs-"+sha[:24],"source_hashes":[sha]},{}),sha)
        self.assertIsNone(inventory.board_sha({"source_id":"canonical","source_hashes":["b"*64]},{"canonical":sha}))

if __name__=="__main__":
    unittest.main()
