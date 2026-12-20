const {chromium}=require('playwright'),assert=require('node:assert/strict'),crypto=require('node:crypto')
;(async()=>{
 const browser=await chromium.launch({headless:true})
 try{
  const page=await browser.newPage(),origin=new URL(process.env.CALLGUARD_TEST_URL).origin
  assert.equal(new URL(origin).hostname,'127.0.0.1')
  page.setDefaultTimeout(5000)
  page.on('pageerror',e=>console.error(e.message))
  const post=async(path,data)=>{
   const r=await page.request.post(origin+path,{headers:{'X-CG-Policy':'1',Origin:origin},data})
   assert.ok(r.ok(),await r.text())
  }
  await post('/policy-auth/setup',{login:'author',name:'담당자',password:crypto.randomBytes(15).toString('hex')})
  await post('/project-options',{company:'시험',category:'주차장',active:true,greeting:'안녕하세요'})
  await page.goto(origin+'/policies?project=1&designer=분할%20납부')
  const loc=id=>page.locator('#pw'+id)
  await loc('Scope').fill('월 정기권 고객')
  assert.equal(await loc('Topic').inputValue(),'분할 납부')
  await loc('Condition').fill('월별로 납부합니다.')
  await loc('Step').fill('담당 직원에게 문의해 주세요.')
  for(const width of [1100,390]){
   await page.setViewportSize({width,height:730})
   assert.ok(await page.locator('#policyWizard').evaluate(d=>d.scrollWidth<=d.clientWidth))
   if(process.env.DIAG_SHOTS)await page.screenshot({path:process.env.DIAG_SHOTS+'/designer-'+width+'.png'})
  }
  await loc('Run').click()
  await loc('Ack').waitFor()
  assert.ok(await loc('Run').isDisabled())
  await loc('Ack').check()
  await loc('Text').fill('분할 납부는 직원과 상의해 주세요.')
  assert.ok(await loc('Ack').isHidden())
  await loc('Run').click()
  await loc('Ack').check()
  await loc('Run').click()
  await page.locator('#policyWizard').waitFor({state:'hidden'})
  await page.click('#designLaunch')
  await loc('Topic').selectOption('분할 납부')
  for(const k of ['Scope','Condition','Step'])await loc(k).fill('적용 조건')
  await loc('Run').click()
  await loc('Alerts').waitFor()
  assert.ok(await loc('Run').isDisabled())
  console.log('Designer desktop, mobile, review, apply and duplicate checks passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
