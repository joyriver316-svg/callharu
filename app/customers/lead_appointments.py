"""Appointment links, change requests and durable notifications. All times are KST."""
from datetime import datetime
import hashlib
import json
import logging
import re
import secrets
from fastapi import HTTPException,Request
from shared.config import hosts
from app.customers import lead_follow
from app.customers import lead_booking
from admin.policies import policy_delivery as delivery

SCHEMA=lead_booking.SCHEMA+"""
CREATE TABLE IF NOT EXISTS appointment_config(id INTEGER PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS appointment_links(digest TEXT PRIMARY KEY,lead INTEGER);
CREATE TABLE IF NOT EXISTS appointment_both(lead INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS appointment_requests(
 id INTEGER PRIMARY KEY AUTOINCREMENT,lead INTEGER,day TEXT,clock TEXT,status TEXT,created INTEGER,actor TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_request ON appointment_requests(lead) WHERE status='검토 중';
CREATE TABLE IF NOT EXISTS appointment_jobs(
 id INTEGER PRIMARY KEY AUTOINCREMENT,lead INTEGER,kind TEXT,recipient TEXT,channel TEXT,
 due INTEGER,state TEXT,changed INTEGER,attempts INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS appointment_ready ON appointment_jobs(state,due);
CREATE TRIGGER IF NOT EXISTS appointment_cleanup AFTER DELETE ON leads BEGIN
 DELETE FROM appointment_links WHERE lead=OLD.id;
 DELETE FROM appointment_both WHERE lead=OLD.id;
 DELETE FROM appointment_requests WHERE lead=OLD.id;
 DELETE FROM appointment_jobs WHERE lead=OLD.id;
END;
"""
DEFAULT=dict(actor='',email=False,kakao=False,template='',minutes=60)
PENDING=('대기','재시도')
KST=lead_follow.KST


def settings(db):
    r=db.execute('SELECT body FROM appointment_config').fetchone()
    return json.loads(r[0]) if r else dict(DEFAULT)


def issue(db,lid):
    token=secrets.token_urlsafe(32)
    db.execute('INSERT INTO appointment_links VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),lid))
    return token


def current(db,lid):
    return db.execute("""SELECT l.*,coalesce(s.clock,'') clock,coalesce(c.minutes,30) duration FROM leads l LEFT JOIN consultation_lengths c ON c.lead=l.id
       LEFT JOIN lead_slots s ON s.lead=l.id WHERE l.id=?""",(lid,)).fetchone()


def when(day,clock):
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2} \d\d:\d\d',day+' '+clock):raise ValueError
        return int(datetime.fromisoformat(day+'T'+clock).replace(tzinfo=KST).timestamp())
    except ValueError:raise HTTPException(422,'날짜와 시간을 확인하세요.') from None


def open_day(row):
    return row['follow'] if row['stage'] not in lead_follow.CLOSED else ''


def contact(db,row):
    if row['consent']!='beta-90d-v3-updates':return {}
    r=db.execute("SELECT channel,address FROM receipts WHERE lead=? AND stage=''",(row['id'],)).fetchone()
    if not r:return {}
    result={r[0]:r[1]}
    if db.execute('SELECT 1 FROM appointment_both WHERE lead=?',(row['id'],)).fetchone():result['kakao']=row['phone']
    return result


def queue(db,row,kind,now,due=None,only=None):
    cfg=settings(db)
    for role in ('신청자','담당자'):
        if only and role!=only:continue
        channels=contact(db,row) if role=='신청자' else (('email','kakao') if row['owner'] else ())
        for ch in channels:
            if cfg[ch]:
                db.execute("""INSERT INTO appointment_jobs(lead,kind,recipient,channel,due,state,changed)
                              VALUES(?,?,?,?,?,'대기',?)""",(row['id'],kind,role,ch,due or now,now))


def remind(db,row,now):
    minutes=settings(db)['minutes']
    if not minutes or not open_day(row) or not row['clock']:return
    due=when(row['follow'],row['clock'])-minutes*60
    if due>now:queue(db,row,'상담 예정',now,due)


def sync(db,old,now,approved=None):
    lid=old['id']
    row=current(db,lid)
    prev,day=open_day(old),open_day(row)
    if not (prev or day):return
    if (prev,old['clock'],old['owner'])==(day,row['clock'],row['owner']):return
    db.execute("UPDATE appointment_jobs SET state='취소',changed=? WHERE lead=? AND state IN ('대기','재시도')",(now,lid))
    db.execute("UPDATE appointment_requests SET status='일정 변경됨' WHERE lead=? AND status='검토 중'",(lid,))
    if day or row['stage'] not in lead_follow.CLOSED:
        kind='변경 승인' if approved else '일정 취소' if not day else '일정 변경' if prev else '일정 등록'
        queue(db,row,kind,now)
        remind(db,row,now)


def public(portal,app):
    @app.post('/api/appointment')
    def appointment(data:dict):
        token=portal.field(data,'token',64)
        now=portal.now()
        with portal.database(True) as db:
            key=hashlib.sha256(token.encode()).hexdigest()
            ref=db.execute('SELECT lead FROM appointment_links WHERE digest=?',(key,)).fetchone()
            if not ref:raise HTTPException(404,'링크가 만료되었거나 올바르지 않습니다.')
            lid=ref[0]
            row=current(db,lid)
            now=portal.now()
            durations={}
            row,slots=lead_booking.handle(portal,db,row,data,now,app is portal.app,durations)
            day=open_day(row)
            if data.get('request') is True:
                if not day or data.get('version')!=row['version']:raise HTTPException(409,'일정이 바뀌었습니다. 다시 확인하세요.')
                date=portal.field(data,'day',10)
                clock=portal.field(data,'clock',5)
                at=when(date,clock)
                if at<=now or at>=row['created']+90*86400 or (day, row['clock'])==(date,clock):
                    raise HTTPException(422,'신청일부터 90일 이내의 다른 미래 일정을 선택하세요.')
                if db.execute("SELECT 1 FROM appointment_requests WHERE lead=? AND status='검토 중'",(lid,)).fetchone():
                    raise HTTPException(409,'이미 검토 중인 요청이 있습니다.')
                db.execute("INSERT INTO appointment_requests(lead,day,clock,status,created) VALUES(?,?,?,'검토 중',?)",
                           (lid,date,clock,now))
                queue(db,row,'변경 요청',now,only='담당자')
            req=db.execute("SELECT day,clock,status FROM appointment_requests WHERE lead=? ORDER BY id DESC LIMIT 1",(lid,)).fetchone()
            return dict(day=day,clock=row['clock'] if day else '',version=row['version'],closed=row['stage'] in lead_follow.CLOSED,
                        slots=slots,durations=durations,duration=row["duration"],cancelable=bool(day and when(day,row["clock"] or "23:59")>now),
                        latest=dict(req) if req and not data.get("action") else None)


def review(db,lid,rid,actor,status,now):
    req=db.execute("SELECT * FROM appointment_requests WHERE id=? AND lead=? AND status='검토 중'",(rid,lid)).fetchone()
    if not req:raise HTTPException(409,'이미 처리되었거나 일정이 변경된 요청입니다.')
    if status=='승인' and when(req['day'],req['clock'])<=now:raise HTTPException(409,'희망 시간이 지났습니다.')
    db.execute('UPDATE appointment_requests SET status=?,actor=? WHERE id=?',(status,actor,rid))
    db.execute("UPDATE appointment_jobs SET state='취소',changed=? WHERE lead=? AND kind='변경 요청' AND state IN ('대기','재시도')",(now,lid))
    return req


def overview(db):
    pending=[dict(r) for r in db.execute("""SELECT r.*,l.shop,l.follow,l.owner,l.version,s.clock original
        FROM appointment_requests r JOIN leads l ON r.lead=l.id LEFT JOIN lead_slots s ON s.lead=l.id
        WHERE r.status='검토 중' ORDER BY r.created""")]
    jobs=[dict(r) for r in db.execute('SELECT * FROM appointment_jobs ORDER BY id DESC LIMIT 100')]
    return dict(settings=settings(db),pending=pending,jobs=jobs)


def install(portal):
    public(portal,portal.app)

    @portal.app.post('/api/appointment-settings')
    def save(data:dict,request:Request):
        actor=portal.admin(request)
        minutes=data.get('minutes')
        if type(minutes)!=int or minutes not in (0,10,30,60,120,1440):raise HTTPException(422,'알림 시각을 선택하세요.')
        template=portal.field(data,'template',100,True)
        if template and not re.fullmatch('[A-Za-z0-9_-]+',template):raise HTTPException(422,'템플릿 ID를 확인하세요.')
        cfg=dict(actor=actor,template=template,minutes=minutes,email=data.get('email') is True,kakao=data.get('kakao') is True)
        now=portal.now()
        with portal.database(True) as db:
            for ch in ('email','kakao'):
                if cfg[ch]:
                    reason,address,_=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,'check')
                    if not address:raise HTTPException(422,portal.lead_alerts.LABELS[ch]+' · '+reason)
            db.execute('REPLACE INTO appointment_config VALUES(1,?)',(json.dumps(cfg),))
            db.execute("UPDATE appointment_jobs SET state='취소',changed=? WHERE kind='상담 예정' AND state IN ('대기','재시도')",(now,))
            for lid, in db.execute("SELECT lead FROM lead_slots WHERE clock!=''").fetchall():
                remind(db,current(db,lid),now)
        return {'ok':True}

    @portal.app.post('/api/appointment-review/{lid}')
    def decide(lid:int,data:dict,request:Request):
        actor=portal.admin(request)
        rid=data.get('id')
        if type(rid)!=int or type(data.get('approve'))!=bool:raise HTTPException(422,'요청을 확인하세요.')
        if data['approve']:
            return portal.save_lead(lid,data,actor,calendar=True,approval=rid)
        with portal.database(True) as db:
            review(db,lid,rid,actor,'반려',portal.now())
            queue(db,current(db,lid),'변경 반려',portal.now(),only='신청자')
        return {'ok':True}


def run_one(portal,now):
    sql="SELECT * FROM appointment_jobs WHERE state IN ('대기','재시도','발송 중') AND due<=? ORDER BY due,id LIMIT 1"
    with portal.database() as db:
        if not db.execute(sql,(now,)).fetchone():return False
    with portal.database(True) as db:
        job=db.execute(sql,(now,)).fetchone()
        if not job:return False
        jid,lid,ch,kind=job['id'],job['lead'],job['channel'],job['kind']
        row=current(db,lid)
        cfg=settings(db)
        applicant=job['recipient']=='신청자'
        schedule=(open_day(row)+' '+(row['clock'] or '시간 미정')) if open_day(row) else '일정 없음'
        if kind=='변경 요청':
            req=db.execute("SELECT day,clock FROM appointment_requests WHERE lead=? AND status='검토 중'",(lid,)).fetchone()
            if req:schedule=req['day']+' '+req['clock']+' 희망'
        def finish(state):
            db.execute('UPDATE appointment_jobs SET state=?,changed=? WHERE id=?',(state,now,jid))
            return True
        if job['state']=='발송 중':return finish('결과 미확인')
        if not cfg[ch]:return finish('취소')
        if kind=='상담 예정' and (not open_day(row) or not row['clock'] or when(row['follow'],row['clock'])<=now):
            return finish('시각 경과')
        if applicant:
            address=contact(db,row).get(ch)
        else:
            address=lead_follow.accounts(portal).get(row['owner'],{}).get(ch)
        reason,address,provider=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,address)
        if not address:return finish(reason)
        link='담당자 화면에서 확인'
        if applicant:
            site=portal.lead_alerts.public_info(db)
            if not site['live'] or not site['domain']:return finish('공개 도메인 미연결')
            link='https://'+hosts.address(hosts.HOME,site['domain'])+'/#appointment='+issue(db,lid)
        db.execute("UPDATE appointment_jobs SET state='발송 중',attempts=attempts+1,due=?,changed=? WHERE id=?",
                   (now+180,now,jid))
    code=f'A-{lid:06d}'
    try:
        if ch=='email':
            delivery.mail(address,code,kind,provider,receipt=(
                f'[Callharu] {kind} · {code}',f'{kind}\n상담 일정 (한국 시간)  {schedule}\n관리번호 {code}\n\n{link}'))
        else:
            delivery.kakao(address,code,kind,provider,schedule=(schedule,link))
        state='발송 접수'
    except (delivery.Temporary,ConnectionRefusedError):
        state='재시도' if job['attempts']<2 else '연결 실패'
    except delivery.smtplib.SMTPAuthenticationError:state='SMTP 인증 실패'
    except (delivery.Rejected,delivery.smtplib.SMTPResponseException,delivery.smtplib.SMTPRecipientsRefused):
        state='발송 거부'
    except Exception:state='결과 미확인'
    with portal.database(True) as db:
        db.execute("UPDATE appointment_jobs SET state=?,changed=?,due=? WHERE id=? AND state='발송 중'",
                   (state,now,now+60*(job['attempts']+1),jid))
    return True


def worker(portal,stop):
    next_publish=0
    while not stop.wait(3):
        try:
            if portal.now()>=next_publish:
                with portal.database() as db:
                    if lead_booking.routing.config(db)["active"]:
                        lead_booking.publish(portal,db)
                next_publish=portal.now()+30
            while not stop.is_set() and run_one(portal,portal.now()):pass
        except Exception:
            logging.warning('Appointment notification worker needs attention')
            stop.wait(15)
