// Exercise local-only capture and playback helpers in Chromium without device input.
const {chromium}=require(process.env.USERPROFILE+'/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')
const fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch()
 try{
  const page=await browser.newPage()
  await page.goto('http://127.0.0.1:8030/app',{waitUntil:'domcontentloaded'})
  const code=fs.readFileSync('app/stores/local_shop.js','utf8').split("'use strict'")[0]
  const output=await page.evaluate(async code=>{
   const run=new Function('api','fetch',code+';return {localMicrophone,localSpokenReply,localParts}')
   let calls=[],messages=[],resume
   const test=run(async(path,d)=>{
    calls.push([path,d.seq,d.end,atob(d.chunk).length])
    return d.end?{text:'완료',candidate:'최종'}:{partial:'인식'}
   },async()=>{
    const stream=new ReadableStream({start(c){
     const send=s=>c.enqueue(new TextEncoder().encode(s))
     send('{"index":0,"aud')
     send('io":"one"}\n')
     resume=()=>{send('{"index":1,"audio":"two"}\n');c.close()}
    }})
    return new Response(stream,{headers:{'content-type':'application/x-ndjson'}})
   })
   const mic=test.localMicrophone(1,2,v=>messages.push(v))
   mic.chunk(new Float32Array(4096),16000)
   await new Promise(r=>setTimeout(r,30))
   mic.chunk(new Float32Array(4096),16000)
   const end=await mic.finish()
   const wrong=test.localMicrophone(1,2,v=>{})
   wrong.chunk(new Float32Array(4096),48000)
   const fallback=await wrong.finish()
   const tail=['문장 두 개입니다.']
   const head=await test.localSpokenReply(1,2,'F1',['안녕하세요.',...tail],tail)
   resume()
   const rest=await tail.read(1)
   return {calls,messages,end,fallback,head,rest}
  },code)
  assert.deepEqual(output.calls.map(row=>row.slice(1)),[[0,false,8192],[1,false,8192],[2,true,0]])
  assert.equal(output.end.candidate,'최종')
  assert.ok(output.messages.length)
  assert.equal(output.fallback,null)
  assert.equal(output.head,'one')
  assert.equal(output.rest,'two')
  console.log('Chromium audio transport OK')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
