"""S05 offline browser test with synthetic tones, fake trial transport and disposable DB."""
import asyncio
import base64
from contextlib import asynccontextmanager
import io
import json
from pathlib import Path
import socket
import os
from urllib.parse import parse_qs
from unittest.mock import patch
import struct
import sys
import tempfile
import threading
import uuid
import wave

from playwright.sync_api import sync_playwright
import uvicorn

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_mic as m

tts=m.quality_tts
lines=tts.greetings()
assert set(lines)==set(m.store.SECTORS)
calls=[]
faults={}
online=False


class Callback:
    def __init__(self,host,timeout):
        self.status=200

    def request(self,method,path,data,headers):
        if method=='POST':
            item=json.loads(data)
            assert item['via']=='mic' and item['consent']
            calls.append(item)
            if faults.get(item['engine'])=='limit':
                self.status=429
            self.value=dict(id='a'*32)
        elif path.endswith('a'*32):
            last=calls[-1]
            text=lines[last['sector']].removeprefix(tts.NOTICE)
            if faults.get(last['engine'])=='different':
                text+='다른 문장'
            self.value=dict(turns=[dict(text=text)],sector=last['sector'])
        else:
            self.value=dict(mic=online,models={'sllm':True},engines=dict.fromkeys(m.store.ENGINES,online))

    def getresponse(self):
        return self

    def read(self):
        return json.dumps(self.value).encode()

    def close(self):
        pass


class Frames:
    def __init__(self,fault):
        self.remaining=30 if fault=='short' else 150

    async def recv(self):
        if not self.remaining:
            raise asyncio.TimeoutError
        self.remaining-=1
        return json.dumps(dict(event='media',media=dict(payload=base64.b64encode(b'\x00\x04'*160).decode())))


@asynccontextmanager
async def connect(url,**kwargs):
    assert url.endswith('/phone/talk/'+'a'*32)
    yield Frames(faults.get(calls[-1]['engine']))


def sound(seconds=1,silent=False):
    out=io.BytesIO()
    with wave.open(out,'wb') as f:
        f.setparams((2,2,16000,0,'NONE','NONE'))
        f.writeframes(b''.join(struct.pack('<hh',0 if silent else (5000 if i%40<20 else -5000),0)
                               for i in range(int(seconds*16000))))
    return dict(name='sample.wav',mimeType='audio/wav',buffer=out.getvalue())


def check(p):
    global online
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    url='http://'+m.HOST+'/'
    p.set_default_timeout(7000)
    p.route('**/quality/live-status',lambda route:route.fulfill(status=503,json={}))
    p.goto(url+'#s05')
    p.wait_for_selector('#voiceSector option',state='attached')
    p.select_option('#voiceMode','file')
    for sector,line in lines.items():
        p.select_option('#voiceSector',sector)
        assert p.input_value('#voiceText')==line
    p.fill('#voiceText','테스트 <i>안녕하세요</i>')
    for key in m.store.ENGINES:
        p.set_input_files('#voice-'+key,sound())
    for file,reason in [(sound(.25),'0.5'),(sound(21),'0.5'),(sound(silent=True),'무음')]:
        p.set_input_files('#voice-api',file)
        p.click('#voiceStart')
        p.locator('#voiceStatus').filter(has_text=reason).wait_for()
    p.set_input_files('#voice-api',sound())
    p.click('#voiceStart')
    p.wait_for_selector('#voiceResult audio')
    assert not calls and p.locator('#voiceResult audio').count()==3
    assert not p.locator('#voiceResult i').count()
    p.eval_on_selector('#voiceResult audio','a=>a.play()')
    p.locator('#voiceResult audio').nth(1).evaluate('a=>a.play()')
    p.wait_for_function("document.querySelector('#voiceResult audio').paused")
    with wave.open(io.BytesIO(p.request.get(url+'quality/voices/1/api').body())) as wav:
        assert (wav.getframerate(),wav.getnchannels(),wav.getsampwidth(),wav.getnframes())==(8000,1,2,8000)
    def history():
        return p.request.get(url+'quality').json()['runs']
    def post(path,data):
        return p.request.post(url+'quality/'+path,headers={'Origin':url[:-1]},data=data)
    def rate(box,n,result):
        for select in box.locator('select').all():
            select.select_option(str(n))
        box.locator('.voiceRating button').click()
        box.locator('.badge').filter(has_text=result).wait_for()
        box.locator('.voiceRating button').filter(has_text='재평가').wait_for()
    box=p.locator('#voiceResult')
    assert history()[0]['result']=='보류'
    assert post('ratings',dict(run=1,scores={})).status==422
    invalid={key:dict.fromkeys(tts.AXES,6) for key in m.store.ENGINES}
    assert post('ratings',dict(run=1,scores=invalid)).status==422
    assert post('voices',dict(ref=str(uuid.uuid4()),mode='file',sector=sector,text='무음',
                              engines=['api','own'],clips=dict.fromkeys(['api','own'],base64.b64encode(bytes(8000)).decode()))).status==422
    rate(box,3,'실패')
    rate(box,4,'통과')
    p.click('#voiceResult [data-json]')
    saved=json.loads(p.input_value('#jsonText'))
    assert saved==history()[0] and 'clips' not in saved and 'pcm' not in saved
    p.keyboard.press('Escape')
    p.set_viewport_size(dict(width=390,height=844))
    assert p.evaluate('document.documentElement.scrollWidth')<=390
    p.set_viewport_size(dict(width=1200,height=900))
    p.click('#voiceResult [data-fix]')
    assert p.input_value('#issue')=='S05'
    p.click('#record')
    p.wait_for_selector('#events [data-open]')
    p.click('#events [data-open]')
    p.click('#detail [data-repeat]')
    assert not p.input_value('#voice-api') and p.is_disabled('#voiceStart')
    p.uncheck('#voiceChoices [value=own]')
    for key in ['api','llm']:
        p.set_input_files('#voice-'+key,sound())
    p.click('#voiceStart')
    p.wait_for_selector('#voiceResult audio')
    rate(box,5,'통과')
    p.goto(url+'#runs')
    p.reload()
    p.click('#accountCancel')
    for item in p.locator('#list input').all():
        item.check()
    p.click('#compare')
    assert '4 → 5점' in p.inner_text('#detail')
    rate(p.locator('#detail [data-voice="1"]'),3,'실패')
    assert '3 → 5점' in p.inner_text('#detail')
    data=dict(ref=str(uuid.uuid4()),sector=sector,engines=list(m.store.ENGINES),mode='trial')
    assert post('voices',data).status==422
    data['consent']=True
    assert post('voices',data).status==503 and not calls
    online=True
    faults['api']='different'
    p.goto(url+'#s05')
    p.select_option('#voiceMode','trial')
    assert p.is_disabled('#voiceStart')
    p.check('#voiceConsent')
    p.click('#voiceStart')
    p.wait_for_selector('#voiceResult audio')
    assert p.locator('#voiceResult audio').count()==2 and '달라' in box.inner_text()
    assert not p.is_checked('#voiceConsent') and p.is_disabled('#voiceStart')
    rate(box,5,'보류')
    assert history()[0]['result']=='보류'
    faults.update(api='short',own='limit')
    assert post('voices',data).ok and post('voices',data).ok
    assert len(calls)==5
    rows=history()[0]['rows']
    assert '잘림' in rows[0]['error'] and '한도' in rows[1]['error'] and '건너' in rows[2]['error']
    faults.clear()
    data['ref']=str(uuid.uuid4())
    assert post('voices',data).ok
    row=history()[0]
    assert row['text']==lines[sector] and all(x['duration']==3 for x in row['rows'])
    assert post('ratings',dict(run=row['id'],scores={k:dict.fromkeys(tts.AXES,4) for k in m.store.ENGINES})).ok
    assert history()[0]['result']=='통과'
    assert not errors,errors
    print('S05 file conversion, playback, ratings, history, comparison, consent and trial failures OK')


def check_direct(p):
    direct=tts.direct
    sent=[]
    errors=[]
    phrase='안녕하세요. 하루헤어입니다. 무엇을 도와드릴까요?'
    class Cloud:
        def __init__(self,host,timeout):
            self.host=host
            self.status=200

        def request(self,method,path,body,headers):
            assert method=='POST'
            if self.host=='api.openai.com':
                assert path=='/v1/audio/speech' and headers['Authorization']=='Bearer test-openai'
                assert json.loads(body)==dict(model='gpt-4o-mini-tts',voice='coral',input=phrase,response_format='wav')
            else:
                assert self.host=='naveropenapi.apigw.ntruss.com' and path=='/tts-premium/v1/tts'
                assert headers['X-NCP-APIGW-API-KEY-ID']=='test-naver'
                assert headers['X-NCP-APIGW-API-KEY']=='test-secret'
                assert parse_qs(body.decode())['text']==[phrase]
            sent.append(self.host)

        def getresponse(self):
            return self

        def read(self,size):
            return sound()['buffer']

        def close(self):
            pass

    p.on('pageerror',lambda e:errors.append(str(e)))
    url='http://'+m.HOST+'/'
    p.route('**/quality/live-status',lambda route:route.fulfill(status=503,json={}))
    def history():
        return p.request.get(url+'quality').json()['runs']
    def submit():
        with p.expect_response(url+'quality/voices') as response:
            p.click('#voiceStart')
        assert response.value.ok
        ident=response.value.json()['id']
        p.wait_for_selector(f'#voiceResult [data-voice="{ident}"] audio')
        return history()[0]
    initial=len(calls)
    p.on('request',lambda req:errors.append(req.url) if req.url.endswith(('/status','/quality/live-status')) else None)
    with patch.object(direct,'PREFIX','Callharu/S05-test/'+uuid.uuid4().hex+'/'),patch.object(direct,'HTTPSConnection',Cloud):
        try:
            p.goto(url+'#s05')
            p.wait_for_selector('#voiceStart:enabled')
            p.fill('#voiceText',phrase)
            assert p.input_value('#voiceMode')=='direct'
            row=submit()
            assert len(row['rows'])==1 and row['rows'][0]['engine']=='own' and row['rows'][0]['duration']>2
            print('Supertonic 3 actual Korean speech (s)',row['rows'][0]['duration'])
            p.eval_on_selector('#voiceResult audio','a=>a.play()')
            p.click('#voiceSettings summary')
            for provider,values in [('api',dict(clientId='test-naver',secret='test-secret')),('llm',dict(key='test-openai'))]:
                form=p.locator(f'[data-provider="{provider}"]')
                for name,value in values.items():
                    form.locator(f'[name="{name}"]').fill(value)
                form.locator('button').first.click()
                p.locator('#voiceInfo-'+provider).filter(has_text='키 등록됨').wait_for()
                assert direct.credentials(provider)==values
                assert not form.locator('input').first.input_value()
            assert p.is_disabled('#voiceStart')
            assert p.request.post(url+'quality/voices',headers={'Origin':url[:-1]},data=dict(
                ref=str(uuid.uuid4()),mode='direct',engines=['llm'],sector='미용실',text=phrase)).status==422
            assert not sent
            p.check('#voiceConsent')
            row=submit()
            assert len(sent)==2 and len(row['rows'])==3 and all('duration' in x for x in row['rows'])
            assert p.locator('#voiceResult audio').count()==3
            assert 'test-secret' not in str(history()) and 'test-openai' not in p.request.get(url+'quality/direct').text()
            assert all(x['reused'] for x in submit()['rows']) and len(sent)==2
            p.check('#voiceFresh')
            assert p.is_disabled('#voiceStart')
            p.uncheck('#voiceFresh')
            p.set_viewport_size(dict(width=390,height=844))
            assert p.evaluate('document.documentElement.scrollWidth')<=390
            for provider in ['api','llm']:
                p.once('dialog',lambda dialog:dialog.accept())
                p.click(f'[data-provider="{provider}"] [data-remove]')
                p.locator('#voiceKeyStatus').filter(has_text='삭제 완료').wait_for()
                p.wait_for_function("k=>!voiceConfig.available[k]",arg=provider)
                assert not direct.credentials(provider)
            p.select_option('#voiceMode','saved')
            p.wait_for_selector('#voiceResult audio')
            assert len(sent)==2 and len(calls)==initial and not errors,errors
            print('S05 Windows credential isolation, mock cloud requests, cache, archive and mobile OK')
        finally:
            for provider in ['api','llm']:
                direct.credentials(provider,{})


def check_development(p):
    url='http://'+m.HOST+'/'
    requests=[]
    errors=[]
    class Dev(Callback):
        def __init__(self,host,timeout):
            assert host=='dev.callharu.kr'
            super().__init__(host,timeout)

        def request(self,method,path,data,headers):
            assert headers=={'Origin':'https://dev.callharu.kr','X-Callharu':'1','Content-Type':'application/json'}
            requests.append((method,path))
            if method=='POST':
                assert set(json.loads(data))=={'via','sector','model','engine','consent'}
            super().request(method,path,data,headers)

    @asynccontextmanager
    async def secure(url,**kwargs):
        assert url=='wss://dev.callharu.kr/phone/talk/'+'a'*32
        assert kwargs['origin']=='https://dev.callharu.kr'
        yield Frames(faults.get(calls[-1]['engine']))

    def post(**changes):
        body=dict(mode='dev',sector='미용실',text=lines['미용실'],ref=str(uuid.uuid4()),
                  engines=['api','own','llm'],fresh=True)
        return p.request.post(url+'quality/voices',headers={'Origin':url[:-1]},data={**body,**changes})

    p.on('pageerror',lambda e:errors.append(str(e)))
    with patch.object(m,'HTTPSConnection',Dev),patch.object(tts,'connect',secure),patch.object(
            tts.direct,'remote',side_effect=AssertionError('unexpected direct request')) as remote:
        initial=len(calls)
        p.goto(url+'?mode=dev#s05')
        p.wait_for_selector('#voicePolicy')
        p.wait_for_function("document.querySelector('#voiceText').value.length>0")
        assert p.input_value('#voiceMode')=='dev'
        assert p.get_attribute('#voiceText','readonly') is not None
        assert p.input_value('#voiceText')==lines['미용실'] and p.is_disabled('#voiceStart')
        assert post().status==422 and post(consent=True,text='custom').status==422 and not requests
        p.check('#voiceConsent')
        p.click('#voiceStart')
        p.wait_for_selector('#voiceResult audio',timeout=25000)
        assert p.locator('#voiceResult audio').count()==3
        assert [x['engine'] for x in calls[initial:]]==['api','llm']
        assert len(requests)==5 and not remote.called
        assert p.is_hidden('#voicePolicy') and not p.is_checked('#voiceConsent')
        assert post(fresh=False).ok and len(requests)==5
        p.check('#voiceFresh')
        assert p.is_disabled('#voiceStart')
        faults['api']='limit'
        assert post(consent=True).ok
        last=p.request.get(url+'quality').json()['runs'][0]
        assert '한도' in last['rows'][0]['error'] and last['rows'][1]['duration']>2
        assert '건너' in last['rows'][2]['error'] and len(calls)==initial+3
        faults.clear()
        assert not errors,errors
        print('S05 development greeting, HTTPS/WSS mocks, real local voice, consent, limit and reuse OK')


with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, sync_playwright() as pw:
    sock.bind(('127.0.0.1',0))
    m.HOST='127.0.0.1:'+str(sock.getsockname()[1])
    m.store.DATABASE=Path(tmp)/'test.sqlite'
    m.HTTPConnection=Callback
    tts.connect=connect
    server=uvicorn.Server(uvicorn.Config(m.app,log_level='warning'))
    tts.direct.PREFIX='Callharu/S05-test/'+uuid.uuid4().hex+'/'
    thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    try:
        browser=pw.chromium.launch(channel='chrome',args=['--mute-audio'])
        check(browser.new_page())
        if os.getenv('CALLHARU_TEST_DIRECT')=='1':
            check_direct(browser.new_page())
            check_development(browser.new_page())
    finally:
        server.should_exit=True
        thread.join(5)
