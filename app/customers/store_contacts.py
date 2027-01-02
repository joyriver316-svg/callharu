"""Contact storage for bookings. Keys and retention policy live outside the database."""
import os
import re

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException


def _cipher():
    try:
        return Fernet(os.environ['CALLHARU_BOOKING_KEY'])
    except (KeyError, ValueError):
        raise HTTPException(503, '예약 연락처 암호화 키 설정을 확인하세요.') from None


def guest_email(value):
    if not isinstance(value,str) or len(value)>254:
        return ''
    address=value.strip().lower()
    if re.fullmatch(r"[a-z0-9_+.'%-]{1,64}@[a-z0-9-]+(?:\.[a-z0-9-]+)+",address) and '..' not in address:
        return address
    return ''


def create_contact(db, uid, name, phone, now, *, email=False) -> int:
    name = name.strip() if isinstance(name, str) else ''
    number = re.sub(r'[ -]', '', phone) if isinstance(phone, str) else ''
    if email:
        number = guest_email(phone)
    if not 1 <= len(name) <= 80 or not name.isprintable() or not (number if email else re.fullmatch(r'\+?[0-9]{8,15}', number)):
        raise HTTPException(422, '고객 이름과 연락처를 확인하세요.')
    cipher = _cipher()
    try:
        days = int(os.environ['CALLHARU_BOOKING_RETENTION_DAYS'])
        if not 1 <= days <= 3650:
            raise ValueError
    except (KeyError, ValueError):
        raise HTTPException(503, '예약 연락처 보관 기간을 확인하세요.') from None
    return db.execute(
        'INSERT INTO store_contacts(uid,name_cipher,phone_cipher,purge_at) VALUES(?,?,?,?)',
        (uid, cipher.encrypt(name.encode()), cipher.encrypt(number.encode()), now + days * 86400)
    ).lastrowid


def masked_contact(db, uid, contact_id) -> dict:
    from app.callharu_portal import now
    if contact_id is None:
        return {}
    row = db.execute('SELECT name_cipher,phone_cipher FROM store_contacts WHERE uid=? AND id=? AND purge_at>?',
                     (uid, contact_id, now())).fetchone()
    return masked_fields(row)


def masked_fields(row) -> dict:
    """Call only with unexpired fields selected by tenant-scoped queries."""
    if not row or not row['name_cipher'] or not row['phone_cipher']:
        return {}
    try:
        cipher = _cipher()
        name = cipher.decrypt(row['name_cipher']).decode()
        phone = cipher.decrypt(row['phone_cipher']).decode()
    except (InvalidToken, HTTPException):
        # Unavailable customer details must not hide the schedule.
        return {}
    return dict(customerName=name[:1] + '*' * (len(name) - 1) if len(name) > 1 else '*',
                phone=phone[:1]+'***@***' if '@' in phone else '***-****-' + phone[-4:])
