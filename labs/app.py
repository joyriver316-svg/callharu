from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit
import asyncio
import base64
import json
import math
import struct
from uuid import uuid4
import logging
from typing import Literal
import os
import re
from voice.tts import naver_voice
from labs import naver_stt
from time import perf_counter

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from pypdf.errors import PdfReadError
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from labs.diagnostics import ServerEvents, append as append_log, lookups, recent
from labs.document_library import DocumentLibrary, MAX_PDF_BYTES
from labs.booking import BookingStore, Conversation, GREETING, Reply, normalize
from labs.policy import (
    DOCUMENT, FILENAME, GREETING as POLICY_GREETING, Embedder, PolicyGenerator,
    PolicyIndex, TravelPolicy, registered_document,
)
from shared.setup_policy import EMBED_PATH, LocalModel
from shared.setup_models import ASR_PATH, TTS_PATH, WHISPER_PATH

from voice.stt.travel_stt import choose_travel_transcript, needs_zip_retry, prefer_first_pass, travel_hotwords, verified_zip_retry

ROOT = Path(__file__).resolve().parents[1]
LOGGER = logging.getLogger("uvicorn.error")
MAX_CALL_SECONDS = 300
POLICY_NOTICE = '약관을 확인해 볼게요.'
MIC_LATENCY_LOG = ROOT / 'data' / 'mic-latency.jsonl'
SERVER_EVENTS_LOG = ROOT / 'data' / 'server-events.jsonl'


@asynccontextmanager
async def lifespan(app):
    db = Path(os.environ.get("CALLBOT_DB", str(ROOT / "data" / "bookings.sqlite")))
    db.parent.mkdir(parents=True, exist_ok=True)
    SERVER_EVENTS_LOG.parent.mkdir(parents=True, exist_ok=True)
    events = ServerEvents(SERVER_EVENTS_LOG)
    observed = (LOGGER, logging.getLogger("policy"), logging.getLogger("voice"))
    for logger in observed:
        logger.setLevel(logging.INFO)
        logger.addHandler(events)
    LOGGER.info("Local server configuration is loading")
    app.state.store = BookingStore(db)
    app.state.voice = None
    app.state.policy = None
    policy_model = None
    app.state.generator = None
    app.state.policy_model_name = None
    embed = None
    try:
        if EMBED_PATH.is_dir():
            embed = await asyncio.to_thread(Embedder, EMBED_PATH)
        if registered_document() and embed:
            index = await asyncio.to_thread(
                PolicyIndex, DOCUMENT, embed, use_ontology=os.environ.get("CALLBOT_BASELINE") != "1",
            )
        else:
            index = None
        policy_model = await asyncio.to_thread(LocalModel)
        app.state.generator = PolicyGenerator(policy_model.url, policy_model.token)
        app.state.policy_model_name = "Qwen3 4B" if os.environ.get("CALLBOT_POLICY_MODEL") == "large" else "Qwen3 1.7B"
        if index:
            app.state.policy = (index, app.state.generator)
    except Exception:
        LOGGER.exception("Local travel-policy search could not be initialized")
    app.state.documents = DocumentLibrary(
        Path(os.environ.get("CALLBOT_DOCUMENTS", str(ROOT / "data" / "documents"))),
        embed, app.state.policy[0] if app.state.policy else None,
    )
    app.state.policy_ready = bool(app.state.generator and app.state.documents.list())
    if ASR_PATH.is_dir() and TTS_PATH.is_dir() and (WHISPER_PATH / 'model.bin').is_file():
        try:
            from voice.stt.voice import Voice
            ontology = app.state.policy[0].ontology if app.state.policy else None
            voice = await asyncio.to_thread(Voice, policy_words=ontology.hotwords() if ontology else ())
            greeting = GREETING + (' ' + POLICY_GREETING + ' ' + POLICY_NOTICE if app.state.policy_ready else '')
            for phrase in sentences(greeting):
                await asyncio.to_thread(voice.speak, phrase)
            voice.notice_cache = {}
            for profile in (["reference"] if voice.reference else []) + ["F1"]:
                voice.notice_cache[(profile, 1.05)] = await asyncio.to_thread(voice.speak, POLICY_NOTICE, profile, 1.05)
            app.state.voice = voice
        except Exception:
            LOGGER.exception("Local voice initialization failed")
    if not app.state.voice:
        LOGGER.warning("Voice unavailable. Run setup_models.py before using voice mode.")
    LOGGER.info("Local models ready: document=%s voice=%s", bool(app.state.generator), bool(app.state.voice))
    try:
        yield
    finally:
        if policy_model:
            await asyncio.to_thread(policy_model.close)
        for logger in observed:
            logger.removeHandler(events)
        events.close()


app = FastAPI(lifespan=lifespan)


@app.get("/api/status")
def status():
    voice = app.state.voice
    return {
        "voice_ready": voice is not None, "policy_ready": app.state.policy_ready,
        "voice_profile": ("reference" if voice.reference else "preset") if voice else None,
        "zipformer_travel_hints": bool(voice and voice.asr is not voice.travel_asr),
        "voice_profiles": voice.profiles if voice else [],
        "language_model": app.state.policy_model_name,
        "naver_tts_configured": naver_voice.configured(),
        "naver_stt_configured": naver_stt.configured(),
    }


@app.get("/api/policy/document")
def policy_document():
    if not registered_document():
        raise HTTPException(status_code=404, detail="등록된 약관 파일을 찾을 수 없습니다.")
    return FileResponse(DOCUMENT, media_type="application/pdf", filename=FILENAME, content_disposition_type="inline")


@app.get("/api/policy/ontology")
def policy_ontology():
    policy = app.state.policy
    if not policy or not policy[0].ontology:
        raise HTTPException(status_code=404, detail="Policy ontology is unavailable")
    return policy[0].ontology.data()


class ConceptEdit(BaseModel):
    term: str = Field(max_length=100)
    aliases: list[str] = Field(max_length=30)


class RelationEdit(BaseModel):
    subject: str = Field(max_length=180)
    predicate: str = Field(max_length=100)
    object: str = Field(max_length=180)
    page: int | None = None


class DictionaryEdit(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    concepts: list[ConceptEdit] = Field(max_length=300)
    relations: list[RelationEdit] = Field(max_length=2000)


def same_origin(request):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
        raise HTTPException(403, "이 데모의 설정 페이지에서 요청해 주세요.")


@app.get("/api/documents")
def documents():
    return app.state.documents.list()


@app.post("/api/documents", status_code=201)
async def upload_document(request: Request, name: str):
    same_origin(request)
    data = bytearray()
    async for packet in request.stream():
        if len(data) + len(packet) > MAX_PDF_BYTES:
            raise HTTPException(413, "PDF는 20MB까지 등록할 수 있어요.")
        data.extend(packet)
    try:
        item = await asyncio.to_thread(app.state.documents.add, name, bytes(data))
    except (ValueError, PdfReadError, KeyError) as error:
        raise HTTPException(422, "텍스트를 읽을 수 있는 PDF인지 확인해 주세요. 스캔 이미지에는 OCR이 필요해요.") from error
    app.state.policy_ready = bool(app.state.generator)
    LOGGER.info("Local PDF registration completed")
    return item


@app.get("/api/documents/{doc_id}/pdf")
def document_file(doc_id: str):
    try:
        item = app.state.documents.document(doc_id)
    except KeyError as error:
        raise HTTPException(404, "등록된 PDF를 찾을 수 없어요.") from error
    return FileResponse(item["path"], media_type="application/pdf", filename=item["name"], content_disposition_type="inline")


@app.get("/api/documents/{doc_id}/dictionary")
def document_dictionary(doc_id: str):
    try:
        return app.state.documents.dictionary(doc_id)
    except KeyError as error:
        raise HTTPException(404, "등록된 PDF를 찾을 수 없어요.") from error


@app.put("/api/documents/{doc_id}/dictionary")
def save_dictionary(doc_id: str, changes: DictionaryEdit, request: Request):
    same_origin(request)
    try:
        return app.state.documents.save(doc_id, changes.model_dump())
    except KeyError as error:
        raise HTTPException(404, "등록된 PDF를 찾을 수 없어요.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error


def voice_preferences(voice, profile, speed):
    if profile and (not voice or profile not in voice.profiles):
        raise ValueError("사용할 수 있는 목소리를 선택해 주세요.")
    if not math.isfinite(speed) or not .7 <= speed <= 1.5:
        raise ValueError("음성 속도는 0.7배에서 1.5배까지 선택할 수 있어요.")
    return profile, speed


@app.get("/api/voice/preview")
async def voice_preview(profile: str = "", speed: float = 1.05, tts: str = "local"):
    voice = app.state.voice
    if not voice:
        raise HTTPException(503, "음성 모델을 사용할 수 없어요.")
    try:
        chosen, rate = voice_preferences(voice, profile or None, speed)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if tts not in ("local", "naver"):
        raise HTTPException(422, "알 수 없는 음성 합성 방식입니다.")
    if tts == "naver" and not naver_voice.configured():
        raise HTTPException(503, "네이버 TTS 인증키가 설정되지 않았습니다.")
    try:
        if tts == "naver":
            wav = await asyncio.to_thread(naver_voice.speak, "안녕하세요. 디피 콜입니다. 무엇을 도와드릴까요?", rate)
        else:
            wav = await asyncio.to_thread(voice.speak, "안녕하세요. 디피 콜입니다. 무엇을 도와드릴까요?", chosen, rate)
    except Exception:
        raise HTTPException(502, "음성 합성 요청에 실패했습니다. 서버 설정을 확인해 주세요.") from None
    return Response(base64.b64decode(wav), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.get("/api/settings/logs/lookup")
def lookup_logs(topic: Literal['travel', 'salon'] | None = None):
    return lookups(recent(MIC_LATENCY_LOG), topic=topic)


@app.get("/api/settings/logs/server")
def server_logs():
    return recent(SERVER_EVENTS_LOG, 120)[::-1]


@app.get("/api/bookings")
def bookings():
    return app.state.store.list()


def sentences(text):
    return re.split(r"(?<=[.!?])\s+", text)


class Call:
    def __init__(self, socket, voice, store, voice_mode, policy=None, measurement=None, *,
                 document=None, recognizers=None, profile=None, speed=1.05):
        self.socket = socket
        self.voice = voice if voice_mode else None
        self.policy_mode = policy is not None
        self.document = document
        self.profile = profile
        self.speed = speed
        self.measurement = measurement
        self.call_key = uuid4().hex[:12] if measurement else None
        self.measurement_turns = {}
        self.measurement_started = None
        self.measured_utterance = 0
        self.conversation = TravelPolicy(*policy) if policy else Conversation(store)
        self.turn = 0
        self.speaker = None
        self.policy_answer = None
        self.last_policy_notice = None
        self.listener = None
        self.playing = False
        self.spoke_over_bot = False
        self.bot_text = ''
        self.zipformer_hints = False
        if self.voice:
            from voice.stt.voice import Listener
            if recognizers:
                recognizer, self.retry_recognizer = recognizers
            else:
                recognizer = self.voice.travel_asr if self.policy_mode else self.voice.asr
                self.retry_recognizer = getattr(self.voice, "travel_retry_asr", None)
            self.zipformer_hints = recognizer is not self.voice.asr
            self.listener = Listener(recognizer)

    def synthesize(self, text):
        if getattr(self, "tts_provider", "local") == "naver":
            return naver_voice.speak(text, self.speed)
        if self.profile is None and self.speed == 1.05:
            return self.voice.speak(text)
        return self.voice.speak(text, self.profile, self.speed)

    def cached_policy_notice(self):
        if getattr(self, "tts_provider", "local") == "naver":
            return None
        profile = self.profile or ("reference" if getattr(self.voice, "reference", None) else "F1")
        return getattr(self.voice, "notice_cache", {}).get((profile, self.speed))

    async def event(self, kind, **data):
        if self.document and data.get("sources"):
            pdf = f"/api/documents/{self.document['id']}/pdf"
            data["sources"] = [{**source, "document": self.document["name"], "url": pdf} for source in data["sources"]]
        measurement = None
        if self.measurement:
            recognition = data.get("recognition") or {}
            if kind == "transcript" and (recognition.get("speech_end_ms") is not None or not self.voice):
                self.measured_utterance += 1
                self.measurement_turns[(self.turn, self.measured_utterance)] = set()
                self.measurement_started = perf_counter()
                measurement = ("transcript", {
                    "text": data["text"], "document": self.document["name"] if self.document else None,
                    "tts_provider": getattr(self, "tts_provider", "local"), **recognition,
                })
            elif (self.turn, self.measured_utterance) in self.measurement_turns:
                if kind == "reply":
                    measurement = ("reply", {
                        "text": data["text"],
                        "sources": [{key: source[key] for key in ("page", "label", "url") if key in source}
                                    for source in data.get("sources", ())],
                        "server_reply_ms": round((perf_counter() - self.measurement_started) * 1000, 1),
                        **({key: data[key] for key in ("intent", "proposal", "booking") if data.get(key)}
                           if not self.policy_mode else {}),
                    })
                elif kind == "unheard":
                    measurement = ("unheard", {"text": data["text"]})
                elif kind == "audio" and not data.get("preview") and "synthesis_ms" in data:
                    measurement = ("audio_sent", {"synthesis_ms": data["synthesis_ms"]})
            if measurement:
                data["utterance"] = self.measured_utterance
        await self.socket.send_json({"type": kind, "turn": self.turn, **data})
        if measurement:
            phase, details = measurement
            await asyncio.to_thread(self.log_measurement, self.turn, phase, {
                "utterance": data["utterance"], **details,
            })

    def log_measurement(self, turn, phase, details):
        entry = {
            "run": self.measurement, "call": self.call_key, "turn": turn, "phase": phase,
            "topic": "travel" if self.policy_mode else "salon",
            "utc": datetime.now(timezone.utc).isoformat(), **details,
        }
        append_log(MIC_LATENCY_LOG, entry)

    async def collect_playback(self, message):
        try:
            record = json.loads(message.removeprefix("latency:"))
            turn, phase, delay = record["turn"], record["phase"], record["elapsed_ms"]
            utterance = record.get("utterance", self.measured_utterance)
            if not isinstance(turn, int) or not isinstance(utterance, int) or not isinstance(delay, (float, int)) or not math.isfinite(delay):
                return
        except (ValueError, TypeError, KeyError):
            return
        if phase not in ("answer_audio", "preview_audio", "stt_received", "reply_received", "wav_received") or not 0 <= delay <= 150_000:
            return
        seen = self.measurement_turns.get((turn, utterance))
        if seen is not None and phase not in seen:
            seen.add(phase)
            await asyncio.to_thread(self.log_measurement, turn, phase, {"utterance": utterance, "elapsed_ms": round(delay, 1)})

    async def interrupt(self):
        if self.policy_answer and not self.policy_answer.done() and self.playing:
            self.policy_answer.cancel()
            await asyncio.gather(self.policy_answer, return_exceptions=True)
        self.turn += 1
        self.playing = False
        if self.speaker:
            self.speaker.cancel()
            with suppress(asyncio.CancelledError):
                await self.speaker
            self.speaker = None
        await self.event("interrupt")

    async def say(self, reply):
        await self.event(
            "reply", text=reply.text, proposal=reply.proposal, booking=reply.booking, sources=reply.sources,
            intent=reply.intent,
        )
        if self.voice:
            self.playing = True
            self.bot_text = reply.text
            self.speaker = asyncio.create_task(self.send_audio(reply.text))

    async def send_phrase(self, phrase):
        started = perf_counter()
        wav = await asyncio.to_thread(self.synthesize, phrase)
        timing = {"synthesis_ms": round((perf_counter() - started) * 1000, 1)} if self.measurement else {}
        await self.event("audio", wav=wav, **timing)

    async def send_audio(self, text):
        try:
            for phrase in sentences(text):
                await self.send_phrase(phrase)
            await self.event("audio_end")
        except (RuntimeError, WebSocketDisconnect, OSError):
            LOGGER.warning("Voice playback could not be delivered", exc_info=True)
            with suppress(RuntimeError, WebSocketDisconnect, OSError):
                await self.event("voice_error", text="음성 재생에 문제가 생겼어요. 화면의 답변을 확인해 주세요.")
        except Exception:
            LOGGER.exception("Voice synthesis failed")
            with suppress(RuntimeError, WebSocketDisconnect, OSError):
                await self.event("voice_error", text="음성 재생에 문제가 생겼어요. 화면의 답변을 확인해 주세요.")

    async def utterance(self, text, recognition=None):
        await self.event("transcript", text=text, recognition=recognition)
        if self.policy_mode:
            await self.event("searching")
            self.policy_answer = asyncio.create_task(self.answer_policy(text))
        else:
            await self.say(self.conversation.reply(text))

    async def stream_policy(self, question):
        stopped = Event()
        replies = self.conversation.stream_replies(question, stopped)
        pending = asyncio.create_task(asyncio.to_thread(next, replies, None))
        spoken = []
        try:
            loop = asyncio.get_running_loop()
            if self.last_policy_notice is None or loop.time() - self.last_policy_notice >= 20:
                done, _ = await asyncio.wait((pending,), timeout=1.2)
                if not done:
                    notice = self.cached_policy_notice()
                    if notice and not pending.done():
                        self.last_policy_notice = loop.time()
                        await self.event("audio", wav=notice, preview=True)
            while (reply := await pending) is not None:
                pending = asyncio.create_task(asyncio.to_thread(next, replies, None))
                spoken.append(reply.text)
                self.playing = True
                self.bot_text = " ".join(spoken)
                await self.event("reply", text=reply.text, sources=reply.sources)
                for phrase in sentences(reply.text):
                    await self.send_phrase(phrase)
            self.conversation.history.append((question, " ".join(spoken)))
            await self.event("audio_end")
        except (RuntimeError, WebSocketDisconnect, OSError):
            LOGGER.debug("Policy stream could not be delivered", exc_info=True)
        except Exception:
            LOGGER.exception("Policy voice streaming failed")
            with suppress(RuntimeError, WebSocketDisconnect, OSError):
                await self.event("voice_error", text="음성 재생에 문제가 생겼어요.")
        finally:
            stopped.set()
            if not pending.done():
                pending.cancel()

    async def answer_policy(self, text):
        if self.voice and isinstance(self.conversation, TravelPolicy) and self.conversation.index.ontology:
            await self.stream_policy(text)
            return
        pending = asyncio.create_task(asyncio.to_thread(self.conversation.reply, text))
        try:
            loop = asyncio.get_running_loop()
            if self.voice and (self.last_policy_notice is None or loop.time() - self.last_policy_notice >= 20):
                done, _ = await asyncio.wait((pending,), timeout=1.2)
                if not done:
                    notice = self.cached_policy_notice()
                    if notice and not pending.done():
                        self.last_policy_notice = loop.time()
                        await self.event("audio", wav=notice, preview=True)
            await self.say(await pending)
        except (RuntimeError, WebSocketDisconnect, OSError):
            LOGGER.debug("Policy reply could not be sent to a closed connection", exc_info=True)
        finally:
            if not pending.done():
                pending.cancel()

    def is_echo(self, text):
        words = normalize(text)
        playback = normalize(self.bot_text)
        return self.spoke_over_bot and len(words) >= 3 and words in playback

    async def accept_recognition(self, result):
        first = result.text
        if self.is_echo(first):
            return
        initial = first
        if getattr(self, "stt_provider", "local") == "naver":
            started = perf_counter()
            stream, self.naver_stream = self.naver_stream, None
            try:
                text = await asyncio.to_thread(stream.finish)
                if not text:
                    raise ValueError("empty recognition")
            except Exception:
                await self.event("voice_error", text="네이버 음성 인식에 실패했어요. 연결을 확인해 주세요.")
                return
            recognition = {"zipformer": initial, "naver": text, "stt_provider": "naver",
                           "naver_stt_ms": round((perf_counter()-started)*1000, 1),
                           "speech_end_ms": result.speech_end_ms, "endpoint_ms": result.endpoint_ms}
            await self.event("stt_connected")
            if self.playing:
                await self.interrupt()
            await self.utterance(text, recognition)
            return
        zip_retry = zip_candidate = None
        zip_retry_ms = whisper_ms = 0.0
        if self.policy_mode and self.zipformer_hints and self.retry_recognizer and needs_zip_retry(first):
            from voice.stt.voice import replay_complete_zipformer

            started = perf_counter()
            zip_candidate = await asyncio.to_thread(replay_complete_zipformer, self.retry_recognizer, result.pcm)
            zip_retry_ms = (perf_counter() - started) * 1000
            zip_retry = verified_zip_retry(first, zip_candidate)
            if zip_retry:
                first = zip_retry
        text = first
        second_pass = ""
        recognition = None
        travel_lexicon = self.policy_mode and (not self.document or self.document["id"] == "nol")
        recheck = not prefer_first_pass(first) if travel_lexicon else not self.conversation.can_handle(first)
        whisper_called = bool(self.voice and result.voiced_frames >= 18 and recheck)
        if whisper_called:
            started = perf_counter()
            try:
                options = {"hotwords": travel_hotwords(first)} if travel_lexicon else {}
                candidate = await asyncio.to_thread(self.voice.transcribe, result.pcm, **options)
                if candidate and not self.is_echo(candidate):
                    second_pass = candidate
            except Exception:
                LOGGER.exception("Second-pass speech recognition failed")
            finally:
                whisper_ms = (perf_counter() - started) * 1000
        recognition = {
            "zipformer": initial, "zipformer_hints": self.zipformer_hints,
            "zipformer_retry": zip_retry, "zipformer_candidate": zip_candidate,
            "whisper": second_pass or None, "rechecked": whisper_called,
        }
        if self.measurement:
            recognition.update(speech_end_ms=result.speech_end_ms,
                               endpoint_ms=result.endpoint_ms, zipformer_finalize_ms=result.finalize_ms,
                               zipformer_retry_ms=round(zip_retry_ms, 1), whisper_ms=round(whisper_ms, 1))
        if self.policy_mode:
            decision = choose_travel_transcript(first, second_pass) if travel_lexicon else None
            text = decision.text if decision else (second_pass or first)
            if decision and decision.question:
                if self.playing:
                    await self.interrupt()
                await self.event("transcript", text=text, recognition=recognition)
                await self.say(Reply(decision.question))
                return
        elif second_pass and (self.conversation.can_handle(second_pass) or not text):
            text = second_pass
        understood = self.conversation.can_handle(text)
        if self.spoke_over_bot and self.playing and not understood:
            return
        if not understood and not (self.policy_mode and text):
            had_proposal = self.conversation.pending is not None
            self.conversation.pending = None
            if text or self.measurement:
                await self.event("transcript", text=text, recognition=recognition)
            if text and had_proposal and result.voiced_frames >= 18 and not self.policy_mode:
                await self.say(Reply(
                    "예약을 확정할지 날짜를 바꿀지 확인해 주세요. 변경하실 날짜나 시간을 말씀해 주세요.",
                    intent="clarify_booking",
                ))
            else:
                await self.event("unheard", text="음성이 또렷하게 인식되지 않았어요. 마이크를 확인하고 다시 말씀해 주세요.")
            return
        if self.playing:
            await self.interrupt()
        await self.utterance(text, recognition)

    async def frame(self, frame):
        from voice.stt.voice import FRAME_BYTES

        capture_ms = None
        if self.measurement and len(frame) == FRAME_BYTES + 8:
            capture_ms = struct.unpack_from("<d", frame)[0]
            if not math.isfinite(capture_ms) or capture_ms < 0:
                return
            frame = frame[8:]
        if not self.listener or len(frame) != FRAME_BYTES:
            return
        if getattr(self, "naver_stream", None):
            self.naver_stream.feed(frame)
        if capture_ms is None:
            result = await asyncio.to_thread(self.listener.push, frame)
        else:
            result = await asyncio.to_thread(self.listener.push, frame, capture_ms)
        if result is None:
            return
        kind, value = result
        if kind == "speech_start":
            if getattr(self, "stt_provider", "local") == "naver":
                self.naver_stream = naver_stt.SpeechStream()
                self.naver_stream.feed(bytes(self.listener.pcm))
            self.spoke_over_bot = self.playing
            if not self.playing:
                await self.interrupt()
                await self.event("listening")
        elif kind == "transcript":
            await self.accept_recognition(value)
        elif not self.is_echo(value):
            if self.playing and self.conversation.can_handle(value):
                await self.interrupt()
                await self.event("listening")
            if not self.playing:
                await self.event("partial", text=value)

    async def run(self):
        await self.event("ready", voice=self.voice is not None)
        welcome = POLICY_GREETING if self.policy_mode else GREETING
        if self.document and self.document["id"] != "nol":
            welcome = "안녕하세요. 선택한 문서를 바탕으로 질문에 답해 드릴게요."
        await self.say(Reply(welcome))
        try:
            async with asyncio.timeout(MAX_CALL_SECONDS):
                while True:
                    packet = await self.socket.receive()
                    if packet["type"] == "websocket.disconnect":
                        return
                    message = packet.get("text") or ""
                    if self.measurement and message.startswith("latency:"):
                        await self.collect_playback(message)
                        continue
                    if self.policy_answer and not self.policy_answer.done() and not (self.voice and self.playing):
                        continue
                    if packet.get("bytes") is not None:
                        await self.frame(packet["bytes"])
                    elif text := packet.get("text"):
                        if self.voice:
                            if text == f"playback_ended:{self.turn}":
                                self.playing = False
                            continue
                        if len(text) > 300 or not text.strip():
                            continue
                        await self.interrupt()
                        await self.utterance(text.strip())
        except TimeoutError:
            await self.event("ended", text="체험 시간이 끝났어요.")
            await self.socket.close()
        finally:
            if getattr(self, "naver_stream", None):
                self.naver_stream.close()
            if self.policy_answer:
                self.policy_answer.cancel()
                with suppress(asyncio.CancelledError):
                    await self.policy_answer
            if self.speaker:
                self.speaker.cancel()
                with suppress(asyncio.CancelledError):
                    await self.speaker


@app.websocket("/ws")
async def websocket(socket: WebSocket):
    origin = socket.headers.get("origin")
    if origin and urlsplit(origin).netloc.lower() != socket.headers.get("host", "").lower():
        await socket.close(code=1008)
        return
    await socket.accept()
    voice_mode = socket.query_params.get("mode") != "text"
    if voice_mode and not app.state.voice:
        await socket.send_json({"type": "error", "text": "로컬 음성 모델을 불러오지 못했어요. README의 설치 단계를 확인해 주세요."})
        await socket.close()
        return
    policy_mode = socket.query_params.get("topic") == "travel"
    if policy_mode and not app.state.policy_ready:
        await socket.send_json({"type": "error", "text": "국내여행 약관 검색을 시작하지 못했어요. 약관 파일과 로컬 모델 설치를 확인해 주세요."})
        await socket.close()
        return
    measure = socket.query_params.get("measure", "")
    measurement = None if voice_mode else "text-lookup"
    if voice_mode and re.fullmatch(r"[a-z0-9-]{5,40}", measure):
        measurement = measure
    policy = document = recognizers = None
    try:
        if policy_mode:
            doc_id = socket.query_params.get("document") or ("nol" if app.state.policy else app.state.documents.list()[0]["id"])
            document = app.state.documents.document(doc_id)
            index = await asyncio.to_thread(app.state.documents.index, doc_id)
            policy = (index, app.state.generator)
            if voice_mode and index.ontology and (doc_id != "nol" or getattr(index.ontology, "edited", False)):
                recognizers = await asyncio.to_thread(app.state.voice.document_recognizers, index.ontology.hotwords(), doc_id == "nol")
        profile, speed = voice_preferences(app.state.voice, socket.query_params.get("profile"), float(socket.query_params.get("speed", "1.05")))
    except (KeyError, IndexError, ValueError, PdfReadError):
        await socket.send_json({"type": "error", "text": "선택한 문서 또는 목소리를 열지 못했어요. 설정을 확인해 주세요."})
        await socket.close()
        return
    call = Call(socket, app.state.voice, app.state.store, voice_mode, policy, measurement,
                document=document, recognizers=recognizers, profile=profile, speed=speed)
    tts_provider = socket.query_params.get("tts", "local")
    if tts_provider not in ("local", "naver") or (tts_provider == "naver" and not naver_voice.configured()):
        await socket.send_json({"type": "error", "text": "네이버 TTS 설정을 확인해 주세요."})
        await socket.close()
        return
    call.tts_provider = tts_provider
    stt_provider = socket.query_params.get("stt", "local")
    if stt_provider not in ("local", "naver") or (stt_provider == "naver" and not naver_stt.configured()):
        await socket.send_json({"type": "error", "text": "네이버 STT 설정을 확인해 주세요."})
        await socket.close()
        return
    call.stt_provider = stt_provider
    call.naver_stream = None
    with suppress(WebSocketDisconnect):
        await call.run()


app.mount("/fonts", StaticFiles(directory=ROOT / "shared/assets/fonts"), name="fonts")
app.mount("/", StaticFiles(directory=ROOT / "labs/browser", html=True), name="web")

