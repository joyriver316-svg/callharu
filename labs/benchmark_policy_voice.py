"""Compare the previous and new travel call on identical synthetic PCM."""
import argparse
import asyncio
import json
from statistics import median
import struct
from time import perf_counter

import numpy as np

from labs.app import Call
from labs.benchmark_zipformer import SAMPLES, clean, edits
from labs.policy import DOCUMENT, Embedder, PolicyGenerator, PolicyIndex
from shared.setup_policy import EMBED_PATH, LocalModel
from tests.test_voice_live import fixture
from voice.stt.voice import Voice, FRAME_BYTES


class Receiver:
    def __init__(self):
        self.events = asyncio.Queue()

    async def send_json(self, event):
        if event["type"] != "partial":
            await self.events.put((perf_counter(), event))


async def trial(voice, policy, item, pcm):
    receiver = Receiver()
    call = Call(receiver, voice, None, True, policy, measurement="benchmark")
    call.log_measurement = lambda *_: None
    loop = asyncio.get_running_loop()
    started = loop.time()

    async def feed():
        for number, offset in enumerate(range(0, len(pcm), FRAME_BYTES)):
            await asyncio.sleep(max(0, started + number * .020 - loop.time()))
            frame = pcm[offset:offset + FRAME_BYTES].ljust(FRAME_BYTES, b"\0")
            await call.frame(struct.pack("<d", perf_counter() * 1000) + frame)
            if call.policy_answer or call.speaker:
                return

    feeder = asyncio.create_task(feed())
    recognition = None
    text = None
    answer = None
    try:
        async with asyncio.timeout(100):
            while True:
                now, event = await receiver.events.get()
                if event["type"] == "transcript":
                    recognition = event["recognition"]
                    text = event["text"]
                elif event["type"] == "reply":
                    answer = event["text"]
                elif event["type"] == "audio" and not event.get("preview"):
                    sample_id, expected, target, forbidden = item
                    original, actual = clean(expected), clean(text)
                    return {
                        "id": sample_id, "zipformer": recognition["zipformer"],
                        "zipformer_retry": recognition["zipformer_retry"],
                        "whisper_called": recognition["rechecked"], "text": text, "answer": answer,
                        "target": target, "zip_hit": target in clean(recognition["zipformer"]) if target else None,
                        "hit": target in actual if target else None, "false_hint": bool(forbidden and forbidden in actual),
                        "edits": edits(original, actual), "letters": len(original),
                        "first_audio_ms": round(now * 1000 - recognition["speech_end_ms"], 1),
                    }
                elif event["type"] in ("voice_error", "unheard"):
                    raise RuntimeError(event)
    finally:
        active = [task for task in (feeder, call.speaker, call.policy_answer) if task and not task.done()]
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)


async def compare(quick=False):
    samples = tuple(SAMPLES[index] for index in (0, 1, 2, 3, 6, 10)) if quick else SAMPLES
    baseline = PolicyIndex(DOCUMENT, Embedder(EMBED_PATH), use_ontology=False)
    updated = PolicyIndex(DOCUMENT, baseline.embed)
    model = LocalModel()
    try:
        voice = Voice()
        np.random.seed(17)
        reference = voice.reference
        voice.reference = None
        clips = [(item, fixture(voice, item[1])) for item in samples]
        voice.speak.cache_clear()
        voice.reference = reference
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from voice.stt.voice import make_zipformer, make_zipformer_retry, policy_hotword_lines
        with TemporaryDirectory() as directory:
            hints = Path(directory) / "travel_hotwords.txt"
            hints.write_text("\n".join(policy_hotword_lines(updated.ontology.hotwords())) + "\n", encoding="utf-8")
            updated_models = make_zipformer(travel=True, hotwords_path=hints), make_zipformer_retry(hints)
        variants = (("before", baseline, (voice.travel_asr, voice.travel_retry_asr)),
                    ("after", updated, updated_models))
        results = {name: [] for name, _, _ in variants}
        for item, pcm in clips:
            for name, index, recognizers in variants:
                voice.speak.cache_clear()
                voice.travel_asr, voice.travel_retry_asr = recognizers
                result = await trial(voice, (index, PolicyGenerator(model.url, model.token)), item, pcm)
                results[name].append(result)
                print(json.dumps({"variant": name, **result}, ensure_ascii=False), flush=True)
        for name, rows in results.items():
            latency = sorted(row["first_audio_ms"] for row in rows)
            print(json.dumps({
                "variant": name, "summary": True, "clips": len(rows),
                "zip_hits": sum(row["zip_hit"] or 0 for row in rows),
                "targets": sum(row["target"] is not None for row in rows),
                "final_hits": sum(row["hit"] or 0 for row in rows),
                "false_hints": sum(row["false_hint"] for row in rows),
                "whisper_calls": sum(row["whisper_called"] for row in rows),
                "cer_pct": round(100 * sum(row["edits"] for row in rows) / sum(row["letters"] for row in rows), 1),
                "median_first_audio_ms": round(median(latency), 1),
            }), flush=True)
    finally:
        model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="Compare six representative travel utterances.")
    asyncio.run(compare(parser.parse_args().quick))
