"""Store-scoped emergency controls. Caller holds the booking writer lock."""
import hashlib
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import Field

from app.messages import store_notifications as sms
from core.bookings.store_schedule import Strict


class Change(Strict):
    commandKey: str = Field(pattern=r'^[a-zA-Z0-9_.:-]{1,128}$')
    target: Literal['intake', 'messages']
    paused: bool
    revision: int = Field(ge=0)


def status(db, uid, cfg):
    prefs, _ = sms.preferences(db, uid)
    counts = {r[0]: r[1] for r in db.execute("""SELECT state,COUNT(*) FROM store_booking_outbox
        WHERE uid=? AND state IN ('pending','claimed','sending','unknown') GROUP BY state""", (uid,))}
    last = db.execute("""SELECT action,at FROM store_booking_events
        WHERE uid=? AND action IN ('pause_intake','resume_intake','pause_messages','resume_messages')
        ORDER BY id DESC LIMIT 1""", (uid,)).fetchone()
    return dict(intakePaused=cfg.get('intakePaused', False), messagesPaused=prefs.get('paused', False),
                messagesEnabled=prefs['enabled'] and prefs.get('liveConsent', False)==sms.live_mode(),
                messageRevision=prefs['revision'], live=sms.live_mode(),
                queued=counts.get('pending',0)+counts.get('claimed',0),
                sending=counts.get('sending',0), unknown=counts.get('unknown',0),
                last=dict(last) if last else None)


def change(db, uid, cmd, now):
    from core.bookings.store_booking import config
    digest = hashlib.sha256(cmd.model_dump_json().encode()).hexdigest()
    event = db.execute('SELECT payload_digest,result FROM store_booking_events WHERE uid=? AND command_key=?',
                       (uid, cmd.commandKey)).fetchone()
    if event:
        if event['payload_digest'] != digest:
            raise HTTPException(409, '이미 사용한 요청 키입니다.')
        return json.loads(event['result'])
    revision = cmd.revision + 1
    skipped = 0
    if cmd.target == 'intake':
        cfg = config(db, uid, internal=True)
        if cfg['revision'] != cmd.revision or not cfg['revision'] or cfg.get('intakePaused', False)==cmd.paused:
            raise HTTPException(409, '접수 상태를 다시 확인해 주세요.')
        cfg['policy']['_intakePaused'] = cmd.paused
        db.execute('UPDATE store_booking_config SET policy_json=?,revision=? WHERE uid=?',
                   (json.dumps(cfg['policy']),revision,uid))
    else:
        prefs, _ = sms.preferences(db, uid)
        if prefs.pop('revision') != cmd.revision or prefs.get('paused',False)==cmd.paused or not cmd.revision:
            raise HTTPException(409, '문자 설정을 다시 확인해 주세요.')
        prefs['paused'] = cmd.paused
        db.execute('UPDATE store_message_settings SET prefs=?,revision=? WHERE uid=?',
                   (json.dumps(prefs),revision,uid))
        # Discard the backlog on both transitions. Never retry uncertain provider calls.
        skipped = db.execute("""UPDATE store_booking_outbox SET state='skipped',lease_until=NULL
            WHERE uid=? AND state IN ('pending','claimed')""", (uid,)).rowcount
    action = ('pause_' if cmd.paused else 'resume_') + cmd.target
    result = dict(revision=revision, skipped=skipped)
    db.execute("""INSERT INTO store_booking_events(uid,actor,action,from_version,to_version,at,
        command_key,payload_digest,result) VALUES(?,'owner',?,?,?,?,?,?,?)""",
        (uid,action,cmd.revision,revision,now,cmd.commandKey,digest,json.dumps(result)))
    return result
