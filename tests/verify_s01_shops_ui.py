"""Chrome smoke test, local loopback and disposable database only."""
from verify_fixed_admin import launch, BASE


def check(page):
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.set_default_timeout(20000)
    page.goto(BASE+'/?mode=practice&model=qwen8_live&buffer=intent#s01')
    page.select_option('#sector',label='미용실')
    page.click('#tabs a[href="#shops"]')
    for key,value in [('name','서초점'),('시작','10:00'),('종료','19:00')]:
        page.fill('#shopFields input[name="'+key+'"]',value)
    page.select_option('#shopFields select','월')
    page.click('#shopSave')
    page.locator('#shopStatus').filter(has_text='저장 완료').wait_for()
    page.locator('#shopClips button').filter(has_text='오후 7시').click()
    for _ in range(40):
        if page.locator('#shopPlayer').evaluate('a=>a.duration>1'):
            break
        page.wait_for_timeout(100)
    else:
        raise AssertionError('audio not available')
    page.fill('#shopFields input[name="종료"]','18:00')
    page.click('#shopSave')
    page.locator('#shopStatus').filter(has_text='갱신 1개').wait_for()
    page.locator('#shopClips button').filter(has_text='오후 6시').wait_for()
    page.click('a[href="#templates"]')
    page.fill('#shopFields input[name="영업시간"]','{시작}부터 {종료}까지 운영합니다.')
    page.click('#shopSave')
    page.locator('#shopStatus').filter(has_text='갱신 1개').wait_for()
    page.click('#manageNav a[href="#shops"]')
    page.locator('#shopClips button').filter(has_text='운영합니다').wait_for()
    for width in (1280,390):
        page.set_viewport_size(dict(width=width,height=800))
        assert page.locator('#shopRoom').evaluate('a=>a.scrollWidth<=a.clientWidth')
    page.click('.backCall')
    assert page.input_value('#shopPick')
    page.select_option('#sector',label='네일아트')
    page.wait_for_selector('#shopPick:enabled')
    assert not page.input_value('#shopPick')
    assert not errors,errors
    print('PASS browser create, edit, play, template, mobile width, sector switch')


if __name__=='__main__':
    launch(check)
