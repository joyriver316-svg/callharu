"""S01 real local models, virtual microphone, isolated DB. Never contacts a live account."""
import base64
import json
from websockets.sync.client import connect
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import numpy as np
import soxr
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_mic as server
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_asr as asr
from quality.s01 import mic_voice as voice

WORDS=asr.DEFAULTS['미용실']


def samples(words=('염색','커트','펌')):
    np.random.seed(2026)
    model=asr.quality_direct.local_model()
    result={}
    for word in words:
        x,_=model.synthesize(word,voice_style=model.get_voice_style('F1'),lang='ko',speed=1.05,total_steps=5)
        result[word]=soxr.resample(x.flatten(),model.sample_rate,48000)
    return result


def recognize(wave):
    audio=wave[:len(wave)//3*3].reshape(-1,3).mean(axis=1)
    pcm=np.pad((np.clip(audio,-1,1)*32767).astype('<i2'),(6400,16000)).tobytes()
    detector=asr.Detector()
    for i in range(0,len(pcm),1366):
        chunk=detector.push(pcm[i:i+1366])
        if chunk:
            return asr.recognize(*chunk,WORDS)
    return '', 'no speech detected'


def check_models(clips):
    rng=np.random.default_rng(2026)
    for name,speed,gain,noise in [('normal',1,1,0),('quiet',1,.12,0),('fast',1.12,1,0),('noise',1,1,.002)]:
        for word,clip in clips.items():
            x=soxr.resample(clip,48000,round(48000/speed))
            heard,reason=recognize(x*gain+rng.normal(0,noise,len(x)))
            print(name,word,heard or '(재질문)',reason,flush=True)
            if name=='normal':
                assert heard==word,(word,heard,reason)
    retry=asr.Retry(WORDS)
    assert '다시' in retry.prompt('')
    assert '염색, 커트, 펌' in retry.prompt('')
    assert not retry.prompt('염색') and not retry.count
    assert asr.term('염색약',WORDS) is None and asr.term('펌 말고 커트',WORDS) is None
    assert asr.term('염색이요',WORDS)=='염색'
    assert asr.validated(['펌','염색']) and not asr.validated(['펌','펌'])
    with patch.object(asr.local_stream,'Session',side_effect=RuntimeError):
        text,why=recognize(clips['염색'])
        assert text=='염색' and 'SenseVoice' in why,(text,why)
    print('Fallback and retry checks passed')


def check_chat(clip):
    """Exercise the authenticated text path without sending audio or contacting a service."""
    auth=asr.quality_auth
    session=auth.Session(auth.DEV,'callharu_beta','fixture')
    calls=[]
    def chat(current,path,data):
        assert current==session
        calls.append((path,data))
        if path=='start':
            return dict(id='trial',greeting='어떤 시술을 원하세요?')
        return dict(answer='염색 예약을 도와드리겠습니다. 어느 날짜를 원하세요?')
    auth._sessions['fixture']=('tester',session,time.monotonic()+120)
    try:
        with patch.object(asr.quality_live,'call',chat),patch.object(
                asr.quality_direct,'synthesize',return_value=bytes(320)),connect(
                'ws://'+server.HOST+'/quality/mic',origin='http://'+server.HOST,
                additional_headers={'Cookie':'callharu_center=fixture'},proxy=None) as ws:
            ws.send(json.dumps(dict(target='dev',sector='미용실',engine='own',model='sllm',consent=True)))
            while not json.loads(ws.recv(timeout=5)).get('listening'):
                pass
            wave=clip[:len(clip)//3*3].reshape(-1,3).mean(axis=1)
            data=np.pad((wave*32767).astype('<i2'),(6400,16000)).tobytes()
            for i in range(0,len(data),1366):
                ws.send(data[i:i+1366])
            while True:
                event=json.loads(ws.recv(timeout=5))
                if 'timing' in event:
                    assert event['timing']['parts']==2 and event['timing']['answer'] is not None
                    assert event['timing']['vad']==560
                if event.get('listening') is False:
                    ws.send('paused')
                if event.get('listening'):
                    break
            assert calls==[('start',dict(sector='미용실',model='sllm')),('say',dict(id='trial',text='염색'))],calls
    finally:
        auth._sessions.pop('fixture',None)
    print('Authenticated local recognition to mock Qwen text session OK')


def check_page(page,clips):
    page.set_default_timeout(90000 if '--8b' in sys.argv else 18000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://'+server.HOST+'/?mode=practice#s01')
    page.locator('#status').filter(has_text='준비 완료').wait_for()
    page.select_option('#model','echo')
    page.click('#advanced summary')
    page.click('#micWords summary')
    assert '염색' in page.input_value('#wordList')
    page.fill('#wordList','염색, 커트, 펌, 볼륨매직')
    page.click('#saveWords')
    page.select_option('#sector','네일아트')
    assert '볼륨매직' not in page.input_value('#wordList')
    page.select_option('#sector','미용실')
    assert '볼륨매직' in page.input_value('#wordList')
    page.click('#resetWords')
    page.evaluate("""() => {
      navigator.mediaDevices.getUserMedia=async ()=>{
        const c=window.inputCtx=new AudioContext({sampleRate:48000})
        await c.resume()
        const out=window.inputDest=c.createMediaStreamDestination()
        return out.stream
      }
    }""")
    def play(clip):
        page.locator('#status').filter(has_text='지금 말씀하세요').wait_for()
        page.evaluate("""b64=>{
          const x=new Float32Array(Uint8Array.from(atob(b64),x=>x.charCodeAt(0)).buffer)
          const node=inputCtx.createBufferSource()
          node.buffer=inputCtx.createBuffer(1,x.length,48000)
          node.buffer.copyToChannel(x,0)
          node.connect(inputDest)
          node.start(inputCtx.currentTime+.3)
        }""",base64.b64encode(clip.astype('<f4').tobytes()).decode())
        page.locator('#status').filter(has_text='지금 말씀하세요').wait_for(state='hidden',timeout=8000)
    if '--intent' in sys.argv:
        big='--8b' in sys.argv
        page.select_option('#model','qwen8_live' if big else 'qwen_live')
        if big:
            mode='base' if '--baseline' in sys.argv else 'fast'
            page.select_option('#qwenMode',mode)
        assert page.input_value('#micBuffer')=='intent'
        page.check('#consent')
        page.click('#start')
        for clip in clips.values():
            play(clip)
            page.locator('#status').filter(has_text='지금 말씀하세요').wait_for(timeout=150000 if big else 40000)
            print(page.inner_text('#micTimings'),flush=True)
        print(page.inner_text('#lines'),flush=True)
        page.click('#end')
        page.wait_for_selector('#sample:enabled')
        result=page.request.get('http://'+server.HOST+'/quality').json()['runs'][0]
        if big:
            print(mode,'overflow',result['drops'],'last turn',result['timings'][-1],flush=True)
            assert result['qwenMode']==mode and 'sendLag' in result['timings'][-1]
            if mode=='fast':
                assert 'prefixMs' in result['timings'][-1]
        assert result['intent'] and not result['drops'] and not errors
        assert [t.get('route') for t in result['timings']]==['fixed','fixed','fixed','fallback'],result
        stats=page.request.get('http://'+server.HOST+'/quality/fixed/stats').json()[0]
        assert stats['total']==4 and stats['pending']==1 and stats['rate']==75,stats
        print('PASS: S01 voice routing and question coverage',stats)
        return
    page.check('#consent')
    page.click('#start')
    for word,clip in clips.items():
        play(clip)
        page.locator('#lines .guest').filter(has_text='나 · '+word).wait_for()
        print('Browser:',page.inner_text('#micDiagnosis'),word,flush=True)
    with patch.object(asr,'recognize',return_value=('','두 모델 모두 유효한 문장 없음')):
        for i in (1,2):
            play(clips['커트'])
            page.locator('#micDiagnosis').filter(has_text=f'연속 실패 {i}회').wait_for()
        page.locator('#lines').filter(has_text='염색, 커트, 펌 중').wait_for()
    page.click('#end')
    page.wait_for_selector('#sample:enabled')
    row=page.request.get('http://'+server.HOST+'/quality').json()['runs'][0]
    assert row['enhanced'] and row['target']=='practice' and row['turns']==3
    assert len(row['timings'])>=4,row
    for t in row['timings'][:4]:
        assert t['elapsed']>=t['stt'] and t['vad']==560 and t['answer'] is None
        print('S01 timing',t,flush=True)
    assert row['timings'][3]['fixed'] and row['timings'][3]['retry']
    page.locator('#lines .turnBadge').filter(has_text='인식 실패').first.click()
    assert '없음' in page.inner_text('#turnInfo')
    page.click('#turnClose')
    page.click('#tabs a[href="#coverage"]')
    page.click('a[href="#latency"]')
    page.locator('#speedRows tr').filter(has_text='인식 실패').wait_for()
    page.locator('#speedRows tr').filter(has_text='인식 결과').wait_for()
    page.click('.backCall')
    page.wait_for_selector('#model:enabled')
    big='--8b' in sys.argv
    if asr.llm.available(big):
        for mode in (asr.llm.BIG_OPTIONS if big else asr.llm.SMALL_OPTIONS):
            if big:page.set_default_timeout(110000)
            page.select_option('#model',mode)
            if mode.endswith('_live'):page.select_option('#micBuffer','guide')
            page.check('#consent')
            page.click('#start')
            play(clips['염색'])
            page.locator('#micTimings').filter(has_text='첫 토큰').wait_for()
            page.locator('#status').filter(has_text='지금 말씀하세요').wait_for(timeout=105000 if big else 35000)
            print(mode,page.inner_text('#micTimings'),flush=True)
            page.click('#end')
            page.wait_for_selector('#sample:enabled')
            result=page.request.get('http://'+server.HOST+'/quality').json()['runs'][0]
            assert result['model']==mode and result['turns']==1 and not result['drops'],result
            t=result['timings'][0]
            assert t['token']<=t['sentence']<=t['answer'] and t['parts']>0,t
            assert t['adaptive']==result['adaptive']==mode.endswith('_live'),result
            assert t['guide']==result['guided']==mode.endswith('_live')
            if t['guide']:
                assert t['detail']>=t['guideMs']-25 and t['guideGap']<=t['gap']
            assert 0<=t['buffer']<=700 and t['longest']<=t['gap']
            assert 'pauses' in t and 'silence' in t
    assert not errors,errors
    print('Browser practice, terms, diagnostics, retry and local history OK')


if __name__=='__main__':
    intent='--intent' in sys.argv
    clips=samples(('영업시간 알려주세요.','영업시간이랑 휴무일 알려주세요.','염색','담당 디자이너가 누구인가요?')) if intent else samples()
    if not intent:check_models(clips)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        server.HOST='127.0.0.1:18037'
        clips_fixed={text:voice.clip_path(text).read_bytes() if voice.clip_path(text).exists() else asr.quality_direct.synthesize('own',text)
                     for text in [voice.PRACTICE,voice.RETRY,*voice.GUIDES,voice.intent.CLARIFY['염색'],voice.intent.catalog()['미용실']['영업시간'],voice.intent.catalog()['미용실']['휴무일'],'안녕하세요. 무엇을 도와드릴까요?']}
        server.store.DATABASE=Path(tmp)/'test.sqlite'
        for text,pcm in clips_fixed.items():
            path=voice.clip_path(text)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(pcm)
        web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18037,log_level='warning'))
        thread=threading.Thread(target=web.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if web.started:break
                time.sleep(.05)
            assert web.started
            if not intent:check_chat(clips['염색'])
            b=pw.chromium.launch(channel='chrome',args=['--mute-audio'])
            p=b.new_page()
            try:
                check_page(p,clips)
            except Exception:
                print(p.inner_text('#status'),p.inner_text('#notice'),p.inner_text('#micDiagnosis'),p.inner_text('#lines'))
                raise
            b.close()
        finally:
            web.should_exit=True
            thread.join(5)
