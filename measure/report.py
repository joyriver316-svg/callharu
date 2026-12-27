"""Turn a replay report into the stage 0 table (stage0-plan.md 4.3).

  python -m measure.report run.json [more.json ...] > table.md

Each interval is the difference of two neighbouring marks of one turn, in the order below, so
the intervals of a turn add up to its total by construction. What is checked per turn is that
the marks really are in that order (a negative interval means a mark is in the wrong place) and
that the caller-side time agrees with the service's own.
"""
import json
import statistics
import sys
from pathlib import Path

# (mark, the interval that ends at it)
CHAIN = [("speech_end", None), ("endpoint", "발화 종료 판정"), ("queued", "대기열 넣기"), ("dequeued", "대기열"),
         ("stt_start", "인식 준비"), ("work_start", "작업 시작"), ("stt_first", "음성 인식(첫 결과)"), ("stt_extra", "추가 인식"),
         ("stt_final", "문장 확정"), ("numbers_done", "숫자 확인"), ("decided", "답 찾기"), ("back", "루프 복귀(답)"),
         ("styled_at", "말투 처리"), ("final_text", "최종 문장 확정"), ("tts_req", "합성 요청 전 준비"),
         ("tts_start", "합성 작업 시작"), ("tts_lock", "합성 잠금 대기"), ("tts_unlock", "합성 실행"),
         ("tts_first", "전화용 변환"), ("tts_back", "루프 복귀(음성)"), ("audio_out", "첫 프레임 전송")]


def turns(report):
    """One row per thing the caller did: the marks of the input joined with the first thing said for it."""
    for result in report["results"]:
        timing = result.get("timing")
        if not timing:
            continue
        said = {}
        for out in timing["outputs"]:
            said.setdefault(out["input"], out)
        client = [t for t in result["caller"].get("turns", [])]
        for row in timing["inputs"]:
            marks = dict(row)
            marks.update({k: v for k, v in (said.get(row["n"]) or {}).items() if k not in ("n", "kind", "input")})
            seen = client[row["n"]] if row["n"] < len(client) else {}
            yield result["id"], marks, seen


def intervals(marks):
    present = [(name, label, marks[name]) for name, label in CHAIN if marks.get(name) is not None]
    # Engines without the phone synthesizer's lock (Naver, the development link) only show the
    # whole request, so it is not called a conversion.
    whole = marks.get("tts_lock") is None
    return [("합성(잠금 구분 없음)" if whole and name == "tts_first" else label, (at - present[i - 1][2]) / 1e6)
            for i, (name, label, at) in enumerate(present) if i]


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, round(q * (len(values) - 1)))]


def table(reports):
    rows = [row for report in reports for row in turns(report)]
    lines, wrong = [], []
    answered = [r for r in rows if r[1].get("audio_out") and r[1].get("speech_end")]
    by = {}
    for case, marks, seen in answered:
        for label, ms in intervals(marks):
            by.setdefault(label, []).append(ms)
            if ms < 0:
                wrong.append("%s: '%s' is negative (%.1f ms)" % (case, label, ms))
        by.setdefault("합계(첫 음성 지연)", []).append((marks["audio_out"] - marks["speech_end"]) / 1e6)
        if marks.get("quiet_frames") is not None and marks["kind"] == "voice":
            by.setdefault("(참고) 뒤 무음 길이, 음성 길이로", []).append(marks["quiet_frames"] * 20)
        if seen.get("heard") and seen.get("sent"):
            by.setdefault("(대조) 바깥에서 잰 합계", []).append((seen["heard"] - seen["sent"]) / 1e6)
            by.setdefault("(대조) 실제 말끝 뒤에도 판정기가 말소리로 본 시간", []).append((marks["speech_end"] - seen["sent"]) / 1e6)
            by.setdefault("(대조) 서버 송출 뒤 수신까지", []).append((seen["heard"] - marks["audio_out"]) / 1e6)
    known = [label for _, label in CHAIN]
    known.insert(known.index("전화용 변환"), "합성(잠금 구분 없음)")
    order = [label for label in known if label in by] + [k for k in by if k not in known]
    lines.append("| 구간 | 건수 | p50 ms | p95 ms | 최대 ms |")
    lines.append("|---|---|---|---|---|")
    for label in order:
        v = by[label]
        lines.append("| %s | %d | %.0f | %.0f | %.0f |" % (label, len(v), statistics.median(v), pct(v, .95), max(v)))
    routes = {}
    for _, marks, _ in rows:
        key = (marks.get("kind"), marks.get("route") or "-", marks.get("action") or "-")
        routes[key] = routes.get(key, 0) + 1
    calls = [r["timing"]["call"] for report in reports for r in report["results"] if r.get("timing")]
    head = ["시도한 통화 %d건, 기록이 있는 통화 %d건, 고객 입력 %d건, 그 가운데 음성이 나간 것 %d건" % (
                sum(len(r["results"]) for r in reports), len(calls), len(rows), len(answered)),
            "버린 짧은 발화 %d건, 대기열 가득 참 %d건, 답하지 못하고 남은 입력 %d건, 대기열 최고 %d" % (
                sum(c["dropped"] for c in calls), sum(c["full"] for c in calls), sum(c["unanswered"] for c in calls),
                max([c["peak"] for c in calls] or [0]))]
    saves = [(c["saved"] - c["save_start"]) / 1e6 for c in calls if c.get("saved")]
    if saves:
        head.append("통화 종료 저장: p50 %.0f ms, 최대 %.0f ms (통화 처리 루프를 멈추는 시간)" % (statistics.median(saves), max(saves)))
    gaps = [o["max_gap_ms"] for report in reports for r in report["results"] if r.get("timing") for o in r["timing"]["outputs"] if "max_gap_ms" in o]
    late = sum(o.get("late", 0) for report in reports for r in report["results"] if r.get("timing") for o in r["timing"]["outputs"])
    if gaps:
        head.append("송출 간격: 최대 %.0f ms, %d ms 넘게 벌어진 횟수 %d" % (max(gaps), calls[0]["late_ms"], late))
    results = [r for report in reports for r in report["results"]]
    failed = [r for r in results if r["caller"].get("error")]
    if failed:
        head.append("걸지 못했거나 끊긴 통화 %d건: %s" % (len(failed), ", ".join(sorted({r["caller"]["error"] for r in failed}))))
    entry = [r["caller"]["entry_ms"] for r in results if r["caller"].get("entry_ms") is not None]
    if entry:
        head.append("진입(코드 마지막 숫자 뒤 인사 첫 소리까지, 바깥에서 잼): p50 %.0f ms, 최대 %.0f ms" % (statistics.median(entry), max(entry)))
    heard = [x for r in results for x in ((r.get("saved") or {}).get("recognized") or []) if x["said"]]
    if heard:
        head.append("인식: 말한 문장 %d개 가운데 글자가 그대로 인식된 것 %d개 (합성 음성이라 실제 고객보다 잘 나온다)" % (
            len(heard), sum(x["same"] for x in heard)))
    after = [r["after_s"] for r in results if r.get("after_s") is not None]
    if after:
        head.append("통화 뒤 요약 작업: p50 %.1f 초, 최대 %.1f 초 (끝난 뒤 다음 통화를 걸었다)" % (statistics.median(after), max(after)))
    lines = head + [""] + lines + ["", "| 입력 | 답한 길 | 조치 | 건수 |", "|---|---|---|---|"]
    lines += ["| %s | %s | %s | %d |" % (*key, count) for key, count in sorted(routes.items(), key=str)]
    return "\n".join(lines), wrong


if __name__ == "__main__":
    reports = [json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:]]
    text, wrong = table(reports)
    for report in reports:
        print("- %s, 코드 %s, 음성 엔진 %s, %s" % (report["suite"], report["commit"], report["engines"], report["made"]))
        if report.get("host"):
            print("  서버: CPU %s개(쓸 수 있는 것 %s개), 시작 때 부하 %s, 끝날 때 부하 %s, 되풀이 %s회" % (
                report["host"].get("cpus"), report["host"].get("usable_cpus", "?"), report["host"].get("load"),
                report["host"].get("load_after"), report.get("repeat")))
    print()
    print(text)
    print()
    print("순서 검사: " + ("모든 턴의 기록이 정해진 순서대로다." if not wrong else "\n".join(wrong)))
    sys.exit(1 if wrong else 0)
