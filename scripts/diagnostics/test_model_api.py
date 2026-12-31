"""Run offline with .venv/Scripts/python -I -B scripts/diagnostics/test_model_api.py."""
import asyncio, base64, http.client, io, json, secrets, sqlite3, sys, tarfile, tempfile, threading, time, wave
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts/start/local')]
import local_portal as dev
from scripts.diagnostics import check_dev_login as test
import model_client as client
from scripts.deploy.deploy_model_api import package
from model_api import handler, signature, PREFIX, VERSION

def complete(payload):
    data=json.loads(payload['messages'][1]['content'])
    assert set(data)=={'질문','근거'}
    return '문의하신 내용에 대해 안내드립니다. '+data['근거']

def audio(text,voice,speed):
    assert '10시' in text and voice=='F1' and speed==1
    buf=io.BytesIO()
    with wave.open(buf,'wb') as f:
        f.setparams((1,2,16000,0,'NONE',''))
        f.writeframes(bytes(32000))
    return base64.b64encode(buf.getvalue()).decode()

async def portal():
    db=sqlite3.connect(':memory:',check_same_thread=False)
    db.row_factory=sqlite3.Row
    db.executescript(dev.p.SCHEMA+dev.p.lead_alerts.SCHEMA)
    dev.p.studio_history.migrate(db)
    @contextmanager
    def memory(write=False):
        with db:
            yield db
    def blocked(*args):
        raise AssertionError('Unexpected public API')
    with patch.object(dev.p,'database',memory),patch.object(dev,'upstream',blocked):
        h,r=await test.request('/api/join',dict(login='model_test',password=secrets.token_urlsafe(24),shop='테스트',sector='미용실'))
        cookie=h[b'set-cookie'].split(b';')[0].decode()
        answer='평일 영업시간은 오전 10시부터 오후 6시까지입니다.'
        await test.request('/api/profile',dict(shop='테스트',voice='F1',speed=1,rules=[dict(topic='영업시간',answer=answer)]),cookie)
        msg=dict(question='평일 영업시간이 어떻게 되나요?',personal=True,chat=False)
        _,offline=await test.request('/api/speak',msg,cookie)
        assert offline['answer']==answer and not offline['audio']
        with patch.object(dev.link,'state','https'):
            _,r=await test.request('/api/speak',msg,cookie)
            assert not r['review'] and not r['notice'] and r['answer'].endswith(answer) and r['answer']!=answer
            _,replay=await test.request('/api/read-trial',dict(id=r['id']),cookie)
            assert r['audio']==replay['audio'] and base64.b64decode(r['audio'])[:4]==b'RIFF'
    db.close()
    print('PASS in-memory dev portal, offline fallback, mock generation, WAV and replay')

def main():
    key=secrets.token_bytes(32)
    with tarfile.open(fileobj=io.BytesIO(package(key))) as archive:
        assert set(archive.getnames())=={'model_api.py','model_worker.py','route.inc','access.key'}
        for name in ('model_api.py','model_worker.py'):
            compile(archive.extractfile(name).read(),name,'exec')
    with tempfile.TemporaryDirectory() as d,HTTPServer(('127.0.0.1',0),handler(key,complete,audio)) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def local(*a,**kw):
            return http.client.HTTPConnection(*server.server_address,timeout=4)
        path=PREFIX+'health'
        def post(headers):
            c=local()
            c.request('POST',path,b'{}',headers)
            res=c.getresponse()
            res.read()
            c.close()
            return res.status
        assert post({})==401
        stamp=str(int(time.time()))
        nonce=secrets.token_hex(16)
        headers={'X-Callharu-Time':stamp,'X-Callharu-Nonce':nonce,'X-Callharu-Sign':signature(key,stamp,nonce,path,b'{}')}
        assert post(headers)==200 and post(headers)==409
        assert post(dict(headers,**{'X-Callharu-Sign':'bad'}))==401
        f=Path(d)/'key'
        f.write_bytes(key)
        with patch.object(client,'KEY',f),patch.object(http.client,'HTTPSConnection',local):
            assert client.request('health',{})==VERSION
            print('PASS package allowlist, signed calls, invalid and replay rejection')
            asyncio.run(portal())
        server.shutdown()

if __name__=='__main__':
    main()
