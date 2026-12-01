import unittest
from datetime import datetime, timezone

from coordination_queue import build, inventory_age


def row(sid,h):
    return {"source_id":sid,"sha256":h,"raw_path":sid+".png","source_url":"https://example.invalid/"+sid,"site":sid,"country":"NO","media_type":"bw_tracing","quarantined":0,"licence":"CC BY 4.0","width_px":100,"height_px":100,"raw_status":"matched"}


def job(r,attempted=False,status=None):
    return {**r,"job_path":"job.json","attempted":attempted,"result_status":status}


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.a=row("a","a"*64)
        self.alias=row("alias","a"*64)
        self.b=row("b","b"*64)
        self.c=row("c","c"*64)
        self.triage=[{"source_id":"a","source_sha256":self.a["sha256"],"position":1,"triage":"priority_linework_review"}]

    def states(self, **kwargs):
        opts=dict(rows=[self.a,self.alias,self.b,self.c],boards=[],jobs=[],claims=[],triage=self.triage)
        opts.update(kwargs)
        q=build(**opts)
        return {r["source_sha256"]:r for r in q["states"]},q

    def test_hash_alias_has_one_row(self):
        states,_=self.states()
        self.assertEqual(len(states),3)
        self.assertEqual(states["a"*64]["aliases"],["a","alias"])
        self.assertEqual(states["a"*64]["stage"],"manual_priority")

    def test_board_alias_withholds_new_work(self):
        states,q=self.states(boards=[{"source_id":"hs-"+"a"*24,"board_id":"9:2","sha":"a"*64}])
        self.assertEqual(states["a"*64]["stage"],"existing_board")
        self.assertNotIn("a"*64,q["next_by_stage"]["manual_priority"])

    def test_claim_excludes_all_aliases(self):
        states,q=self.states(claims=[{"resource":"source:"+"a"*64,"source_id":"alias","owner":"manual-nordic","run_id":"r","acquired_at":"now"}])
        self.assertEqual(states["a"*64]["stage"],"claimed")
        self.assertFalse(any("a"*64 in v for v in q["next_by_stage"].values()))

    def test_fleet_job_uses_exact_id_and_pending_state(self):
        states,_=self.states(jobs=[job(self.alias,True,"pending_figma_review")])
        self.assertEqual(states["a"*64]["stage"],"fleet_review")
        self.assertEqual(states["a"*64]["source_id"],"alias")
        states,_=self.states(jobs=[job(self.alias,True,"pending_figma_review")],boards=[{"source_id":"a","board_id":"9:2","sha":"a"*64}])
        self.assertEqual(states["a"*64]["stage"],"existing_board_check")

    def test_never_retry_attempt_automatically(self):
        for status,expected in [(None,"attempt_unresolved"),("failed","attempt_recorded")]:
            states,q=self.states(jobs=[job(self.b,True,status)])
            self.assertEqual(states["b"*64]["stage"],expected)
            self.assertFalse(any("b"*64 in v for v in q["next_by_stage"].values()))

    def test_conflicting_job_or_duplicate_board_is_quarantined(self):
        states,q=self.states(jobs=[job({**self.b,"width_px":999})],boards=[{"source_id":"a","board_id":"9:2","sha":"a"*64},{"source_id":"alias","board_id":"9:3","sha":"a"*64}])
        self.assertEqual(states["a"*64]["stage"],"identity_conflict")
        self.assertEqual(states["b"*64]["stage"],"identity_conflict")
        self.assertTrue(q["identity_issues"])

    def test_stale_inventory_offers_nothing(self):
        _,q=self.states(fresh=False)
        self.assertFalse(any(q["next_by_stage"].values()))

    def test_inventory_age_uses_recorded_observation(self):
        now=datetime(2026,12,1,12,30,tzinfo=timezone.utc)
        self.assertEqual(inventory_age({"checked_at":"2026-12-01T12:19:59Z"},now),601)
        self.assertEqual(inventory_age({"checked_at":"2026-12-01T13:25:00+01:00"},now),300)
        self.assertEqual(inventory_age({"checked_at":"2026-12-01T12:30:01Z"},now),-1)
        for value in ({},{"checked_at":"invalid"},{"checked_at":"2026-12-01T12:25:00"},{"checked_at":123}):
            self.assertIsNone(inventory_age(value,now))

    def test_photograph_not_vector_queue(self):
        states,q=self.states(triage=[{"source_id":"b","source_sha256":"b"*64,"position":1,"triage":"photographic_reference_manual_review"}])
        self.assertEqual(states["b"*64]["stage"],"reference_only")
        self.assertFalse(any("b"*64 in v for v in q["next_by_stage"].values()))


if __name__ == "__main__":
    unittest.main()
