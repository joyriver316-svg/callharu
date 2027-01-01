"""Owner-managed, immutable schedule blocks with idempotent release."""
import hashlib
import json
import secrets

from fastapi import HTTPException, Request
from pydantic import Field

from core.stores.store_commands import Epoch, Key, Positive, require
from core.bookings.store_schedule import Identifier, Strict


class Block(Strict):
    commandKey: Key
    startAt: Epoch
    endAt: Epoch
    staffId: Identifier | None = None
    reason: str = Field(default='', max_length=120)


class Release(Strict):
    commandKey: Key
    blockId: Positive
    expectedVersion: Positive


def _block(db, uid, cmd, now):
    from core.bookings.store_booking import config
    cfg = config(db, uid)
    require(cfg['mode'] in ('owner', 'auto'), '자체 예약에서만 시간을 차단할 수 있습니다.')
    require(cmd.startAt < cmd.endAt and cmd.endAt > now, '차단 시간을 확인하세요.', 422)
    if cmd.staffId:
        require(any(s['id'] == cmd.staffId for s in cfg['policy']['staff']), '담당자를 확인하세요.', 422)
    overlaps = db.execute("""SELECT id FROM store_bookings WHERE uid=? AND status='confirmed'
                             AND start_at<? AND busy_until>? AND (? IS NULL OR staff_id=?)""",
                          (uid, cmd.endAt, cmd.startAt, cmd.staffId, cmd.staffId)).fetchall()
    if overlaps:
        raise HTTPException(409, dict(message='기존 확정 예약과 겹칩니다.', bookingIds=[r[0] for r in overlaps]))
    # Never recycle a released booking row ID when a client still has an old release command.
    block_id = secrets.randbelow(2**53 - 1) + 1
    db.execute('INSERT INTO store_blocks(id,uid,staff_id,start_at,end_at,reason) VALUES(?,?,?,?,?,?)',
               (block_id, uid, cmd.staffId, cmd.startAt, cmd.endAt, cmd.reason))
    return dict(id=block_id, version=1, blocked=True)


def _release(db, uid, cmd):
    require(db.execute('SELECT 1 FROM store_blocks WHERE uid=? AND id=?', (uid, cmd.blockId)).fetchone(),
            '차단 일정을 찾을 수 없습니다.', 404)
    require(cmd.expectedVersion == 1, '차단 일정을 다시 확인하세요.')
    db.execute('DELETE FROM store_blocks WHERE uid=? AND id=?', (uid, cmd.blockId))
    return dict(id=cmd.blockId, version=2, blocked=False)


def install(portal):
    def write(request, cmd, action):
        digest = hashlib.sha256(json.dumps(cmd.model_dump(), sort_keys=True).encode()).hexdigest()
        with portal.database(True) as db:
            uid, _ = portal.current(db, request)
            prior = db.execute("""SELECT action,payload_digest,result FROM store_booking_events
                                WHERE uid=? AND command_key=?""", (uid, cmd.commandKey)).fetchone()
            if prior:
                require(prior['action'] == action and prior['payload_digest'] == digest, '이미 사용한 요청 키입니다.')
                return json.loads(prior['result'])
            now = portal.now()
            result = _block(db, uid, cmd, now) if action == 'block' else _release(db, uid, cmd)
            db.execute("""INSERT INTO store_booking_events(uid,actor,action,from_version,to_version,at,
                          command_key,payload_digest,result) VALUES(?,'owner',?,?,?,?,?,?,?)""",
                       (uid, action, result['version'] - 1, result['version'], now, cmd.commandKey,
                        digest, json.dumps(result)))
            return result

    @portal.app.post('/api/store-booking/blocks')
    def block(request: Request, command: Block):
        return write(request, command, 'block')

    @portal.app.post('/api/store-booking/blocks/release')
    def release(request: Request, command: Release):
        return write(request, command, 'release')
