"""휴대폰 인증번호. 키는 프로젝트 폴더의 .env.sms 에서만 읽으며 Git에 올라가지 않는다.

.env.sms 가 비어 있으면 문자를 보내지 않고 화면에 체험용 번호를 보여준다.
"""
from datetime import datetime, timezone
from pathlib import Path
import hmac
import http.client
import json
import re
import secrets
import threading
import time

CONFIG = Path(__file__).resolve().parents[1] / '.env.sms'
NAMES = ('SOLAPI_KEY', 'SOLAPI_SECRET', 'SOLAPI_SENDER')
DEMO = '123456'
VALID, WAIT, TRIES = 180, 60, 5       # seconds, seconds, wrong answers
PER_PHONE, PER_DAY = 5, 30            # paid messages a day
lock = threading.Lock()
issued = {}                           # phone -> [code, expires, wrong answers]
sent = []                             # (time, phone)


class Problem(Exception):
    def __init__(self, status, detail):
        self.status, self.detail = status, detail


class Refused(Exception):
    """SOLAPI answered that it did not accept the message."""


def settings():
    """Return the keys, or None while the file is untouched. Read each time, so no restart is needed."""
    values = {}
    if CONFIG.is_file():
        for line in CONFIG.read_text('utf-8-sig').splitlines():
            name, found, value = line.partition('=')
            if found and name.strip() in NAMES:
                values[name.strip()] = value.strip().strip('"\'')
    if not any(values.values()):
        return None
    missing = [n for n in NAMES if not values.get(n)]
    if missing:
        raise Problem(503, '문자 설정이 덜 채워졌습니다. .env.sms 에서 ' + ', '.join(missing) + ' 값을 확인해 주세요.')
    values['SOLAPI_SENDER'] = re.sub(r'\D', '', values['SOLAPI_SENDER'])
    if not all(values[n].isascii() and values[n].isprintable() for n in NAMES):
        raise Problem(503, '.env.sms 의 키에 잘못된 글자가 있습니다.')
    if not re.fullmatch(r'\d{8,12}', values['SOLAPI_SENDER']):
        raise Problem(503, '.env.sms 의 발신번호(SOLAPI_SENDER)를 확인해 주세요.')
    return values


def deliver(cfg, phone, text):
    date = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    salt = secrets.token_hex(16)
    signature = hmac.digest(cfg['SOLAPI_SECRET'].encode(), (date + salt).encode(), 'sha256').hex()
    body = json.dumps({'messages': [{'to': phone, 'from': cfg['SOLAPI_SENDER'], 'text': text, 'type': 'SMS'}]})
    conn = http.client.HTTPSConnection('api.solapi.com', timeout=10)
    try:
        conn.request('POST', '/messages/v4/send-many/detail', body.encode(), {
            'Content-Type': 'application/json',
            'Authorization': f"HMAC-SHA256 apiKey={cfg['SOLAPI_KEY']}, date={date}, salt={salt}, signature={signature}"})
        response = conn.getresponse()
        if response.status >= 500:
            raise OSError
        data = json.loads(response.read())
        if not 200 <= response.status < 300:
            raise Refused(f"{data.get('errorMessage') or 'HTTP ' + str(response.status)}")
        failed = data.get('failedMessageList') or []
        if failed or data['groupInfo']['count']['registeredSuccess'] != 1:
            first = failed[0] if failed else {}
            raise Refused(f"{first.get('statusMessage') or '접수되지 않음'} ({first.get('statusCode', '-')})")
    finally:
        conn.close()


def demo(phone, cfg):
    return cfg is None or phone.startswith('0100000')


def send(phone):
    cfg = settings()
    if demo(phone, cfg):
        return dict(code=DEMO)
    now = time.time()
    with lock:
        sent[:] = [row for row in sent if row[0] > now - 86400]
        mine = [at for at, number in sent if number == phone]
        if mine and now - mine[-1] < WAIT:
            raise Problem(429, f'{int(WAIT - now + mine[-1]) + 1}초 뒤에 다시 받을 수 있습니다.')
        if len(mine) >= PER_PHONE:
            raise Problem(429, '이 번호로는 오늘 더 보낼 수 없습니다. 내일 다시 시도해 주세요.')
        if len(sent) >= PER_DAY:
            raise Problem(429, '오늘 보낼 수 있는 문자를 모두 사용했습니다.')
        code = f'{secrets.randbelow(1_000_000):06d}'
        row = (now, phone)
        sent.append(row)
        issued[phone] = [code, now + VALID, 0]
    try:
        deliver(cfg, phone, f'[콜하루] 인증번호 {code}\n3분 안에 입력해 주세요.')
    except Refused as error:
        with lock:
            sent.remove(row)
            issued.pop(phone, None)
        raise Problem(502, f'문자를 보내지 못했습니다. SOLAPI 응답: {error}') from None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        # It may still arrive, so the code stays valid and is not sent twice.
        raise Problem(502, '문자 발송 결과를 확인하지 못했습니다. 문자가 오면 그 번호를 입력해 주세요.') from None
    return dict(sent=True, valid=VALID, wait=WAIT)


def check(phone, code):
    if demo(phone, settings()):
        if code != DEMO:
            raise Problem(422, '인증번호가 맞지 않습니다.')
        return
    with lock:
        row = issued.get(phone)
        if not row or row[1] < time.time():
            raise Problem(422, '인증번호가 없거나 시간이 지났습니다. 다시 받아 주세요.')
        if row[2] >= TRIES:
            raise Problem(429, '인증번호를 5회 잘못 입력했습니다. 새 번호를 받아 주세요.')
        if not hmac.compare_digest(str(code or '').encode(), row[0].encode()):
            row[2] += 1
            raise Problem(422, f'인증번호가 맞지 않습니다. ({row[2]}/{TRIES}회)')


def used(phone):
    with lock:
        issued.pop(phone, None)
