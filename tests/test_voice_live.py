"""Run explicitly against a local server with a disposable database."""
import asyncio
import base64
from datetime import datetime, timedelta
import io
import json
import sys
from urllib.request import urlopen
import wave

import numpy as np
from websockets.asyncio.client import connect

from labs.booking import HOURS, SEOUL
from voice.stt.voice import Voice

URL = "127.0.0.1:8765"


def fixture(engine, sentence):
    wav = base64.b64decode(engine.speak(sentence))
    with wave.open(io.BytesIO(wav)) as audio:
        rate = audio.getframerate()
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    indexes = np.arange(int(len(samples) * 16000 / rate)) * rate / 16000
    pcm = np.interp(indexes, np.arange(len(samples)), samples).astype("<i2").tobytes()
    return bytes(3200) + pcm + bytes(24000)


async def send_voice(socket, pcm):
    loop = asyncio.get_running_loop()
    started = loop.time()
    for number, offset in enumerate(range(0, len(pcm), 640)):
        await socket.send(pcm[offset:offset + 640].ljust(640, b"\x00"))
        await asyncio.sleep(max(0, started + (number + 1) * .020 - loop.time()))


async def take(socket, event, turn=None, timeout=12):
    async with asyncio.timeout(timeout):
        while True:
            packet = json.loads(await socket.recv())
            if packet["type"] in ("error", "voice_error"):
                raise RuntimeError(packet["text"])
            if packet["type"] == event and (turn is None or packet["turn"] == turn):
                return packet


async def exercise():
    expected = datetime.now(SEOUL).date() + timedelta(days=2)
    engine = await asyncio.to_thread(Voice, use_reference=False)
    np.random.seed(17)
    clips = [fixture(engine, line) for line in (
        "내일 오후 세 시에 커트 예약이 되나요?",
        "아, 모레로 바꿔 주세요.",
        "네, 예약해 주세요.",
    )]
    retry = await asyncio.to_thread(engine.transcribe, clips[0])
    print("Second recognizer:", retry, flush=True)
    assert "내일" in retry and ("세 시" in retry or "3시" in retry), retry
    async with connect("ws://" + URL + "/ws", max_size=4_000_000) as socket:
        greeting = await take(socket, "audio", 0)
        assert len(greeting["wav"]) > 10000
        await send_voice(socket, clips[0])
        await take(socket, "interrupt", 1)
        first_text = await take(socket, "transcript", 1)
        first = await take(socket, "reply", 1)
        print("First turn:", first_text["text"], "->", first["text"])
        assert first["proposal"] and first["proposal"]["starts_at"][11:16] == "15:00", first
        await take(socket, "audio", 1)
        await send_voice(socket, clips[1])
        await take(socket, "interrupt", 2)
        correction = await take(socket, "transcript", 2)
        revised = await take(socket, "reply", 2)
        print("Correction:", correction["text"], "->", revised["text"])
        assert revised["proposal"] and revised["proposal"]["starts_at"].startswith(str(expected)), revised
        assert revised["booking"] is None
        with urlopen("http://" + URL + "/api/bookings") as response:
            assert json.load(response) == []
        await take(socket, "audio", 2)
        await send_voice(socket, clips[2])
        final_text = await take(socket, "transcript", 3)
        final = await take(socket, "reply", 3)
        print("Confirmation:", final_text["text"], "->", final["text"])
        assert final["booking"] is not None, final
        assert final["booking"]["starts_at"].startswith(str(expected) + "T15:00"), final
        with urlopen("http://" + URL + "/api/bookings") as response:
            assert json.load(response) == [final["booking"]]
        print("Verified interrupt events, three real ASR turns, Korean audio, and one saved booking.")


async def exercise_policy():
    with urlopen("http://" + URL + "/api/status") as response:
        profile = json.load(response).get("voice_profile")
    engine = await asyncio.to_thread(Voice, use_reference=False)
    np.random.seed(17)
    pcm = fixture(engine, "팩시밀리로 계약하고 승낙을 받으면 약관을 받은 건가요?")
    async with connect("ws://" + URL + "/ws?topic=travel", max_size=4_000_000) as socket:
        await take(socket, "audio", 0)
        loop = asyncio.get_running_loop()
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
        frames = samples[:len(samples) // 320 * 320].reshape(-1, 320)
        end_frame = np.flatnonzero(np.sqrt(np.mean(frames ** 2, axis=1)) > 180)[-1] + 1
        voice_end = loop.time() + end_frame * .020
        sender = asyncio.create_task(send_voice(socket, pcm))
        notice = None
        answer_audio = None
        answer = None
        async with asyncio.timeout(95):
            while not answer_audio:
                event = json.loads(await socket.recv())
                if event["turn"] != 1:
                    continue
                if event["type"] == "transcript":
                    print("Travel question:", event["text"], flush=True)
                elif event["type"] == "audio":
                    if event.get("preview"):
                        notice = loop.time() - voice_end
                    elif answer:
                        answer_audio = loop.time() - voice_end
                        assert len(event["wav"]) > 10000
                        with wave.open(io.BytesIO(base64.b64decode(event["wav"]))) as bot_wave:
                            if profile == "reference":
                                assert bot_wave.getframerate() == 22050
                elif event["type"] == "reply":
                    answer = event
        await sender
        assert any(source["page"] == 2 and "제8조" in source["label"] for source in answer["sources"]), answer
        assert answer.get("booking") is None
        assert "인터넷" not in answer["text"] and ("팩스" in answer["text"] or "팩시밀리" in answer["text"] or "교부" in answer["text"] or "받은" in answer["text"]), answer
        print("Notice after speech:", round(notice, 2) if notice is not None else None, "s", flush=True)
        print("First answer audio after speech:", round(answer_audio, 2), "s", flush=True)
        print("Verified reply:", answer["text"], [source["page"] for source in answer["sources"]], flush=True)


if __name__ == "__main__":
    args = [arg for arg in sys.argv[1:] if arg != "--travel"]
    if args:
        URL = "127.0.0.1:" + str(int(args[0]))
    asyncio.run(exercise_policy() if "--travel" in sys.argv else exercise())
