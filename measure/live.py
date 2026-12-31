"""Replay a bundle against the phone service that is running on this machine.

  python -m measure.live [--repeat 3] [--allow-naver] < bundle.json > result.json

Meant to run inside the service's own container (docker exec -i ... python -m measure.live), so
the caller and the service share one clock and no network lies between them. It dials the
suite's service code, one call at a time, and for every call reads back what the service saved
and its timing record. Progress goes to standard error, the result to standard output.

It refuses to dial a code that is not a measuring store's (measure.store add makes one), and it
refuses when the service would answer with Naver speech, which is billed per request, unless
--allow-naver is given. After each call it waits for the service's background summary of that
call to finish, so one reference call does not slow the next.

The caller in this process takes a little of the container's CPU (one 20 ms frame at a time).
"""
import asyncio
import base64
import json
import os
import re
import sys
import time

from measure import store
from measure.replay import one

URL = "http://127.0.0.1:8017"


def say(*words):
    print(*words, file=sys.stderr, flush=True)


def newest(pid):
    from admin.policies import policy_center as c
    with c.connection() as db:
        return db.execute("SELECT coalesce(max(id),0) FROM customer_calls WHERE project=?", (pid,)).fetchone()[0]


def saved(pid, before, wait=30):
    """The call saved for this project after `before`: its id, turns and state. None when none came."""
    from admin.policies import policy_center as c
    end = time.monotonic() + wait
    while time.monotonic() < end:
        with c.connection() as db:
            row = db.execute("SELECT id,transcript,state,seconds FROM customer_calls WHERE project=? AND id>? ORDER BY id LIMIT 1",
                             (pid, before)).fetchone()
        if row:
            return dict(id=row[0], state=row[2], seconds=row[3],
                        turns=[dict(role=t["role"], text=t["text"], sources=[s.get("place") for s in t.get("sources", [])])
                               for t in json.loads(row[1])])
        time.sleep(.2)
    return None


def settle(cid, wait=180):
    """Wait for the call's after-work to finish and say how long it took, in seconds.

    A saved call is summarized by the language model in the background. On a CPU-only server
    that would slow the next reference call, so the next one waits. None when it did not finish.
    """
    from admin.policies import policy_center as c
    began = time.monotonic()
    while time.monotonic() - began < wait:
        with c.connection() as db:
            row = db.execute("SELECT analysis FROM customer_calls WHERE id=?", (cid,)).fetchone()
        if not row or row[0] != "분석 중":
            return round(time.monotonic() - began, 1)
        time.sleep(.5)
    return None


def record(cid, wait=10):
    from phone import call_timing
    end = time.monotonic() + wait
    while time.monotonic() < end:
        found = call_timing.load({cid})
        if found:
            return found[cid]
        time.sleep(.2)
    return None


def plain(text):
    return re.sub(r"[^가-힣0-9]", "", text or "")


def host():
    facts = dict(cpus=os.cpu_count())
    if hasattr(os, "sched_getaffinity"):
        facts["usable_cpus"] = len(os.sched_getaffinity(0))
    if hasattr(os, "getloadavg"):
        facts["load"] = [round(x, 2) for x in os.getloadavg()]
    return facts


def run(bundle, repeat=1, allow_naver=False, url=URL):
    from phone import call_timing
    from phone.kat import kat_phone
    from admin.policies import policy_center as c
    suite = bundle["suite"]
    code = suite["code"]
    with c.connection() as db:
        found = store.owner(db, code)
    if not found or not found[1]:
        sys.exit("Nothing dialled: code %s is not a measuring store's. Run measure.store add first." % code)
    pid = found[0]
    naver = kat_phone.cloud()
    if naver and not allow_naver:
        sys.exit("Nothing dialled: the phone voice is set to Naver, which is billed per request. "
                 "Choose the local voice in the system settings, or pass --allow-naver.")
    secret = kat_phone.secret()
    if not secret:
        sys.exit("Nothing dialled: the signing secret is not readable here.")
    audio = {text: base64.b64decode(data) for text, data in bundle["audio"].items()}
    started = host()
    results = []
    for round_no in range(repeat):
        for case in suite["cases"]:
            before = newest(pid)
            load = host().get("load")
            try:
                seen = asyncio.run(one(url, secret, code, case, audio.__getitem__))
            except Exception as error:   # a refused or broken call is a result, not the end of the run
                seen = dict(error="%s: %s" % (type(error).__name__, error))
            kept = saved(pid, before) if "error" not in seen else None
            cid = kept.pop("id") if kept else None
            said = [t["text"] for t in kept["turns"] if not t["role"]] if kept else []
            if kept:   # what the recognizer made of each sentence, beside what was said to it
                texts = [t["text"] for t in kept["turns"] if t["role"]]
                spoken = [t["say"] for t in case["turns"] if "say" in t]
                kept["recognized"] = [dict(said=a, heard=b, same=plain(a) == plain(b)) for a, b in zip(spoken, texts)]
            results.append(dict(id=case["id"], kind=case.get("kind", ""), round=round_no, caller=seen, spoken=said,
                                saved=kept, timing=record(cid) if cid and call_timing.enabled() else None, load=load,
                                after_s=settle(cid) if cid else None))
            say("round %d  %-10s %s" % (round_no + 1, case["id"], seen.get("error") or ("saved" if kept else "NOT SAVED")))
            time.sleep(1)
    return dict(suite=suite["name"], commit=bundle.get("commit", "unknown"), engines="naver" if naver else "local",
                timing=call_timing.enabled(), made=time.strftime("%Y-%m-%d %H:%M:%S"), project=pid, repeat=repeat,
                host=dict(started, load_after=host().get("load")), results=results)


if __name__ == "__main__":
    store.server_only()
    args = sys.argv[1:]
    repeat = int(args[args.index("--repeat") + 1]) if "--repeat" in args else 1
    report = run(json.load(sys.stdin), repeat, "--allow-naver" in args)
    json.dump(report, sys.stdout)   # plain ASCII: safe through any shell redirect
    say("done: %d calls" % len(report["results"]))
