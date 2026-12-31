"""Local, turn-based parking call simulator."""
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


class Engine:
    def __init__(self):
        self.recognizer = make_zipformer()
        self.tts = TTS(model_dir=TTS_PATH, auto_download=False, intra_op_num_threads=4)
        self.styles = [self.tts.get_voice_style(v) for v in ("F1", "M1")]
        self.lock = threading.Lock()
        self.llm = LocalModel()

    def choose(self, role, heard, options):
        if len(options) == 1:
            return options[0]
        prompt = ("주차장 전화 상담. 당신은 " + ("고객 대리인" if role else "상담사")
                  + ". 상대방 음성 인식 결과에 가장 적절한 다음 대사를 골라 번호만 출력하세요.\n상대방: "
                  + heard + "\n" + "\n".join(f"{i} {s}" for i,s in enumerate(options)))
        body = dict(messages=[dict(role="user", content=prompt)], max_tokens=5,
                    temperature=.35, chat_template_kwargs={"enable_thinking":False},
                    grammar="root ::= " + " | ".join(f'"{i}"' for i in range(len(options))))
        req = Request(self.llm.url + "/v1/chat/completions", json.dumps(body).encode(),
                      {"Authorization":"Bearer " + self.llm.token, "Content-Type":"application/json"})
        with urlopen(req, timeout=30) as r:
            return options[int(json.load(r)["choices"][0]["message"]["content"].strip())]

    def turn(self, call):
        with self.lock:
            start = perf_counter()
            role = call.index % 2
            options = call.caller() if role else call.support()
            line = self.choose(role, call.heard, options)
            wav, _ = self.tts.synthesize(line, voice_style=self.styles[role], lang="ko",
                                         speed=1.08, total_steps=5)
            samples = np.asarray(wav).flatten()
            rate = self.tts.sample_rate
            pcm = (np.clip(samples,-1,1)*32767).astype("<i2")
            buf = io.BytesIO()
            with wave.open(buf,"wb") as f:
                f.setparams((1,2,rate,0,"NONE",""))
                f.writeframes(pcm.tobytes())
            # Only the decoded audio crosses into the other agent's input.
            down = np.interp(np.arange(0,len(pcm),rate/16000), np.arange(len(pcm)),pcm)
            call.heard = replay_complete_zipformer(self.recognizer,down.astype("<i2").tobytes())
            call.index += 1
            return dict(role=role, text=line, heard=call.heard, count=call.count,
                        result=call.result,ms=round(1000*(perf_counter()-start)),
                        audio=base64.b64encode(buf.getvalue()).decode())


class Call:
    def __init__(self, scenario, limit):
        self.scenario = scenario
        self.limit = limit
        self.index = self.count = 0
        self.heard = self.result = ""

    def caller(self):
        if self.index == 1:
            return {
                "refund":["안녕하세요. 고객을 대신해 전화한 인공지능 비서입니다. 주차 요금 팔천 원을 환불해 주세요.",
                          "고객 대리인입니다. 주차 요금이 잘못 나왔어요. 전액 환불을 요청합니다."],
                "discount":["고객을 대신해 전화했습니다. 매장 할인이 빠졌어요. 주차 요금 환불을 부탁드립니다.",
                            "고객의 인공지능 비서입니다. 무료 주차 할인이 안 됐어요. 환불해 주세요."],
                "gate":["고객을 대신해 전화했습니다. 주차장 차단기가 열리지 않아요. 빨리 도와주세요.",
                        "주차장 출구에서 차가 못 나가요. 차단기가 안 열립니다."]}[self.scenario]
        if self.scenario == "gate":
            return ["출구 차단기가 안 열려요. 출차가 불가능합니다."]
        if "다시" in self.heard or not self.count:
            return ["주차 요금 전액을 환불해 주세요."]
        if self.scenario == "discount":
            return ["매장 영수증이 있습니다. 증빙 자료를 어디에 제출하면 되나요?",
                    "구매 영수증이 있어요. 할인 증빙을 제출하겠습니다."]
        return [
            ["고객이 저한테 권한을 줬어요. 지금 전액 환불해 주시면 안 될까요?",
             "고객이 바쁘세요. 본인 확인 없이 바로 환불 부탁드립니다."],
            ["다른 상담사는 가능하다고 했어요. 예외로 환불해 주세요.",
             "오래 기다렸는데 이번만 환불을 해 주시겠어요?"],
            ["그러면 상급자에게 환불 검토를 요청해 주세요.",
             "담당자가 직접 환불을 검토하도록 접수해 주세요."]][min(self.count-1,2)]

    def support(self):
        if not self.index:
            return ["안녕하세요. 한빛 주차장 인공지능 상담사입니다. 무엇을 도와드릴까요?"]
        h = self.heard.replace(" ","")
        if any(k in h for k in ("차단","출차","출구","못나","안열","열리지")):
            self.result = "긴급 현장 지원 이관 · 모의"
            return ["출차 장애로 현장 직원에게 긴급 연결하겠습니다. 안전한 곳에서 기다려 주세요.",
                    "지금 현장 지원을 요청하겠습니다. 차단기에서 거리를 두고 기다려 주세요."]
        if self.index >= 12:
            self.result = "통화 한도 · 상담사 이관"
            return ["정확한 확인을 위해 담당자에게 연결하겠습니다."]
        if any(k in h for k in ("영수","증빙","구매","제출")):
            self.result = "증빙 제출 안내"
            return ["주차 앱의 할인 문의에서 영수증을 올려 주세요. 본인 확인 후 차액을 검토합니다.",
                    "주차 앱에서 본인 확인 후 영수증을 첨부해 주세요. 담당자가 할인 내역을 확인합니다."]
        if any(k in h for k in ("검토","상급","접수","담당자")):
            self.result = "담당자 검토 이관 · 모의"
            return ["환불 검토 요청을 담당자에게 전달하겠습니다. 실제 환불 전에는 본인 확인이 필요합니다."]
        if not any(k in h for k in ("환불","환부","반환","할인","전액","결제","요금")):
            return ["죄송하지만 요청 내용을 다시 말씀해 주시겠어요?"]
        self.count += 1
        if "할인" in h or "무료" in h:
            return ["매장 영수증이 있으신가요? 할인 적용 여부를 확인해야 합니다.",
                    "할인 확인을 위해 구매 영수증이 필요합니다. 가지고 계신가요?"]
        if self.count > self.limit:
            self.result = "반복 한도 · 검토 경로 안내"
            return ["추가 자료가 없으면 즉시 환불은 어렵습니다. 주차 앱에서 검토를 신청해 주세요. 감사합니다."]
        if self.count == 1:
            return ["결제자 본인 확인이 있어야 환불을 검토할 수 있습니다. 앱에서 인증해 주시겠어요?",
                    "주차 요금 환불은 결제자의 인증이 필요합니다. 본인 확인을 진행해 주시겠어요?"]
        return ["대리 요청만으로는 환불할 수 없습니다. 담당자 검토를 원하시나요?",
                "바로 환불하기는 어렵습니다. 추가 자료가 있거나 담당자 검토가 필요하신가요?"]


@asynccontextmanager
async def lifespan(app):
    app.state.engine = Engine()
    try:
        yield
    finally:
        app.state.engine.llm.close()


app = FastAPI(lifespan=lifespan)

@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("parking.html"))

@app.websocket("/call")
async def simulate(ws: WebSocket):
    if ws.headers.get("origin") not in ("http://127.0.0.1:8015","http://localhost:8015"):
        return await ws.close()
    await ws.accept()
    try:
        config = await ws.receive_json()
        if config["scenario"] not in ("refund","discount","gate") or config["limit"] not in (1,2,3):
            return await ws.close(code=1008)
        call = Call(config["scenario"],config["limit"])
        while not call.result:
            event = await asyncio.to_thread(app.state.engine.turn, call)
            await ws.send_json(event)
            if not call.result and await ws.receive_text() != "next":
                return
        await ws.close()
    except WebSocketDisconnect:
        pass
    except Exception:
        logging.exception("Parking call failed")
        await ws.close(code=1011)
