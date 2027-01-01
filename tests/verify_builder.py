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
        def block(*args):raise AssertionError('No external APIs')
        dev.upstream=block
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
        browser=pw.chromium.launch()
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
            page.goto(url+'/app#builder')
            page.wait_for_selector('.acWelcome')
            page.evaluate('document.fonts.ready');shot('login')
            page.goto(url+'/app?join=1')
            page.fill('[name=shop]','소리 헤어')
            page.select_option('[name=sector]',label='미용실')
            page.fill('[name=login]','newtest')
            page.fill('[name=password]',secrets.token_urlsafe(24))
            page.click('#account [type=submit]')
            page.click('.thMore summary')
            page.locator('.thMore > div:first-of-type [data-view="상담사 만들기"]').click()
            page.wait_for_selector('#acText')
            page.evaluate('document.fonts.ready')
            fit();shot('home')
            assert page.locator('[data-t]').count()==6
            page.set_viewport_size({'width':375,'height':812});fit();shot('mobile')
            page.click('[data-t="0"]')
            page.fill('#acRows textarea >> nth=0','커트는 2만원입니다.')
            fit()
            page.click('.ownerNav [data-view="상담 테스트"]')
            page.click('#keepEditing')
            page.click('#acBack')
            page.click('#acReset')
            page.set_viewport_size({'width':1366,'height':900})
            page.fill('#acText','예약 전화를 받아주고 가격도 안내해 주세요.')
            page.click('#acMake')
            assert page.locator('#acRows input').count()==2
            assert page.locator('#acSave').is_disabled()
            page.click('#acBack');page.click('#acReset')
            page.fill('#acText','')
            page.click('#acExample')
            page.click('#acMake')
            page.fill('#acChange','주차는 1시간 무료입니다.')
            page.click('#acApply')
            assert '1시간' in page.inner_text('#acDiff')
            shot('edit')
            page.click('#acSave')
            page.click('#acConfirm')
            page.wait_for_selector('#question')
            page.press('#question','Enter')
            page.wait_for_selector('#output .reply:has-text("10시")')
            page.click('.ownerNav [data-view="내 홈"]')
            page.click('.thMore summary')
            page.wait_for_selector('.acSummary')
            shot('return')
            page.click('.acSummary [data-view="상담사 만들기"]')
            page.fill('#acText','주차는 3시간 무료입니다.')
            page.click('#acMake')
            assert '1시간' in page.inner_text('#acDiff del')
            page.click('#acSave');page.click('#acCancel')
            page.click('.ownerSub [data-view="대화형 설정"]')
            page.click('#discardSettings')
            page.wait_for_selector('#guideAnswer')
            page.fill('#guideAnswer','사전 예약이 필요합니다.')
            assert '사전 예약' in page.inner_text('#acLive')
            shot('guide')
            page.set_viewport_size({'width':375,'height':812});fit()
            print('PASS builder, template, draft guard, edits, confirm, answer, dashboard, guide, responsive')
            assert not errors,errors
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
