"""Admin-only API profiles and server-side, Korea-calendar-month usage."""
import asyncio
import datetime as dt
import http.client
import json
import os
import re
import uuid
from fastapi import HTTPException

from admin.models.model_trials import SCHEMA as TRIAL_SCHEMA
SCHEMA=TRIAL_SCHEMA+"""
CREATE TABLE IF NOT EXISTS ai_profiles(provider TEXT PRIMARY KEY,model TEXT NOT NULL,secret BLOB,version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_spend(response TEXT PRIMARY KEY,month TEXT NOT NULL,units INTEGER,fx INTEGER);
CREATE INDEX IF NOT EXISTS spend_month ON ai_spend(month);
"""
ENV={"openai":"OPENAI_API_KEY","gemini":"GEMINI_API_KEY","claude":"ANTHROPIC_API_KEY"}
LABEL={"openai":"OpenAI","gemini":"Gemini","claude":"Claude"}
NOTICE="월 API 예산 도달 · 로컬 AI로 전환"


def profile(db,provider,unlock=False):
    from admin.monitoring.compare_calls import MODEL
    row=db.execute("SELECT model,secret,version FROM ai_profiles WHERE provider=?",(provider,)).fetchone()
    model=MODEL if provider=="openai" else row[0] if row else ""
    raw=row[1] if row else None
    env=os.getenv(ENV[provider],"").strip()
    if unlock:
        if not raw:return env
        from admin.models.policy_providers import protect
        try:return protect(raw,True).decode()
        except (OSError,UnicodeError):raise HTTPException(503,"키를 복호화하지 못했습니다. 다시 등록하세요.") from None
    rate=db.execute("SELECT input,output FROM model_rates WHERE provider=?",(provider,)).fetchone()
    return dict(rates=list(rate) if rate else None,model=model,source="암호화 저장" if raw else "환경 변수" if env else "미등록",
                configured=bool(raw or env),version=row[2] if row else 0)


def key():
    from admin.policies import policy_center as c
    with c.connection() as db:
        return profile(db,"openai",True)


def metadata(provider,model,secret):
    if provider=="gemini":
        host,path="generativelanguage.googleapis.com","/v1beta/models/"+model
        headers={"x-goog-api-key":secret}
    else:
        host,path="api.anthropic.com","/v1/models/"+model
        headers={"x-api-key":secret,"anthropic-version":"2023-06-01"}
    conn=http.client.HTTPSConnection(host,timeout=10)
    try:
        conn.request("GET",path,headers=headers)
        response=conn.getresponse()
        if response.status!=200:
            raise HTTPException(422,f"연결 실패 (HTTP {response.status}) · 키와 모델 접근 권한을 확인하세요.")
        obj=json.loads(response.read(256000))
        if not obj.get("name" if provider=="gemini" else "id"):raise ValueError()
    finally:conn.close()


def install(app):
    from admin.policies import policy_center as c
    from admin.models.policy_providers import protect
    @app.post("/policy-auth/system/provider")
    async def provider_action(body:dict):
        provider=body.get("provider")
        action=body.get("action")
        with c.connection() as db:
            c.access.require(db,0)
            if not isinstance(provider,str) or provider not in ENV or action not in ("save","test","remove"):
                raise HTTPException(422,"지원하지 않는 설정입니다.")
            info=profile(db,provider)
            supplied=body.get("key","")
            model=info["model"] if provider=="openai" else body.get("model","")
            if action!="remove":
                if not isinstance(model,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}",model):
                    raise HTTPException(422,"경로를 제외한 모델 ID를 입력하세요.")
                if not isinstance(supplied,str) or (supplied and not re.fullmatch(r"[!-~]{10,1024}",supplied)):
                    raise HTTPException(422,"공백 없이 올바른 API 키를 입력하세요.")
                secret=supplied or profile(db,provider,True)
                if not secret:raise HTTPException(422,"API 키를 입력하세요.")
                if secret in model or model.startswith(("sk-","AIza")):raise HTTPException(422,"모델 ID를 확인하세요.")
        if action=="test":
            try:
                if provider=="openai":
                    from admin.monitoring.stream_calls import open_peer
                    peer=await asyncio.wait_for(open_peer(secret),25)
                    await peer.close()
                else:
                    await asyncio.to_thread(metadata,provider,model,secret)
            except HTTPException:raise
            except Exception:raise HTTPException(503,"연결 실패 · 키, 모델 ID 및 네트워크를 확인하세요.") from None
            return dict(message=LABEL[provider]+(" 실시간 세션 연결 성공" if provider=="openai" else " 모델 조회 성공"))
        with c.connection(True) as db:
            c.access.require(db,0)
            if profile(db,provider)["version"]!=body.get("version"):
                raise HTTPException(409,"이미 변경되었습니다. 새로고침하세요.")
            if action=="remove":
                model,blob="",None
            elif supplied:
                try:blob=protect(supplied.encode())
                except OSError:raise HTTPException(503,"암호화 실패 · 키를 저장하지 않았습니다.") from None
            else:
                old=db.execute("SELECT secret FROM ai_profiles WHERE provider=?",(provider,)).fetchone()
                blob=old[0] if old else None
            if provider!="openai":
                rates=body.get("rates") if action=="save" else None
                db.execute("DELETE FROM model_rates WHERE provider=?",(provider,))
                if rates is not None:
                    if not isinstance(rates,list) or len(rates)!=2 or not all(type(n) in (int,float) and 0<=n<=10000 for n in rates):
                        raise HTTPException(422,"입력 및 출력 단가를 확인하세요.")
                    db.execute("INSERT INTO model_rates VALUES(?,?,?)",(provider,*rates))
            db.execute("INSERT OR REPLACE INTO ai_profiles VALUES(?,?,?,?)",(provider,model,blob,info["version"]+1))
            c.access.log(db,0,"AI 연결 설정",provider=provider,operation=action)
            return profile(db,provider)


def month():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m")


def price(usage):
    # Same 1e-7 USD units as cost.js. Reject incomplete breakdowns.
    try:
        i,o=usage["input_token_details"],usage["output_token_details"]
        if i.get("image_tokens") or o.get("image_tokens"):return None
        cache=i.get("cached_tokens_details") or {}
        cached=i.get("cached_tokens",0)
        ct,ca=cache.get("text_tokens",0),cache.get("audio_tokens",0)
        counts=(i["text_tokens"]-ct,i.get("audio_tokens",0)-ca,cached,o["text_tokens"],o.get("audio_tokens",0))
        if any(type(x)!=int or x<0 for x in counts) or ct+ca!=cached:return None
        if sum(counts[:3])!=usage["input_tokens"] or sum(counts[3:])!=usage["output_tokens"]:return None
        return sum(q*p for q,p in zip(counts,(40,320,4,240,640)))
    except (KeyError,TypeError,AttributeError):return None


def usage_summary(db,cfg):
    period=month()
    amount,unknown=db.execute("SELECT coalesce(sum(units*fx),0),count(*)-count(units) FROM ai_spend WHERE month=?",(period,)).fetchone()
    return dict(month=period,spent=amount/1e7,unknown=unknown,budget=cfg["budget"],
                blocked=bool(cfg["budget"] and amount>=cfg["budget"]*10**7))


def blocked():
    from admin.policies import policy_center as c
    from admin.operations.system_settings import read
    with c.connection() as db:
        cfg=read(db)["values"]
        return bool(cfg["budget"] and usage_summary(db,cfg)["blocked"])


def record(row):
    from admin.policies import policy_center as c
    from admin.operations.system_settings import read
    with c.connection(True) as db:
        cfg=read(db)["values"]
        db.execute("INSERT OR IGNORE INTO ai_spend VALUES(?,?,?,?)",
                   (row.get("response_id") or uuid.uuid4().hex,month(),row["units"] if "units" in row else price(row.get("usage")),cfg["fx"]))
        return usage_summary(db,cfg)["blocked"]
