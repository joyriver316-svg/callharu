"""Paid SiliconFlow benchmark. Run python scripts/diagnostics/bench_siliconflow.py --gui
or set SILICONFLOW_API_KEY for a non-interactive run. No transcript or key logging.
"""
import argparse
import concurrent.futures
import http.client
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HOST = "api.siliconflow.com"
MODEL = "Qwen/Qwen3-8B"
SYSTEM = """당신은 AI 전화 상담 서비스 콜하루의 질문 분류기입니다.
고객의 질문 의도를 파악하여 아래 항목 중 가장 적절한 번호 하나만 출력하세요.
1. 영업시간 및 휴무일
2. 주차 안내
3. 신규 예약
4. 예약 변경
5. 예약 취소
6. 매장 위치 및 주소
7. 가격 및 이용 요금
8. 상담원 연결
9. 기타 매장 이용 안내
0. 해당 사항 없음 또는 판단 불가
숫자 한 개만 출력하세요. 설명이나 추가 문장을 출력하지 마세요.
추측하지 마세요. 한국어, 영어, 일본어, 중국어 질문을 동일하게 분류하세요."""
CASES = [
    ("주차 가능한가요?", "2"),
    ("Can I change my reservation to tomorrow?", "4"),
    ("明日の予約をキャンセルしたいのですが。", "5"),
    ("请问你们店的具体地址在哪里？", "6"),
    ("제가 저번에 잡아놓은 게 있는데 그날 일이 생겨서 다른 날로 옮길 수 있을까요?", "4"),
    ("내일 서울에 비가 올까요?", "0"),
    ("예약을 취소하려는 건 아니고 시간만 좀 바꾸고 싶은데요.", "4"),
    ("거기 지하에 차 세울 데가 있나요?", "2"),
    ("오늘 몇 시에 문 닫아요?", "1"),
    ("다음 주 화요일 세 명 예약하고 싶어요.", "3"),
    ("커트 비용 얼마예요?", "7"),
    ("담당자 좀 바꿔주세요.", "8"),
    ("반려견 동반 가능한가요?", "9"),
    ("일요일에도 문 여세요?", "1"),
    ("어디로 찾아가야 해요?", "6"),
    ("저녁 여섯 시에 두 자리 예약할게요.", "3"),
    ("오늘 잡은 예약을 없던 걸로 해 주세요.", "5"),
    ("이용료가 어떻게 되나요?", "7"),
    ("직원 연결 부탁해요.", "8"),
    ("오늘 환율 얼마예요?", "0"),
    ("Is there parking nearby?", "2"),
    ("何時から営業していますか？", "1"),
    ("我想取消预约。", "5"),
    ("여기 와이파이 되나요?", "9"),
]


def ask(conn, key, index):
    question, expected = CASES[index]
    data = json.dumps(dict(model=MODEL, temperature=0.6, max_tokens=1,
                           enable_thinking=False, stream=True,
                           messages=[dict(role="system", content=SYSTEM),
                                     dict(role="user", content=question)]),
                      ensure_ascii=False).encode()
    row = dict(case=index + 1, expected=expected, new_connection=conn.sock is None,
               ttft_ms=None, status="incomplete", correct=False)
    start = time.perf_counter()

    def elapsed():
        return round(1000 * (time.perf_counter() - start), 2)

    try:
        conn.request("POST", "/v1/chat/completions", data, {
            "Authorization": "Bearer " + key, "Content-Type": "application/json",
            "Accept": "text/event-stream"})
        with conn.getresponse() as response:
            row["headers_ms"] = elapsed()
            if response.status != 200:
                row["status"] = "HTTP_" + str(response.status)
                return row
            answer = ""
            finished = False
            for line in response:
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload == b"[DONE]":
                    finished = True
                    continue
                if not payload:
                    continue
                event = json.loads(payload)
                if "error" in event:
                    row["status"] = "stream_error"
                    return row
                usage = event.get("usage") or {}
                for name in ("prompt_tokens", "completion_tokens"):
                    if isinstance(usage.get(name), int):
                        row[name] = usage[name]
                for choice in event.get("choices") or []:
                    part = (choice.get("delta") or {}).get("content") or ""
                    if part.strip() and row["ttft_ms"] is None:
                        row["ttft_ms"] = elapsed()
                    answer += part
                    if choice.get("finish_reason"):
                        finished = True
            if finished:
                digit = answer.strip()
                if len(digit) == 1 and digit in "0123456789":
                    row.update(status="ok", answer=digit, correct=digit == expected)
                else:
                    row["status"] = "invalid_label"
    except (OSError, http.client.HTTPException, ValueError, TypeError, AttributeError) as err:
        row["status"] = type(err).__name__
    finally:
        row["total_ms"] = elapsed()
        if row["status"] != "ok":
            conn.close()
    return row


def summarize(rows):
    valid = [r for r in rows if r["status"] == "ok"]
    stats = dict(requests=len(rows), valid=len(valid), correct=sum(r["correct"] for r in valid))
    for field in ("ttft_ms", "total_ms"):
        values = sorted(r[field] for r in valid)
        if values:
            stats[field] = {f"p{p}": values[math.ceil(len(values)*p/100)-1] for p in (50, 95)}
    return stats


def get_key(gui):
    if not gui:
        return os.environ.get("SILICONFLOW_API_KEY", "").strip()
    import tkinter as tk
    from tkinter import simpledialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        value = simpledialog.askstring("콜하루 SiliconFlow 테스트",
            "Qwen3-8B 유료 테스트 · 최대 73회 · 가상 질문만 사용\n"
            "api.siliconflow.com 전용 / 키는 저장하지 않습니다.\n"
            "새 API 키를 붙여넣고 확인을 누르세요.", show="*", parent=root)
        return (value or "").strip()
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()
    key = get_key(args.gui)
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        sys.exit("Missing or invalid API key. No requests sent.")
    stamp = datetime.now(timezone.utc)
    folder = Path(__file__).resolve().parents[2] / "outputs"
    folder.mkdir(exist_ok=True)
    path = folder / stamp.strftime("siliconflow-%Y%m%dT%H%M%S%fZ.json")
    report = dict(utc=stamp.isoformat(), model=MODEL, temperature=0.6,
                  max_tokens=1, enable_thinking=False, rows=[], summary={})
    clients = [http.client.HTTPSConnection(HOST, timeout=15) for _ in range(4)]
    try:
        first = ask(clients[0], key, 0)
        report["first"] = first
        print("First", first, flush=True)
        if first["status"] != "ok":
            return 1
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for n in (1, 2, 4):
                rows = []
                for i in range(0, len(CASES), n):
                    tasks = [pool.submit(ask, clients[j], key, i+j) for j in range(n)]
                    batch = [task.result() for task in tasks]
                    for row in batch:
                        row["concurrency"] = n
                    rows.extend(batch)
                    report["rows"].extend(batch)
                    if any(r["status"].startswith("HTTP_") for r in batch):
                        print("Stopped:", [r["status"] for r in batch], flush=True)
                        return 1
                    if sum(r["status"] != "ok" for r in rows) >= 3:
                        print("Stopped after repeated errors", flush=True)
                        return 1
                report["summary"][n] = summarize(rows)
                print(n, report["summary"][n], flush=True)
    finally:
        for client in clients:
            client.close()
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(path, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
