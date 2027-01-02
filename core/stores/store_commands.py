"""Booking mutations run under the caller's database(True) transaction."""
import datetime as dt
import hashlib
import json
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import Field, ValidationError

from core.bookings import store_booking, store_schedule
from app.customers import store_contacts
from core.bookings.store_schedule import Identifier, Strict

Epoch = Annotated[int, Field(gt=0, le=32503647599)]
Positive = Annotated[int, Field(ge=1, le=2**63 - 1)]
Key = Annotated[str, Field(pattern=r'^[a-zA-Z0-9_.:-]{1,128}$')]


class Create(Strict):
    partySize: int | None = Field(default=None,ge=1,le=200)
    option: str | None = Field(default=None,max_length=30)
    commandKey: Key
    startAt: Epoch
    serviceId: Identifier | None = None
    staffId: Identifier | None = None
    customerName: str | None = Field(default=None, max_length=80)
    phone: str | None = Field(default=None, max_length=254)


class Action(Strict):
    commandKey: Key
    expectedVersion: Positive
    externalChecked: bool = False
    feedbackConsent: bool = False
    action: Literal['confirm_external', 'confirm', 'move', 'cancel', 'decline', 'complete', 'no_show',
                    'request_move', 'request_cancel', 'approve_change', 'reject_change']
    startAt: Epoch | None = None
    staffId: Identifier | None = None
    changeId: Positive | None = None


class Target(Action):
    bookingId: Positive


def require(condition, message, code=409):
    if not condition:
        raise HTTPException(code, message)


def schedule(db, uid, cfg, service_id, staff_id, start, now, *, snapshot=None, exclude=None, party=None, option=None):
    policy = cfg['policy']
    service = next((s for s in policy.get('services', []) if s['id'] == service_id), None)
    staff = next((s for s in policy.get('staff', []) if s['id'] == staff_id), None)
    require(start >= now, '지난 시간은 선택할 수 없습니다.')
    require(not staff_id or staff, '담당자를 확인하세요.', 422)
    from core.stores.store_templates import details
    saved = dict(snapshot or service or {}, staffName=staff['name'] if staff else None)
    if not snapshot and (policy.get('template','일반')!='일반' or party is not None or option):
        saved.update(details(policy,party,option))
    require(not staff or (saved.get('partySize') or 1)<=staff.get('seats',1), '예약 인원에 맞는 테이블을 선택하세요.',422)
    if not exclude:
        require(start>=now+policy.get('leadMin',0)*60, '예약 마감 시간이 지났습니다.')
    if cfg['mode'] == 'naver_manual':
        require(not service_id or service or snapshot, '예약 항목을 확인하세요.', 422)
        end = start + (saved.get('durationMin', 0)+saved.get('extraMin',0)) * 60
        return end, end + saved.get('cleanupMin', 0) * 60, json.dumps(saved)
    require(service, '예약 항목을 확인하세요.', 422)
    day = dt.datetime.fromtimestamp(start, store_schedule.SEOUL).date()
    slots = store_schedule.available(db, uid, day, service_id, staff_id, now,
                                     snapshot=saved, exclude=exclude)
    slot = next((s for s in slots if s['startAt'] == start), None)
    require(slot, '예약 가능한 시간이 아닙니다.')
    return slot['endAt'], slot['busyUntil'], json.dumps(saved)


def contact_expires(db, uid, contact_id, start):
    if contact_id is None:
        return False
    row = db.execute('SELECT purge_at FROM store_contacts WHERE uid=? AND id=?', (uid, contact_id)).fetchone()
    return row is None or start >= row['purge_at']


def create(db, uid, cfg, cmd, now, actor):
    require(cfg['mode'] != 'off' and not cfg.get('intakePaused'), '예약 접수가 중지되었습니다.')
    staff_id = cmd.staffId
    if cfg['policy'].get('template')=='음식점' and not staff_id and cfg['mode']!='naver_manual':
        day = dt.datetime.fromtimestamp(cmd.startAt,store_schedule.SEOUL).date()
        slots = store_schedule.available(db,uid,day,cmd.serviceId,None,now,party=cmd.partySize,option=cmd.option)
        staff_id = next((s['staffId'] for s in slots if s['startAt']==cmd.startAt),None)
        require(staff_id,'인원에 맞는 빈 테이블이 없습니다.')
    end, busy, saved = schedule(db, uid, cfg, cmd.serviceId, staff_id, cmd.startAt, now,
                                party=cmd.partySize, option=cmd.option)
    contact_id = None
    if cmd.customerName is not None or cmd.phone is not None:
        contact_id = store_contacts.create_contact(db, uid, cmd.customerName, cmd.phone, now,
            email=actor=='web' and '@' in (cmd.phone or ''))
        require(not contact_expires(db, uid, contact_id, cmd.startAt),
                '방문 전에 연락처 보관 기간이 만료됩니다.', 422)
    status = 'confirmed' if actor in ('web','phone') and cfg['mode'] == 'auto' else 'requested'
    booking_id = db.execute("""INSERT INTO store_bookings(uid,source,mode,status,start_at,end_at,busy_until,
        staff_id,service_id,snapshot,contact_id,version,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?,?)""",
        (uid, actor, cfg['mode'], status, cmd.startAt, end, busy, staff_id, cmd.serviceId, saved, contact_id, now, now)).lastrowid
    return dict(id=booking_id, status=status, version=1, authority=cfg['mode'])


TRANSITIONS = {
    'requested': {'confirm': 'confirmed', 'cancel': 'cancelled', 'decline': 'declined', 'move': 'requested'},
    'confirmed': {'move': 'confirmed', 'cancel': 'cancelled', 'complete': 'completed', 'no_show': 'no_show'},
}


def mutate(db, uid, cfg, cmd, now):
    row = store_booking.booking(db, uid, cmd.bookingId)
    status, mode, version = row['status'], row['mode'], row['version']
    require(version == cmd.expectedVersion and mode == cfg['mode'], '예약이 변경됐습니다.')
    require(status in TRANSITIONS, '종료된 예약입니다.')
    result = dict(id=row['id'], status=status, version=version, authority=mode)
    action = cmd.action
    external = mode == 'naver_manual'
    if action == 'confirm_external':
        require(external, '네이버 수동 확인 매장이 아닙니다.')
        action = 'confirm'
    elif external:
        require(action != 'confirm', '네이버에서 먼저 등록하세요.')
    resolving = action in ('approve_change', 'reject_change')
    require(resolving == (cmd.changeId is not None), '변경 요청 번호를 확인하세요.', 422)
    require(action in ('move', 'request_move', 'confirm') or not (cmd.startAt or cmd.staffId),
            '일정 변경 항목을 확인하세요.', 422)
    require(action not in ('move', 'request_move') or cmd.startAt or cmd.staffId, '변경할 일정을 선택하세요.', 422)
    start, staff = cmd.startAt or row['start_at'], cmd.staffId or row['staff_id']
    pending = db.execute("""SELECT * FROM store_booking_changes WHERE uid=? AND booking_id=?
                            AND status='pending'""", (uid, row['id'])).fetchone()
    if action in ('request_move', 'request_cancel'):
        require(not pending, '처리 중인 요청이 있습니다.')
        proposal = {}
        if action == 'request_move':
            require(start >= now, '지난 시간은 선택할 수 없습니다.')
            require(not staff or any(p['id'] == staff for p in cfg['policy'].get('staff', [])),
                    '담당자를 확인하세요.', 422)
            proposal = dict(startAt=start, staffId=staff)
        change_id = db.execute("""INSERT INTO store_booking_changes(uid,booking_id,base_version,kind,
            proposed_json,status) VALUES(?,?,?,?,?,'pending')""",
            (uid, row['id'], version, action.removeprefix('request_'), json.dumps(proposal))).lastrowid
        return dict(result, changeId=change_id)

    if resolving:
        require(pending and pending['id'] == cmd.changeId and pending['base_version'] == version,
                '처리할 변경 요청이 없습니다.')
        result['changeId'] = cmd.changeId
        decision = 'rejected' if action == 'reject_change' else 'approved'
        db.execute('UPDATE store_booking_changes SET status=? WHERE uid=? AND id=?',
                   (decision, uid, cmd.changeId))
        if decision == 'rejected':
            return result
        action = pending['kind']
        proposal = json.loads(pending['proposed_json'])
        start, staff = proposal.get('startAt', start), proposal.get('staffId', staff)
    else:
        require(not pending, '변경 요청을 먼저 처리하세요.')

    target = TRANSITIONS[status].get(action)
    require(target, '처리할 수 없는 상태입니다.')
    if external and (action == 'confirm' or (status == 'confirmed' and action in ('move', 'cancel'))):
        require(cmd.externalChecked, '네이버에서 먼저 처리하세요.')
        result.update(externalCheckedBy='owner', externalCheckedAt=now)
    if action in ('complete', 'no_show'):
        require(row['start_at'] <= now, '방문 시간 이후에 처리하세요.')
    end, busy, saved = row['end_at'], row['busy_until'], row['snapshot']
    if action in ('confirm', 'move'):
        require(target != 'confirmed' or staff, '담당자를 선택하세요.', 422)
        end, busy, saved = schedule(db, uid, cfg, row['service_id'], staff, start, now,
                                    snapshot=json.loads(saved or '{}'), exclude=row['id'])
    if start != row['start_at'] and contact_expires(db, uid, row['contact_id'], start):
        result['contactExpiresBeforeVisit'] = True
    db.execute("""UPDATE store_bookings SET status=?,start_at=?,end_at=?,busy_until=?,staff_id=?,
                  snapshot=?,version=version+1,updated_at=? WHERE uid=? AND id=? AND version=?""",
               (target, start, end, busy, staff, saved, now, uid, row['id'], version))
    if 'externalCheckedAt' in result:
        result['needsReview'] = bool(db.execute(
            f'SELECT {store_booking.REVIEW} FROM store_bookings b WHERE b.uid=? AND b.id=?',
            (uid, row['id'])).fetchone()[0])
    return dict(result, status=target, version=version + 1)


def apply(db, uid, actor, command, now) -> dict:
    require(actor == 'owner' or (actor in ('web','phone') and command.get('action') == 'create')
            or (actor == 'guest' and command.get('action') in ('move','cancel','request_move','request_cancel')),
            '권한이 없습니다.', 403)
    data = dict(command)
    action = data.get('action')
    try:
        if action == 'create':
            data.pop('action')
            cmd = Create.model_validate(data)
        else:
            cmd = Target.model_validate(data)
    except ValidationError:
        raise HTTPException(422, '예약 입력을 확인하세요.') from None
    # Preserve digests for commands issued before the manual-check flag existed.
    fields = cmd.model_dump()
    for key in ('partySize','option'):
        if fields.get(key) is None:
            fields.pop(key,None)
    if not fields.get('externalChecked'):
        fields.pop('externalChecked', None)
    if not fields.get('feedbackConsent'):
        fields.pop('feedbackConsent', None)
    else:
        require(action == 'complete', '방문 완료 시에만 설문 동의를 기록할 수 있습니다.', 422)
    payload = json.dumps([actor, action, fields], sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    event = db.execute("""SELECT action,payload_digest,result FROM store_booking_events
                          WHERE uid=? AND command_key=?""", (uid, cmd.commandKey)).fetchone()
    if event:
        require(event['action'] == action and event['payload_digest'] == digest, '이미 사용한 요청 키입니다.')
        return json.loads(event['result'])
    cfg = store_booking.config(db, uid)
    previous = None if action=='create' else store_booking.booking(db,uid,cmd.bookingId)['status']
    result = create(db, uid, cfg, cmd, now, actor) if action == 'create' else mutate(db, uid, cfg, cmd, now)
    db.execute("""INSERT INTO store_booking_events(uid,booking_id,actor,action,from_version,to_version,
                  at,command_key,payload_digest,result) VALUES(?,?,?,?,?,?,?,?,?,?)""",
               (uid, result['id'], actor, action, getattr(cmd, 'expectedVersion', 0), result['version'],
                now, cmd.commandKey, digest, json.dumps(result)))
    if action == 'complete' and cmd.feedbackConsent:
        from app.customers import store_feedback
        store_feedback.consent(db, uid, store_booking.booking(db, uid, cmd.bookingId), now)
    store_booking.store_notifications.enqueue(db,uid,result,action,actor,previous,now)
    return result
