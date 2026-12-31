"""Test only the local development service after verified HTTPS install."""
import base64,io,wave,urllib.request,json,time
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
if not __debug__:
    raise SystemExit('Run with assertions enabled')
opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
def local(path):
    with opener.open('http://127.0.0.1:8030/'+path,timeout=5) as r:
        return r.read()
assert local('__home')==b'Callharu local development | MariaDB callharu | remote speech'
assert 'data-store-booking="local"'.encode() in local('app')
print('8030 development OK',local('__models'))
def check_audio(encoded):
    raw=base64.b64decode(encoded,validate=True)
    with wave.open(io.BytesIO(raw)) as w:
        assert w.getnchannels()==1 and w.getsampwidth()==2
        seconds=w.getnframes()/w.getframerate()
        assert 0.3<seconds<60
        samples=memoryview(w.readframes(w.getnframes())).cast('h')
        assert max(samples)>100 and min(samples)<-100
        print('WAV signal present',round(seconds,2),'s')

import secrets,sys,http.cookiejar
from pathlib import Path
root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root), str(root / 'scripts/start/local')]
from shared.db import sqlstore
for attempt in range(15):
    status=json.loads(local('__models'))
    if status.get('transport')=='https' and status['connected']:
        break
    if status.get('state')=='offline' and attempt==0:
        from pathlib import Path
        if not Path('.home/model-api.key').is_file():
            raise SystemExit('API not installed. No development data changed.')
    time.sleep(1)
else:
    raise SystemExit('HTTPS not ready. No development data changed.')
opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def post(path,**body):
    req=urllib.request.Request('http://127.0.0.1:8030/api/'+path,json.dumps(body).encode(),{'Content-Type':'application/json','Origin':'http://127.0.0.1:8030','X-Callharu':'1'})
    with opener.open(req,timeout=255) as r:return json.load(r)
import dev_maria
dev_maria.ensure_server()
dev_maria.enable()
db=sqlstore.connect(dev_maria.DATA/'callharu-beta.sqlite')   # the portal's tables on the server
login='qa_'+secrets.token_hex(10)
assert not db.execute("select id from businesses where login=?",(login,)).fetchone()
answer='평일 영업시간은 오전 10시부터 오후 6시까지입니다.'
assert post('join',login=login,password=secrets.token_urlsafe(24),shop='모델 연결 확인',sector='미용실')['ok']
try:
    assert post('profile',shop='모델 연결 확인',voice='F1',speed=1,rules=[dict(topic='영업시간',answer=answer)])['ok']
    r=post('speak',personal=True,question='평일 영업시간이 어떻게 되나요?',chat=False)
    print('review',r['review'],'notice',r.get('notice'),r['answer'])
    assert not r['review'] and answer in r['answer'] and r['voiceAvailable'] and not r['notice']
    check_audio(r['audio'])
    check_audio(post('read-trial',id=r['id'])['audio'])
    post('logout')
finally:
    with db:
        uid=db.execute("select id from businesses where login=?",(login,)).fetchone()[0]
        for table in ('sessions','trials','trial_events','studio_terms','studio_term_samples'):
            db.execute('delete from '+table+' where uid=?',(uid,))
        assert db.execute('delete from businesses where id=? and login=?',(uid,login)).rowcount==1
    print('temporary QA user removed')
    db.close()
print('PASS: HTTPS personal answer, voice, replay')
