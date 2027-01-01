"""Offline mobile TALK checks. No microphone, SMS, model, or carrier access."""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def intercept(route):
    path = urlsplit(route.request.url).path
    if path == '/':
        html = (ROOT/'talk/index.html').read_text('utf8').replace(
            '<script defer src="main.js">', '<script defer src="assets/roles.js"></script><script defer src="main.js">')
        return route.fulfill(content_type='text/html', body=html)
    if path == '/api/member':
        return route.fulfill(json={'role': 'guest'})
    if path == '/api/talk/phone':
        data = route.request.post_data_json
        if data['action'] == 'list':
            return route.fulfill(json=dict(shops=[dict(name='하루헤어 강남점', code='0001', demo=True, questions=[])],
                                           languages=['ko','en'], ttl=120, suffix=''))
        if data['action'] == 'preview':
            return route.fulfill(json=dict(code=data['code'],language=data['language'],
                                           answer=data['language']+' 답변 <b>테스트</b>'))
        if data['action'] == 'verify':
            return route.fulfill(json={'sent':True})
        raise AssertionError(data['action'])
    file = ROOT / ('shared' if path.startswith('/shared/') else 'talk')
    target = file / path.removeprefix('/shared/').lstrip('/')
    return route.fulfill(path=target) if target.is_file() else route.abort()


def verify(browser, deployed=False):
    page = browser.new_page(locale='ko-KR', viewport={'width':390,'height':844}, service_workers='block')
    page.set_default_timeout(6000)
    errors = []
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.route('**/*',lambda r: intercept(r) if not deployed or '/api/' in r.request.url else r.continue_())
    page.add_init_script("""
        window.spoken=[]
        speechSynthesis.speak=u=>spoken.push([u.lang,u.text])
        window.SpeechRecognition=class {
          start(){this.onresult({results:[[{transcript:'영업시간'}]]})}
          abort(){}
        }
        window.OTPCredential=class {}
        navigator.credentials.get=({signal})=>new Promise(resolve=>{
          window.deliver=code=>resolve({code})
          window.signal=signal
        })
    """)
    page.goto('https://talk-dev.callharu.kr/' if deployed else 'https://dev.callharu.kr/')
    if deployed:
        page.wait_for_url('https://dev.callharu.kr/')
        page.click('#haru-later')
    page.wait_for_selector('#exampleTitle')
    def click(action):
        page.locator(f'[data-action="{action}"]:visible').first.click()
    for lang in [1,2,3,4,5,6,0]:
        click('langs')
        click(f'lang:{lang}')
        expect(page.locator('#ownerEntry')).to_have_count(int(lang==0))
        click('chat:0')
        for _ in range(4):
            click('ask:qHours')
        expect(page.locator('#transcript p')).to_have_count(9)
        expect(page.locator('#transcript p:last-child')).not_to_have_text('…')
        assert page.locator('#transcript').evaluate('e=>e.scrollTop>0 && e.scrollHeight-e.scrollTop<=e.clientHeight+1')
        locale=page.locator('html').get_attribute('lang')
        answer=locale+' 답변 <b>테스트</b>'
        expect(page.locator('#transcript p:last-child')).to_have_text(answer)
        page.fill('#message','booking 예약')
        page.press('#message','Enter')
        expect(page.locator('#transcript p')).to_have_count(11)
        expect(page.locator('#transcript p:last-child')).to_have_text(answer)
        click('end')
        click('voice:0')
        page.click('#speak')
        expect(page.locator('#transcript p:last-child')).to_have_text(answer)
        spoken=page.evaluate('spoken.at(-1)')
        assert spoken==[['ko-KR','en-US','ja-JP','zh-CN','zh-TW','vi-VN','th-TH'][lang],answer]
        click('end')
    page.evaluate("sessionStorage.setItem('callharu.talk.lastPhone','01000000001')")
    click('dial:0')
    expect(page.locator('[name=phone]')).to_have_value('01000000001')
    page.click('#dialVerify')
    page.evaluate("deliver('012345')")
    expect(page.locator('[name=otp]')).to_have_value('012345')
    page.click('#dialVerify')
    page.fill('[name=phone]','01000000002')
    assert page.evaluate("signal.aborted")
    page.evaluate("deliver('654321')")
    expect(page.locator('[name=otp]')).to_have_value('')
    assert not errors,errors
    page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        verify(pw.chromium.launch())
        print('TALK interaction checks passed')
