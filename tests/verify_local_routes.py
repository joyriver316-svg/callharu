"""Smoke-test the running 8030 portal without placing calls or changing records."""
import hashlib
import hmac
import http.client
import json
from pathlib import Path
import time

from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus

host = '127.0.0.1:8030'


def check_http():
    for path, expected in [('/',307),('/app',200),('/portal',200),('/admin',200),('/leads',200),
                           ('/admin/policies',200),('/admin/console.css',200),('/admin/console.js',200),
                           ('/policy-auth/console/overview',401),('/api/desk',401),('/api/leads',401),('/project-options',401),
                           ('/phone/stream',426),('/phone-dev/stream',426)]:
        client = http.client.HTTPConnection(host, timeout=10)
        try:
            client.request('GET', path)
            response = client.getresponse()
            assert response.status == expected, (path, response.status)
            if path == '/admin':
                assert b'/admin/console.js' in response.read()
            if path == '/app':
                assert 'data-store-booking="local"'.encode() in response.read()
            if path == '/portal':
                assert b'src="/site.js"' in response.read()
            if path == '/':
                assert response.getheader('location') == '/app'
            print(path, response.status)
        finally:
            client.close()


def check_phone(path):
    key = (Path(__file__).resolve().parents[1]/'.home/local-kat.key').read_bytes().strip()
    stamp = str(int(time.time()))
    signature = hmac.new(key, f'{stamp}.local.test'.encode(), hashlib.sha256).hexdigest()
    headers = {'x-webhook-timestamp':stamp, 'x-kat-call-id':'local', 'x-kat-stream-id':'test',
               'x-webhook-signature':'v1=' + signature}
    url = 'ws://' + host + path
    try:
        with connect(url, origin='http://'+host, open_timeout=5):
            raise AssertionError('Unsigned connection accepted')
    except InvalidStatus as exc:
        assert exc.response.status_code == 403
    with connect(url, origin='http://'+host, additional_headers=headers, open_timeout=5) as ws:
        ws.send(json.dumps({'event':'start','start':{'streamId':'test','customParameters':{'isTest':True}}}))
        assert json.loads(ws.recv(timeout=5)) == {'event':'mark','streamSid':'test','mark':{'name':'ready'}}
        ws.send('{"event":"stop"}')
        print(path, 'unsigned rejected, signed ready')


if __name__ == '__main__':
    check_http()
    for endpoint in ('/phone/stream','/phone-dev/stream'):
        check_phone(endpoint)
