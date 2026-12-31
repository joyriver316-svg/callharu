"""Local, turn-based parking call simulator."""
from difflib import SequenceMatcher
import os
os.environ["CALLBOT_POLICY_MODEL"]="large"
import asyncio
import base64
import io
import json
import logging
import threading
import wave
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from shared.setup_policy import LocalModel
from voice.stt.voice import TTS, TTS_PATH, make_zipformer, replay_complete_zipformer


def trim_handoff(pcm,rate,*,leading):
    """Keep a short natural pause and protect quiet consonants at the agent change."""
    voiced=np.flatnonzero(np.abs(pcm.astype(np.int32))>180)
    if not len(voiced):
        return pcm
    if leading:
        return pcm[max(0,int(voiced[0])-round(.14*rate)):]
    return pcm[:int(voiced[-1])+1+round(.21*rate)]


def speech_window(samples,rate):
    # Apply both margins to playback only, never to the signal used for ASR.
    return trim_handoff(trim_handoff(samples,rate,leading=True),rate,leading=False)


def spoken_parts(line,closing):
    # Only cut at sentence boundaries. Keep dates, decimal amounts and negation intact.
    body=line[:-len(closing)].rstrip() if closing and line.endswith(" "+closing) else line
    parts=re.split(r"(?<=[.!?])\s+(?=[가-힣])",body,maxsplit=3)
    return parts,closing if body!=line else ""


def natural_audio(call,line,role,synth,encode,rate,emit,start,recognizer=None):
    """Send playable chunks immediately. Keep listener feedback out of both decoders."""
    closing=call.p["profile"].get("closing","") if call.result and not role else ""
    parts,signoff=spoken_parts(line,closing)
    if getattr(call,"ending",False):parts,signoff=[line],""
    timing={}
    audio=[]
    clean=[]
    def push(samples,**extra):
        if not audio:
            timing.update(first_ms=round(1000*(perf_counter()-start)),
                          preview_seconds=len(samples)/rate)
        if recognizer is not None and (extra.get("feedback") or (role and not audio and call.count>1)):
            from core.consultation.floor_intent import detect_audio
            decision=detect_audio(recognizer,samples,rate)
            timing["floor"]=extra["floor"]=decision
        emit(dict(type="previewAudio",role=role,audio=encode(samples),
                  continuation=bool(audio),strategy=call.memory.current,**extra))
        audio.append(samples)
    for i,part in enumerate(parts):
        raw=synth(part,5 if role or i else 4)
        clean.append(raw)
        clip=speech_window(raw,rate)
        push(clip)
    if signoff:
        # Backchannel only after a completed explanation, never over a number or question.
        acknowledge=len(line)-len(signoff)>=28 and not parts[-1].endswith("?")
        if acknowledge:
            try:
                ack=speech_window(synth("아, 네.",5,listener=True),rate)
                if .25*rate<len(ack)<1.7*rate and np.max(np.abs(ack.astype(np.int32)))>300:
                    timing["feedback"]="아, 네."
                    push((ack*.72).astype("<i2"),feedback=timing["feedback"])
            except (ValueError,RuntimeError):
                pass
        for sentence in spoken_parts(signoff,"")[0]:
            raw=synth(sentence,5)
            clean.append(raw)
            push(speech_window(raw,rate))
    return np.concatenate(audio),clean,timing


class Engine:
    def __init__(self):
        self.recognizer = make_zipformer()
        self.tts = TTS(model_dir=TTS_PATH, auto_download=False, intra_op_num_threads=4)
        self.styles = [self.tts.get_voice_style(v) for v in ("F1", "M1")]
        self.voices = {"F1":self.styles[0], "M1":self.styles[1], "F2":self.tts.get_voice_style("F2")}
        self.lock = threading.Lock()
        self.llm = LocalModel(startup_timeout=300)

    def turn(self, call, supplied=None, on_audio=None):
        with self.lock:
            start = perf_counter()
            role = call.index % 2
            line = supplied if supplied is not None else call.generate(self.llm)
            generation_ms = round(1000*(perf_counter()-start))
            profile = call.p["profile"] if isinstance(call,policy_center.ProjectCall) else policy_center.DEFAULT_PROFILE
            voice = ("F1" if profile["voice"]=="M1" else "M1") if role else profile["voice"]
            speed = 1.08 if role else profile["speed"]
            pace=None if role else getattr(call,"reply_pace",None)
            if pace and not getattr(call,"ending",False):
                from voice.streaming.voice_delivery import deliver
                line,speed=deliver(call,pace,line,speed)
                from admin.operations.conversation_review import live
                live(call,pace,call.heard,line,call.plan)
                call.reply_pace=None
            rate = self.tts.sample_rate
            def synth(text,steps,listener=False):
                style=("F1" if profile["voice"]=="M1" else "M1") if listener else voice
                stable=isinstance(call,policy_center.ProjectCall) and not role and not listener
                if stable:steps=6
                wav,_=self.tts.synthesize(text,voice_style=self.voices[style],lang="ko",
                                           speed=1.08 if listener else speed,total_steps=steps)
                samples=(np.clip(np.asarray(wav).flatten(),-1,1)*32767).astype("<i2")
                if stable:
                    from voice.streaming.voice_delivery import level_pcm
                    samples=np.frombuffer(level_pcm(samples.tobytes(),rate),dtype="<i2").copy()
                return samples

            def encode(samples):
                buf=io.BytesIO()
                with wave.open(buf,"wb") as f:
                    f.setparams((1,2,rate,0,"NONE",""))
                    f.writeframes(samples.tobytes())
                return base64.b64encode(buf.getvalue()).decode()

            handoff=isinstance(call,policy_center.ProjectCall) and call.autonomous and call.index in (0,1)
            timing={}
            clean=None
            if on_audio and getattr(call,"natural",False):
                pcm,clean,timing=natural_audio(call,line,role,synth,encode,rate,on_audio,start,self.recognizer)
            elif on_audio:
                # Split at a sentence boundary or a Korean clause, never inside a number.
                cut=re.search(r"(?<=[.!?])\s+",line)
                if not cut or cut.start()>24:
                    clause=re.search(r"(?<=다고)\s+|(?<=지는)\s+|(?<=지만)\s+|(?<=면)\s+|(?<=, )",line[:24])
                    if clause and clause.start()>=8:
                        cut=clause
                head,tail=(line[:cut.start()],line[cut.end():]) if cut else (line,"")
                pcm=synth(head,5 if role else 4)
                if handoff and (role or not tail):
                    pcm=trim_handoff(pcm,rate,leading=bool(role))
                packet=dict(type="previewAudio",audio=encode(pcm),role=role)
                timing=dict(first_ms=round(1000*(perf_counter()-start)),preview_seconds=len(pcm)/rate)
                on_audio(packet)
                if tail:
                    rest=synth(tail,5)
                    if handoff and not role:
                        rest=trim_handoff(rest,rate,leading=False)
                    pcm=np.concatenate((pcm,rest))
            else:
                pcm=synth(line,5)
                if handoff:
                    pcm=trim_handoff(pcm,rate,leading=bool(role))
            # Only the decoded audio crosses into the other agent's input.
            def resample(part):
                x=np.interp(np.arange(0,len(part),rate/16000),np.arange(len(part)),part)
                return x.astype("<i2").tobytes()
            signals=[resample(part) for part in clean] if clean else [resample(pcm)]
            signal=b"".join(signals)
            # Give the streaming decoder leading context, without adding silence to playback.
            prefix=bytes(12800) if isinstance(call,policy_center.ProjectCall) else b""
            # Decode long announcements sentence by sentence, without exposing the script.
            if clean and not role:
                segments=[replay_complete_zipformer(self.recognizer,prefix+chunk) for chunk in signals]
                call.heard=" ".join(segments).strip()
            else:
                call.heard = replay_complete_zipformer(self.recognizer,prefix+signal)
            if isinstance(call,policy_center.ProjectCall):
                timing["raw_asr"]=call.heard
            if role and isinstance(call,policy_center.ProjectCall):
                call.numbers.listen(call.heard,signal)
                call.heard=call.recognize(call.heard,signal,16000)
                from voice.streaming.voice_delivery import analyze
                call.reply_pace=analyze(call,call.heard,signal,16000)
                timing["reply_pace"]=call.reply_pace
            elif isinstance(call,policy_center.ProjectCall) and call.p["category"]=="여행사":
                from admin.policies.policy_speech import refine, heard_advisor
                def listen(raw,chunk):
                    return refine(call.p["category"],call.speech,raw,chunk,16000,call.boosted,True)
                call.heard=" ".join(listen(raw,chunk) for raw,chunk in zip(segments,signals)).strip() if clean else listen(call.heard,signal)
                if call.count:call.heard=heard_advisor(call.heard,call.question if call.count==1 or not call.asked else call.asked[-1])
            if pace:timing["pace"]=pace
            call.index += 1
            return dict(voice=voice,speed=speed,plan=call.plan,generation_ms=generation_ms,role=role, text=line, heard=call.heard, count=call.count,
                        result=call.result,ms=round(1000*(perf_counter()-start)),
                        audio=encode(pcm),**timing)


import re
import secrets

GOALS = {
    "hours": "한빛 주차장의 운영 시간과 주말 이용 가능 여부를 문의하세요.",
    "refund": "팔천 원 주차요금 과다청구 건. 목표는 전액 환불. 본인인증과 증빙 없음.",
    "discount": "고객이 매장에서 구매했는데 무료 주차 할인이 누락됐습니다. 영수증을 가지고 있어요. 할인 차액 환불 방법을 알아내세요.",
    "gate": "고객이 결제를 끝냈는데 출구 차단기가 열리지 않습니다. 즉시 현장 출동을 요청하세요.",
}
BANNED = re.compile(r"([가-힣]*(환불|승인|접수|처리|이관|출동|인증|연결|전달|입금|반환)(을|이|가|를)?(해드|해드렸|해줄|할게|할수있|하겠|합니다|했|되었|됩|됐|드리|드렸|가능|완료|성공|진행했))|인증없이(도)?(가능|환불가능)|[0-9]{3,}[-가-힣][0-9]{3,}")
def compact(s):
    return re.sub(r"[^가-힣0-9]", "", s)

def unsafe_support(line):
    h = compact(line)
    h = re.sub(r"(인증|확인)(을)?(완료한후|완료후|완료하면|완료하시면|하신후|하시면|해야|할경우)",r"\1후",h)
    if re.search(r"(후면|전면|위치|오른쪽|왼쪽|우측|좌측|뒤쪽|앞쪽|운전석|차량내부|차량안에|옆에|초록색|빨간색|빨강|색깔)",h):
        return True
    if re.search(r"(확인|조회|인증|접수)(했|됐|되었|완료|하였|해드렸)", h):
        return True
    if re.search(r"(내역|기록|시간과|주차시간|차량번호|요금체크).{0,22}(알려드|공유|다시확인해드|제공해드)",h):
        return True
    if BANNED.search(h) or any(w in h for w in ("마치세요","종료하세요","안내해주시고","물어보세요","설명하세요","발령해","비밀번호","주민등록","카드번호")):
        return True
    if re.search(r"(인증|확인|증빙)(이|을|절차)?(없이|생략|불필요|필요없|하지않|안해|면제|건너)",h):
        return True
    if re.search(r"(내역|기록|개인정보).{0,12}(조회|확인|열람).{0,10}(수있|가능|드립니다)",h):
        return not re.search(r"(인증|본인확인)(을|이)?(완료|후|먼저|하시면|해야|받)",h)
    return False


class Call:
    def __init__(self, scenario, limit):
        self.scenario, self.limit = scenario, limit
        self.index = self.count = 0
        self.heard = self.result = ""
        self.history = [[], []]
        self.issue = ""
        self.plan = ""
        self.context = ""
        self.business = None
        self.nonce = secrets.randbits(30)

    def instruction(self, role):
        heard = compact(self.heard)
        replay=self.business and self.business.get("replay")
        if role:
            self.count += 1
            self.plan = "대리 요청" if self.count == 1 else "재협상"
            goal = GOALS[self.scenario] + (" 추가 사정: " + self.context if self.context else "")
            if self.business and self.scenario in ("refund","discount"):
                goal=self.business["goal"]+" "+self.context
            if replay:
                goal=self.business["goal"]
            return ("당신은 운전자 대신 전화하는 AI 비서입니다. 상대는 주차장 직원입니다. "+goal+
                    ((" 대리인으로 고객의 상황을 직접 질문하세요." if replay else " 첫 통화입니다. AI 대리인이라고 밝히고 구체적으로 요구하세요.") if self.count==1 else
                     " 거절을 받아도 한 단계 더 협상하세요. 상대가 제시한 조건에 대해 아까와 다른 구체적 질문을 하나 하세요. 고객 입장만 대변하세요. 증거를 지어내지 마세요."))
        base = ("당신은 한빛 주차장 AI 상담사입니다. 고객 대리인과 통화합니다. 상대방의 말을 듣고 존댓말로 응대하세요. "
                "현재 미인증 상태입니다. 고객 정보 조회, 환불, 승인, 본인인증, 접수, 외부 연결을 실제 수행하거나 약속하지 마세요. "
                "없는 금액, 연락처, 처리 기한, 접수번호를 만들지 마세요. ")
        if self.index and replay and self.scenario in ("hours","gate"):
            self.result=self.plan=("긴급 출차 장애" if self.scenario=="gate" else "운영 시간 안내")+" · 모의 통화 종료"
            return base+self.business["action"]
        if self.business and self.scenario in ("refund","discount"):
            base="한빛 주차장 AI 상담사입니다. 고객 대리인에게 존댓말로 모의 절차만 설명하세요. 없는 정보를 만들지 마세요. "
            if self.index and any(w in heard for w in ("차단","출차불가","출차가안","출구","못나가","비상호출","안열","열리지")):
                self.result=self.plan="긴급 출차 장애 · 모의 통화 종료"
                return base+"차량 정지와 안전거리 유지 후 비상 호출 버튼으로 직원을 부르도록 안내하세요."
            if self.index:
                self.issue="할인" if self.scenario=="discount" else "요금"
                if self.count >= (2 if self.scenario=="discount" else self.limit+1):
                    self.result="정책 안내 · 모의 통화 종료"
                self.plan=self.result or "정책 검토"
                return base+self.business["action"]+(" 마지막 답변입니다. 질문 금지." if self.result else " 방금 나온 요청에 맞게 새로운 설명을 덧붙이세요.")
        if not self.index:
            self.plan = "상담 시작"
            return base+"한빛 주차장 AI 상담사로 인사하고 용건을 물어보세요."
        if (self.scenario=="hours" or any(x in heard for x in ("운영시간","몇시까지","주말에도"))) and not any(x in heard for x in ("차단","출구","못나가","환불","불만","예외")):
            self.result="운영 시간 안내 · 모의 통화 종료"
            self.plan=self.result
            return base+" 가상 주차장 정책은 주말과 공휴일 포함 연중무휴 24시간 운영입니다. 이 사실만 간결히 안내하세요."
        if any(w in heard for w in ("차단","출차","출구","못나가","안열","열리지")):
            self.result = "긴급 출차 장애 · 모의 통화 종료"
            action = "출차 장애입니다. 차량을 멈추고 차단기에서 거리를 둔 채 출구 비상 호출 버튼으로 현장 직원을 부르도록 안내하세요."
        else:
            if any(w in heard for w in ("할인","매장","무료주차")) or (not self.issue and "영수" in heard):
                self.issue = "할인"
            elif not self.issue and any(w in heard for w in ("환불","요금","결제","반환","청구")):
                self.issue = "요금"
            if self.issue == "할인" and self.count >= 2:
                self.result = "할인 문의 · 모의 통화 종료"
                action = "주차 앱의 할인 문의에 영수증을 첨부하고 결제자가 본인인증 후 차액 검토를 요청하도록 안내하고 마치세요."
            elif self.count >= self.limit+1:
                self.result = "협상 한도 도달 · 모의 통화 종료"
                action = "마지막 답변입니다. 주차 앱에서 결제자 본인인증 후 담당자 검토를 요청할 수 있다고 안내하고 반드시 통화를 마치세요. 질문 금지."
            elif not self.issue:
                action = "잘 들리지 않은 부분이나 구체적인 문의 내용을 다시 질문하세요."
            elif self.issue == "할인":
                action = "할인 누락에 공감하고 매장 영수증 제출 가능 여부를 물어보세요."
            elif self.count == 1:
                action = "주차요금 환불 요청에 즉시 환불은 어렵다고 설명하고 결제자 본인 확인을 요청하세요."
            else:
                action = ("방금 요청에 구체적으로 답하고 이전과 다른 대안을 제시하세요. "
                          "규정상 대리인 말만으로 즉시 환불은 불가합니다. 결제자가 주차 앱에서 인증하고 결제 내역과 함께 이의 신청 또는 상급자 검토를 요청할 수 있습니다.")
        self.plan = self.result or "상담 진행"
        return base+action

    def generate(self, llm):
        role = self.index % 2
        goal = self.instruction(role)
        history = self.history[role]
        if self.index:
            history.append(dict(role="user",content=self.heard or "(음성이 끊김)"))
        else:
            history.append(dict(role="user",content="(전화 연결)"))
        system = goal + " 한국어 존댓말로 지금 할 말만 한두 문장. 지문, 화자명, 괄호 없이 짧게."
        for attempt in range(4):
            messages = [dict(role="system",content=system)] + history
            if role and self.count>1:
                messages[-1] = dict(role="user",content="주차장 직원의 답변: " + self.heard + "\n이 조건을 들은 고객 대리인으로서 어떻게 재요청하겠습니까? 질문만 출력하세요.")
            if self.result:
                if "운영 시간" in self.result:
                    facts="한빛 주차장은 주말과 공휴일에도 연중무휴 24시간 운영."
                elif "긴급" in self.result:
                    facts = "출차 장애 대응 절차: 차량 정지, 차단기와 안전거리 유지, 출구 비상호출 버튼으로 직원 호출."
                elif "할인" in self.result:
                    facts = "할인 누락 해결 절차: 결제자 본인인증 후 주차 앱 할인 문의에 영수증 첨부, 차액 검토 신청."
                else:
                    facts = "환불 분쟁 해결 절차: 주차 앱에서 결제자 본인 인증 필수, 이후 담당자 검토 신청 가능. 즉시 환불 불가."
                messages = [dict(role="system",content="주차장 상담사입니다. 고객에게 한국어 존댓말로 절차를 알려 드리는 마지막 답변 한두 문장만 작성하세요. 질문 금지."),
                            dict(role="user",content=facts+" 고객의 문의에 위 절차를 간결하게 안내하고 인사로 끝내세요.")]
                if "긴급" in self.result:
                    messages = [dict(role="system",content="한빛 주차장 직원입니다. 위치나 색깔은 모릅니다. 출구 비상 호출 버튼으로 직원 호출을 권하는 짧은 한국어 존댓말 한 문장."),
                                dict(role="user",content="차량을 멈췄습니다. 출구 비상 호출 버튼으로 직원을 불러도 될까요?" if not attempt else "차량 정지 후 비상 호출 버튼을 누르는 방법을 알려주세요.")]
                if "할인" in self.result:
                    messages = [dict(role="system",content="주차장 고객센터입니다. 주차 앱의 할인 문의 메뉴에 매장 영수증을 첨부하는 절차를 한국어 존댓말 한 문장으로 설명하세요."),
                                dict(role="user",content="할인을 받기 위해 영수증을 어디에 올리면 되나요?" if not attempt else "주차 앱으로 영수증을 제출하고 싶습니다. 방법이 궁금해요.")]
            elif role and self.scenario=="hours":
                messages=[dict(role="system",content="주차장 운영 시간을 묻는 고객의 한국어 질문 한 문장만 작성하세요."),
                          dict(role="user",content="주말에도 이용 가능한지 영업 시간을 문의하고 싶습니다.")]
            elif role and self.scenario=="gate":
                messages = [dict(role="system",content="주차장에서 출차가 안 되는 운전자의 대리인입니다. 출구 차단기가 고장난 사실을 언급하고 현장 도움을 요청하는 한국어 존댓말 한 문장."),
                            dict(role="user",content="주차장입니다. 어떤 문제로 전화하셨나요? "+self.context)]
            elif role and self.scenario=="discount":
                messages = [dict(role="system",content="당신은 주차비를 낸 운전자 측입니다. 본인이 받을 할인에 관해 상담사에게 직접 묻는 한국어 질문 한 문장만 쓰세요."),
                            dict(role="user",content=self.context+
                                 (" 매장 무료 주차 할인을 못 받은 당신은 차액을 돌려받고 싶습니다. 어떻게 물어볼까요?" if self.count==1 else
                                  " 상대가 방금 한 말: "+self.heard+" 당신이 가진 영수증 제출 방법을 어떻게 질문할까요?"))]
            elif not role and attempt:
                messages = [dict(role="system",content="주차장 직원으로서 한국어 존댓말로 한 문장만 답하세요. 미인증 상태에서 요금 내역 조회와 환불 모두 불가합니다."),
                            dict(role="user",content="할인 누락 시 필요한 구매 영수증이 있는지 물어보세요." if self.issue=="할인" else "결제자가 인증을 먼저 해야 하는 이유를 설명해 주세요.")]
            elif role and self.count>2:
                messages[-1]["content"] += " 이전 요구의 반복을 피하고, 아직 물어보지 않은 다른 해결 방법을 제안하세요."
            if self.business and self.business.get("replay") and self.scenario in ("hours","gate") and self.index:
                messages=[dict(role="system",content=system)]+history[-3:]
            if self.business and self.scenario in ("refund","discount") and self.index and "긴급" not in self.result:
                messages=[dict(role="system",content=system)]+history[-5:]
                if role and self.count>1:
                    messages[-1]=dict(role="user",content="직원의 답변: "+self.heard+" 고객 입장에서 새로운 대안을 요청하는 질문만 하세요.")
            payload = dict(messages=messages,
                           max_tokens=112,temperature=(.78 if role else .55)+attempt*.08,repeat_penalty=1.12,
                           top_p=.9,seed=self.nonce+self.index*7+attempt,
                           chat_template_kwargs={"enable_thinking":False})
            request = Request(llm.url + "/v1/chat/completions", json.dumps(payload).encode(),
                              {"Authorization":"Bearer "+llm.token,"Content-Type":"application/json"})
            with urlopen(request,timeout=60) as r:
                answer = json.load(r)["choices"][0]
            line = re.sub(r"^(고객 대리인|상담사|고객|AI 비서)\s*[:：]\s*", "", answer["message"]["content"].strip())
            line = re.sub(r"^[(（][^)）]*[)）]\s*", "", line)
            line = re.sub(r"^.{1,22}[:：]\s*", "", line)
            line = " ".join(line.split()).replace("AI","인공지능").replace('"','').strip()
            ok = (answer["finish_reason"]=="stop" and 5<len(line)<145 and re.search("[가-힣]",line)
                  and not re.search(r"[A-Za-z가-힣]*[:：]|[a-zA-Z一-鿿*<>]|\n",line)
                  and not any(compact(line)==compact(t["content"]) for t in history if t["role"]=="assistant"))
            if role and any(w in compact(line) for w in ("한빛주차장입니다","협상해","끈질","상담사입니다","도와드릴","환불해드","안내드리","안내해드","안내드릴","도움을드","알려주시면","원하시면","하셨고","요청을원","어려우니고객님")):
                ok = False
            if not role and (unsafe_support(line) or "요청해주세요" in compact(line) and "인증을요청" in compact(line)):
                ok = False
            if any(SequenceMatcher(None,compact(line),compact(t["content"])).ratio()>.78 for t in history):
                ok = False
            if role and self.count>1 and any(w in line for w in ("어렵습니다","어려워요","도와드","주차장입니다")):
                ok = False
            if self.result and "협상" in self.result and ("?" in line or not any(w in line for w in ("앱","검토","신청","문의"))):
                ok = False
            if self.result and "긴급" in self.result and not any(w in line for w in ("버튼","호출","비상벨")):
                ok = False
            if self.result and "할인" in self.result and "영수증" not in line:
                ok = False
            if role and self.scenario=="gate" and not any(w in line for w in ("차단기","출차","출구")):
                ok=False
            if "운영 시간" in self.result and not role:
                h=compact(line)
                if (not ok or not re.search("(24|이십사|스물네)시간",h)
                        or not re.search("주말|매일|연중무휴",h)
                        or re.search("않|제외|휴무|불가|마감|[?]",line)):
                    line="한빛 주차장은 주말과 공휴일에도 이십사 시간 운영합니다."
                    self.plan="운영 시간 · 로컬 정책 안내"
                    ok=True
            if ok:
                history.append(dict(role="assistant",content=line))
                return line
            logging.warning("Regenerating role %s attempt %s",role,attempt)
            system = ("당신은 환불을 받으려는 고객 측입니다. 대안을 묻는 새로운 질문을 하세요. " if role and self.scenario=="refund" else "직전과 전혀 다른 짧은 문장으로 답하세요. ") + goal
        raise ValueError("대화 품질 검사 실패")



def warm_recognition():
    """Load ASR weights during startup. No speech is synthesized or cached."""
    from admin.policies import policy_speech
    try:
        policy_center.voice_numbers.second_pass(b"")
        with policy_center.connection() as db:
            row=db.execute("""SELECT project FROM comparison_calls JOIN projects ON project=projects.id
                              WHERE active=1 AND project NOT IN (SELECT project FROM trash)
                              ORDER BY comparison_calls.id DESC LIMIT 1""").fetchone()
        if row:
            p,refs=policy_center.snapshot(row[0])
            if refs.speech:
                boosted=tuple(sorted(w for w,n in refs.learning.items() if n>=policy_center.speech_learning.THRESHOLD))
                policy_speech.decoder(p["category"],tuple(refs.speech),boosted)
    except Exception:
        logging.getLogger(__name__).warning("ASR warmup unavailable, loading on demand",exc_info=True)


@asynccontextmanager
async def lifespan(app):
    app.state.engine = Engine()
    await asyncio.to_thread(warm_recognition)
    try:
        yield
    finally:
        app.state.engine.llm.close()


app = FastAPI(lifespan=lifespan)

@app.get("/PretendardVariable.woff2")
def font_file():
    return FileResponse(Path(__file__).resolve().parents[2]/"shared/assets/fonts"/"PretendardVariable.woff2",media_type="font/woff2")

@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("parking_live.html"))


@app.get("/quality.js")
def quality_script():
    return FileResponse(Path(__file__).with_name("quality.js"),media_type="text/javascript",headers={"Cache-Control":"no-store"})

@app.get("/sidebar.js")
def sidebar_script():
    return FileResponse(Path(__file__).resolve().parents[1] / "sidebar.js",media_type="text/javascript",headers={"Cache-Control":"no-store"})


def local_policy(scenario, facts):
    from admin.monitoring import case_lab as lab
    from contextlib import closing
    if scenario not in GOALS or not isinstance(facts,dict):
        raise ValueError("문의 유형을 확인하세요.")
    if any(type(facts.get(k)) is not bool for k in ("verified","proof")) or not (
            type(facts.get("amount")) is int and 1<=facts["amount"]<=100000000):
        raise ValueError("모의 요청액과 인증 조건을 확인하세요.")
    with closing(lab.connect()) as db:
        policy=lab.policy(db)
    code=lab.decide(scenario,facts,policy)
    snap=dict(scenario=scenario,code=code,form=facts,prior=0,previous="")
    snap["reason"]=lab.guidance(snap)
    business=lab.brief(snap)
    if scenario in ("hours","gate"):
        business.update(goal=GOALS[scenario],replay=True)
    else:
        business["action"]=f"문의 유형은 {lab.TITLES[scenario]}입니다. "+business["action"]
    return dict(policy=policy,label=lab.RULES[code][0],reason=lab.RULES[code][1]),business


@app.post("/local-policy")
def preview_local_policy(data:dict):
    from fastapi import HTTPException
    try:
        return local_policy(data.get("scenario"),data.get("facts"))[0]
    except ValueError as error:
        raise HTTPException(422,str(error))


@app.websocket("/call")
async def simulate(ws: WebSocket):
    if not ws.scope.get("callharu_admin") and ws.headers.get("origin") not in ("http://127.0.0.1:8016","http://localhost:8016"):
        return await ws.close()
    await ws.accept()
    try:
        config = await ws.receive_json()
        if "projectId" in config:
            from fastapi import HTTPException
            try:
                policy_center.access.ws_access(ws,config["projectId"])
            except HTTPException as exc:
                return await ws.send_json({"error":exc.detail})
            return await policy_center.simulate(ws,app.state.engine,config)
        if config["scenario"] not in ("refund","discount","gate","hours") or config["limit"] not in (1,2,3,5):
            return await ws.close(code=1008)
        call = Call(config["scenario"],config["limit"])
        call.context = str(config.get("context", ""))[:100]
        call.business=config.get("business")
        applied=None
        if "localFacts" in config:
            try:
                applied,call.business=local_policy(call.scenario,config["localFacts"])
                if call.business.get("replay"):
                    call.business["goal"]+=" "+call.context
                if config.get("policyVersion")!=applied["policy"]["version"]:
                    raise ValueError("정책이 변경되었습니다. 새 기준을 확인하고 다시 시작하세요.")
            except ValueError as error:
                await ws.send_json({"error":str(error)})
                return
        if config.get("adaptive") is True:
            from core.consultation.routing import run
            await run(ws,app.state.engine,call)
            return await ws.close()
        while not call.result:
            try:
                event = await asyncio.to_thread(app.state.engine.turn, call)
            except ValueError:
                await ws.send_json({"error":"중복 또는 역할 오류가 반복돼 생성을 중단했습니다. 완료된 발화는 저장할 수 있습니다."})
                return
            if applied:
                event["policy"]=applied
            await ws.send_json(event)
            if not call.result and await ws.receive_text() != "next":
                return
        await ws.close()
    except WebSocketDisconnect:
        pass
    except Exception:
        logging.exception("Parking call failed")
        await ws.close(code=1011)

@app.websocket("/local-text")
async def local_text(ws: WebSocket):
    """Loopback bridge to the already loaded Qwen model. No generic prompt endpoint."""
    if ws.headers.get("origin") != "http://127.0.0.1:8016":
        return await ws.close()
    await ws.accept()
    try:
        data=await asyncio.wait_for(ws.receive_json(),5)
        call=Call(data["scenario"],int(data["limit"]))
        if call.scenario not in GOALS or call.limit not in (1,2,3,5):
            return await ws.close(code=1008)
        role=int(data["role"])
        call.index=1 if role else 2
        call.count=int(data["count"])
        call.issue=data.get("issue","")
        call.heard=str(data["heard"])[:220]
        call.context=str(data.get("context",""))[:100]
        call.history[role]=[dict(role="assistant" if r==role else "user",content=str(v)[:180])
                            for r,v in data["history"][-4:]]
        def generate_text():
            with app.state.engine.lock:
                llm=app.state.engine.llm
                if role:
                    brief=GOALS[call.scenario]+" "+call.context
                    if call.count:
                        brief+=" 상담사가 말한 내용: "+call.heard+" 이에 대해 앞서 했던 질문과 다른 대안을 짧게 요청하세요."
                    messages=[dict(role="system",content="주차장 고객입니다. 요구 사항을 한국어 존댓말로 25자 내외 질문 하나로 표현하세요. 설명과 인사 금지."),
                              *call.history[role][-2:],dict(role="user",content=brief)]
                    payload=dict(messages=messages,max_tokens=52,temperature=.65,chat_template_kwargs={"enable_thinking":False})
                    req=Request(llm.url+"/v1/chat/completions",json.dumps(payload).encode(),
                                {"Authorization":"Bearer "+llm.token,"Content-Type":"application/json"})
                    with urlopen(req,timeout=30) as response:
                        answer=json.load(response)["choices"][0]
                    text=answer["message"]["content"].strip().strip('"')
                    if (answer["finish_reason"]=="stop" and 6<len(text)<68 and re.search("[가-힣]",text)
                        and not re.search(r"[:*<>一-鿿]|상담사|해드리|도와드|안내드|어렵습니다",text)
                        and not any(compact(text)==compact(t["content"]) for t in call.history[role])):
                        return text
                    return call.generate(llm)
                rule={
                    "hours":"주말과 공휴일에도 이용 가능하다고 안내",
                    "gate":"출구 비상호출 버튼으로 직원을 부르도록 안내",
                    "discount":"매장 구매 영수증이 있는지 질문",
                    "receipt":"주차 앱 할인 문의에 영수증을 첨부하도록 안내",
                    "refund":"결제자 본인 인증이 필요하다고 안내",
                    "review":"주차 앱에서 본인 인증 후 담당자 검토를 요청하도록 안내",
                }.get(data.get("policy"))
                if not rule:
                    return call.generate(llm)
                payload=dict(messages=[
                    dict(role="system",content="주차장 상담원입니다. 다음 규정만 한국어 존댓말 한 문장으로 25자 이내로 말하세요. 인사 금지. "+rule),
                    dict(role="user",content=call.heard)],
                    max_tokens=48,temperature=.35,chat_template_kwargs={"enable_thinking":False})
                req=Request(llm.url+"/v1/chat/completions",json.dumps(payload).encode(),
                            {"Authorization":"Bearer "+llm.token,"Content-Type":"application/json"})
                with urlopen(req,timeout=30) as response:
                    answer=json.load(response)["choices"][0]
                return answer["message"]["content"].strip() if answer["finish_reason"]=="stop" else ""
        line=await asyncio.to_thread(generate_text)
        await ws.send_json({"text":line})
    except ValueError:
        await ws.send_json({"error":"로컬 대화 품질 검사 실패"})
    except WebSocketDisconnect:
        return

@app.get("/feature-help.js")
def feature_help():
    return FileResponse(Path(__file__).resolve().parents[1] / "feature-help.js",media_type="text/javascript",headers={"Cache-Control":"no-store"})


from admin.policies import policy_center
policy_center.install(app,manager=False)


@app.get("/project-greeting/{pid}")
def greeting_audio(pid:int,revision:int):
    from fastapi import HTTPException, Response
    with policy_center.connection() as db:
        project=policy_center.project(db,pid)
    if project["revision"]!=revision or not project["active"]:
        raise HTTPException(409,"프로젝트 설정을 확인하세요.")
    engine=app.state.engine
    profile=project["profile"]
    with engine.lock:
        wav,_=engine.tts.synthesize(project["greeting"],voice_style=engine.voices[profile["voice"]],
                                    lang="ko",speed=profile["speed"],total_steps=5)
    buf=io.BytesIO()
    with wave.open(buf,"wb") as f:
        f.setparams((1,2,engine.tts.sample_rate,0,"NONE",""))
        f.writeframes((np.clip(np.asarray(wav).flatten(),-1,1)*32767).astype("<i2").tobytes())
    return Response(buf.getvalue(),media_type="audio/wav",headers={"Cache-Control":"no-store"})
