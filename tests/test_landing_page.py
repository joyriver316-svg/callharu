"""The public page at /portal and the files it loads."""
import asyncio
import json
import unittest
from unittest.mock import patch

from app import callharu_portal as portal


def get(path):
    sent, body = [], [{'type': 'http.request', 'body': b'', 'more_body': False}]

    async def receive():
        if body:
            return body.pop()
        await asyncio.Event().wait()   # the visitor stays until the answer is complete

    async def send(message):
        sent.append(message)
    scope = dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method='GET', scheme='http', path=path,
                 raw_path=path.encode(), query_string=b'', root_path='', headers=[(b'host', b'127.0.0.1:8017')],
                 client=('127.0.0.1', 1), server=('127.0.0.1', 8017))
    asyncio.run(portal.app(scope, receive, send))
    return sent[0]['status'], b''.join(m.get('body', b'') for m in sent[1:])


class LandingPage(unittest.TestCase):
    def test_page_and_its_files(self):
        status, page = get('/')
        self.assertEqual(status, 200)
        self.assertIn('data-login="/login"', page.decode())
        self.assertIn('콜하루', page.decode())
        self.assertIn('/talk/main.js', page.decode())
        self.assertNotIn('src="/site.js"', page.decode())
        self.assertIn('/talk/assets/roles.js', page.decode())
        self.assertIn(b'/talk/assets/phone.js', page)
        for path in ('/talk/main.js', '/talk/assets/phone.js', '/talk/assets/phone.css', '/talk/assets/roles.js', '/talk/assets/talk.css',
                     '/talk/assets/roles.css', '/talk/stores/shops.js'):
            self.assertEqual(get(path)[0], 200, path)
        for path in ('/talk/../app/settings/members.py', '/talk/unknown.js', '/talk/index.html'):
            self.assertEqual(get(path)[0], 404)
        for path in ('/site.js', '/haru.css', '/haru.png', '/haru-logo.png', '/portal/appointment.js', '/portal/font.woff2'):
            self.assertEqual(get(path)[0], 200, path)
        self.assertIn(b"api('haru-options')", get('/site.js')[1])

    def test_each_subject_has_its_own_address(self):
        status, business = get('/business')
        self.assertEqual(status, 200)
        self.assertIn(b'src="/site.js"', business)
        for path in ('/features', '/demo', '/faq'):
            self.assertEqual(get(path), (status, business))

    def test_earlier_addresses_lead_here(self):
        for path in ('/portal', '/registration'):
            self.assertEqual(get(path)[0], 307)
        for path in ('/portal/work.js', '/portal/index.html', '/login', '/app'):
            self.assertNotIn(b'"/portal"', get(path)[1])
        self.assertNotIn(b"'/registration'", get('/portal/work.js')[1])

    def test_examples_have_recordings(self):
        with patch.object(portal, 'options', return_value=dict(examples={}, site={})):
            status, body = get('/api/haru-options')
        self.assertEqual(status, 200)
        rows = [r for _, rows in json.loads(body)['examples'].values() for r in rows]
        voiced = [r[3] for r in rows if len(r) > 3]
        self.assertGreater(len(voiced), 20)
        for path in voiced:
            self.assertEqual(get(path)[0], 200, path)

    def test_nothing_else_is_served(self):
        for path in ('/haru-audio/voices.json', '/haru-audio/haru-99.mp3', '/campaign/site.js'):
            self.assertEqual(get(path)[0], 404, path)


if __name__ == '__main__':
    unittest.main()
