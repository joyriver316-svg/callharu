"""Check draft navigation and narrow business hours against an isolated database."""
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
    def go(name):
        page.locator(f'[data-view="{name}"]:visible').first.click()

    page.goto(url + '/app?join')
    page.fill('[name=shop]', '테스트 미용실')
    page.fill('[name=login]', 'fixture' + str(page.viewport_size['width']))
    page.fill('[name=password]', 'fixture-password')
    page.click('#account button')
    page.wait_for_selector('#sl-area')
    writes = []

    def check_write(request):
        if request.method != 'POST':
            return
        if request.url.endswith('/api/knowledge') or (
            request.url.endswith('/api/salon') and request.post_data_json['action'] != 'get'
        ):
            writes.append(request.url)

    page.on('request', check_write)
    go('상담 지식')
    for screen, field, text in [('상담 지식', '#material', '커트는 2만 원입니다.'),
                                ('미용실 간편 설정', '#sl-area', '중앙역 2번 출구')]:
        go(screen)
        page.fill(field, text)
        address = page.url
        for dest in ['상담 테스트', '내 홈', 'back', 'logout']:
            if dest == 'back':
                page.go_back()
            elif dest == 'logout':
                page.click('#logout')
            else:
                go(dest)
            page.click('#keepEditing')
            assert page.input_value(field) == text and page.url == address
        assert page.evaluate("!window.dispatchEvent(new Event('beforeunload',{cancelable:true}))")
        go('상담 테스트')
        page.click('#discardSettings')
        go(screen)
        expect(page.locator(field)).to_have_value('')
    assert not writes, writes

    page.fill('#sl-area', '중앙역 2번 출구')
    page.click('[data-do="save"]')
    expect(page.locator('#toast')).to_contain_text('저장했습니다')
    go('상담 지식')
    go('미용실 간편 설정')
    expect(page.locator('#sl-area')).to_have_value('중앙역 2번 출구')
    page.click('.slImport summary')
    page.fill('#slRaw', '영업시간 메모')
    page.click('.slSteps [data-step="1"]')
    page.wait_for_selector('[data-from=hours]')
    page.click('.slSteps [data-step="0"]')
    expect(page.locator('#slRaw')).to_have_value('영업시간 메모')
    page.fill('#slRaw', '')
    go('상담 지식')
    page.fill('#material', '커트는 2만 원입니다.')
    page.click('[data-mode="문서"]')
    go('상담 테스트')
    page.click('#keepEditing')
    page.click('[data-mode="텍스트"]')
    expect(page.locator('#material')).to_have_value('커트는 2만 원입니다.')
    page.fill('#material', '')

    # Only simulate the enabled configuration UI. Never submit a service change.
    def enable_hours(route):
        response = route.fetch()
        route.fulfill(response=response, json={**response.json(), 'valid': True})

    page.route('**/api/service', enable_hours)
    go('운영 대시보드')
    go('개통 관리')
    start, end = (page.get_by_label('시작 시간'), page.get_by_label('종료 시간'))
    all_day = page.locator('[name=allDay]')
    for width in (320, 360, 375, 390, 420, 1440):
        page.set_viewport_size({'width': width, 'height': 844})
        for a, b in [('09:05', '18:45'), ('22:35', '02:15')]:
            start.fill(a)
            end.fill(b)
            assert start.input_value() == a and end.input_value() == b
            assert min(el.bounding_box()['width'] for el in (start, end)) >= 116
        all_day.check()
        expect(start).to_be_hidden()
        all_day.uncheck()
        expect(end).to_have_value('02:15')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors, errors
    print('PASS', address, 'draft, history, exit, no writes, save, memo, hours')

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
