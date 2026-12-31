"""Offline audio smoke test using the real project streaming session; no cloud calls."""
import asyncio
import base64
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
import wave

from admin.monitoring import compare_calls
from admin.policies import policy_center as center
from core.consultation.project_calls import ProjectStream, opening_question
from voice.streaming.adaptive_stream import decode
from shared.setup_policy import LocalModel
from unittest.mock import patch


class Loopback:
    def __init__(self, model):
        self.app = SimpleNamespace(state=SimpleNamespace(reasoner=asyncio.create_task(asyncio.sleep(0,result=model))))
        self.queue = asyncio.Queue()
        self.events = []
        self.audio = []

    async def receive(self):
        return await asyncio.wait_for(self.queue.get(),100)

    async def send_json(self,event):
        json.dumps(event)
        if event["type"]=="chunk":
            raw=base64.b64decode(event.pop("audio"))
            assert len(raw)>1200
            assert event["policy"]["speechCount"]>0
            self.audio.append(raw)
            event["duration"]=len(raw)/48000
            event["recognition"]=decode(bytes(9600)+raw+bytes(4800))
            print(event["id"],event["text"],flush=True)
        self.events.append(event)
        if event["type"] in ("error","end"):
            done=event.get("result") or event["type"]=="error"
            msg=dict(type="stop" if done else "next",id=event.get("id"),barge=event.get("id")==3 and event.get("canBarge",True))
            self.queue.put_nowait(dict(type="websocket.receive",text=json.dumps(msg)))


async def run(model,out,i,topic):
    p,_=center.snapshot(2)
    assert p["company"]=="가을여행사" and p["design"]
    socket=Loopback(model)
    cfg=dict(mode="auto",projectId=2,revision=p["revision"],limit=3,
             goal=topic or "",question="" if i else "폭설로 취소 되었다는 연락받음",barge=True,
             autonomous=bool(i),fixedFirst=not i,speaker="original")
    session=ProjectStream(socket,cfg)
    print("CASE",i,topic,flush=True)
    try:
        await session.run()
    finally:
        await session.close()
    from admin.operations import supervisor
    if supervisor.tasks:
        await asyncio.gather(*list(supervisor.tasks))
    print("SUPERVISOR",session.dialogue.call.audit_id,flush=True)
    errors=[e for e in socket.events if e["type"]=="error"]
    if errors or not socket.events or socket.events[-1]["type"]!="end" or not socket.events[-1].get("result"):
        raise RuntimeError(f"미완료 통화 {i}: {errors}")
    stem=out/f"call-{i}"
    stem.with_suffix(".json").write_text(json.dumps(socket.events,ensure_ascii=False,indent=2),"utf8")
    with wave.open(str(stem.with_suffix(".wav")),"wb") as w:
        w.setparams((1,2,24000,0,"NONE",""))
        for raw in socket.audio:
            w.writeframes(raw)
            w.writeframes(bytes(9600))
    subprocess.run(["ffmpeg","-loglevel","error","-i",str(stem.with_suffix(".wav")),"-b:a","96k",str(stem.with_suffix(".mp3"))],check=True)


async def main():
    topics=["폭설로 취소된 국내여행의 계약금 환급 받기","국내 숙박 여행을 개인 사정으로 출발 이틀 전에 취소할 때 위약금 줄이기","잔금 납부 기한 연장 협의"]
    out=Path("call-results")/time.strftime("gaeul-%Y%m%d-%H%M%S")
    out.mkdir()
    print(out,flush=True)
    model=LocalModel(compact=True,startup_timeout=240)
    try:
        for i,topic in enumerate(topics,1):
            await run(model,out,i,topic)
    finally:
        model.close()


if __name__=="__main__":
    with patch.dict(os.environ,OPENAI_API_KEY=""):
        asyncio.run(main())
