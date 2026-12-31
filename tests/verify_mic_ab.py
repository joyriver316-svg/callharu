"""Isolated browser and relay smoke test. No remote session or real microphone."""
import asyncio
import base64
import math
import struct
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from contextlib import asynccontextmanager

from playwright.sync_api import sync_playwright
import uvicorn

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import local_mic as server

class Trial:
    def __init__(self):
        self.received=0
        self.selection=None
    async def send(self,raw):
        assert json.loads(raw)['event']=='media'
        self.received+=1
    async def __aiter__(self):
        while True:
            await asyncio.sleep(.02)
            yield json.dumps({'event':'media','media':{'payload':base64.b64encode(struct.pack('<160h',*[round(12000*math.sin(i*math.pi/8)) for i in range(160)])).decode()}})

trial=Trial()

@asynccontextmanager
async def fake(*args,**kwargs):
    assert args[0]=='wss://dev.callharu.kr/phone/talk/'+'A'*32
    assert kwargs['origin']=='https://dev.callharu.kr'
    yield trial

def callback(token='',*,start=False,model='sllm',engine='api',sector='미용실',development=False):
    if not development:
        assert not token and not start
        raise ConnectionRefusedError()
    if start:
        trial.selection=(model,engine)
        return {'id':'A'*32}
    if token:
        return {'state':'talking','turns':[{'text':'안녕하세요','role':'agent'}]}
    return {'mic':True,'engines':{'api':True,'own':True,'llm':True},'models':{'sllm':True,'llm':True}}

def check(page):
    page.set_default_timeout(8000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://'+server.HOST+'/#s01')
    page.select_option('#micTarget','dev')
    page.locator('#status').filter(has_text='상담 준비 완료').wait_for()
    assert page.is_disabled('#start')
    assert page.locator('#model option').count()==2 and page.locator('#engine option').count()==3
    page.check('#consent')
    page.select_option('#micTarget','local')
    page.locator('#status').filter(has_text='연결과 모델 상태').wait_for()
    assert not page.is_checked('#consent') and page.is_disabled('#start')
    assert page.locator('#model option').inner_text()=='사용 가능한 모델 없음'
    page.select_option('#micTarget','dev')
    page.locator('#status').filter(has_text='상담 준비 완료').wait_for()
    page.select_option('#model','llm')
    page.select_option('#engine','own')
    page.click('#advanced summary')
    page.uncheck('#useAssist')
    page.check('#consent')
    page.click('#start')
    page.locator('#lines').filter(has_text='안녕하세요').wait_for()
    page.locator('#stat').filter(has_text='프레임').wait_for()
    assert trial.received>0 and trial.selection==('llm','own')
    page.click('#old')
    assert page.evaluate('active.a.gain.value')>=0
    page.wait_for_timeout(120)
    assert page.evaluate('active.a.gain.value===1 && active.b.gain.value===0')
    page.click('#new')
    page.wait_for_timeout(120)
    assert page.evaluate('active.a.gain.value===0 && active.b.gain.value===1')
    page.click('#mute')
    assert page.evaluate('!active.stream.getAudioTracks()[0].enabled')
    page.click('#mute')
    page.evaluate('window.testTrack=active.stream.getAudioTracks()[0]')
    page.click('#end')
    assert page.evaluate("testTrack.readyState==='ended'")
    assert not page.is_checked('#consent')
    page.wait_for_selector('#current .steps')
    assert 'GPT-4o mini' in page.inner_text('#current')
    assert '자체 음성 모델' in page.inner_text('#current')
    assert len(page.query_selector_all('#current .steps div'))==4
    page.click('#again')
    page.locator('#status').filter(has_text='다시 듣는 중').wait_for()
    page.click('#old')
    page.click('#again')
    page.click('#clear')
    assert page.is_disabled('#again')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth')<=390
    page.click('#sample')
    page.locator('#current').filter(has_text='T-0002').wait_for()
    page.click('#current [data-fix]')
    page.select_option('#stage','로컬 검증 완료')
    page.select_option('#change','연속 버퍼 적용')
    page.click('#record')
    page.locator('#events').filter(has_text='연속 버퍼 적용').wait_for()
    page.reload()
    page.click('#accountCancel')
    page.locator('#events').filter(has_text='로컬 검증 완료').wait_for()
    page.click('#events [data-open]')
    page.wait_for_selector('#detail .steps')
    assert page.locator('#list [data-open]').count()==2
    page.locator('#list input').first.check()
    page.locator('#list input').last.check()
    page.click('#compare')
    assert page.locator('#detail .steps').count()==2
    page.locator('#detail [data-json]').first.click()
    preview=page.input_value('#jsonText')
    assert json.loads(preview)['scenario']=='S01'
    page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copyTest=text},configurable:true})")
    page.click('#jsonCopy')
    assert page.evaluate('window.copyTest')==preview
    with page.expect_download() as download:
        page.click('#jsonDownload')
    assert download.value.path().read_text('utf8')==preview
    page.click('#jsonClose')
    page.set_input_files('#import',str(download.value.path()))
    page.locator('#list').filter(has_text='T-0003').wait_for()
    raw=page.request.get('http://'+server.HOST+'/quality').json()
    assert raw['runs'][0]['source']=='import'
    assert raw['runs'][2]['target']=='dev'
    assert raw['runs'][2]['model']=='llm'
    assert raw['runs'][2]['engine']=='own'
    assert len(raw['runs'][2]['metrics'])==2
    assert '안녕하세요' not in str(raw)
    assert page.request.post('http://'+server.HOST+'/quality/changes',data={}).status==403
    assert not errors,errors
    print('Saved live metrics, selected models, sample, SQLite reload, changes, compare, import OK')
    print('Local microphone relay, PCM, switching, mute, stop, replay, clear and mobile OK')

if __name__=='__main__':
    temp=tempfile.TemporaryDirectory()
    server.store.DATABASE=Path(temp.name)/'test.sqlite3'
    server.HOST='127.0.0.1:18033'
    server.callback=callback
    server.connect=fake
    web=uvicorn.Server(uvicorn.Config(server.app,host='127.0.0.1',port=18033,log_level='error'))
    thread=threading.Thread(target=web.run,daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if web.started:break
            time.sleep(.05)
        assert web.started
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='chrome',args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--mute-audio'])
            check(browser.new_page())
            browser.close()
    finally:
        web.should_exit=True
        thread.join(4)
