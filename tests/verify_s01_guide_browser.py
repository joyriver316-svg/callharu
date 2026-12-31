"""Replay measured S01 WAVs through Chrome. Run verify_s01_guide.py first."""
import asyncio
import base64
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import wave

from fastapi import WebSocket
from playwright.sync_api import sync_playwright
from verify_s01_guide import REPORT
from verify_s01_buffer import JS, HOST, server


@server.app.websocket('/test-guide/{i}/{mode}')
async def replay_guide(ws:WebSocket,i:int,mode:str):
    await ws.accept()
    row=rows[i+(3 if mode=='guide' else 0)]
    assert row['mode']==mode
    with wave.open(str(REPORT/f'{mode}-{i+1}.wav'),'rb') as f:
        pcm=f.readframes(f.getnframes())
    # The WAV includes silence for stalls. Restore the missing packet interval
    # at the guide boundary so that the worklet can run dry as in live playback.
    offset=row['times'].get('guideMs',0)*16
    gap=row['times'].get('guideGap',0)
    skip=0
    if gap>60:
        skip=min(len(pcm)-offset,round(gap*8)*2)
        while skip and pcm[offset:offset+skip].strip(b'\0'):
            skip-=2
        assert abs(skip/16-gap)<40
        pcm=pcm[:offset]+pcm[offset+skip:]
    await ws.send_json(dict(begin=True))
    start=time.monotonic()+row['first']/1000
    for n in range(0,len(pcm),320):
        due=start+(n+(skip if n>=offset else 0))/16000
        await asyncio.sleep(max(0,due-time.monotonic()))
        await ws.send_json(dict(audio=base64.b64encode(pcm[n:n+320].ljust(320,b'\0')).decode()))
    await asyncio.sleep(.25)
    await ws.send_json(dict(done=True))
    await ws.close()


@server.app.websocket('/test-intent/{i}/{mode}')
async def replay_intent(ws:WebSocket,i:int,mode:str):
    await ws.accept()
    assert mode in ('guide','intent')
    base=REPORT/f'{mode}-{i+1}'
    pcm=base.with_suffix('.pcm').read_bytes()
    offsets=json.loads(base.with_suffix('.json').read_text())
    assert len(pcm)==320*len(offsets)
    await ws.send_json(dict(begin=True))
    start=time.monotonic()
    for n,offset in enumerate(offsets):
        await asyncio.sleep(max(0,start+offset/1000-time.monotonic()))
        await ws.send_json(dict(audio=base64.b64encode(pcm[n*320:(n+1)*320]).decode()))
    await asyncio.sleep(.25)
    await ws.send_json(dict(done=True))
    await ws.close()


if __name__=='__main__':
    intent='--intent' in sys.argv or '--fixed' in sys.argv
    if intent:
        REPORT=REPORT.parent/('fixed' if '--fixed' in sys.argv else 'intent')
    modes=['guide','intent' if intent else 'adaptive']
    selected='intent' if intent else 'guide'
    route='test-intent' if intent else 'test-guide'
    rows=json.loads((REPORT/'metrics.json').read_text('utf8'))
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        server.HOST=HOST
        server.store.DATABASE=Path(tmp)/'test.sqlite'
        web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18049,log_level='warning'))
        thread=threading.Thread(target=web.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if web.started:break
                time.sleep(.05)
            assert web.started
            browser=pw.chromium.launch(channel='chrome',args=['--mute-audio','--autoplay-policy=no-user-gesture-required'])
            page=browser.new_page()
            page.goto('http://'+HOST+'/?mode=practice&model=qwen8_live&buffer='+selected+'#s01')
            page.locator('#bufferLabel').wait_for(timeout=6000)
            assert page.input_value('#micBuffer')==selected
            results=[]
            for i in range(len(rows)//2):
                pair=page.evaluate(JS,dict(i=i,route=route,modes=modes))
                print(i,pair,flush=True)
                assert all(item['first'] and not item['over'] for item in pair)
                results.append(dict(zip(modes,pair)))
            (REPORT/'browser.json').write_text(json.dumps(results,indent=2),encoding='utf8')
            browser.close()
        finally:
            web.should_exit=True
            thread.join(5)
