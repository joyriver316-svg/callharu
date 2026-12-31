"""Exercise S02 against installed offline models and an isolated local database."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
START="""
import sys, base64, uuid
sys.path.insert(0,'scripts')
import local_mic as m
from quality.s02 import stt as q
m.HOST='127.0.0.1:18034'
m.store.DATABASE=m.Path(sys.argv[1])
m.callback=lambda **kwargs: {'mic':False,'models':{},'engines':{}}
assert q.score('가격이 이만 오천 원','가격이 25,000원')['cer']==0
assert q.score('세 시에 두 명','3시에 2명')['cer']==0
assert q.score('2.5만원','25만원')['critical']
assert q.score('취소하지 말고 변경','취소 변경')['critical']
assert q.analyze(dict(source='mic',models=['zipformer'],reference='test',ref=str(uuid.uuid4()),pcm=base64.b64encode(bytes(32000))))['preview']['result']=='보류'
m.uvicorn.run(m.app,host='127.0.0.1',port=18034,access_log=False)
"""

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    proc=subprocess.Popen([sys.executable,'-B','-c',START,str(Path(tmp)/'test.sqlite')],cwd=ROOT)
    try:
        b=pw.chromium.launch(channel='chrome',args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--mute-audio'])
        p=b.new_page()
        p.set_default_timeout(18000)
        errors=[]
        p.on('pageerror',lambda e: errors.append(str(e)))
        url='http://127.0.0.1:18034/'
        for attempt in range(60):
            assert proc.poll() is None
            try:
                if p.request.get(url).ok:
                    break
            except Exception:
                time.sleep(.15)
        p.goto(url+'#s02')
        p.click('#accountCancel')
        p.wait_for_selector('#stRun:enabled')
        def run():
            p.click('#stRun')
            p.wait_for_selector('#stRun:enabled')
            print(p.inner_text('#stState'))
            assert p.locator('#stResult .steps > div').count()==4, errors
            return p.request.get(url+'quality').json()['runs'][0]
        if '--all-samples' in sys.argv:
            from statistics import mean
            sectors=p.request.get(url+'stt/options').json()['sectors']
            records=[]
            for i,sector in enumerate(sectors):
                p.select_option('#stSector',sector)
                p.select_option('#stPrompt',str(i))
                row=run()
                assert row['example']==i and row['sector']==sector and not row['silent']
                assert {r['model'] for r in row['rows']}=={'zipformer','sensevoice'}
                assert all(r['text'].strip() and 'cer' in r for r in row['rows'])
                records.extend(row['rows'])
                if not i:
                    print('Reference:',row['reference'])
                    for r in row['rows']:
                        print(r['model'],r['text'])
            print('Sectors',len(set(sectors)),'samples',len(sectors),'paired passes',
                  sum(r['result']=='통과' for r in p.request.get(url+'quality').json()['runs'] if r['source']=='sample'))
            for model in ('zipformer','sensevoice'):
                results=[r for r in records if r['model']==model]
                print(model,'passes',sum(r['state']=='통과' for r in results),
                      'mean CER %',round(100*mean(r['cer'] for r in results),2),
                      'critical',sum(r['critical'] for r in results))
            assert not errors,errors
            b.close()
            sys.exit(0)
        for i in ['0','1','2']:
            p.select_option('#stPrompt',i)
            row=run()
            print(row['duration'], [(r['model'],round(100*r['cer'],1),r['critical']) for r in row['rows']])
            assert row['retained'] and {r['model'] for r in row['rows']}=={'zipformer','sensevoice'}
            assert all(r['text'].strip() for r in row['rows']),row['rows']
        p.click('#tabs [href="#tests"]')
        p.click('#catalog [href="#s01"]')
        p.wait_for_selector('#panel-s01')
        p.click('#tabs [href="#tests"]')
        p.click('#catalog [href="#s02"]')
        p.click('#stMic')
        # Feed a fixed-amplitude signal through the same recorder after a permission delay.
        p.evaluate("""() => {
          const md=navigator.mediaDevices
          window.restoreMic=md.getUserMedia.bind(md)
          md.getUserMedia=async ({audio})=>{
            window.constraints=audio
            await new Promise(resolve=>setTimeout(resolve,450))
            const c=window.testCtx=new AudioContext()
            await c.resume()
            const out=c.createMediaStreamDestination(), tone=c.createOscillator(), gain=c.createGain()
            tone.frequency.value=500
            gain.gain.value=.25
            tone.connect(gain).connect(out)
            tone.start()
            return out.stream
          }
        }""")
        p.click('#stRecord')
        p.wait_for_timeout(250)
        assert p.get_attribute('#stCue','data-state')=='wait'
        p.wait_for_selector('#stCue[data-state=ready]')
        assert p.evaluate('!constraints.autoGainControl && !constraints.noiseSuppression && !constraints.echoCancellation')
        p.wait_for_timeout(1150)
        p.click('#stRecord')
        p.wait_for_selector('#stRun:enabled')
        levels=p.evaluate("""async () => {
          const buffer=await testCtx.decodeAudioData(await stWave(stAudio).arrayBuffer())
          const a=buffer.getChannelData(0), n=buffer.sampleRate/10, rms=[]
          for(let i=n;i+n<a.length;i+=n)
            rms.push(Math.sqrt(a.subarray(i,i+n).reduce((s,v)=>s+v*v,0)/n))
          navigator.mediaDevices.getUserMedia=restoreMic
          await testCtx.close()
          return rms
        }""")
        # The virtual MediaStream can supply zeros while clocks synchronize.
        # Verify the 100 ms preceding the 650 ms cue, then every complete speech window.
        assert len(levels)>=15 and levels[4]>.1, levels
        speech=levels[6:]
        print('pre-cue RMS',levels[4],'speech RMS',min(speech),max(speech))
        assert all(.16<x<.19 for x in speech), levels
        p.click('#stRecord')
        p.wait_for_selector('#stCue[data-state=ready]')
        p.wait_for_timeout(1300)
        p.click('#stRecord')
        p.eval_on_selector('#stPlay','audio=>audio.play()')
        assert p.input_value('#stKeep')=='audio'
        pcm=p.evaluate('stPCM()')
        saved=run()
        assert saved['audio'] and saved['reference'] and len(saved['rows'])==2
        import wave, io, base64
        path=url+'quality/audio/'+str(saved['id'])
        with wave.open(io.BytesIO(p.request.get(path).body()),'rb') as wav:
            assert wav.getframerate()==16000 and wav.getnchannels()==1
            assert wav.readframes(wav.getnframes())==base64.b64decode(pcm)
        p.select_option('#stKeep','metrics')
        row=run()
        assert not row['audio']
        p.click('#stResult [data-json]')
        import json
        assert json.loads(p.input_value('#jsonText'))==row
        p.keyboard.press('Escape')
        assert row['source']=='mic' and not row['reference'] and all('text' not in r for r in row['rows'])
        p.uncheck('.stChoices input[value=sensevoice]')
        p.select_option('#stKeep','text')
        row=run()
        assert not row['audio'] and row['reference'] and row['models']==['zipformer']
        p.click('#stResult [data-fix]')
        p.wait_for_selector('#record')
        assert p.input_value('#issue')=='S02'
        p.click('#record')
        p.wait_for_timeout(450)
        assert p.request.get(url+'quality').json()['events'][0]['run_id']==row['id']
        p.goto(url+'#runs')
        p.reload()
        p.click('#accountCancel')
        p.select_option('#scenario','S02')
        p.wait_for_selector('#list [data-open]')
        assert p.locator('#list input').count()==7
        p.click('#list .listen')
        p.eval_on_selector('#detail audio','a=>a.play()')
        assert p.locator('#detail article').count()==2
        assert 'Zipformer' in p.inner_text('#detail') and 'SenseVoice' in p.inner_text('#detail')
        p.once('dialog',lambda dialog:dialog.accept())
        p.click('#detail [data-erase]')
        p.wait_for_selector('#list .listen', state='detached')
        assert p.request.get(path).status==404
        assert p.request.get(url+'quality').json()['runs'][2]['reference']==saved['reference']
        for i in range(2):
            p.locator('#list input').nth(i).check()
        p.click('#compare')
        assert p.locator('#detail .steps').count()==2
        p.set_viewport_size({'width':390,'height':844})
        p.goto(url+'#s02')
        p.wait_for_selector('#stRun')
        assert p.evaluate('document.documentElement.scrollWidth')<=390
        assert not errors,errors
        print('S02 isolated checks passed')
        b.close()
    finally:
        proc.terminate()
        proc.wait()
