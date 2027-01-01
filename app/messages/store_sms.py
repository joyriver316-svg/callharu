"""Paid booking messages through KAT Cloud (default) or SOLAPI. Keys come from the server's environment only.

docs/callharu-sms/design.md explains the rules. The one that matters most: a message whose
fate is not known is never sent again.
"""
import hmac
import http.client
import json
import logging
import os
import re
import secrets
from datetime import datetime, timezone

from app.messages.store_notifications import Rejected, Temporary
from core.bookings.store_schedule import SEOUL

log = logging.getLogger(__name__)


def env(name):
    return os.getenv('CG_' + name, '').strip()


def digits(text):
    return re.sub(r'\D', '', text)


def count_today(db, now, *, reserved=''):
    """Booking and TALK share the provider budget. Keep uncertain sends in the count."""
    from shared.db import sqlstore
    start = int(datetime.fromtimestamp(now, SEOUL).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    count = db.execute("""SELECT COUNT(*) FROM store_booking_outbox j JOIN store_message_content m ON m.job_id=j.id
                          WHERE m.live=1 AND j.state IN ('accepted','unknown') AND m.finished>=?""", (start,)).fetchone()[0]
    if sqlstore.has(db, 'talk_inbound'):
        count += db.execute("""SELECT COUNT(*) FROM talk_inbound WHERE sms_at>=? AND call_key<>?
                               AND outcome IN ('sent','unknown','pending')""", (start, reserved)).fetchone()[0]
    return count


def sent_today(*, reserved=''):
    from app import callharu_portal as p
    with p.database() as db:
        return count_today(db, p.now(), reserved=reserved)


def refuse(reason):
    log.warning('Booking message not sent: %s', reason)   # never the number or the text
    raise Rejected(reason)


def post(host, path, headers, payload):
    """One HTTPS request. Temporary if no connection was made; otherwise the status and the body."""
    conn = http.client.HTTPSConnection(host, timeout=10)
    try:
        try:
            conn.connect()
        except OSError:
            raise Temporary from None
        conn.request('POST', path, json.dumps(payload).encode(), dict(headers, **{'Content-Type': 'application/json'}))
        response = conn.getresponse()
        status, raw = response.status, response.read()
    finally:
        conn.close()
    if status == 429:      # both providers answer this before accepting anything
        raise Temporary
    if status >= 500:      # it may have been sent
        raise OSError(host + ' ' + str(status))
    if not 200 <= status < 300:
        code = ''
        try:
            answer = json.loads(raw)
            code = ' ' + str(answer.get('code') or answer.get('errorCode') or '')
        except (ValueError, AttributeError):
            pass
        refuse(host + ' answered HTTP ' + str(status) + code.rstrip())
    return json.loads(raw)


def kat(address, body):
    """KAT Cloud, the telephone company: the message comes from the shop's own 070 number."""
    key, sender = env('KAT_API_KEY'), digits(env('KAT_SENDER'))
    if not (key and re.fullmatch(r'\d{8,12}', sender)):
        refuse('CG_KAT_API_KEY or CG_KAT_SENDER is missing')
    # No subject: KAT sends up to 90 bytes as SMS and longer text as LMS.
    data = post('api.katcloud.kr', '/message/send', {'x-api-key': key},
                {'fromPhoneNumber': sender, 'toPhoneNumber': address, 'content': body})
    ident = data.get('result') if isinstance(data, dict) else data
    if not isinstance(ident, str) or not ident:
        raise ValueError('KAT accepted the message without an id')
    return ident


def solapi(address, body):
    key, secret, sender = env('SOLAPI_KEY'), env('SOLAPI_SECRET'), digits(env('SOLAPI_SENDER'))
    if not (key and secret and re.fullmatch(r'\d{8,12}', sender)):
        refuse('CG_SOLAPI_KEY, CG_SOLAPI_SECRET or CG_SOLAPI_SENDER is missing')
    return solapi_send(key, secret, sender, address, body)


def solapi_send(key, secret, sender, address, body):
    date = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    salt = secrets.token_hex(16)
    signature = hmac.digest(secret.encode(), (date + salt).encode(), 'sha256').hex()
    # No type: SOLAPI sends up to 90 bytes as SMS and longer text as LMS.
    data = post('api.solapi.com', '/messages/v4/send-many/detail',
                {'Authorization': f'HMAC-SHA256 apiKey={key}, date={date}, salt={salt}, signature={signature}'},
                {'messages': [{'to': address, 'from': sender, 'text': body}]})
    failed = data.get('failedMessageList') or []
    if failed:
        refuse('SOLAPI status ' + str(failed[0].get('statusCode')))
    if data['groupInfo']['count']['registeredSuccess'] != 1:
        raise ValueError('SOLAPI accepted an unexpected number of messages')
    return data['groupInfo'].get('groupId')


PROVIDERS = {'kat': kat, 'solapi': solapi}


def send(address, body, *, reserved=''):
    """Send one message and return the provider's id for it.

    Temporary: nothing was sent, try again later. Rejected: nothing was sent, do not try again.
    Any other exception: it may have been sent.
    """
    provider = PROVIDERS.get(env('SMS_PROVIDER').lower() or 'kat')
    if not provider:
        refuse('CG_SMS_PROVIDER must be kat or solapi')
    allowed = [digits(n) for n in env('SMS_ALLOW').split(',') if digits(n)]
    if allowed and address not in allowed:
        refuse('number is not in CG_SMS_ALLOW')
    limit = env('SMS_DAILY_LIMIT') or '200'
    if not limit.isdigit() or sent_today(reserved=reserved) >= int(limit):
        refuse('CG_SMS_DAILY_LIMIT reached')
    return provider(address, body)
