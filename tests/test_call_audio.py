import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from labs.app import Call
from labs.booking import BookingStore, Reply
from voice.stt.voice import FRAME_BYTES, Recognition


class Connection:
    def __init__(self):
        self.events = []

    async def send_json(self, event):
        self.events.append(event)


class CallAudioTest(IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.socket = Connection()
        self.call = Call(self.socket, None, BookingStore(Path(folder.name) / "calls.sqlite"), False)

    async def feed(self, kind, value):
        self.call.listener = SimpleNamespace(push=lambda _: (kind, value))
        await self.call.frame(bytes(FRAME_BYTES))

    async def test_empty_audio_during_playback_does_not_interrupt_or_repeat(self):
        self.call.bot_text = "안녕하세요. 온결 헤어입니다."
        self.call.playing = True
        await self.feed("speech_start", None)
        await self.feed("transcript", Recognition("", b"", 6))
        self.assertFalse(any(event["type"] in {"interrupt", "reply"} for event in self.socket.events))

    async def test_recognized_booking_correction_interrupts_playback(self):
        self.call.bot_text = "내일 세 시에 커트 가능해요. 예약해 드릴까요?"
        self.call.playing = True
        await self.feed("speech_start", None)
        await self.feed("partial", "아, 모레로 바꿔 주세요")
        self.assertTrue(any(event["type"] == "interrupt" for event in self.socket.events))

    async def test_unusable_transcript_uses_second_recognizer(self):
        class Fallback:
            def transcribe(self, pcm):
                return "내일 오후 세 시에 커트 돼요?"

            def speak(self, text):
                return ""

        self.call.voice = Fallback()
        await self.feed("speech_start", None)
        await self.feed("transcript", Recognition("왜냐고", b"pcm", 65))
        responses = [event for event in self.socket.events if event["type"] == "reply"]
        self.assertIsNotNone(responses[-1]["proposal"])
        self.assertEqual(responses[-1]["proposal"]["starts_at"][11:16], "15:00")

    async def test_ambiguous_confirmation_and_next_day_during_voice_reply(self):
        from datetime import datetime
        from labs.booking import SEOUL
        call = self.call
        call.conversation.now = lambda: datetime(2026, 12, 11, 10, tzinfo=SEOUL)
        call.conversation.reply("12월 13일 오후 한 시")
        call.voice = SimpleNamespace(speak=lambda _: "", transcribe=Mock())
        call.playing = call.spoke_over_bot = True
        await call.accept_recognition(Recognition("아 네, 선생님?", b"", 30))
        await call.accept_recognition(Recognition("아 다음 날로 예약을 해.", b"", 45))
        replies = [event for event in self.socket.events if event["type"] == "reply"]
        self.assertEqual([event["intent"] for event in replies], ["clarify_confirmation", "change_date"])
        self.assertIn("12-14T13:00", replies[-1]["proposal"]["starts_at"])
        self.assertEqual(call.conversation.store.list(), [])
        await call.accept_recognition(Recognition("네, 예약해 주세요.", b"", 30))
        self.assertEqual(len(call.conversation.store.list()), 1)
        self.assertIn("12-14T13:00", call.conversation.store.list()[0]["starts_at"])
        call.voice.transcribe.assert_not_called()

    async def test_assistant_echo_does_not_look_like_a_second_booking(self):
        self.call.bot_text = "내일 오후 세 시에 커트 가능해요."
        self.call.playing = True
        await self.feed("speech_start", None)
        await self.feed("partial", "오후 세 시에 커트 가능해요")
        await self.feed("transcript", Recognition("오후 세 시에 커트 가능해요", b"", 65))
        self.assertFalse(any(event["type"] in {"interrupt", "reply"} for event in self.socket.events))

    async def test_unheard_input_disarms_earlier_proposal_without_speaking(self):
        proposed = self.call.conversation.reply("내일 오후 세 시에 커트 돼요")
        self.assertIsNotNone(proposed.proposal)
        await self.feed("speech_start", None)
        await self.feed("transcript", Recognition("왜냐고", b"", 10))
        self.assertIsNone(self.call.conversation.pending)
        self.assertTrue(any(event["type"] == "unheard" for event in self.socket.events))
        self.assertFalse(any(event["type"] == "reply" for event in self.socket.events))

    async def test_first_grounded_audio_is_sent_before_second_sentence_is_ready(self):
        release = Event()
        audio_sent = asyncio.Event()
        source = {"page": 2, "label": "제9조", "quote": "여행출발 전일까지"}
        self.call.voice = SimpleNamespace(speak=lambda text: f"wav:{text}")
        self.call.conversation.history = []

        def stream(question, stopped):
            yield Reply("출발 전날까지 내시면 돼요.", sources=(source,))
            release.wait(3)
            yield Reply("계좌이체도 가능해요.", sources=(source,))

        self.call.conversation.stream_replies = stream
        original_send = self.socket.send_json

        async def capture(event):
            await original_send(event)
            if event["type"] == "audio":
                audio_sent.set()

        self.socket.send_json = capture
        task = asyncio.create_task(self.call.stream_policy("잔금은 언제까지 내나요?"))
        try:
            await asyncio.wait_for(audio_sent.wait(), 1)
            replies = [event for event in self.socket.events if event["type"] == "reply"]
            self.assertEqual([event["text"] for event in replies], ["출발 전날까지 내시면 돼요."])
            self.assertEqual(replies[0]["sources"][0]["page"], 2)
            self.assertFalse(task.done())
        finally:
            release.set()
            await task

    async def test_policy_generation_does_not_block_audio_receive_loop(self):
        started, release = Event(), Event()
        def slow_reply(text):
            started.set()
            release.wait(3)
            return Reply("약관을 확인했어요.")

        data = asyncio.Queue()
        self.socket.receive = data.get
        call = self.call
        call.policy_mode = True
        call.conversation.reply = slow_reply
        runner = asyncio.create_task(call.run())
        try:
            await data.put({"type": "websocket.receive", "text": "어떤 조건이 적용되나요?"})
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            await data.put({"type": "websocket.disconnect"})
            await asyncio.wait_for(runner, 1)
            self.assertTrue(any(event["type"] == "searching" for event in self.socket.events))
        finally:
            release.set()

    async def test_slow_answer_does_not_synthesize_uncached_notice(self):
        release = Event()
        self.call.voice = SimpleNamespace(speak=Mock(return_value="audio"), reference=None)
        self.call.conversation.history = []

        def stream(question, stopped):
            release.wait(3)
            yield Reply("확인한 답변입니다.")

        self.call.conversation.stream_replies = stream
        task = asyncio.create_task(self.call.stream_policy("질문"))
        try:
            await asyncio.sleep(1.3)
            self.call.voice.speak.assert_not_called()
            release.set()
            await asyncio.wait_for(task, 2)
            self.call.voice.speak.assert_called_once_with("확인한 답변입니다.")
        finally:
            release.set()

    async def test_travel_uses_clear_first_pass_without_the_cost_of_whisper(self):
        transcribe = Mock(return_value="여행 장끔이 언제까지예요?")
        self.call.voice = SimpleNamespace(transcribe=transcribe)
        self.call.policy_mode = True
        self.call.utterance = AsyncMock()
        await self.call.accept_recognition(Recognition("여행 잔금은 언제까지 내요?", b"pcm", 80))
        transcribe.assert_not_called()
        text, information = self.call.utterance.await_args.args
        self.assertEqual(text, "여행 잔금은 언제까지 내요?")
        self.assertFalse(information["rechecked"])

    async def test_travel_rechecks_snow_variant_with_hints_and_preserves_both_results(self):
        transcribe = Mock(return_value="지금 폭설이 와서 여행을 취소해야 해요?")
        self.call.voice = SimpleNamespace(transcribe=transcribe)
        self.call.policy_mode = True
        self.call.utterance = AsyncMock()
        await self.call.accept_recognition(Recognition("지금 폭소링 여행을 취소해야 해요?", b"pcm", 80))
        self.assertIn("폭설", transcribe.call_args.kwargs["hotwords"])
        text, information = self.call.utterance.await_args.args
        self.assertIn("폭설", text)
        self.assertIn("폭소링", information["zipformer"])
        self.assertEqual(information["whisper"], text)

    async def test_travel_redecodes_full_utterance_before_whisper(self):
        for first, recovered in (
            ("여행", "여행 잔금은 언제까지 내면 돼요?"),
            ("혹솔이 오는 게 여행 출발은 어떻게 돼요?", "지금 폭설이 오는데 여행 출발은 어떻게 돼요?"),
        ):
            transcribe = Mock()
            self.call.voice = SimpleNamespace(transcribe=transcribe)
            self.call.policy_mode = self.call.zipformer_hints = True
            self.call.retry_recognizer = object()
            self.call.utterance = AsyncMock()
            with patch("voice.stt.voice.replay_complete_zipformer", return_value=recovered) as retry:
                await self.call.accept_recognition(Recognition(first, b"pcm", 80))
            retry.assert_called_once_with(self.call.retry_recognizer, b"pcm")
            transcribe.assert_not_called()
            text, information = self.call.utterance.await_args.args
            self.assertEqual(text, recovered)
            self.assertEqual(information["zipformer"], first)
            self.assertEqual(information["zipformer_retry"], recovered)
            self.assertFalse(information["rechecked"])

    async def test_distinct_utterances_can_share_a_playback_turn(self):
        self.call.measurement = "mic-test"
        self.call.log_measurement = Mock()
        for name in ("여행 잔금", "폭설"):
            await self.call.event("transcript", text=name, recognition={"speech_end_ms": 20.0})
        for number in (1, 2):
            await self.call.collect_playback("latency:" + json.dumps({
                "turn": 0, "utterance": number, "phase": "answer_audio", "elapsed_ms": 150.0,
            }))
        records = [args[2]["utterance"] for args, _ in self.call.log_measurement.call_args_list]
        self.assertEqual(records, [1, 2, 1, 2])

    async def test_travel_voice_mode_selects_the_hinted_zipformer(self):
        ordinary, hinted = object(), object()
        voice = SimpleNamespace(asr=ordinary, travel_asr=hinted)
        call = Call(self.socket, voice, self.call.conversation.store, True, policy=(None, None))
        self.assertIs(call.listener.model, hinted)
        self.assertTrue(call.zipformer_hints)
        salon = Call(self.socket, voice, self.call.conversation.store, True)
        self.assertIs(salon.listener.model, ordinary)
        self.assertFalse(salon.zipformer_hints)

    async def test_microphone_measurements_keep_preview_and_actual_answer_separate(self):
        self.call.measurement = "mic-test"
        log = Path(self.call.conversation.store.path).with_name("timings.jsonl")
        with patch("labs.app.MIC_LATENCY_LOG", log):
            await self.call.event("transcript", text="여행 잔금", recognition={
                "speech_end_ms": 2450.0, "zipformer": "여행 잔금", "whisper": None, "rechecked": False,
            })
            await self.call.collect_playback('latency:{"turn":0,"phase":"preview_audio","elapsed_ms":1800.5}')
            await self.call.collect_playback('latency:{"turn":0,"phase":"answer_audio","elapsed_ms":9100.2}')
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([event["phase"] for event in events], ["transcript", "preview_audio", "answer_audio"])
        self.assertEqual(events[-1]["elapsed_ms"], 9100.2)
