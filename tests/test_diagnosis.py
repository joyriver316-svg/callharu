import json
import secrets
import unittest
from datetime import datetime
from pathlib import Path

from admin.monitoring import diagnosis as d
from admin.policies import policy_center as c
from tests import test_customer_calls as fixture


class Insights(unittest.TestCase):
    def test_topics(self):
        self.assertEqual(d.topics("여행 잔금을 언제까지 내야 하나요?"),[])
        self.assertEqual(d.topics("잔금을 나눠 낼 수 있나요?"),["분할 납부"])
        self.assertEqual(d.topics("잔금 납부일을 연장할 수 있나요?"),["납부 기한 연장"])
        self.assertEqual(d.topics("폭설로 취소했는데 환불이 가능할까요?"),["기상 악화 취소"])
        self.assertIn("운영 시간·휴무",d.topics("주말 진료 시간 문의"))
        self.assertIn("증빙·서류 발급",d.topics("영수증 발급 문의"))
        self.assertNotIn("담당자 연결", d.signals([dict(role=1,text="담당자 연결 말고 설명해 주세요")])["topics"])
        self.assertIn("예약 변경",d.topics("진료 예약을 변경할 수 있나요?"))
        self.assertIn("주차장 출차 장애",d.topics("차단기가 열리지 않아요"))
        self.assertEqual(d.request_style([dict(role=1,text="너무 답답해요")]),"upset")
        self.assertEqual(d.request_style([dict(role=1,text="네")]),"other")

    def test_ignore_terminal_referral(self):
        t=[dict(role=1,text="비용 할인이 될까요?"),dict(role=0,text="직원 확인이 필요합니다."),
           dict(role=1,terminal=True,text="담당자와 통화할게요")]
        self.assertEqual(d.signals(t)["signals"],["직원 확인 필요"])
        s=d.signals(t,dict(unanswered=True,items=[dict(findings=[dict(tag="인식 차이 · 할인")])]))
        self.assertIn("음성 인식 확인",s["signals"])
        self.assertIn("답변 없이 종료",s["signals"])

    def test_pairing(self):
        a=dict(phase="before",series="one",persona="proof",cycle=1,revision=2,prior=0,question="q")
        b=dict(a,phase="after")
        for k,v in dict(series="two",persona="upset",cycle=2,revision=3,prior=1,question="other",phase="before").items():
            self.assertEqual(d.pair_samples([dict(a),dict(b,**{k:v})]),[])
        self.assertFalse(d.pair_samples([dict(a),dict(b),dict(b)]))
        self.assertEqual(len(d.pair_samples([a,b])),2)

    def test_bad_measurements(self):
        for bad in [dict(gaps=[False]),dict(gaps=[-70000]),dict(needs=["임의 문구"]),dict(quality=101),dict(transfer=1)]:
            with self.assertRaises(d.HTTPException):d.clean_metrics(bad)


class Dashboard(unittest.TestCase):
    setUp=fixture.Operations.setUp
    req=fixture.Operations.req
    urlpath="/project-options/1/diagnosis"

    def test_access_and_pending(self):
        self.req(self.urlpath,status=401)
        self.req(self.urlpath+"?days=-5",cookie=self.owner,status=422)
        with c.connection(True) as db:
            db.execute("UPDATE projects SET company='테스트',site='두번째' WHERE id=2")
            db.execute("""INSERT INTO customer_calls(project,revision,started,origin,suffix,seconds,digest,transcript,summary,state)
                VALUES(1,1,datetime('now','localtime'),'test','1234',5,'test',?,'private','확인 필요')""",
                (json.dumps([dict(role=1,text="차단기가 안 열려요 private")]),))
        data=self.req(self.urlpath+"?company=true",cookie=self.owner)
        self.assertEqual(len(data["projects"]),2)
        self.assertNotIn("private",str(data))
        self.assertEqual(data["projects"][0]["calls"][0]["topics"],["주차장 출차 장애"])
        self.assertFalse(data["projects"][1]["calls"])
        pwd=secrets.token_urlsafe(12)
        self.req('/policy-auth/accounts',dict(login='limited',name='담당자',password=pwd),self.owner)
        with c.connection(True) as db:
            uid=db.execute("SELECT id FROM accounts WHERE login='limited'").fetchone()[0]
            db.execute("INSERT INTO memberships(project,user,role) VALUES(1,?,'editor')",(uid,))
        cookie=self.req('/policy-auth/login',dict(login='limited',password=pwd))
        self.assertEqual(len(self.req(self.urlpath+"?company=true",cookie=cookie)["projects"]),1)
        self.req('/project-options/2/diagnosis',cookie=cookie,status=403)
        with c.connection(True) as db:
            db.execute("UPDATE memberships SET role='viewer' WHERE user=?",(uid,))
        self.req(self.urlpath,cookie=cookie,status=403)

    def test_paired_history(self):
        from admin.operations import comparison_history as h
        series=secrets.token_hex(16)
        for i,phase in enumerate(("before","after")):
            turns=[dict(role=0,text='안녕하세요',phase=phase,persona='proof'),
                dict(role=1,text="약관 근거가 궁금합니다 private"),
                dict(role=0,text="등록된 문서입니다",applied=['근거 위치'] if i else []),
                dict(role=0,text="감사합니다",terminal=True,outcome=dict(action="해결 수용"))]
            test=dict(kind="new",id="TX-"+secrets.token_hex(8).upper(),batch=secrets.token_hex(16),prior=0,fields={})
            token=c.access.session.set(c.access.digest(self.owner.split('=',1)[1]))
            try:
                h.save(dict(projectId=1,revision=2,question='질문'),test,'auto',turns)
            finally:c.access.session.reset(token)
            body=dict(quality=100,needs=[] if i else ['근거 위치'],policy=True,number=1,id=test['id'],
                series=series,cycle=1,targeted=True,gaps=[432])
            self.req("/project-options/2/diagnosis",body,self.owner,status=404)
            self.req(self.urlpath,body,self.owner)
            self.req(self.urlpath,dict(body,quality=1),self.owner)
            self.req(self.urlpath,dict(body,cycle=2),self.owner,status=409)
            p=self.req(self.urlpath,cookie=self.owner)["projects"][0]
            self.assertEqual(len(p["tests"]),i*2)
            self.assertEqual(p["skipped"],1-i)
        self.assertTrue(all(r["quality"]==100 for r in p["tests"]))
        self.assertNotIn("private",str(p))
        self.assertFalse(p["calls"])

    def test_only_active_clauses(self):
        with c.connection(True) as db:
            db.execute("""INSERT INTO documents(project,name,kind,version,state,clauses,selected)
               VALUES(1,'요금표','요금',1,'적용 중',?,?)""",
               (json.dumps([dict(text="쿠폰 할인은 불가합니다."),dict(text="잔금 납부 기한 연장 신청 가능")]),"[0]"))
            self.assertIn("추가 할인·감면",d.coverage(db,1))
            self.assertNotIn("납부 기한 연장",d.coverage(db,1))
            p=c.project(db,1)
            before=d.archive_path(db,p,c.DB)
            db.execute("UPDATE documents SET selected='[]' WHERE project=1")
            self.assertNotEqual(before,d.archive_path(db,p,c.DB))
            self.assertNotIn("추가 할인·감면",d.coverage(db,1))
