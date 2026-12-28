"""Replay a suite of reference calls and write what happened.

  python -m measure.replay measure/suites/parking-doc.json measure/baselines/out.json

This first version runs against measure.stub_server (stand-in speech engines), one call at a
time. It records what the caller was told and the saved call, which is what later changes are
compared with. Its times are the caller's own and, with stand-in engines, are not latency.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from measure.kat_client import Caller
from measure import speech, store
from measure.stub_server import SECRET, Server

MARGIN = .35   # after the agent stops: its last frame's 20 ms and the recording it appends


def commit():
    root = Path(__file__).resolve().parents[1]
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "admin", "phone", "service", "shared", "scripts", "app", "home"],
                               cwd=root, capture_output=True, text=True).stdout.strip()
        return head + ("+changes" if dirty else "")
    except OSError:
        return "unknown"


def heard(turn):
    """The sentence spoken on the line. `audio` differs from `say` when the case is about the
    recognizer returning something else, such as nothing."""
    return turn.get("audio") or turn["say"]


async def one(url, secret, code, case, audio, expect=None):
    """One call: service code, greeting, the case's turns. Returns the caller's view of it.

    audio(sentence) is the caller's speech as 8 kHz PCM. expect(sentence), when given, is told
    what the next utterance says just before it is spoken (the stand-in recognizer needs it).
    """
    turns = []
    async with Caller(url, secret) as line:
        if not await line.burst(wait=30):
            return dict(error="no code prompt")
        pressed = await line.press(code)
        greeting = await line.burst(after=pressed, wait=60)
        if not greeting:
            return dict(error="no greeting")
        entry = round((greeting[0] - pressed) / 1e6)
        await asyncio.sleep(MARGIN)
        for n, turn in enumerate(case["turns"]):
            if line.closed:
                break
            if "keys" in turn:
                at = await line.press(turn["keys"])
            else:
                if expect:
                    expect(turn["say"])
                line.say(audio(heard(turn)), n)  # what the line carries
                at = await line.spoken(n)
            reply = await line.burst(after=at, wait=60)
            turns.append(dict(input=turn["say"] if "say" in turn else "키 " + turn["keys"],
                              sent=at, heard=reply[0] if reply else None,
                              outer_ms=round((reply[0] - at) / 1e6) if reply else None,
                              reply_ms=len(reply[2]) // 16 if reply else 0))
            await asyncio.sleep(MARGIN)
        late = round(line.late / 1e6, 1)
    return dict(turns=turns, entry_ms=entry, sender_late_ms=late)


def newest(server, pid):
    items = server.calls(pid)   # newest first; the list is a page, so its length says nothing
    return items[0]["id"] if items else 0


def saved(server, pid, before):
    for _ in range(100):
        items = server.calls(pid)
        if items and items[0]["id"] > before:
            detail = server.call(pid, items[0]["id"])
            return dict(id=items[0]["id"], turns=[dict(role=t["role"], text=t["text"],
                                    sources=[s.get("place") for s in t.get("sources", [])]) for t in detail["turns"]],
                        transfer=(detail.get("transfer") or {}).get("reason"), state=detail.get("state"))
        time.sleep(.1)
    return None


def sentences(suite):
    return list(dict.fromkeys(heard(t) for c in suite["cases"] for t in c["turns"] if "keys" not in t and heard(t)))


def run(suite):
    results = []
    speech.ensure(sentences(suite))
    code = suite.get("code", "0000")
    with Server() as server:
        # "store": a project as the customer app applies one. "project": one made in the management pages.
        pid = store.add(code, suite["store"]) if "store" in suite else server.project(suite["project"])
        for case in suite["cases"]:
            before = newest(server, pid)
            server.script.clear()
            asked = len(server.asked)
            seen = asyncio.run(one(server.url, SECRET, code, case, speech.pcm, server.script.append))
            kept = saved(server, pid, before)
            cid = kept.pop("id") if kept else None   # not behaviour: differs when cases are added
            results.append(dict(id=case["id"], kind=case.get("kind", ""), caller=seen,
                                spoken=server.asked[asked:], saved=kept, timing=server.timing(cid)))
            print(case["id"], "ok" if kept else "NOT SAVED", flush=True)
    return dict(suite=suite["name"], commit=commit(), engines="stand-in", timing=os.getenv("CG_CALL_TIMING", "1") != "0", made=time.strftime("%Y-%m-%d %H:%M:%S"),
                results=results)


def behaviour(report):
    """The part of a report that must not change when only measurement is added."""
    return [dict(id=r["id"], spoken=r["spoken"], saved=r["saved"]) for r in report["results"]]


if __name__ == "__main__":
    source, out = sys.argv[1:3]
    report = run(json.loads(Path(source).read_text(encoding="utf-8")))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out, "commit", report["commit"])
