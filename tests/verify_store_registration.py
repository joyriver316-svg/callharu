"""Exercise the real portal and isolated MariaDB using development-only phone verification."""
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading


def run():
    os.environ['CALLHARU_CODE_TEST'] = '1'
    from app import callharu_portal as portal, shop_service
    from shared.db import sqlstore
    import uvicorn
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        inbox = Path(folder) / 'sms'
        def deliver(number, body):
            assert number == '01055558888'
            inbox.write_text(re.search(r'[0-9]{6}', body)[0])
        portal.members.texter = lambda: deliver
        os.environ.update(CG_SMS_ALLOW='01055558888', CALLHARU_KAKAO_LOCAL_KEY='')
        portal.DB = Path(folder) / 'registration'
        target = sqlstore.target(portal.DB)
        assert target is None or target['database'].startswith('chqa_')
        with portal.database() as db:
            db.executescript(portal.SCHEMA + portal.lead_alerts.SCHEMA)
            portal.studio_history.migrate(db)
            portal.lead_alerts.lead_receipts.migrate(db)
        shop_service.install(portal)
        sock.bind(('127.0.0.1', 0))
        url = 'http://127.0.0.1:' + str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(portal.app, lifespan='off', log_level='error'))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            subprocess.run([os.getenv('BROWSER_PYTHON', 'python'), __file__, url, str(inbox)], check=True, timeout=185)
        finally:
            server.should_exit = True
            thread.join(5)


def verify(url, inbox):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(locale='ko-KR', viewport={'width': 390, 'height': 844})
        page.set_default_timeout(14000)
        expect.set_options(timeout=14000)
        errors = []
        def shot(name):
            if os.getenv('CLAIM_SHOTS'):
                page.screenshot(path=Path(os.environ['CLAIM_SHOTS']) / (name + '.png'))
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())
        assert page.goto(url + '/').ok
        expect(page.locator('#ownerEntry')).to_have_text('사장님')
        shot('caller-mobile')
        page.set_viewport_size({'width': 1366, 'height': 850})
        shot('caller-desktop')
        page.set_viewport_size({'width': 390, 'height': 844})
        page.click('#callerAccount')
        expect(page.get_by_role('heading', name='고객 로그인')).to_be_visible(timeout=4000)
        page.click('a[href="#enroll"]')
        page.fill('[name=name]', '콜러')
        page.fill('[name=phone]', '01000000088')
        page.click('#send')
        page.fill('[name=code]', page.locator('#note b').inner_text())
        for name in ['password', 'again']:
            page.fill('[name=' + name + ']', 'test-only-caller')
        for name in ['terms', 'privacy']:
            page.check('[name=' + name + ']')
        page.click('button[type=submit]')
        expect(page).to_have_url(url + '/')
        expect(page.locator('#callerAccount')).to_have_text('내 계정')
        expect(page.locator('#ownerEntry')).to_have_text('매장 연결')
        assert page.request.get(url + '/api/me').status == 401
        page.click('#callerAccount')
        page.click('#callerLogout')
        expect(page.locator('#ownerEntry')).to_have_text('사장님')
        assert page.goto(url + '/login').ok
        page.get_by_role('link', name='매장 찾기·등록').click(timeout=5000)
        expect(page).to_have_url(url + '/connect')
        page.get_by_role('link', name='신규 매장 직접 등록').click()
        def fill(field, text):
            page.locator('[name="' + field + '"]').fill(text)
        fill('name', '점주')
        fill('shop', '테스트 헤어')
        fill('address', '서울 종로구 새길 1')
        page.select_option('select[name=sector]', '미용실')
        fill('phone', '01000000092')
        page.click('#send')
        fill('code', page.locator('#note b').inner_text())
        for name in ['password', 'again']:
            fill(name, 'test-only-signup')
        for name in ['terms', 'privacy']:
            page.locator('[name=' + name + ']').check()
        page.click('button[type=submit]')
        expect(page.locator('#ownerAccount')).to_have_text('테스트 헤어')
        shot('owner-mobile')
        page.click('#ownerAccount')
        page.get_by_role('link', name='매장 찾기·등록').click()
        page.fill('#shopSearch', '신규 강남점')
        expect(page.locator('.pickShop')).to_have_count(0)
        expect(page.locator('#shopCount')).to_contain_text('검색 결과가 없습니다')
        page.get_by_role('link', name='신규 매장 직접 등록').click()
        expect(page.locator('[name=shop]')).to_have_value('신규 강남점')
        page.select_option('select[name=sector]', '음식점')
        fill('address', '서울 강남구 도산대로 11')
        page.click('button[type=submit]')
        expect(page.locator('#ownerAccount')).to_have_text('신규 강남점')
        page.set_viewport_size({'width': 1366, 'height': 850})
        page.click('#toCaller')
        expect(page).to_have_url(url + '/')
        expect(page.locator('#ownerEntry')).to_have_text('매장 관리')
        page.click('#ownerEntry')
        expect(page.locator('#ownerAccount')).to_have_text('신규 강남점')
        page.click('#ownerAccount')
        page.get_by_role('link', name='매장 찾기·등록').click()
        expect(page).to_have_url(url + '/connect')
        page.click('#out')
        fill('phone', '01000000092')
        fill('password', 'test-only-signup')
        page.click('button[type=submit]')
        expect(page.locator('.pickShop')).to_have_count(2)
        page.fill('#shopSearch', '종로구')
        expect(page.locator('.pickShop')).to_have_count(1)
        page.locator('.pickShop').click()
        expect(page.locator('#ownerAccount')).to_have_text('테스트 헤어')
        assert not errors, errors
        page.goto(url + '/connect')
        page.click('#out')
        expect(page.locator('input[name=phone]')).to_be_visible()
        old = browser.new_context(base_url=url)
        response = old.request.post('/api/join', headers={'Origin':url,'X-Callharu':'1'},
                                    data=dict(login='prior', password='private-test', shop='하루 분식', sector='음식점'))
        assert response.ok
        legacy = old.new_page()
        legacy.goto(url + '/connect')
        legacy.fill('[name=number]', '01055558888', timeout=6000)
        legacy.fill('[name=address]', '서울 용산구 한길 98')
        legacy.fill('[name=password]', 'private-test')
        legacy.check('[name=consent]')
        legacy.click('button[type=submit]')
        expect(legacy.locator('#withdraw')).to_be_visible()
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(url + '/')
        expect(page.locator('#ownerEntry')).to_have_text('사장님')
        page.fill('#query', '헤어')
        page.click('#ownerEntry')
        shot('owner-menu')
        page.click('a[href="/business"]')
        expect(page).to_have_url(url + '/business')
        page.click('[data-join]')
        expect(page.get_by_role('heading', name='점주 회원가입')).to_be_visible(timeout=5000)
        fill('name', '새 점주')
        fill('phone', '01000000096')
        page.click('#send')
        fill('code', page.locator('#note b').inner_text())
        for name in ['password', 'again']:
            fill(name, 'test-only-join')
        for name in ['terms', 'privacy']:
            page.locator('[name=' + name + ']').check()
        page.click('button[type=submit]')
        page.fill('#shopSearch', '용산구')
        page.click('#searchDirectory')
        expect(page.locator('#places')).to_contain_text('하루 분식')
        if os.getenv('CLAIM_SHOTS'):
            page.screenshot(path=Path(os.environ['CLAIM_SHOTS']) / 'places.png', full_page=True)
        assert '01055558888' not in page.locator('body').inner_text()
        page.click('[data-claim]')
        page.click('#sendClaim')
        expect(page.locator('#claimCode')).to_be_enabled()
        if os.getenv('CLAIM_SHOTS'):
            page.screenshot(path=Path(os.environ['CLAIM_SHOTS']) / 'claim.png', full_page=True)
        page.fill('#claimCode', inbox.read_text())
        page.click('#confirmClaim')
        expect(page.locator('#ownerAccount')).to_have_text('하루 분식')
        page.click('#toCaller')
        expect(page.locator('#ownerEntry')).to_have_text('매장 관리')
        expect(page.locator('#query')).to_have_value('헤어')
        shot('caller-owner')
        page.goto(url + '/business')
        expect(page).to_have_url(url + '/app')
        assert old.request.get('/api/me').status == 401
        assert not errors, errors
        old.close()
        browser.close()
        print('Store registration, search, switching and existing store claim OK')


if __name__ == '__main__':
    verify(sys.argv[1], Path(sys.argv[2])) if len(sys.argv) > 1 else run()
