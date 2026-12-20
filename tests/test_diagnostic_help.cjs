const {chromium}=require("playwright"), assert=require("node:assert/strict")
;(async()=>{
 const browser=await chromium.launch({headless:true})
 try{
  const p=await browser.newPage(), origin=process.env.CALLGUARD_TEST_URL||'http://127.0.0.1:8017'
  const errors=[]
  p.setDefaultTimeout(4000)
  p.on('pageerror',e=>errors.push(e.message))
  async function help(name){
   const b=p.getByRole('button',{name:name+' 도움말',exact:true})
   const box=await b.boundingBox()
   assert.equal(box.width,18,name)
   assert.equal(box.height,18,name)
   assert.equal(await b.evaluate(el=>getComputedStyle(el).borderRadius),'50%')
   await b.click()
   const d=p.locator('#cgHelp[open]')
   assert.equal(await d.locator('h2').innerText(),name)
   assert.ok((await d.locator('p').allTextContents()).every(t=>t.length>10))
   assert.ok(await d.evaluate(el=>el.getBoundingClientRect().right<=innerWidth+1))
   await p.keyboard.press('Escape')
   assert.ok(await b.evaluate(el=>el===document.activeElement))
  }
  for(const width of [1366,390]){
   await p.setViewportSize({width,height:810})
   await p.goto(new URL('/diagnosis',origin).href)
   await help('AI 상담 역량 진단')
   await p.goto(new URL('/quality',origin).href)
   await help('상담 품질 평가')
   await help('AI 상담 품질 감독관')
   await p.click('[data-panel="history"]')
   await help('모의 통화 이력')
   await help('평균 문맥 점수')
   await help('분석 통화')
   await p.click('[data-panel="cases"]')
   await help('주차장 협상 평가 예시')
   await p.click('[data-panel="supervisor"]')
   await help('검토가 필요한 통화 우선')
  }
  assert.deepEqual(errors,[])
  console.log("diagnosis and quality help passed")
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
