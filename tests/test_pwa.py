"""Install metadata, public route restrictions and icon sizes for both web apps."""
import json
import struct
import unittest
from pathlib import Path

from shared.config import hosts

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'talk'


class Pwa(unittest.TestCase):
    def test_manifests(self):
        self.assertEqual(sorted(p.name for p in (PUBLIC/'pwa').glob('*.json')),
                         ['callharu-dev.json','callharu.json'])
        for product in ('callharu',):
            for variant in ('','-dev'):
                path=PUBLIC/'pwa'/f'{product}{variant}.json'
                self.assertTrue(path.is_file(), path.name)
                data=json.loads(path.read_text('utf8'))
                self.assertEqual(data['display'],'standalone')
                self.assertEqual(data['id'],data['start_url'])
                self.assertEqual(data['scope'],'/')
                self.assertEqual(data['start_url'],'/')
                self.assertEqual('개발' in data['name'],bool(variant))
                self.assertEqual('TALK' in data['name'],product=='talk')
                self.assertEqual(data['related_applications'][0]['url'],'/pwa/callharu.json')
                self.assertEqual({entry['sizes'] for entry in data['icons']},{'192x192','512x512'})
                self.assertTrue(any(i.get('purpose')=='maskable' for i in data['icons']))
                for entry in data['icons']:
                    self.assertEqual('-dev-' in entry['src'],bool(variant))
                    png=(PUBLIC/entry['src'].lstrip('/')).read_bytes()
                    self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
                    self.assertEqual('%dx%d'%struct.unpack('>II',png[16:24]),entry['sizes'])
                apple=(PUBLIC/'pwa'/f'haru{variant}-180.png').read_bytes()
                self.assertEqual(struct.unpack('>II',apple[16:24]),(180,180))

    def test_routes(self):
        for path in ('/pwa/install.js','/pwa/haru-dev-192.png','/pwa/callharu-dev.json','/sw.js'):
            self.assertEqual(hosts.rule(path),(frozenset((hosts.HOME,hosts.APP)),False))
        self.assertTrue((PUBLIC/'sw.js').is_file())

    def test_first_request_already_selects_the_environment(self):
        from fastapi import FastAPI, Request
        from types import SimpleNamespace
        from home import pages
        app=FastAPI()
        pages.install(SimpleNamespace(app=app))
        asset=next(r.endpoint for r in app.routes if r.path=='/pwa/{file}')
        for host,variant in (('dev.callharu.kr','-dev'),('callharu.kr','')):
            request=Request(dict(type='http',scheme='https',path='/',headers=[(b'host',host.encode())]))
            for name,expected in [('callharu.json',f'callharu{variant}.json'),('haru-180.png',f'haru{variant}-180.png')]:
                self.assertEqual(asset(name,request).path.name,expected)

    def test_html(self):
        for path in ('home/index.html','app/index.html','app/settings/login.html'):
            html=(ROOT/path).read_text('utf8')
            self.assertIn('rel="manifest"',html,path)
            self.assertIn('pwa/install.js',html,path)
        talk=(PUBLIC/'index.html').read_text('utf8')
        self.assertNotIn('rel="manifest"',talk)
        self.assertIn('pwa/entry.js',talk)
        from home import pages
        self.assertIn('href="/pwa/callharu.json"',pages.TALK_HTML)
        self.assertNotIn('pwa/entry.js',pages.TALK_HTML)
        for path in ('quality/web/index.html','quality/web/login.html'):
            self.assertNotIn('pwa/install.js',(ROOT/path).read_text('utf8'))
