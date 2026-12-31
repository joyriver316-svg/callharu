"""One e-mail through Resend, for the API test page only. docs/callharu-api-test/external.md, section 20.

The page never holds the key: the server adds it. A message goes to an address CG_MAIL_ALLOW names,
or to any address when that list is empty, a few times a run of the server. Neither the address nor the text is written to the log.
"""
import http.client
import json
import logging
import re
import threading

from fastapi import HTTPException, Request

from app.messages import store_sms

log = logging.getLogger(__name__)
HOST = 'api.resend.com'
SENDER = '콜하루 <noreply@callharu.kr>'
SUBJECT = '[콜하루 테스트] 이메일 연결 확인'
TEXT = '콜하루 API 테스트 화면에서 보낸 이메일입니다.'
RUNS = 5              # test messages one run of the server may send
lock = threading.Lock()
sent = 0


def ask(method, path, body=None):
    """One request with the key. 503 when nothing was sent; 502 when its fate is not known or Resend refused."""
    key = store_sms.env('RESEND_API_KEY')
    if not key:
        raise HTTPException(503, '서버에 Resend 키(CG_RESEND_API_KEY)가 없습니다.')
    conn = http.client.HTTPSConnection(HOST, timeout=10)
    try:
        try:
            conn.connect()
        except OSError:
            raise HTTPException(503, 'Resend에 연결하지 못했습니다.') from None
        # Resend turns away a request that names no client program.
        headers = {'Authorization': 'Bearer ' + key, 'User-Agent': 'api-test/1.0', 'Content-Type': 'application/json'}
        conn.request(method, path, None if body is None else json.dumps(body).encode(), headers)
        response = conn.getresponse()
        status, raw = response.status, response.read()
    except OSError:
        raise HTTPException(502, 'Resend가 답하지 않았습니다. 보냈는지 알 수 없습니다.') from None
    finally:
        conn.close()
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    if 200 <= status < 300:
        return data
    name = str(data.get('name') or '') if isinstance(data, dict) else ''
    log.warning('Resend answered HTTP %s %s', status, name)
    if name == 'restricted_api_key':     # a key made for sending only cannot read a message back
        raise HTTPException(503, '이 Resend 키는 보내기만 할 수 있어 결과를 읽지 못합니다.')
    if status in (401, 403):
        raise HTTPException(503, f'Resend가 키나 보내는 주소를 받아들이지 않았습니다. {name}'.strip())
    if status == 429:
        raise HTTPException(503, 'Resend가 잠시 뒤에 다시 하라고 답했습니다.')
    raise HTTPException(502, f'Resend가 HTTP {status}로 답했습니다. {name}'.strip())


def install(portal, allowed):
    def guard(request):
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not allowed(db, uid):
                raise HTTPException(404)

    @portal.app.post('/api/api-test/email')
    def email(request: Request, data: dict):
        global sent
        guard(request)
        to = data.get('to')
        if not isinstance(to, str) or not re.fullmatch(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+', to.strip()):
            raise HTTPException(422, '받는 이메일 주소를 넣어 주세요.')
        to = to.strip().lower()
        subject, text = data.get('subject', SUBJECT), data.get('text', TEXT)
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 100 or '\n' in subject or '\r' in subject:
            raise HTTPException(422, '제목(subject)을 1자에서 100자 사이 한 줄로 넣어 주세요.')
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise HTTPException(422, '보낼 내용(text)을 1자에서 2000자 사이로 넣어 주세요.')
        permitted = [a.strip().lower() for a in store_sms.env('MAIL_ALLOW').split(',') if a.strip()]
        if permitted and to not in permitted:     # no list: any address, still only a few a run
            raise HTTPException(422, '허용 목록(CG_MAIL_ALLOW)에 없는 주소라 보내지 않았습니다.')
        with lock:
            if sent >= RUNS:
                raise HTTPException(503, f'테스트 이메일은 서버를 다시 켤 때까지 {RUNS}통만 보냅니다.')
            sent += 1          # counted before sending: a message of unknown fate may have gone out
        try:
            answer = ask('POST', '/emails', {'from': store_sms.env('RESEND_FROM') or SENDER, 'to': [to],
                                             'subject': subject.strip(), 'text': text.strip()})
        except HTTPException as error:
            if error.status_code == 503:     # nothing was sent
                with lock:
                    sent -= 1
            raise
        return dict(provider='resend', id=answer.get('id'))

    @portal.app.get('/api/api-test/email/{mail_id}')
    def result(mail_id: str, request: Request):
        guard(request)
        if not re.fullmatch(r'[0-9A-Fa-f-]{8,64}', mail_id):
            raise HTTPException(422, '이메일 발송 테스트가 돌려준 메일 번호를 넣어 주세요.')
        data = ask('GET', '/emails/' + mail_id)
        event = data.get('last_event')
        return dict(event=event, delivered=event == 'delivered', at=data.get('created_at'))
