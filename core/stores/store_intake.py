"""Guided web intake. Only a short-lived digest of the reviewed draft is persisted."""
import datetime as dt
import json
import re
import secrets

from fastapi import HTTPException, Request
from pydantic import ValidationError

from core.stores import store_templates, store_commands
from core.bookings import store_booking, store_schedule
from app.calls import studio_service
from core.stores.store_commands import require

HOURS = '한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 열한 열두'.split()
CLOCK = re.compile(r'(?<!\d)(오전|오후|저녁|아침)?\s*(\d{1,2}|' + '|'.join(reversed(HOURS)) +
                   r')\s*(?:시\s*(?:(\d{1,2})분|(반))?|:(\d\d))')


def intent(q):
    text = re.sub(r'\s+', '', q)
    if re.search('방법|어떻게|취소|변경|가르쳐|예약금|예약조회|예약확인|예약했|예약한|예약안|예약없이|응급|긴급', text):
        return False
    return bool('예약' in text or (re.search('오늘|내일|모레', text) and CLOCK.search(q)))


def hints(q, cfg, now):
    today = dt.datetime.fromtimestamp(now, store_schedule.SEOUL).date()
    day = next((today + dt.timedelta(days=i) for i, word in enumerate(('오늘','내일','모레')) if word in q), None)
    date = re.search(r'(?:(\d{4})[-년]\s*)?(\d{1,2})[-월]\s*(\d{1,2})(?:일|\b)', q)
    if date:
        try:
            day = dt.date(int(date[1] or today.year), int(date[2]), int(date[3]))
            if not date[1] and day < today:
                day = day.replace(year=today.year+1)
        except ValueError:
            day = None
    clock = CLOCK.search(q)
    time = ''
    prompt = '예약 날짜와 서비스, 담당자, 시간을 선택해 주세요.'
    if clock:
        period, hour, minute, half, colon = clock.groups()
        hour = int(hour) if hour.isdigit() else HOURS.index(hour)+1
        minute = int(minute or colon or (30 if half else 0))
        if not period and 1 <= hour <= 12 and colon is None:
            prompt = '오전인가요, 오후인가요? 아래에서 원하는 시간을 선택해 주세요.'
        elif hour <= 23 and minute < 60 and (not period or 1 <= hour <= 12):
            if period:
                hour = hour % 12 + (12 if period in ('오후','저녁') else 0)
            time = f'{hour:02}:{minute:02}'
    policy = cfg['policy']
    kind = policy.get('template','일반')
    values = store_templates.infer(q,kind)
    if '오전인가요' not in prompt:
        prompt = {'음식점':'방문 인원과 희망 시간을 선택해 주세요.','병원':'초진인지 재진인지, 진료과와 의료진을 선택해 주세요.',
                  '미용실':'서비스와 모발 길이, 디자이너를 선택해 주세요.','네일아트':'서비스와 기존 젤 제거 여부를 선택해 주세요.'}.get(kind,'예약 날짜와 서비스, 담당자를 선택해 주세요.')
    def options(key):
        return [{k: row[k] for k in ('id','name','serviceIds','price','durationMin','seats') if k in row}
                for row in policy.get(key, [])]
    services, staff = options('services'), options('staff')
    def guess(rows):
        hits = [r for r in rows if r['name'].replace(' ','') in q.replace(' ','')]
        return hits[0]['id'] if len(hits)==1 else rows[0]['id'] if len(rows)==1 else ''
    if cfg['mode']=='naver_manual':
        prompt += ' 네이버 일정은 매장에서 별도로 확인합니다. 희망 시간을 남겨 주세요.'
    return dict(answer=prompt, booking=dict(mode=cfg['mode'], services=services, staff=staff,
                template=kind,minParty=policy.get('minParty'),maxParty=policy.get('maxParty'),extraMin=policy.get('extraMin',0),
                **values,
                naverUrl=cfg['naverUrl'] if cfg['mode']=='naver_manual' else '',
                date=day.isoformat() if day else '', today=today.isoformat(), time=time,
                serviceId=guess(services), staffId=guess(staff)))


def begin(p, db, uid, cfg, q, revision, conversation, channel, now):
    db.execute('DELETE FROM store_intakes WHERE expires<=?', (now,))
    db.execute('INSERT INTO store_intakes(token,uid,channel,service_revision,config_revision,expires) VALUES(?,?,?,?,?,?)',
               (p.digest(conversation), uid, channel, revision, cfg['revision'], now+900))
    return dict(hints(q, cfg, now), conversation=conversation, question='예약 상담', audio='', receipt='')


def live(p, db, access, now):
    row = db.execute('SELECT s.*,b.profile FROM studio_services s JOIN businesses b ON s.uid=b.id WHERE access=?',
                     (access,)).fetchone()
    require(row and row['running'] and row['verified'] and
            studio_service.is_open(json.loads(row['config']), now) and
            row['verified']==studio_service.state(p, db, row['uid'], json.loads(row['profile']))[2],
            '상담 상태가 변경되었습니다. 운영시간을 확인해 주세요.')
    return row


def begin_public(p, row, version, data, q):
    if getattr(p, 'STORE_BOOKING_DISABLED', False):
        return
    with p.database(True) as db:
        uid, now = row['uid'], p.now()
        cfg = store_booking.config(db, uid)
        if cfg['mode']=='off':
            return
        if cfg.get('intakePaused'):
            return dict(answer='현재 신규 예약 접수를 잠시 중단했습니다. 기존 예약은 매장에 문의해 주세요.',
                        question='예약 상담', audio='', receipt='', conversation='')
        latest = live(p, db, row['access'], now)
        require(latest['revision']==row['revision'] and latest['verified']==version, '상담 설정이 변경되었습니다.')
        previous = data.get('conversation')
        if not isinstance(previous, str) or not 0 < len(previous) <= 64 or not db.execute(
                '''SELECT 1 FROM coach_sessions s JOIN studio_calls c ON c.id=s.call_id AND c.uid=s.uid
                   WHERE c.uid=? AND c.token=? AND s.version=?''', (uid, p.digest(previous), version)).fetchone():
            data = dict(data, conversation=None)
        conversation, first = p.studio_operations.track(p, db, uid, data, now, 'ai', with_status=True)
        p.studio_coach.track(p, db, uid, conversation, version, '', now)
        p.studio_billing.meter(db, uid, now, first, data.get('pcm'), '', False)
        p.studio_conversion.mark(db, uid, 'use', now)
        result = begin(p, db, uid, cfg, q, row['revision'], conversation, 'public', now)
    if data.get('voice') is True:
        profile = json.loads(row['profile'])
        with p.engine():
            result['audio'] = p.speech.audio(result['answer'], profile['voice'], profile['speed'])
    return result


def process(p, db, uid, data, channel, revision, now):
    cfg = store_booking.config(db, uid)
    require(not cfg.get('intakePaused'), '신규 예약 접수를 잠시 중단했습니다.')
    require(cfg['mode']!='off', '예약 설정에서 예약 방식을 먼저 선택하세요.')
    action = data.get('action')
    if channel=='local' and action=='start':
        q = p.field(data, 'question', 160)
        if not intent(q):
            return dict(answer='예약 날짜와 희망 시간을 알려 주세요. 예시 · 내일 오후 3시 예약하고 싶어요.')
        return begin(p, db, uid, cfg, q, revision, secrets.token_urlsafe(32), channel, now)
    token = p.digest(p.field(data, 'conversation', 64))
    session = db.execute('SELECT * FROM store_intakes WHERE token=? AND uid=? AND channel=?',
                         (token, uid, channel)).fetchone()
    require(session and session['expires']>now and session['service_revision']==revision
            and session['config_revision']==cfg['revision'], '예약 상담이 만료되거나 변경됐습니다. 다시 시작해 주세요.')
    if channel=='public':
        require(db.execute('SELECT 1 FROM studio_calls WHERE uid=? AND token=? AND outcome=?',
                           (uid, token, 'ai')).fetchone(), '새 상담에서 다시 시도해 주세요.')
    manual = cfg['mode']=='naver_manual'
    dining = cfg['policy'].get('template')=='음식점'
    if action=='slots':
        day = store_booking.parse_day(p.field(data,'date',10))
        require(not manual, '네이버에서 시간을 확인해 주세요.')
        slots = store_schedule.available(db, uid, day, p.field(data,'serviceId',64),
            None if dining else p.field(data,'staffId',64), now,party=data.get('partySize'),option=data.get('option'))
        return dict(slots=list(dict.fromkeys(s['startAt'] for s in slots)))
    try:
        cmd = store_commands.Create(commandKey='web.'+token, **{k:data.get(k) for k in
                                    ('startAt','staffId','serviceId','customerName','phone','partySize','option')})
    except ValidationError:
        raise HTTPException(422, '예약 항목과 시간을 확인해 주세요.') from None
    name = (cmd.customerName or '').strip()
    from app.customers.store_contacts import guest_email
    email = guest_email(cmd.phone) if channel=='talk' else ''
    phone = email or re.sub('[ -]', '', cmd.phone or '')
    require(name and name.isprintable() and (email or re.fullmatch(r'\+?[0-9]{8,15}',phone)),
            '이름과 연락처를 확인해 주세요.',422)
    cmd.customerName, cmd.phone = name, phone
    fields = cmd.model_dump()
    digest = p.digest(json.dumps(fields, sort_keys=True))
    if action=='prepare':
        if not manual and not dining:
            require(any(person['id']==cmd.staffId and cmd.serviceId in person['serviceIds']
                        for person in cfg['policy']['staff']), '선택한 항목을 담당할 수 있는 사람을 선택하세요.', 422)
        require(not session['used'], '이미 접수된 상담입니다.')
        require(manual or dining or cmd.staffId, '예약 대상을 선택하세요.',422)
        _, _, snapshot = store_commands.schedule(db, uid, cfg, cmd.serviceId, cmd.staffId, cmd.startAt, now,party=cmd.partySize,option=cmd.option)
        saved = json.loads(snapshot)
        when = dt.datetime.fromtimestamp(cmd.startAt, store_schedule.SEOUL).strftime('%Y-%m-%d %H:%M')
        secret = secrets.token_urlsafe(32)
        db.execute('UPDATE store_intakes SET request_hash=?,fields_hash=?,expires=? WHERE token=?',
                   (p.digest(secret), digest, min(session['expires'],now+300), token))
        return dict(requestKey=secret, summary=' · '.join([when, saved.get('name','희망 시간'),
                    saved.get('staffName') or ('테이블 자동 배정' if dining else '미지정'), name[:1]+'*', email[:1]+'***@***' if email else '끝자리 '+phone[-4:],
                    store_templates.summary(saved)]).rstrip(' ·'))
    require(action=='confirm' and data.get('confirmed') is True and session['fields_hash']==digest and
            session['request_hash']==p.digest(p.field(data,'requestKey',64)), '예약 내용을 다시 확인해 주세요.')
    result = store_commands.apply(db, uid, 'web', dict(fields, action='create'), now)
    db.execute('UPDATE store_intakes SET used=1 WHERE token=?', (token,))
    answer = ('예약이 확정되었습니다.' if result['status']=='confirmed' else
              '희망 시간을 접수했습니다. 매장에서 네이버 일정을 확인합니다.' if manual else
              '예약 요청을 접수했습니다. 사장님 승인 후 예약이 확정됩니다.')
    return dict(answer=answer, status=result['status'])


def install(p):
    @p.app.post('/api/service/booking')
    def submit(data:dict):
        require(not getattr(p,'STORE_BOOKING_DISABLED',False), '예약을 사용할 수 없습니다.',403)
        with p.database(True) as db:
            now = p.now()
            row = live(p, db, p.field(data,'access',64), now)
            return process(p, db, row['uid'], data, 'public', row['revision'], now)

    @p.app.post('/api/store-booking/intake')
    def local(request:Request, data:dict):
        require(getattr(p,'LOCAL_BOOKING_TEST',False) and request.headers.get('x-booking-session')==p.booking_session(request),
                '개발용 예약 상담 전용입니다.',403)
        with p.database(True) as db:
            uid, _ = p.current(db, request)
            return process(p, db, uid, data, 'local', None, p.now())
