"""Offline local Chrome, isolated database, no real account or microphone."""
from verify_fixed_admin import launch, BASE, OUT
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import fixed
from quality.s01 import shops as quality_shops


def check(p):
    errors=[]
    p.on('pageerror',lambda e: (errors.append(str(e)),print('JS',e.stack,flush=True)))
    p.set_default_timeout(7000)
    p.goto(BASE+'/#s01')
    p.wait_for_selector('#shopPick:enabled')
    assert p.input_value('#micBuffer')=='intent'
    assert p.input_value('#model').endswith('_live')
    for width,height in [(1366,768),(1280,640),(1024,600),(390,844)]:
        p.set_viewport_size(dict(width=width,height=height))
        p.wait_for_timeout(120)
        bottom=p.locator('#start').evaluate('e=>Math.ceil(e.getBoundingClientRect().bottom)')
        print(width,height,bottom,flush=True)
        p.screenshot(path=str(OUT/f'workspace-{width}.png'))
        assert bottom<=height and p.evaluate('scrollY===0 && document.documentElement.scrollWidth<=innerWidth')
    p.set_viewport_size(dict(width=1280,height=720))
    p.check('#consent')
    assert p.is_enabled('#start')
    p.evaluate("""()=>{
      const row=document.createElement('div')
      row.textContent='하루 · 영업시간 안내'
      el('lines').append(row)
      const t={route:'fixed',items:['영업시간'],elapsed:321,stt:232,lookup:6,parts:1,fixed:true}
      window.updateTurn({shop:'demo',shopName:'A점',turnTiming:t,turnRows:[row],question:'영업시간'},t)
    }""")
    p.click('.turnBadge')
    assert 'A점' in p.inner_text('#turnInfo') and '321 ms' in p.inner_text('#turnInfo')
    p.click('#turnClose')
    p.click('#tabs a[href="#shops"]')
    p.wait_for_selector('#shopSave')
    p.click('a[href="#templates"]')
    p.wait_for_selector('#shopFields [name="영업시간"]')
    p.click('a[href="#fixed"]')
    p.wait_for_selector('.fxCard')
    p.click('a[href="#cache"]')
    p.wait_for_selector('#cacheRows button')
    p.locator('#cacheRows button').nth(1).click()
    p.locator('#cacheStatus').filter(has_text='재합성 완료').wait_for(timeout=20000)
    p.locator('#cacheRows button').first.click()
    p.wait_for_selector('#cachePlayer')
    with patch.object(fixed,'render',return_value=bytes(16000)):
        sid=quality_shops.save(dict(sector='미용실',name='A점',facts={'시작':'10:00','종료':'19:00'}))['id']
    p.click('#cacheReload')
    p.select_option('#cacheSource',sid)
    row=p.locator('#cacheRows tr').filter(has_text='오후 7시')
    row.wait_for()
    row.locator('button').last.click()
    p.locator('#cacheStatus').filter(has_text='재합성 완료').wait_for(timeout=20000)
    clip=fixed.resolve('미용실','영업시간',shop=sid)[0][1]
    assert len(clip)>16000 and any(clip)
    with patch.object(fixed,'render_fresh',side_effect=fixed.HTTPException(422,'mock failure')):
        row.locator('button').last.click()
        p.locator('#cacheStatus').filter(has_text='재합성 실패').wait_for()
    assert fixed.resolve('미용실','영업시간',shop=sid)[0][1]==clip
    p.click('#tabs a[href="#coverage"]')
    p.wait_for_selector('#fxRates tr')
    p.click('a[href="#questions"]')
    p.wait_for_selector('#fxUnlock')
    p.click('a[href="#latency"]')
    p.locator('#speedSummary').filter(has_text='없습니다').wait_for()
    p.click('.backCall')
    p.wait_for_selector('#start')
    assert not errors,errors
    print('PASS menus, cache playback/rebuild, details, empty analytics, responsive widths')


if __name__=='__main__':
    launch(check)
