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
            page.goto(url+'/app')
            page.set_viewport_size({'width':375,'height':812})
            page.click('#switch')
            page.fill('[name=shop]','다정식당')
            page.select_option('[name=sector]',label='음식점')
            page.fill('[name=login]','ownerdemo')
            page.fill('[name=password]',secrets.token_urlsafe(24))
            page.click('#account [type=submit]')
            page.click('.thMore summary')
            page.locator('.thMore > div:first-of-type [data-view="상담사 만들기"]').click()
            page.wait_for_selector('#acText');fit();shot('start-food')
            assert '음식점' in page.locator('[data-t]').first.inner_text()
            assert not page.locator('.ddLinks').count()
            page.click('[data-t="1"]')
            shot('empty-food')
            page.fill('#acRows textarea >> nth=0','매일 오전 10시부터 저녁 8시까지 영업합니다.')
            page.fill('#acRows textarea >> nth=3','주차는 한 시간 무료입니다.')
            page.click('#acJump')
            page.click('#acSave')
            page.click('#acConfirm')
            page.wait_for_selector('#question');fit();shot('first-test')
            assert page.is_disabled('#voiceMode')
            page.click('#studioAsk button.primary')
            page.wait_for_selector('#output .reply:has-text("10시")')
            page.wait_for_timeout(500)
            page.click('.ownerNav [data-view="내 홈"]')
            page.click('.thMore summary')
            page.wait_for_selector('.acSummary')
            fit();shot('food-home')
            page.click('.acSummary [data-view="상담사 만들기"]')
            page.fill('#acText','영업시간과 주차를 안내해 주세요. 일요일은 쉬고 평일 오전 10시부터 오후 8시까지 영업해요. 주차는 무료예요.')
            page.click('#acMake')
            assert len(page.locator('#acRows textarea').all())==3
            assert '휴무' in page.input_value('#acRows textarea >> nth=0')
            page.click('.ownerNav [data-view="상담 테스트"]')
            page.click('#discardSettings')
            page.click('.ownerSub [data-view="개통 전 리허설"]')
            page.wait_for_selector('#rehearsal input')
            assert not page.locator('#rehearsal input').first.is_checked()
            page.click('#rehearsal .primary')
            page.wait_for_selector('.rhStats')
            shot('food-check')
            def home(action):
                page.click('.ownerNav [data-view="내 홈"]')
                page.click('.thMore summary')
                page.click('.journeyCard [data-view="'+action+'"]')
            home('대화형 설정')
            page.select_option('#guideTopic',label='휴무일')
            page.fill('#guideAnswer','매주 일요일은 휴무입니다.')
            page.select_option('#guideTopic',label='마지막 주문')
            page.fill('#guideAnswer','마지막 주문은 오후 7시까지 받습니다.')
            page.click('.ownerNav [data-view="내 홈"]')
            page.click('#keepEditing')
            page.click('#guideForm [type=submit]')
            page.wait_for_selector('#guideTopic option[label*="휴무일 · 작성 중"]',state='attached')
            page.wait_for_timeout(450)
            assert page.input_value('#guideAnswer')=='매주 일요일은 휴무입니다.'
            assert page.locator('#guideTopic option:checked').inner_text()=='휴무일'
            page.click('.ownerNav [data-view="내 홈"]')
            page.click('#discardSettings')
            page.click('.thMore summary')
            page.click('.acSummary [data-view="상담사 만들기"]')
            page.click('[data-saved]:has-text("주차")')
            assert '무료' in page.input_value('#acRows textarea')
            home('말투·목소리')
            page.click('#ddExample')
            assert '다정식당' in page.input_value('[name=greeting]')
            page.click('#ddStyle [type=submit]')
            page.wait_for_selector('#studioAsk')
            page.fill('#question','아기 의자가 있나요?')
            page.click('#studioAsk button.primary')
            page.click('#output .ddLinks button:has-text("답변 개선")')
            page.fill('#ddTopic','아기 의자')
            page.fill('#ddAnswer','아기 의자가 두 개 있습니다.')
            page.click('#ddCheck')
            page.wait_for_selector('#ddResult:has-text("검사 통과")')
            page.click('#ddCheck')
            page.click('.ddSuccess button')
            page.wait_for_selector('#output .reply:has-text("두 개")')
            home('모의 업무')
            page.fill('#ddTask [name=label]','손님 A')
            page.fill('#ddTask [name=note]','식사 2명')
            page.click('#ddSlots button >> nth=0')
            slot=page.input_value('#ddTask [name=slot]')
            assert slot.endswith('T10:00')
            page.click('#ddTask [type=submit]')
            page.click('[data-act=approve]')
            page.click('#ddAction [type=submit]')
            page.click('[data-outbound]')
            page.click('#obStart')
            for key in ('pick','yes','keep'):
                page.click('[data-reply="'+key+'"]')
            page.wait_for_selector('#obResult:has-text("방문 예정")')
            page.goto(url+'/app#models')
            page.click('#obMean')
            page.fill('[name=seconds]','60')
            page.fill('[name=budget]','4000')
            page.check('[name=model][value="2"]')
            page.click('#obAdvice button')
            assert page.is_checked('[name=model][value="0"]')
            page.click('#obPlan [type=submit]')
            page.wait_for_selector('#obStart')
            page.click('[data-case="1"]')
            page.click('#obCreate')
            page.wait_for_selector('#ddTask')
            assert page.input_value('#ddTask [name=kind]')=='다시 전화'
            fit()
            print('PASS owner navigation without deep links, registration, meal business, chat, rehearsal, feedback, slots, simulation, budget')
            for sector,topic in [('여행사','잔금'),('주차장','요금'),('CS 콜센터','배송')]:
                page.click('#logout')
                page.click('#switch')
                page.fill('[name=shop]',sector+' 테스트')
                page.select_option('[name=sector]',label=sector)
                page.fill('[name=login]',secrets.token_hex(6))
                page.fill('[name=password]',secrets.token_urlsafe(24))
                page.click('#account [type=submit]')
                page.click('.thMore summary')
                page.locator('.thMore > div:first-of-type [data-view="상담사 만들기"]').click()
                page.wait_for_selector('#acText')
                assert sector in page.locator('[data-t]').first.inner_text()
                page.click('#acMore')
                assert page.locator('[data-t]').count()==9
                fit()
                page.locator('[data-t]').first.click()
                assert page.input_value('#acRows input >> nth=0')==topic
                page.click('#acBack');page.click('#acReset')
            print('PASS new sector suggestions, expand templates, editable fields')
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
