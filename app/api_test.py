"""API reference and test page for development. docs/callharu-api-test/design.md

The page sends the same requests the screens send, to the same addresses. This module hands out
the page and the catalog, and only when the server is a development one (CALLHARU_API_TEST=1)
and the test account is signed in.

One address does more: /api/api-test/sms sends a single text through the booking message
provider, because no other address reaches it within a request (docs/callharu-api-test/external.md,
section 18).
The addresses under /api/api-test/kat reach KAT Cloud with the server's key: app/tools/kat_test.py.
/api/api-test/email sends one e-mail through Resend: app/tools/resend_test.py.
"""
import json
import logging
import os
import re
import threading
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse

log = logging.getLogger(__name__)
FOLDER = Path(__file__).with_name('api_catalog')
SMS_TEXT = '[콜하루 테스트] 문자 연결 확인입니다.'   # sent when the request names no text
SMS_LENGTH = 1000     # characters; KAT sends more than 90 bytes as a long message
SMS_RUNS = 5          # test messages one run of the server may send
sms_lock = threading.Lock()
sms_sent = 0
METHODS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'WS')


def enabled():
    return os.getenv('CALLHARU_API_TEST') == '1'


def allowed(db, uid):
    """True for the one account that may change its own shop's data by pressing "test all"."""
    if not enabled():
        return False
    row = db.execute('SELECT login FROM businesses WHERE id=?', (uid,)).fetchone()
    return bool(row) and row[0] == (os.getenv('CALLHARU_API_TEST_LOGIN') or 'admin')


def files(folder=FOLDER):
    """The group files in the order they are shown and run. services.json is not a group."""
    return sorted(folder.glob('[0-9]*.json'))


def catalog(folder=FOLDER):
    """The groups in file-name order. Each file is one group: see api_catalog/README.md."""
    return [json.loads(path.read_text('utf-8')) for path in files(folder)]


def services(folder=FOLDER):
    """The engines and other companies' services an item can reach: docs/callharu-api-test/external.md"""
    return json.loads((folder / 'services.json').read_text('utf-8'))['services']


def route(item):
    """The address as the server registers it: 'route' when the path carries a value."""
    return item['method'], item.get('route') or item['path']


def problems(groups, outside=None):
    """What is wrong with the catalog itself, as readable lines. Empty when it is sound."""
    found, seen = [], set()
    outside = services() if outside is None else outside
    names = {s.get('id') for s in outside}
    for s in outside:
        if not all(isinstance(s.get(k), str) and s[k] for k in ('id', 'name', 'about')) or s.get('kind') not in ('engine', 'company'):
            found.append(f'service {s.get("id")}: id, name, about and kind (engine, company) are required')
    for group in groups:
        name = group.get('group')
        if not name or group.get('auth') not in ('store', 'admin', 'none') or not isinstance(group.get('items'), list):
            found.append(f'{name}: group, auth (store, admin, none) and items are required')
            continue
        made = set()
        for item in group['items']:
            ident = item.get('id')
            # A tidying step names the value whose making calls for it: made earlier in its group.
            if 'tidy' in item and item['tidy'] not in made:
                found.append(f'{ident}: tidy must name a value an earlier step of the group saves')
            made |= set(item.get('save') or {})
            if not ident or ident in seen:
                found.append(f'{name}: id missing or repeated: {ident}')
            seen.add(ident)
            if not all(isinstance(item.get(k), str) and item[k] for k in ('name', 'desc', 'path')):
                found.append(f'{ident}: name, desc and path are required')
            if item.get('method') not in METHODS:
                found.append(f'{ident}: method must be one of {", ".join(METHODS)}')
            if item.get('mode', 'auto') not in ('auto', 'manual'):
                found.append(f'{ident}: mode must be auto or manual')
            if item.get('mode') == 'manual' and not item.get('why'):
                found.append(f'{ident}: a manual item says why')
            if '{{' in route(item)[1]:
                found.append(f'{ident}: the path carries a value, so "route" must give the registered address')
            for field in ('uses', 'later'):
                value = item.get(field, [])
                if not isinstance(value, list) or not set(value) <= names:
                    found.append(f'{ident}: {field} lists services from services.json')
            status = item.get('expect', {}).get('status', [200])
            if not isinstance(status, list) or not all(isinstance(s, int) for s in status):
                found.append(f'{ident}: expect.status is a list of numbers')
    for s in outside:
        for ident in s.get('unset', []):
            if ident not in seen:
                found.append(f'service {s["id"]}: unset names an item that is not in the catalog: {ident}')
    return found


def install(portal):
    @portal.app.get('/api-test')
    def page():
        if not enabled():
            raise HTTPException(404)
        return FileResponse(portal.WEB / 'tools/api_test.html', headers={'X-Robots-Tag': 'noindex', 'Cache-Control': 'no-store'})

    @portal.app.get('/api/api-test/catalog')
    def groups(request: Request):
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not allowed(db, uid):
                raise HTTPException(404)
        return dict(groups=catalog(), services=services(), login=os.getenv('CALLHARU_API_TEST_LOGIN') or 'admin')

    @portal.app.post('/api/api-test/sms')
    def sms(request: Request, data: dict):
        """One text to a number the server's CG_SMS_ALLOW names. Neither is written to the log."""
        global sms_sent
        from app.messages import store_sms
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not allowed(db, uid):
                raise HTTPException(404)
        to = data.get('to')
        if not isinstance(to, str) or not re.fullmatch(r'01\d{8,9}', store_sms.digits(to)):
            raise HTTPException(422, '받는 휴대전화 번호를 숫자로 넣어 주세요.')
        to = store_sms.digits(to)
        text = data.get('text', SMS_TEXT)
        if not isinstance(text, str) or not text.strip() or len(text) > SMS_LENGTH:
            raise HTTPException(422, f'보낼 내용(text)을 1자에서 {SMS_LENGTH}자 사이로 넣어 주세요.')
        text = text.strip()
        permitted = [store_sms.digits(n) for n in store_sms.env('SMS_ALLOW').split(',') if store_sms.digits(n)]
        if not permitted:
            raise HTTPException(503, '서버에 받는 번호 허용 목록(CG_SMS_ALLOW)이 없어 보내지 않았습니다.')
        if to not in permitted:
            raise HTTPException(422, '허용 목록(CG_SMS_ALLOW)에 없는 번호라 보내지 않았습니다.')
        with sms_lock:
            if sms_sent >= SMS_RUNS:
                raise HTTPException(503, f'테스트 문자는 서버를 다시 켤 때까지 {SMS_RUNS}건만 보냅니다.')
            sms_sent += 1          # counted before sending: a message of unknown fate may have gone out
        provider = store_sms.env('SMS_PROVIDER').lower() or 'kat'
        try:
            ident = store_sms.send(to, text)
        except store_sms.Rejected as refused:
            with sms_lock:
                sms_sent -= 1
            raise HTTPException(503, f'보내지 않았습니다: {refused}') from None
        except store_sms.Temporary:
            with sms_lock:
                sms_sent -= 1
            raise HTTPException(503, '문자 서비스에 연결하지 못해 보내지 않았습니다. 잠시 후 다시 해 보세요.') from None
        except Exception as error:
            log.warning('Test message of unknown fate: %s', type(error).__name__)
            raise HTTPException(502, '보냈는지 알 수 없습니다. 다시 누르기 전에 문자가 왔는지 확인하세요.') from None
        return dict(provider=provider, id=ident, text=text)

    from app.tools import kat_test, resend_test
    kat_test.install(portal, allowed)
    resend_test.install(portal, allowed)
