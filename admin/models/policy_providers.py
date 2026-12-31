"""System-only provider configuration and self-addressed delivery challenges."""
import ctypes
import hashlib
import hmac
import json
import re
import secrets
import smtplib
import time
from fastapi import HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS provider_settings(
 channel TEXT PRIMARY KEY, config BLOB, enabled INTEGER, changed_by INTEGER,
 changed TEXT DEFAULT(strftime('%Y-%m-%d %H:%M:%S','now','+9 hours')));
CREATE TABLE IF NOT EXISTS provider_tests(
 user INTEGER, channel TEXT, sent INTEGER, fingerprint TEXT, token TEXT, attempts INTEGER,
 result TEXT, PRIMARY KEY(user,channel));
"""
FIELDS={"email":("SMTP_HOST","SMTP_PORT","SMTP_FROM","SMTP_USER","SMTP_PASSWORD"),
        "kakao":("SOLAPI_PF_ID","SOLAPI_TEMPLATE_ID","SOLAPI_KEY","SOLAPI_SECRET","SOLAPI_RESET_ID")}
PRIVATE={"SOLAPI_KEY","SOLAPI_SECRET","SMTP_PASSWORD"}

class Blob(ctypes.Structure):
    _fields_=[("size",ctypes.c_uint32),("data",ctypes.c_void_p)]

def protect(raw,decode=False):
    # Windows DPAPI, current user scope, no interactive prompt.
    buf=ctypes.create_string_buffer(raw)
    src=Blob(len(raw),ctypes.addressof(buf))
    dest=Blob()
    crypt=ctypes.windll.crypt32
    fn=crypt.CryptUnprotectData if decode else crypt.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dest)):
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(dest.data,dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))

def config(db,ch):
    from admin.policies import policy_delivery as d
    row=db.execute("SELECT * FROM provider_settings WHERE channel=?",(ch,)).fetchone()
    if row is None:
        return {k:d.env(k,"587" if k=="SMTP_PORT" else "") for k in FIELDS[ch]},True,"환경 변수"
    try:
        return json.loads(protect(row["config"],True)),bool(row["enabled"]),"관리센터"
    except (OSError,ValueError,AttributeError):
        return {},False,"복호화 실패"

def admin(db):
    from shared.auth import policy_access as a
    uid=a.identity(db)
    if not uid["admin"]:
        raise HTTPException(403,"시스템 관리자만 발송 설정을 관리할 수 있습니다.")
    return uid["id"]

def channel(body):
    ch=body.get("channel")
    if not isinstance(ch,str) or ch not in FIELDS:
        raise HTTPException(422,"발송 채널을 선택하세요.")
    return ch

def fingerprint(cfg,address):
    return hashlib.sha256(json.dumps([cfg,address],sort_keys=True).encode()).hexdigest()

def view():
    from admin.policies import policy_center as c
    from admin.policies import policy_delivery as d
    with c.connection() as db:
        uid=admin(db)
        prefs=d.prefs(db,uid)
        result={}
        for ch,fields in FIELDS.items():
            cfg,enabled,source=config(db,ch)
            r=db.execute("SELECT * FROM provider_tests WHERE user=? AND channel=?",(uid,ch)).fetchone()
            latest=None
            if r and r["fingerprint"]==fingerprint(cfg,prefs[ch]):
                state=r["result"]
                if state in ("전송 중","접수 완료") and time.time()-r["sent"]>=600:
                    state="확인 시간 만료"
                latest=dict(state=state,sent=r["sent"])
            result[ch]=dict(values={k:cfg.get(k,"") for k in fields if k not in PRIVATE},
                stored=[k for k in fields if k in PRIVATE and cfg.get(k)],
                enabled=enabled,source=source,ready=d.ready(ch,db),address=prefs[ch],latest=latest)
        return result

def save(body:dict):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        store_config(db,admin(db),body)
    return {"ok":True}

def digest(code,stamp,key):
    return hashlib.sha256(f"{key}-{stamp}-{code}".encode()).hexdigest()

def send(body:dict):
    from admin.policies import policy_center as c
    from admin.policies import policy_delivery as d
    with c.connection(True) as db:
        uid=admin(db)
        ch=channel(body)
        cfg,enabled,_=config(db,ch)
        address=d.prefs(db,uid)[ch]
        if not enabled or not d.valid(ch,cfg):
            raise HTTPException(422,"사용할 채널의 발송 정보를 먼저 저장하고 활성화하세요.")
        if not address or address!=body.get("address"):
            raise HTTPException(422,"내 알림 설정의 수신 주소를 확인한 뒤 다시 열어 주세요.")
        now,key,code=begin_test(db,uid,ch,cfg,address)
    state=deliver_test(ch,address,code,cfg)
    with c.connection(True) as db:
        db.execute("UPDATE provider_tests SET result=? WHERE user=? AND channel=? AND sent=? AND fingerprint=? AND result='전송 중'",
                   (state,uid,ch,now,key))
    return {"state":state}

def confirm(body:dict):
    from admin.policies import policy_center as c
    from admin.policies import policy_delivery as d
    with c.connection(True) as db:
        uid=admin(db)
        ch=channel(body)
        cfg,enabled,_=config(db,ch)
        key=fingerprint(cfg,d.prefs(db,uid)[ch])
        ok,state=check_test(db,uid,ch,key,enabled,body)
    if not ok:
        raise HTTPException(422,"확인 번호가 다릅니다." if state=="접수 완료" else "5회 실패했습니다. 다시 테스트하세요.")
    return {"ok":True}

def install(app):
    base="/policy-auth/providers"
    app.get(base)(view)
    app.post(base)(save)
    app.post(base+"/send")(send)
    app.post(base+"/confirm")(confirm)


def store_config(db,uid,body,inherit=True):
    from admin.policies import policy_delivery as d
    ch=channel(body)
    old,_,source=config(db,ch)
    if not inherit and source!="관리센터":
        old={}
    if body.get("reset") is True:
        db.execute("DELETE FROM provider_settings WHERE channel=?",(ch,))
    else:
        values=body.get("values")
        if not isinstance(values,dict) or type(body.get("enabled"))!=bool:
            raise HTTPException(422,"설정 내용을 확인하세요.")
        cfg={}
        for k in FIELDS[ch]:
            value=values.get(k,"")
            if not isinstance(value,str) or len(value)>1024 or any(ord(x)<32 for x in value):
                raise HTTPException(422,"입력 길이와 줄바꿈을 확인하세요.")
            cfg[k]=value if k=="SMTP_PASSWORD" else value.strip()
            if k in PRIVATE and not cfg[k]:
                cfg[k]=old.get(k,"")
        if ch=="email":
            if not cfg["SMTP_USER"]:
                cfg["SMTP_PASSWORD"]=""
            elif not values.get("SMTP_PASSWORD") and any(cfg[k]!=old.get(k) for k in ("SMTP_HOST","SMTP_PORT","SMTP_USER")):
                raise HTTPException(422,"서버 또는 계정을 변경하면 비밀번호를 다시 입력하세요.")
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}",cfg["SMTP_HOST"]):
                raise HTTPException(422,"SMTP 호스트명만 입력하세요.")
            if not re.fullmatch(r"[0-9]{1,5}",cfg["SMTP_PORT"]) or not 1<=int(cfg["SMTP_PORT"])<=65535:
                raise HTTPException(422,"SMTP 포트를 확인하세요.")
            if not re.fullmatch(r"[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+\.[a-zA-Z0-9-]+",cfg["SMTP_FROM"]):
                raise HTTPException(422,"발신 이메일을 확인하세요.")
        elif not all(re.fullmatch(r"[a-zA-Z0-9_-]+",cfg[k]) for k in ("SOLAPI_KEY","SOLAPI_PF_ID","SOLAPI_TEMPLATE_ID") if k!="SOLAPI_TEMPLATE_ID" or cfg[k]):
            raise HTTPException(422,"API Key, 발신 프로필 ID와 템플릿 ID를 확인하세요.")
        if ch=="kakao" and cfg.get("SOLAPI_RESET_ID") and not re.fullmatch(r"[a-zA-Z0-9_-]+",cfg["SOLAPI_RESET_ID"]):
            raise HTTPException(422,"비밀번호 인증 템플릿 ID를 확인하세요.")
        valid_cfg=cfg
        if ch=="kakao" and not cfg["SOLAPI_TEMPLATE_ID"]:
            valid_cfg=dict(cfg,SOLAPI_TEMPLATE_ID=cfg["SOLAPI_RESET_ID"])
        if not d.valid(ch,valid_cfg):
            raise HTTPException(422,"필수 설정과 인증 정보를 확인하세요.")
        try:
            encrypted=protect(json.dumps(cfg).encode())
        except (AttributeError,OSError):
            raise HTTPException(503,"Windows 계정 암호화에 실패해 저장하지 않았습니다.") from None
        db.execute("INSERT OR REPLACE INTO provider_settings(channel,config,enabled,changed_by) VALUES(?,?,?,?)",
                   (ch,encrypted,body["enabled"],uid))
    db.execute("UPDATE provider_tests SET fingerprint='',token='' WHERE channel=?",(ch,))


def begin_test(db,uid,ch,cfg,address):
    now=int(time.time())
    r=db.execute("SELECT sent FROM provider_tests WHERE user=? AND channel=?",(uid,ch)).fetchone()
    if r and now-r[0]<60:
        raise HTTPException(429,"테스트 발송은 채널별로 60초 후 다시 가능합니다.")
    code=f"{secrets.randbelow(1000000):06d}"
    key=fingerprint(cfg,address)
    db.execute("INSERT OR REPLACE INTO provider_tests VALUES(?,?,?,?,?,0,'전송 중')",
               (uid,ch,now,key,digest(code,now,key)))
    return now,key,code


def deliver_test(ch,address,code,cfg,event="수신 테스트"):
    from admin.policies import policy_delivery as d
    state="접수 완료"
    try:
        (d.mail if ch=="email" else d.kakao)(address,"TEST-"+code,event,cfg)
    except smtplib.SMTPAuthenticationError:
        state="SMTP 인증 실패 · 계정과 앱 비밀번호를 확인하세요."
    except (smtplib.SMTPException,OSError,ValueError,KeyError,d.Temporary):
        state=("SMTP 접수 미확인 · 호스트, 포트, 인증 및 발신 주소를 확인하세요." if ch=="email" else
               "알림톡 접수 미확인 · 인증 정보, 템플릿, 잔액과 발송 내역을 확인하세요.")
    except Exception:
        state="결과 미확인 · 서비스 발송 내역을 확인하세요."
    return state


def check_test(db,uid,ch,key,enabled,body):
    r=db.execute("SELECT * FROM provider_tests WHERE user=? AND channel=?",(uid,ch)).fetchone()
    if (not enabled or not r or r["fingerprint"]!=key or r["result"]!="접수 완료" or
            time.time()-r["sent"]>=600 or r["attempts"]>=5):
        raise HTTPException(409,"유효한 확인 요청이 없습니다. 다시 테스트하세요.")
    code=body.get("code")
    ok=isinstance(code,str) and hmac.compare_digest(digest(code,r["sent"],key),r["token"])
    state="수신 확인 완료" if ok else "확인 횟수 초과" if r["attempts"]>=4 else "접수 완료"
    db.execute("UPDATE provider_tests SET result=?,attempts=attempts+1 WHERE user=? AND channel=?",
               (state,uid,ch))
    return ok,state
