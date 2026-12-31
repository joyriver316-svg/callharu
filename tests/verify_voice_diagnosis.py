"""Run with python tests/verify_voice_diagnosis.py. Isolated Chrome, no login or network."""
from pathlib import Path
from io import BytesIO
import json
import wave
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from app.assets import FILES as portal_files
APP = ROOT / 'app/tools'
BASE = 'http://127.0.0.1:8032'


def blank():
    out = BytesIO()
    with wave.open(out, 'wb') as f:
        f.setparams((1, 2, 8000, 0, 'NONE', ''))
        f.writeframes(bytes(16000))
    return out.getvalue()


def check(page):
    page.set_default_timeout(6000)
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    mode = 'normal'
    options = {'examples': {'미용실': ['매장', [['가격', '커트 비용은 얼마인가요?', '예시', '/haru-audio/haru-00.mp3']]]}}

    def serve(route):
        req = route.request
        assert req.url.startswith(BASE + '/') and req.method == 'GET'
        path = req.url.split('?')[0][len(BASE):]
        if path == '/api-test':
            return route.fulfill(path=APP/'api_test.html')
        if path == '/api/api-test/catalog':
            return route.fulfill(json={'groups': []}, status=401 if mode == 'auth' else 200)
        if path == '/policy-auth/status':
            return route.fulfill(json={})
        if path == '/api/haru-options':
            return route.fulfill(json={} if mode == 'missing' else options)
        if path == '/haru-audio/haru-00.mp3':
            if mode == 'silent':
                return route.fulfill(body=blank(),content_type='audio/wav')
            return route.fulfill(path=ROOT/'home/audio/haru-00.mp3', content_type='audio/mpeg')
        if path.startswith('/portal/') and path.endswith(('.css','.js')):
            return route.fulfill(path=portal_files[Path(path).name])
        route.fulfill(status=404)

    page.route('**/*',serve)
    page.goto(BASE+'/api-test#voice')
    def run():
        page.click('#vdRun')
        page.wait_for_selector('#vdExport:enabled')
        return page.locator('#vdSteps li').evaluate_all('xs=>xs.map(x=>x.dataset.state)')

    assert run()==['통과']*4
    assert page.locator('#vdClips audio').count()==5
    # Exercise the same port-based path as a live call. Force a gap, then restart and stop.
    events=page.evaluate("""async () => {
      const ctx=new AudioContext()
      const events=[]
      let player
      try {
        return await new Promise((resolve,reject)=>{
          const timeout=setTimeout(()=>reject(Error('audio clock timeout')),5000)
          player=haruLiveOutput(ctx,()=>reject(Error('unexpected fallback')),event=>{
            events.push(event)
            if(event==='ready'||(event==='empty'&&events.length===3)){
              setTimeout(()=>player.push(btoa(String.fromCharCode(0,32).repeat(160))),40)
            }else if(event==='empty'){
              clearTimeout(timeout)
              resolve(events)
            }
          })
          ctx.resume().catch(reject)
        })
      }finally{
        player.close()
        await ctx.close()
      }
    }""")
    assert events==['ready','start','empty','start','empty'], events
    page.click('#vdStream')
    page.locator('#vdLive').filter(has_text='재버퍼링').wait_for(timeout=13000)
    print(page.inner_text('#vdLive'))
    page.click('#vdStream')
    page.click('#vdStream')
    assert '중단' in page.inner_text('#vdLive')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth')<=390
    with page.expect_download() as result:
        page.click('#vdExport')
    report=json.loads(result.value.path().read_text('utf8'))
    assert [m['rate'] for m in report['metrics']]==[44100,48000]
    assert all(m['before']['share']>.8 and m['before']['affected']>0 for m in report['metrics'])
    assert all(m['after']['relative']<.005 and m['after']['affected']==0 for m in report['metrics'])
    assert report['rule']=='v2' and report['startupBufferMs']==80
    assert run()[-1]=='통과' and '직전 동일 입력' in page.inner_text('#vdHistory')
    for mode, states in [('silent',['통과','실패','차단','차단']),
                         ('auth',['실패','차단','차단','차단']),
                         ('missing',['실패','차단','차단','차단'])]:
        assert run()==states
        assert page.locator('#vdClips audio').count()==0
    mode='normal'
    page.evaluate("document.querySelector('#vdRun').click();document.querySelector('#vdStop').click()")
    page.wait_for_selector('#vdExport:enabled')
    assert '중단' in page.inner_text('#vdSteps')
    # A worklet failure must never silently pass the comparison via legacy output.
    page.evaluate("() => {window.haruWorklet=async()=>{throw Error('unavailable')}}")
    assert run()==['통과','통과','판정 보류','차단']
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth')<=390
    page.click('#voiceLink')
    page.wait_for_selector('.atBody', state='visible')
    assert not errors, errors
    print('S01 OK: split, continuous, replay, export, silent, auth, missing, stop, mobile, return')


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--mute-audio'])
        check(browser.new_page())
        browser.close()
