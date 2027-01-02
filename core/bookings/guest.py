"""Guest bookings on the development TALK directory."""
import base64
import hmac
import json
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken

from app.customers import store_contacts
from core.bookings import store_booking, store_schedule
from core.stores import store_intake, store_commands
from core.stores.store_commands import require
from phone.inbound import demo_shops, talk_calls


def fixture(code, shop):
    if shop.get('demo') is True:
        return next((s for s in demo_shops.STORES if s[:2] == (code, shop['name'])), None)


def mark_available(db, items, shops):
    enabled = {r[0] for r in db.execute("""SELECT c.project_id FROM store_booking_channels c
        JOIN store_booking_config b ON b.uid=c.uid WHERE c.enabled=1 AND c.verified_at>0 AND b.mode!='off'""")}
    for item in items:
        shop = shops[item['code']]
        item['booking'] = bool(fixture(item['code'], shop) or
                               (not shop.get('demo') and str(shop['project']) in enabled))


def demo_owner(db, store, now):
    # An isolated, non-sign-in shop per development fixture. Never bind by display name.
    code, name, sector, _, start, end, *_ = store
    login = 'talk-demo:' + code
    row = db.execute('SELECT id FROM businesses WHERE login=?', (login,)).fetchone()
    if row:
        return row[0]
    profile = dict(shop=name, sector=sector, rules=[], voice='F1', speed=1.0)
    uid = db.execute('INSERT INTO businesses(login,salt,pw,profile) VALUES(?,?,?,?)',
                     (login, secrets.token_bytes(16), secrets.token_bytes(32), json.dumps(profile))).lastrowid
    hours = {str(i): [[start, min(end, '23:59')]] for i in range(7)}
    service = {'미용실':'커트', '음식점':'식사', '병원':'진료', '카페':'좌석', '주차장':'주차'}.get(sector, '방문')
    template = sector if sector in ('미용실', '음식점', '병원') else '일반'
    policy = dict(template=template, hours=hours,
                  services=[dict(id='visit', name=service, durationMin=30, price=0)],
                  staff=[dict(id='main', name='테이블' if sector=='음식점' else '기본',
                              seats=6, hours=hours, serviceIds=['visit'])])
    command = store_schedule.ConfigCommand(commandKey='demo.init', expectedVersion=0,
                                           mode='auto', slotMin=30, policy=policy)
    store_booking.save_config(db, uid, command, now)
    return uid


def ticket_cipher():
    key = hmac.digest(os.environ['CALLHARU_BOOKING_KEY'].encode(), b'talk-guest-edit-v1', 'sha256')
    return Fernet(base64.urlsafe_b64encode(key))


def reservations(db, phone, now, *, booking_id=None, issued=None):
    # Existing contacts are encrypted with randomized ciphertext. Match only after OTP.
    cipher = store_contacts._cipher()
    rows = db.execute("""SELECT c.phone_cipher,b.id,b.uid,b.version,b.mode,b.start_at,b.status,b.snapshot,
        s.profile,s.login,ch.id AS last_change,ch.status AS decision,ch.kind,ch.proposed_json
        FROM store_contacts c JOIN store_bookings b ON c.uid=b.uid AND c.id=b.contact_id
        JOIN businesses s ON s.id=b.uid
        LEFT JOIN store_booking_changes ch ON ch.id=(SELECT MAX(x.id) FROM store_booking_changes x
            WHERE x.uid=b.uid AND x.booking_id=b.id)
        WHERE c.purge_at>? AND c.phone_cipher IS NOT NULL AND (? IS NULL OR b.id=?)
        ORDER BY b.start_at,b.id""", (now,booking_id,booking_id))
    result = []
    for row in rows:
        try:
            number = cipher.decrypt(row['phone_cipher']).decode()
        except (InvalidToken, UnicodeError):
            continue
        if (store_contacts.guest_email(number) or talk_calls.mobile(number)) != phone:
            continue
        saved = json.loads(row['snapshot'] or '{}')
        item = dict(shop=json.loads(row['profile'])['shop'], startAt=row['start_at'],
                           status=row['status'], service=saved.get('name') or '방문',
                           demo=(row['login'] or '').startswith('talk-demo:'))
        if row['decision']=='pending':
            item.update(pending=row['kind'], proposed=json.loads(row['proposed_json']).get('startAt'))
        elif row['status'] in ('confirmed','requested') and (row['start_at'] or 0)>now:
            payload = [phone,row['uid'],row['id'],row['version'],row['last_change']]
            ticket = ticket_cipher().encrypt_at_time(json.dumps(payload).encode(), issued or now)
            item.update(ticket=ticket.decode(), approval=row['mode']!='auto', manual=row['mode']=='naver_manual')
        result.append(item)
    return result


def edit(p, db, data, op, now):
    token = p.field(data, 'ticket', 1024).encode()
    cipher = ticket_cipher()
    try:
        phone, uid, ident, version, last = json.loads(cipher.decrypt_at_time(token, 300, now))
    except InvalidToken:
        require(False, '인증이 만료되었습니다. 내 예약에서 다시 인증해 주세요.', 403)
    issued = cipher.extract_timestamp(token)
    row = store_booking.booking(db, uid, ident)
    latest = db.execute('SELECT MAX(id) FROM store_booking_changes WHERE uid=? AND booking_id=?',
                        (uid,ident)).fetchone()[0]
    current = reservations(db, phone, now, booking_id=ident, issued=issued)
    cfg = store_booking.config(db, uid)
    require(current and current[0].get('ticket') and row['version']==version and latest==last
            and row['mode']==cfg['mode'], '예약 상태가 변경되었습니다. 내 예약을 다시 확인해 주세요.')
    cmd = dict(bookingId=ident, expectedVersion=version, commandKey='guest.'+secrets.token_hex(20))
    if op!='cancel':
        snapshot = json.loads(row['snapshot'] or '{}')
        earliest = now + cfg['policy'].get('leadMin',0)*60
        if op=='times':
            day = store_booking.parse_day(p.field(data,'date',10))
            slots = store_schedule.available(db,uid,day,row['service_id'],row['staff_id'],now,
                                             snapshot=snapshot or None,exclude=ident)
            expires = db.execute('SELECT purge_at FROM store_contacts WHERE uid=? AND id=?',
                                 (uid,row['contact_id'])).fetchone()[0]
            return dict(slots=sorted({s['startAt'] for s in slots if s['startAt']!=row['start_at']
                                      and earliest<=s['startAt']<expires}))
        start = data.get('startAt')
        require(type(start) is int and earliest<=start<32503647599 and start!=row['start_at']
                and not store_commands.contact_expires(db,uid,row['contact_id'],start),
                '연락처 보관 기간 내에 다른 방문 시간을 선택해 주세요.',422)
        store_commands.schedule(db,uid,cfg,row['service_id'],row['staff_id'],start,now,
                                snapshot=snapshot,exclude=ident)
        cmd.update(startAt=start)
    cmd['action'] = op if cfg['mode']=='auto' else 'request_'+op
    store_commands.apply(db,uid,'guest',cmd,now)
    return dict(booking=reservations(db, phone, now, booking_id=ident, issued=issued)[0])


def handle(p, data, send_code, check_code):
    require(demo_shops.development() and not getattr(p, 'STORE_BOOKING_DISABLED', False),
            '예약을 사용할 수 없습니다.', 403)
    op = p.field(data, 'op', 10, choices=['code','mine','start','slots','prepare','confirm','times','move','cancel'])
    if op in ('times','move','cancel'):
        with talk_calls.transaction(p) as db:
            return edit(p,db,data,op,p.now())
    phone = store_contacts.guest_email(data.get('phone')) or talk_calls.mobile(data.get('phone'))
    if op not in ('start','slots'):
        require(phone, '이메일 또는 한국 휴대폰 번호를 확인해 주세요.', 422)
    if op == 'code':
        return send_code(phone, booking=True, language=data.get('language','ko'))
    if op == 'mine':
        key = 'booking:' + (p.digest(phone) if '@' in phone else phone)
        with talk_calls.transaction(p) as db:
            error = check_code(db, key, p.field(data, 'otp', 6))
            if not error:
                db.execute('DELETE FROM member_codes WHERE phone=?', (key,))
        if error:
            raise error
        with p.database() as db:
            return dict(bookings=reservations(db, phone, p.now()))

    code = p.field(data, 'code', 4)
    shop = talk_calls.directory().get(code)
    require(shop, '매장을 다시 선택해 주세요.', 404)
    store = fixture(code, shop)
    with talk_calls.transaction(p) as db:
        now = p.now()
        if store:
            uid = demo_owner(db, store, now)
        else:
            row = db.execute("""SELECT uid FROM store_booking_channels WHERE project_id=?
                AND enabled=1 AND verified_at>0""", (str(shop['project']),)).fetchone()
            require(row and not shop.get('demo'), '예약을 받지 않는 매장입니다.')
            uid = row[0]
        if op == 'start':
            cfg = store_booking.config(db, uid)
            require(cfg['mode']!='off' and not cfg.get('intakePaused'), '현재 예약 접수가 중단되었습니다.')
            return store_intake.begin(p, db, uid, cfg, '내일 예약', shop['project'],
                                      secrets.token_urlsafe(32), 'talk', now)
        return store_intake.process(p, db, uid, dict(data, action=op, phone=phone),
                                    'talk', shop['project'], now)
