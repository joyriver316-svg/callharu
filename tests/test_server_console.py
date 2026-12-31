"Exercise the shared HTTPS console with throwaway policy and portal databases."
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from http.client import HTTPConnection

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    host = 'console.example.test'
    os.environ['CG_PUBLIC_HOST'] = host
    from service import main as phone_server
    from admin.policies import policy_center
    from shared.auth import policy_access
    from app import callharu_portal as portal

    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        portal.ADMIN = policy_center.DB = Path(folder) / 'policy_center.sqlite'
        portal.DB = Path(folder) / 'callharu-beta.sqlite'
        with policy_center.connection(True) as db:
            for login, role in [('owner', 1), ('agent', 0)]:
                db.execute('INSERT INTO accounts(login,name,secret,admin) VALUES(?,?,?,?)',
                           (login, login, policy_access.password('test-account-only'), role))
        with portal.database() as db:
            db.executescript(portal.SCHEMA + portal.lead_alerts.SCHEMA)
            db.execute('INSERT INTO businesses(login,profile) VALUES(?,?)',
                       ('shop', json.dumps(dict(shop='old', sector='test', rules=[]))))
            db.execute("INSERT INTO member_shops VALUES(1,'01000000001')")
            db.execute('INSERT INTO shop_data VALUES(1,?,1)',
                       (json.dumps(dict(values=dict(shop='saved', sector='test', first='Hello', last='Bye'), rules=[])),))
        sock.bind(('127.0.0.1', 0))
        server = uvicorn.Server(uvicorn.Config(phone_server.app, lifespan='off', log_level='warning'))
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[sock]), daemon=True)
        thread.start()
        cookie = ''

        def request(path, expected=200, body=None, origin='https://' + host):
            nonlocal cookie
            client = HTTPConnection(*sock.getsockname(), timeout=10)
            headers = {'Host': host, 'Origin': origin, 'Cookie': cookie,
                       'Content-Type': 'application/json', 'X-CG-Policy': '1'}
            client.request('GET' if body is None else 'POST', path,
                           None if body is None else json.dumps(body), headers)
            res = client.getresponse()
            text = res.read().decode()
            client.close()
            assert res.status == expected, (path, res.status, text[:200])
            if res.getheader('Set-Cookie'):
                cookie = res.getheader('Set-Cookie').split(';')[0]
            return text

        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert '/admin/console.js' in request('/admin')
            assert 'policy-designer.js' in request('/admin/policies')
            request('/admin/console.js')
            request('/admin/console.css')
            request('/policy-auth/setup', 403, {})
            prefix = '/policy-auth/console/'
            request(prefix + 'overview', 401)
            request('/cases/state', 401)
            for login in ('agent', 'owner'):
                request('/policy-auth/login', body=dict(login=login, password='test-account-only'))
                assert json.loads(request('/policy-auth/status'))['user']['login'] == login
                if login == 'agent':
                    request(prefix + 'overview', 403)
                    request('/admin/engines', 403)
                    request('/policy-auth/logout', body={})
            assert json.loads(request(prefix + 'overview'))['shops'][0]['shop'] == 'saved'
            assert json.loads(request(prefix + 'overview'))['shops'][0]['phone'] == '01000000001'
            assert json.loads(request(prefix + 'shops/1'))['shop'] == 'saved'
            items = json.loads(request(prefix + 'masters'))['items']
            assert [m['key'] for m in items] == ['sectors', 'voices', 'leads', 'templates', 'plans', 'messages']
            assert all(len(r) == len(t['head']) for m in items for t in m['tables'] for r in t['rows'])
            assert ['베이직', '29,000원'] == items[4]['tables'][0]['rows'][1][:2]
            request(prefix + 'shops/1', 403, {}, 'https://other.example.test')
            for path in ('/admin/engines', '/operations', '/monitor', '/calls', '/pending',
                         '/stream', '/diagnosis', '/quality', '/training', '/recordings', '/admin/ready'):
                request(path)
            if sys.platform != 'win32':
                request('/admin/local')
            request('/policy-auth/logout', body={})
            request(prefix + 'overview', 401)
            print('Server console, existing accounts, role checks and shared shop data passed')
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == '__main__':
    main()
