"""KAT Cloud reached with the server's API key, for the API test page only.

docs/callharu-api-test/external.md, section 19. The page never holds the key: these addresses add
it. Reading addresses cost nothing. One places a real call, to a number CG_CALL_ALLOW names, a few
times a run of the server, and KAT then opens the server's own phone stream (CG_KAT_STREAM_URL).
Phone numbers are answered with the middle hidden, and neither a number nor the key is logged.
"""
import http.client
import json
import logging
import re
import threading
import uuid

from fastapi import HTTPException, Request

from app.messages import store_sms

log = logging.getLogger(__name__)
HOST = 'api.katcloud.kr'
CALL_RUNS = 3         # test calls one run of the server may place
CALL_SECONDS = 30     # KAT hangs up this long after the answer
lock = threading.Lock()
placed = 0
group_id = None


def hidden(number):
    number = str(number or '')
    return number[:3] + '****' + number[-4:] if len(number) > 7 else number


def ask(method, path, body=None, headers=None):
    """One request with the key. 503 when nothing was sent; 502 when KAT answered something else."""
    key = store_sms.env('KAT_API_KEY')
    if not key:
        raise HTTPException(503, '서버에 KAT 키(CG_KAT_API_KEY)가 없습니다.')
    conn = http.client.HTTPSConnection(HOST, timeout=10)
    try:
        try:
            conn.connect()
        except OSError:
            raise HTTPException(503, 'KAT Cloud에 연결하지 못했습니다.') from None
        send = dict(headers or {}, **{'x-api-key': key})
        if body is not None:
            send['Content-Type'] = 'application/json'
        conn.request(method, path, None if body is None else json.dumps(body).encode(), send)
        response = conn.getresponse()
        status, raw = response.status, response.read()
    except OSError:
        raise HTTPException(502, 'KAT Cloud가 답하지 않았습니다. 요청이 닿았는지 알 수 없습니다.') from None
    finally:
        conn.close()
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        data = None
    if 200 <= status < 300:      # KAT wraps what it answers: {code, message, result}
        return data['result'] if isinstance(data, dict) and 'result' in data else data
    code = ''
    if isinstance(data, dict):
        code = str(data.get('code') or data.get('errorCode') or '')
    log.warning('KAT %s answered HTTP %s %s', path.split('?')[0].rsplit('/', 1)[-1], status, code)
    if status == 401:
        raise HTTPException(503, f'KAT Cloud가 키를 받아들이지 않았습니다. {code}'.strip())
    raise HTTPException(502, f'KAT Cloud가 HTTP {status}로 답했습니다. {code}'.strip())


def group():
    """The project the key belongs to: CG_KAT_GROUP, or the first one KAT names for the key."""
    global group_id
    named = store_sms.env('KAT_GROUP')
    if named.isdigit():
        return int(named)
    if group_id is None:
        groups = (ask('GET', '/auth-check') or {}).get('groupIdList') or []
        if not groups:
            raise HTTPException(502, 'KAT 키에 연결된 프로젝트가 없습니다.')
        group_id = groups[0]
    return group_id


def allow_list():
    return [store_sms.digits(n) for n in store_sms.env('CALL_ALLOW').split(',') if store_sms.digits(n)]


def install(portal, allowed):
    def guard(request):
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not allowed(db, uid):
                raise HTTPException(404)

    @portal.app.get('/api/api-test/kat/key')
    def key(request: Request):
        guard(request)
        data = ask('GET', '/auth-check') or {}
        return dict(name=data.get('name'), groups=len(data.get('groupIdList') or []))

    @portal.app.get('/api/api-test/kat/numbers')
    def numbers(request: Request):
        guard(request)
        rows = ask('GET', f'/group/{group()}/channel') or []
        return dict(count=len(rows), numbers=[dict(number=hidden(r.get('phoneNumber')), name=r.get('displayName'),
                                                   primary=bool(r.get('isPrimary'))) for r in rows])

    @portal.app.get('/api/api-test/kat/routing')
    def routing(request: Request):
        """How KAT hands a call to the server's number over: WEBSOCKET (media stream), SIP, and so on."""
        guard(request)
        number = store_sms.digits(store_sms.env('KAT_SENDER'))
        if not re.fullmatch(r'\d{8,12}', number):
            raise HTTPException(503, '서버에 전화번호(CG_KAT_SENDER)가 없습니다.')
        data = ask('GET', f'/group/{group()}/numbers/{number}/routing') or {}
        stream = data.get('stream') or {}
        host = re.sub(r'^wss?://([^/]+).*$', r'\1', str(stream.get('streamUrl') or ''))
        return dict(number=hidden(number), mode=data.get('mode'), streamHost=host or None,
                    codec=stream.get('codec'), sipTrunk=bool(data.get('sipTrunk')))

    @portal.app.get('/api/api-test/kat/calls')
    def calls(request: Request):
        guard(request)
        data = ask('GET', f'/call-history?groupId={group()}&limit=5') or {}
        rows = data.get('data') or []
        return dict(total=data.get('total'), calls=[dict(
            caller=hidden(r.get('fromNumber')), callee=hidden(r.get('toNumber')), inbound=r.get('isInbound'),
            status=r.get('status'), seconds=r.get('duration'), at=r.get('createdAt')) for r in rows])

    @portal.app.get('/api/api-test/kat/credit')
    def credit(request: Request):
        guard(request)
        data = ask('GET', '/payment/credit/summary') or {}
        return dict(balance=data.get('creditBalance'), status=data.get('billingStatus'))

    @portal.app.get('/api/api-test/kat/messages/{chat_id}')
    def message(chat_id: str, request: Request):
        guard(request)
        if not re.fullmatch(r'[0-9A-Za-z]{8,64}', chat_id):
            raise HTTPException(422, '문자 발송 테스트가 돌려준 메시지 번호를 넣어 주세요.')
        data = ask('GET', '/message/send-result/' + chat_id) or {}
        code = data.get('resultStatus')
        return dict(sendStatus=data.get('sendStatus'), type=data.get('chatType'), resultStatus=code,
                    resultMessage=data.get('resultMessage'), delivered=code in ('4100', '6600'))

    @portal.app.post('/api/api-test/kat/call')
    def call(request: Request, data: dict):
        """A real call to a number CG_CALL_ALLOW names. KAT bridges it to the server's phone stream."""
        global placed
        guard(request)
        to = data.get('to')
        if not isinstance(to, str) or not re.fullmatch(r'0\d{8,10}', store_sms.digits(to)):
            raise HTTPException(422, '받는 전화번호를 숫자로 넣어 주세요.')
        to = store_sms.digits(to)
        permitted = allow_list()
        if not permitted:
            raise HTTPException(503, '서버에 받는 번호 허용 목록(CG_CALL_ALLOW)이 없어 걸지 않았습니다.')
        if to not in permitted:
            raise HTTPException(422, '허용 목록(CG_CALL_ALLOW)에 없는 번호라 걸지 않았습니다.')
        caller, stream = store_sms.digits(store_sms.env('KAT_SENDER')), store_sms.env('KAT_STREAM_URL')
        if not re.fullmatch(r'\d{8,12}', caller) or not stream.startswith('wss://'):
            raise HTTPException(503, '서버에 거는 번호(CG_KAT_SENDER)나 통화 연결 주소(CG_KAT_STREAM_URL)가 없어 걸지 않았습니다.')
        with lock:
            if placed >= CALL_RUNS:
                raise HTTPException(503, f'테스트 전화는 서버를 다시 켤 때까지 {CALL_RUNS}번만 겁니다.')
            placed += 1        # counted before asking: a call of unknown fate may have been placed
        try:
            answer = ask('POST', f'/group/{group()}/media-stream/calls',
                         {'from': caller, 'to': to, 'streamUrl': stream, 'timeLimit': CALL_SECONDS,
                          'metadata': {'purpose': 'api-test'}}, {'Idempotency-Key': uuid.uuid4().hex}) or {}
        except HTTPException as error:
            if error.status_code == 503:     # nothing was sent
                with lock:
                    placed -= 1
            raise
        return dict(callId=answer.get('callId'), status=answer.get('status'), seconds=CALL_SECONDS)

    def one(call_id):
        if not re.fullmatch(r'[0-9A-Fa-f-]{8,64}', call_id):
            raise HTTPException(422, '전화 걸기 테스트가 돌려준 통화 번호를 넣어 주세요.')
        return f'/group/{group()}/media-stream/calls/{call_id}'

    @portal.app.get('/api/api-test/kat/call/{call_id}')
    def status(call_id: str, request: Request):
        guard(request)
        data = ask('GET', one(call_id)) or {}
        return dict(status=data.get('status'), reason=data.get('reason'), seconds=data.get('durationSeconds'))

    @portal.app.post('/api/api-test/kat/call/{call_id}/end')
    def end(call_id: str, request: Request):
        guard(request)
        data = ask('POST', one(call_id) + '/termination') or {}
        return dict(status=data.get('status') or 'requested')
