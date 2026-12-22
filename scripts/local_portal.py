"""Loopback development portal. Its data is the server's MariaDB (shared/sqlstore.py), its models the server's."""
import base64
from contextlib import contextmanager
import socket
import subprocess
import http.client
import json
import os
from pathlib import Path
import sys
import threading
import time

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / 'scripts'), str(root / '.home')]
for name in list(os.environ):
    if not name.startswith('CG_DB_') and name.startswith(('CG_', 'OPENAI_', 'NAVER_', 'ANTHROPIC_', 'SOLAPI_', 'SMTP_', 'AWS_', 'LLAMA_')):
        os.environ.pop(name)
from fastapi import HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, Response
from portal import answerly_portal as p
from shared import sqlstore
from model_link import link
import dev_desk
import dev_outbound
from shared_portal import upstream, headers

marker = 'Answerly local development | MariaDB 175.126.146.186 | remote speech'
stop = root/'.home/stop.flag'


def prepare():
    # The portal's own tables, the ones the server uses. The staff accounts stay out of reach here:
    # a path outside data/ that is never created.
    p.ADMIN = root/'data/development/disabled-admin.sqlite'
    cfg = sqlstore.target(p.DB)
    if not cfg or sqlstore.target(p.ADMIN) or p.HOST:
        raise RuntimeError('The development portal must use the MariaDB database on the server')
    if not cfg['password']:
        raise RuntimeError('No database password: put CG_DB_PASSWORD=... in '+str(root/'.env'))
    try:
        with p.database() as db:
            db.executescript(p.SCHEMA + p.lead_alerts.SCHEMA)
            p.studio_history.migrate(db)
            p.lead_alerts.lead_receipts.migrate(db)
    except p.sqlite3.Error as exc:
        raise RuntimeError(f"MariaDB {cfg['host']}:{cfg['port']} ({cfg['database']}) refused: {exc}") from exc


def remote(path, payload):
    # No browser headers, session identifiers or user documents cross this boundary.
    if path not in ('/api/listen','/api/speak') or payload.get('personal') is not False:
        raise RuntimeError('Invalid speech request')
    try:
        code, mime, raw, _ = upstream(path, 'POST', json.dumps(payload).encode(), '')
        if code == 422:
            raise HTTPException(422, '음성이나 질문을 다시 확인해 주세요.')
        if code != 200 or 'application/json' not in mime:
            raise ValueError('Speech service unavailable')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise HTTPException(503, '서버 음성 서비스에 연결할 수 없습니다. 채팅으로 입력해 주세요.') from exc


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
    return {'text':text[:500 if data.get('dictating') else 160], 'reason':result.get('reason','')}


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
            topics = ('시술 가격', '가격')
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
                audio = link.audio(answer, voice, speed)
            except RuntimeError:
                notice = (notice+' 서버 음성을 사용할 수 없어 글로 답변합니다.').strip()
        return answer, audio, dict(voiceAvailable=link.ready(), notice=notice)

    def listen(self, pcm, kind):
        return recognize({'sector':kind if kind in p.EXAMPLES else 'CS 콜센터',
                          'pcm':base64.b64encode(pcm[:384000]).decode()})['text']

    def audio(self, text, voice, speed):
        try:
            return link.audio(text, voice, speed)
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
p.COOKIE = 'answerly_local_dev_8030'
p.MONTHLY_OFFLINE = True
app = p.app
dev_desk.install(p,link)
dev_outbound.install(p)


@app.middleware('http')
async def development(request, call_next):
    path = request.url.path
    if request.headers.get('host') != '127.0.0.1:8030' or request.headers.get('origin','http://127.0.0.1:8030') != 'http://127.0.0.1:8030':
        return PlainTextResponse('Invalid origin',403)
    if request.headers.get('x-answerly-mode') == 'shared':
        return JSONResponse({'detail':'서버 DB 화면으로 전환했습니다. 새로고침하세요.'},409)
    if path == '/__models':
        return JSONResponse(dict(connected=link.ready(),state=link.state,transport='https' if link.state=='https' else 'ssh' if link.ready() else None),headers=headers)
    if path == '/__home':
        return PlainTextResponse(marker,headers=headers)
    if path in ('/', '/portal', '/app') and request.method == 'GET':
        html = (p.WEB/'index.html').read_text('utf8').replace('<title>','<title>[서버 DB] ')
        html=html.replace('<script src="/portal/work.js"', '<link rel="stylesheet" href="/portal/dev_desk.css"><link rel="stylesheet" href="/portal/dev_outbound.css"><script defer src="/portal/dev_outbound.js"></script><script defer src="/portal/dev_desk.js"></script><script src="/portal/work.js"')
        html = html.replace('</svg>Answerly','</svg>Answerly · 서버 DB')
        ready = link.ready()
        html = html.replace('<html lang="ko">','<html lang="ko" data-voice="'+('on' if ready else 'off')+'">')
        mode = '서버 모델 연결됨' if ready else '채팅 가능 · 음성 답변 미연결'
        html = html.replace('</header>','</header><details id="ownerDevNote"><summary>개발용 · '+mode+'</summary><p>자료는 서버 DB(175.126.146.186)에 저장되며 운영 포털과 같은 자료입니다. 마이크 입력은 서버로 전송됩니다. 모의 발신과 예약 연습에는 실제 전화나 문자가 발송되지 않습니다.</p></details>')
        return HTMLResponse(html,headers=headers)
    if path in ('/portal/dev_desk.js','/portal/dev_desk.css','/portal/dev_outbound.js','/portal/dev_outbound.css'):
        content=(p.WEB/path.split('/')[-1]).read_text('utf-8-sig')
        return Response(content,media_type='text/css' if path.endswith('.css') else 'text/javascript',headers=headers)
    if path == '/portal/studio.js' and not link.ready():
        js = (p.WEB/'studio.js').read_text('utf8')
        js = js.replace('마이크로 질문하면 음성으로 답합니다.', '마이크로 질문하면 서버에서 인식하고 텍스트로 답합니다.')
        js = js.replace('마이크를 누르고 질문하세요. 입력한 질문에도 음성으로 답합니다.', '음성은 서버에서 인식하며 답변은 텍스트로 표시됩니다.')
        js = js.replace('답변과 음성을 준비하고 있습니다.', '등록한 자료를 확인하고 있습니다.')
        return Response(js,media_type='text/javascript',headers=headers)
    if path.startswith(('/api/leads','/api/desk','/api/apply','/api/appointment','/api/lead-', '/leads')):
        return JSONResponse({'detail':'개발 환경에서는 실제 발송과 신청 처리를 사용할 수 없습니다.'},403)
    return await call_next(request)


@contextmanager
def database_tunnel():
    cfg = sqlstore.settings()
    if os.name != 'nt' or (cfg['host'], cfg['port']) != (sqlstore.SERVER, 3306):
        yield None
        return

    # Give this portal its own loopback port. Never reuse another process's listener.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    ssh = Path(os.environ['SystemRoot']) / 'System32/OpenSSH/ssh.exe'
    args = [str(ssh), '-N', '-T', '-i', str(Path.home()/'.ssh/id_rsa'),
            '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
            '-o', 'UserKnownHostsFile=.home/answerly_known_hosts',
            '-o', 'StrictHostKeyChecking=yes', '-o', 'HostKeyAlgorithms=ssh-ed25519',
            '-o', 'ExitOnForwardFailure=yes', '-o', 'ConnectTimeout=10',
            '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
            '-L', f'127.0.0.1:{port}:127.0.0.1:3306', f'knowlearn@{sqlstore.SERVER}']
    with subprocess.Popen(args, cwd=root, stdin=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as tunnel:
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if tunnel.poll() is not None:
                    raise RuntimeError('DB SSH failed. Check id_rsa and .home/answerly_known_hosts.')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=1) as db:
                        if db.makefile('rb').read(5)[4:] == b'\x0a' and tunnel.poll() is None:
                            break
                except OSError:
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError('Timed out waiting for MariaDB over SSH.')
            os.environ.update(CG_DB_HOST='127.0.0.1', CG_DB_PORT=str(port))
            print(f'MariaDB SSH tunnel ready on 127.0.0.1:{port}')
            yield tunnel
        finally:
            if tunnel.poll() is None:
                tunnel.terminate()


def run(tunnel):
    import uvicorn
    prepare()
    if '--prepare' in sys.argv:
        print('Server database ready')
        sys.exit(0)
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8030,proxy_headers=False,
                                        access_log=False,lifespan='off'))
    def watch():
        while not stop.exists() and (tunnel is None or tunnel.poll() is None):
            time.sleep(.3)
        server.should_exit=True
    stop.unlink(missing_ok=True)
    threading.Thread(target=watch,daemon=True).start()
    # The models are the server's too. With the signed key they answer over HTTPS; without it,
    # ask for the SSH connection now rather than waiting for Answerly-Models.cmd.
    if not (root/'.home/model-api.key').is_file() and (root/'.home/answerly_known_hosts').is_file():
        (root/'.home/models-connect.flag').touch()
    threading.Thread(target=link.watch,daemon=True).start()
    server.run()

if __name__ == '__main__':
    with database_tunnel() as tunnel:
        run(tunnel)
