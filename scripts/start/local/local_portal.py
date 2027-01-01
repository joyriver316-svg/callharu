"""Loopback portal with isolated development MariaDB data and remote speech."""
import base64
import json
import os
from pathlib import Path
import sys
import threading
import time

root = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(root), str(Path(__file__).resolve().parent), str(root / '.home')]
for name in list(os.environ):
    if name.startswith(('CG_', 'OPENAI_', 'NAVER_', 'ANTHROPIC_', 'SOLAPI_', 'SMTP_', 'AWS_', 'LLAMA_')):
        os.environ.pop(name)
os.environ['CALLHARU_DEV_VOICE']='1'
from fastapi import HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, Response
from shared.config import env_badge
from shared.db import sqlstore
import dev_maria
# Fail closed even for modules imported before the app starts.
dev_maria.enable()
os.environ.setdefault('CALLHARU_API_TEST','1')   # a developer's machine: the API test page is on
from app import callharu_portal as p
from admin.policies import policy_center
from model_link import link, api as model_api
from cryptography.fernet import Fernet
from local_service import local_service, configure_phone
import local_vectors
from local_speech import spoken as spoken_korean
import dev_desk
import local_shop
import dev_outbound
from dev_gateway import unified

headers = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
           'Referrer-Policy':'no-referrer',
           'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'"}

marker = 'Callharu local development | MariaDB callharu_dev | remote speech'
stop = root/'.home/stop.flag'


directory = root / 'data' / 'development'
p.DB = directory / 'callharu-beta.sqlite'
p.ADMIN = policy_center.DB = directory / 'policy_center.sqlite'


def prepare():
    # Never bootstrap, migrate, or clean a DB from this launcher.
    cfg = dev_maria.config()
    if p.HOST or cfg['database'] != 'callharu_dev' or any(
            sqlstore.target(path) != dict(cfg,prefix=prefix)
            for path,prefix in [(p.DB,'portal_'),(p.ADMIN,'admin_'),(policy_center.DB,'admin_')]):
        raise RuntimeError('Expected the dedicated development database')
    import pymysql
    with pymysql.connect(**cfg,connect_timeout=4) as db:
        with db.cursor() as cur:
            cur.execute('START TRANSACTION READ ONLY')
            cur.execute('SELECT DATABASE(),SUBSTRING_INDEX(CURRENT_USER(),"@",1),@@hostname')
            if cur.fetchone()!=('callharu_dev','callharu_dev','deaf0ef3b947'):
                raise RuntimeError('Unexpected database identity')
            for table in ('portal_businesses','portal_shop_data','portal_store_contacts','admin_accounts'):
                cur.execute(f'SELECT 1 FROM {table} LIMIT 0')
        db.rollback()
    key = (root/'.home/dev-booking.key').read_bytes()
    Fernet(key)
    os.environ['CALLHARU_BOOKING_KEY'] = key.decode('ascii')
    os.environ['CALLHARU_BOOKING_RETENTION_DAYS'] = '30'
    # KAT Cloud and Resend for the API test page only (app/tools/kat_test.py, app/tools/resend_test.py). The file is this PC's own and is not committed.
    kat = root/'.home/kat-test.env'
    if kat.exists():
        for line in kat.read_text('utf-8').splitlines():
            name, _, value = line.strip().partition('=')
            if name in ('CG_KAT_API_KEY', 'CG_KAT_SENDER', 'CG_KAT_GROUP', 'CG_KAT_STREAM_URL', 'CG_CALL_ALLOW', 'CG_SMS_ALLOW',
                        'CG_RESEND_API_KEY', 'CG_RESEND_FROM', 'CG_MAIL_ALLOW', 'CALLHARU_KAKAO_LOCAL_KEY',
                        'SILICONFLOW_API_KEY', 'OPENAI_API_KEY', 'NAVER_CLOVA_CLIENT_ID', 'NAVER_CLOVA_CLIENT_SECRET') and value.strip():   # the last one: the trial call's answers (core/calls/callback.py)
                os.environ[name] = value.strip()


def remote(path, payload):
    # No browser headers, session identifiers or user documents cross this boundary.
    if path not in ('/api/listen','/api/speak') or payload.get('personal') is not False:
        raise RuntimeError('Invalid speech request')
    try:
        op='listen' if path=='/api/listen' else 'demo'
        return json.loads(link.call(dict(op=op,**payload)))
    except model_api.InvalidSpeech as exc:
        raise HTTPException(422,'음성이나 질문을 다시 확인해 주세요.') from exc
    except (RuntimeError,ValueError) as exc:
        raise HTTPException(503,'개발 음성 모델 연결을 확인해 주세요.') from exc


def agreement(a,b,sector):
    """Accept punctuation and equivalent polite endings only on the soft ASR path."""
    import local_experience as exp
    import re
    def clean(s):
        return re.sub(r'[\s,，.?!？。]+','',s)
    if not a or not b:
        return False
    if ''.join(a.split()).rstrip('?.!')==''.join(b.split()).rstrip('?.!'):
        return True
    if re.search(r'\d|(?:한|두|세|네|몇)(?:명|시|분|개|대|박)|불가|안돼|말고|취소|변경|예약|금액|환불|가격|결제|비용|아니|주문|전화번호|비밀번호|없|않|못|접수|신청',clean(a)+clean(b)):
        return False
    def canonical(t):
        return exp.meaning(clean(exp.transcript(t,sector)))
    return len(clean(a))>=7 and canonical(a)==canonical(b)


def recognize(data, terms=()):
    try:
        pcm = base64.b64decode(data.get('pcm',''), validate=True)
    except (ValueError, TypeError):
        raise HTTPException(422,'음성 형식을 확인해 주세요.')
    if not 6400 <= len(pcm) <= 384000 or len(pcm)%2:
        raise HTTPException(422,'0.2~12초 동안 말해 주세요.')
    result = remote('/api/listen', {'personal':False, 'sector':p.sector(data),
        'pcm':base64.b64encode(pcm).decode(), 'verify':data.get('verify') is True,
        'dictating':data.get('dictating') is True})
    text = result.get('text')
    if not isinstance(text,str) or not text.strip():
        raise HTTPException(422,'다시 말씀해 주세요.')
    reason=result.get('reason','')
    alternate=''
    # Use a third alignment only for soft disagreement. Never override
    # warnings about numbers, conditions or transactional requests.
    if (data.get('verify') is True and data.get('dictating') is True
            and reason=='일부 단어가 다르게 들렸어요.' and len(pcm)<=380800):
        try:
            probe=remote('/api/listen',dict(personal=False,sector=p.sector(data),
                         pcm=base64.b64encode(bytes(3200)+pcm).decode(),verify=False,dictating=True))
            if not probe.get('reason') and isinstance(probe.get('text'),str):
                alternate=probe['text'][:160]
            if not probe.get('reason') and agreement(text,str(probe.get('text','')),p.sector(data)):
                reason=''
        except HTTPException:
            pass
    return {'text':text[:500 if data.get('dictating') else 160], 'reason':reason, 'alternate':alternate}


class ServerSpeech(p.Speech):
    def _complete(self, payload):
        return link.complete(payload)

    def pick(self, rules, question, task):
        # Only resolve unambiguous, ordinary store questions after the standard guards.
        import re
        q = re.sub(r'[\s?？.!]', '', question)
        topics = ()
        if re.fullmatch(r'(?:매장|가게)?(?:몇시(?:에|부터|까지)?(?:문을?)?(?:열|닫|해|하|시작|영업|오픈|마감)|언제(?:문을?)?(?:열|닫|오픈|마감))(?:해요|해|어요|나요|시나요|세요|요|하나요|이에요|인가요)?', q):
            topics = ('영업시간',)
        elif re.fullmatch(r'(?:정기)?(?:쉬는날|휴무일?)(?:은|이|가)?(?:언제|무슨요일)(?:예요|에요|이에요|인가요|죠)?', q):
            topics = ('휴무일',)
        elif re.fullmatch(r'어떻게예약(?:해요|하나요|하면되나요)|예약은?어떻게(?:해요|하나요|하면되나요)', q):
            topics = ('예약 방법',)
        elif re.fullmatch(r'(?:남자|여자|남성|여성)?(?:커트|컷트|염색|펌)(?:는|가|은|이)?(?:가격|비용)?(?:이|은)?얼마(?:예요|에요|인가요|죠)?', q):
            topics = ('서비스 가격', '시술 가격', '가격')
            service = next(s for s in ('커트','컷트','염색','펌') if s in q)
            audience = next((s for s in ('남자','여자','남성','여성') if s in q), '')
            rules = [(t, a) for t, a in rules if service in a and audience in a]
        hits = [row for row in rules if row[0] in topics]
        return hits[0] if len(hits) == 1 else None

    def personal_reply(self, query, result, voice, speed, spoken):
        settings=result.get('devStyle',{})
        answer=result['answer']
        if not result['review']:
            answer=dev_desk.style_reply(answer,settings)
        if not link.ready():
            return answer, '', dict(voiceAvailable=False, notice='서버 모델 미연결 · 등록 자료로만 답변했습니다.')
        notice = ''
        if not result['review']:
            # Constrain every factual clause to the locally selected evidence.
            variants = [answer] if settings.get('tone','기본')!='기본' else [answer, '문의하신 내용에 대해 안내드립니다. '+answer,
                        '네, 안내드리겠습니다. '+answer, '등록된 안내에 따르면 다음과 같습니다. '+answer]
            grammar = 'root ::= ' + ' | '.join(json.dumps(s, ensure_ascii=False) for s in variants)
            try:
                reply = self._complete(dict(messages=[
                    dict(role='system',content='질문에 맞게 간결하고 정중하게 답하세요. 근거는 그대로 유지하세요.'),
                    dict(role='user',content=json.dumps(dict(질문=query, 근거=answer),ensure_ascii=False))],
                    grammar=grammar, temperature=0, max_tokens=384))
                if reply not in variants:
                    raise RuntimeError('Answer failed evidence check')
                answer = reply
            except RuntimeError:
                notice = '생성 답변을 사용할 수 없어 등록 자료를 그대로 표시합니다.'
        audio = ''
        if spoken:
            try:
                audio = link.audio(spoken_korean(answer), voice, speed)
            except RuntimeError:
                notice = (notice+' 서버 음성을 사용할 수 없어 글로 답변합니다.').strip()
        return answer, audio, dict(voiceAvailable=link.ready(), notice=notice)

    def listen(self, pcm, kind):
        return recognize({'sector':kind if kind in p.EXAMPLES else 'CS 콜센터',
                          'pcm':base64.b64encode(pcm[:384000]).decode()})['text']

    def audio(self, text, voice, speed):
        try:
            return link.audio(spoken_korean(text), voice, speed)
        except RuntimeError as exc:
            raise HTTPException(503,'개인 상담용 서버 음성 연결을 확인해 주세요.') from exc

    def public_demo(self, data):
        result = remote('/api/speak', {'personal':False, 'sector':p.sector(data),
                        'question':p.field(data,'question',160)})
        if not result.get('answer') or not result.get('audio'):
            raise HTTPException(503,'서버에서 음성 답변을 받지 못했습니다.')
        return {k:result[k] for k in ('answer','audio','topic','review','source') if k in result}


p.speech = ServerSpeech()
p.recognize = recognize
p.semantic_search.encoder = lambda: None
p.LOCAL_BOOKING_TEST = True
# The text test of the trial call works here. A call does not: KAT would connect it to the
# development server, which does not hold the conversation this process started.
p.callback.CALLS = False
p.COOKIE = 'callharu_dev_8030'
p.MONTHLY_OFFLINE = True
# Match the shop API bundled with each portal without relaying customer data.
if (root/'app/shop_service.py').is_file():
    from app import shop_service
    shop_service.install(p)
else:
    dev_desk.install(p,link)
    dev_outbound.install(p)
    local_shop.install(p, directory)


@p.app.middleware('http')
async def development(request, call_next):
    path = request.url.path
    if request.headers.get('x-callharu-mode') == 'shared':
        return JSONResponse({'detail':'매장 화면이 변경되었습니다. 새로고침하세요.'},409)
    if path == '/__models':
        return JSONResponse(dict(connected=link.ready(),state=link.state,transport=link.state if link.state in ('private','https') else 'ssh' if link.ready() else None),headers=headers)
    if path == '/__home':
        return PlainTextResponse(marker,headers=headers)
    if path == '/app' and request.method == 'GET':
        html = (p.WEB/'index.html').read_text('utf8')
        voice = 'on' if link.ready() else 'off'
        html = html.replace('<html lang="ko">',f'<html lang="ko" data-login="/login" data-store-booking="local" data-voice="{voice}">')   # data-login: as the portal's own /app
        return HTMLResponse(html,headers=headers)
    if path == '/portal/studio.js' and not link.ready():
        js = (p.WEB/'studio.js').read_text('utf8')
        js = js.replace('마이크로 질문하면 음성으로 답합니다.', '마이크로 질문하면 서버에서 인식하고 텍스트로 답합니다.')
        js = js.replace('마이크를 누르고 질문하세요. 입력한 질문에도 음성으로 답합니다.', '음성은 서버에서 인식하며 답변은 텍스트로 표시됩니다.')
        js = js.replace('답변과 음성을 준비하고 있습니다.', '등록한 자료를 확인하고 있습니다.')
        return Response(js,media_type='text/javascript',headers=headers)
    if (path.startswith(('/api/leads','/api/desk','/api/apply','/api/appointment','/api/lead-'))
            and request.method != 'GET' and path not in ('/api/desk/login','/api/desk/logout')):
        return JSONResponse({'detail':'개발 환경에서는 실제 발송과 신청 처리를 사용할 수 없습니다.'},403)
    return await call_next(request)


app = env_badge.wrap(unified(local_service(p, root)), 'local')   # this is a developer's own machine


def run():
    import uvicorn
    dev_maria.ensure_server()
    dev_maria.enable()
    prepare()
    if '--check-db' in sys.argv or '--prepare' in sys.argv:
        print('Development MariaDB ready')
        sys.exit(0)
    configure_phone(root)
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8030,proxy_headers=False,
                                        access_log=False,lifespan='off'))
    def keep_connection():
        while not server.should_exit:
            time.sleep(10)
            try:
                dev_maria.ensure_server()
            except Exception:
                print('Development DB offline, reconnecting')
    if not dev_maria.PRIVATE:
        threading.Thread(target=keep_connection,daemon=True).start()
    def watch():
        while not stop.exists():
            time.sleep(.3)
        server.should_exit=True
    stop.unlink(missing_ok=True)
    threading.Thread(target=watch,daemon=True).start()
    threading.Thread(target=link.watch,daemon=True).start()
    threading.Thread(target=local_vectors.encoder,daemon=True).start()
    # No outbound notification worker in development.
    server.run()


if __name__ == '__main__':
    run()
