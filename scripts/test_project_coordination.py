import concurrent.futures
import tempfile
import unittest
from pathlib import Path

import project_coordination as c

class CoordinationTests(unittest.TestCase):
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

if __name__=="__main__":
    unittest.main()
