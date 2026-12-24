"""Check app-only indexing headers and tab titles against an isolated database."""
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
    for path in ('/app', '/app?join', '/portal', '/leads', '/portal/work.js'):
        response = page.request.get(url + path)
        assert response.ok, path
        expected = 'noindex' if path.startswith('/app') else None
        assert response.headers.get('x-robots-tag') == expected, path
        assert response.headers['cache-control'] == 'no-store'

    def title(label):
        expect(page).to_have_title(label + ' · 콜하루')

    def go(name):
        page.locator(f'[data-view="{name}"]:visible').first.click()

    page.goto(url + '/portal')
    page.wait_for_selector('#faq')
    expect(page).to_have_title('Answerly · 우리 가게 AI 상담사')
    assert not page.locator('meta[name=robots]').count()
    page.goto(url + '/app')
    title('고객 로그인')
    page.click('#switch')
    title('우리 가게 등록')
    page.fill('[name=shop]', '테스트 미용실')
    page.fill('[name=login]', 'fixture' + str(page.viewport_size['width']))
    page.fill('[name=password]', 'fixture-password')
    page.click('#account button')
    title('시작 홈')
    labels = {'미용실 간편 설정': '매장 정보 등록', '상담 지식': '추가 상담 자료', '상담 규정': '규정·목소리', '상담 이력': '테스트 기록', '상담 테스트': '전화 테스트', '개통 전 리허설': '준비 점검', '개통 관리': '상담 시작',
              '운영 대시보드': '오늘 현황', '성과 분석': '상담 성과', '상담 성장': '음성 검증', '학습 이력': '답변 변경 이력', '고객 문의함': '고객 요청', '확인할 상담': '확인할 테스트'}
    menus = [
        '미용실 간편 설정', '상담 지식', '대화형 설정', '상담 규정', '상담 테스트',
        '상담 이력', '확인할 상담', '개통 전 리허설', '운영 대시보드', '고객 문의함',
        '개통 관리', '성과 분석', '상담 성장', '학습 이력', '요금제·사용량', '계정과 알림',
    ]
    titles = {page.title()}
    for name in menus:
        go(name)
        title(labels.get(name, name))
        titles.add(page.title())
    assert len(titles) == 17
    page.go_back()
    title('요금제·사용량')
    page.go_forward()
    title('계정과 알림')
    page.reload()
    title('계정과 알림')
    page.goto(url + '/app#weekly')
    title('주간 성장 리포트')
    page.keyboard.press('Escape')
    title('상담 성장')
    page.goto(url + '/app#monthly')
    page.wait_for_selector('#mrPeriod')
    title('월간 경영 리포트 · ' + page.input_value('#mrPeriod'))
    go('성과 분석')
    title('성과 분석')
    assert not errors, errors
    print('PASS', page.viewport_size, 'indexing, account, 17 titles, navigation, reports')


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
