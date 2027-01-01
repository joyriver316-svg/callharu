"""Development KAT intent routing, approval boundary and PCM replay."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from phone.inbound import demo_shops, talk_calls, inbound_phone
from phone.kat import kat_phone as kat, prompt_bank as bank, intent_engine as engine, intent_reviews as review
from voice.providers import openai_voice

QUESTION = "영업시간과 주차 같이 알려주세요"
HOURS = "운영 시간은 10:00부터 20:00까지입니다."
PARK = "건물 지하 주차장을 1시간 무료로 이용할 수 있습니다."
ANSWER = HOURS + " " + PARK
OK = {"refs":[1,2], "answer":ANSWER}


class IntentPhone(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.phone = object.__new__(kat.Call)
        self.phone.app = SimpleNamespace(state=SimpleNamespace())
        self.phone.project = self.call = SimpleNamespace(
            p=dict(id=17,revision=1,category="미용실",company="가 매장",greeting="어서 오세요.",
                   profile=dict(permissions=["운영 안내","요금","할인","환불","예약"])),
            refs=[dict(text=t,kind="운영 안내",name=demo_shops.DOC) for t in (HOURS,PARK)],
            confirming=False,result="",numbers=SimpleNamespace(pending=None),plan="근거 부족",
            quality_answers={},quality_version=0,evidence=[])
        self.current = "정확한 안내를 위해 담당 직원의 확인이 필요합니다."
        for obj in (patch.dict(os.environ,CALLHARU_PREPARED_AUDIO="1",CALLHARU_ENV="dev",CG_DB_NAME="callharu_dev"),
                    patch.object(bank,"root",return_value=Path(tmp.name)),
                    patch.object(kat,"project",return_value=self.call),
                    patch.object(talk_calls,"directory",return_value={"0017":dict(project=17,name="가 매장")}),
                    patch.object(talk_calls,"languages",return_value=["ko","en"]),
                    patch.object(kat,"cloud",return_value=True),
                    patch.object(kat,"announce",return_value=b"ab"*800),
                    patch.object(inbound_phone,"respond",side_effect=self.base),
                    patch.object(engine,"semantic",return_value=None)):
            obj.start()
            self.addCleanup(obj.stop)

    def base(self, call, pcm, row, heard):
        row["text"] = heard
        if call.plan.startswith(("sLLM","LLM","검토 완료","고정 답변")):
            call.plan="근거 부족"
            call.evidence=[]
        return self.current

    def ask(self, q=QUESTION):
        with patch.object(kat,"recognize",return_value=q):
            return self.phone.answer(b"",{})

    def api(self, action="list", row=None, **data):
        if row:
            data.update(id=row["id"],scope="0017",version=row["version"])
        return review.execute(dict(action=action,**data),"admin")

    def generate(self):
        with patch.object(engine,"complete",return_value=OK) as model:
            self.assertEqual(self.ask(), ANSWER)
            self.assertEqual([c.args[0] for c in model.call_args_list],["sLLM"])
        row, = self.api()["rows"]
        self.assertEqual(row["status"],"pending")
        return row

    def test_review_gate_and_scope(self):
        row = self.generate()
        with self.assertRaises(HTTPException):
            self.api("register",row)
        draft = self.api("generate",row,text=ANSWER,intent="영업시간 + 주차",aliases=["주차하고 영업시간은요"])
        with self.assertRaises(HTTPException):
            self.api("reject",row)
        with self.assertRaises(HTTPException):
            self.api("register",draft)
        self.assertTrue(self.api("listen",draft)["wav"])
        fixed = self.api("register",draft)
        with patch.object(engine,"complete",side_effect=AssertionError),patch.object(kat,"speak",side_effect=AssertionError):
            text = self.ask("주차하고 영업시간은요")
            self.assertTrue(self.phone.fixed(text))
            self.assertEqual(self.phone.voice(text),b"ab"*800)
        self.assertIsNone(review.lookup(self.call,"en",QUESTION))
        self.call.p["id"]=18
        self.assertIsNone(review.lookup(self.call,"ko",QUESTION))
        self.call.p["id"]=17
        self.call.p["revision"]+=1
        self.assertIsNone(review.lookup(self.call,"ko",QUESTION))
        self.call.p["revision"]-=1
        self.api("revoke",fixed)
        self.assertIsNone(review.lookup(self.call,"ko",QUESTION))

    def test_bad_slm_falls_back_without_partial_fixed(self):
        self.current = HOURS
        self.call.evidence=[self.call.refs[0]]
        self.call.plan="적용 정책 인용"
        invalid = {"refs":[1,2],"answer":"24시간 무료입니다."}
        with patch.object(bank,"read_index",return_value=dict(lines={HOURS:{}})), \
                patch.object(engine,"complete",side_effect=[invalid,OK]) as model:
            self.assertEqual(self.ask(),ANSWER)
            self.assertEqual([c.args[0] for c in model.call_args_list],["sLLM","LLM"])
        row, = self.api()["rows"]
        self.assertEqual(row["model"],"LLM")
        self.api("reject",row)
        self.assertIsNone(review.lookup(self.call,"ko",QUESTION))

    def test_single_prepared_intent_skips_models(self):
        with patch.object(bank,"read_index",return_value=dict(lines={PARK:{}})), \
                patch.object(bank,"playback",return_value=b"OK"),patch.object(engine,"complete",side_effect=AssertionError):
            text = self.ask("차를 가져가도 돼요?")
            self.assertEqual(self.phone.voice(text),b"OK")
            self.assertEqual(self.api()["rows"],[])

    def test_foreign_answer_localized_once(self):
        self.phone.language="en"
        with patch.object(openai_voice,"transcribe",return_value="Opening hours and parking?"), \
                patch.object(openai_voice,"interpret",side_effect=[QUESTION,"Open 10 to 20. Free parking for one hour."]), \
                patch.object(openai_voice,"speak",return_value=b"en"*800) as voice, \
                patch.object(engine,"complete",side_effect=[TimeoutError(),OK]):
            text=self.phone.answer(b"",{})
            self.assertEqual(self.phone.voice(text),b"en"*800)
            row,=self.api()["rows"]
            self.assertEqual(row["language"],"en")
            self.assertEqual(row["text"],voice.call_args.args[0])

    def test_guards(self):
        with patch.object(engine,"complete",side_effect=AssertionError):
            for q in ("직원 연결해 주세요","제 전화번호는 010-1234-5678입니다","예약해 주세요",""):
                self.assertEqual(self.ask(q),self.current)
            self.call.confirming=True
            self.assertEqual(self.ask(),self.current)
            self.call.confirming=False
            with patch.dict(os.environ,CALLHARU_ENV="prod"):
                self.assertEqual(self.ask(),self.current)
                with self.assertRaises(HTTPException):
                    self.api()
        with self.assertRaises(HTTPException):
            review.execute(dict(action="list"),"reviewer")

    def test_no_evidence_and_both_models_abstain(self):
        with patch.object(engine,"complete",return_value={"refs":[],"answer":""}) as model:
            self.assertIn("확인",self.ask("와이파이 있나요"))
            self.assertEqual(model.call_count,2)
            self.call.refs=[]
            self.assertEqual(self.ask(),self.current)
            self.assertEqual(model.call_count,2)
        self.assertEqual(self.api()["rows"],[])

    def test_missing_topic_cannot_be_answered_with_unrelated_sources(self):
        with patch.object(engine,"complete",return_value=OK):
            self.assertIn("확인",self.ask("반려동물도 입장 가능한가요?"))
            self.assertIn("확인",self.ask("옷 수선도 해주세요?"))
        self.assertEqual(self.api()["rows"],[])

    def test_price_scope_and_composite_location(self):
        self.call.refs.append(dict(text="기본 커트는 22,000원입니다.",kind="운영 안내",name=demo_shops.DOC))
        with patch.object(bank,"read_index",return_value=dict(lines={self.call.refs[-1]['text']:{}})), \
                patch.object(engine,"complete",return_value={"refs":[3],"answer":self.call.refs[-1]['text']}):
            self.assertIn("확인",self.ask("펌 가격이 얼마예요"))
        self.call.refs.append(dict(text="가 매장 주소는 서울시 강남구 강남대로 402입니다.",kind="운영 안내",name=demo_shops.DOC))
        self.call.plan="복수 근거 · 조건 확인 필요"
        self.call.evidence=[self.call.refs[0],self.call.refs[-1]]
        answer=HOURS+" "+self.call.refs[-1]["text"]
        with patch.object(engine,"complete",return_value={"refs":[1,4],"answer":answer}):
            self.assertEqual(self.ask("주소랑 영업시간 같이 알려주세요"),answer)
        self.assertFalse(review.public_question("제 주소는 강남대로 402입니다"))

    def test_fallback_models_are_distinct_and_only_select_allowed_clauses(self):
        from concurrent.futures import Future
        from io import BytesIO
        for name,port in (("reasoner",1001),("intent_large",1002)):
            task=Future()
            task.set_result(SimpleNamespace(url=f"http://127.0.0.1:{port}",token="test"))
            setattr(self.phone.app.state,name,task)
        def result(out):
            return BytesIO(('{"choices":[{"message":{"content":"'+out+'"}}]}').encode())
        with patch.object(engine,"urlopen",side_effect=[result("1"),result("1,2")]) as local, \
                patch.object(openai_voice,"ask",side_effect=AssertionError):
            self.assertEqual(self.ask(),ANSWER)
        self.assertEqual([c.args[0].host for c in local.call_args_list],
                         ["127.0.0.1:1001","127.0.0.1:1002"])
        self.assertEqual(self.api()["rows"][0]["model"],"LLM")

    def test_compound_question_variant_uses_matching_approved_intent_only(self):
        row=self.generate()
        draft=self.api("generate",row,text=ANSWER,intent="영업시간 + 주차")
        self.api("listen",draft)
        self.api("register",draft)
        with patch.object(engine,"complete",side_effect=AssertionError):
            text=self.ask("주차와 영업시간 알려주세요")
            self.assertEqual(self.phone.voice(text),b"ab"*800)
        self.assertIsNone(review.lookup(self.call,"ko","일요일 주차랑 영업시간"))
