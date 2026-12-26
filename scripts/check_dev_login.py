"""Offline login-flow rehearsal on an in-memory copy of the dev package."""
from pathlib import Path
from contextlib import contextmanager, closing
import asyncio
import io
import json
import secrets
import sqlite3
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / 'scripts')]
from package_private_dev import package
from portal import callharu_portal as app


async def request(path, data=None, cookie=''):
    body = json.dumps(data).encode() if data is not None else b''
    headers = {'host':'127.0.0.1:8030', 'origin':'http://127.0.0.1:8030',
               'content-length':str(len(body)), 'content-type':'application/json',
               'x-callharu':'1','cookie':cookie}
    scope = dict(type='http', http_version='1.1', method='GET' if data is None else 'POST',
                 path=path, query_string=b'', scheme='http', client=('127.0.0.1', 1),
                 headers=[(k.encode(),v.encode()) for k,v in headers.items()])
    messages = []
    sent = False
    async def receive():
        nonlocal sent
        if sent:
            await asyncio.Event().wait()
        sent = True
        return {'type':'http.request','body':body,'more_body':False}
    async def send(message):
        messages.append(message)
    await app.app(scope,receive,send)
    status = messages[0]['status']
    if status != 200:
        raise RuntimeError(f'{path} returned {status}')
    return dict(messages[0]['headers']),json.loads(b''.join(m.get('body',b'') for m in messages))


async def main():
    db = sqlite3.connect(':memory:',check_same_thread=False)
    local = root / 'data/development/callharu-beta.sqlite'
    if local.is_file():
        with closing(sqlite3.connect(local.as_uri()+'?mode=ro',uri=True)) as source:
            source.backup(db)
        db.execute('DELETE FROM sessions')
        db.commit()
    else:
        with tarfile.open(fileobj=io.BytesIO(package()),mode='r:gz') as archive:
            db.deserialize(archive.extractfile('data/callharu-beta.sqlite').read())
    db.row_factory = sqlite3.Row
    db.executescript(app.SCHEMA+app.lead_alerts.SCHEMA)
    app.studio_history.migrate(db)
    app.lead_alerts.lead_receipts.migrate(db)
    @contextmanager
    def memory(write=False):
        with db:
            yield db
    app.database = memory
    app.COOKIE = 'callharu_sqlite_dev_8030'
    for login in ['joy1','joy2']:
        pw = secrets.token_urlsafe(24)
        salt = secrets.token_bytes(16)
        db.execute('UPDATE businesses SET salt=?,pw=? WHERE login=?',(salt,app.password(pw,salt),login))
        headers, response = await request('/api/login',dict(login=login,password=pw))
        assert response['ok']
        cookie = headers[b'set-cookie'].split(b';')[0].decode()
        assert cookie.startswith('callharu_sqlite_dev_8030=')
        _, profile = await request('/api/me',cookie=cookie)
        assert profile['profile']==json.loads(db.execute('SELECT profile FROM businesses WHERE login=?',(login,)).fetchone()[0])
        await request('/api/logout',{},cookie)
        print(login,'in-memory login/me/logout OK. Trials:',len(profile['rows']),'sources:',len(profile['sources']))
    assert not db.execute('SELECT 1 FROM sessions').fetchone()
    db.close()


if __name__=='__main__':
    asyncio.run(asyncio.wait_for(main(),timeout=20))
