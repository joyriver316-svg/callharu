"""Internal follow-up reminders. All schedule dates are Korean calendar dates."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import logging
import re
import sqlite3
import time
from fastapi import HTTPException, Request
import policy_delivery as delivery

KST=timezone(timedelta(hours=9))
SCHEMA="""
CREATE TABLE IF NOT EXISTS follow_settings(
 id INTEGER PRIMARY KEY CHECK(id=1),email INTEGER,kakao INTEGER,clock TEXT,template TEXT,actor TEXT);
CREATE TABLE IF NOT EXISTS follow_jobs(
 lead INTEGER, owner TEXT, day TEXT, channel TEXT, state TEXT, attempts INTEGER, due INTEGER,
 changed INTEGER, PRIMARY KEY(lead,owner,day,channel));
CREATE TRIGGER IF NOT EXISTS delete_follow AFTER DELETE ON leads BEGIN
 DELETE FROM follow_jobs WHERE lead=OLD.id;
END;
CREATE INDEX IF NOT EXISTS leads_due ON leads(follow);
"""
CLOSED=('상담 완료','서비스 도입 확정','도입 완료')


def flags(row,today):
    stage=row['stage']
    date=row['follow'] if stage not in CLOSED else ''
    overdue=bool(date and date<today)
    return dict(today=date==today,overdue=overdue,
                pending=overdue or stage=='신규 신청' or (stage=='상담 예정' and not date),
                converted=stage in ('서비스 도입 확정','도입 완료'))


def settings(db):
    row=db.execute('SELECT * FROM follow_settings WHERE id=1').fetchone()
    return dict(row) if row else dict(email=0,kakao=0,clock='09:00',template='',actor='')


def accounts(portal):
    with closing(sqlite3.connect(portal.ADMIN.as_uri()+'?mode=ro',uri=True)) as users:
        users.row_factory=sqlite3.Row
        has=users.execute("SELECT 1 FROM sqlite_master WHERE name='delivery_preferences'").fetchone()
        result={}
        for row in users.execute('SELECT id,login,name FROM accounts WHERE enabled=1 ORDER BY name'):
            p=delivery.prefs(users,row['id']) if has else {}
            result[row['login']]=dict(login=row['login'],name=row['name'],email=p.get('email',''),kakao=p.get('kakao',''))
        return result


def dashboard(portal,db,rows):
    today=datetime.now(KST).date().isoformat()
    for row in rows:row.update(flags(row,today))
    staff=[]
    for a in accounts(portal).values():
        staff.append(dict(login=a['login'],name=a['name'],email=bool(a['email']),kakao=bool(a['kakao'])))
    jobs=[dict(r) for r in db.execute('SELECT * FROM follow_jobs ORDER BY changed DESC LIMIT 100')]
    return dict(today=today,staff=staff,reminders=settings(db),jobs=jobs)


def reserve(portal,now):
    local=datetime.fromtimestamp(now,KST)
    today=local.date().isoformat()
    with portal.database() as db:
        cfg=settings(db)
        if not (cfg['email'] or cfg['kakao']) or local.strftime('%H:%M')<cfg['clock']:return
        if not db.execute("SELECT 1 FROM leads WHERE follow=? AND owner!='' LIMIT 1",(today,)).fetchone():return
    with portal.database(True) as db:
        cfg=settings(db)
        if local.strftime('%H:%M')<cfg['clock']:return
        db.execute("UPDATE follow_jobs SET state='결과 미확인',changed=? WHERE state='발송 중' AND due<=?",(now,now))
        db.execute("UPDATE follow_jobs SET state='일정 변경' WHERE state='재시도' AND day<?",(today,))
        users=None
        for row in db.execute("SELECT * FROM leads WHERE follow=? AND owner!='' ORDER BY id",(today,)):
            if not flags(row,today)['today']:continue
            for ch in ('email','kakao'):
                if not cfg[ch]:continue
                key=(row['id'],row['owner'],today,ch)
                job=db.execute("SELECT * FROM follow_jobs WHERE lead=? AND owner=? AND day=? AND channel=?",key).fetchone()
                if job and (job['state'] not in ('재시도','계정 확인','수신처 미등록','서버 설정 확인') or job['due']>now):continue
                if users is None:users=accounts(portal)
                user=users.get(row['owner'])
                address=user and user[ch]
                state='계정 확인' if not user else '수신처 미등록'
                if address:
                    _,address,provider=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,address)
                    state='발송 중' if address else '서버 설정 확인'
                attempts=(job['attempts'] if job else 0)+int(bool(address))
                db.execute("REPLACE INTO follow_jobs VALUES(?,?,?,?,?,?,?,?)",(*key,state,attempts,now+(180 if address else 60),now))
                if address:return key,address,provider,attempts


def run_one(portal,now=None):
    now=int(time.time()) if now is None else now
    task=reserve(portal,now)
    if not task:return False
    key,address,provider,attempt=task
    lid,owner,day,ch=key
    code=f'A-{lid:06d}'
    try:
        if ch=='email':
            delivery.mail(address,code,'상담 예정',provider,receipt=(
                f'[Answerly] 오늘 연락할 상담 · {code}',
                f'{day} 연락 예정인 신청이 있습니다.\n관리번호 {code}\n사전 신청 관리에서 일정을 확인해 주세요.'))
        else:
            delivery.kakao(address,code,'오늘 상담 예정',provider)
        state='발송 접수'
    except (delivery.Temporary,ConnectionRefusedError):
        state='재시도' if attempt<3 else '연결 실패'
    except delivery.smtplib.SMTPAuthenticationError:
        state='SMTP 인증 실패'
    except (delivery.Rejected,delivery.smtplib.SMTPResponseException,delivery.smtplib.SMTPRecipientsRefused):
        state='발송 거부'
    except Exception:
        state='결과 미확인'
    with portal.database(True) as db:
        db.execute("""UPDATE follow_jobs SET state=?,due=?,changed=? WHERE lead=? AND owner=? AND day=?
                   AND channel=? AND state='발송 중' AND changed=?""",(state,now+60*attempt,now,*key,now))
    return True


def install(portal):
    @portal.app.post('/api/follow-settings')
    def save(request:Request,data:dict):
        actor=portal.admin(request)
        clock=portal.field(data,'clock',5)
        template=portal.field(data,'template',100,True)
        if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):
            raise HTTPException(422,'발송 시간을 확인하세요.')
        if template and not re.fullmatch('[a-zA-Z0-9_-]+',template):
            raise HTTPException(422,'템플릿 ID를 확인하세요.')
        cfg=dict(actor=actor,template=template,email=data.get('email') is True,kakao=data.get('kakao') is True)
        with portal.database(True) as db:
            for ch in ('email','kakao'):
                if not cfg[ch]:continue
                state,address,_=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,'check')
                if not address:raise HTTPException(422,portal.lead_alerts.LABELS[ch]+' · '+state)
            db.execute('REPLACE INTO follow_settings VALUES(1,?,?,?,?,?)',(cfg['email'],cfg['kakao'],clock,template,actor))
        return {'ok':True}


def worker(portal,stop):
    while not stop.is_set():
        try:
            while not stop.is_set() and run_one(portal):
                pass
        except Exception:
            logging.warning('Follow-up reminder worker needs attention')
        stop.wait(30)
