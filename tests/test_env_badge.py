import asyncio
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from shared.config import env_badge


def site(setting, default=None):
    app = FastAPI()

    @app.get('/page')
    def page():
        return HTMLResponse('<html><body><a class="brand">콜하루</a></body></html>')

    @app.get('/data')
    def data():
        return JSONResponse({'ok': True})

    with patch.dict(os.environ, {'CALLHARU_ENV': setting} if setting else {}, clear=False):
        if not setting:
            os.environ.pop('CALLHARU_ENV', None)
        env_badge.install(app, default)
    return Client(app)


class Reply:
    def __init__(self, messages):
        self.status_code = messages[0]['status']
        self.headers = {k.decode(): v.decode() for k, v in messages[0]['headers']}
        self.content = b''.join(m.get('body', b'') for m in messages[1:])
        self.text = self.content.decode()


class Client:
    """Asks the app directly, as the web server would."""

    def __init__(self, app):
        self.app = app

    def get(self, path):
        messages = []

        async def receive():
            return {'type': 'http.request', 'body': b''}

        async def send(message):
            messages.append(message)

        scope = dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method='GET', scheme='http', path=path,
                     raw_path=path.encode(), query_string=b'', headers=[], server=('testserver', 80), client=('test', 1))
        asyncio.run(self.app(scope, receive, send))
        return Reply(messages)


class BadgeTests(unittest.TestCase):
    def test_production_pages_are_left_alone(self):
        client = site('')
        self.assertNotIn('env-badge', client.get('/page').text)
        self.assertEqual(client.get(env_badge.ADDRESS).status_code, 404)

    def test_an_unknown_setting_shows_nothing(self):
        self.assertNotIn('env-badge', site('prod').get('/page').text)

    def test_the_development_server_shows_nothing(self):
        client = site('dev')
        self.assertNotIn('env-badge', client.get('/page').text)
        self.assertEqual(client.get(env_badge.ADDRESS).status_code, 404)

    def test_the_badge_goes_on_pages_only(self):
        client = site('local')
        page = client.get('/page')
        self.assertIn('<script src="/env-badge.js" defer></script></body>', page.text)
        self.assertEqual(int(page.headers['content-length']), len(page.content))
        self.assertIn('"localhost"', client.get(env_badge.ADDRESS).text)
        self.assertEqual(client.get('/data').text, '{"ok":true}')

    def test_a_developers_machine_says_localhost(self):
        self.assertIn('"localhost"', site('', 'local').get(env_badge.ADDRESS).text)

    def test_a_plain_asgi_function_can_be_wrapped(self):
        async def plain(scope, receive, send):
            await send({'type': 'http.response.start', 'status': 200, 'headers': [(b'content-type', b'text/html')]})
            await send({'type': 'http.response.body', 'body': b'<body></body>'})

        os.environ.pop('CALLHARU_ENV', None)
        self.assertIn('env-badge.js', Client(env_badge.wrap(plain, 'local')).get('/').text)
        self.assertIs(env_badge.wrap(plain), plain)

    def test_the_server_setting_wins_over_the_launchers_default(self):
        self.assertNotIn('env-badge', site('dev', 'local').get('/page').text)


if __name__ == '__main__':
    unittest.main()
