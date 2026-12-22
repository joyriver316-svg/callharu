const {chromium}=require(process.env.USERPROFILE+'/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')
;(async()=>{
 const browser=await chromium.launch({args:['--autoplay-policy=no-user-gesture-required']})
 try{
  const p=await browser.newPage()
  console.log('ready')
  for await (const clip of require('readline').createInterface({input:process.stdin})){
   const delay=await p.evaluate(base64=>new Promise((ok,fail)=>{
    const t=performance.now()
    const audio=new Audio('data:audio/wav;base64,'+base64)
    audio.onplaying=()=>{ok(performance.now()-t);audio.pause()}
    audio.onerror=()=>fail('invalid wave')
    audio.play().catch(fail)
   }),clip)
   console.log(delay)
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})