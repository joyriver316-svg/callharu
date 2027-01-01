"""Local browser plus disposable MariaDB. Mock media and model, never phone a customer."""
from pathlib import Path
import os, sys, socket, subprocess, threading, tempfile, secrets, uuid

ROOT=Path(__file__).resolve().parents[1]


def run():
    sys.path[:0] = [str(ROOT/'scripts/start/local'), str(ROOT)]
    import uvicorn, local_portal as dev
    from shared.db import sandbox
    from app import shop_service
    from unittest.mock import patch
    p=dev.p
    def block(*args): raise AssertionError('External service called')
    cfg = sandbox.allocate('outbound')
    if cfg['user'] != 'callharu_runner' or not cfg['database'].startswith('chqa_'):
        raise RuntimeError('Dedicated outbound test schema required')
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock, \
         patch.object(dev.sqlstore, 'local_binding', (Path(folder).resolve(), cfg)):
        p.DB=Path(folder)/'callharu-beta'
        p.ADMIN=dev.policy_center.DB=Path(folder)/'policy_center'
        with p.database() as db:
            assert db.cfg['database']==cfg['database'] and db.cfg['user']=='callharu_runner'
            db.execute('CREATE TABLE IF NOT EXISTS shop_data(uid INTEGER PRIMARY KEY CHECK(uid>0),payload TEXT NOT NULL,version INTEGER NOT NULL)')
            db.executescript(p.SCHEMA+p.lead_alerts.SCHEMA)
            p.studio_history.migrate(db)
            p.lead_alerts.lead_receipts.migrate(db)
            db.execute("""INSERT INTO store_bookings(id,uid,source,mode,status,start_at,version,created_at,updated_at)
                 VALUES(1,1,'demo','test','confirmed',?,3,1,1),(2,2,'demo','test','confirmed',?,1,1,1)""",(p.now()+86400,p.now()+86400))
        shop_service.install(p)
        dev.upstream=block
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        # Exercise the server without the desktop forwarding middleware.
        p.app.user_middleware = [m for m in p.app.user_middleware if m.kwargs.get('dispatch') is not dev.development]
        async def app(scope,receive,send):
            scope['headers']=[(k,v.replace(url[7:].encode(),b'127.0.0.1:8030') if k in (b'host',b'origin') else v) for k,v in scope['headers']]
            await p.app(scope,receive,send)
        service=uvicorn.Server(uvicorn.Config(app,lifespan='off',log_level='error'))
        with patch.object(p.speech,'_complete',return_value='B'), patch.object(p.speech,'audio',return_value='YWJj'), patch.object(shop_service.dev_outbound,'listen',return_value={'text':'네'}):
            thread=threading.Thread(target=service.run,kwargs={'sockets':[sock]},daemon=True)
            thread.start()
            try:
                subprocess.run([os.getenv('BROWSER_PYTHON','python'),'-X','utf8',str(Path(__file__).resolve()),url],check=True,timeout=90)
                with p.database() as db:
                    assert db.execute('SELECT status,version FROM store_bookings WHERE id=1').fetchone()==('confirmed',3)
                    assert db.execute("SELECT COUNT(*) FROM dev_tasks WHERE state='대기'").fetchone()[0]==2
            finally:
                service.should_exit=True
                thread.join(5)


def test(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
        page=browser.new_page(viewport=dict(width=1366,height=768))
        page.set_default_timeout(7000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.add_init_script("window.plays=0;HTMLMediaElement.prototype.play=async function(){window.plays++}")
        def post(endpoint='dev-outbound',**data):
            return page.request.post(url+'/api/'+endpoint,data=data,headers={'Origin':url,'X-Callharu':'1'})
        assert post('join',login='outboundtest',password=secrets.token_urlsafe(16),shop='봄네일',sector='네일아트').ok
        page.goto(url+'/app#outbound')
        page.wait_for_selector('#obStart')
        def click(key):
            page.click('[data-reply="'+key+'"]')
        def fit():
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        def shot(n):
            if os.getenv('OB_SHOTS'):page.screenshot(path=str(ROOT/'.home'/('ob-'+n+'.png')))
        assert page.locator('#obTask option').count()==2
        page.select_option('#obTask','b1')
        page.click('#obStart')
        click('pick')
        page.wait_for_timeout(250)
        assert page.evaluate('plays')==1
        page.click('#obMic')
        page.wait_for_timeout(500)
        page.click('#obMic.recording')
        page.wait_for_selector('#obText:enabled')
        assert page.input_value('#obText')=='네'
        page.press('#obText','Enter')
        page.wait_for_selector('[data-reply=change]')
        fit();shot('desktop')
        page.fill('#obText','시간을 바꿀 수 있나요')
        page.press('#obText','Enter')
        page.wait_for_selector('#obResult:has-text("변경 요청")')
        page.wait_for_selector('#obResult button')
        page.click('#obResult button')
        page.wait_for_selector('#ddList:has-text("변경 요청")')
        page.goto(url+'/app#outbound')
        page.set_viewport_size(dict(width=375,height=812))
        page.click('[data-case="2"]')
        page.uncheck('#obVoice')
        page.click('#obStart')
        click('pick');click('yes')
        page.wait_for_selector('[data-reply=bad]')
        fit();shot('mobile')
        click('good')
        page.wait_for_selector('#obResult:has-text("만족")')
        assert not page.locator('#obResult button').count()
        req=dict(action='simulate',scenario='예약 확인',task='b1',revision=3,token=str(uuid.uuid4()),path=['miss'])
        assert post(**dict(req,task='b2')).status==409
        assert post(**dict(req,revision=2)).status==409
        assert post(**req).json()['job']==post(**req).json()['job']
        assert len(post(action='open').json()['history'])==3
        assert not errors,errors
        browser.close()
        print('Desktop/mobile, audio, dictation, booking, summary, task, isolation and retries passed')


if __name__=='__main__':
    run() if len(sys.argv)==1 else test(sys.argv[1])
