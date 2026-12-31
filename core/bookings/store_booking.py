"""Owner-scoped store booking storage and portal routes."""
import hashlib
import json
from datetime import date as Date, datetime, time

from app.customers import store_contacts
from core.bookings import store_schedule
from app.messages import store_notifications
from core.stores import store_operations

from fastapi import HTTPException, Path, Request

SCHEMA = """
CREATE TABLE IF NOT EXISTS store_intakes(
 token TEXT PRIMARY KEY, uid INTEGER NOT NULL, channel TEXT NOT NULL, service_revision INTEGER,
 config_revision INTEGER NOT NULL, expires INTEGER NOT NULL, request_hash TEXT, fields_hash TEXT, used INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS intake_expiry ON store_intakes(expires);
CREATE TABLE IF NOT EXISTS store_booking_config(
 uid INTEGER PRIMARY KEY CHECK(uid>0), mode TEXT NOT NULL DEFAULT 'off', revision INTEGER NOT NULL DEFAULT 0,
 timezone TEXT NOT NULL DEFAULT 'Asia/Seoul', slot_min INTEGER NOT NULL DEFAULT 15,
 policy_json TEXT NOT NULL DEFAULT '{}', naver_url TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS store_blocks(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, staff_id TEXT, start_at INTEGER NOT NULL,
 end_at INTEGER NOT NULL, reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS store_bookings(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, source TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
 start_at INTEGER, end_at INTEGER, busy_until INTEGER, staff_id TEXT, service_id TEXT, snapshot TEXT,
 contact_id INTEGER, version INTEGER NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS store_booking_created ON store_bookings(uid,created_at);
CREATE INDEX IF NOT EXISTS store_booking_staff ON store_bookings(uid,staff_id,start_at);
CREATE INDEX IF NOT EXISTS store_booking_queue ON store_bookings(uid,status,created_at);
CREATE TABLE IF NOT EXISTS store_contacts(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, name_cipher BLOB, phone_cipher BLOB, purge_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS store_booking_events(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, booking_id INTEGER, actor TEXT NOT NULL, action TEXT NOT NULL,
 from_version INTEGER, to_version INTEGER, at INTEGER NOT NULL, command_key TEXT NOT NULL,
 payload_digest TEXT NOT NULL, result TEXT NOT NULL, UNIQUE(uid,command_key));
CREATE INDEX IF NOT EXISTS store_event_booking ON store_booking_events(uid,booking_id,id);
CREATE TABLE IF NOT EXISTS store_booking_changes(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, booking_id INTEGER NOT NULL, base_version INTEGER NOT NULL,
 kind TEXT NOT NULL, proposed_json TEXT NOT NULL, status TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS store_change_booking ON store_booking_changes(uid,booking_id,status);
CREATE TABLE IF NOT EXISTS store_booking_channels(
 project_id TEXT PRIMARY KEY, uid INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 0, verified_at INTEGER);
CREATE TABLE IF NOT EXISTS store_booking_outbox(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, booking_id INTEGER NOT NULL, version INTEGER NOT NULL,
 recipient_role TEXT NOT NULL, kind TEXT NOT NULL, due_at INTEGER NOT NULL, state TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, lease_until INTEGER, provider_id TEXT, dedupe_key TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS store_booking_consents(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, contact_id INTEGER NOT NULL, purpose TEXT NOT NULL,
 source TEXT NOT NULL, notice_version TEXT NOT NULL, granted_at INTEGER NOT NULL, revoked_at INTEGER, expires_at INTEGER);
CREATE TABLE IF NOT EXISTS store_booking_feedback(
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, booking_id INTEGER NOT NULL, token_digest TEXT NOT NULL UNIQUE,
 expires_at INTEGER NOT NULL, score INTEGER, comment TEXT, used_at INTEGER);
""" + store_notifications.SCHEMA


def owner(db, request) -> int:
    from app.callharu_portal import current
    uid, _ = current(db, request)
    return uid


def booking(db, uid, booking_id):
    row = db.execute('SELECT * FROM store_bookings WHERE uid=? AND id=?', (uid, booking_id)).fetchone()
    if row is None:
        raise HTTPException(404, '예약을 찾을 수 없습니다.')
    return row


def config(db, uid, *, internal=False):
    row = db.execute('SELECT * FROM store_booking_config WHERE uid=?', (uid,)).fetchone()
    if row is None:
        return dict(mode='off', revision=0, timezone='Asia/Seoul', slotMin=15, policy={}, naverUrl='')
    policy = json.loads(row['policy_json'])
    paused = policy.get('_intakePaused', False)
    if not internal:
        policy.pop('_intakePaused', None)
        policy.pop('_retired', None)
        policy.pop('_naverAfter', None)
    return dict(mode=row['mode'], intakePaused=paused, revision=row['revision'], timezone=row['timezone'], slotMin=row['slot_min'],
                policy=policy, naverUrl=row['naver_url'])


def save_config(db, uid, command, now):
    payload = json.dumps(command.model_dump(), sort_keys=True, separators=(',', ':'))
    digest = hashlib.sha256(payload.encode()).hexdigest()
    event = db.execute("""SELECT action,payload_digest,result FROM store_booking_events
                          WHERE uid=? AND command_key=?""", (uid, command.commandKey)).fetchone()
    if event:
        if event['action'] != 'config' or event['payload_digest'] != digest:
            raise HTTPException(409, '이미 사용한 요청 키입니다.')
        return json.loads(event['result'])

    old = config(db, uid, internal=True)
    if command.expectedVersion != old['revision']:
        raise HTTPException(409, '설정이 변경됐습니다. 새로고침하세요.')
    blocked = store_schedule.conflicts(db, uid, old, command, now)
    if blocked:
        raise HTTPException(409, dict(message='미처리 또는 설정과 충돌하는 예약이 있습니다.', bookingIds=blocked))

    policy = command.policy.model_dump()
    if old.get('intakePaused'):
        policy['_intakePaused'] = True
    retired = old['policy'].get('_retired', {})
    for kind in ('staff', 'services'):
        previous = {item['id'] for item in old['policy'].get(kind, [])}
        active = {item['id'] for item in policy[kind]}
        removed = set(retired.get(kind, []))
        if active & removed:
            raise HTTPException(409, '삭제한 ID는 재사용할 수 없습니다.')
        retired[kind] = sorted(removed | (previous - active))
    policy['_retired'] = retired
    # Event IDs distinguish a destination change from checks made in the same second.
    if old['naverUrl'] != command.naverUrl:
        policy['_naverAfter'] = db.execute(
            'SELECT COALESCE(MAX(id),0) FROM store_booking_events WHERE uid=?', (uid,)).fetchone()[0]
    else:
        policy['_naverAfter'] = old['policy'].get('_naverAfter', 0)
    result = dict(mode=command.mode, revision=old['revision'] + 1)
    db.execute("""INSERT OR REPLACE INTO store_booking_config(uid,mode,revision,slot_min,policy_json,naver_url)
                  VALUES(?,?,?,?,?,?)""",
               (uid, command.mode, result['revision'], command.slotMin, json.dumps(policy), command.naverUrl))
    db.execute("""INSERT INTO store_booking_events(uid,actor,action,from_version,to_version,at,
                  command_key,payload_digest,result) VALUES(?,'owner','config',?,?,?,?,?,?)""",
               (uid, old['revision'], result['revision'], now, command.commandKey, digest, json.dumps(result)))
    return result


def parse_day(value):
    try:
        day = Date.fromisoformat(value)
        if day.isoformat() == value and 1971 <= day.year <= 2999:
            return day
    except ValueError:
        pass
    raise HTTPException(422, '날짜 형식을 확인하세요.')


# Unknown durations still warrant review at the same instant or during another booking.
REVIEW = """b.mode='naver_manual' AND b.status='confirmed' AND EXISTS (
    SELECT 1 FROM store_bookings other WHERE other.uid=b.uid AND other.id<>b.id
    AND other.staff_id=b.staff_id AND other.status='confirmed'
    AND other.start_at < CASE WHEN b.busy_until>b.start_at THEN b.busy_until ELSE b.start_at+1 END
    AND b.start_at < CASE WHEN other.busy_until>other.start_at THEN other.busy_until ELSE other.start_at+1 END)"""
CHECKED = "json_extract(e.result,'$.externalCheckedAt') IS NOT NULL"


def _views(db, uid, cfg, condition, args):
    from app.callharu_portal import now
    current = now()
    prefs, _ = store_notifications.preferences(db, uid)
    survey = store_notifications.allowed(prefs, 'feedback', 'owner')
    rows = db.execute(f"""SELECT b.*, c.name_cipher,c.phone_cipher, ch.id AS change_id,ch.kind,ch.proposed_json,
        (SELECT e.at FROM store_booking_events e WHERE e.uid=b.uid AND e.booking_id=b.id
         AND e.action IN ('request_move','request_cancel') ORDER BY e.id DESC LIMIT 1) AS requested_at,
        EXISTS(SELECT 1 FROM store_booking_consents sc WHERE sc.uid=b.uid AND sc.contact_id=b.contact_id
               AND sc.purpose='feedback' AND sc.revoked_at IS NULL AND sc.expires_at>?) AS consented,
        checked.at AS checked_at, checked.actor AS checked_by, ({REVIEW}) AS needs_review
        FROM store_bookings b
        LEFT JOIN store_contacts c ON c.uid=b.uid AND c.id=b.contact_id AND c.purge_at>?
        LEFT JOIN store_booking_changes ch ON ch.uid=b.uid AND ch.booking_id=b.id AND ch.status='pending'
        LEFT JOIN store_booking_events checked ON checked.uid=b.uid AND checked.id=(
            SELECT e.id FROM store_booking_events e WHERE e.uid=b.uid AND e.booking_id=b.id
            AND {CHECKED} ORDER BY e.id DESC LIMIT 1)
        WHERE b.uid=? AND ({condition}) ORDER BY b.start_at,b.id""", (current, current, uid, *args))
    items = []
    for r in rows:
        change = None
        times = [r['start_at']] if r['start_at'] else []
        if r['change_id']:
            proposed = json.loads(r['proposed_json'])
            if proposed.get('startAt'):
                times.append(proposed['startAt'])
            change = dict(id=r['change_id'], kind=r['kind'], proposed=proposed,
                          createdAt=r['requested_at'] or r['created_at'])
        manual = r['mode'] == cfg['mode'] == 'naver_manual' and r['status'] in ('requested', 'confirmed')
        items.append(dict(id=r['id'], status=r['status'], version=r['version'], mode=r['mode'], source=r['source'],
                          createdAt=r['created_at'], updatedAt=r['updated_at'], startAt=r['start_at'],
                          endAt=r['end_at'], busyUntil=r['busy_until'], staffId=r['staff_id'],
                          serviceId=r['service_id'], snapshot=json.loads(r['snapshot'] or '{}'),
                          naverUrl=cfg['naverUrl'] if manual else '',
                          externalCheckedAt=r['checked_at'], externalCheckedBy=r['checked_by'],
                          feedbackEnabled=survey and r['mode']!='naver_manual',
                          feedbackConsented=bool(r['consented']),
                          needsReview=bool(r['needs_review']), change=change,
                          longWait=bool(change or r['status']=='requested') and
                                   current-(change['createdAt'] if change else r['created_at'])>=1800,
                          urgent=bool(change or r['status'] == 'requested') and any(0 <= t-current <= 7200 for t in times),
                          **store_contacts.masked_fields(r)))
    return items


def pending(db, uid) -> list[dict]:
    items = _views(db, uid, config(db, uid), "b.status='requested' OR ch.id IS NOT NULL", ())
    return sorted(items, key=lambda r: ((r['change'] or r)['createdAt'], r['id']))


def day_view(db, uid, day) -> dict:
    start = int(datetime.combine(day, time.min, store_schedule.SEOUL).timestamp())
    end = start + 86400
    cfg = config(db, uid, internal=True)
    bookings = _views(db, uid, cfg, 'b.start_at>=? AND b.start_at<?', (start, end))
    blocks = [dict(id=r['id'], version=1, startAt=r['start_at'], endAt=r['end_at'],
                   staffId=r['staff_id'], reason=r['reason'])
              for r in db.execute("""SELECT * FROM store_blocks WHERE uid=? AND start_at<? AND end_at>?
                                     ORDER BY start_at,id""", (uid, end, start))]
    manual = cfg['mode'] == 'naver_manual'
    last = db.execute(f"""SELECT MAX(e.at) FROM store_booking_events e WHERE e.uid=? AND e.id>? AND {CHECKED}""",
                      (uid, cfg['policy'].get('_naverAfter', 0))).fetchone()[0] if manual else None
    return dict(date=day.isoformat(), mode=cfg['mode'], bookings=bookings, blocks=blocks,
                naverUrl=cfg['naverUrl'] if manual else '', lastExternalCheckedAt=last)


def install(portal) -> None:
    from core.bookings import store_blocks
    from core.stores import store_commands

    store_blocks.install(portal)
    store_notifications.install(portal)

    @portal.app.post('/api/store-booking/bookings')
    def post_booking(request: Request, command: store_commands.Create):
        with portal.database(True) as db:
            data = dict(command.model_dump(), action='create')
            return store_commands.apply(db, owner(db, request), 'owner', data, portal.now())

    @portal.app.post('/api/store-booking/bookings/{booking_id}/actions')
    def post_action(request: Request, command: store_commands.Action, booking_id: int = Path(ge=1, le=2**63 - 1)):
        with portal.database(True) as db:
            data = dict(command.model_dump(), bookingId=booking_id)
            return store_commands.apply(db, owner(db, request), 'owner', data, portal.now())

    @portal.app.post('/api/store-booking/config')
    def post_config(request: Request, command: store_schedule.ConfigCommand):
        with portal.database(True) as db:
            return save_config(db, owner(db, request), command, portal.now())

    @portal.app.get('/api/store-booking/slots')
    def slots(request: Request, date: str, serviceId: store_schedule.Identifier,
              staffId: store_schedule.Identifier | None = None, partySize: int | None = None, option: str | None = None):
        with portal.database() as db:
            uid = owner(db, request)
            day = parse_day(date)
            return dict(slots=store_schedule.available(db, uid, day, serviceId, staffId, portal.now(),party=partySize,option=option))

    @portal.app.get('/api/store-booking/config')
    def get_config(request: Request):
        with portal.database() as db:
            from core.stores.store_templates import suggest
            uid = owner(db, request)
            profile = json.loads(db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()[0])
            cfg = config(db,uid)
            return dict(cfg,suggested=suggest(profile),operations=store_operations.status(db,uid,cfg))

    @portal.app.post('/api/store-booking/operations')
    def operations(request: Request, command: store_operations.Change):
        with portal.database(True) as db:
            return store_operations.change(db, owner(db,request), command, portal.now())

    @portal.app.get('/api/store-booking/bookings/{booking_id}')
    def get_booking(request: Request, booking_id: int = Path(ge=1, le=2**63 - 1)):
        with portal.database() as db:
            uid = owner(db, request)
            items = _views(db, uid, config(db, uid), 'b.id=?', (booking_id,))
            if not items:
                raise HTTPException(404, '예약을 찾을 수 없습니다.')
            return items[0]

    @portal.app.post('/api/store-booking/guide-answer')
    def guide_answer(request: Request, data: dict):
        from core.stores.store_guidance import bind, shop_reply
        question=portal.field(data,'question',160)
        with portal.database() as db:
            uid,p=portal.current(db,request)
            if data.get('account')!=uid:
                raise HTTPException(409,'계정이 변경되었습니다. 새로고침해 주세요.')
            return dict(hit=shop_reply(portal,bind(db,uid,p),question))

    @portal.app.get('/api/store-booking/guidance')
    def guidance(request: Request):
        from core.stores.store_guidance import bind
        with portal.database() as db:
            uid,p=portal.current(db,request)
            return dict(rows=bind(db,uid,p).get('bookingGuidance',[]))

    @portal.app.post('/api/store-booking/readiness')
    def readiness(request: Request):
        from app.stores import store_readiness
        return store_readiness.inspect(portal,request)

    @portal.app.get('/api/store-booking/report')
    def get_report(request: Request, days: int = 14):
        from app.reports.store_report import report
        with portal.database() as db:
            return report(db, owner(db,request), days, portal.now())

    @portal.app.get('/api/store-booking/day')
    def get_day(request: Request, date: str):
        with portal.database() as db:
            return day_view(db, owner(db, request), parse_day(date))

    @portal.app.get('/api/store-booking/pending')
    def get_pending(request: Request):
        with portal.database() as db:
            return dict(pending=pending(db, owner(db, request)))
