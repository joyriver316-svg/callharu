"""Mobile browser, real service-code database and isolated portal. No carrier or tel: navigation."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading


def run():
    import uvicorn
    from admin.policies import policy_center as policies
    from app import callharu_portal as portal
    from phone.inbound import service_codes, talk_calls
    from shared.db import sqlstore
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, socket.socket() as sock:
        portal.DB = Path(folder) / 'portal'
        policies.DB = Path(folder) / 'center'
        for path in (portal.DB, policies.DB):
            target = sqlstore.target(path)
            assert not target or target['database'].startswith('chqa_')
        os.environ.update(CALLHARU_CODE_TEST='1', CG_KAT_SECRET='browser-test', CG_KAT_SECRET_FILE='', OPENAI_API_KEY='test',
                          CALLHARU_TALK_LANGUAGES='ko,ja', CALLHARU_TALK_NUMBER='07012345678',
                          CALLHARU_TALK_SHOPS=json.dumps({'0017':dict(project=42, name='봄날 미용실 강남점'),
                                                          '9999':dict(project=99, name='비활성 매장')}))
        portal.members.texter = lambda: None
        with portal.database() as db:
            db.executescript(portal.SCHEMA + portal.lead_alerts.SCHEMA)
        with policies.connection(True) as db:
            db.execute("""INSERT INTO projects(id,company,site,category,greeting,active)
                          VALUES(42,'테스트','내부 관리용','미용실','안녕하세요',1)""")
        service_codes.add('0017',42,'internal')
        assert set(talk_calls.directory()) == {'0017'}
        sock.bind(('127.0.0.1', 0))
        url = 'http://127.0.0.1:' + str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(portal.app, lifespan='off', log_level='error'))
        thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            subprocess.run([os.getenv('BROWSER_PYTHON','python'), __file__, url], check=True, timeout=100)
            result = talk_calls.receive(portal,'01000008888','07012345678','from-browser')
            assert result == dict(kind='match', language='ja', code='0017', project=42), result
            print('Browser to inbound route OK')
        finally:
            server.should_exit = True
            thread.join(5)


def verify(url):
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(locale='ko-KR', viewport={'width':390, 'height':844})
        page.add_init_script("""window.dialed = [];
            document.addEventListener("click",event=>{
                const link=event.target.closest("a[href^='tel:']");
                if(link){event.preventDefault();window.dialed.push(link.getAttribute('href'))}
            },true)""")
        page.set_default_timeout(15000)
        errors = []
        page.on('pageerror',lambda e: errors.append(str(e)))
        def shot(name):
            if os.getenv('TALK_SHOTS'):
                page.screenshot(path=Path(os.environ['TALK_SHOTS']) / (name+'.png'))
        page.goto(url)
        expect(page.locator('#realShops strong')).to_have_text('봄날 미용실 강남점',timeout=12000)
        expect(page.locator('a[href^="tel:"]')).to_have_count(0)
        shot('live-directory')
        page.fill('#query', '봄날')
        for turn in range(2):
            page.click('.realShop button')
            page.select_option('#realPhone select','ja')
            page.fill('#realPhone [name=phone]','01000008888')
            with page.expect_response(lambda r:r.url.endswith('/api/talk/phone')) as sent:
                page.click('#dialVerify')
            assert sent.value.ok, sent.value.status
            page.fill('#realPhone [name=otp]',re.search('[0-9]{6}',page.inner_text('#realPhone [role=status]'))[0])
            shot('live-verify' if turn else 'mobile-verify')
            if not turn:
                page.route('**/api/talk/phone',lambda r:r.fulfill(json=dict(ready=False,number='07012345678')),times=1)
                page.click('#realPhone [type=submit]')
                expect(page.locator('#realPhone [role=alert]')).not_to_be_empty()
                assert page.evaluate('window.dialed') == []
                expect(page.locator('#realDial a')).to_have_count(0)
            page.click('#realPhone [type=submit]')
            expect(page.locator('#realDial a')).to_have_attribute('href','tel:07012345678',timeout=12000)
            expect(page.locator('#realDial strong')).to_contain_text('日本語')
            assert page.evaluate('window.dialed') == ['tel:07012345678']
            shot('live-ready' if turn else 'mobile-ready')
            if not turn:
                page.reload()
                page.click('.realShop button')
                page.click('#realDial button')
                expect(page.locator('#realDial')).to_have_count(0)
                page.set_viewport_size({'width':1280,'height':820})
        assert not errors, errors
        browser.close()


if __name__=='__main__':
    run() if len(sys.argv)==1 else verify(*sys.argv[1:])
