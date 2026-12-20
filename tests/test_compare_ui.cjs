const {chromium}=require('playwright'),assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({headless:true})
 try{
 const p=await b.newPage({viewport:{width:1366,height:820}})
 p.setDefaultTimeout(4500)
 const errors=[]
 p.on('pageerror',e=>{console.log(e.stack.slice(0,350));errors.push(e.message)})
 const url=process.env.CALLGUARD_TEST_URL||'http://127.0.0.1:8017/'
 const project=(category,i)=>({id:i+1,category,active:true,published:1,revision:8,label:'테스트 '+category,profile:{warmth:'보통',tone:'격식체',strength:'표준',voice:'F1',speed:1,permissions:['요금']},greeting:'안녕하세요.'})
 await p.route('**/project-options',r=>r.fulfill({json:['주차장','여행사','병원','미용실','호텔'].map(project)}))
 await p.route('**/policy-auth/status',r=>r.fulfill({json:{user:{id:3}}}))
 await p.route('**/cases/state',r=>r.fulfill({json:{policy:{version:2,auto:100,manager:200},cases:[{id:31,n:2,title:'할인',snapshot:{scenario:'discount',form:{site:'테스트',transaction:'ABC',customer:'C2',amount:8000,verified:true,proof:false}}}]}}))
 const messages=[],saved=new Map(),diagnoses=[]
 await p.route('**/project-options/*/diagnosis',r=>{diagnoses.push(r.request().postDataJSON());return r.fulfill({json:{saved:true}})})
 await p.route('**/project-options/*/test-history',route=>{
  const id=route.request().url().split('/').at(-2)
  return route.fulfill({json:saved.get(id)||[]})
 })
 await p.routeWebSocket('**/compare',ws=>ws.onMessage(s=>{
  if(s==='next')return
  const v=JSON.parse(s);messages.push(v)
  const c=v.config
  let savedTest
  if(c.test){
   const t=c.test
   savedTest={id:t.id,n:t.prior+1}
   saved.set(String(c.projectId),[{...savedTest,fields:t.fields,question:c.question,created:'2026-12-19 00:00',answers:['이전 답변'],followup:'지난번에 안내받은 조건 외에 다른 방법이 있을까요?'}])
  }
  const sample={audio:Buffer.alloc(64).toString('base64'),role:0,voice:'F1',text:'안녕하세요.',ms:10,first_ms:2}
  if(c.selection==='practice'){
   const row={...sample,phase:c.phase,persona:c.persona,patterns:c.phase==='after'?['걱정 공감']:[]}
   const q={...row,role:1,text:c.autonomous?'비용이 부담돼요. 자동 고객 질문 '+c.persona:c.question}
   const final={...row,outcome:{action:'해결 수용',reason:'테스트'},terminal:true}
   for(const x of [row,q,{...row,text:(c.drills?.length?'비용이 부담되셨겠어요. ':'')+'약관 2쪽입니다.',evidence:[{place:'2쪽'}],applied:c.drills},{...final,role:1},{...final,result:'종료',savedTest}])ws.send(JSON.stringify(x))
   return
  }
  for(const x of [sample,{...sample,role:1,text:v.config.question||'문의'},{...sample,savedTest,result:'완료',text:'테스트 답변'}])ws.send(JSON.stringify(x))
 }))
 const ready=()=>p.waitForFunction(()=>!document.querySelector('#local').disabled)
 const run=async()=>{await p.click('#local');await ready()}
 await p.goto(url)
 await ready()
 await p.uncheck('#listen')
 await p.click('#repeatCase')
 assert.equal(await p.inputValue('#transaction'),'ABC')
 await run()
 assert.equal(messages.at(-1).case.transaction,'ABC')
 await p.click('#newCase')
 assert.notEqual(await p.inputValue('#transaction'),'ABC')
 for(const i of [1,3,4,5,2]){
  await p.selectOption('#projectSelect',String(i))
  console.log(i,await p.inputValue('#projectQuestion'))
  assert.ok(await p.isHidden('#parkingFields'))
  assert.ok((await p.inputValue('#projectQuestion')).length>5)
 }
 // This case verifies the generated form text, not autonomous customer speech.
 await p.uncheck('#autoQuestion')
 await p.fill('#cond-deposit','250000')
 await run()
 const first=messages.at(-1).config
 assert.match(first.question,/250000/)
 await p.click('#repeatCase')
 await p.waitForFunction(()=>document.querySelector('#previousCase').value!=='')
 console.log('again',await p.inputValue('#projectQuestion'),await p.innerText('#testHint'))
 await run()
 assert.equal(messages.at(-1).config.test.id,first.test.id)
 assert.match(messages.at(-1).config.question,/지난번/)
 await p.click('#newCase')
 assert.notEqual(await p.inputValue('#refNumber'),first.test.id)
 await p.selectOption('#projectSelect','3')
 await p.click('#repeatCase')
 await p.waitForFunction(()=>document.querySelector('#testHint').textContent.includes('먼저 완료'))
 assert.equal(await p.inputValue('#previousCase'),'')
 await p.goto(url+'?project=2');await ready();await p.click('#repeatCase')
 await p.waitForFunction(()=>document.querySelector('#previousCase').value!=='')
 assert.equal(await p.inputValue('#previousCase'),first.test.id)
 for(const width of [1366,390]){
  await p.setViewportSize({width,height:860})
  console.log(width,await p.evaluate(()=>[document.documentElement.scrollWidth,document.querySelector('#actions').getBoundingClientRect().bottom]))
 }
 await p.click('#newCase')
 await p.uncheck('#listen')
 await p.check('#autoQuestion')
 await p.selectOption('#persona','benefit')
 await p.selectOption('#cycles','2')
 await p.click('#practiceRun')
 await p.waitForFunction(()=>document.querySelector('#practiceState').textContent.includes('완료'))
 const batch=messages.slice(-8).map(m=>m.config)
 assert.equal(new Set(batch.map(c=>c.test.id)).size,4)
 assert.equal(diagnoses.length,8)
 assert.equal(new Set(diagnoses.map(x=>x.series)).size,1)
 assert.ok(diagnoses.every(x=>!x.turns&&!x.question&&x.targeted))
 for(let i=0;i<8;i++){
  const c=batch[i]
  assert.equal(c.phase,i%4<2?'before':'after')
  assert.equal(c.persona,'benefit')
  assert.equal(c.test.prior,i%2)
  if(i%2)assert.equal(c.test.id,batch[i-1].test.id)
  if(i%4>1)assert.equal(c.question,'비용이 부담돼요. 자동 고객 질문 benefit')
  assert.deepEqual(c.drills,i%4>1?['비용 공감']:[])
 }
 assert.match(await p.innerText('#drillList'),/비용 공감/)
 assert.equal(await p.locator('#practiceRows tr').count(),2)
 assert.match(await p.innerText('#practiceRows'),/100% \(2\/2\)/)
 assert.equal(await p.locator('#practiceLog button').count(),8)
 await p.selectOption('#cycles','1')
 await p.selectOption('#persona','all')
 p.once('dialog',d=>d.accept())
 await p.click('#practiceRun')
 await p.waitForFunction(()=>document.querySelector('#practiceState').textContent.includes('20통 저장'))
 assert.equal(await p.locator('#practiceRows tr').count(),10)
 await p.selectOption('#practiceGroup','persona')
 assert.equal(await p.locator('#practiceRows tr').count(),5)
 assert.match(await p.innerText('#practiceRows'),/100% \(2\/2\)/)
 assert.equal(new Set(messages.slice(-20).map(m=>m.config.persona)).size,5)
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
 for(const {config} of messages.slice(-20)){
  if(config.persona!=='benefit')assert.deepEqual(config.drills,[])
 }
 await p.goto(url+'?project=2&persona=proof#personaBox');await ready()
 assert.equal(await p.inputValue('#persona'),'proof')
 assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})