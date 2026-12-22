"""Offline checks. Never submit to production."""
import unittest
from unittest.mock import patch
from starlette.requests import Request
import shared_portal as s

class SwitchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        s.sessions.clear()
        self.mock=patch.object(s,'upstream')
        self.up=self.mock.start()
        self.addCleanup(self.mock.stop)
        self.up.return_value=(200,'application/json',b'{}',[])

    async def call(self,path,method='POST',**extra):
        h={'host':s.HOST,'x-answerly-mode':'shared','origin':s.ORIGIN,'content-length':'2',
           'x-answerly':'1','content-type':'application/json','cookie':'answerly_beta=local'}
        h.update(extra)
        async def receive():
            return {'type':'http.request','body':b'{}'}
        req=Request({'type':'http','method':method,'path':'/'+path,'scheme':'http','query_string':b'',
                     'headers':[(k.encode(),v.encode()) for k,v in h.items()]},receive)
        return await s.route(path,req)

    async def test_stale(self):
        self.assertEqual((await self.call('api/knowledge',**{'x-answerly-mode':''})).status_code,409)
        self.up.assert_not_called()

    async def test_origin(self):
        self.assertEqual((await self.call('api/profile',origin='https://example.org')).status_code,403)
        self.up.assert_not_called()

    async def test_scope(self):
        self.assertEqual((await self.call('api/../admin')).status_code,404)
        self.up.assert_not_called()

    async def test_outage(self):
        self.up.side_effect=TimeoutError()
        self.assertEqual((await self.call('api/knowledge')).status_code,502)
        self.up.assert_called_once()

    async def test_voice_routes(self):
        for path in ('api/speak', 'api/listen'):
            response = await self.call(path)
            self.assertEqual(response.status_code, 200)
            self.up.assert_called_with('/' + path, 'POST', b'{}', '')

    async def test_offline_voice(self):
        self.up.side_effect = OSError()
        for path in ('api/speak', 'api/listen'):
            self.assertEqual((await self.call(path)).status_code, 502)
        self.assertEqual(self.up.call_count, 2)

    async def test_session(self):
        token='x'*43
        self.up.return_value=(200,'application/json',b'{}',['answerly_beta='+token+'; Secure; HttpOnly; Path=/'])
        r=await self.call('api/login')
        self.up.assert_called_with('/api/login','POST',b'{}','')
        c=r.headers['set-cookie']
        self.assertNotIn(token,c)
        self.assertIn('HttpOnly',c)
        cookie=c.split(';')[0]+'; answerly_beta=local'
        await self.call('api/knowledge',cookie=cookie)
        self.up.assert_called_with('/api/knowledge','POST',b'{}',token)
        await self.call('api/logout',cookie=cookie)
        self.assertFalse(s.sessions)

if __name__=='__main__':
    unittest.main()
