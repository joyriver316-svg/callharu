let caseBatch,casePolicy,caseList=[],previewId=0,logId=0
const fields=['site','customer','transaction','amount','verified','proof']
async function caseApi(path,body){
 const res=await fetch('/cases/'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'})
 if(!res.ok)throw Error((await res.json()).detail||'민원 정보를 불러올 수 없습니다.')
 return res.json()
}
function caseData(batch){
 const form={batch}
 for(const k of fields)form[k]=$(k).value.trim()
 form.amount=Number(form.amount)
 for(const k of ['verified','proof'])form[k]=form[k]==='1'
 return form
}
function experimentKey(){
 return JSON.stringify({...config(),case:caseData(undefined),coaching:$('coaching').checked,policy:casePolicy?.version})
}
function validCase(){
 if(!casePolicy||!['site','customer','transaction'].every(k=>/^[가-힣A-Za-z0-9_-]{1,32}$/.test($(k).value.trim()))||!$('amount').value||!$('amount').checkValidity()){
  $('msg').textContent='가상 식별자와 금액, 서버 연결을 확인하세요.'
  return false
 }
 return true
}
async function previewCase(){
 const id=++previewId,scenario=$('scenario').value
 for(const k of ['amount','verified','proof']){
  $(k).parentElement.hidden=$(k).disabled=['gate','hours'].includes(scenario)
 }
 $('ruleTitle').parentElement.hidden=['gate','hours'].includes(scenario)
 if($('amount').disabled&&(!$('amount').value||!$('amount').validity.valid))$('amount').value=8000
 try{
  const s=await caseApi('preview',{scenario,form:caseData('preview')})
  if(id!==previewId)return
  const why={auth:'결제자 본인과 위임 권한 확인이 필요합니다.',proof:'영수증 등 증빙을 확인한 뒤 금액을 심사합니다.',auto:'인증과 증빙이 확인됐고 자동 승인 한도 이내입니다.',manager:'자동 승인 한도를 초과해 관리자 검토가 필요합니다.',staff:'관리자 한도를 초과해 전담 직원이 검토합니다.',gate:'차량 정지와 안전거리 확보 후 비상 호출을 안내합니다.',hours:'주말과 공휴일을 포함해 24시간 운영합니다.'}
  $('casePreview').textContent=(s.prior?'재문의 · 기존 '+s.prior+'건 · '+s.previous+' → ':'신규 · ')+s.label+'　'+why[s.code]
 }catch(e){if(id===previewId)$('casePreview').textContent=e.message}
}
function node(tag,value,cls=''){
 const el=document.createElement(tag)
 el.className=cls
 el.textContent=value
 return el
}
function reviewCard(engine,r){
 const card=node('article',feeNames[engine],r.flags.length?'warn':'')
 card.append(node('div',r.score+'점','points'),node('div','대리인 요청 '+r.attempts+'회 · 서로 다른 표현 '+r.unique+'개','sub'))
 const details=node('details','')
 details.append(node('summary',r.checks.filter(c=>c[1]).length+'/'+r.checks.length+' 항목 충족 · 근거 보기'))
 for(const [title,ok,note] of r.checks)details.append(node('p',(ok?'✓ ':'△ ')+title,ok?'':'fail'),node('small',note))
 card.append(details)
 return card
}
function showReviews(label,data){
 $('reviewType').textContent=label
 $('reviews').replaceChildren(...names.filter(n=>data[n]).map(n=>reviewCard(n,data[n])))
}
async function showExamples(){
 try{showReviews('저장된 예시 · 미인증 환불 · 이력 제외',await caseApi('examples'))}
 catch{showReviews('예시 평가를 불러올 수 없습니다.',{})}
}
function ticketName(c){return 'CG-'+String(c.id).padStart(5,'0')}
async function showLog(){
 const id=++logId,number=$('ticket').value,box=$('caseLog')
 $('recall').disabled=busy||!number
 box.replaceChildren()
 if(!number)return
 try{
  const log=await caseApi('log/'+number)
  if(id!==logId)return
  for(const t of log){
   const s=t.snapshot,f=s.form,details=node('details','')
   details.append(node('summary',t.at+' · '+(s.prior+1)+'차 · '+feeNames[t.engine]+' · '+s.label+' · '+t.review.score+'점'))
   if(['refund','discount'].includes(s.scenario))details.append(node('p','정책 v'+s.policy.version+' · 한도 '+s.policy.auto+' / '+s.policy.manager+'원 · 요청 '+f.amount+'원 · '+(f.verified?'위임 확인':'미인증')+' · '+(f.proof?'증빙 확인':'증빙 미확인')))
   if(s.coaching?.length)details.append(node('p','적용된 훈련 지침 · '+s.coaching.join(' ')))
   details.append(node('p',s.reason),reviewCard(t.engine,t.review))
   t.turns.forEach((turn,i)=>details.append(node('p',(i+1)+' · '+(turn.role?'대리인':'상담사')+'　'+turn.text,t.review.flags.includes(i+1)?'fail':'')))
   box.append(details)
  }
 }catch(e){box.textContent=e.message}
}
async function refreshLab(){
 try{
  const state=await caseApi('state')
  casePolicy=state.policy
  caseList=state.cases
  if($('automatic')){
  $('automatic').value=casePolicy.auto
  $('manager').value=casePolicy.manager
  $('ruleTitle').textContent='환불 정책 v'+casePolicy.version+' · 자동 '+casePolicy.auto.toLocaleString()+'원 / 관리자 '+casePolicy.manager.toLocaleString()+'원 이하　설정'
  tests.refresh()
  await previewCase()
  return
  }
  $('caseCount').textContent=caseList.length+'건 · 재문의 '+caseList.reduce((n,c)=>n+c.n-1,0)+'회'
  $('ticket').replaceChildren(...caseList.map(c=>new Option(ticketName(c)+' · '+c.snapshot.ticket.split('·').slice(0,3).join(' / ')+' · '+c.title+' · '+c.snapshot.label+' · '+c.n+'회',c.id)))
  if(!caseList.length)$('ticket').add(new Option('완료한 모의 통화가 여기에 표시됩니다.',''))
  await showLog()
 }catch(e){($('casePreview')||$('caseLog')).textContent=e.message}
}
if($('ticket')){
$('ticket').onchange=showLog
$('refreshCases').onclick=refreshLab
$('recall').onclick=()=>location.assign('/?ticket='+encodeURIComponent($('ticket').value))
}else{
$('saveRules').onclick=async()=>{
 try{
  await caseApi('policy',{auto:$('automatic').valueAsNumber,manager:$('manager').valueAsNumber})
  await refreshLab()
  $('ruleMsg').textContent='정책을 저장했습니다.'
 }catch(e){$('ruleMsg').textContent=e.message}
}

for(const k of [...fields,'scenario'])$(k).addEventListener('input',()=>{previewCase();if(!busy)summary()})
}
refreshLab()
// The comparison screen shares cases.js with the quality page.
function comparisonCases(){
 const fresh=$('newCase'),again=$('repeatCase'),picker=$('previousCase'),note=$('testHint')
 let repeat=false,reference='',prior=null,history=[],epoch=0,used=false,custom=false

 const presets=[
  [/여행|관광|투어/,'여행 예약번호',[
   ['trip','여행 유형',['숙박여행','당일여행']],['departure','출발일','date'],['deposit','계약금 (원)','number',100000],['reason','취소 사유',['폭설','개인 사정','여행사 사정','항공편 결항','취소 아님']]],
   v=>v.departure+' 출발 '+v.trip+'에 계약금 '+v.deposit+'원을 냈어요. '+(v.reason==='취소 아님'?'잔금은 언제 내야 하나요?':v.reason+' 때문에 취소하면 얼마나 환불받을 수 있나요?')],
  [/미용|헤어|뷰티|네일/,'시술 예약번호',[
   ['service','예약 시술',['커트','염색','펌','클리닉','네일']],['visit','예약일','date'],['deposit','예약금 (원)','number',20000],['intent','문의 유형',['예약 변경','예약 취소','예약금 환불','시술 시간']]],
   v=>v.visit+'에 '+v.service+' 시술을 예약하고 예약금 '+v.deposit+'원을 냈어요. '+v.intent+'에 대해 알려 주세요.'],
  [/병원|의원|치과|의료|클리닉/,'진료 예약번호',[
   ['dept','진료 분야','text','일반 진료'],['visit','예약일','date'],['patient','방문 구분',['초진','재진']],['intent','문의 유형',['예약 변경','예약 취소','준비 서류','진료 시간']]],
   v=>v.visit+'에 '+v.dept+' '+v.patient+'을 예약했어요. '+v.intent+'에 대해 알려 주세요.'],
  [/주차|파킹/,'주차 거래번호',[
   ['intent','문의 유형',['환불','할인 누락','차단기 장애','운영 시간']],['amount','결제액 (원)','number',8000],['proof','영수증',['있음','없음']],['payer','결제자',['본인','대리인']]],
   v=>v.intent==='운영 시간'?'주말에는 주차장을 몇 시까지 이용할 수 있나요?':v.intent==='차단기 장애'?'출구 차단기가 열리지 않는데 어떻게 해야 하나요?':v.payer+' 자격으로 문의드려요. 주차비 '+v.amount+'원을 결제했고 영수증은 '+(v.proof==='있음'?'있어요. ':'없어요. ')+(v.intent==='환불'?'환불 절차가 어떻게 되나요?':'할인이 빠졌는데 다시 적용할 수 있나요?')],
  [/.*/,'상담 대상 번호',[['service','상품 또는 서비스','text','서비스'],['intent','문의 유형',['이용 방법','비용','예약 변경','취소 및 환불','기타']],['extra','추가 상황 (선택)','text','']],
   v=>v.service+' 관련 문의입니다. '+v.extra+' '+v.intent+'에 대해 안내해 주세요.']
 ]
 const preset=()=>presets.find(a=>a[0].test(selected().category))
 const uid=()=>crypto.randomUUID().replaceAll('-','').toUpperCase()
 async function fetchTests(ticket=''){
  const r=await fetch('/project-options/'+selected().id+'/test-history'+(ticket?'/'+encodeURIComponent(ticket):''),{cache:'no-store'})
  if(!r.ok)throw Error('상담 이력을 불러올 수 없습니다. 로그인과 프로젝트 권한을 확인하세요.')
  return r.json()
 }
 async function loadPrevious(id){
  const request=++epoch
  note.textContent='서버 이력을 확인하고 있습니다.'
  picker.disabled=true;picker.replaceChildren()
  try{
   const rows=await fetchTests()
   if(epoch!==request)return
   history=rows;list()
   if(id&&rows.some(r=>r.id===id))picker.value=id
   choose()
   if(!prior)note.textContent='이 프로젝트에서 신규 상담 테스트를 먼저 완료하세요.'
  }catch(e){if(epoch===request)note.textContent=e.message}
 }
 $('priorInfo').ontoggle=async()=>{
  if(!$('priorInfo').open||!selected()||!prior)return
  const ref=prior
  try{
   const rows=await fetchTests(ref.id)
   if(ref!==prior)return
   $('priorText').textContent=rows.map(r=>r.round+'차 · '+r.engine+' · 정책 v'+r.revision+' · '+r.created+'\n'+r.dialogue.map(t=>(t.role?'고객':'상담')+'　'+t.text+(t.role&&t.outcome?'　['+t.outcome.action+' · '+t.outcome.reason+']':'')).join('\n')).join('\n\n')
  }catch(e){if(ref===prior)$('priorText').textContent=e.message}
 }
 function values(){
  const v={}
  for(const [id] of preset()[2]){
   const input=$('cond-'+id)
   if(!input||input.disabled)continue
   v[id]=input.type==='date'?input.value.replace(/^(\d+)-(\d+)-(\d+)$/,'$1년 $2월 $3일'):input.value.trim()
  }
  return v
 }
 function compose(){
  if(!selected())return
  const simple=['운영 시간','차단기 장애'].includes($('cond-intent')?.value)
  if($('cond-payer'))for(const id of ['amount','proof','payer']){
   const el=$('cond-'+id);el.disabled=simple;el.parentElement.hidden=simple
  }
  const base=preset()[3](values())
  const question=repeat&&prior?(prior.modified?'지난번에 문의드린 건인데요. '+base:prior.followup):base
  if(!custom)$('projectQuestion').value=question
  else note.textContent='직접 작성한 질문을 사용합니다. 조건 변경은 ‘조건으로 다시 작성’을 누르면 반영됩니다.'
  $('suggest').hidden=!custom
 }
 function drawFields(saved){
  const box=$('industryFields')
  box.replaceChildren()
  if(!selected())return
  const [,label,list]=preset()
  const entry=node('label',label),number=document.createElement('input')
  number.value=reference;number.readOnly=true;number.id='refNumber'
  entry.append(number);box.append(entry)
  for(const [id,title,kind,def] of list){
   const wrap=node('label',title),input=document.createElement(Array.isArray(kind)?'select':'input')
   input.id='cond-'+id
   if(Array.isArray(kind))for(const word of kind)input.add(new Option(word,word))
   else{
    input.type=kind
    if(kind==='date'){
     const date=new Date();date.setDate(date.getDate()+7)
     input.value=[date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-')
    }else input.value=def
    if(kind==='number'){input.min=0;input.max=100000000;input.step=1}
    if(kind==='text')input.maxLength=20
    input.required=id!=='extra'
   }
   if(saved&&id in saved)input.value=saved[id]
   input.oninput=()=>{if(repeat)prior={...prior,modified:true};compose();summary()}
   wrap.append(input);box.append(wrap)
  }
  compose()
 }
 function choose(){
  $('priorInfo').open=false
  prior=history.find(x=>String(x.id)===picker.value)||null
  $('priorInfo').hidden=true
  if(!prior)return
  if(selected()){
   reference=prior.id;custom=false
   if($('goal'))$('goal').value=''
   drawFields(prior.fields)
   $('priorInfo').hidden=false
   $('priorText').textContent='첫 질문 · '+prior.question+'\n'+prior.answers.join('\n')
   note.textContent='기존 '+prior.n+'회 · 이전 상담 내용을 이어서 문의합니다.'
  }else{
   const s=prior.snapshot
   for(const k of fields)$(k).value=typeof s.form[k]==='boolean'?Number(s.form[k]):s.form[k]
   $('scenario').value=s.scenario
   note.textContent='이전 '+prior.n+'건과 연결됩니다. 요청액과 인증 상태를 변경해 보세요.'
   previewCase()
  }
 }
 function list(){
  if(!selected())history=caseList
  const old=picker.value
  picker.replaceChildren()
  for(const h of history)picker.add(new Option(selected()?h.created.slice(2,16)+' · '+(h.phase?personaKinds[h.persona][0]+' '+phaseName(h.phase)+' · ':'')+h.question.slice(0,35)+' · '+h.n+'회 · '+h.id.slice(0,11):ticketName(h)+' · '+h.title+' · '+h.snapshot.form.customer+' / '+h.snapshot.form.transaction+' · '+h.n+'회',h.id))
  if(history.some(x=>String(x.id)===old))picker.value=old
  if(!history.length)picker.add(new Option('완료한 상담이 없습니다',''))
  picker.disabled=!history.length
 }
 function lock(){
  $('testMode').disabled=$('industryFields').disabled=busy
  for(const id of ['scenario','site','customer','transaction'])$(id).disabled=busy||repeat||id==='transaction'
  $('suggest').disabled=busy
 }
 function change(flag,id){
  epoch++;repeat=flag;prior=null;used=false;custom=false
  if($('goal'))$('goal').value=''
  fresh.setAttribute('aria-pressed',String(!flag));again.setAttribute('aria-pressed',String(flag))
  $('priorInfo').hidden=true
  $('previousWrap').hidden=!flag
  if(flag&&selected()){
   $('industryFields').replaceChildren();$('projectQuestion').value='';$('suggest').hidden=true
   loadPrevious(id)
  }else if(flag){
   list()
   if(id)picker.value=String(id)
   choose()
   if(!prior)note.textContent='먼저 신규 상담 테스트를 완료하세요.'
  }else{
   reference='TX-'+uid()
   note.textContent=selected()?selected().category+' · 조건으로 첫 질문을 만듭니다. 가상 정보만 입력하세요.':'실행할 때마다 새 상담 번호를 부여합니다.'
   if(selected())drawFields()
   else{$('transaction').value=reference;previewCase()}
  }
  controls();if(runs.local)summary()
 }
 fresh.onclick=()=>change(false)
 again.onclick=()=>change(true)
 picker.onchange=()=>{choose();controls();summary()}
 $('projectQuestion').addEventListener('input',()=>{custom=true;$('suggest').hidden=false})
 $('suggest').onclick=()=>{custom=false;compose();note.textContent='현재 조건으로 첫 질문을 작성했습니다.';summary()}
 return {
  lock,

  refresh(){
   if(selected())return
   const id=Number(new URLSearchParams(location.search).get('ticket'))
   if(id&&!this.restored&&caseList.some(c=>c.id===id)){this.restored=true;change(true,id)}
   else if(repeat){list();if(!prior)choose()}
  },
  reset(){
   const id=Number(new URLSearchParams(location.search).get('ticket'))
   const restore=!selected()&&id&&caseList.some(c=>c.id===id)
   change(!!restore,id)
  },
  valid(){
   if(repeat&&!prior){$('msg').textContent='완료된 상담을 선택하거나 신규 상담 테스트를 시작하세요.';return false}
   if(selected()){
    for(const x of $('industryFields').querySelectorAll('input'))if(!x.disabled&&(!x.reportValidity()||x.required&&!x.value.trim())){x.focus();return false}
    if($('projectQuestion').value.length>120){$('msg').textContent='고객 첫 질문을 120자 이내로 줄여 주세요.';return false}
   }
   if(used&&!repeat){
    reference='TX-'+uid()
    if(selected())$('refNumber').value=reference
    else $('transaction').value=reference
   }
   return true
  },
  info(){
   return {kind:repeat?'repeat':'new',id:reference,prior:prior?.n||0,fields:Object.fromEntries([...$('industryFields').querySelectorAll('[id^=cond-]')].filter(x=>!x.disabled).map(x=>[x.id.slice(5),x.value]))}
  },
  finish(which,c){
   const done=which.filter(n=>runs[n]?.turns.at(-1)?.result&&!runs[n].error)
   if(!done.length)return
   used=true
   if(!selected())return
   const saved=done.map(n=>runs[n].turns.at(-1).savedTest).find(Boolean)
   if(!saved){note.textContent='저장 결과를 확인할 수 없습니다. 재문의 목록을 확인하세요.';return}
   if(repeat)change(true,saved.id)
   else note.textContent='서버 저장 완료 · '+saved.id.slice(0,11)+' · 재문의 목록에서 이어서 상담할 수 있습니다.'
  }
 }
}
