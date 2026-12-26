"""Run from the integration root with Python Playwright and Chromium.
Set PORTAL_PYTHON to a separate interpreter with server dependencies if needed.
Only the ephemeral server below receives test data.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

SERVER = """
import socket, sys
from pathlib import Path
import uvicorn
from portal import callharu_portal as portal

portal.DB = Path(sys.argv[1]) / 'portal.sqlite'
portal.ADMIN = portal.DB.with_name('admin.sqlite')
server = uvicorn.Server(uvicorn.Config(portal.app, log_level='error'))
sock = socket.socket()
sock.bind(('127.0.0.1', 0))
sock.listen()
print(sock.getsockname()[1], flush=True)
server.run(sockets=[sock])
"""


def verify(page, url):
    requests, errors = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: requests.append(r) if r.url.endswith('/studio-guide') else None)
    page.set_default_timeout(6000)
    page.goto(url + '?join')
    page.fill('[name=shop]', '테스트 미용실')
    page.fill('[name=login]', 'fixture' + str(page.viewport_size['width']))
    page.fill('[name=password]', 'fixture-password')
    page.click('#account button')
    page.wait_for_selector('#sl-area')

    def go(name):
        page.locator(f'[data-view="{name}"]:visible').first.click()

    go('상담 지식')
    page.wait_for_selector('#launchPercent')
    go('상담 규정')
    page.fill('[name=shop]', '새 상호')
    page.click('#more')
    page.fill('.rule input', '가격')
    page.fill('.rule textarea', '커트는 2만 원입니다.')
    go('상담 테스트')
    page.click('#keepEditing')
    assert page.input_value('[name=shop]') == '새 상호'
    assert page.input_value('.rule textarea') == '커트는 2만 원입니다.'
    page.route('**/api/profile', lambda r: r.fulfill(status=503, json={'detail': '저장 실패'}), times=1)
    go('내 홈')
    page.click('#saveSettings')
    expect(page.locator('#settings .error').first).to_have_text('저장 실패')
    assert page.input_value('.rule textarea') == '커트는 2만 원입니다.'
    go('성과 분석')
    page.click('#discardSettings')
    go('상담 성장')
    page.click('#growthTest')
    expect(page.locator('h1')).to_have_text('추가 상담 자료')
    expect(page.locator('#material')).to_be_in_viewport()
    for i in range(20):
        go(['대화형 설정', '상담 테스트', '상담 지식', '개통 전 리허설'][i % 4])
        page.wait_for_selector('#launchPercent')
    assert len(requests) == 1, len(requests)

    go('상담 규정')
    assert page.input_value('[name=shop]') == '테스트 미용실'
    assert not page.locator('.rule').count()
    page.fill('[name=shop]', '새 상호')
    page.click('#more')
    page.fill('.rule input', '가격')
    page.fill('.rule textarea', '커트는 2만 원입니다.')
    go('상담 테스트')
    page.click('#saveSettings')
    page.wait_for_selector('#launchPercent')
    assert len(requests) == 2
    expect(page.locator('#ownerAccount')).to_have_text('새 상호')
    page.fill('#question', '커트 가격은 얼마인가요?')
    page.click('#studioAsk .primary')
    expect(page.locator('#output')).to_contain_text('커트는 2만 원입니다.')
    go('상담 이력')
    expect(page.locator('#body')).to_contain_text('커트는 2만 원입니다.')

    page.clock.install()
    page.route('**/api/studio-guide', lambda r: r.fulfill(status=429, json={'detail': '요청 제한'}), times=1)
    go('상담 규정')
    page.select_option('[name=voice]', 'M1')
    page.click('#settings [type=submit]')
    expect(page.locator('#retryGuide')).to_be_disabled()
    go('대화형 설정')
    expect(page.locator('#retryGuide')).to_be_disabled()
    assert len(requests) == 3
    page.clock.fast_forward(61000)
    page.click('#retryGuide')
    page.wait_for_selector('#launchPercent')
    assert len(requests) == 4
    assert not errors, errors
    print('PASS', page.viewport_size, 'draft, failure, discard, growth, reuse, save, chat, retry')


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
                verify(page, f'http://127.0.0.1:{port}/app')
                page.close()
            browser.close()
        finally:
            server.terminate()
            server.wait()
