"""Verify the 8030 launcher only relays authenticated requests to the server."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from scripts.start.local import local_portal as local


def verify():
    assert not any(r.path in ('/api/shop','/api/shop-listen','/api/local-shop','/api/local-listen')
                   for r in local.p.app.routes)
    origin = 'http://127.0.0.1:8030'
    client = TestClient(local.app,base_url=origin,headers={'Origin':origin,'X-Callharu':'1'})
    token = 'a'*43
    with patch.object(local,'upstream') as send, patch.object(local.p,'database',side_effect=AssertionError):
        assert client.post('/api/shop',json={}).status_code == 401
        client.cookies.set(local.p.COOKIE,token)
        assert client.post('/api/shop',json={},headers={'Origin':'https://example.org'}).status_code == 403
        assert client.post('/api/shop',json={},headers={'X-Callharu':'0'}).status_code == 403
        assert client.post('/api/local-shop',json={}).status_code == 404
        send.assert_not_called()
        send.return_value = (409,'application/json',b'{"detail":"changed"}',[])
        payload = b'{"action":"load"}'
        response = client.post('/api/shop',content=payload,headers={'Content-Type':'application/json'})
        assert response.status_code == 409 and response.json()['detail'] == 'changed'
        send.assert_called_once_with('/api/shop','POST',payload,token)
        send.side_effect = OSError()
        assert client.post('/api/shop',json={}).status_code == 502
    print('PASS: relay only, session forwarding, origin checks, no local fallback')


if __name__ == '__main__':
    verify()
