"""Single-process project switchboard. Audio exists only for the joined operator."""
import asyncio
import copy
import logging
from contextlib import suppress
from pathlib import Path
import secrets
from time import monotonic
from fastapi import WebSocket, HTTPException, WebSocketDisconnect
from fastapi.responses import FileResponse
from core.calls import call_privacy
from admin.policies import policy_center as c
from admin.operations.conversation_review import Tracker
from admin.operations.live_coach import Coach, brief

rooms = {}


class Room:
    def __init__(self, pid, kind, endpoint=None, call=None):
        self.coach=Coach(call)
        self.id = secrets.token_hex(12)
        self.pid, self.kind, self.endpoint = pid, kind, endpoint
        self.started = monotonic()
        self.tracker = Tracker()
        self.history = []
        self.peer = None
        self.suggestion=None
        self.shown=None
        self.cards={}
        self.buffers = [bytearray(), bytearray()]
        self.tasks = set()
        self.focus_job=None
        self.decode_lock = asyncio.Lock()
        self.hint = ""
        self.ready = False
        self.handled_steps = 0
        self.operator = None
        rooms[self.id] = self

    def line(self, who, text):
        if text:
            self.history.append(dict(who=who, text=call_privacy.mask(text)[:400]))
            self.history = self.history[-24:]

    def exchange(self, question, answer, pace=None, plan="", human=False, evidence=None):
        self.hint = ""
        if question:
            self.line("고객", question)
            step=self.tracker.add(question, answer, (pace or {}).get("cue"), plan,
                             at=round(monotonic()-self.started, 1))
            self.coach.agent=None
            self.coach.update(question,answer,step,plan or "",evidence)
        self.line("담당자" if human else "상담 AI", answer)

    def alert(self):
        """One alert per episode, with a distinct escalation for a handoff."""
        steps=self.tracker.steps[self.handled_steps:]
        if not self.endpoint or self.peer or not steps:
            return None
        last=steps[-1]
        if self.tracker.active:
            kind="연결 필요"
            start=len(steps)-1
            while start and steps[start-1]["active"]:
                start-=1
            reason=steps[start]["reason"]
            for i in range(start,len(steps)):
                if steps[i]["reason"]=="고객이 연결 요청":
                    reason=steps[i]["reason"]
                    start=i
                    break
        elif (last["cue"] in ("불만 표현","미해결 표현") and not self.tracker.declined):
            kind="불만 급증"
            start=len(steps)-1
            while start and steps[start-1]["cue"] in ("불만 표현","미해결 표현"):
                start-=1
            reason=steps[start]["change"] if start else last["cue"]
        else:
            return None
        return dict(key=f'{self.id}-{steps[start]["index"]}-{kind}',id=self.id,pid=self.pid,
                    kind=kind,reason=reason,available=self.ready and self.endpoint.operator_available())

    def view(self):
        steps = self.tracker.steps
        last = steps[-1] if steps else {}
        levels={"불만 표현":1,"미해결 표현":2}
        previous=levels.get(steps[-2]["cue"],0) if len(steps)>1 else 0
        increasing=levels.get(last.get("cue"),0)>previous or last.get("reason")=="불만·미해결 반복"
        card={key:self.coach.data[key] for key in ("reply","request","issue")}
        if not self.cards or self.cards[next(reversed(self.cards))]!=card:
            self.cards[secrets.token_hex(10)]=card
            if len(self.cards)>12:self.cards.pop(next(iter(self.cards)))
        return dict(card=next(reversed(self.cards)),id=self.id, kind=self.kind, seconds=int(monotonic()-self.started),
                    human=bool(self.peer), available=self.ready and not self.peer and self.endpoint.operator_available(),
                    cue=self.hint or last.get("cue","대기"), rising=increasing,
                    history=self.history, review=self.tracker.report(),coach=self.coach.data)

    async def route(self, role, pcm):
        if not self.peer or not pcm or len(pcm)>3840 or len(pcm)%2:
            return
        peer=self.peer
        if role:
            await peer.send_bytes(pcm)
        else:
            if not self.buffers[0]:
                self.suggestion=self.shown
            await self.endpoint.operator_voice(pcm)
        if self.peer is not peer:return
        self.buffers[role].extend(pcm)
        if len(self.buffers[role])>=720000:
            self.flush(role)

    def flush(self, role):
        pcm = bytes(self.buffers[role])
        self.buffers[role].clear()
        if not pcm:
            return
        row = self.endpoint.operator_record(role, pcm, self.operator)
        if not role and self.suggestion:
            row["coaching"]=self.suggestion
            self.suggestion=None
        at=round(monotonic()-self.started,1)
        async def transcribe():
            from voice.streaming.adaptive_stream import decode
            async with self.decode_lock:
                try:
                    text = await asyncio.to_thread(decode, bytes(4800)+pcm+bytes(4800))
                except (RuntimeError,ValueError,OSError):
                    return
                if text:
                    row["text"] = text
                    self.line("고객" if role else "담당자",text)
                    if role:
                        step=self.tracker.add(text,"",at=at)
                        self.handled()
                        coach=copy.copy(self.coach)
                        coach.data=dict(self.coach.data)
                        try:
                            await asyncio.to_thread(coach.listen,text,step)
                        except Exception:
                            logging.getLogger(__name__).warning("Live policy lookup unavailable")
                            coach.update(text,"",step,"근거 확인 필요",manual=True)
                        if self.tracker.steps[-1] is step:
                            coach.data["previous"]=self.coach.data["previous"]
                            self.coach=coach
                            if self.peer:self.refocus()
        job = asyncio.create_task(transcribe())
        self.tasks.add(job)
        job.add_done_callback(self.tasks.discard)

    def refocus(self):
        from admin.operations.live_coach import focus
        if self.focus_job:self.focus_job.cancel()
        peer=self.peer
        snapshot=self.coach.data
        if not peer or self.tracker.outcome=="고객이 해결 확인":return
        model=getattr(peer.app.state,"reasoner",None)
        if not model or not model.done() or model.cancelled() or model.exception():return
        history=list(self.history)
        async def run():
            text=await asyncio.to_thread(focus,model.result(),history)
            if self.peer is peer and self.coach.data is snapshot and text!=snapshot["request"]:
                snapshot["focus"]=text
        self.focus_job=asyncio.create_task(run())

    def handled(self):
        self.handled_steps=len(self.tracker.steps)
        if self.tracker.active:
            self.tracker.action="담당자 참여 확인"
            self.tracker.active=False

    async def leave(self, peer):
        if not peer or self.peer is not peer:
            return
        if self.focus_job:self.focus_job.cancel()
        self.flush(1)
        self.flush(0)
        self.shown=None
        self.peer = None
        self.operator = None
        if self.id in rooms:
            with suppress(RuntimeError, OSError, WebSocketDisconnect):
                await self.endpoint.operator_mode(False)
        with suppress(RuntimeError, OSError, WebSocketDisconnect):
            await peer.close()

    async def close(self):
        rooms.pop(self.id,None)
        await self.leave(self.peer)
        if self.tasks:
            await asyncio.gather(*self.tasks,return_exceptions=True)


def check(pid):
    with c.connection() as db:
        c.access.require(db,pid,"approver")
        c.project(db,pid)
        return c.access.identity(db)["id"]


def install(app):
    @app.get("/monitor")
    def screen():
        return FileResponse(Path(__file__).with_name("monitor.html"),headers={"Cache-Control":"no-store"})

    @app.get("/project-monitor")
    def projects():
        with c.connection() as db:
            return [dict(id=p["id"],label=p["label"]) for p in c.projects()
                    if c.access.role(db,p["id"]) in ("owner","approver")]

    @app.get("/project-monitor/alerts")
    async def alerts():
        result=[]
        with c.connection() as db:
            for room in rooms.values():
                issue=room.alert()
                if not issue or c.access.role(db,room.pid) not in ("owner","approver"):
                    continue
                try:
                    label=c.project(db,room.pid)["label"]
                except HTTPException as exc:
                    if exc.status_code==404:continue
                    raise
                result.append(dict(issue,label=label))
        return sorted(result,key=lambda a:a["kind"]!="연결 필요")

    @app.get("/project-options/{pid}/live")
    async def listing(pid:int):
        check(pid)
        return sorted([r.view() for r in rooms.values() if r.pid==pid],
                      key=lambda x:(not x["review"]["active"],not x["rising"],-x["seconds"]))

    @app.post("/project-options/{pid}/live/{key}/previous")
    async def previous(pid:int,key:str,body:dict):
        uid=check(pid)
        room=rooms.get(key)
        if not room or room.pid!=pid or room.operator!=uid or not room.peer:
            raise HTTPException(403,"참여 중인 상담만 연결할 수 있습니다.")
        cid=body.get("id")
        if type(cid)!=int or not 0<=cid<=2147483647:
            raise HTTPException(422,"통화 번호를 확인하세요.")
        prior=None
        with c.connection(True) as db:
            if cid:
                row=db.execute("SELECT started,summary,revision FROM customer_calls WHERE project=? AND id=?",
                               (pid,cid)).fetchone()
                if not row:raise HTTPException(404,"이 프로젝트의 통화 번호를 확인하세요.")
                prior=dict(label=f"C-{cid} · {row['started']} · 정책 v{row['revision']}",
                           question="",answer=brief(row["summary"],280) or "요약 준비 중")
            c.access.log(db,pid,"관제 이력 연결" if cid else "관제 이력 해제",call=key,previous=cid)
        room.coach.data["previous"]=prior
        return {"ok":True}

    @app.websocket("/operator/{pid}/{key}")
    async def join(ws:WebSocket,pid:int,key:str):
        host=ws.headers.get("host","")
        if not ws.scope.get("callharu_admin") and (host.split(":")[0] not in ("localhost","127.0.0.1") or ws.headers.get("origin")!="http://"+host):
            return await ws.close(code=1008)
        c.access.session.set(c.access.digest(ws.cookies.get(c.access.COOKIE,"")))
        await ws.accept()
        room=rooms.get(key)
        try:
            uid=check(pid)
            alert_key=ws.query_params.get("alert")
            if (not room or room.pid!=pid or room.peer or not room.ready or not room.endpoint.operator_available()
                    or (alert_key and (room.alert() or {}).get("key")!=alert_key)):
                return await ws.close(code=1008)
            with c.connection(True) as db:
                c.access.log(db,pid,"실시간 상담 참여",call=key)
            room.peer=ws
            room.operator=uid
            await room.endpoint.operator_mode(True)
            room.handled()
            room.refocus()
            await ws.send_json(dict(type="joined"))
            checked=monotonic()
            while room.peer is ws:
                try:
                    event=await asyncio.wait_for(ws.receive(),2)
                except asyncio.TimeoutError:
                    event={}
                if monotonic()-checked>=2:
                    if check(pid)!=uid:break
                    checked=monotonic()
                if event.get("type")=="websocket.disconnect":break
                if (event.get("text") or "").startswith("card:"):
                    room.shown=room.cards.get(event["text"][5:])
                if event.get("bytes"):
                    await room.route(0,event["bytes"])
                if event.get("text")=="commit":room.flush(0)
        except (RuntimeError,HTTPException,WebSocketDisconnect,OSError):
            with suppress(Exception):await ws.close(code=1008)
        finally:
            if room:await room.leave(ws)
