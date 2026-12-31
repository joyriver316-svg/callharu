"""The measuring store and the run against a live service (measure.store, measure.live)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from measure import live, pack, store
from measure.stub_server import Server

STORE = dict(shop="측정미용실", sector="미용실", rules=[["가격", "커트는 이만 원입니다."], ["결제", "카드와 현금 모두 가능합니다."]])
SUITE = dict(name="mini", code="9901", store=STORE, cases=[
    dict(id="price", kind="가격", turns=[dict(say="커트 비용은 얼마인가요")]),
    dict(id="key0", kind="담당자 연결", turns=[dict(keys="0")])])


class MeasuringStore(unittest.TestCase):
    def test_store(self):
        from admin.policies import policy_center as c
        with Server() as server:
            real = server.project(dict(company="진짜매장", category="미용실", greeting="안녕하세요.", notes=[]))
            from phone.inbound import service_codes
            service_codes.add("1234", real, "진짜")
            pid = store.add("9901", STORE)
            self.assertNotEqual(pid, real)
            self.assertEqual(store.add("9901", STORE), pid)          # again: the same project
            with c.connection() as db:
                self.assertEqual(store.owner(db, "9901"), (pid, True))
                self.assertEqual(store.owner(db, "1234"), (real, False))
                documents = db.execute("SELECT count(*) FROM documents WHERE project=?", (pid,)).fetchone()[0]
                live_ones = db.execute("SELECT count(*) FROM documents WHERE project=? AND state='적용 중'", (pid,)).fetchone()[0]
                # No store account and no app snapshot: nothing ties the project to a booking calendar.
                for table in ("shop_lines", "phone_snapshots"):
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                        self.assertFalse(db.execute("SELECT 1 FROM %s WHERE project=?" % table, (pid,)).fetchone())
            self.assertEqual((documents, live_ones), (1, 1))
            with self.assertRaises(ValueError):                      # a real store's code is never taken over
                store.add("1234", STORE)
            with self.assertRaises(ValueError):
                store.remove("1234")
            self.assertEqual([row["code"] for row in store.show()], ["9901"])
            self.assertEqual(store.remove("9901"), pid)
            with c.connection() as db:
                self.assertIsNone(store.owner(db, "9901"))
                self.assertEqual(store.owner(db, "1234"), (real, False))

    @unittest.skipUnless(sys.platform == "win32", "the caller's speech is read by the Windows voice")
    def test_live(self):
        bundle = json.loads(json.dumps(pack.pack(SUITE)))   # as it arrives through a pipe
        with Server() as server:
            real = server.project(dict(company="진짜매장", category="미용실", greeting="안녕하세요.", notes=[]))
            from phone.inbound import service_codes
            service_codes.add("1234", real, "진짜")
            with self.assertRaises(SystemExit):              # no measuring store yet
                live.run(bundle, allow_naver=True, url=server.url)
            with self.assertRaises(SystemExit):              # a real store's code
                live.run(dict(bundle, suite=dict(SUITE, code="1234")), allow_naver=True, url=server.url)
            pid = store.add("9901", STORE)
            with self.assertRaises(SystemExit):              # billed speech without saying so
                live.run(bundle, url=server.url)
            self.assertEqual(server.calls(real), [])
            server.script.append("커트 비용은 얼마인가요")
            report = live.run(bundle, allow_naver=True, url=server.url)
            self.assertEqual(server.calls(real), [])         # nothing landed in the real store
        self.assertEqual((report["project"], report["engines"], len(report["results"])), (pid, "naver", 2))
        price, key = report["results"]
        self.assertEqual(price["saved"]["recognized"], [dict(said="커트 비용은 얼마인가요", heard="커트비용은얼마인가요", same=True)])
        self.assertIn("이만 원", price["spoken"][-1])
        self.assertTrue(price["timing"]["outputs"])
        self.assertEqual(key["timing"]["inputs"][0]["route"], "담당자 요청")
        json.dumps(report).encode("ascii")                   # goes through a shell redirect unharmed


if __name__ == "__main__":
    unittest.main()
