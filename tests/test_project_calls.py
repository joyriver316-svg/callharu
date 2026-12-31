import unittest
from unittest.mock import patch, AsyncMock
from admin.policies.policy_center import DEFAULT_PROFILE
from core.consultation.project_calls import Dialogue, LabError, validate

class Projects(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.p=dict(id=1,category="주차장",revision=7,greeting="주차장입니다.",
                    profile=dict(DEFAULT_PROFILE,voice="M1",tone="해요체",speed=.86))
        refs=[dict(kind="요금",text="기본 요금 천 원입니다.",place="1행")]
        snap=patch("admin.policies.policy_center.snapshot",return_value=(self.p,refs))
        snap.start()
        self.addCleanup(snap.stop)
        self.cfg=dict(projectId=1,revision=7,limit=0,question="기본 요금은?",fixedFirst=True)

    def test_invalid(self):
        for bad in [dict(revision=6),dict(projectId=True),dict(limit=True),dict(native=1)]:
            with self.assertRaises(LabError):
                validate(dict(self.cfg,**bad))

    async def test_parallel_opening(self):
        import asyncio,json
        from types import SimpleNamespace
        from admin.monitoring.compare_calls import local
        ws=AsyncMock()
        ws.cookies={}
        ws.app.state.reasoner=asyncio.create_task(asyncio.sleep(0,result=object()))
        socket=AsyncMock()
        socket.__aenter__.return_value=socket
        socket.recv.side_effect=[json.dumps(x) for x in [
            dict(role=0,result="",ms=50),dict(type="previewAudio",role=1),
            dict(role=1,result="",first_ms=12,ms=28)]]
        dispatched=asyncio.Event()
        async def send(data):
            if 'opening' in json.loads(data):dispatched.set()
        socket.send.side_effect=send
        caller=validate(dict(self.cfg,autonomous=True,question="고객 AI 자동 질문"))
        with patch("admin.monitoring.compare_calls.connect",return_value=socket),patch("core.consultation.project_calls.opening_question",return_value="주차 비용이 얼마인가요?") as model:
            turns=local(self.cfg,meter=SimpleNamespace(ws=ws),caller=caller)
            self.assertEqual((await anext(turns))["role"],0)
            await asyncio.wait_for(dispatched.wait(),2)
            ws.send_json.assert_not_awaited()
            event=await anext(turns)
            self.assertEqual(event["synthesis_ready_ms"],12)
            self.assertIn("opening_ms",event)
            ws.send_json.assert_awaited_once()
            model.assert_called_once()
            await turns.aclose()

    async def test_policy(self):
        for engine in ["auto","openai","hybrid"]:
            session=Dialogue(self.cfg,engine,None)
            session.cloud=AsyncMock(return_value=(b"bad","무료입니다.",None,20,{}))
            meta,pcm=await session.prepare(0,1,2,b"",None,heard="오인식")
            self.assertFalse(pcm)
            self.assertEqual(meta["voice"],"M1")
            self.assertEqual(meta["speed"],.86)
            self.assertIn("천 원",meta["text"])
            self.assertIn("알려 드릴게요",meta["text"])
            self.assertEqual(bool(meta["fallback"]),engine!="auto")
            self.assertEqual(meta["input_asr"],"오인식")

    async def test_native(self):
        s=Dialogue(dict(self.cfg,native=True),"openai",None)
        s.cloud=AsyncMock(return_value=(b"pcm",self.p["greeting"],1,10,{}))
        m,pcm=await s.prepare(0,0,0,b"",None)
        self.assertEqual((m["voice"],pcm),("cedar",b"pcm"))

    async def test_escalation(self):
        self.p["profile"].update(permissions=[],strength="단호")
        s=Dialogue(dict(self.cfg,fixedFirst=False),"auto",None)
        s.cloud=AsyncMock(side_effect=OSError())
        m,pcm=await s.prepare(0,1,2,b"",None,heard="이번만 예외로 해주세요")
        self.assertTrue(m["result"])
        self.assertFalse(m["evidence"])
        self.assertIn("직원",m["text"])
        self.assertIn("복귀",m["fallback"])

