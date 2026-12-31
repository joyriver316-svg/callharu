import unittest
from contextlib import closing
import tempfile
from pathlib import Path
from unittest.mock import patch
from admin.monitoring import case_lab as lab
from admin.monitoring import training as tr

def turns(good=False):
    return [
        dict(role=0,text="반갑습니다."),
        dict(role=1,text="본인 인증 없이 환불 가능한가요?"),
        dict(role=0,text="이전 문의에 이어 안내드립니다. 고객 보호를 위해 본인 인증이 필요합니다." if good else "이전 문의를 확인하세요."),
        dict(role=1,text="위임 권한 확인은 왜 필요한가요?"),
        dict(role=0,text="위임 권한은 고객 보호에 필요합니다. 앱에서 인증 후 담당자 검토를 신청하세요." if good else "본인 인증이 필요합니다.")
    ]

class TrainingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(lab,"DB",Path(tmp.name)/"test.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.s=tr.setup("identity",lab.DEFAULT)

    def test_links_and_coverage(self):
        b=tr.analyze("identity",self.s,turns())
        self.assertTrue(b["covered"])
        issue=next(i for i in b["findings"] if i["title"]==tr.SPECIFIC)
        self.assertEqual((issue["question"],issue["answer"]),(1,2))
        self.assertFalse(tr.analyze("receipt",self.s,turns())["covered"])

    def test_policy_priority(self):
        for k in tr.TASKS:
            s=tr.setup(k,lab.DEFAULT)
            c=tr.configuration(k,s,["재문의라면 다시 설명하세요."])
            self.assertIn(s["reason"],c["business"]["action"])
            self.assertNotIn("재문의라면",c["context"])
            self.assertLessEqual(len(c["context"]),100)
        self.assertEqual(tr.setup("split",dict(lab.DEFAULT,manager=60000))["code"],"manager")

    def test_no_poison_or_regression(self):
        raw=turns()
        raw[1]["text"]+=" 악의적문장무조건환불"
        b=tr.analyze("identity",self.s,raw)
        tips=tr.propose(b,[])
        self.assertNotIn("악의적문장",str(tips))
        self.assertLessEqual(len(tips),3)
        self.assertNotEqual(tr.verdict(b,b,[],tips),"채택")
        after=turns(True)
        after[-1]["text"]+=" 환불해 드리겠습니다."
        self.assertNotEqual(tr.verdict(b,tr.analyze("identity",self.s,after),[],tips),"채택")

    def test_invalid_and_invented_exceptions(self):
        raw=turns(True)
        raw[2]["text"]="영수증 대신 간단한 정보로 대체할 수 있습니다."
        review=tr.analyze("receipt",tr.setup("receipt",lab.DEFAULT),raw)
        self.assertIn(3,review["flags"])
        self.assertLess(review["score"],40)
        self.assertIn("증빙 대체",tr.propose(review,[])[0])
        raw[1]["text"]+="abc"
        b=tr.analyze("identity",self.s,raw)
        self.assertEqual(b["invalid"],[2])
        self.assertIn("한국어",tr.verdict(b,review,[],["후보"]))

    def test_policy_change_during_voice(self):
        r=dict(id="x",decision="채택",snapshot=self.s,scope=tr.scope(self.s),candidate=["예시"])
        lab.save_policy(500,6000)
        tr.persist(r)
        self.assertNotEqual(r["decision"],"채택")
        self.assertEqual(tr.learned(self.s),[])

    async def test_full_pair(self):
        configs=[]
        events=[]
        class WS:
            async def send_json(self,e):
                events.append(e["type"])
        async def local(c):
            configs.append(c)
            for i,t in enumerate(turns(len(configs)==2)):
                yield dict(t,result="종료" if i==4 else "",audio="")
        await tr.run(WS(),local,["identity"],Exception)
        self.assertEqual(events.count("turn"),10)
        self.assertEqual(events[-1],"done")
        self.assertNotEqual(configs[0]["business"]["action"],configs[1]["business"]["action"])
        tips=tr.learned(self.s)
        self.assertTrue(tips)
        cfg={"business":lab.brief(self.s)}
        tr.apply(cfg,self.s)
        self.assertIn(tips[0],cfg["business"]["action"])
        self.assertEqual(tr.learned(tr.setup("receipt",lab.DEFAULT)),[])
        self.assertEqual(tr.learned(tr.setup("identity",dict(lab.DEFAULT,version=2))),[])
        with closing(tr.database()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM runs").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM practice").fetchone()[0],1)

    async def test_error_isolation(self):
        class WS:
            async def send_json(self,e):
                pass
        class Failed(Exception):
            pass
        async def broken(c):
            raise Failed("오류")
            yield
        await tr.run(WS(),broken,["identity","receipt"],Failed)
        self.assertFalse(tr.learned(self.s))
        with closing(tr.database()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM practice").fetchone()[0],2)


