"""Local Asterisk AudioSocket receiver. One port per enabled project."""
import asyncio
import contextvars
import logging
import struct
import re
import uuid
from datetime import datetime
from contextlib import suppress
from fastapi import HTTPException
from admin.policies import policy_center as c
from core.calls import call_privacy as privacy
from phone.handoff import phone_handoff as handoff
from phone import call_timing as timing

log=logging.getLogger(__name__)
NOTICE="인공지능 상담이며 담당자가 참여할 수 있습니다. 개인정보는 말씀하지 말아 주세요."
RECORDED="이 통화는 녹음되고 상담 기록으로 저장됩니다."
WRITTEN="상담 내용은 문자로 저장됩니다."
TRANSFER="담당자 연결을 시도하겠습니다. 잠시만 기다려 주세요."
PAYMENT_QUESTION="계약금과 잔금 중 어느 쪽의 납부 기한을 말씀하시나요?"
RETRY="잘 듣지 못했습니다. 다시 말씀해 주시겠어요?"
DEFER="지금은 담당자와 바로 연결할 수 없습니다. 상담 내용을 확인 요청으로 남기겠습니다."

async def frame(reader):
    kind,n=struct.unpack("!BH",await reader.readexactly(3))
    if n>8192:raise ValueError("oversize frame")
    return kind,await reader.readexactly(n)

def upsample(audio):
    import numpy as np
    x=np.frombuffer(audio,dtype="<i2")
    return np.interp(np.arange(len(x)*3)/3,np.arange(len(x)),x).astype("<i2").tobytes()

def synth(text,profile):
    import numpy as np
    from admin.monitoring.stream_calls import voice
    raw=voice(text,0,5,profile["voice"],profile["speed"])
    timing.mark("tts_unlock",tts_engine="local")
    x=np.frombuffer(raw,dtype="<i2")
    return x[:len(x)//3*3].reshape(-1,3).mean(axis=1).astype("<i2").tobytes()

def booking_turn(call,row,heard='',keys=''):
    booking=getattr(call,'booking',None)
    if not booking:
        return None
    try:
        result=booking.turn(call.booking_turn,heard or '',keys=keys)
    except Exception:
        log.warning('Phone booking unavailable for project %s',call.p['id'])
        result=dict(step='handoff',answer='')
    if not result:
        return None
    row.update(text='[전화 예약]',booking=result['step'])
    call.evidence=[]
    call.plan='전화 예약'
    call.result=''
    return result['answer']


def respond(call,pcm,row,heard=None):
    # heard: text from an outside recognizer; the local second passes are skipped for it.
    local=heard is None
    if local:
        from voice.streaming.adaptive_stream import decode
        raw=decode(bytes(4800)+pcm+bytes(4800))
        heard=call.recognize(raw,pcm,24000)
        timing.mark("stt_first",stt_engine="local")
    answer=booking_turn(call,row,heard)
    if answer is not None:return answer
    if local and call.p["category"]=="여행사" and re.search("언제내|언제까지|납부|입금|연결",heard):
        from admin.monitoring.parking_asr import decode_extra
        from voice.stt.travel_stt import PAYMENT
        from voice.languages import voice_numbers
        try:other=decode_extra(pcm)
        except Exception:other=""
        timing.mark("stt_extra")
        if other and not re.search("안|못|아니|않|말고|취소|정정|말아|[0-9]",heard+other) and not voice_numbers.parse(heard) and not voice_numbers.parse(other):
            if ("연결" in heard and "연결" in other and re.search("상담원|직원|담당자",other)
                    and re.search("해주세요|부탁|해줘",heard)):
                heard=other
            elif (PAYMENT.search(heard) and PAYMENT.search(other) and not re.search("계약금|잔금|여행요금|위약금",heard)
                  and re.search("계약금|잔금",other)):
                heard=other
    row["text"]=heard or "[미인식]"
    timing.mark("stt_final")
    call.evidence=[]
    if call.p["category"]=="여행사" and re.search("언제내|납부기한",heard) and not re.search("계약금|잔금|여행요금|위약금|수수료|요금",heard) and not call.travel_context:
        call.plan="납부 항목 확인"
        return PAYMENT_QUESTION
    if not heard:return RETRY
    call.numbers.listen(heard,pcm if local else b"",24000)
    timing.mark("numbers_done")
    call.heard=heard
    call.count=1
    call.index=2
    call.result=""
    return call.generate(None)

class Call:
    def __init__(self,app,reader,writer,project,key):
        self.app,self.reader,self.writer=app,reader,writer
        self.project,self.key=project,key
        state=getattr(app,'state',None)
        portal=getattr(state,'booking_portal',None) or getattr(getattr(state,'portal_speech',None),'portal',None)
        self.digits=''
        self.keypad=''
        if portal:
            from phone.store_booking_bridge import BookingCall
            project.booking=BookingCall(portal,project.p['id'],key,project.p.get('revision'))
        self.transfer=None
        self.misses=0
        self.started=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.turns=[]
        self.pcm=bytearray()
        self.queue=asyncio.Queue(maxsize=5)
        self.speaking=False
        self.pending=b""
        self.arrivals=None   # KAT: when each frame reached this process, in the order it is read
        self.timing=timing.Timing(project=project.p['id'])

    def put(self,value,note):
        """queue.put_nowait with the timing note kept beside it; the queued value is unchanged."""
        try:self.queue.put_nowait(value)
        except asyncio.QueueFull:
            self.timing.full+=1
            raise
        self.timing.queued(note,self.queue.qsize())

    def append(self,role,text,pcm):
        t=dict(role=role,text=text,at=len(self.pcm)/48000)
        self.turns.append(t)
        self.pcm.extend(pcm)
        return t

    def voice(self,text,profile=None):
        return synth(text,profile or self.project.p["profile"])

    def answer(self,pcm,row):
        return respond(self.project,pcm,row)

    async def say(self,text):
        profile=self.project.p["profile"]
        if self.turns and self.turns[-1]["role"] and getattr(self,"reply_speed",None):
            profile=dict(profile,speed=self.reply_speed)
            self.reply_speed=None
        out=self.timing.speak(len(text))
        audio=await asyncio.to_thread(timing.run,out,"tts_start","tts_first",self.voice,text,profile)
        timing.stamp(out,"tts_back",audio_ms=len(audio)//16)
        self.speaking=True
        row=self.append(0,text,b"")
        row.update(sources=[{k:r.get(k) for k in ("name","place","version","text")} for r in self.project.evidence],cut=True)
        clock=asyncio.get_running_loop().time
        start=clock()
        try:
            for i in range(0,len(audio),320):
                part=audio[i:i+320].ljust(320,b"\0")
                recorded=upsample(part)
                self.writer.write(struct.pack("!BH",16,320)+part)
                await self.writer.drain()
                self.timing.sent(out)
                self.pcm.extend(recorded)
                await asyncio.sleep(max(0,start+i/16000+.02-clock()))
            row["cut"]=False
        finally:
            self.speaking=False
            timing.stamp(out,"audio_end",cut=row["cut"])
            self.pcm.extend(bytes(9600))

    def operator_available(self):
        return not self.speaking and not self.pending and self.queue.empty()

    async def operator_mode(self,on):
        self.outgoing=bytearray()

    async def operator_voice(self,pcm):
        import numpy as np
        self.outgoing.extend(pcm)
        while len(self.outgoing)>=960:
            frame=np.frombuffer(bytes(self.outgoing[:960]),dtype="<i2")
            del self.outgoing[:960]
            part=frame.reshape(-1,3).mean(axis=1).astype("<i2").tobytes()
            self.writer.write(struct.pack("!BH",16,len(part))+part)
            await self.writer.drain()

    def operator_record(self,role,pcm,uid):
        row=self.append(role,"[미인식]",pcm)
        row["operator"]=uid
        return row

    async def listen(self):
        from voice.vad import detector
        vad=detector(2)
        buf=bytearray()
        lead=bytearray()
        quiet=0
        while True:
            kind,data=await asyncio.wait_for(frame(self.reader),60)
            at=self.timing.arrived(self.arrivals)
            if kind in (0,255):return
            if kind==3:
                if self.keypad=='phone':
                    if data==b'#':
                        self.put(self.digits+'#',self.timing.key(at,"keys"))
                        self.keypad=self.digits=''
                    elif data==b'*':
                        self.put(None,self.timing.key(at,"agent"))
                    elif data.isdigit():
                        self.digits=(self.digits+data.decode())[:12]
                elif data==b"0":self.put(None,self.timing.key(at,"agent"))
                elif self.keypad=='review' and data in (b'1',b'2'):
                    self.put(data.decode(),self.timing.key(at,"keys"))
                    self.keypad=''
                continue
            if kind!=16 or len(data)%2:raise ValueError("expected slin8")
            self.timing.bytes+=len(data)
            if self.room.peer:
                lead.clear()
                buf.clear()
                for i in range(0,len(data),320):
                    part=data[i:i+320]
                    if len(part)==320 and vad.is_speech(part,8000):quiet=0
                    elif not self.room.buffers[1]:continue
                    else:quiet+=1
                    with suppress(RuntimeError,OSError):
                        await self.room.route(1,upsample(part))
                    if quiet>=28:
                        self.room.flush(1)
                        quiet=0
                continue
            if self.speaking:
                lead.clear()
                buf.clear()
                continue
            buf.extend(data)
            while len(buf)>=320:
                chunk=bytes(buf[:320])
                del buf[:320]
                speech=vad.is_speech(chunk,8000)
                self.timing.chunk(at,speech,len(buf))
                if speech or self.pending:
                    self.pending+=lead+chunk
                    lead.clear()
                    quiet=0 if speech else quiet+1
                    if quiet>=28 or len(self.pending)>=224000:
                        note=self.timing.ended(at,quiet,len(buf))
                        if len(self.pending)>12000:self.put(self.pending,note)
                        else:self.timing.drop(note)
                        self.pending=b""
                        quiet=0
                else:
                    lead.extend(chunk)
                    del lead[:-2560]

    async def talk(self):
        with c.connection() as db:
            recorded=privacy.days(db,self.project.p["company"])>0
        notice=RECORDED if recorded else WRITTEN
        await self.say(self.project.p["greeting"]+" "+notice+" "+NOTICE)
        self.room.line("상담 AI",self.project.p["greeting"])
        for turn in range(1,25):
            self.project.booking_turn=turn
            self.room.ready=True
            while True:
                try:
                    raw=await asyncio.wait_for(self.queue.get(),50)
                    break
                except asyncio.TimeoutError:
                    if not self.room.peer:
                        self.timing.idle()
                        if getattr(getattr(self.project,'booking',None),'step',''):
                            return await self.escalate('예약 응답 시간 초과')
                        raise
            self.room.ready=False
            took=self.timing.take()
            if raw is None:
                timing.stamp(took,"final_text",route="담당자 요청",action="넘김",styled=False)
                self.append(1,"[0번 · 상담원 연결 요청]",bytes(9600))
                self.room.exchange("상담원 연결 요청","")
                return await self.escalate("고객 요청")
            sensitive=self.keypad in ('phone','review')
            self.keypad=self.digits=''
            keypad=isinstance(raw,str)
            pcm=b'' if keypad else upsample(raw)
            row=self.append(1,"[미인식]",bytes(len(pcm)) if sensitive else pcm)
            self.pcm.extend(bytes(9600))
            if keypad:
                text=await asyncio.to_thread(timing.run,took,"work_start","decided",booking_turn,self.project,row,'',raw)
            else:
                text=await asyncio.to_thread(timing.run,took,"stt_start","decided",self.answer,pcm,row)
            timing.stamp(took,"back")
            if row.get('booking'):
                timing.stamp(took,"final_text",route="예약",styled=False,
                             action="넘김" if row['booking']=='handoff' else "답함")
                if row['booking']=='handoff':
                    return await self.escalate('예약 직원 확인')
                self.room.exchange(row['text'],text)
                await self.say(text)
                if row['booking'] in ('done','cancel'):return
                self.keypad=row['booking']
                continue
            self.misses=self.misses+1 if row["text"]=="[미인식]" else 0
            reason=handoff.decision(row["text"],text,self.project,self.misses)
            if reason:
                timing.stamp(took,"final_text",action="넘김",styled=False,reason=reason,
                             route="미인식" if self.misses else "담당자 요청" if reason=="고객 요청" else "못 찾음")
                self.room.exchange(row["text"],"")
                return await self.escalate(reason)
            pace=None
            if not self.misses and hasattr(self.project,"numbers") and not (
                    hasattr(self, 'fixed') and self.fixed(text)):
                from voice.streaming.voice_delivery import analyze, deliver
                pace=await asyncio.to_thread(analyze,self.project,row["text"],pcm)
                row["cue"]=(pace or {}).get("cue")
                plain=text
                text,self.reply_speed=deliver(self.project,pace,text,self.project.p["profile"]["speed"])
                timing.stamp(took,"styled_at",styled=True,reworded=text!=plain)
            timing.stamp(took,"final_text",action="되묻기" if self.misses or getattr(self.project,"plan","")=="납부 항목 확인" else "답함",
                         route="미인식" if self.misses else "되묻기" if getattr(self.project,"plan","")=="납부 항목 확인" else "승인 답변",
                         evidence=bool(self.project.evidence))
            self.room.exchange(row["text"],text,pace,getattr(self.project,"plan",""),evidence=self.project.evidence)
            await self.say(text)
            if self.project.result:return
        await self.escalate("상담 횟수 한도")

    async def escalate(self,reason):
        line=self.project.line
        self.transfer=(reason,line)
        self.project.evidence=[]
        self.timing.kind="notice"
        await self.say(TRANSFER if line["target"] else DEFER)

    async def run(self):
        from admin.monitoring import customer_calls as ops
        from admin.monitoring.live_monitor import Room
        self.room=Room(self.project.p["id"],"수신 전화",self,self.project)
        jobs=[asyncio.create_task(self.listen()),asyncio.create_task(self.talk())]
        try:
            done,_=await asyncio.wait(jobs,timeout=600,return_when=asyncio.FIRST_COMPLETED)
            for job in done:job.result()
        finally:
            for job in jobs:job.cancel()
            await asyncio.gather(*jobs,return_exceptions=True)
            timing.stamp(self.timing.call,"closing")
            await self.room.close()
            while not self.queue.empty():
                remaining=self.queue.get_nowait()
                if remaining and not isinstance(remaining,str) and not self.keypad:self.append(1,"[미인식]",upsample(remaining))
            if not self.keypad and len(self.pending)>3200:self.append(1,"[미인식]",upsample(self.pending))
            if not any(t["role"] for t in self.turns):
                self.append(1,"[고객 발화 없이 종료]",bytes(9600))
            p=self.project.p
            closing=self.timing.call
            timing.stamp(closing,"save_start",turns=len(self.turns),seconds=len(self.pcm)//48000)
            timing.TARGET.set(closing)
            cid=ops.save(p,"수신 전화",self.started,"",bytes(self.pcm),self.turns,phone_key=self.key,transfer=self.transfer)
            timing.stamp(closing,"saved")
            ops.schedule(self.app,cid,p,self.project.refs,self.turns)
            if self.timing.on:
                with suppress(Exception):
                    await asyncio.to_thread(timing.save,cid,self.timing.record())

def project(pid,port):
    with c.connection() as db:
        p=c.project(db,pid)
        if not db.execute("SELECT 1 FROM phone_routes WHERE project=? AND port=? AND company=?",(pid,port,p["company"])).fetchone():
            raise ValueError("route changed")
        line=handoff.options(db,p)
    call=c.ProjectCall(dict(projectId=pid,revision=p["revision"],question="전화 문의",limit=5))
    call.line=line
    return call

class Receiver:
    def __init__(self,app):
        self.app=app
        self.servers={}
        self.active={}
        self.lock=asyncio.Lock()

    async def accept(self,pid,port,reader,writer):
        try:
            async with asyncio.timeout(5):
                first=await reader.readexactly(1)
                if first==b"a":
                    await handoff.agi(reader,writer,pid,port)
                    return
                if first!=b"\x01" or await reader.readexactly(2)!=b"\x00\x10":return
                key=await reader.readexactly(16)
            if not any(key):return
            call=await asyncio.to_thread(project,pid,port)
            key=uuid.UUID(bytes=key).hex
            if any(k==key for _,k in self.active.values()):return
            if len(self.active)>=handoff.LIMIT or sum(p==pid for p,_ in self.active.values())>=call.line["capacity"]:
                from admin.monitoring import customer_calls as ops
                turns=[dict(role=1,text="[동시 상담 한도 초과 · 고객 음성 미수집]",at=0)]
                cid=ops.save(call.p,"수신 전화",datetime.now().strftime("%Y-%m-%d %H:%M:%S"),"",bytes(9600),
                             turns,phone_key=key,transfer=("동시 상담 한도",call.line))
                ops.schedule(self.app,cid,call.p,call.refs,turns)
            else:
                self.active[asyncio.current_task()]=(pid,key)
                await Call(self.app,reader,writer,call,key).run()
            if not writer.is_closing():
                writer.write(bytes(3))
                await writer.drain()
        except (asyncio.IncompleteReadError,ConnectionError,TimeoutError):
            pass
        except Exception:
            log.exception("Inbound call failed for project %s",pid)
        finally:
            self.active.pop(asyncio.current_task(),None)
            writer.close()

    async def bind(self,pid,port):
        async def handle(reader,writer):
            await self.accept(pid,port,reader,writer)
        # Never inherit the configuring administrator's login session.
        return await asyncio.create_task(asyncio.start_server(handle,"127.0.0.1",port),context=contextvars.Context())

    async def start(self):
        with c.connection(True) as db:
            privacy.purge(db)
            handoff.expire(db)
            routes=list(db.execute("SELECT project,port FROM phone_routes"))
        # A comparison-only restart must not activate a staged PBX route.
        import os
        if os.getenv("CG_PAUSE_INBOUND")=="1":routes=[]
        for pid,port in routes:
            try:self.servers[pid]=await self.bind(pid,port)
            except OSError:log.error("Port unavailable for project %s",pid)
        self.timer=asyncio.create_task(self.cleanup())

    async def cleanup(self):
        while True:
            await asyncio.sleep(60)
            try:
                with c.connection(True) as db:
                    privacy.purge(db)
                    handoff.expire(db)
            except Exception:log.exception("Recording cleanup failed")

    async def stop(self):
        self.timer.cancel()
        with suppress(asyncio.CancelledError):await self.timer
        for server in self.servers.values():server.close()
        for job in list(self.active):job.cancel()
        await asyncio.gather(*self.active,return_exceptions=True)

def install(app):
    hub=Receiver(app)
    app.state.phone=hub
    from phone.kat import kat_phone
    kat_phone.install(app)
    app.router.add_event_handler("startup",hub.start)
    app.router.add_event_handler("shutdown",hub.stop)
    path="/project-options/{pid}/customer-calls/settings"

    @app.get(path)
    def settings(pid:int):
        with c.connection() as db:
            c.access.require(db,pid)
            p=c.project(db,pid)
            route=db.execute("SELECT port,company FROM phone_routes WHERE project=?",(pid,)).fetchone()
            days=privacy.days(db,p["company"])
            return dict(company=p["company"],days=days,line=handoff.options(db,p),activeCalls=sum(v[0]==pid for v in hub.active.values()),port=route[0] if route else 0,
                        listening=bool(route and route[1]==p["company"] and pid in hub.servers and p["active"]),
                        count=db.execute("SELECT count(*) FROM recording_info JOIN customer_audio USING(call_id) WHERE company=?",(p["company"],)).fetchone()[0])

    @app.post(path)
    async def configure(pid:int,body:dict):
        port=body.get("port")
        days=body.get("days")
        if type(port)!=int or (port and not 20000<=port<=29999) or type(days)!=int or not 0<=days<=3650:
            raise HTTPException(422,"포트와 보관 일수를 확인하세요.")
        async with hub.lock:
            prior=settings(pid)
            if prior["activeCalls"]:raise HTTPException(409,"진행 중인 상담이 끝난 후 변경하세요.")
            if prior["company"]!=body.get("company") or prior["days"]!=body.get("previousDays") or prior["port"]!=body.get("previousPort"):
                raise HTTPException(409,"설정이 변경됐습니다. 다시 열어 주세요.")
            if days<prior["days"] and body.get("confirm") is not True:
                raise HTTPException(422,"보관 기간 단축 시 만료 녹음 삭제를 확인하세요.")
            if port:
                _,refs=c.snapshot(pid)
                if not refs:raise HTTPException(422,"먼저 상담 정책을 적용하세요.")
            old=hub.servers.get(pid)
            server=old
            if port and (not old or port!=prior["port"]):
                try:server=await hub.bind(pid,port)
                except OSError:raise HTTPException(409,"다른 서비스가 사용 중인 포트입니다.")
            try:
                with c.connection(True) as db:
                    c.access.require(db,pid)
                    company=c.project(db,pid)["company"]
                    if company!=prior["company"]:raise HTTPException(409,"기업명이 변경됐습니다.")
                    handoff.update(db,c.project(db,pid),body)
                    privacy.purge(db)
                    db.execute("INSERT OR REPLACE INTO recording_rules VALUES(?,?)",(company,days))
                    db.execute("DELETE FROM phone_routes WHERE project=?",(pid,))
                    if port:db.execute("INSERT INTO phone_routes VALUES(?,?,?)",(pid,port,company))
                    privacy.purge(db)
                    c.access.log(db,pid,"수신 전화 및 녹음 설정",port=port,days=days)
            except BaseException:
                if server and server is not old:server.close()
                raise
            if old and (server is not old or not port):old.close()
            if port:hub.servers[pid]=server
            else:hub.servers.pop(pid,None)
            return settings(pid)
