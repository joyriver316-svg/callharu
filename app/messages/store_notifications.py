"""Transactional booking messages. Provider requests never run under the database lock."""
import json
import logging
import os
import re
from datetime import datetime
from typing import Literal

from cryptography.fernet import InvalidToken
from fastapi import HTTPException, Request
from pydantic import Field

from app.customers import store_contacts, store_feedback
from core.bookings.store_schedule import SEOUL, Strict

SCHEMA = """
CREATE TABLE IF NOT EXISTS store_message_settings(
 uid INTEGER PRIMARY KEY CHECK(uid>0), revision INTEGER NOT NULL, prefs TEXT NOT NULL, owner_cipher BLOB);
CREATE TABLE IF NOT EXISTS store_message_content(
 job_id INTEGER PRIMARY KEY CHECK(job_id>0), body TEXT NOT NULL, live INTEGER NOT NULL,
 expires INTEGER NOT NULL, finished INTEGER);
CREATE INDEX IF NOT EXISTS store_message_due ON store_booking_outbox(state,due_at);
CREATE INDEX IF NOT EXISTS store_message_history ON store_booking_outbox(uid,id);
"""
DEFAULT = dict(enabled=False, owner=False, customer=True, reminder=True, hours=24, naver=False, feedback=False)
RETRIES = (60, 300, 1800)
log = logging.getLogger(__name__)


class Temporary(Exception):
    """The provider explicitly refused the request temporarily."""


class Rejected(Exception):
    """The provider explicitly refused this message."""


class Settings(Strict):
    revision: int = Field(ge=0)
    enabled: bool
    owner: bool
    customer: bool
    reminder: bool
    hours: Literal[1, 2, 3, 6, 12, 24, 48]
    naver: bool
    feedback: bool = False
    phone: str = Field(default='',max_length=24)
    clearPhone: bool = False


def live_mode(setting='CALLHARU_SMS_LIVE'):
    from app import callharu_portal as p
    from shared.db import sqlstore
    return (os.getenv(setting)=='1' and not getattr(p,'LOCAL_BOOKING_TEST',False)
            and not getattr(sqlstore,'local_binding',None) and not getattr(p,'STORE_BOOKING_DISABLED',False))


def preferences(db,uid):
    row=db.execute('SELECT * FROM store_message_settings WHERE uid=?',(uid,)).fetchone()
    if not row:
        return dict(DEFAULT,revision=0),None
    return {**DEFAULT, **json.loads(row['prefs']), 'revision': row['revision']},row['owner_cipher']


def allowed(prefs,kind,mode):
    if prefs.get('paused') or not prefs['enabled'] or prefs.get('liveConsent',False)!=live_mode():
        return False
    if kind=='request':
        return prefs['owner']
    if kind=='feedback':
        return prefs['feedback'] and mode!='naver_manual'
    if mode=='naver_manual' and not prefs['naver']:
        return False
    return prefs['reminder' if kind=='reminder' else 'customer']


def configure(db,uid,settings):
    old,cipher=preferences(db,uid)
    if old['revision']!=settings.revision:
        raise HTTPException(409,'문자 설정이 변경되었습니다. 다시 열어 주세요.')
    phone=re.sub('[ -]','',settings.phone)
    if settings.clearPhone:
        cipher=None
    elif phone:
        if not re.fullmatch('010[0-9]{8}',phone):
            raise HTTPException(422,'사장님 휴대전화 번호를 확인하세요.')
        cipher=store_contacts._cipher().encrypt(phone.encode())
    if settings.enabled and settings.feedback and live_mode():
        from app import callharu_portal as p
        if not p.HOST:
            raise HTTPException(422,'설문을 받을 공개 호스트를 설정하세요.')
    if settings.enabled and settings.owner and not cipher:
        raise HTTPException(422,'신규 요청 알림을 받을 휴대전화 번호를 입력하세요.')
    prefs=settings.model_dump(exclude={'phone','clearPhone','revision'})
    prefs['liveConsent']=live_mode()
    prefs['paused']=old.get('paused',False)
    db.execute('INSERT OR REPLACE INTO store_message_settings(uid,revision,prefs,owner_cipher) VALUES(?,?,?,?)',
               (uid,settings.revision+1,json.dumps(prefs),cipher))
    # Revoke queued messages immediately. Re-enabling never replays a backlog.
    for row in db.execute("""SELECT j.id,j.kind,b.mode FROM store_booking_outbox j
        JOIN store_bookings b ON b.uid=j.uid AND b.id=j.booking_id
        WHERE j.uid=? AND j.state IN ('pending','claimed')""",(uid,)).fetchall():
        if not allowed(prefs,row['kind'],row['mode']) or (row['kind']=='request' and (phone or settings.clearPhone)):
            db.execute("UPDATE store_booking_outbox SET state='skipped' WHERE id=?",(row['id'],))
    return dict(revision=settings.revision+1)


def render(shop,snapshot,start,kind):
    if kind=='feedback':
        return f'[{shop}] 방문해 주셔서 감사합니다. 이용은 어떠셨나요?\n만족도 설문에 참여해 주세요. (72시간 이내 1회)'
    when=datetime.fromtimestamp(start,SEOUL).strftime('%m월 %d일 %H:%M')
    industry=snapshot.get('template','일반')
    option=snapshot.get('option')
    duration=snapshot.get('durationMin',0)+snapshot.get('extraMin',0)
    title={'request':'새 예약 요청','confirmed':'예약 확정','changed':'예약 변경',
           'cancelled':'예약 취소','reminder':'방문 예정 안내'}[kind]
    # Avoid names, contact details and medical information in lock-screen notifications.
    if industry=='음식점':
        detail=f"식사 {snapshot['partySize']}명"
        if option and option!='일반' and kind!='cancelled':
            detail+=' · '+option.replace(' 요청','')+' 요청'
    elif industry=='병원':
        detail='방문 예약'
    elif industry in ('미용실','네일아트'):
        detail=snapshot.get('name') or industry
        if option in ('젤 제거','긴 머리'):
            detail+=' · '+option
        if duration:
            detail+=f' · 약 {duration}분'
    else:
        detail=snapshot.get('name') or '방문'
    suffix={'request':'예약 대기함에서 확인해 주세요.','confirmed':'예약이 확정되었습니다.',
            'changed':'변경된 방문 시간과 내용을 확인해 주세요.','cancelled':'예약이 취소되었습니다.',
            'reminder':'방문 시간을 확인해 주세요. 변경이 필요하면 매장에 연락해 주세요.'}
    if kind=='reminder' and industry=='병원':
        suffix[kind]='방문 시간을 확인해 주세요. 준비물과 접수 문의는 병원에 연락해 주세요.'
    return f'[{shop}] {title}\n{when} · {detail}\n{suffix[kind]}'


def enqueue(db,uid,result,action,actor,previous,now):
    if action in ('request_move','request_cancel','reject_change'):
        return
    from core.bookings.store_booking import booking
    row=booking(db,uid,result['id'])
    status=row['status']
    db.execute("""UPDATE store_booking_outbox SET state='skipped'
                  WHERE uid=? AND booking_id=? AND version<>? AND state IN ('pending','claimed')""",
               (uid,row['id'],row['version']))
    prefs,_=preferences(db,uid)
    if not prefs['enabled']:
        return
    jobs=[]
    if action=='create' and actor!='owner' and status=='requested':
        jobs.append(('request',now))
    if action=='complete' and store_feedback.valid(db,row,now):
        jobs.append(('feedback',now+7200))
    if status=='confirmed':
        jobs.append(('changed' if previous=='confirmed' else 'confirmed',now))
        due=row['start_at']-prefs['hours']*3600
        if due>now:
            jobs.append(('reminder',due))
    if status=='cancelled' and previous=='confirmed':
        jobs.append(('cancelled',now))
    for kind,due in jobs:
        if not allowed(prefs,kind,row['mode']):
            continue
        role='owner' if kind=='request' else 'customer'
        if role=='customer' and not row['contact_id']:
            continue
        expires=now+3600 if kind=='cancelled' else min(row['start_at'],due+3600)
        if kind=='feedback':
            expires=due+3600
        if due>=expires:
            continue
        shop=json.loads(db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()[0]).get('shop','매장')
        body=render(shop,json.loads(row['snapshot'] or '{}'),row['start_at'],kind)
        dedupe=f"{uid}:{row['id']}:{row['version']}:{role}:{kind}"
        job=db.execute("""INSERT INTO store_booking_outbox(uid,booking_id,version,recipient_role,kind,due_at,state,dedupe_key)
                         VALUES(?,?,?,?,?,?,'pending',?)""",
                       (uid,row['id'],row['version'],role,kind,due,dedupe)).lastrowid
        db.execute('INSERT INTO store_message_content(job_id,body,live,expires) VALUES(?,?,?,?)',
                   (job,body,int(live_mode()),expires))


def recipient(db,job,now):
    prefs,cipher=preferences(db,job['uid'])
    row=db.execute('SELECT * FROM store_bookings WHERE uid=? AND id=?',
                   (job['uid'],job['booking_id'])).fetchone()
    expected={'request':'requested','cancelled':'cancelled','feedback':'completed'}.get(job['kind'],'confirmed')
    if (not row or row['version']!=job['version'] or row['status']!=expected or now>=job['expires']
            or not allowed(prefs,job['kind'],row['mode'])):
        return None
    if job['kind']=='feedback' and not store_feedback.valid(db,row,now):
        return None
    if job['recipient_role']=='customer':
        contact=db.execute('SELECT phone_cipher FROM store_contacts WHERE uid=? AND id=? AND purge_at>?',
                           (job['uid'],row['contact_id'],now)).fetchone()
        cipher=contact[0] if contact else None
    if not cipher:
        return None
    number=store_contacts._cipher().decrypt(cipher).decode()
    if number.startswith('+82'):
        number='0'+number[3:]
    return number if re.fullmatch('01[016789][0-9]{7,8}',number) else None


def dispatch_due(now,sender,*,limit=30,clock=None):
    from app import callharu_portal as p
    active=int(live_mode())
    count=0
    query="""SELECT j.id FROM store_booking_outbox j JOIN store_message_content m ON m.job_id=j.id
             WHERE m.live=? AND ((j.state='pending' AND j.due_at<=?) OR
             (j.state IN ('claimed','sending') AND j.lease_until<=?))
             ORDER BY j.due_at,j.id LIMIT 1"""
    for _ in range(limit):
        if clock:
            now=clock()
        with p.database() as db:
            if not db.execute(query,(active,now,now)).fetchone():
                break
        with p.database() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute(query,(active,now,now)).fetchone()
            if not row:
                break
            ident=row[0]
            # A worker may die after its network call. Never retry that uncertainty.
            if db.execute("UPDATE store_booking_outbox SET state='unknown' WHERE id=? AND state='sending'",
                          (ident,)).rowcount:
                continue
            db.execute("UPDATE store_booking_outbox SET state='claimed',lease_until=? WHERE id=?",(now+60,ident))
        with p.database() as db:
            db.execute('BEGIN IMMEDIATE')
            job=db.execute("""SELECT j.*,m.body,m.expires FROM store_booking_outbox j
                JOIN store_message_content m ON m.job_id=j.id WHERE j.id=? AND j.state='claimed' AND m.live=?""",
                (ident,active)).fetchone()
            if not job:
                continue
            try:
                if clock:
                    now=clock()
                address=recipient(db,job,now)
            except (HTTPException,InvalidToken):
                db.execute("UPDATE store_booking_outbox SET state='failed' WHERE id=?",(ident,))
                continue
            if not address:
                db.execute("UPDATE store_booking_outbox SET state='skipped' WHERE id=?",(ident,))
                continue
            body=job['body']
            if job['kind']=='feedback':
                if active and not p.HOST:
                    db.execute("UPDATE store_booking_outbox SET state='failed' WHERE id=?", (ident,))
                    continue
                origin='https://'+p.HOST if active else 'http://127.0.0.1:8030'
                body+='\n'+origin+store_feedback.issue(db,job,now)
            db.execute("UPDATE store_booking_outbox SET state='sending',attempts=attempts+1,lease_until=? WHERE id=?",(now+60,ident))
        provider=None
        due=job['due_at']
        try:
            provider=sender(address,body)
            state='accepted' if active else 'simulated'
            count+=1
        except Temporary:
            state='failed'
            if job['attempts']<len(RETRIES):
                due=now+RETRIES[job['attempts']]
                if due<job['expires']:
                    state='pending'
        except Rejected:
            state='failed'
        except Exception:
            state='unknown'
        with p.database() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""UPDATE store_booking_outbox SET state=?,provider_id=?,due_at=?,lease_until=NULL
                          WHERE id=? AND state='sending'""",(state,provider,due,ident))
            if state!='pending':
                db.execute('UPDATE store_message_content SET finished=? WHERE job_id=?',(now,ident))
    return count


def simulate(address,body):
    return None


def worker(portal,stop,sender=simulate):
    cleanup_at=0
    while not stop.is_set():
        try:
            if (sender is simulate)==(not live_mode()):
                dispatch_due(portal.now(),sender,clock=portal.now)
                if portal.now()>=cleanup_at:
                    with portal.database() as db:
                        db.execute('BEGIN IMMEDIATE')
                        store_feedback.purge(db,portal.now())
                    cleanup_at=portal.now()+3600
        except Exception:
            log.warning('Booking notification worker unavailable')
        stop.wait(5)


def install(portal):
    from core.bookings.store_booking import owner, config
    from core.stores.store_templates import suggest
    store_feedback.install(portal)

    @portal.app.get('/api/store-booking/messages')
    def history(request: Request):
        with portal.database() as db:
            uid=owner(db,request)
            prefs,cipher=preferences(db,uid)
            if prefs.pop('liveConsent',False)!=live_mode():
                prefs['enabled']=False
            cfg=config(db,uid)
            profile=json.loads(db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()[0])
            kind=cfg['policy'].get('template') or suggest(profile)
            examples={'음식점':dict(partySize=4,option='일반'),'미용실':dict(name='커트',durationMin=60),
                      '네일아트':dict(name='젤 네일',option='젤 제거',durationMin=60,extraMin=20)}
            sample=dict(examples.get(kind,{}),template=kind)
            when=portal.now()+3*86400
            preview={key:render(profile.get('shop','매장'),sample,when+(3600 if key=='changed' else 0),key)
                     for key in ('request','confirmed','changed','cancelled','reminder','feedback')}
            responses=db.execute('''SELECT booking_id,score,comment,used_at FROM store_booking_feedback
                WHERE uid=? AND used_at>? ORDER BY used_at DESC LIMIT 50''',
                (uid,portal.now()-store_feedback.RETENTION)).fetchall()
            jobs=db.execute("""SELECT j.id,j.booking_id,j.kind,j.state,j.due_at,j.attempts,j.provider_id,m.body,m.finished,m.live
                    FROM store_booking_outbox j JOIN store_message_content m ON m.job_id=j.id
                    WHERE j.uid=? ORDER BY j.id DESC LIMIT 50""",(uid,))
            return dict(prefs=prefs,hasPhone=bool(cipher),live=live_mode(),industry=kind,
                        preview=preview,local=bool(getattr(portal,'LOCAL_BOOKING_TEST',False)),
                        responses=[dict(r) for r in responses],jobs=[dict(row) for row in jobs])

    @portal.app.post('/api/store-booking/messages')
    def update(request:Request, settings:Settings):
        with portal.database(True) as db:
            return configure(db,owner(db,request),settings)

    @portal.app.post('/api/store-booking/messages/{ident}/preview')
    def preview(request:Request,ident:int):
        if not getattr(portal,'LOCAL_BOOKING_TEST',False) or live_mode():
            raise HTTPException(403,'개발용 모의 발송만 가능합니다.')
        with portal.database() as db:
            uid=owner(db,request)
            job=db.execute("""SELECT j.*,m.expires FROM store_booking_outbox j
                JOIN store_message_content m ON m.job_id=j.id WHERE j.uid=? AND j.id=? AND m.live=0
                AND j.state='pending' AND j.kind='reminder'""",(uid,ident)).fetchone()
            if not job:
                raise HTTPException(409,'내역을 새로고침하세요.')
            return dict(ready=bool(recipient(db,job,max(portal.now(),job['due_at']))))

    @portal.app.post('/api/store-booking/messages/{ident}/resolve')
    def resolve(request:Request,ident:int,data:dict):
        outcome=portal.field(data,'outcome',12,choices=('accepted','failed'))
        with portal.database(True) as db:
            uid=owner(db,request)
            if not db.execute("""UPDATE store_booking_outbox SET state=? WHERE uid=? AND id=? AND state='unknown'""",
                              (outcome,uid,ident)).rowcount:
                raise HTTPException(409,'처리할 수 없는 문자입니다.')
            db.execute('UPDATE store_message_content SET finished=? WHERE job_id=?',(portal.now(),ident))
            return dict(state=outcome)
