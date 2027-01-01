"""Run with the project venv. Browser subprocess uses Python with Playwright installed."""
import os, sys, tempfile, socket, threading, subprocess, secrets
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def run():
    sys.path.insert(0,str(ROOT/'scripts/start/local'))
    import local_portal as dev
    import uvicorn
    p=dev.p
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        p.DB=Path(folder)/'sandbox'
        p.ADMIN=Path(folder)/'admin'
        from shared.db import sqlstore
        assert not p.HOST and dev.sqlstore.target(p.DB)['database'].startswith('chqa_')
        with sqlstore.connect(p.DB) as db:
            db.executescript(p.SCHEMA+p.lead_alerts.SCHEMA)
            p.studio_history.migrate(db)
            p.lead_alerts.lead_receipts.migrate(db)
        db.close()
        import json,base64
        replies=iter(['주차는 한 시간 무료예요.','주차는 무료인가요?'])
        def upstream(path,method,raw,cookie):
            data=json.loads(raw)
            assert path=='/api/listen' and method=='POST' and not cookie
            assert data['personal'] is False and data['dictating'] is True
            assert len(base64.b64decode(data['pcm']))>=6400
            return 200,'application/json',json.dumps(dict(text=next(replies))).encode(),{}
        dev.upstream=upstream
        dev.link.ready=lambda:False
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        async def app(scope,receive,send):
            scope['headers']=[(k,v.replace(url[7:].encode(),b'127.0.0.1:8030') if k in (b'host',b'origin') else v) for k,v in scope['headers']]
            await dev.app(scope,receive,send)
        service=uvicorn.Server(uvicorn.Config(app,lifespan='off',log_level='error'))
        thread=threading.Thread(target=service.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            subprocess.run([os.getenv('BROWSER_PYTHON','python'),str(Path(__file__).resolve()),url],check=True,timeout=100)
        finally:
            service.should_exit=True
            thread.join(5)

def test(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
        page=browser.new_page(viewport={'width':1366,'height':900})
        page.set_default_timeout(5500)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('response',lambda r:print('HTTP',r.status,r.url) if r.status>=400 else None)
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url+'/') else r.abort())
        def fit():
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        def shot(name):
            if os.getenv('BUILDER_SCREENSHOTS'):
                page.screenshot(path=str(ROOT/'.home'/('ui-'+name+'.png')))
        try:
            page.goto(url+'/app?join=1')
            page.fill('[name=shop]','소리 헤어')
            page.select_option('[name=sector]',label='미용실')
            page.fill('[name=login]','newtest')
            page.fill('[name=password]',secrets.token_urlsafe(24))
            page.click('#account [type=submit]')
            page.wait_for_selector('#thText')
            fit();shot('simple')
            page.set_viewport_size({'width':375,'height':812})
            fit();shot('simple-mobile')
            page.fill('#thText','영업시간을 알려줘')
            page.click('#thSend')
            page.wait_for_selector('#thResult:has-text("몇 시")')
            page.fill('#thText','평일 오전 10시부터 오후 8시까지 열어요.')
            page.click('#thSend');fit()
            page.click('#thSave')
            page.wait_for_selector('#thResult:has-text("저장했어요")')
            page.click('#thSend')
            page.wait_for_selector('#thResult:has-text("10시")')
            shot('simple-answer')
            page.click('#thTeach')
            page.click('#thMic')
            page.wait_for_timeout(900)
            page.click('#thMic')
            page.wait_for_selector('#thNote:has-text("인식된")')
            assert '무료' in page.input_value('#thText')
            page.click('#thSend');page.click('#thSave')
            page.wait_for_selector('#thResult:has-text("저장했어요")')
            # A suggested question must not become part of the next spoken question.
            page.click('#thMic')
            page.wait_for_timeout(800)
            page.click('#thMic')
            page.wait_for_selector('#thNote:has-text("인식된")')
            assert page.input_value('#thText')=='주차는 무료인가요?',page.input_value('#thText')
            page.click('#thSend')
            page.wait_for_selector('#thResult p:has-text("한 시간")')
            page.click('#thTeach')
            page.fill('#thText','월요일은 쉬고 평일 10시부터 오후 8시까지 열어요. 커트는 2만원입니다.')
            page.click('#thSend')
            assert page.locator('.thRow').count()==3
            page.click('#thSave')
            page.wait_for_selector('#thResult:has-text("저장했어요")')
            for q,a in [('몇 시에 문 열어요?','10시'),('쉬는 날은 언제예요?','월요일'),('커트 얼마예요?','2만원')]:
                page.fill('#thText',q)
                page.click('#thSend')
                page.wait_for_selector('#thResult p:has-text("'+a+'")')
            page.click('#thTeach')
            page.fill('#thText','주차는 두 시간 무료예요.')
            page.click('#thSend')
            page.wait_for_selector('.thRow small:has-text("한 시간")')
            page.click('.ownerNav [data-view="계정과 알림"]')
            page.click('#discardSettings')
            page.click('.ownerSub [data-view="상담 규정"]')
            page.wait_for_selector('#settings')
            page.click('.ownerNav [data-view="내 홈"]')
            page.wait_for_selector('#thState:has-text("4개")')
            fit()
            page.fill('#thText','영업시간과 주차를 안내해 주세요. 평일 오전 10시부터 오후 8시까지 열어요 주차는 무료예요')
            page.click('#thSend')
            assert page.locator('.thRow').count()==2
            page.click('#thEdit')
            page.fill('#thText','새로 작성 중인 안내')
            page.click('#thMic')
            page.wait_for_timeout(500)
            page.click('#thCancelMic')
            assert page.input_value('#thText')=='새로 작성 중인 안내'
            page.click('#thTry')
            assert not page.input_value('#thText')
            page.fill('#thText','가'*161)
            page.click('#thSend')
            page.wait_for_selector('#thNote:has-text("160자")')
            page.fill('#thText','')
            page.click('#thTeach')
            assert page.input_value('#thText')=='새로 작성 중인 안내'
            page.fill('#thText','예약과 위치를 안내해 주세요.')
            page.click('#thSend')
            assert page.locator('.thRow').count()==2
            assert page.is_disabled('#thSave')
            page.locator('.thRow button').first.click()
            page.fill('.thRow textarea','역 1번 출구 앞입니다.')
            page.click('#thSave')
            page.wait_for_selector('#thResult:has-text("저장했어요")')
            page.fill('#thText','반려동물 동반 가능한가요?')
            page.click('#thSend')
            page.click('#thFix')
            page.fill('#thText','이동장 안에 있는 경우만 가능합니다.')
            page.click('#thSend')
            page.click('#thSave')
            page.wait_for_selector('#thResult:has-text("저장했어요")')
            page.fill('#thText','반려동물 동반 가능한가요?')
            page.click('#thSend')
            page.wait_for_selector('#thResult p:has-text("이동장")')
            page.set_viewport_size({'width':1366,'height':900})
            fit();shot('repaired-answer')
            assert not errors,errors
            print('PASS owner home, guided input, test answer, simulated mic, update, draft and optional settings')
        except Exception:
            print(errors,page.locator('body').inner_text()[:650])
            shot('fail')
            raise
        finally:browser.close()

if __name__=='__main__':
    if len(sys.argv)==1:run()
    else:
        assert sys.argv[1].startswith('http://127.0.0.1:') and not sys.argv[1].endswith(':8030')
        test(sys.argv[1])
