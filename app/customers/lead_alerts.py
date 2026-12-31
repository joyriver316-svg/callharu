"""Durable lead notifications. SMTP and SOLAPI secrets use Windows account encryption."""
from contextlib import closing
import logging
import re
import sqlite3
from shared.db import sqlstore
import threading
import time
from fastapi import HTTPException, Request
from app.customers import lead_receipts
from admin.policies import policy_delivery as delivery
from admin.models import policy_providers as providers

SCHEMA="""
CREATE TABLE IF NOT EXISTS activation_template(id INTEGER PRIMARY KEY,template TEXT);
CREATE TABLE IF NOT EXISTS monthly_template(id INTEGER PRIMARY KEY,template TEXT);
CREATE TABLE IF NOT EXISTS report_templates(id INTEGER PRIMARY KEY CHECK(id=1),weekly TEXT,verify TEXT);
CREATE TABLE IF NOT EXISTS lead_settings(
 id INTEGER PRIMARY KEY CHECK(id=1), actor TEXT, email INTEGER, kakao INTEGER, template TEXT);
CREATE TABLE IF NOT EXISTS campaign_contacts(
 id INTEGER PRIMARY KEY CHECK(id=1),company TEXT,contact TEXT,recipient TEXT,phone TEXT,domain TEXT,live INTEGER);
CREATE TABLE IF NOT EXISTS lead_outbox(
 ticket TEXT PRIMARY KEY, lead INTEGER, channel TEXT, state TEXT DEFAULT '대기',
 attempts INTEGER DEFAULT 0,due INTEGER DEFAULT 0,UNIQUE(lead,channel));
CREATE TABLE IF NOT EXISTS lead_business(lead INTEGER PRIMARY KEY,number TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS remove_lead_business AFTER DELETE ON leads BEGIN
 DELETE FROM lead_business WHERE lead=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS remove_lead_alerts AFTER DELETE ON leads BEGIN
 DELETE FROM lead_outbox WHERE lead=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS new_lead_alerts AFTER INSERT ON leads BEGIN
 INSERT INTO lead_outbox(ticket,lead,channel) VALUES(lower(hex(randomblob(16))),NEW.id,'email');
 INSERT INTO lead_outbox(ticket,lead,channel) VALUES(lower(hex(randomblob(16))),NEW.id,'kakao');
END;
"""+providers.SCHEMA+lead_receipts.SCHEMA
LABELS={'email':'이메일','kakao':'카카오톡'}


def settings(db):
    row=db.execute('SELECT * FROM lead_settings WHERE id=1').fetchone()
    pref=dict(row) if row else dict(actor='',email=0,kakao=0,template='')
    contact=db.execute('SELECT * FROM campaign_contacts WHERE id=1').fetchone()
    pref.update(dict(contact) if contact else dict(company='',contact='',recipient='',phone='',domain='',live=0))
    return pref


def public_info(db):
    row=db.execute("SELECT company,contact,domain,live FROM campaign_contacts WHERE id=1").fetchone()
    return dict(row) if row else dict(company='',contact='',domain='',live=0)


def registered(db,ch):
    return bool(db.execute('SELECT 1 FROM provider_settings WHERE channel=?',(ch,)).fetchone())


def target(path,pref,ch,local,testing=False):
    if not testing and not pref[ch]:return '수신 꺼짐',None,None
    with closing(sqlstore.reader(path)) as db:
        db.row_factory=sqlite3.Row
        row=db.execute("SELECT id FROM accounts WHERE login=? AND admin=1 AND enabled=1",(pref['actor'],)).fetchone()
        if not row:return '관리자 확인 필요',None,None
        address=pref['recipient' if ch=='email' else 'phone']
        if not address:return '수신처 미등록',None,None
        source=local if registered(local,ch) else db
        if not sqlstore.has(source,'provider_settings'):
            return '발송 서버 미설정',None,None
        cfg,enabled,_=providers.config(source,ch)
        if ch=='kakao':
            if not pref['template']:return '전용 템플릿 미등록',None,None
            cfg['SOLAPI_TEMPLATE_ID']=pref['template']
        if not enabled or not delivery.valid(ch,cfg):return '발송 서버 미설정',None,None
        return '준비 완료',address,cfg


def run_one(portal):
    # A short lease avoids duplicate workers. Uncertain outcomes require manual review.
    now=int(time.time())
    with portal.database(True) as db:
        db.execute("UPDATE lead_outbox SET state='결과 미확인' WHERE state='발송 중' AND due<=?",(now,))
        row=db.execute("""SELECT * FROM lead_outbox WHERE state IN ('대기','재시도')
           AND due<=? ORDER BY rowid LIMIT 1""",(now,)).fetchone()
        if not row:return False
        ch=row['channel']
        pref=settings(db)
        state,address,cfg=target(portal.ADMIN,pref,ch,db)
        if not address:
            db.execute('UPDATE lead_outbox SET state=? WHERE ticket=?',(state,row['ticket']))
            return True
        db.execute("UPDATE lead_outbox SET state='발송 중',attempts=attempts+1,due=? WHERE ticket=?",
                   (now+120,row['ticket']))
    code='A-'+str(row['lead']).zfill(6)
    try:
        sender=delivery.mail if ch=='email' else delivery.kakao
        sender(address,code,'사전 신청 접수',cfg)
        state='발송 접수'
    except (delivery.Temporary,ConnectionRefusedError):
        state='재시도' if row['attempts']<3 else '발송 실패'
    except (ValueError,delivery.smtplib.SMTPAuthenticationError,delivery.smtplib.SMTPRecipientsRefused):
        state='발송 실패'
    except Exception:
        state='결과 미확인'
    with portal.database(True) as db:
        db.execute('UPDATE lead_outbox SET state=?,due=? WHERE ticket=?',
                   (state,now+60*2**row['attempts'],row['ticket']))
    return True


def worker(portal,stop):
    while not stop.wait(3):
        try:
            with portal.database() as db:
                if not db.execute("""SELECT 1 FROM lead_outbox WHERE state IN ('대기','발송 중','재시도')
                      AND due<=? UNION ALL SELECT 1 FROM receipts WHERE state IN ('대기','발송 중','재시도')
                      AND due<=? LIMIT 1""",(int(time.time()),int(time.time()))).fetchone():continue
            for _ in range(6):
                if stop.is_set():break
                receipt=lead_receipts.run_one(portal)
                if not run_one(portal) and not receipt:break
        except Exception:
            logging.warning('Callharu lead notification worker needs attention')
            stop.wait(30)


def install(portal):
    lead_receipts.install(portal)
    @portal.app.get('/api/alerts')
    def status(request:Request):
        actor=portal.admin(request)
        with portal.database() as db:
            pref=settings(db)
            ids=db.execute('SELECT weekly,verify FROM report_templates').fetchone()
            monthly=db.execute('SELECT template FROM monthly_template WHERE id=1').fetchone()
            act=db.execute('SELECT template FROM activation_template WHERE id=1').fetchone()
            pref['activation']=act[0] if act else ''
            pref['monthly']=monthly[0] if monthly else ''
            pref.update(weekly=ids[0] if ids else '',verify=ids[1] if ids else '')
            jobs={}
            for r in db.execute('SELECT lead,channel,state FROM lead_outbox'):
                jobs.setdefault(r[0],{})[r[1]]=r[2]
            states={}
            senders={}
            for ch in LABELS:
                local=registered(db,ch)
                cfg=providers.config(db,ch)[0] if local else {}
                values={k:cfg.get(k,'') for k in providers.FIELDS[ch]
                        if k not in providers.PRIVATE and k not in ('SOLAPI_RESET_ID','SOLAPI_TEMPLATE_ID')}
                try:
                    state,address,effective=target(portal.ADMIN,pref,ch,db,True)
                except sqlite3.Error:
                    state,address='관리센터 설정 확인',None
                states[ch]=state if pref[ch] else '수신 꺼짐'
                last=db.execute('SELECT * FROM provider_tests WHERE user=? AND channel=?',(actor,ch)).fetchone()
                latest=''
                if address and last and last['fingerprint']==providers.fingerprint(effective,address):
                    latest=last['result']
                    if latest in ('전송 중','접수 완료') and time.time()-last['sent']>=600:
                        latest='확인 시간 만료'
                senders[ch]=dict(local=local,values=values,stored=[k for k in providers.PRIVATE if cfg.get(k)],
                                 state=state,latest=latest)
        return dict(settings=pref,states=states,jobs=jobs,actor=actor,senders=senders)

    def destination(db,ch,data):
        state,address,cfg=target(portal.ADMIN,settings(db),ch,db,True)
        if not address or address!=data.get('address'):
            raise HTTPException(409,'저장한 수신처와 발송 설정을 다시 확인하세요.')
        return address,cfg

    @portal.app.post('/api/alerts/test')
    def test(data:dict,request:Request):
        actor=portal.admin(request)
        ch=providers.channel(data)
        with portal.database(True) as db:
            address,cfg=destination(db,ch,data)
            now,key,code=providers.begin_test(db,actor,ch,cfg,address)
        event='사전 신청 수신 테스트' if ch=='email' else '수신 테스트'
        state=providers.deliver_test(ch,address,code,cfg,event)
        with portal.database(True) as db:
            db.execute("UPDATE provider_tests SET result=? WHERE user=? AND channel=? AND sent=? AND fingerprint=?",
                       (state,actor,ch,now,key))
        return dict(state=state)

    @portal.app.post('/api/alerts/confirm')
    def confirm(data:dict,request:Request):
        actor=portal.admin(request)
        ch=providers.channel(data)
        with portal.database(True) as db:
            address,cfg=destination(db,ch,data)
            ok,state=providers.check_test(db,actor,ch,providers.fingerprint(cfg,address),True,data)
        if not ok:
            raise HTTPException(422,'번호를 다시 확인하세요.' if state=='접수 완료' else '5회 실패했습니다. 다시 발송하세요.')
        return dict(state=state)

    @portal.app.post('/api/alerts')
    def save(data:dict,request:Request):
        actor=portal.admin(request)
        template=portal.field(data,'template',100,True)
        if template and not re.fullmatch('[A-Za-z0-9_-]+',template):raise HTTPException(422,'템플릿 ID를 확인하세요.')
        company=portal.field(data,'company',80)
        contact=portal.field(data,'contact',254)
        recipient=portal.field(data,'recipient',254,True)
        phone=re.sub('[ -]','',portal.field(data,'phone',16,True))
        domain=portal.field(data,'domain',200,True).lower().removeprefix('https://').rstrip('/')
        live=data.get('live') is True
        for mail in [contact]+([recipient] if recipient or data.get('email') else []):
            if not re.fullmatch(r'[A-Za-z0-9_.+%-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',mail):
                raise HTTPException(422,'이메일 주소를 확인하세요.')
        if (phone or data.get('kakao')) and not re.fullmatch('010[0-9]{8}',phone):
            raise HTTPException(422,'카카오톡 휴대폰 번호를 확인하세요.')
        if (live or domain) and not re.fullmatch(r'(?:[a-z0-9-]+\.)+[a-z]{2,63}',domain):
            raise HTTPException(422,'공개할 도메인을 확인하세요.')
        with portal.database(True) as db:
            if 'activation' in data:
                key=portal.field(data,'activation',100,True)
                if not re.fullmatch('[A-Za-z0-9_-]*',key):raise HTTPException(422,'체험 안내 템플릿 ID를 확인하세요.')
                db.execute('REPLACE INTO activation_template VALUES(1,?)',(key,))
            if 'monthly' in data:
                mid=portal.field(data,'monthly',100,True)
                if not re.fullmatch('[A-Za-z0-9_-]*',mid):raise HTTPException(422,'월간 템플릿 ID를 확인하세요.')
                db.execute('REPLACE INTO monthly_template VALUES(1,?)',(mid,))
            if 'weekly' in data or 'verify' in data:
                ids=[portal.field(data,k,100,True) for k in ('weekly','verify')]
                if any(not re.fullmatch('[A-Za-z0-9_-]*',v) for v in ids):raise HTTPException(422,'리포트 템플릿 ID를 확인하세요.')
                db.execute('REPLACE INTO report_templates VALUES(1,?,?)',ids)
            changes=data.get('senders',{})
            if not isinstance(changes,dict):
                raise HTTPException(422,'발송 설정을 확인하세요.')
            old=settings(db)
            for ch,addr in [('email','recipient'),('kakao','phone')]:
                if old[addr]!=(recipient if ch=='email' else phone) or (ch=='kakao' and old['template']!=template):
                    db.execute("UPDATE provider_tests SET fingerprint='',token='' WHERE channel=?",(ch,))
                if ch not in changes:continue
                values=changes[ch]
                if not isinstance(values,dict):
                    raise HTTPException(422,'발송 정보를 확인하세요.')
                body=dict(channel=ch,enabled=True,reset=values.get('reset') is True,
                          values=dict(values,SOLAPI_TEMPLATE_ID=template,SOLAPI_RESET_ID=''))
                try:
                    providers.store_config(db,actor,body,inherit=False)
                except HTTPException as exc:
                    raise HTTPException(exc.status_code,LABELS[ch]+' · '+exc.detail) from None
            db.execute('REPLACE INTO campaign_contacts VALUES(1,?,?,?,?,?,?)',
                       (company,contact,recipient,phone,domain,live))
            db.execute('REPLACE INTO lead_settings VALUES(1,?,?,?,?)',
                       (actor,data.get('email') is True,data.get('kakao') is True,template))
        return {'ok':True}

    @portal.app.post('/api/alerts/{lid}/{ch}')
    def retry(lid:int,ch:str,request:Request):
        portal.admin(request)
        with portal.database(True) as db:
            if ch not in LABELS or target(portal.ADMIN,settings(db),ch,db)[0]!='준비 완료':
                raise HTTPException(409,'알림 수신처와 발송 서버 설정을 확인하세요.')
            if not db.execute("""UPDATE lead_outbox SET state='대기',attempts=0,due=0 WHERE lead=? AND channel=?
                          AND state NOT IN ('발송 중','발송 접수','대기','재시도')""",(lid,ch)).rowcount:
                raise HTTPException(409,'이미 처리 중이거나 발송된 알림입니다.')
        return {'ok':True}
