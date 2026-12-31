"""Turn-level routing for the simulated parking support desk."""
import asyncio
import base64
import io
import os
import re
import time
import wave
from contextlib import AsyncExitStack

from fastapi import WebSocketDisconnect


def route(text, count, issue="",threshold=2):
    # Only use the recognized caller speech and current support state.
    h=re.sub(r"[^가-힣0-9]", "", text)
    if not count:
        return "local", "첫 인사"
    if re.search("차단기|출차불가|출구|못나가|안열|열리지",h):
        return "local", "출차 장애 · 현장 지원 우선"
    if not h:
        return "local", "음성 재확인"
    if re.search("상급|책임자|소비자원|법적|소송|배상|항의|민원|이의제기|부당|예외|특별히|이번만|강력|두번결제|중복결제|이중결제",h):
        return "openai", "예외 요청 또는 분쟁"
    if re.search("(인증|본인확인|증빙|영수증).{0,6}(없이|생략|면제|불가|어려|대체|안되|못하)|대안|우회|다른방법|다른절차|대신처리",h):
        return "openai", "인증 예외 또는 대안 협상"
    if re.search("영수증.{0,6}(어디|제출|첨부|있어|있습)|운영시간|몇시|시간당|기본요금|요금표|주차요금은얼마|할인방법|인증방법",h):
        return "local", "일반 절차·요금 안내"
    if count>=threshold and (issue=="요금" or re.search("환불|전액|거절|규정|근거|취소|재검토|재요청",h)):
        return "openai", "반복 환불 협상"
    return "local", "일반 문의·기본 정책"


def pcm24(event):
    import numpy as np
    with wave.open(io.BytesIO(base64.b64decode(event["audio"]))) as f:
        raw=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2")
        return np.interp(np.arange(0,len(raw),f.getframerate()/24000),np.arange(len(raw)),raw).astype("<i2").tobytes()


async def run(ws, engine, call):
    from admin.monitoring.compare_calls import MODEL, configure, speak, elapsed
    from core.usage.meter import Meter
    from websockets.asyncio.client import connect
    from admin.monitoring.parking_live import unsafe_support
    import hashlib
    from admin.operations.system_settings import current
    threshold=current()["repeat"]
    from admin.models import ai_gateway
    meter=Meter(ws,track=True)
    peer=previous=None
    async with AsyncExitStack() as stack:
        while not call.result:
            start=time.perf_counter()
            role=call.index%2
            choice,reason=("local","로컬 고객 대리인") if role else route(call.heard,call.count,call.issue,threshold)
            if choice=="openai" and meter.local_only():choice,reason="local",ai_gateway.NOTICE
            line=usage=notice=None
            if choice=="openai":
                try:
                    if not peer:
                        peer=await stack.enter_async_context(connect(
                            "wss://api.openai.com/v1/realtime?model="+MODEL,
                            additional_headers={"Authorization":"Bearer "+ai_gateway.key(),
                            "OpenAI-Safety-Identifier":hashlib.sha256(b"parking-lab-local-user").hexdigest()},
                            open_timeout=15,close_timeout=1,max_size=8000000))
                        await configure(peer,"marin",True)
                    prompt=call.instruction(0)
                    prior="\n".join(("고객" if x["role"]=="user" else "상담사")+" · "+x["content"]
                                    for x in call.history[0][-6:])
                    prompt+=" 직전 요청에 구체적으로 답하고, 통화 기록은 참고만 하세요.\n"+prior
                    _,candidate,_,_,usage=await asyncio.wait_for(
                        speak(peer,pcm24(previous),prompt,True,meter,0),60)
                    if len(candidate)>180 or unsafe_support(candidate):
                        raise ValueError("policy")
                    line=candidate
                    call.history[0].extend([dict(role="user",content=call.heard),dict(role="assistant",content=line)])
                except WebSocketDisconnect:
                    raise
                except Exception as error:
                    if peer:
                        await meter.cancel(peer)
                        await peer.close()
                        peer=None
                    choice="local"
                    notice="응답 정책 검사" if isinstance(error,ValueError) else "API 연결·응답 오류"
                    reason+=" · "+notice+"로 로컬 복귀"
            try:
                event=await asyncio.to_thread(engine.turn,call,line)
            except ValueError as error:
                await ws.send_json({"error":str(error)})
                return
            event.update(engine=choice,route_reason=reason,fallback=notice,usage=usage,
                         ms=elapsed(start),role=role)
            event["first_ms"]=event["ms"]
            await ws.send_json(event)
            previous=event
            if not event["result"] and await ws.receive_text()!="next":
                return

