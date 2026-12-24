"""Check first registration, draft, publication, trial and live homes against an isolated database."""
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
    capture('after')
    for endpoint in ['service', 'salon']:
        page.route('**/api/' + endpoint, lambda r: r.fulfill(status=503, json={'detail':'일시 오류'}), times=1)
        home()
        page.wait_for_selector('.ownerIntro[role=alert]')
        assert not page.locator('.salonBox').count()
        page.click('.ownerIntro [data-view="내 홈"]')
        page.wait_for_selector('#sl-area')
    page.fill('#sl-area', '중앙역 2번 출구 앞')
    page.click('.salonExtras [data-view="상담 지식"]')
    page.click('#keepEditing')
    expect(page.locator('#sl-area')).to_have_value('중앙역 2번 출구 앞')
    step(1)
    page.reload()
    expect(page.locator('h1')).to_contain_text('이어가세요')
    page.wait_for_selector('[data-from=hours]')
    capture('resume')
    page.fill('[data-from=hours]', '09:00')
    page.fill('[data-to=hours]', '18:00')
    page.check('[data-list=off][value="월"]')
    step(2)
    page.click('[data-do=add]')
    page.fill('.slItem [aria-label="서비스명"]', '남성 커트')
    page.fill('.slItem [data-money]', '20000')
    page.fill('.slItem [aria-label="소요 시간(분)"]', '30')
    step(3)
    page.select_option('#sl-mode', '예약 우선')
    page.check('[data-list=channels][value="전화"]')
    page.fill('#sl-change', '전날까지 변경 가능합니다.')
    page.fill('#sl-cancel', '하루 전까지 취소 가능합니다.')
    step(4)
    page.fill('#sl-parking', '주차는 무료입니다.')
    step(5)
    step(6)
    page.check('#slApproval')
    page.click('[data-do=publish]')
    page.wait_for_selector('#question:enabled')
    home()
    expect(page.locator('.ownerSteps [aria-current]')).to_contain_text('상담 테스트')
    page.wait_for_selector('#question:enabled')
    capture('test')
    page.fill('#question', '남성 커트는 얼마인가요?')
    page.click('#studioAsk .primary')
    expect(page.locator('#output')).to_contain_text('20,000', timeout=30000)
    page.wait_for_selector('#recent h3', state='attached')
    home()
    expect(page.locator('.ownerSteps [aria-current]')).to_contain_text('개통 전 점검')
    page.wait_for_selector('#launchPercent', timeout=120000)
    capture('check')
    def live(route):
        response = route.fetch()
        route.fulfill(response=response, json={**response.json(), 'running': True, 'valid': True})
    page.route('**/api/service', live)
    home()
    page.wait_for_selector('.ownerLive')
    capture('live')
    page.route('**/api/service', lambda r: r.fulfill(status=503, json={'detail':'일시 오류'}), times=1)
    home()
    page.wait_for_selector('.ownerIntro[role=alert]')
    page.click('.ownerIntro [data-view="내 홈"]')
    page.wait_for_selector('.ownerLive')
    page.unroute('**/api/service')
    page.click('#logout')
    page.wait_for_selector('#account')
    signup('여행사')
    expect(page.locator('#material')).to_be_visible()
    expect(page.locator('.salonBox')).to_have_count(0)
    assert not errors, errors
    print('PASS', width, 'salon, resume, publish, test, check, simulated live, travel')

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
