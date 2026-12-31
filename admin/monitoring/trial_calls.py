"""The trial conversations of the public page (core/calls/callback.py), for whoever tunes them.

Each one is listed with how it ran; opened, it shows every step: what the recognizer heard, what
was sent to the language model and what came back, what the voice read, and how long each took.
It holds the prompt and what callers said, so only an administrator of the whole service sees it.
"""
import json
import re
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

HERE = Path(__file__).parent
FRESH = {"Cache-Control": "no-store"}


def summary(row, record):
    events = record.get("events") or []
    waits = [e["seconds"] for e in events if e.get("kind") == "response"]
    took = lambda kind: [e["seconds"] for e in events if e.get("kind") == kind and e.get("ok")]
    mean = lambda values: round(sum(values) / len(values), 2) if values else None
    end = next((e for e in reversed(events) if e.get("kind") == "end"), {})
    return dict(id=row[0], sector=row[1], phone=row[2], started=row[3], seconds=round(row[4]), audio=bool(row[5]),
                way=record.get("way"), model=record.get("modelName"), engine=record.get("engine"), turns=len(waits),
                response=mean(waits), stt=mean(took("stt")), llm=mean(took("llm")), tts=mean(took("tts")),
                failed=sum(1 for e in events if e.get("ok") is False), ended=end.get("reason"))


def install(app):
    from admin.policies import policy_center as c

    def portal():
        from app import callharu_portal
        return callharu_portal

    # Under /project-: the sign-in is read for those addresses only (policy_access.install).
    def staff():
        with c.connection() as db:
            if not c.access.identity(db)["admin"]:
                raise HTTPException(403, "전체 관리자만 볼 수 있습니다.")

    @app.get("/trials")
    def page():
        return FileResponse(HERE / "trial_calls.html", headers=FRESH)

    @app.get("/admin/trials.js")
    def script():
        return FileResponse(HERE / "trial_calls.js", headers=FRESH, media_type="text/javascript")

    @app.get("/project-trials/list")
    def listing():
        staff()
        with portal().database() as db:
            rows = db.execute("""SELECT k.id,k.sector,k.phone,k.started,k.seconds,k.audio,l.data FROM callback_calls k
                LEFT JOIN callback_logs l ON l.call_id=k.id ORDER BY k.id DESC LIMIT 200""").fetchall()
        return dict(calls=[summary(r, json.loads(r[6]) if r[6] else {}) for r in rows])

    @app.get("/project-trials/{cid}")
    def one(cid: int):
        staff()
        with portal().database() as db:
            row = db.execute("""SELECT k.id,k.sector,k.phone,k.started,k.seconds,k.audio,l.data,k.transcript FROM callback_calls k
                LEFT JOIN callback_logs l ON l.call_id=k.id WHERE k.id=?""", (cid,)).fetchone()
        if not row:
            raise HTTPException(404, "대화를 찾지 못했습니다.")
        record = json.loads(row[6]) if row[6] else {}
        return dict(summary(row, record), turns=json.loads(row[7]), record=record)

    @app.get("/project-trials/{cid}/audio")
    def audio(cid: int):
        staff()
        from core.calls import callback
        with portal().database() as db:
            row = db.execute("SELECT audio FROM callback_calls WHERE id=?", (cid,)).fetchone()
        if not row or not row[0] or not re.fullmatch(r"\d+\.wav", row[0]) or not (callback.AUDIO / row[0]).is_file():
            raise HTTPException(404)
        return FileResponse(callback.AUDIO / row[0], media_type="audio/wav")
