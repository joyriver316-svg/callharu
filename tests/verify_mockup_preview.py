"""Run with python -B -m tests.verify_mockup_preview (Playwright Chromium)."""
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from labs.mockup import server


def confirm(page, wrong=False):
    page.locator('#send').click()
    submit = page.locator('form button[type=submit]')
    if wrong:
        page.locator('#code').fill('0000')
        submit.click()
        expect(page.locator('#error')).to_contain_text('확인번호')
    page.locator('#fill').click()
    submit.click()


def verify(page, url):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
    page.set_default_timeout(5000)
    page.goto(url + '/')
    switch = page.locator('header .roleSwitch')
    account = page.locator('#ownerAccount')
    expect(switch).to_have_text('사장님')
    page.locator('#query').fill('하루')
    page.locator('[data-action="chat:0"]').first.click()
    expect(page.locator('#sheet')).to_be_visible()
    page.locator('[data-action=end]').click()
    switch.click()
    page.locator('.ownerChoices a[href="/business"]').click()
    page.locator('#industry').select_option('미용실')
    page.locator('#listen').click()
    page.wait_for_function("document.querySelector('audio').currentTime > 0")
    page.locator('a[href="/join"]').click()
    confirm(page)
    expect(page).to_have_url(url + '/connect')
    page.locator('a.alternate').click()
    expect(switch).to_have_text('매장 연결')
    switch.click()
    page.locator('#find').fill('하루')
    expect(page.locator('#results button')).to_have_count(1)
    page.locator('#results button').click()
    confirm(page, wrong=True)
    expect(switch).to_have_text('고객으로 이용')
    expect(account).to_have_text('하루헤어 강남점')
    expect(page.locator('.dayRow')).to_have_count(4)

    page.locator('.daySchedule button').click()
    expect(page).to_have_url(url + '/app#bookings')
    switch.click()
    expect(page.locator('#query')).to_have_value('하루')
    page.locator('[data-action="page:log"]').click()
    expect(page.locator('.record')).to_have_count(1)
    switch.click()
    expect(page).to_have_url(url + '/app#bookings')

    account.click()
    expect(page.locator('[data-shop-index]')).to_have_count(1)
    page.locator('#linkAnother').click()
    page.locator('#results button').last.click()
    confirm(page)
    expect(account).to_have_text('소담 한식당')
    account.click()
    page.locator('[data-shop-index="0"]').click()
    expect(account).to_have_text('하루헤어 강남점')
    account.click()
    page.locator('[data-shop-index="1"]').click()
    expect(account).to_have_text('소담 한식당')
    expect(page.locator('.dayRow').first).to_contain_text('기본 식사')
    page.locator('.dayTitle [data-view="기본정보"]').click()
    name = page.locator('input[name=shop]')
    name.fill('작성 중')
    switch.click()
    page.locator('#keepEditing').click()
    expect(name).to_have_value('작성 중')
    switch.click()
    page.locator('#discardSettings').click()
    expect(page.locator('.record')).to_have_count(1)

    # The chosen start page only affects the root, never a direct booking URL.
    switch.click()
    account.click()
    page.locator('input[name=start][value=owner]').check()
    page.locator('#close').click()
    switch.click()
    expect(page.locator('.record')).to_have_count(1)
    page.goto(url + '/')
    expect(page.locator('.previewToday')).to_be_visible()
    expect(account).to_have_text('소담 한식당')
    account.click()
    page.locator('input[name=start][value=talk]').check()
    page.locator('#close').click()
    page.goto(url + '/app#bookings')
    expect(page.locator('.ownerNav [aria-current]')).to_have_text('예약·업무')
    page.goto(url + '/')
    expect(switch).to_have_text('매장 관리')
    switch.click()
    account.click()
    page.locator('#demoExit').click()
    expect(switch).to_have_text('점주 로그인')
    switch.click()
    expect(page).to_have_url(url + '/login')
    confirm(page)
    expect(account).to_have_text('소담 한식당')
    page.goto(url + '/business')
    expect(page).to_have_url(url + '/app')
    account.click()
    page.locator('#startOver').click()
    expect(switch).to_have_text('사장님')
    page.goto(url + '/app#bookings')
    expect(page).to_have_url(url + '/login#bookings')
    confirm(page)
    page.locator('#results button').first.click()
    confirm(page)
    expect(page).to_have_url(url + '/app#bookings')
    assert not errors, errors


def main():
    server.enable_preview()
    with server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                for width in [390, 1366]:
                    page = browser.new_page(locale='ko-KR', viewport={'width': width, 'height': 844})
                    verify(page, 'http://127.0.0.1:' + str(http.server_port))
                    page.context.close()
                    print('Preview OK', width)
                browser.close()
        finally:
            http.shutdown()


if __name__ == '__main__':
    main()
