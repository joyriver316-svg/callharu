const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs')
;(async()=>{
 const browser=await chromium.launch({headless:true})
 try{
 const page=await browser.newPage({viewport:{width:1440,height:920}})
 const errors=[]
 page.on('pageerror',e=>{console.log(e.message);errors.push(e.message)})
 page.setDefaultTimeout(6000)
 const dir=[{id:2,company:'가을여행사',projectName:'국내여행 문의'},{id:3,company:'가을여행사',projectName:'해외'},
     {id:4,company:'별빛 주차장',projectName:'운영'}]
 const base={revision:9,created:'2026-12-19 13:43:00',topics:['납부 기한 연장'],signals:['직원 확인 필요']}
 const calls=[{...base,id:1,state:'확인 필요',persona:'proof',closed:false},
  {...base,id:2,state:'AI 안내 완료',persona:'rational',closed:true}]
 const tests=[]
 for(const cycle of [1,2])for(const persona of ['rational','benefit','proof','upset','human'])
 for(const phase of ['before','after'])for(const prior of [0,1]){
  const solved=!prior&&['proof','rational','upset'].includes(persona)&&!(phase==='before'&&persona==='proof')
  const needs=phase==='before'?['분할 절차']:persona==='proof'&&prior?['근거 위치']:[]
  tests.push({...base,cycle,prior,series:'a',phase,source:'isolated',persona,satisfied:solved,solved,policy:true,quality:100,
   needs,used:phase==='after'?['분할 절차']:[],topics:prior?['납부 기한 연장','분할 납부']:['추가 할인·감면'],
   gaps:[phase==='before'?600:450],transfer:solved?null:true})
 }
 const result={projects:[{...dir[0],label:'가을여행사 · 국내여행 문의',found:{'추가 할인·감면':20},revision:9,calls,tests,skipped:0}],
   advice:{'납부 기한 연장':'연장 가능 사유, 신청 기한, 희망 납부일, 승인 담당자와 결과 안내 방법','분할 납부':'허용 횟수','추가 할인·감면':'중복 허용 여부'}}
 const url=process.env.CALLGUARD_TEST_URL||'http://127.0.0.1:8017/'
 await page.route('**/project-customer-options',r=>r.fulfill({json:dir}))
 await page.route('**/project-options/*/diagnosis?*',r=>{
  let json=result
  if(r.request().url().includes('/4/'))json={...result,projects:[{...result.projects[0],tests:[],calls:[]}]}
  return r.fulfill({json})
 })
 await page.goto(url+'diagnosis?project=2&source=tests')
 await page.waitForSelector('#matrix tbody tr')
 assert.equal(await page.locator('#matrix tbody tr').count(),5)
 assert.match(await page.innerText('#scope'),/20쌍/)
 assert.match(await page.innerText('#rank'),/추가 검토 2 · 기존 점검 1/)
 assert.equal(await page.locator('#trend .double').count(),2)
 await page.selectOption('#causePhase','before')
 assert.match(await page.innerText('#rank'),/학습 전/)
 await page.selectOption('#causePhase','after')
 assert.equal(await page.locator('#kpis .card').count(),4)
 await page.selectOption('#round','0')
 assert.match(await page.innerText('#scope'),/10쌍/)
 await page.selectOption('#persona','benefit')
 assert.match(await page.innerText('#scope'),/2쌍/)
 await page.locator('#causes button').first().click()
 assert.equal(await page.locator('#drill article').count(),2)
 await page.click('#closeDrill')
 await page.selectOption('#round','')
 await page.selectOption('#persona','')
 for(const width of [1440,1280,960,390]){
  await page.setViewportSize({width,height:920})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
  if(process.env.DIAG_SHOTS&&[1440,390].includes(width))await page.screenshot({path:process.env.DIAG_SHOTS+'/'+width+'.png',fullPage:true})
 }
 await page.click('#calls')
 await page.waitForSelector('#matrix tbody tr')
 assert.match(await page.innerText('#causeNote'),/미처리 1건/)
 await page.locator('#matrix button').first().click()
 assert.equal(await page.locator('#drill a').getAttribute('href'),'/calls?project=2&call=1')
 await page.click('#closeDrill')
 await page.selectOption('#enterprise','별빛 주차장')
 await page.waitForSelector('#empty')
 assert.deepEqual(errors,[])
 console.log('dashboard filters, tabs, pairing, causes, recommendations, responsive layouts OK')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})