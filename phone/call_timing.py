"""Where the time of a phone call goes (docs/callharu-latency/stage0-plan.md, section 4).

A call keeps one Timing. It notes when things happened and changes nothing about the call: no
argument, return value, queue entry or saved transcript differs with it on or off. The notes
are saved once, after the call record, in a table of their own (call_timings), so the call
history, its search and its API are untouched. They hold times, counts and route names; never
what was said.

Every time is time.perf_counter_ns() of this process: one clock for the event loop and the
worker threads. The numbers are only meaningful as differences, and across calls only within
one process (see `boot`).

CG_CALL_TIMING=0 turns it off.
"""
import contextvars
import json
import logging
import os
import time
from collections import deque

log = logging.getLogger(__name__)
now = time.perf_counter_ns
BOOT = "%d-%d" % (os.getpid(), int(time.time()))
SCHEMA = "CREATE TABLE IF NOT EXISTS call_timings(call_id INTEGER PRIMARY KEY, made INTEGER NOT NULL, data TEXT NOT NULL);"
LATE_MS = 40      # a sent frame this long after the one before is a gap the caller can hear
# The record the work in progress belongs to. Worker threads get a copy of the context they
# were started from, so marks made there land in the right call without passing it along.
TARGET = contextvars.ContextVar("call_timing_target", default=None)


def enabled():
    return os.getenv("CG_CALL_TIMING", "1").strip() != "0"


def stamp(row, name, **info):
    """Note the time under `name` in a record, once, with any details. Nothing when off."""
    if row is not None:
        row.setdefault(name, now())
        row.update(info)


def mark(name, **info):
    """stamp() on whatever record the current work belongs to."""
    stamp(TARGET.get(), name, **info)


def run(row, begin, end, job, *args):
    """Run a job in a worker thread with its record: when the thread started on it and when it
    finished, whichever way it left."""
    TARGET.set(row)
    stamp(row, begin)
    try:
        return job(*args)
    finally:
        stamp(row, end)


class Timing:
    def __init__(self, **about):
        self.on = enabled()
        self.call = dict(about, boot=BOOT, clock="perf_counter_ns", wall=time.time(), created=now()) if self.on else None
        self.inputs = []          # what the caller did, in the order it was answered
        self.outputs = []         # what was said to the caller
        self.waiting = deque()    # notes for the entries of Call.queue, in the same order
        self.current = None       # the input being answered
        self.kind = "greeting"    # what the next thing said is
        self.bytes = 0            # caller audio received so far
        self.heard = None         # (time, position ms) of the last chunk judged speech
        self.full = self.dropped = self.peak = 0

    def arrived(self, arrivals):
        """When the frame just read reached this process."""
        if not self.on:
            return 0
        return arrivals.popleft() if arrivals else now()

    def chunk(self, at, speech, left):
        if self.on and speech:
            self.heard = (at, (self.bytes - left) // 16)

    def ended(self, at, quiet, left):
        """The caller's utterance was judged over: by silence, or cut at the length limit."""
        if not self.on:
            return None
        end, position = self.heard or (None, None)
        self.heard = None
        return dict(kind="voice", speech_end=end, speech_pos_ms=position, endpoint=at,
                    endpoint_pos_ms=(self.bytes - left) // 16, quiet_frames=quiet, forced=quiet < 28)

    def key(self, at, kind):
        return dict(kind=kind, speech_end=at, endpoint=at) if self.on else None

    def queued(self, note, depth):
        if self.on:
            note.update(queued=now(), depth=depth)
            self.peak = max(self.peak, depth)
            self.waiting.append(note)

    def drop(self, note):
        """Too short to be answered."""
        if self.on:
            self.dropped += 1

    def take(self):
        """The queue entry just taken out becomes the input being answered."""
        if not self.on:
            return None
        row = self.waiting.popleft() if self.waiting else dict(kind="unknown")
        row.update(n=len(self.inputs), dequeued=now())
        self.inputs.append(row)
        self.current = row
        return row

    def idle(self):
        """What is said next answers nothing the caller did."""
        self.current = None

    def speak(self, chars):
        """Something is about to be synthesized and said."""
        if not self.on:
            return None
        row = dict(n=len(self.outputs), kind=self.kind, chars=chars, tts_req=now(),
                   input=self.current["n"] if self.current else None)
        self.kind = "answer"
        self.outputs.append(row)
        return row

    def sent(self, row):
        """A frame of speech left for the caller."""
        if row is None:
            return
        at = now()
        if "audio_out" not in row:
            row.update(audio_out=at, frames=0, late=0, max_gap_ms=0.0)
        else:
            gap = (at - row["last"]) / 1e6
            row["max_gap_ms"] = max(row["max_gap_ms"], round(gap, 1))
            row["late"] += gap > LATE_MS
        row["last"] = at
        row["frames"] += 1

    def record(self):
        self.call.update(full=self.full, dropped=self.dropped, peak=self.peak, bytes=self.bytes,
                         unanswered=len(self.waiting), late_ms=LATE_MS)
        return dict(call=self.call, inputs=self.inputs, outputs=self.outputs)


def save(cid, record):
    """After the call record is saved. A failure here never reaches the call."""
    try:
        from admin.policies import policy_center as c
        with c.connection(True) as db:
            db.executescript(SCHEMA)
            db.execute("INSERT OR REPLACE INTO call_timings(call_id,made,data) VALUES(?,?,?)",
                       (cid, int(time.time()), json.dumps(record, ensure_ascii=False)))
    except Exception:
        log.exception("Call timing could not be saved for call %s", cid)


def load(cids=None):
    """Saved records by call id: all of them, or the given ones."""
    from admin.policies import policy_center as c
    wanted = sorted({int(i) for i in cids}) if cids is not None else None
    if wanted == []:
        return {}
    where = "" if wanted is None else " WHERE call_id IN (%s)" % ",".join("?" * len(wanted))
    with c.connection() as db:
        db.executescript(SCHEMA)
        rows = list(db.execute("SELECT call_id,data FROM call_timings%s ORDER BY call_id" % where, wanted or ()))
    return {row[0]: json.loads(row[1]) for row in rows}
