"""P2 browser regression tests. Same isolated server and prerequisites as verify_p1.py."""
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
    page.goto(url + '?join')
    page.fill('[name=shop]', '테스트 미용실')
    page.fill('[name=login]', 'fixture' + str(page.viewport_size['width']))
    page.fill('[name=password]', 'fixture-password')
    page.click('#account button')
    page.wait_for_selector('#sl-area')
    page.click('.salonExtras [data-view="상담 지식"]')
    page.wait_for_selector('#material')

    def go(name):
        page.locator(f'[data-view="{name}"]:visible').first.click()

    def title(name):
        expect(page.locator('h1')).to_have_text(name)

    page.evaluate('document.fonts.ready')
    # Pretendard is now required on the owner portal, including form controls.
    assert page.evaluate("document.fonts.check('16px Pretendard', '매장 정보')")
    assert page.evaluate("[document.body, ...document.querySelectorAll('input,textarea,button,select')].every(el=>getComputedStyle(el).fontFamily.startsWith('Pretendard'))")
    page.route('**/api/knowledge', lambda r: r.fulfill(status=503, json={'detail': '저장 실패'}), times=1)
    page.fill('#material', '남성 커트는 2만 원입니다.')
    page.click('#knowledgeForm [type=submit]')
    expect(page.locator('#knowledgeError')).to_have_text('저장 실패')
    expect(page.locator('#material')).to_be_focused()
    assert page.input_value('#material') == '남성 커트는 2만 원입니다.'
    page.click('#knowledgeForm [type=submit]')
    title('상담 테스트')
    expect(page.locator('.knowledge .tag')).to_have_text('등록 자료 1/30 · 보완 답변 0개')
    go('대화형 설정')
    page.select_option('#guideTopic', '영업시간', timeout=120000)
    page.fill('#guideAnswer', '오전 아홉 시부터 오후 여섯 시까지입니다.')
    page.click('#guideForm [type=submit]')
    expect(page.locator('.knowledge .tag')).to_have_text('등록 자료 1/30 · 보완 답변 1개')

    page.goto(url + '#usage')
    title('요금제·사용량')
    go('미용실 간편 설정')
    go('상담 지식')
    go('미용실 간편 설정')
    title('매장 정보 등록')
    assert page.url.endswith('#salon')
    page.reload()
    title('매장 정보 등록')
    page.go_back()
    title('추가 상담 자료')
    page.go_forward()
    title('매장 정보 등록')
    page.click('.slImport summary')
    expect(page.get_by_label('매장 정책 또는 메모')).to_be_visible()
    page.click('.slSteps [data-step="6"]')
    page.click('[data-jump="area"]')
    expect(page.locator('#sl-area')).to_be_focused()
    go('상담 규정')
    page.fill('[name=shop]', '편집중')
    page.go_back()
    page.click('#keepEditing')
    assert page.url.endswith('#rules')
    assert page.input_value('[name=shop]') == '편집중'
    page.go_back()
    page.click('#discardSettings')
    title('매장 정보 등록')
    page.goto(url + '#weekly')
    page.wait_for_selector('#modal[open]')
    page.keyboard.press('Escape')
    title('상담 성장')
    page.goto(url + '#monthly')
    page.wait_for_selector('#mrPeriod')
    page.reload()
    page.wait_for_selector('#mrPeriod')
    go('성과 분석')
    page.wait_for_selector('#monthlyOpen')
    page.goto(url + '#trial')
    page.wait_for_selector('.ownerIntro')
    assert not errors, errors
    print('PASS', page.viewport_size, 'font, focus, counts, navigation, draft, salon, reports')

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
