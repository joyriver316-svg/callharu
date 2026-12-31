"""Run offline with .venv/Scripts/python -I -B tests/test_dev_engine.py.

The development engine socket (admin/models/dev_engine.py) with a stand-in portal: what it answers, what
it refuses, and that it stays shut unless the server says it is the development one."""
from contextlib import contextmanager
import http.client
from http.server import HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts/start/local')]
from fastapi import HTTPException
from admin.models import dev_engine
from model_api import handler, signature, PREFIX, VERSION

seen = []


class Speech:
    def _complete(self, payload):
        seen.append(payload)
        return '답'

    def audio(self, text, voice, speed):
        return 'UklGRg=='


@contextmanager
def engine():
    seen.append('engine')
    yield


def recognize(data):
    if data.get('pcm') == 'bad':
        raise HTTPException(422, 'x')
    return dict(text='몇 시에 여나요', reason='')


portal = SimpleNamespace(speech=Speech(), engine=engine, recognize=recognize,
                         speak=lambda request, data: dict(answer='네', audio='UklGRg==', request=request))


def main():
    for env in (dict(), dict(CALLHARU_ENV='dev'), dict(CALLHARU_DEV_ENGINE='/nowhere'),
                dict(CALLHARU_ENV='local', CALLHARU_DEV_ENGINE='/nowhere')):
        for name in ('CALLHARU_ENV', 'CALLHARU_DEV_ENGINE'):
            os.environ.pop(name, None)
        os.environ.update(env)
        assert dev_engine.install(portal) is False, env
    for name in ('CALLHARU_ENV', 'CALLHARU_DEV_ENGINE'):
        os.environ.pop(name, None)
    print('PASS closed unless CALLHARU_ENV=dev and a folder is named')

    key = secrets.token_bytes(32)
    complete, audio, extra = dev_engine.operations(portal)
    assert set(extra) == {'listen', 'demo'}
    server = HTTPServer(('127.0.0.1', 0), handler(key, complete, audio, extra))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(op, data, sign=key):
        path = PREFIX + op
        raw = json.dumps(data, ensure_ascii=False).encode()
        stamp, nonce = str(int(time.time())), secrets.token_hex(16)
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request('POST', path, body=raw, headers={'Content-Type': 'application/json', 'X-Callharu-Nonce': nonce,
                     'X-Callharu-Time': stamp, 'X-Callharu-Sign': signature(sign, stamp, nonce, path, raw)})
        reply = conn.getresponse()
        body = reply.read()
        conn.close()
        if reply.status == 200:
            assert reply.getheader('X-Callharu-Proof') == signature(key, 'reply', nonce, path, body)
            return 200, json.loads(body)['value']
        return reply.status, None

    assert call('health', {}) == (200, VERSION)
    assert call('health', {}, secrets.token_bytes(32))[0] == 401
    assert call('complete', dict(payload=dict(messages=[dict(role='user', content='안녕')], max_tokens=9999,
                                              stream=True))) == (200, '답')
    assert seen[-1] == dict(messages=[dict(role='user', content='안녕')], max_tokens=384,
                            chat_template_kwargs={'enable_thinking': False})
    assert call('complete', dict(payload=dict(messages='x')))[0] == 422
    assert call('audio', dict(text='안녕하세요.', voice='F1', speed=1.0)) == (200, 'UklGRg==') and seen[-1] == 'engine'
    assert call('audio', dict(text='', voice='F1', speed=1.0))[0] == 422
    assert call('audio', dict(text='안녕', voice='F1', speed=3))[0] == 422
    assert json.loads(call('listen', dict(personal=False, pcm='ok'))[1])['text'] == '몇 시에 여나요'
    assert call('listen', dict(personal=False, pcm='bad'))[0] == 422
    assert call('listen', dict(personal=True, pcm='ok'))[0] == 422      # would read this server's shop
    assert call('listen', dict(pcm='ok'))[0] == 422
    demo = json.loads(call('demo', dict(personal=False, question='몇 시에 여나요'))[1])
    assert demo['answer'] == '네' and demo['request'] is None
    assert call('embed', dict(texts=['a']))[0] == 404
    server.shutdown()
    print('PASS signed health, complete, audio, listen and demo; unsigned, personal and unknown requests refused')


if __name__ == '__main__':
    main()
