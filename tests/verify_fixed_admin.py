"""Run the fixed-answer editor against an isolated loopback DB and real local TTS."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from verify_s01_guide import Output,voice,OUT
import local_mic as server
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import fixed

BASE='http://127.0.0.1:18058'


def run_turn(coro):
    with ThreadPoolExecutor(1) as worker:
        return worker.submit(asyncio.run,coro).result()


def check(p):
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(32000)
    p.goto(BASE+'/?mode=practice&model=qwen8_live&buffer=intent#s01')
    p.wait_for_selector('#shopPick:enabled')
    p.click('#tabs a[href="#shops"]')
    p.click('a[href="#fixed"]')
    p.wait_for_selector('.fxCard')
    assert p.locator('#fxSector option').count()==9
    assert p.evaluate('document.querySelector("#fixedRoom").scrollWidth<=document.querySelector("#fixedRoom").clientWidth')
    (OUT/'fixed').mkdir(exist_ok=True,parents=True)
    p.locator('#fixedRoom').screenshot(path=str(OUT/'fixed/editor.png'))
    p.fill('#fxSearch','여성컷')
    assert p.locator('.fxCard').count()==3
    p.locator('.fxCard').filter(has_text='여성컷 가격').click()
    p.fill('#fxText','여성 컷은 30,000원입니다.')
    p.click('#fxPreview')
    p.locator('#fxStatus').filter(has_text='작성 중인').wait_for()
    assert fixed.resolve('미용실','여성 커트 가격')[0][0]['text']=='여성 컷은 25,000원입니다.'
    p.click('#fxSave')
    p.locator('#fxStatus').filter(has_text='저장했습니다').wait_for()
    for _ in range(50):
        if p.locator('#fxPlayer').evaluate('a=>a.duration>1'):break
        time.sleep(.1)
    else:raise AssertionError('saved audio unavailable')
    q='여성 커트 가격과 소요 시간 알려주세요'
    def forbidden(_):raise AssertionError('unexpected LLM request')
    with patch.object(voice,'generate',side_effect=AssertionError('unexpected TTS')):
        ws=Output()
        result=run_turn(fixed.reply(ws,'미용실',q,{},forbidden,None))
        assert result=='여성 컷은 30,000원입니다. 약 40분입니다.',result
        assert ws.events[-1]['synthesis']['gap']==0
    p.click('#fxNew')
    p.fill('#fxName','회원 문의')
    p.fill('#fxAliases','회원 가입은 어떻게 해요?\n회원 신청 방법')
    p.fill('#fxText','매장에 방문해 주세요.')
    p.select_option('#fxMode','hybrid')
    p.fill('#fxFollow','영업시간만 알려주세요.')
    p.click('#fxSave')
    p.locator('#fxStatus').filter(has_text='저장했습니다').wait_for()
    assert not fixed.resolve('네일아트','회원 신청 방법')
    calls=[]
    def source(question):
        calls.append(question)
        return iter(['오전 열 시입니다.'])
    with patch.object(voice,'generate',return_value=(bytes(320),1)):
        run_turn(fixed.reply(Output(),'미용실','회원신청 방법!',{},source,None))
        assert calls==['영업시간만 알려주세요.']
    p.click('.backCall')
    p.click('#tabs a[href="#shops"]')
    p.click('a[href="#fixed"]')
    p.locator('.fxCard').filter(has_text='회원 문의').filter(has_text='1회').click()
    p.on('dialog',lambda d:d.accept())
    p.click('#fxDelete')
    p.locator('#fxStatus').filter(has_text='삭제했습니다').wait_for()
    assert not fixed.resolve('미용실','회원신청방법')
    p.locator('.fxCard').filter(has_text='여성컷 가격').click()
    p.click('#fxDelete')
    p.locator('#fxRemoved button').click()
    p.locator('#fxStatus').filter(has_text='복원했습니다').wait_for()
    assert fixed.resolve('미용실',q)[0][0]['text']=='여성 컷은 25,000원입니다.'
    p.select_option('#fxSector','네일아트')
    p.locator('.fxCard').filter(has_text='손젤원컬러 가격').wait_for()
    assert not errors,errors
    print('PASS: price update, preview, two cached clips, aliases, hybrid, stats, delete, restore, sector isolation')


def launch(test):
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        shutil.copytree(server.store.DATABASE.parent/'s01-fixed',Path(tmp)/'s01-fixed')
        server.store.DATABASE=Path(tmp)/'test.db'
        server.HOST=BASE.split('//')[1]
        web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18058,log_level='warning'))
        thread=threading.Thread(target=web.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if web.started:break
                time.sleep(.05)
            browser=pw.chromium.launch(channel='chrome',args=['--mute-audio'])
            page=browser.new_page(viewport={'width':1280,'height':800})
            try:
                test(page)
            except Exception:
                print(page.inner_text('#fxStatus'),page.inner_text('#fxRows')[:180])
                raise
            finally:
                browser.close()
        finally:
            web.should_exit=True
            thread.join(5)


if __name__=='__main__':
    launch(check)
