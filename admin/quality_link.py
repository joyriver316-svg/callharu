"""Open the quality center from the management pages without a second sign-in.

The quality center works as the one test shop (app/api_test.py). A signed-in manager gets a
one-time pass: it names a fresh session of that shop, lasts a minute and is deleted when the
quality center spends it (quality/auth.py). Development servers only.
"""
import hashlib
import os
import secrets

from fastapi import HTTPException

from shared.config import hosts

LIFETIME = 60


def address():
    """The quality center that belongs to this server's management address, or None."""
    name = (os.getenv('CG_HOST_QUALITY') or '').strip().lower()
    admin = hosts.address(hosts.ADMIN)
    if not name and admin.startswith('admin-dev.'):
        name = 'quality-dev.' + admin[len('admin-dev.'):]
    return name or None


def issue(portal, api_test):
    """The address that signs this manager's browser in to the quality center."""
    host = address()
    if not host or not api_test.enabled():
        raise HTTPException(404, '이 서버에는 품질관리 센터가 연결되어 있지 않습니다.')
    login = os.getenv('CALLHARU_API_TEST_LOGIN') or 'admin'
    session, ticket = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with portal.database(True) as db:
        shop = db.execute('SELECT id FROM businesses WHERE login=?', (login,)).fetchone()
        if not shop:
            raise HTTPException(404, '테스트 매장 계정이 없습니다.')
        now = portal.now()
        db.execute('INSERT INTO sessions VALUES(?,?,?)', (portal.digest(session), shop[0], now + 28800))
        db.execute('DELETE FROM quality_tickets WHERE expires<?', (now,))
        db.execute('INSERT INTO quality_tickets(id,login,session,expires) VALUES(?,?,?,?)',
                   (hashlib.sha256(ticket.encode()).hexdigest(), login, session, now + LIFETIME))
    return dict(url='https://' + host + '/#enter=' + ticket)
