"""Exercise the real booking handlers on a disposable, settings-only copy."""
import json
from shared.db import sqlstore
from contextlib import closing, nullcontext
from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi import HTTPException
from cryptography.fernet import InvalidToken

from core.bookings import store_booking as booking, store_schedule
from core.stores import store_commands as commands, store_intake, store_operations, store_templates
from app.customers import store_feedback
from app.messages import store_notifications as sms
from app.reports import store_report


def sample(db, cfg, now, hours):
    policy = cfg['policy']
    kind = policy.get('template','일반')
    options = store_templates.TEMPLATES[kind][3]
    fields = dict(partySize=policy['minParty'] if kind=='음식점' else None,
                  option=options[0] if options else None)
    services = policy.get('services', [])
    earliest = now + max(policy.get('leadMin',0)*60, hours*3600+60)
    if cfg['mode']=='naver_manual':
        person = next((s['id'] for s in policy.get('staff',[]) if s.get('seats',1)>=(fields['partySize'] or 1)),None)
        return dict(fields, startAt=(earliest//60+1)*60, staffId=person,
                    serviceId=services[0]['id'] if services else None)
    # Probe a representative bookable service, not actual customer availability.
    first = datetime.fromtimestamp(earliest, store_schedule.SEOUL).date()
    for service in services:
        if not any(service['id'] in person['serviceIds'] for person in policy['staff']):
            continue
        for offset in range(14):
            slots = store_schedule.available(db,1,first+timedelta(days=offset),service['id'],None,now,
                                             party=fields['partySize'],option=fields['option'])
            slot = next((s for s in slots if s['startAt']>=earliest),None)
            if slot:
                return dict(fields,startAt=slot['startAt'],staffId=slot['staffId'],serviceId=service['id'])
        break


def phone_test(portal, db, fields, now):
    from phone.store_booking_bridge import BookingCall
    # Even the adapter's database context can only return the temporary connection.
    local = SimpleNamespace(LOCAL_BOOKING_TEST=True, database=lambda write: nullcontext(db),
                            now=lambda:now, digest=portal.digest)
    call = BookingCall(local,1,'sample',test_owner=1)
    call.fields.update({k:v for k,v in fields.items() if v is not None})
    when = datetime.fromtimestamp(fields['startAt'],store_schedule.SEOUL)
    question = when.strftime('%Y-%m-%d %H:%M 예약')
    if call.turn(1,question)['step']!='phone':
        return False, False
    if call.turn(2,keys='01000000000#')['step']!='review':
        return False, False
    ok = call.turn(3,keys='1')['step']=='done'
    other = BookingCall(local,1,'handoff',test_owner=1)
    other.turn(1,'내일 예약하고 싶어요')
    return ok, other.turn(2,keys='0')['step']=='handoff'


def web_test(portal, db, fields, now, mode):
    def step(action, **kw):
        return store_intake.process(portal,db,1,dict(action=action,**kw),'local',None,now)
    session = step('start',question='예약하고 싶어요')
    form = dict(fields,conversation=session['conversation'],customerName='모의예약',phone='01000000000')
    draft = step('prepare',**form)
    result = step('confirm',**form,confirmed=True,requestKey=draft['requestKey'])
    if result['status']=='requested':
        if not booking.pending(db,1):
            raise HTTPException(409,'대기함을 확인하세요.')
        commands.apply(db,1,'owner',dict(action='confirm_external' if mode=='naver_manual' else 'confirm',
            bookingId=1,expectedVersion=1,commandKey='confirm',externalChecked=mode=='naver_manual'),now)
    row = booking.booking(db,1,1)
    if row['status']!='confirmed':
        raise HTTPException(409,'확정 상태를 확인하세요.')
    commands.apply(db,1,'owner',dict(action='complete',bookingId=1,expectedVersion=row['version'],
                                     feedbackConsent=True,commandKey='complete'),fields['startAt'])


def inspect(portal, request):
    with portal.database() as source:
        uid = booking.owner(source,request)
        cfg = booking.config(source,uid)
        prefs,_ = sms.preferences(source,uid)
        ops = store_operations.status(source,uid,cfg)
        overdue = sum(r['longWait'] for r in booking.pending(source,uid))
        store_report.report(source,uid,7,portal.now())
    checks = []
    def add(key, state, text):
        checks.append(dict(key=key,state=state,text=text))

    mode = cfg['mode']
    manual = mode=='naver_manual'
    paused = cfg.get('intakePaused') or getattr(portal,'STORE_BOOKING_DISABLED',False)
    enabled = not paused and mode!='off'
    kind = cfg['policy'].get('template','일반')
    label = {'auto':'자동 확정','owner':'사장님 승인','naver_manual':'네이버 수동 확인','off':'예약 꺼짐'}[mode]
    add('setup','ok' if enabled else 'fix','신규 접수 중지' if paused else
        '예약 설정 필요' if not cfg['revision'] else kind+' · '+label)
    now = portal.now()
    fields = None
    web = phone = handoff = False
    jobs = set()
    with closing(sqlstore.preview(portal.DB)) as db:
        db.executescript(booking.SCHEMA)
        db.execute("CREATE TABLE businesses(id INTEGER PRIMARY KEY,profile TEXT)")
        db.execute('BEGIN')
        db.execute("INSERT INTO businesses VALUES(1,'{}')")
        db.execute('INSERT INTO store_booking_config(uid,mode,revision,slot_min,policy_json) VALUES(1,?,?,?,?)',
                   (mode,cfg['revision'],cfg['slotMin'],json.dumps(cfg['policy'])))
        db.execute('INSERT INTO store_message_settings(uid,revision,prefs) VALUES(1,?,?)',
                   (prefs['revision'],json.dumps(prefs)))
        if enabled:
            fields = sample(db,cfg,now,prefs['hours'] if sms.allowed(prefs,'reminder',mode) else 0)
        if fields:
            db.execute('SAVEPOINT test_call')
            try:
                phone,handoff = phone_test(portal,db,fields,now)
            except (HTTPException,InvalidToken,ImportError):
                pass
            finally:
                db.execute('ROLLBACK TO test_call')
                db.execute('RELEASE test_call')
            try:
                web_test(portal,db,fields,now,mode)
                web = True
                for job in db.execute("""SELECT j.*,m.expires FROM store_booking_outbox j
                        JOIN store_message_content m ON m.job_id=j.id WHERE m.body<>''"""):
                    if job['kind']=='feedback':
                        if not sms.recipient(db,job,job['due_at']):
                            continue
                        store_feedback.issue(db,job,job['due_at'])
                    jobs.add(job['kind'])
            except (HTTPException,InvalidToken):
                pass
    add('slot','manual' if manual and enabled else 'ok' if fields else 'fix' if enabled else 'skip',
        '네이버 원장 확인 필요' if manual and enabled else '대표 항목 시간 계산 통과' if fields else
        '영업시간·담당자·휴무일 확인' if enabled else '접수 설정 후 점검')
    for key,ok,text in [('web',web,'모의 요청 접수'),('owner',web,'확정·방문 완료 처리'),
                        ('phone',phone,'키패드 입력·접수 확인'),('handoff',handoff,'0번 인계 분기 확인')]:
        add(key,'ok' if ok else 'fix' if fields else 'skip',
            text if ok else '접수 조건 재확인' if fields else '예약 설정 후 점검')
    for key,job in [('message','confirmed'),('reminder','reminder'),('survey','feedback')]:
        if not sms.allowed(prefs,job,mode):
            add(key,'off','네이버 예약 제외' if manual and (job=='feedback' or not prefs['naver']) else
                '발송 중지' if prefs.get('paused') else '사용 안 함')
        elif not web:
            add(key,'skip','모의 예약 필요')
        else:
            add(key,'ok' if job in jobs else 'fix',
                '설문 링크 생성' if job=='feedback' and job in jobs else '모의 문자 생성' if job in jobs else '발송 조건 확인')
    add('operations','fix' if ops['unknown'] or ops['messagesPaused'] or paused else 'ok',
        f"결과 미확인 {ops['unknown']}건" if ops['unknown'] else '일시 중지 상태' if paused or ops['messagesPaused'] else '운영 상태 조회 정상')
    add('report','fix' if overdue else 'ok',f'30분 이상 대기 {overdue}건' if overdue else '7일 집계 정상 · 장기 대기 없음')
    return dict(checks=checks,manual=manual,overdue=overdue)
