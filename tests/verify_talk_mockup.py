"""Run with python tests/verify_talk_mockup.py [standalone.html] and Playwright Chromium."""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

target = (Path(sys.argv[1]) if len(sys.argv) > 1 else
          Path(__file__).resolve().parents[1] / 'talk/index.html').resolve()


def verify(browser):
    page = browser.new_page(locale='ja-JP', viewport={'width': 390, 'height': 844})
    page.set_default_timeout(2500)
    failures = []
    page.on('pageerror', lambda error: failures.append(str(error)))
    page.on('request', lambda r: failures.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
    page.on('websocket', lambda ws: failures.append(ws.url))
    page.goto(target.as_uri())

    def click(action):
        dialog = page.locator('dialog[open]')
        scope = dialog if dialog.count() else page
        scope.locator(f'[data-action="{action}"]:visible').first.click()

    def count(n):
        assert page.locator('#rows article').count() == n
        assert page.locator('#markers button.marker').count() == n

    def fits():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.evaluate("""[...document.querySelectorAll('header,nav,#filters,#rows,.panel,.records,dialog[open]')]
                                  .every(e=>e.scrollWidth <= e.clientWidth+1)""")

    assert page.locator('html').get_attribute('lang') == 'ja'
    assert page.locator('.brand img').evaluate("e => e.complete && e.naturalWidth === 240")
    assert page.evaluate("document.fonts.ready.then(()=>[...document.fonts].some(f=>f.family==='Pretendard' && f.status==='loaded'))")
    count(5)
    locales = ['ko', 'en', 'ja', 'zh-Hans', 'zh-Hant', 'vi', 'th']
    assert page.evaluate("Object.values(copy).every(s=>s.split('|').length===locales.length && s.split('|').every(Boolean))")
    assert page.evaluate("""shops.every(s=>locales.every((_,i)=>i===0 ||
        (s.names[i] && s.names[i]!==s.name && s.addresses[i]!==s.street)))""")
    for i, locale in enumerate(locales):
        page.set_viewport_size({'width': 320, 'height': 640})
        click('langs')
        assert page.locator('dialog .option svg.flag').count() == len(locales)
        click(f'lang:{i}')
        assert page.locator('html').get_attribute('lang') == locale
        assert page.locator('header .lang svg.flag').count() == 1
        assert page.locator('header .lang span').get_attribute('lang') == locale
        click('help')
        assert page.locator('.help-row').count() == 5
        assert page.inner_text('#dialog-title') == page.evaluate('helpSteps[locales[lang]][0]')
        fits()
        click('close')
        if locale == 'en':
            assert page.locator('article .channels').first.locator('button').all_text_contents() == ['AI Chat','AI Voice','AI Call']
            click('chat:0')
            page.fill('#message', 'Where are you?')
            page.press('#message', 'Enter')
            assert '402, Gangnam-daero' in page.inner_text('#transcript')
            click('end')
            page.reload()
        if locale == 'ko':
            assert page.locator('article[data-shop="2"] .channels button').count() == 1
        count(8 if locale == 'ko' else 5)
        if locale != 'ko':
            name, address = page.evaluate("[shopName(shops[0]),streetName(shops[0])]")
            for query in [name, address, '하루헤어', '강남대로 402']:
                page.fill('#query', query)
                count(1)
            page.fill('#query','')
            row = page.locator('#rows article').first.inner_text()
            assert all(part in row for part in (name, '하루헤어 강남점', address, '강남대로 402'))
            assert name in page.locator('#pin0').text_content()
            assert '하루헤어 강남점' in page.locator('#pin0').text_content()
            click('page:map')
            assert page.evaluate("""[...document.querySelectorAll('.marker')].every(el=>{
                const r=el.getBoundingClientRect()
                return r.left>=0 && r.right<=innerWidth && r.top>=document.querySelector('#map').getBoundingClientRect().top
            })""")
            assert page.evaluate("""[...document.querySelectorAll('.marker')].map(m=>m.getBoundingClientRect())
               .every((a,i,boxes)=>boxes.slice(i+1).every(b=>
                 a.right<=b.left || a.left>=b.right || a.bottom<=b.top || a.top>=b.bottom))""")
            click('shop:0')
            assert all(part in page.inner_text('dialog') for part in (name, address, '하루헤어 강남점', '강남대로 402'))
            click('close')
            click('page:home')
            assert not page.locator('.marker:not(.partner), #rows .tag:not(.ai)').count()
            assert page.locator('.filter-note').is_visible()
            click('dial:0')
            warning = page.evaluate("t('staffOnly')")
            assert warning in page.locator('dialog [data-action="call:0"]').inner_text()
            assert warning not in page.locator('dialog [data-action="direct:0"]').inner_text()
            click('call:0')
            assert warning in page.inner_text('#dialog-title')
            click('close')
        fits()
        click('page:mine')
        fits()
        click('booking:0')
        if locale != 'ko':
            assert name in page.inner_text('dialog') and address in page.inner_text('dialog')
        fits()
        click('close')
        click('page:home')
    page.fill('#query', '카페 오브')
    count(0)
    click('reset')
    count(5)
    click('langs')
    click('lang:0')
    page.reload()
    assert page.locator('html').get_attribute('lang') == 'ko'
    count(8)
    click('areas')
    click('area:1')
    count(5)
    click('areas')
    click('area:0')
    click('cat:cafe')
    count(2)
    click('ai')
    count(1)
    click('page:map')
    click('plus')
    click('center')
    page.locator('#pin5').click()
    click('close')
    click('page:home')
    click('ai')
    click('shop:2')
    assert not page.locator('dialog [data-action^="voice:"],dialog [data-action^="callback:"]').count()
    click('call:2')
    click('simulate:call')
    click('end')
    page.fill('#query', 'no match')
    count(0)
    click('reset')
    count(8)
    page.fill('#query', '미소')
    count(1)
    click('open')
    count(0)
    click('reset')
    click('shop:4')
    click('topic:hours')
    click('dial:4')
    click('direct:4')
    assert '영업시간' in page.inner_text('dialog')
    click('simulate:direct')
    page.keyboard.press('Escape')
    assert page.evaluate('session === null')
    click('shop:0')
    click('callback:0')
    click('request')
    click('close')
    click('dial:0')
    click('callback:0')
    assert not page.locator('dialog [data-action=request]').count()
    click('close')
    click('page:log')
    assert page.locator('.record').count() == 3
    click('queued:0')
    click('revoke')
    assert '취소' in page.inner_text('main')
    page.set_viewport_size({'width': 1366, 'height': 850})
    click('page:mine')
    click('tab:done')
    assert page.locator('.record').count() == 1
    click('tab:cancelled')
    click('tab:upcoming')
    click('booking:0')
    click('voice:0')
    click('mute')
    assert page.locator('[data-action="ask:qBooking"]').is_disabled()
    click('mute')
    click('ask:qBooking')
    assert '15:30' in page.inner_text('#transcript')
    click('end')
    click('booking:0')
    click('edit:change')
    page.select_option('#newTime', label='16:30')
    click('submit:change')
    assert all(txt in page.inner_text('dialog') for txt in ('15:30','16:30','요청 확인 중'))
    click('close')
    click('booking:1')
    click('edit:cancel')
    click('submit:cancel')
    assert '취소 요청' in page.inner_text('dialog')
    click('close')
    click('page:home')
    fits()
    assert page.locator('#map').is_visible()
    assert not failures, failures
    page.close()
    for language, expected in [('vi-VN','vi'), ('th-TH','th'), ('zh-TW','zh-Hant'), ('zh-CN','zh-Hans'), ('fr-FR','en')]:
        fresh = browser.new_page(locale=language)
        fresh.goto(target.as_uri())
        assert fresh.locator('html').get_attribute('lang') == expected
        fresh.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        try:
            verify(chromium)
            print("TALK mockup checks passed")
        finally:
            chromium.close()
