import unittest
import base64
from unittest.mock import patch, AsyncMock
import numpy as np
from core.consultation.project_calls import ProjectStream
from admin.policies.policy_center import DEFAULT_PROFILE
from admin.monitoring.stream_calls import voice


class ProjectVoice(unittest.IsolatedAsyncioTestCase):
    async def test_generated(self):
        p=dict(id=2,category="여행사",profile=DEFAULT_PROFILE,revision=7,greeting="안녕하세요.")
        ws=AsyncMock()
        cfg=dict(projectId=2,revision=7,question="",limit=0,autonomous=True,mode="auto",fixedFirst=True)
        with patch("admin.policies.policy_center.snapshot",return_value=(p,[dict(kind="요금",text="요금입니다.")])):
            session=ProjectStream(ws,cfg)
        session.reasoner=object()
        with patch("core.consultation.project_calls.opening_question",return_value="언제 출발하나요?") as model, patch("core.consultation.project_calls.voice",side_effect=[ValueError(),b"voice"]) as tts:
            await session.reply(1,0,1)
            model.assert_called_once()
            self.assertFalse(session.dialogue.fixed)
            self.assertEqual([x.args[2] for x in tts.call_args_list],[5,8])
            event=ws.send_json.await_args_list[0].args[0]
            self.assertEqual(event["text"],"언제 출발하나요?")
            self.assertEqual(base64.b64decode(event["audio"]),b"voice")
            self.assertFalse(session.turns[1]["result"])

    def test_handoff_silence(self):
        from admin.monitoring.parking_live import trim_handoff
        pcm=np.zeros(3000,dtype="<i2")
        pcm[1000:2000]=-32768
        lead=trim_handoff(pcm,1000,leading=True)
        tail=trim_handoff(pcm,1000,leading=False)
        self.assertEqual(len(lead),2140)
        self.assertEqual(len(tail),2210)
        for clip in (lead,tail):
            self.assertEqual(np.count_nonzero(clip),1000)
        for leading in (True,False):
            self.assertEqual(len(trim_handoff(pcm[:20],1000,leading=leading)),20)
            self.assertEqual(len(trim_handoff(pcm[950:2050],1000,leading=leading)),1100)

    def test_feedback_is_not_an_asr_input(self):
        from admin.monitoring.parking_live import natural_audio, spoken_parts
        from types import SimpleNamespace
        from time import perf_counter
        call=SimpleNamespace(result="ok",memory=SimpleNamespace(current=""),p={"profile":{"closing":"감사합니다."}})
        def synth(text,steps,listener=False):
            return np.full(800,3500 if listener else 1000,dtype="<i2")
        packets=[]
        line="여행 요금의 3.5퍼센트입니다. 자세한 내용은 담당자에게 문의해 주세요. 감사합니다."
        parts,ending=spoken_parts(line,"감사합니다.")
        self.assertEqual(len(parts),2)
        self.assertIn("3.5",parts[0])
        playback,recognition,timing=natural_audio(call,line,0,synth,len,1000,packets.append,perf_counter())
        self.assertEqual(timing["feedback"],"아, 네.")
        recognition=np.concatenate(recognition)
        self.assertEqual(len(playback)-len(recognition),800)
        self.assertEqual(max(recognition),1000)
        self.assertGreater(max(playback),1000)
        self.assertFalse(packets[0]["continuation"])
        self.assertTrue(all(p["continuation"] for p in packets[1:]))

    def test_signal(self):
        from unittest.mock import Mock
        synth=Mock(sample_rate=24000)
        with patch("admin.monitoring.compare_calls.synthesizer",return_value=(synth,[1,2,3])):
            for raw in (np.zeros(2000),np.full(2400,np.nan)):
                synth.synthesize.return_value=(raw,0)
                with self.assertRaises(ValueError):
                    voice("테스트",1,5,"M1")
            synth.synthesize.return_value=(np.sin(np.arange(2000)/8)*2,0)
            samples=np.frombuffer(voice("테스트",1,5,"M1"),dtype="<i2")
            self.assertLess(np.max(abs(samples)),31000)
            self.assertEqual((samples[0],samples[-1]),(0,0))
