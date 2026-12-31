"""Replay identical local synthetic Korean audio through the Zipformer variants."""
from statistics import median
from time import perf_counter
import argparse
import json
import re

import numpy as np

from tests.test_voice_live import fixture
from voice.stt.travel_stt import choose_travel_transcript, needs_zip_retry, prefer_first_pass, travel_hotwords, verified_zip_retry
from voice.stt.voice import Voice, make_zipformer, make_zipformer_retry, replay_zipformer as replay


SAMPLES = (
    ("balance_payment", "여행 잔금은 언제까지 내면 돼요?", "잔금", None),
    ("balance_deadline", "예약한 여행 잔금 납부 기한을 알려주세요.", "잔금", None),
    ("balance_transfer", "국내여행 잔금은 계좌로 보내도 되나요?", "잔금", None),
    ("snow_departure", "지금 폭설이 오는데 여행 출발은 어떻게 돼요?", "폭설", None),
    ("snow_cancellation", "폭설 때문에 여행을 취소할 수 있을까요?", "폭설", None),
    ("snow_notice", "폭설로 도로가 막혔는데 버스가 출발하나요?", "폭설", None),
    ("deposit", "국내여행 계약금은 언제 내나요?", "계약금", "잔금"),
    ("penalty", "취소하면 위약금이 있나요?", "위약금", None),
    ("payment", "남은 돈은 결제할 때 카드로 내면 돼요?", None, "잔금"),
    ("drum", "여행에서 장구를 쳤어요.", "장구", "잔금"),
    ("laughter", "친구가 폭소를 터뜨렸어요.", "폭소", "폭설"),
    ("rain", "비가 많이 오는데 출발할 수 있나요?", None, "폭설"),
)


def clean(text):
    return re.sub(r"[^가-힣0-9a-zA-Z]", "", text)


def edits(first, second):
    row = list(range(len(second) + 1))
    for index, letter in enumerate(first, 1):
        new = [index]
        for column, compare in enumerate(second, 1):
            new.append(min(new[-1] + 1, row[column] + 1, row[column - 1] + (letter != compare)))
        row = new
    return row[-1]


def benchmark(decode, clips, runs):
    results = []
    for (name, sentence, term, forbidden), pcm in clips:
        timings = []
        for _ in range(runs):
            start = perf_counter()
            text = decode(pcm)
            timings.append((perf_counter() - start) * 1000)
        original, actual = clean(sentence), clean(text)
        results.append({
            "id": name, "expected": term, "text": text,
            "hit": term is None or term in actual,
            "false_hint": forbidden is not None and forbidden in actual,
            "first_pass_ok": prefer_first_pass(text),
            "ms": round(median(timings), 1), "errors": edits(original, actual), "length": len(original),
        })
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--beams", type=int, default=2)
    parser.add_argument("--score", type=float, default=1.5)
    parser.add_argument("--pipeline", action="store_true")
    args = parser.parse_args()
    engine = Voice(use_reference=False)
    np.random.seed(17)
    clips = [(item, fixture(engine, item[1])) for item in SAMPLES]
    variants = [
        ("greedy", {}),
        ("beam_only", {"travel": True, "beams": args.beams, "bias": False}),
        ("travel_hints", {"travel": True, "beams": args.beams, "score": args.score}),
    ]
    if args.tune:
        variants += [(f"tune_{beams}_{score}", {"travel": True, "beams": beams, "score": score})
                     for beams, score in ((2, 1.5), (2, 2.5), (4, 2.5), (4, 3.5))]
    for name, options in variants:
        model = make_zipformer(**options)
        replay(model, clips[0][1])  # Warm kernels before measuring.
        report(name, benchmark(lambda pcm: replay(model, pcm), clips, args.runs))
        del model

    narrow = make_zipformer(travel=True)
    wide = make_zipformer_retry()

    def adapt(pcm):
        first = replay(narrow, pcm)
        if needs_zip_retry(first):
            return verified_zip_retry(first, replay(wide, pcm)) or first
        return first

    replay(narrow, clips[0][1])
    replay(wide, clips[0][1])
    report("conditional_zipformer_retry", benchmark(adapt, clips, args.runs))

    if args.pipeline:
        comparison_clip = clips[0][1]
        for name, decode in (("previous_full_stt", lambda pcm: replay(engine.asr, pcm)),
                             ("new_full_stt", adapt)):
            start = perf_counter()
            first = decode(comparison_clip)
            second = "" if prefer_first_pass(first) else engine.transcribe(comparison_clip, hotwords=travel_hotwords(first))
            result = choose_travel_transcript(first, second)
            print(json.dumps({
                "variant": name, "ms": round((perf_counter() - start) * 1000, 1),
                "zipformer": first, "whisper": second or None, "text": result.text,
            }, ensure_ascii=False), flush=True)


def report(name, results):
    summary = {
        "variant": name,
        "targets": sum(row["hit"] for row in results[:6]),
        "other_terms": sum(row["hit"] for row in results[6:] if row["expected"]),
        "false_hints": sum(row["false_hint"] for row in results),
        "first_pass_targets": sum(row["first_pass_ok"] for row in results[:6]),
        "median_ms": round(median(row["ms"] for row in results), 1),
        "cer_percent": round(100 * sum(row["errors"] for row in results) / sum(row["length"] for row in results), 1),
        "cases": results,
    }
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
