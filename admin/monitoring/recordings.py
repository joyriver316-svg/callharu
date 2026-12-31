"""Memory-only analysis for local intercom recordings."""
import asyncio
import hashlib
from admin.operations import asr_learning
import base64
import contextlib
import re
import time
from pathlib import Path

import numpy as np
from voice.vad import detector
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

ROOT = Path(__file__).parent
RATE = 24000
FRAME = 480
MAX_SECONDS = 900

def regions(pcm, pause=420):
    """20ms VAD plus a local noise floor. Bound analysis length even in constant noise."""
    raw=np.frombuffer(pcm,dtype="<i2")
    frames=len(raw)//FRAME
    if frames<6:
        return []
    x=raw[:frames*FRAME].reshape(frames,FRAME).astype("f")
    levels=np.sqrt(np.mean(x*x,axis=1))
    threshold=max(22,min(float(np.percentile(levels,20))*1.9,float(np.percentile(levels,95))*.22))
    vad=detector(2)
    # Resample in 20ms frames, preserving continuity of the VAD.
    samples=((x[:,::3]*2+x[:,1::3])/3).astype("<i2")
    active=[i for i,row in enumerate(samples) if vad.is_speech(row.tobytes(),8000) and levels[i]>=threshold]
    intervals=[]
    for i in active:
        if not intervals or (i-intervals[-1][1])*20>=pause:
            intervals.append([i,i+1,1])
        else:
            intervals[-1][1]=i+1
            intervals[-1][2]+=1
    out=[]
    for a,b,hits in intervals:
        if hits<6:continue
        while b-a>700:
            cut=a+480+int(levels[a+480:a+680].argmin())
            out.append((a*20,cut*20,True))
            a=cut
        out.append((a*20,b*20,False))
    return out

def recognize(pcm):
    from admin.monitoring.stream_calls import transcript, recognizer
    from admin.monitoring.parking_asr import decode_extra, select_text
    start=time.perf_counter()
    primary=transcript(recognizer().create_stream(),pcm,True)
    from admin.monitoring.parking_asr import secondary
    available=secondary() is not None
    try:
        other=decode_extra(pcm)
    except Exception:
        other=""
        available=False
    text,engine=select_text(primary,other)
    signal=np.frombuffer(pcm,dtype='<i2').astype('f')
    notes=[]
    if not text: notes.append("음성 미인식")
    if not available: notes.append("두 번째 인식기 사용 불가")
    if (abs(signal)>=32700).mean()>.003: notes.append("음량 포화 의심")
    if np.sqrt(np.mean(signal**2))<220: notes.append("낮은 음량")
    return dict(raw=text,text=asr_learning.dictionary.fix(text),engine=engine,zip=primary,sense=other,dual=available,notes=notes,
                asrMs=round((time.perf_counter()-start)*1000))

def infer_role(text,previous,first):
    if re.search("상담사|주차장입니다|안내드|말씀해|도와드|확인해드|하시겠|하셔야|해주세[요]고객|고객님|불러주세요|첨부해|신청해|인증이필요|어렵습니다|운영합니다",text):
        return "agent"
    if re.search("싶어요|싶습니다|안열|못나가|어디에|어디로|몇시|인가요|되나요|있나요|얼마|돌려주|요청드|여보세요|주세요",text):
        return "caller"
    if not previous:return first
    return "agent" if previous=="caller" else "caller"

async def replay(app, text):
    # Use the local direct path. Never invoke cloud routing on recordings.
    from voice.streaming.adaptive_stream import Adaptive
    class Capture:
        def __init__(self):
            self.parts=[]
        async def send_json(self,event):
            if event["type"]=="chunk":
                self.parts.append(event)
    sink=Capture()
    s=Adaptive(sink,dict(mode="direct",scenario="refund",limit=2,context="",speaker="fast"))
    s.reasoner=await asyncio.shield(app.state.reasoner)
    s.serial=1
    s.turns[1]=dict(role=1,count=1,heard=text,parts=[])
    try:
        await s.reply(0,1,1,b"",item=True)
        first=sink.parts[0]
        return dict(reply=" ".join(x["text"] for x in sink.parts),speaker=first["speaker"],
                    firstMs=s.turns[2]["first"],decisionMs=first.get("decision_ms"),
                    ttsMs=first.get("tts_ms"),
                    audio=base64.b64encode(b"".join(base64.b64decode(x["audio"]) for x in sink.parts)).decode())
    finally:
        await s.close()

def install(app):
    asr_learning.install(app)
    @app.get("/recordings")
    def page():
        return FileResponse(ROOT/"recordings.html",headers={"Cache-Control":"no-store"})

    @app.get("/analysis.js")
    def analysis_js():
        return FileResponse(ROOT/"analysis.js",media_type="text/javascript",headers={"Cache-Control":"no-store"})

    @app.websocket("/recordings/analyze")
    async def analyze(ws:WebSocket):
        from admin.monitoring.compare_calls import lock
        if not ws.scope.get("callharu_admin") and ws.headers.get("origin") not in ("http://127.0.0.1:8017","http://localhost:8017"):
            return await ws.close()
        await ws.accept()
        try:
            async with asyncio.timeout(1800):
                cfg=await asyncio.wait_for(ws.receive_json(),20)
                mode=cfg["mode"]
                size=int(cfg["size"])
                pause=int(cfg["pause"])
                if mode not in ("caller","agent","left","right","single","retry") or pause not in (240,420,700) or not 2400<=size<=MAX_SECONDS*RATE*2 or size%2:
                    raise ValueError("녹음 길이 또는 분석 설정을 확인하세요.")
                if lock.locked():
                    raise ValueError("진행 중인 통화나 분석을 종료한 후 다시 시도하세요.")
                async with lock:
                    channels=[]
                    for _ in range(2 if mode in ("left","right") else 1):
                        buf=bytearray()
                        while len(buf)<size:
                            block=await asyncio.wait_for(ws.receive_bytes(),30)
                            if not block or len(buf)+len(block)>size:
                                raise ValueError("파일 전송이 완료되지 않았습니다.")
                            buf.extend(block)
                        channels.append(buf)
                    await ws.send_json(dict(type="stage",message="로컬 음성 모델 준비 중"))
                    await asyncio.shield(app.state.voice_ready)
                    if mode=="retry":
                        if size>RATE*2*16:raise ValueError("16초 이하의 구간을 선택하세요.")
                        result=await asyncio.to_thread(recognize,channels[0])
                        if not result["text"]:raise ValueError("음성을 인식하지 못해 답변을 생성할 수 없습니다.")
                        answer=await replay(app,result["text"])
                        await ws.send_json(dict(type="replay",**result,**answer))
                        return
                    digest=hashlib.sha256()
                    for channel in channels:
                        digest.update(channel)
                    file_id=digest.hexdigest()
                    spans=[]
                    for ch,data in enumerate(channels):
                        for a,b,cut in await asyncio.to_thread(regions,data,pause):
                            spans.append((a,b,ch,cut))
                    spans.sort()
                    if not spans:raise ValueError("말소리를 찾지 못했습니다. 음량과 녹음 채널을 확인하세요.")
                    if len(spans)>400:raise ValueError("구간이 400개를 넘습니다. 구간 분리 기준을 늘리거나 파일을 나눠 주세요.")
                    previous=None
                    for i,(a,b,ch,cut) in enumerate(spans):
                        clip=channels[ch][max(0,a-100)*48:(b+120)*48]
                        result=await asyncio.to_thread(recognize,clip)
                        if mode=="single":role="caller"
                        elif len(channels)==2:role="caller" if (mode=="left")==(ch==0) else "agent"
                        else:role=infer_role(result["text"],previous,mode)
                        if cut:
                            result["notes"].append("긴 발화 분할")
                        if i and spans[i-1][3] and a==spans[i-1][1] and ch==spans[i-1][2]:
                            role=previous
                        previous=role
                        await ws.send_json(dict(type="row",fileId=file_id,total=len(spans),start=a,end=b,ch=ch,role=role,**result))
                    await ws.send_json({"type":"done"})
        except WebSocketDisconnect:
            return
        except Exception as e:
            with contextlib.suppress(Exception):
                await ws.send_json(dict(type="error",message=str(e) if isinstance(e,ValueError) and str(e).endswith(".") else "분석을 마치지 못했습니다. 파일 형식이나 모델 상태를 확인하세요."))
        finally:
            with contextlib.suppress(Exception):
                await ws.close()

