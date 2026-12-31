"""Post-visit survey. Consent applies only to the current booking contact."""
import hashlib
import secrets
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import Field

from core.bookings.store_schedule import Strict

HOUR = 3600
TTL = 72 * HOUR
RETENTION = 30 * 86400


class Response(Strict):
    token: str = Field(pattern=r'^[A-Za-z0-9_-]{43}$')
    score: int | None = Field(default=None, ge=1, le=5)
    comment: str = Field(default='', max_length=300)
    revoke: bool = False


def consent(db, uid, row, now):
    from app.messages import store_notifications as sms
    prefs, _ = sms.preferences(db, uid)
    if not sms.allowed(prefs, 'feedback', row['mode']) or not row['contact_id']:
        return
    db.execute("""INSERT INTO store_booking_consents
        (uid,contact_id,purpose,source,notice_version,granted_at,expires_at)
        SELECT uid,id,'feedback','owner_direct','v1',?,? FROM store_contacts
        WHERE uid=? AND id=? AND phone_cipher IS NOT NULL AND purge_at>?""",
        (now, now + TTL + 3*HOUR, uid, row['contact_id'], now + 2*HOUR))


def valid(db, row, now):
    return row['mode'] != 'naver_manual' and row['status'] == 'completed' and db.execute("""
        SELECT 1 FROM store_booking_consents WHERE uid=? AND contact_id=? AND purpose='feedback'
        AND source='owner_direct' AND revoked_at IS NULL AND expires_at>?""",
        (row['uid'], row['contact_id'], now)).fetchone() is not None


def revoke(db, uid, booking_id, now):
    db.execute("""UPDATE store_booking_consents SET revoked_at=? WHERE uid=? AND purpose='feedback'
        AND contact_id=(SELECT contact_id FROM store_bookings WHERE uid=? AND id=?) AND revoked_at IS NULL""",
        (now, uid, uid, booking_id))
    db.execute("""UPDATE store_booking_outbox SET state='skipped' WHERE uid=? AND booking_id=?
        AND kind='feedback' AND state IN ('pending','claimed')""", (uid, booking_id))
    db.execute("""DELETE FROM store_booking_feedback WHERE uid=? AND booking_id=? AND used_at IS NULL""",
               (uid, booking_id))


def issue(db, job, now):
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    args = (job['uid'], job['booking_id'])
    old = db.execute('SELECT used_at,expires_at FROM store_booking_feedback WHERE uid=? AND booking_id=?',
                     args).fetchone()
    if old:
        if old['used_at'] or old['expires_at'] <= now:
            raise HTTPException(410, '이미 응답했거나 만료된 설문입니다.')
        db.execute('UPDATE store_booking_feedback SET token_digest=? WHERE uid=? AND booking_id=?',
                   (digest, *args))
    else:
        db.execute("""INSERT INTO store_booking_feedback(uid,booking_id,token_digest,expires_at)
                      VALUES(?,?,?,?)""", (*args, digest, now + TTL))
    return '/store-feedback#' + token


def purge(db, now):
    db.execute('DELETE FROM store_contacts WHERE purge_at<=?', (now,))
    db.execute("DELETE FROM store_booking_consents WHERE purpose='feedback' AND expires_at<=?", (now,))
    db.execute("""DELETE FROM store_booking_feedback WHERE (used_at IS NULL AND expires_at<=?)
                  OR used_at<=?""", (now, now - RETENTION))


def install(portal):
    from core.bookings.store_booking import owner, booking
    from app.messages import store_notifications as sms

    @portal.app.get('/store-feedback')
    def survey():
        return FileResponse(Path(__file__).with_name('store_feedback.html'), media_type='text/html')

    @portal.app.get('/store-feedback.js')
    def script():
        return FileResponse(Path(__file__).with_name('store_feedback.js'), media_type='text/javascript')

    @portal.app.post('/api/store-feedback')
    def answer(data: Response):
        if data.revoke == (data.score is not None) or (data.revoke and data.comment):
            raise HTTPException(422, '점수를 선택해 주세요.')
        digest = hashlib.sha256(data.token.encode()).hexdigest()
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            now = portal.now()
            row = db.execute("""SELECT * FROM store_booking_feedback
                WHERE token_digest=? AND used_at IS NULL AND expires_at>?""", (digest, now)).fetchone()
            if not row or not valid(db, booking(db, row['uid'], row['booking_id']), now):
                raise HTTPException(410, '이미 응답했거나 사용할 수 없는 설문입니다.')
            if data.revoke:
                revoke(db, row['uid'], row['booking_id'], now)
            else:
                db.execute("""UPDATE store_booking_feedback SET used_at=?,score=?,comment=?
                              WHERE id=? AND used_at IS NULL""", (now, data.score, data.comment.strip(), row['id']))
            return {'ok': True}

    @portal.app.post('/api/store-booking/bookings/{ident}/revoke-feedback')
    def withdraw(request: Request, ident: int):
        with portal.database(True) as db:
            uid = owner(db, request)
            booking(db, uid, ident)
            revoke(db, uid, ident, portal.now())
            return {'ok': True}

    @portal.app.post('/api/store-booking/messages/{ident}/survey')
    def simulate(request: Request, ident: int):
        if not getattr(portal, 'LOCAL_BOOKING_TEST', False) or sms.live_mode():
            raise HTTPException(403, '개발 환경에서만 실행할 수 있습니다.')
        with portal.database(True) as db:
            uid = owner(db, request)
            now = portal.now()
            job = db.execute("""SELECT j.*,m.expires,m.finished FROM store_booking_outbox j
                JOIN store_message_content m ON m.job_id=j.id WHERE j.uid=? AND j.id=? AND m.live=0
                AND j.kind='feedback' AND j.state IN ('pending','simulated')""", (uid, ident)).fetchone()
            if not job or (job['finished'] and job['finished'] + TTL <= now):
                raise HTTPException(410, '사용할 수 없는 설문입니다.')
            if job['state'] == 'pending':
                if not sms.recipient(db, job, max(now, job['due_at'])):
                    raise HTTPException(409, '발송 조건을 확인하세요.')
                db.execute("UPDATE store_booking_outbox SET state='simulated' WHERE id=?", (ident,))
                db.execute('UPDATE store_message_content SET finished=? WHERE job_id=?', (now, ident))
            if not valid(db, booking(db, uid, job['booking_id']), now):
                raise HTTPException(410, '철회되었거나 만료된 설문입니다.')
            return dict(url=issue(db, job, now))
