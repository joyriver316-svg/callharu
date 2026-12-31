"""Local-first streaming with per-turn escalation."""
import asyncio
import contextlib
import json
import re
import time
from admin.operations.asr_learning import dictionary
from admin.monitoring.parking_asr import decode_extra, select_text
from core.consultation.live_reason import classify, decision, first_clause

from websockets.asyncio.client import connect
from admin.monitoring.parking_live import Call, compact, unsafe_support
from core.consultation.routing import route
from admin.monitoring.stream_calls import Session, transcript, recognizer, split_phrase

# Each opening conveys a policy fact. Never use a filler to stop the latency clock.
POLICY={
    "hours":("매일 이십사 시간 운영합니다.", "주말과 공휴일에도 이용하실 수 있습니다.", "주말.*(가능|이용|운영)"),
    "gate":("차를 멈추고 차단기와 거리를 두세요.", "출구 비상 호출 버튼으로 직원을 불러 주세요.", "(호출|비상).*버튼"),
    "discount":("할인 누락은 구매 증빙이 필요합니다.", "매장 영수증을 가지고 계실까요?", "영수증.*(있|가지|소지|계)"),
    "receipt":("할인 차액은 본인 인증 후 검토할 수 있습니다.", "주차 앱 할인 문의에 영수증을 첨부해 주세요.", "앱.*영수증.*(첨부|올려)"),
    "refund":("즉시 환불은 어렵습니다.", "결제자 본인 인증이 필요합니다.", "결제자.*(인증|확인).*(필요|필수|주세요|주세|부탁)"),
    "review":("미인증 상태에서는 환불이 어렵습니다.", "주차 앱에서 본인 인증 후 담당자 검토를 요청해 주세요.", "앱.*인증.*검토"),
}

def policy_for(text,issue,count):
    h=compact(text)
    if re.search("차단|출구|못나가|안열|열리지|출차장애",h):
        return "gate"
    if re.search("운영시간|영업시간|몇시|주말|연중무휴|공휴일|오픈시간",h) and not re.search("환불|요금|할인|결제",h):
        return "hours"
    if "영수증" in h and re.search("어디|제출|첨부|올리",h):
        return "receipt"
    if issue=="할인" or re.search("할인|무료주차|영수증",h):
        return "receipt" if count>=2 else "discount"
    if re.search("환불|과다청구|돌려|반환",h) or issue=="요금" and "인증" in h:
        return "review" if count>=2 else "refund"
    return ""

def checked(kind,line):
    _,safe,pattern=POLICY[kind]
    if (not 5<len(line)<=55 or not re.search(pattern,compact(line)) or unsafe_support(line)
        or re.search(r"[0-9a-zA-Z:*]|않|없|불가능|불필요|면제|생략|불가|제외|못합|아닙|아니|승인|약속|완료|해드리",line)):
        return safe
    return line

def decode(pcm):
    return transcript(recognizer().create_stream(),pcm,True)

class Adaptive(Session):
    adaptive=True
    preview=None

    def clear_preview(self):
        if self.preview:
            self.preview.cancel()
            self.preview=None

    async def begin_preview(self):
        # Finish recognition at a tentative pause. No playback or external calls here.
        if self.asr is None:
            self.asr=recognizer().create_stream()
        raw=bytes(self.raw_mic)
        second=asyncio.create_task(asyncio.to_thread(decode_extra,raw))
        text=await asyncio.to_thread(transcript,self.asr,bytes(self.audio_buf),True)
        self.asr=None
        self.audio_buf.clear()
        async def estimate():
            best=text
            self.asr_name="Zipformer"
            try:
                extra=await asyncio.wait_for(second,.24)
                best,self.asr_name=select_text(text,extra)
            except Exception:
                pass
            corrected=dictionary.fix(best)
            if corrected!=best:
                self.asr_name+=" · 학습 교정"
                best=corrected
            if not best:
                return text,None
            try:
                return best,await asyncio.to_thread(classify,self.reasoner,best[:180])
            except Exception:
                return best,None
        self.preview=asyncio.create_task(estimate())

    async def local_text(self,n,call,kind="",predict=False):
        turn=self.turns[n]
        role=1 if predict else turn["role"]
        data=dict(self.cfg,role=role,heard=call.heard,count=turn["count"] if predict else turn["count"]-role,
                  issue=call.issue,policy=kind,context=self.cfg["context"] if role else "",
                  history=[] if predict else [(t["role"],t["heard"]) for i,t in self.turns.items()
                           if i<n-1 and t["heard"]][-4:])
        async with connect("ws://127.0.0.1:8016/local-text",origin="http://127.0.0.1:8016",
                           open_timeout=3,close_timeout=.2) as peer:
            await peer.send(json.dumps(data))
            return json.loads(await peer.recv()).get("text","")

    async def anticipate(self,n,call,pcm,phrase):
        # Only the first clause is available to the interrupting caller.
        from copy import copy
        request=copy(call)
        request.heard=await asyncio.to_thread(decode,pcm) or phrase
        return await self.local_text(n,request,predict=True)

    async def cancel(self):
        self.clear_preview()
        if self.prediction:
            self.prediction.cancel()
            with contextlib.suppress(Exception,asyncio.CancelledError):
                await self.prediction
            self.prediction=None
        await super().cancel()

    async def local(self,n,call,kind):
        from admin.monitoring.compare_calls import LabError
        turn=self.turns[n]
        role=turn["role"]
        if not role and not call.index:
            for phrase in ("한빛 주차장 인공지능 상담사입니다.","어떤 일로 전화 주셨나요?"):
                await self.chunk(n,phrase)
            return
        if not role and kind:
            opening=first_clause(kind,turn.get("detail",""),call.heard)
            if kind=="unknown":
                await self.chunk(n,opening)
                return
            _,safe,_=POLICY[kind]
            await self.chunk(n,opening)
            if turn.get("barge") and kind in ("refund","discount") and not call.result:
                self.prediction=asyncio.create_task(self.anticipate(n,call,turn["parts"][0][1],opening))
                await self.chunk(n,safe)
                return
            if kind=="hours" and turn.get("detail"):
                await self.chunk(n,"매일 이십사 시간 운영합니다.")
                return
            if kind=="receipt":
                await self.chunk(n,"결제자 인증 후 차액 검토를 신청하실 수 있습니다.")
                return
            duration=len(turn["parts"][0][1])/48000
            line=""
            with contextlib.suppress(Exception):
                line=await asyncio.wait_for(self.local_text(n,call,kind),max(1,duration-.25))
            line=checked(kind,line)
            await self.chunk(n,line)
            return
        if not role and not call.heard:
            await self.chunk(n,"문의 내용을 다시 한번 말씀해 주시겠어요?")
            return
        line=""
        if role and self.prediction:
            with contextlib.suppress(Exception):
                line=await self.prediction
            self.prediction=None
        if not line:
            line=await self.local_text(n,call)
        if not line:
            raise LabError("로컬 모델이 답변을 만들지 못했습니다. 로컬 서버를 확인하세요.")
        while line:
            part,rest=split_phrase(line)
            await self.chunk(n,part or line)
            line=rest.strip() if part else ""

    async def reply(self,role,count,prior,audio=None,item=None,barge=False):
        from admin.monitoring.compare_calls import elapsed
        start=time.perf_counter()
        self.serial+=1
        n=self.serial
        turn=self.turns[n]=dict(start=start,role=role,count=count,parts=[],heard="",result="")
        call=Call(self.cfg["scenario"],self.cfg["limit"])
        call.index=0 if not prior else (1 if role else 2)
        call.context=self.cfg["context"] if role else ""
        call.count=count
        call.issue=getattr(self,"issue","")
        if prior:
            if item:
                call.heard=self.turns[prior]["heard"]
            elif role and not count:
                call.heard="(전화 연결)"
            else:
                call.heard=await asyncio.to_thread(decode,audio)
                source=self.turns[prior]["heard"]
                if not call.heard or (not role and not policy_for(call.heard,"",count)
                        and route(call.heard,count,call.issue,getattr(self,"repeat_threshold",2))[0]=="local" and policy_for(source,"",count)):
                    # Synthetic speech has a verified source. Never substitute for a human.
                    call.heard=self.turns[prior]["heard"]
            if item:
                call.scenario="refund"
        if prior and not item and not role:
            call.heard=dictionary.fix(call.heard)
        choice,reason=("local","고객 대리인") if role else route(call.heard,count,call.issue,getattr(self,"repeat_threshold",2))
        limited=choice=="openai" and self.meter.local_only()
        if limited:choice="local"
        direct=self.cfg.get("mode")=="direct"
        if direct:
            choice="local"
            reason="직접 질문" if prior else "첫 인사"
        if not role and prior and self.cfg["scenario"]=="hours" and choice=="openai":
            call.scenario="refund"
        prompt=call.instruction(role)
        kind=""
        if prior and not role and call.heard and choice=="local":
            early=self.turns[prior].pop("estimate",None) if item else None
            code,ms=early or await asyncio.to_thread(classify,self.reasoner,call.heard[:180])
            kind,detail=decision(code,call.heard,call.issue)
            turn.update(decision_ms=ms,detail=detail,policy=kind)
            reason={"hours":"운영 시간","refund":"환불 제한","receipt":"증빙 제출","discount":"할인 증빙",
                    "gate":"현장 지원","review":"인증 절차","unknown":"정책 정보 부족"}[kind]
            if kind=="discount":
                call.issue="할인"
            elif kind in ("review","refund"):
                call.issue="요금"
        elif choice=="openai":
            kind=policy_for(call.heard,call.issue,count)
        if prior and not role and not call.heard:
            kind=""
            call.result=""
        if kind=="hours" and choice=="local":
            call.result="운영 시간 안내 · 모의 통화 종료"
        elif kind=="gate":
            call.result="긴급 출차 장애 · 모의 통화 종료"
        if direct:
            call.result=""
        if limited:
            from admin.models.ai_gateway import NOTICE
            reason=NOTICE
        self.issue=call.issue
        turn.update(barge=self.cfg.get("barge") and count==1 and not item,count=call.count,result=call.result,issue=call.issue,engine=choice,reason=reason)
        if choice=="openai":
            instructions=(prompt+" 직전 음성의 요청을 우선하세요. 한국어 존댓말 두 구절을 쉼표로 구분하고 50자 이내로 답하세요. "
                          "과거 발화는 참고만 하세요.\n"+self.history(prior))
            try:
                async with asyncio.timeout(24):
                    return await self.cloud(n,call,instructions,audio,None)
            except Exception:
                if self.peer:
                    peer,self.peer=self.peer,None
                    await self.meter.cancel(peer)
                    await peer.close()
                turn.update(engine="local",reason=reason+" · 응답 오류로 로컬 복귀")
                if turn["parts"]:
                    await self.chunk(n,"자세한 내용은 담당자에게 문의해 주세요.")
                else:
                    await self.local(n,call,kind or ("review" if call.issue=="요금" else ""))
        else:
            await self.local(n,call,kind)
        await self.ws.send_json(dict(type="end",id=n,role=role,first=turn["first"],
            total=elapsed(start),result=call.result,count=call.count))

    async def commit_local(self,n):
        estimate=None
        if self.final_text is not None:
            text,self.final_text=self.final_text,None
            self.asr_name="Zipformer"
            if not hasattr(self,"dialogue"):text=dictionary.fix(text)
        elif self.preview:
            text,estimate=await self.preview
            self.preview=None
        else:
            if self.asr is None:
                self.asr=recognizer().create_stream()
            text=await asyncio.to_thread(transcript,self.asr,bytes(self.audio_buf),True)
            self.asr_name="Zipformer"
            if not hasattr(self,"dialogue") and dictionary.fix(text)!=text:
                text=dictionary.fix(text)
                self.asr_name+=" · 학습 교정"
        if not hasattr(self,"dialogue"):
            await self.ws.send_json(dict(type="recognized",token=self.mic_token,text=text,asr=self.asr_name))
        count=1 if self.cfg.get("mode")=="direct" else self.turns.get(n,{}).get("count",0)+1
        self.serial+=1
        self.turns[self.serial]=dict(role=1,heard=text,parts=[],count=count,estimate=estimate)
        self.task=asyncio.create_task(self.generate(0,count,self.serial,bytes(self.raw_mic),item=True))

