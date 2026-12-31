"""Matched real-time replay of captured local Qwen tokens and PCM through Chrome."""
import asyncio
import base64
import json
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from fastapi import WebSocket
from playwright.sync_api import sync_playwright
from capture_s01_buffer import PATH,QUESTIONS,voice
import local_mic as server

HOST='127.0.0.1:18049'
results={}
captures={}


class Sink:
    def __init__(self,ws,key):
        self.ws=ws
        self.key=key
        self.pcm=bytearray()
        self.info={}
    async def send_json(self,msg):
        if 'audio' in msg:
            self.pcm.extend(base64.b64decode(msg['audio']))
        for k in ('timing','synthesis'):
            self.info.update(msg.get(k,{}))
        await self.ws.send_json(msg)


@server.app.websocket('/test-buffer/{i}/{mode}')
async def replay(ws:WebSocket,i:int,mode:str):
    await ws.accept()
    case=captures[i]
    sink=Sink(ws,(i,mode))
    start=time.monotonic()
    def tokens():
        for offset,token in case['tokens']:
            time.sleep(max(0,start+offset-time.monotonic()))
            yield token
    await ws.send_json(dict(begin=True))
    await voice.generated(sink,tokens(),{},True,mode=='adaptive')
    results[i,mode]=sink
    await ws.send_json(dict(done=True))
    await ws.close()


async def policy_checks():
    assert voice.hold_budget(dict(token=120,sentence=220),'네, 도와드리겠습니다.',2000)==0
    assert voice.hold_budget(dict(token=100,sentence=2400),'네, 맞습니다.',1500)==600
    assert voice.hold_budget(dict(token=100,sentence=5100),'네, 맞습니다.',1500)==200
    assert voice.hold_budget(dict(answer=110,sentence=100),'안녕하세요.',200)==0
    class Mock:
        async def send_json(self,msg):
            if 'timing' in msg:self.t=msg['timing']
    with patch.object(voice,'generate',return_value=(bytes(320),1)):
        for adaptive in (False,True):
            ws=Mock()
            await voice.generated(ws,iter(['하나뿐인 문장입니다.']),{},True,adaptive)
            assert ws.t['buffer']==0
    print('PASS: no single-sentence delay, fast path and bounded slow path',flush=True)


JS="""async ({i,route,modes})=>{
 const ctx=new AudioContext()
 await ctx.resume()
 const test=async mode=>{
  let started,first,empty,pauses=[],over=0
  let ready
  const init=new Promise(r=>ready=r)
  const player=haruLiveOutput(ctx,()=>{throw Error('worklet failed')},event=>{
   if(event==='ready')ready()
   if(event==='overflow')over++
   if(event==='empty')empty=performance.now()
   if(event==='start'){
    if(!first)first=Math.round(performance.now()-started)
    else if(empty)pauses.push(Math.round(performance.now()-empty))
    empty=null
   }
  })
  await init
  const result=await new Promise((resolve,reject)=>{
   const ws=new WebSocket('ws://'+location.host+'/'+route+'/'+i+'/'+mode)
   ws.onmessage=e=>{
    const m=JSON.parse(e.data)
    if(m.begin)started=performance.now()
    if(m.audio)player.push(m.audio)
    if(m.done)resolve({first,pauses,over})
   }
   ws.onclose=()=>reject(Error('unexpected close'))
  })
  player.close()
  return result
 }
 const pair=await Promise.all(modes.map(test))
 await ctx.close()
 return pair
}"""


if __name__=='__main__':
    asyncio.run(policy_checks())
    clips={}
    for i in range(len(QUESTIONS)):
        case=captures[i]=json.loads((PATH/f'{i}.json').read_text('utf8'))
        for p in case['pieces']:
            clips[p['part']]=((PATH/p['file']).read_bytes(),p['ms'])
    def generate(part):
        pcm,cost=clips[part]
        time.sleep(cost/1000)
        return pcm,cost
    with tempfile.TemporaryDirectory() as tmp,patch.object(voice,'generate',generate),sync_playwright() as pw:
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
            page.goto('http://'+HOST+'/?mode=practice&model=qwen8_live&buffer=adaptive#s01')
            page.locator('#bufferLabel').wait_for(timeout=6000)
            assert page.input_value('#micBuffer')=='adaptive'
            page.select_option('#micBuffer','direct')
            page.select_option('#model','echo')
            assert not page.is_visible('#bufferLabel')
            report=[]
            for i in captures:
                pair=page.evaluate(JS,dict(i=i,route='test-buffer',modes=['direct','adaptive']))
                assert results[i,'direct'].pcm==results[i,'adaptive'].pcm
                for mode,out in zip(['direct','adaptive'],pair):
                    info=results[i,mode].info
                    assert out['first'] and not out['over']
                    assert info['buffer']<=700
                    info['firstTts']=info.pop('first')
                    item=dict(question=QUESTIONS[i],mode=mode,**out,**info)
                    report.append(item)
                    print(item,flush=True)
            (PATH/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
            print('PASS: Chrome AudioWorklet, identical PCM, no overflow',flush=True)
            browser.close()
        finally:
            web.should_exit=True
            thread.join(5)
