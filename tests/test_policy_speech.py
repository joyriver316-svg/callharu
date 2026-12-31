import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from admin.policies import policy_center as c
from admin.policies import policy_speech as speech


class PolicySpeech(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(c,"DB",Path(tmp.name)/"speech.sqlite")
        db.start()
        self.addCleanup(db.stop)

    def create(self,name,word):
        p=c.save_project(dict(company=name,projectName="연습",category="주차장",active=True,greeting="안녕하세요"))
        pid=p["id"]
        did=c.note(pid,dict(title="운영",kind="요금",text=word+" (별칭: 햇살패스)은 평일에 사용합니다.\n미적용쿠폰은 주말에 사용합니다."))["id"]
        c.publish(pid,did,dict(active=True,selected=[0]))
        return pid,did

    def test_lifecycle(self):
        pid,did=self.create("가","노을주차권")
        other,_=self.create("나","아침주차권")
        with c.connection() as db:
            rows=json.loads(db.execute("SELECT entries FROM search_terms WHERE document=?",(did,)).fetchone()[0])
            self.assertIn("노을주차권",rows[0]["speech"])
        p,refs=c.snapshot(pid)
        for word in ["노을주차권","햇살패스","차단기"]:
            self.assertIn(word,refs.speech)
        self.assertNotIn("미적용쿠폰",refs.speech)
        self.assertNotIn("아침주차권",refs.speech)
        self.assertNotIn("노을주차권",c.snapshot(other)[1].speech)
        c.save_project(dict(p,category="미용실",active=True))
        updated=c.snapshot(pid)[1].speech
        self.assertIn("염색",updated)
        self.assertNotIn("차단기",updated)
        c.publish(pid,did,dict(active=False))
        self.assertFalse(c.snapshot(pid)[1].speech)
        self.assertIn("노을주차권",refs.speech)

    def test_project_input(self):
        import asyncio
        from core.consultation.project_calls import Dialogue
        pid,_=self.create("가","노을주차권")
        p,refs=c.snapshot(pid)
        cfg=dict(projectId=pid,revision=p["revision"],limit=1,question="직접 질문",fixedFirst=True)
        session=Dialogue(cfg,"direct",None)
        session.from_mic=True
        with patch("voice.stt.voice.replay_complete_zipformer",return_value="노을주차권은 언제 쓰나요"),patch("admin.policies.policy_speech.decoder",return_value=object()) as model,patch.object(session.call.numbers,"listen"):
            m,_=asyncio.run(session.prepare(0,1,2,bytes(2400),None,heard="노울주차권은언제쓰나요"))
        self.assertIn("노을주차권",model.call_args.args[1])
        self.assertIn("노을주차권",m["input_used"])
        self.assertIn("노울주차권",m["input_asr"])
        self.assertEqual(m["project"]["speechCount"],len(refs.speech))

    def test_repeated_mic_only(self):
        import asyncio
        from core.consultation.project_calls import Dialogue
        pid,_=self.create("가","노을주차권")
        other,_=self.create("나","노을주차권")
        p,refs=c.snapshot(pid)
        cfg=dict(projectId=pid,revision=p["revision"],limit=3,question="질문",fixedFirst=False)
        good="노을주차권은 언제 쓰나요"
        def turn(session,mic,other):
            session.from_mic=mic
            session.call.numbers.alternate=other
            with patch("voice.stt.voice.replay_complete_zipformer",return_value=good),patch("admin.policies.policy_speech.decoder",return_value=object()),patch.object(session.call.numbers,"listen"):
                asyncio.run(session.prepare(0,1,2,bytes(2400),None,heard="노울주차권은언제쓰나요"))
        turn(Dialogue(cfg,"direct",None),False,good)
        turn(Dialogue(cfg,"direct",None),True,"다른 말")
        self.assertFalse(c.snapshot(pid)[1].learning)
        for i in range(3):
            session=Dialogue(cfg,"direct",None)
            self.assertFalse(session.call.boosted)
            turn(session,True,good)
            turn(session,True,good)
            self.assertEqual(c.snapshot(pid)[1].learning,{"노을주차권":i+1})
        self.assertEqual(c.ProjectCall(cfg).boosted,("노을주차권",))
        self.assertFalse(c.snapshot(other)[1].learning)
        self.assertEqual(speech.weighted("폭설 :2.5",("폭설",)),"폭설 :3.5")
        with c.connection(True) as db:
            db.execute("UPDATE speech_hits SET seen=0")
        self.assertFalse(c.ProjectCall(cfg).boosted)

    def test_later_confirmation(self):
        pid,_=self.create("가","노을주차권")
        p,_=c.snapshot(pid)
        call=c.ProjectCall(dict(projectId=pid,revision=p["revision"],limit=2,question="문의"))
        call.numbers.alternate="노울주차권은언제쓰나요"
        call.observer.observe(call,call.numbers.alternate,"노을주차권은언제쓰나요")
        self.assertFalse(c.snapshot(pid)[1].learning)
        call.numbers.alternate="노을주차권 말이에요"
        call.observer.observe(call,"노을주차권말이에요","노을주차권말이에요")
        self.assertEqual(c.snapshot(pid)[1].learning,{"노을주차권":1})

    def test_speech_safety(self):
        from admin.policies.speech_learning import candidates
        for prefix in ("아니라","3일", "삼만원", "정정"):
            good=prefix+"폭설로취소됐어요"
            self.assertFalse(candidates(good.replace("폭설","복설"),good,good,["폭설"]))

    def test_snapshot_ui(self):
        pid,_=self.create("나","아침주차권")
        with patch.object(c.access,"identity",return_value=dict(id=1,system=True)):
            shown=c.dictionary.listing(pid)
        self.assertEqual(shown["speech"],c.snapshot(pid)[1].speech)

    def test_two_pass_request(self):
        for raw,alt in [("납부기안을 연장해 주세요","납부기한을 연장해 주세요"),
                        ("원하시는 납부를 정해","원하시는 납부일을 정해"),
                        ("상담원결해주세요","상담원연결해주세요")]:
            self.assertEqual(speech.select(raw,alt,{},True),alt)
            self.assertEqual(speech.select(raw,alt+" 말고",{},True),raw)
        self.assertEqual(speech.select("납부기안은 3일","납부기한은 5일",{},True),"납부기안은 3일")

    def test_payment_confusions(self):
        self.assertEqual(speech.select("약과에잔금납부방법이어떻게되나요","약관에 잔금 납부",{"약관":"업종 기본"},True),"약관에잔금납부방법이어떻게되나요")
        for raw,alt in [("계약금1급가능","계약금환급가능"),("전금을납부","잔금을납부")]:
            self.assertEqual(speech.select(raw,alt,{"약관":"업종 기본"},True),alt)
        self.assertEqual(speech.select("계약금1급가능","계약금1급가능",{},True),"계약금1급가능")

    def test_terms_and_numbers(self):
        self.assertEqual(speech.select("최저임새인원이몇명인가요","최저행사인원이 몇 명인가요",{"최저행사인원":"정책 문서"},False),"최저행사인원이몇명인가요")
        words={"노을주차권":"정책 문서"}
        self.assertEqual(speech.select("노울주차권이 있나요","노을주차권이 있나요",words,False),"노을주차권이 있나요")
        self.assertEqual(speech.select("노울주차권이 3만원","노을주차권이 5만원",words,False),"노울주차권이 3만원")
        self.assertEqual(speech.select("노울주차권이 있나요","노을주차권이 있나요",{},False),"노울주차권이 있나요")
        self.assertFalse(speech.clean("연락처 010"))
        self.assertFalse(speech.clean("가격 :9.0"))
