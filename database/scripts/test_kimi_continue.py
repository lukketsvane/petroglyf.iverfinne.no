import contextlib
import io
import hashlib
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import kimi_continue as fleet
except (ModuleNotFoundError, OSError) as exc:
    raise unittest.SkipTest(str(exc)) from exc


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.ledger = self.out / "ledger.json"
        self.lock = self.out / "fleet.lock"
        fleet.a.save(self.out / "figma-claims.json", [])
        self.calls = []
        self.peak = 0
        self.active = 0
        self.guard = threading.Lock()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for obj, name, value in (
            (fleet.a, "OUT", self.out),
            (fleet.coordination, "registry", lambda: self.out / "claims.sqlite3"),
            (fleet, "LEDGER", self.ledger),
            (fleet, "LOCK", self.lock),
            (fleet.a, "claimed", lambda: set()),
            (fleet.a, "aws", self.aws),
            (fleet, "verify_job", self.verify),
            (fleet.k, "work", self.work),
        ):
            self.stack.enter_context(patch.object(obj, name, value))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def aws(self, service, operation, *args, **kwargs):
        if service == "sts":
            return {"Account": fleet.a.ACCOUNT}
        if service == "freetier":
            return {"accountId": fleet.a.ACCOUNT, "accountPlanStatus": "ACTIVE", "accountPlanRemainingCredits": {"amount": 120, "unit": "USD"}}
        if service == "bedrock":
            return {"authorizationStatus": "AUTHORIZED", "regionAvailability": "AVAILABLE"}
        if service == "ce":
            return {"ResultsByTime": [{"Total": {"UnblendedCost": {"Amount": "0"}}}]}
        raise AssertionError((service, operation))

    def verify(self, job):
        if job.get("stale"):
            raise ValueError("Source catalogue mismatch")

    def work(self, folder, job):
        with self.guard:
            self.calls.append(job["source_id"])
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            time.sleep(.025)
            return {"status": "pending_figma_review", "candidate_groups": 1}
        finally:
            with self.guard:
                self.active -= 1

    def job(self, index, source_id, sha=None, attempted=False, stale=False):
        folder = self.out / "jobs" / f"{index:04}"
        fleet.a.save(folder / "job.json", {"source_id": source_id, "sha256": hashlib.sha256((sha or f"hash-{index}").encode()).hexdigest(), "stale": stale})
        if attempted:
            fleet.a.save(folder / "attempt.json", {"status": "prior"})

    def test_stale_and_duplicate_records_do_not_block_eight_jobs(self):
        self.job(0, "stale", stale=True)
        self.job(1, "already-done", attempted=True)
        self.job(2, "already-done", sha="changed-hash")
        self.job(3, "alias", sha="hash-1")
        self.job(4, "job-0")
        self.job(5, "job-0")
        for i in range(1, 10):
            self.job(i + 5, f"job-{i}")
        result = fleet.run(4, 8)
        self.assertEqual(result["candidate_groups"], 8)
        self.assertEqual(result["reserved_usd"], "2.80")
        self.assertEqual(len(set(self.calls)), 8)
        self.assertTrue(set(self.calls).isdisjoint({"stale", "already-done", "alias"}))
        self.assertLessEqual(self.peak, 4)
        self.assertGreater(self.peak, 1)
        self.assertFalse(self.lock.exists())
        second = fleet.run(4, 8)
        self.assertEqual(second["candidate_groups"], 2)
        self.assertEqual(len(set(self.calls)), 10)

    def test_manual_claim_blocks_fleet_alias(self):
        self.job(0, "alias", sha="shared")
        self.job(1, "available")
        path=self.out / "claims.sqlite3"
        claim=fleet.coordination.acquire(path,"manual-primary","manual-run","original",hashlib.sha256(b"shared").hexdigest())
        result=fleet.run(4,8)
        self.assertEqual(result["candidate_groups"],1)
        self.assertEqual(self.calls,["available"])
        self.assertEqual([r["token"] for r in fleet.coordination.active(path)],[claim["token"]])

    def test_all_stale_reports_without_worker_calls(self):
        self.job(0, "stale", stale=True)
        result = fleet.run(4, 8)
        self.assertEqual(result["status"], "no_unclaimed_jobs")
        self.assertEqual(len(result["preflight_rejected"]), 1)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.ledger.exists())

    def test_lock_prevents_duplicate_dispatch(self):
        self.lock.write_text("existing", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            fleet.run(4, 8)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.lock.read_text(encoding="utf-8"), "existing")

    def test_bounds_and_credit_reserve(self):
        with self.assertRaises(ValueError):
            fleet.run(5, 8)
        with self.assertRaises(ValueError):
            fleet.run(4, 9)
        with self.assertRaises(RuntimeError):
            fleet.reserve(fleet.usd(10), fleet.usd(0), [], 8, "2026-12")
        with self.assertRaises(RuntimeError):
            fleet.reserve(fleet.usd(120), fleet.usd(15), [], 8, "2026-12")
        self.assertEqual(self.calls, [])

    def test_denial_on_first_job_prevents_parallel_dispatch(self):
        for i in range(8):
            self.job(i, f"job-{i}")
        with patch.object(fleet.k, "work", side_effect=RuntimeError("AccessDenied")) as work:
            result = fleet.run(4, 8)
        self.assertEqual(work.call_count, 1)
        self.assertEqual(result["results"][0]["status"], "failed")
        self.assertEqual(result["candidate_groups"], 0)
        self.assertFalse(self.lock.exists())


if __name__ == "__main__":
    unittest.main()

