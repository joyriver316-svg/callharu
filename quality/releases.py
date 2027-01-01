"""The quality service can only inspect or validate on its paired dev engine."""
from contextlib import closing
import base64
import json
import socket

from fastapi import HTTPException, Request
from fastapi.responses import Response

from quality import store
from quality.s01 import terms

SOCKET = '/run/quality-bridge/dev.sock'


def query(action, actor, body=None):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(45)
            sock.connect(SOCKET)
            sock.sendall(json.dumps(dict(action=action, actor=actor, body=body), ensure_ascii=False).encode() + b'\n')
            with sock.makefile('rb') as reader:
                reply = json.loads(reader.readline(8 * 1024 * 1024))
    except (OSError, AttributeError, ValueError):
        raise HTTPException(503, '개발 상담 엔진에 연결할 수 없습니다. 개발 서버의 연결 설정을 확인하세요.') from None
    if 'error' in reply:
        raise HTTPException(reply['status'], reply['error'])
    return reply['value']


def source(db, sector):
    answers = []
    for row in db.execute('SELECT data FROM quality_fixed_answers WHERE sector=%s AND data IS NOT NULL', (sector,)):
        item = json.loads(row[0])
        for question in item.get('aliases') or [item['name']]:
            answers.append(dict(question=question, answer=item['text']))
    return dict(terms=sorted(set(terms.entries(db, sector))), answers=answers)


def install(app):
    def phone_editor(request, body, action):
        from quality import auth
        actor, token = auth.current(request)
        if actor != 'admin' or token.host != auth.DEV:
            raise HTTPException(403, '개발 품질센터 관리자만 고정 멘트를 관리할 수 있습니다.')
        result = query(action, actor, body)
        if body.get('action') == 'listen':
            return Response(base64.b64decode(result['wav']), media_type='audio/wav',
                            headers={'Cache-Control': 'no-store'})
        return result

    @app.post('/quality/intent-reviews')
    def intent_reviews(request: Request, body: dict):
        return phone_editor(request, body, 'intent-reviews')

    @app.post('/quality/prompts')
    def prompts(request: Request, body: dict):
        return phone_editor(request, body, 'prompts')

    @app.get('/quality/releases')
    def state(request: Request):
        actor = terms.reviewer(request)
        data = query('state', actor)
        with closing(store.database()) as db:
            data['source'] = {sector: source(db, sector) for sector in {t['sector'] for t in data['targets']}}
        return data

    @app.post('/quality/releases')
    def stage(request: Request, body: dict):
        return query('stage', terms.reviewer(request), body)
