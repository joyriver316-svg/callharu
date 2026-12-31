"""Self-service recovery via an existing, account-bound notification destination."""
import hashlib
import hmac
import re
import secrets
import time
from fastapi import BackgroundTasks, HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS password_challenges(
 user INTEGER PRIMARY KEY, channel TEXT, binding TEXT, verifier TEXT,
 issued INTEGER, errors INTEGER DEFAULT 0, window_start INTEGER, sends INTEGER);
CREATE TRIGGER IF NOT EXISTS invalidate_reset_password AFTER UPDATE OF secret,enabled ON accounts
 BEGIN DELETE FROM password_challenges WHERE user=NEW.id; END;
"""

def config(db,ch):
    from admin.policies import policy_delivery as d
    cfg,enabled,_=d.providers.config(db,ch)
    if ch=="kakao":
        cfg["SOLAPI_TEMPLATE_ID"]=cfg.get("SOLAPI_RESET_ID","")
    return cfg if enabled and d.valid(ch,cfg) else None

def channels(db):
    return [ch for ch in ("email","kakao") if config(db,ch)]

def fields(body):
    name=body.get("login")
    ch=body.get("channel")
    if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,48}",name.strip()) or ch not in ("email","kakao"):
        raise HTTPException(422,"아이디와 수신 방법을 확인하세요.")
    return name.strip().lower(),ch

def account(db,name,ch):
    row=db.execute("""SELECT a.id,a.secret,p.email,p.kakao FROM accounts a
        JOIN delivery_preferences p ON p.user=a.id WHERE a.login=? AND a.enabled=1""",(name,)).fetchone()
    if row and row[ch]:
        binding=hashlib.sha256((row["secret"]+"|"+row[ch]).encode()).hexdigest()
        return row["id"],row[ch],binding

def deliver(name,ch):
    from admin.policies import policy_center as c
    from admin.policies import policy_delivery as d
    try:
        with c.connection(True) as db:
            target=account(db,name,ch)
            cfg=config(db,ch)
            if not target or not cfg:
                return
            uid,address,binding=target
            now=int(time.time())
            old=db.execute("SELECT * FROM password_challenges WHERE user=?",(uid,)).fetchone()
            start,sends=now,0
            if old:
                if now-old["issued"]<60:
                    return
                if now-old["window_start"]<3600:
                    start,sends=old["window_start"],old["sends"]
                    if sends>=5:
                        return
            code=f"{secrets.randbelow(1000000):06d}"
            verifier=c.access.password(code,minimum=6)
            db.execute("INSERT OR REPLACE INTO password_challenges VALUES(?,?,?,?,?,0,?,?)",
                       (uid,ch,binding,verifier,now,start,sends+1))
        (d.mail if ch=="email" else d.kakao)(address,code,"비밀번호 재설정",cfg)
    except Exception:
        # Never log the provider payload or expose delivery outcomes to anonymous callers.
        import logging
        logging.warning("Password recovery delivery unavailable (%s)",ch)

def request_code(body:dict,background_tasks:BackgroundTasks):
    from admin.policies import policy_center as c
    name,ch=fields(body)
    with c.connection() as db:
        if not config(db,ch):
            raise HTTPException(503,"해당 인증 채널이 설정되지 않았습니다. 시스템 관리자에게 문의하세요.")
    background_tasks.add_task(deliver,name,ch)
    return {"ok":True}

def reset(body:dict):
    from admin.policies import policy_center as c
    name,ch=fields(body)
    code=body.get("code")
    pw=body.get("password")
    if not isinstance(code,str) or not re.fullmatch(r"[0-9]{6}",code):
        raise HTTPException(422,"인증번호 6자리를 입력하세요.")
    if not isinstance(pw,str) or not 12<=len(pw)<=128 or not pw.strip():
        raise HTTPException(422,"새 비밀번호는 12~128자로 입력하세요.")
    invalid=HTTPException(400,"인증번호가 다르거나 만료되었습니다. 5회 실패하면 새 번호가 필요합니다.")
    with c.connection(True) as db:
        target=account(db,name,ch)
        if not target:
            raise invalid
        uid,_,binding=target
        r=db.execute("""SELECT * FROM password_challenges WHERE user=? AND channel=? AND binding=?
                     AND errors<5 AND issued>?""",(uid,ch,binding,int(time.time())-600)).fetchone()
        if not r:
            raise invalid
        check=c.access.password(code,r["verifier"].split(":")[0])
        valid=hmac.compare_digest(check,r["verifier"])
        if valid:
            db.execute("UPDATE accounts SET secret=? WHERE id=?",(c.access.password(pw),uid))
            db.execute("DELETE FROM sessions WHERE user=?",(uid,))
            db.execute("DELETE FROM failed WHERE login=?",(name,))
        else:
            db.execute("UPDATE password_challenges SET errors=errors+1 WHERE user=?",(uid,))
    if not valid:
        raise invalid
    return {"ok":True}

PUBLIC=("/policy-auth/recovery/request","/policy-auth/recovery/reset")

def install(app):
    app.post(PUBLIC[0])(request_code)
    app.post(PUBLIC[1])(reset)
