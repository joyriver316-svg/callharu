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
            page.set_viewport_size({'width':1366,'height':900})
            def route(name):
                page.goto(url+'/app#'+name)
            def submit(sel):
                page.click(sel+' [type=submit]')
            route('style')
            page.click('#discardSettings')
            page.fill('[name=greeting]','소리 헤어에 오신 것을 환영합니다.')
            page.check('[name=tone][value=친절]')
            page.select_option('#ddStyle [name=voice]','M1')
            page.select_option('#ddStyle [name=speed]','0.9')
            assert '감사합니다' in page.inner_text('#ddReply')
            assert page.locator('#ddListen').is_disabled()
            shot('style')
            submit('#ddStyle')
            page.wait_for_selector('#output .reply:has-text("환영합니다")')
            def ask(q,t):
                page.fill('#question',q)
                page.press('#question','Enter')
                page.wait_for_selector('#output .reply:has-text("'+t+'")')
            ask('영업시간','감사합니다')
            ask('와이파이 있나요?','담당자 확인')
            page.wait_for_timeout(350)
            page.fill('#question','와이파이 있나요')
            page.press('#question','Enter')
            page.locator('#output .query').nth(2).wait_for()
            page.wait_for_timeout(350)
            route('quality')
            page.wait_for_selector('#ddFix')
            assert '2회' in page.inner_text('.ddList')
            page.fill('#ddTopic','와이파이')
            page.fill('#ddAnswer','와이파이는 무료입니다.')
            page.click('#ddCheck')
            page.wait_for_selector('#ddResult:has-text("검사 통과")')
            shot('quality')
            page.click('#ddCheck')
            page.wait_for_selector('.ddSuccess:has-text("2건")')
            route('test')
            ask('와이파이 있나요?','무료입니다')
            print('PASS style preview and real answer, quality group, verify and retest')
            route('tasks')
            page.wait_for_selector('#ddList .ddEmpty')
            def add(label,slot):
                page.fill('#ddTask [name=label]',label)
                page.fill('#ddTask [name=note]','커트 한 명')
                page.fill('#ddTask [name=slot]',slot)
                submit('#ddTask')
            def action(name,slot=None):
                page.click('[data-act="'+name+'"]')
                if slot:page.fill('#ddAction [name=slot]',slot)
                submit('#ddAction')
                page.wait_for_selector('#ddAction',state='hidden')
            add('고객 A','2099-04-20T14:00')
            page.wait_for_selector('[data-act=approve]')
            action('approve')
            page.wait_for_selector('[data-act=finish]')
            add('고객 B','2099-04-20T14:15')
            page.wait_for_selector('#ddTask .error:has-text("겹칩니다")')
            shot('tasks')
            page.set_viewport_size({'width':375,'height':812});fit();shot('tasks-mobile')
            action('move','2099-04-20T15:00')
            page.wait_for_selector('[data-act=approve]')
            action('cancel')
            page.wait_for_selector('#ddList .tag:has-text("취소")')
            submit('#ddTask')
            page.wait_for_selector('[data-act=approve]')
            action('approve')
            action('finish')
            page.wait_for_selector('#ddList .tag:has-text("완료")')
            route('style')
            page.wait_for_selector('#ddStyle');fit()
            assert page.input_value('#ddStyle [name=voice]')=='M1'
            route('quality')
            page.wait_for_selector('.ddStats');fit()
            print('PASS approval, overlap, move, cancellation, completion, responsive layouts')
            headers={'Origin':url,'X-Callharu':'1'}
            def post(ctx,endpoint,**data):
                return ctx.post(url+'/api/'+endpoint,headers=headers,data=data)
            session=page.request
            assert post(session,'speak',personal=True,chat=True,question='주차 안내를 해주세요').json()['review']==False
            trial=post(session,'speak',personal=True,chat=True,question='다른 안내를 해주세요').json()
            assert trial['review']
            profile=session.get(url+'/api/me').json()['profile']
            unsafe=post(session,'dev-improve',action='save',id=trial['id'],topic='안내',answer='안내 예시입니다.',base=profile['rules'])
            assert unsafe.status==409 and '규정 연결' in unsafe.json()['detail']
            assert session.get(url+'/api/me').json()['profile']==profile
            call=post(session,'dev-tasks',action='add',kind='다시 전화',slot='2099-04-20T16:00',minutes=15,label='고객 C',note='테스트')
            assert call.ok
            ticket=post(session,'dev-tasks',action='add',kind='직원 확인',label='고객 D',note='테스트')
            assert ticket.ok
            own=ticket.json()['items'][0]
            other=browser.new_context()
            assert post(other.request,'dev-tasks',action='list').status==401
            assert post(other.request,'join',login='testother',password=secrets.token_urlsafe(22),shop='다른 매장',sector='미용실').ok
            assert post(other.request,'dev-tasks',action='list').json()['items']==[]
            assert post(other.request,'dev-tasks',action='cancel',id=own['id'],revision=own['revision']).status==404
            assert post(other.request,'dev-improve',action='recheck',id=trial['id']).status==409
            assert post(session,'dev-tasks',action='approve',id=own['id'],revision=own['revision']).ok
            assert post(session,'dev-tasks',action='cancel',id=own['id'],revision=own['revision']).status==409
            post_before=post(session,'dev-tasks',action='list').json()['items']
            # The model comparison must change only the local simulation.
            route('models')
            page.wait_for_selector('#obPlan')
            page.fill('[name=calls]','100')
            page.fill('[name=seconds]','90')
            page.fill('[name=rate1]','25')
            page.fill('[name=budget]','3000')
            page.check('[name=model][value="1"]')
            assert '3,750원' in page.inner_text('#obCost1')
            assert '750원' in page.inner_text('.obModel:has(:checked) .obOver')
            fit();shot('models-mobile')
            page.set_viewport_size({'width':1366,'height':900})
            page.evaluate('window.scrollTo({top:0,behavior:"instant"})')
            shot('models')
            submit('#obPlan')
            page.wait_for_selector('#obStart')
            assert not page.locator('#obModel').count()
            assert post(session,'dev-outbound',action='open').json()['plan']['model']==1
            def reply(key):
                page.click('[data-reply="'+key+'"]')
            def finish(result):
                page.wait_for_selector('#obResult:has-text("'+result+'")')
            page.click('#obStart')
            reply('pick')
            reply('yes')
            reply('rule-0')
            page.wait_for_selector('#obThread:has-text("10시")')
            shot('outbound')
            reply('change')
            finish('변경 요청')
            page.click('#obResult button:has-text("대기 업무")')
            page.wait_for_selector('#ddTask')
            page.wait_for_selector('#ddList:has-text("변경 요청")')
            page.click('#ddList [data-outbound]')
            page.wait_for_selector('#obStart')
            assert page.input_value('#obTask')==str(own['id'])
            page.click('#obStart')
            reply('pick')
            reply('stop')
            finish('수신 거부')
            assert page.locator('#obResult button').count()==0
            page.click('[data-case="2"]')
            page.click('#obStart')
            reply('pick')
            reply('yes')
            reply('bad')
            finish('불만 접수')
            page.set_viewport_size({'width':375,'height':812})
            page.click('#obStart')
            reply('miss')
            finish('부재중')
            fit();shot('outbound-mobile')
            page.reload()
            page.wait_for_selector('#obHistory details')
            assert page.locator('#obHistory details').count()==4
            own_data=post(session,'dev-outbound',action='open').json()
            assert own_data['history'][0]['cost']==0 and own_data['plan']['rates'][1]==25
            jobs=post(session,'dev-tasks',action='list').json()['items']
            assert all(t in jobs for t in post_before)
            added=[t for t in jobs if t not in post_before]
            assert len(added)==3 and all(t['kind']=='직원 확인' and t['state']=='대기' for t in added)
            assert session.get(url+'/api/me').json()['profile']==profile
            assert not post(other.request,'dev-outbound',action='open').json()['history']
            import uuid
            req=dict(action='simulate',task=own['id'],revision=own['revision']+1,scenario='상담 회신',
                     token=str(uuid.uuid4()),path=['pick','yes','done'],model=1)
            assert post(other.request,'dev-outbound',**req).status==409
            assert post(session,'dev-outbound',**dict(req,path=['pick','stop','yes'])).status==422
            assert post(session,'dev-outbound',**req).json()['result']=='문의 해결'
            assert post(session,'dev-outbound',**req).ok
            assert len(post(session,'dev-outbound',action='open').json()['history'])==5
            print('PASS model costs, scripts, saved rules, linked task, refusal, no-answer, follow-up, isolation, idempotency')
            route('models')
            page.click('#obMean')
            assert int(page.input_value('[name=seconds]'))>0
            assert int(page.input_value('[name=seconds]'))!=90
            print('PASS estimated duration from connected simulations')
            other.close()
            print('PASS account isolation, protected rule matches, callback, staff task, stale change')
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
