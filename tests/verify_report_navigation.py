"""Check direct report forms, accessible menus, status recovery, and Pretendard against an isolated database."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify_p1 import SERVER


def verify(page, url):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    width = page.viewport_size['width']

    def capture(name):
        if os.getenv('SCREEN_DIR'):
            page.screenshot(path=str(Path(os.environ['SCREEN_DIR']) / f'{name}{width}.png'))

    def home():
        page.click('.ownerNav [data-view="내 홈"]')

    def signup(sector):
        page.goto(url + '/app?join')
        page.fill('[name=shop]', '테스트 매장')
        page.select_option('[name=sector]', sector)
        page.fill('[name=login]', ('hair' if sector == '미용실' else 'travel') + str(width))
        page.fill('[name=password]', 'fixture-password')
        page.click('#account button')
        page.wait_for_selector('.ownerIntro')

    def step(i):
        page.click(f'.slSteps [data-step="{i}"]')
        page.wait_for_selector(f'.slSteps [data-step="{i}"][aria-pressed=true]')

    signup('미용실')
    expect(page.locator('#sl-area')).to_be_visible()
    expect(page.locator('#knowledgeForm,#studioAsk')).to_have_count(0)
    expect(page.locator('.salonExtras')).to_contain_text('추가 상담 자료')
    assert page.locator('.slFoot .primary').bounding_box()['y'] < 720
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.evaluate('document.fonts.ready')
    assert page.evaluate("[...document.fonts].some(f=>f.family==='Pretendard'&&f.status==='loaded')")
    changes = []
    page.on('request', lambda r: changes.append(r.url) if r.method == 'POST' and '/automation' in r.url else None)
    page.click('#ownerAccount')
    for kind, form in [('weekly', '#autoForm'), ('monthly', '#mrForm')]:
        trigger = page.locator(f'[data-report="{kind}"]')
        trigger.click()
        expect(page.locator(form)).to_be_visible()
        assert page.url.endswith('#account')
        page.keyboard.press('Escape')
        expect(page.locator('#modal')).to_be_hidden()
        assert not changes
    page.route('**/api/automation', lambda r: r.fulfill(status=503, json={'detail':'일시 오류'}), times=1)
    page.click('[data-report=weekly]')
    page.click('#retryReport')
    page.select_option('#autoForm [name=weekday]', '4')
    page.click('#autoForm [type=submit]')
    expect(page.locator('#modal')).to_be_hidden()
    page.click('[data-report=weekly]')
    expect(page.locator('#autoForm [name=weekday]')).to_have_value('4')
    page.keyboard.press('Escape')
    page.click('[data-report=monthly]')
    page.click('#mrForm [type=submit]')
    expect(page.locator('#modal')).to_be_hidden()
    assert len(changes) == 2 and all(x.endswith('/automation') for x in changes)
    page.click('.ownerNav [data-view="성과 분석"]')
    page.click('#monthlyOpen')
    page.click('#mrSend')
    expect(page.locator('#mrForm')).to_be_visible()
    page.keyboard.press('Escape')
    page.click('[data-view="상담 성장"]')
    page.click('#scheduleEdit')
    expect(page.locator('#autoForm [name=weekday]')).to_have_value('4')
    page.keyboard.press('Escape')
    page.click('.ownerNav [data-view="미용실 간편 설정"]')
    if width < 960:
        page.focus('#subToggle')
        page.keyboard.press('Enter')
        expect(page.locator('#subToggle')).to_have_attribute('aria-expanded','true')
        buttons = page.locator('.ownerSub button')
        assert buttons.count() == 8
        for i in range(8):
            expect(buttons.nth(i)).to_be_focused()
            box = buttons.nth(i).bounding_box()
            assert 0 <= box['x'] and box['x'] + box['width'] <= width
            if i < 7:
                page.keyboard.press('Tab')
        page.keyboard.press('Escape')
        expect(page.locator('#subToggle')).to_be_focused()
        page.click('#subToggle')
        page.click('.ownerSub [data-view="개통 전 리허설"]')
        expect(page.locator('.ownerSub [aria-current]')).to_be_in_viewport(ratio=0.98)
    page.route('**/api/service', lambda r: r.fulfill(status=503, json={'detail':'일시 오류'}), times=1)
    home()
    expect(page.locator('.lastStatus')).to_contain_text('마지막 확인')
    assert not page.locator('.salonBox').count()
    page.click('.ownerIntro button')
    expect(page.locator('#sl-area')).to_be_visible()
    assert not errors, errors
    print('PASS', width, 'reports, menu, status, font')

if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        server = subprocess.Popen(
            [os.getenv('PORTAL_PYTHON', sys.executable), '-B', '-c', SERVER, folder],
            cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
        )
        try:
            port = int(server.stdout.readline())
            browser = pw.chromium.launch()
            for width in (390, 1440, 320):
                page = browser.new_page(viewport={'width': width, 'height': 844})
                verify(page, f'http://127.0.0.1:{port}')
                page.close()
            browser.close()
        finally:
            server.terminate()
            server.wait()
