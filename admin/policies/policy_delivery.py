"""Per-account opt-in and durable policy notification outbox."""
import asyncio
from datetime import datetime, timezone
from email.message import EmailMessage
import hmac
import http.client
import json
import logging
import os
import re
import secrets
import smtplib
import ssl
import time

from fastapi import HTTPException

from admin.models import policy_providers as providers

SCHEMA=providers.SCHEMA+"""
CREATE TABLE IF NOT EXISTS delivery_preferences(
 user INTEGER PRIMARY KEY, email TEXT NOT NULL, kakao TEXT NOT NULL, choices TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS delivery_jobs(
 id INTEGER PRIMARY KEY, user INTEGER NOT NULL, document INTEGER NOT NULL,
 event TEXT NOT NULL, channel TEXT NOT NULL, state TEXT DEFAULT '대기',
 attempts INTEGER DEFAULT 0, due INTEGER DEFAULT 0,
 created TEXT DEFAULT(strftime('%Y-%m-%d %H:%M:%S','now','+9 hours')),
 UNIQUE(user,document,event,channel));
CREATE INDEX IF NOT EXISTS delivery_ready ON delivery_jobs(state,due);
CREATE INDEX IF NOT EXISTS delivery_history ON delivery_jobs(user,id);
"""
EVENTS={"승인 대기":"승인 요청","승인 완료":"승인 완료","반려":"반려"}
CHANNELS=("email","kakao")
KEYS={"email":("SMTP_HOST","SMTP_FROM"),
      "kakao":("SOLAPI_KEY","SOLAPI_SECRET","SOLAPI_PF_ID","SOLAPI_TEMPLATE_ID")}

def env(name,default=""):
    return os.environ.get("CG_"+name,default).strip()

def ready(channel,db=None):
    if db is not None:
        cfg,enabled,_=providers.config(db,channel)
        return enabled and valid(channel,cfg)
    return valid(channel,{k:env(k,"587" if k=="SMTP_PORT" else "") for k in providers.FIELDS[channel]})

def valid(channel,cfg):
    env=cfg.get
    if channel=="email":
        if bool(env("SMTP_USER"))!=bool(env("SMTP_PASSWORD")):
            return False
        if not env("SMTP_PORT","587").isdigit():
            return False
    return all(env(k) for k in KEYS[channel])

def prefs(db,uid):
    row=db.execute("SELECT * FROM delivery_preferences WHERE user=?",(uid,)).fetchone()
    if not row:
        return dict(email="",kakao="",choices={ch:[] for ch in CHANNELS})
    return dict(email=row["email"],kakao=row["kakao"],choices=json.loads(row["choices"]))

def settings():
    from admin.policies import policy_center as c
    with c.connection() as db:
        uid=c.access.identity(db)["id"]
        history=[dict(r) for r in db.execute("""SELECT j.channel,j.event,j.state,j.created,j.document
            FROM delivery_jobs j WHERE user=? ORDER BY id DESC LIMIT 10""",(uid,))]
        return dict(**prefs(db,uid),configured={ch:bool(ready(ch,db)) for ch in CHANNELS},history=history)

def save(body:dict):
    from admin.policies import policy_center as c
    choices=body.get("choices")
    if not isinstance(choices,dict) or set(choices)!=set(CHANNELS):
        raise HTTPException(422,"알림 채널을 확인하세요.")
    for ch in CHANNELS:
        events=choices[ch]
        if (not isinstance(events,list) or len(events)>3 or
            any(not isinstance(e,str) or e not in EVENTS for e in events) or len(set(events))!=len(events)):
            raise HTTPException(422,"알림 유형을 확인하세요.")
        if not isinstance(body.get(ch),str):
            raise HTTPException(422,"수신 정보를 확인하세요.")
    email=body["email"].strip()
    phone=re.sub(r"[ -]","",body["kakao"].strip())
    if (email or choices["email"]) and (len(email)>254 or not re.fullmatch(
            r"[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",email)):
        raise HTTPException(422,"이메일 주소를 확인하세요.")
    if (phone or choices["kakao"]) and not re.fullmatch(r"010[0-9]{8}",phone):
        raise HTTPException(422,"카카오톡을 이용하는 010 휴대폰 번호를 입력하세요.")
    with c.connection(True) as db:
        uid=c.access.identity(db)["id"]
        old=prefs(db,uid)
        if old["email"]!=email or old["kakao"]!=phone:
            db.execute("DELETE FROM password_challenges WHERE user=?",(uid,))
        for ch,address in zip(CHANNELS,(email,phone)):
            for event in EVENTS:
                if address!=old[ch] or event not in choices[ch]:
                    db.execute("""UPDATE delivery_jobs SET state='취소' WHERE user=? AND channel=?
                        AND event=? AND state='대기'""",(uid,ch,event))
        db.execute("INSERT OR REPLACE INTO delivery_preferences VALUES(?,?,?,?)",
                   (uid,email,phone,json.dumps(choices)))
    return {"ok":True}

def recipients(db,did,event):
    return db.execute("""SELECT a.id,p.choices,d.project FROM policy_requests r
        JOIN documents d ON d.id=r.document
        JOIN delivery_preferences p ON 1=1 JOIN accounts a ON a.id=p.user
        LEFT JOIN memberships m ON m.user=a.id AND m.project=d.project
        WHERE r.document=? AND r.status=? AND a.enabled=1 AND d.state!='삭제됨'
        AND d.project NOT IN (SELECT project FROM trash)
        AND ((r.status='승인 대기' AND r.requester!=a.id AND (a.admin OR m.role='approver'))
          OR (r.status!='승인 대기' AND r.requester=a.id AND (a.admin OR m.role IS NOT NULL)))""",
        (did,event))

def enqueue(db,did,event):
    for r in recipients(db,did,event):
        for ch,events in json.loads(r["choices"]).items():
            if event in events:
                db.execute("""INSERT OR IGNORE INTO delivery_jobs(user,document,event,channel,state)
                  VALUES(?,?,?,?,?)""",(r["id"],did,event,ch,"대기" if ready(ch,db) else "서버 미설정"))

def mail(address,code,event,cfg=None,*,receipt=None):
    get=env if cfg is None else cfg.get
    msg=EmailMessage()
    msg["From"]=get("SMTP_FROM")
    msg["To"]=address
    msg["Subject"]=f"[CallGuard] 정책 {event} · {code}"
    msg.set_content(f"정책 {event} 알림입니다.\n관리번호 {code}\n기업별 정책 관리센터의 승인 알림에서 확인해 주세요.")
    if event=="비밀번호 재설정":
        msg.replace_header("Subject","[CallGuard] 비밀번호 재설정 인증번호")
        msg.set_content(f"비밀번호 재설정 인증번호는 {code}입니다. 10분 안에 입력하세요. 본인이 요청하지 않았다면 번호를 공유하지 마세요.")
    if event=="사전 신청 수신 테스트":
        msg.replace_header("Subject","[Callharu] 사전 신청 알림 테스트")
        msg.set_content(f"관리번호 {code}\n사이트 · 알림 설정에서 뒤의 숫자 6자리를 10분 안에 입력해 주세요.")
    if event=="사전 신청 접수":
        msg.replace_header("Subject",f"[Callharu] 새 사전 신청 · {code}")
        msg.set_content(f"무료 사전 신청이 접수되었습니다.\n관리번호 {code}\nCallharu 내부 신청자 관리에서 확인하세요.")
    if receipt:
        msg.replace_header("Subject",receipt[0])
        msg.set_content(receipt[1])
    host=get("SMTP_HOST")
    port=int(get("SMTP_PORT","587"))
    ctx=ssl.create_default_context()
    with (smtplib.SMTP_SSL(host,port,timeout=10,context=ctx) if port==465
          else smtplib.SMTP(host,port,timeout=10)) as smtp:
        if port!=465:
            smtp.starttls(context=ctx)
        if get("SMTP_USER"):
            smtp.login(get("SMTP_USER"),get("SMTP_PASSWORD"))
        smtp.send_message(msg)

class Temporary(Exception):
    pass

class Rejected(ValueError):
    def __init__(self,reason):
        self.reason=reason
        super().__init__(reason)


def kakao(address,code,event,cfg=None,*,receipt=False,schedule=None):
    get=env if cfg is None else cfg.get
    date=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    salt=secrets.token_hex(16)
    signature=hmac.digest(get("SOLAPI_SECRET").encode(),(date+salt).encode(),"sha256").hex()
    auth=f"HMAC-SHA256 apiKey={get('SOLAPI_KEY')}, date={date}, salt={salt}, signature={signature}"
    options=dict(pfId=get("SOLAPI_PF_ID"),templateId=get("SOLAPI_TEMPLATE_ID"),disableSms=True,
                 variables={"#{상태}":event,"#{관리번호}":code})
    if schedule:
        options["variables"]={"#{상태}":event,"#{관리번호}":code,"#{상담일시}":schedule[0],"#{일정링크}":schedule[1]}
    elif receipt:
        options["variables"]={"#{안내문구}":event,"#{접수번호}":code}
    elif event in ("비밀번호 재설정","리포트 수신 인증"):
        options["variables"]={"#{인증번호}":code}
    body=json.dumps({"messages":[dict(to=address,type="ATA",kakaoOptions=options)]}).encode()
    conn=http.client.HTTPSConnection("api.solapi.com",timeout=10)
    try:
        conn.request("POST","/messages/v4/send-many/detail",body,
                     {"Authorization":auth,"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status==429:
            raise Temporary()
        if not 200<=response.status<300:
            if receipt and response.status>=500:raise OSError()
            raise Rejected(f"알림톡 요청 거부 (HTTP {response.status})")
        data=json.load(response)
        if data.get("failedMessageList") or data["groupInfo"]["count"]["registeredSuccess"]!=1:
            failures=data.get("failedMessageList") or [{}]
            status=str(failures[0].get("statusCode",""))
            suffix=f" ({status})" if status.isdigit() and len(status)<=6 else ""
            raise Rejected("알림톡 등록 실패"+suffix+" · 승인 템플릿, 채널 및 잔액 확인")
    finally:
        conn.close()

def process():
    from admin.policies import policy_center as c
    now=int(time.time())
    with c.connection() as db:
        if not db.execute("SELECT 1 FROM delivery_jobs WHERE state IN ('대기','전송 중') AND due<=? LIMIT 1",(now,)).fetchone():
            return False
    with c.connection(True) as db:
        # A crashed worker may already have sent the message. Avoid duplicate billing.
        db.execute("UPDATE delivery_jobs SET state='결과 미확인' WHERE state='전송 중' AND due<=?",(now,))
        row=db.execute("SELECT * FROM delivery_jobs WHERE state='대기' AND due<=? ORDER BY id LIMIT 1",(now,)).fetchone()
        if not row:
            return False
        did,event,ch,uid=row["document"],row["event"],row["channel"],row["user"]
        target=next((r for r in recipients(db,did,event) if r["id"]==uid),None)
        p=prefs(db,uid)
        if not target or event not in p["choices"][ch] or not ready(ch,db):
            db.execute("UPDATE delivery_jobs SET state=? WHERE id=?",
                       ("취소" if ready(ch,db) else "서버 미설정",row["id"]))
            return True
        cfg=providers.config(db,ch)[0]
        code=f"PRJ-{target['project']:06d} / D-{did}"
        db.execute("UPDATE delivery_jobs SET state='전송 중',attempts=attempts+1,due=? WHERE id=?",
                   (now+300,row["id"]))
    state="접수 완료"
    try:
        (mail if ch=="email" else kakao)(p[ch],code,EVENTS[event],cfg)
    except Temporary:
        state="대기"
    except smtplib.SMTPResponseException as exc:
        state="대기" if 400<=exc.smtp_code<500 else "발송 실패"
    except (ValueError,KeyError,smtplib.SMTPRecipientsRefused):
        state="발송 실패"
    except Exception:
        state="결과 미확인"
    if state=="대기" and row["attempts"]>=2:
        state="발송 실패"
    with c.connection(True) as db:
        if state=="대기" and prefs(db,uid)!=p:
            state="취소"
        db.execute("UPDATE delivery_jobs SET state=?,due=? WHERE id=? AND state='전송 중'",
                   (state,int(time.time())+30*(row["attempts"]+1),row["id"]))
    return True

def start_worker(app):
    async def worker(stop):
        while not stop.is_set():
            try:
                if await asyncio.to_thread(process):
                    continue
            except Exception:
                logging.exception("Policy delivery worker")
            try:
                await asyncio.wait_for(stop.wait(),3)
            except asyncio.TimeoutError:
                pass
    async def startup():
        app.state.delivery_stop=asyncio.Event()
        app.state.delivery_task=asyncio.create_task(worker(app.state.delivery_stop))

    async def shutdown():
        app.state.delivery_stop.set()
        await app.state.delivery_task

    app.router.add_event_handler("startup",startup)
    app.router.add_event_handler("shutdown",shutdown)

def install(app):
    providers.install(app)
    app.get("/policy-auth/notifications")(settings)
    app.post("/policy-auth/notifications")(save)
