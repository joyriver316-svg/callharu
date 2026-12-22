'use strict'
// Local-only scenario UI. No microphone, telephony SDK, model calls or provider credentials.
const outboundLab=(()=>{
 const labels=['AI 발신 연습','모델 비교']
 const names=['경량형','일반형','실시간형']
 const note=['자체 서버 구성 예시','자체 서버 구성 예시','외부 서비스 구성 예시']
 const num=n=>n.toLocaleString('ko-KR')
 const money=n=>num(n)+'원'
 const post=data=>api('dev-outbound',data)
 const icon=path=>`<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`
 const phone=icon('M5 3h4l2 5-3 2q2 4 6 6l2-3 5 2v4q0 2-2 2C11 21 3 13 3 5q0-2 2-2M15 9l6-6m-6 0h6v6')
 const compare=icon('M3 3v18h18M7 16v-4m5 4V6m5 10V9')
 const scenarios=[
  [icon('M4 5h16v16H4zM4 10h16M8 3v4m8-4v4m-8 8 3 3 5-5'),'방문 여부와 변경 요청 확인'],
  [phone,'요청한 문의에 다시 연락'],
  [icon('M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M8 10v1m8-1v1m-8 3q4 5 8 0'),'이용 후기와 불편 사항 확인']
 ]
 function head(index,title,copy){
  return `<section class="ddIntro"><div><span>개발 전용 · 모의 테스트</span><h2>${title}</h2><p>${copy}</p></div>
   <button data-view="${labels[1-index]}">${index?phone:compare} ${labels[1-index]} →</button></section>`
 }
 function models(body,{plan,models,history}){
  const connected=history.filter(h=>h.seconds>0)
  const mean=connected.length?Math.ceil(connected.reduce((n,h)=>n+h.seconds,0)/connected.length):0
  const input=(id,label,value,max,unit,min=0)=>`<label>${label}<span class="obUnit"><input name="${id}" type="number" min="${min}" max="${max}" step="1" value="${value}" required><span>${unit}</span></span></label>`
  body.innerHTML=`<div class="dd ob">${head(1,'발신 규모에 맞는 구성 찾기','모의 발신에서 비교할 모델과 가정 단가를 설정합니다. 실제 서버 모델과 요금제에는 영향을 주지 않습니다.')}
   <form id="obPlan" class="ddCard">
    <div class="between"><h3>월간 사용량 가정</h3><button id="obReset" type="button">저장 상태로 되돌리기</button></div>
    <div class="obTriple">${input('calls','한 달 연결 건수',plan.calls,1000000,'건',1)}${input('seconds','건당 평균 통화',plan.seconds,3600,'초',1)}${input('budget','월 예산',plan.budget,1000000000,'원')}</div>
    <div class="between"><small>${mean?'최근 모의 발신 중 연결된 '+connected.length+'건 · 대화 길이로 추정한 평균 '+mean+'초':'모의 발신을 완료하면 대화 길이를 기준으로 평균 시간을 불러올 수 있습니다.'}</small>
    ${mean?'<button id="obMean" type="button">연습 평균 적용</button>':''}</div>
    <small>아래 단가는 계산을 위한 임의의 예시입니다. 이용 예정인 모델의 분당 원가를 직접 입력하세요.</small>
    <div class="obTriple">${models.map((name,i)=>`<section class="obModel">
     <label><input type="radio" name="model" value="${i}" ${i===plan.model?'checked':''}><span>${names[i]}<b>${esc(name)}</b></span></label>
     <small>${note[i]}</small>${input('rate'+i,'가정 단가',plan.rates[i],100000,'원/분')}
     <output id="obCost${i}"></output><div class="obMeter"><i></i></div><small class="obBudget"></small>
     </section>`).join('')}</div>
    <div class="ddBubble" id="obEstimate" role="status"></div>
    <div id="obAdvice"></div>
    <small>월 연결 건수 × 평균 초 ÷ 60 × 분당 단가를 원 단위로 올림합니다. 통신료·세금·서버 고정비는 제외합니다. 실제 지연 시간과 음질은 서버 연결 후 측정할 수 있습니다.</small>
    ${submit('모의 기본 모델로 저장하고 발신 연습')}</form></div>`
  const formEl=$('obPlan')
  function read(){
   const d=new FormData(formEl)
   return {model:+d.get('model'),rates:models.map((_,i)=>+d.get('rate'+i)),calls:+d.get('calls'),seconds:+d.get('seconds'),budget:+d.get('budget')}
  }
  function update(){
   const {rates,calls,seconds,budget,model}=read()
   const valid=formEl.checkValidity()
   const costs=rates.map(rate=>Math.ceil(rate*calls*seconds/60))
   const max=Math.max(1,...costs)
   const box=$('obAdvice')
   box.replaceChildren()
   if(valid&&costs[model]>budget){
    const cheapest=costs.indexOf(Math.min(...costs))
    const limit=Math.floor(budget*60/(rates[model]*seconds))
    box.textContent='선택한 단가로는 월 '+num(limit)+'건까지 예산 안에서 연습할 수 있습니다. '
    if(costs[cheapest]<=budget){
     const alt=document.createElement('button')
     alt.type='button'
     alt.textContent=models[cheapest]+' 선택 · 월 '+money(costs[cheapest])
     alt.onclick=()=>{formEl.elements.model.value=String(cheapest);update()}
     box.append(alt)
    }
   }
   formEl.querySelectorAll('.obModel').forEach((card,i)=>{
    const balance=budget-costs[i]
    $('obCost'+i).textContent=valid?'월 '+money(costs[i]):'—'
    card.querySelector('i').style.width=valid?costs[i]/max*100+'%':'0'
    const msg=card.querySelector('.obBudget')
    msg.classList.toggle('obOver',balance<0)
    msg.textContent=valid?(balance<0?'예산 초과 ':'예산 잔액 ')+money(Math.abs(balance)):''
   })
   $('obEstimate').textContent=valid?models[model]+' 선택 · 월 '+num(Math.round(calls*seconds/6)/10)+'분 · 예상 '+money(costs[model])+(costs[model]===Math.min(...costs)?' · 가장 낮은 예상 비용':' · 가장 저렴한 구성보다 '+money(costs[model]-Math.min(...costs))+' 높음'):'입력 범위와 숫자를 확인해 주세요.'
  }
  const snapshot=JSON.stringify(read())
  body.draftLabel='모델 비교'
  body.dirty=()=>JSON.stringify(read())!==snapshot||!formEl.checkValidity()
  if(mean)$('obMean').onclick=()=>{formEl.elements.seconds.value=mean;update()}
  formEl.oninput=update
  $('obReset').onclick=()=>{formEl.reset();update()}
  update()
  form('obPlan',async()=>{
   body.saving=()=>true
   formEl.inert=true
   try{
    await post({action:'settings',...read()})
    if(!body.isConnected)return
    body.dirty=null;body.saving=null
    business(labels[0]);toast('모의 발신에만 적용했습니다.')
   }finally{body.saving=null;formEl.inert=false}
  })
 }
 const renderLines=lines=>lines.map(([role,t])=>`<div class="obLine ${role==='고객'?'obRight':''}"><small>${esc(role)}</small><p>${esc(t)}</p></div>`).join('')
 function calls(body,p,data,target){
  let scenario=target?.scenario||data.scenarios[0],path=[],token='',running=false,busy=false
  const {tasks,models,plan}=data
  body.innerHTML=`<div class="dd ob">${head(0,'고객에게 먼저 전화해 보세요','전화를 건 뒤 고객의 응답을 선택하며 연습합니다. 실제 전화, 음성 생성, 문자 발송과 예약 변경은 없습니다.')}
   <div class="ddGrid obGrid">
    <section class="ddCard"><h3>발신 목적</h3>
     <fieldset id="obSetup"><div class="obChoices">${data.scenarios.map((name,i)=>`<button data-case="${i}">${scenarios[i][0]}<span><b>${esc(name)}</b><small>${scenarios[i][1]}</small></span></button>`).join('')}</div>
     <label>연습 대상<select id="obTask"></select></label>
     <small id="obTarget"></small>
     <button type="button" id="obCreate">모의 일정 만들기 →</button>
     <label>비용 계산용 모델<select id="obModel">${models.map((m,i)=>`<option value="${i}" ${plan.model===i?'selected':''}>${esc(m)} · ${money(plan.rates[i])}/분</option>`).join('')}</select></label>
     <small>예시 단가로 계산합니다. 대화는 모델 선택과 관계없이 같은 규칙으로 진행됩니다.</small></fieldset>
     <button class="primary" id="obStart">${phone} 모의 발신 시작</button>
    </section>
    <section class="ddCard obPhone"><div class="between"><h3>${esc(p.shop)}</h3><span id="obState" class="tag">준비</span></div>
     <div id="obThread" role="log" aria-label="발신 대화"></div>
     <div id="obResult" role="status"></div><div id="obActions"></div><div id="obError" role="alert"></div>
    </section>
   </div>
   <section class="ddCard"><div class="between"><h3>모의 발신 기록</h3><small>계정별 최근 30건 · 실제 과금 없음</small></div><div id="obHistory"></div></section>
  </div>`
  const setup=$('obSetup'),task=$('obTask'),start=$('obStart'),model=$('obModel'),thread=$('obThread'),status=$('obState'),actions=$('obActions'),result=$('obResult'),error=$('obError')
  body.saving=()=>busy;body.dirty=()=>running;body.draftLabel='진행 중인 모의 통화'
  function history(){
   $('obHistory').innerHTML=data.history.map(r=>`<details><summary><span>${stamp(r.created)} · ${esc(r.scenario)}${r.task?' #'+r.task:''}</span><b>${esc(r.result)}</b><small>${esc(r.model)} · 약 ${r.seconds}초 · ${money(r.cost)}</small></summary>
    ${renderLines(r.lines)||'<small>통화 연결 전 종료</small>'}<small>발신 당시 가정 단가 · ${money(r.rate)}/분</small></details>`).join('')||'<small>모의 통화를 끝내면 대화와 결과가 여기에 남습니다.</small>'
  }
  function ready(){
   thread.innerHTML=`<div class="obReady">${phone}<b>${esc(scenario)}</b><p>모의 발신을 시작한 뒤 고객의 응답을 골라 보세요.</p><small>연결 → 통화 의사 확인 → 상담 → 결과</small></div>`
   status.textContent='준비';result.innerHTML=actions.innerHTML=error.textContent=''
   start.classList.add('primary');start.innerHTML=phone+' 모의 발신 시작'
  }
  function choose(i){
   scenario=data.scenarios[i]
   setup.querySelectorAll('[data-case]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.case===i)))
   const available=tasks.filter(t=>t.kind===['예약','다시 전화'][i])
   const demo=i===0?'예시 예약 · 방문자 A':i===1?'예시 문의 · 이용자 B':'예시 고객 C'
   task.innerHTML='<option value="">'+demo+'</option>'+available.map(t=>`<option value="${t.id}">#${t.id} · ${esc(t.label)} · ${esc(t.slot.replace('T',' '))}</option>`).join('')
   $('obCreate').hidden=i===2
   $('obCreate').onclick=()=>business('모의 업무',{kind:i===0?'예약':'다시 전화'})
   $('obTarget').textContent=i===2?'가상의 고객으로 진행합니다.':available.length?'모의 업무에서 승인한 일정 '+available.length+'건을 선택할 수 있습니다.':'연습할 일정이 없으면 예시 고객으로 바로 시작하세요.'
   ready()
  }
  function render(state){
   const ended=!!state.result
   running=!ended
   setup.disabled=running
   status.textContent=ended?'종료':!path.length?'연결 중':path.length===1?'통화 의사 확인':'상담 중'
   start.textContent=ended?'같은 설정으로 다시 연습':'연습 중단'
   start.classList.toggle('primary',ended)
   thread.innerHTML=renderLines(state.lines)||`<div class="obReady">${phone}<b>${ended?esc(state.result):'연결을 기다리고 있습니다'}</b><small>${esc(task.selectedOptions[0].textContent)}</small></div>`
   thread.scrollTop=thread.scrollHeight
   actions.innerHTML=''
   if(ended){
    result.innerHTML=`<div class="ddSuccess"><b>${esc(state.result)}</b><p>예상 ${state.seconds}초 · 모델 비용 ${money(state.cost)}</p>
     <small>대화 글자 5자당 1초, 초 단위 비례 후 원 단위 올림</small></div>`
    if(state.follow){
     const button=document.createElement('button')
     button.textContent='모의 업무에 '+state.follow+' 작성 →'
     button.onclick=()=>business('모의 업무',{kind:state.follow,question:state.scenario+(state.task?' #'+state.task:'')+' · '+state.result})
     actions.append(button)
    }
    const compareButton=document.createElement('button')
    compareButton.dataset.view=labels[1]
    compareButton.textContent='모델별 비용 비교 →'
    actions.append(compareButton)
    data.history.unshift({...state,created:Math.floor(Date.now()/1000)})
    data.history.length=Math.min(data.history.length,30)
    history()
   }else{
    result.textContent='고객 역할 · 응답을 선택하세요'
    for(const [key,text] of Object.entries(state.options)){
     const btn=document.createElement('button')
     btn.dataset.reply=key;btn.textContent=text
     if(!actions.childElementCount)btn.className='primary'
     if(key==='stop')btn.className='danger'
     btn.onclick=()=>step([...path,key])
     actions.append(btn)
    }
   }
  }
  async function step(next){
   if(busy)return
   busy=true
   error.textContent='';start.disabled=true;setup.disabled=true;actions.inert=true
   const selected=tasks.find(t=>t.id===+task.value)
   try{
    const state=await post({action:'simulate',scenario,path:next,model:+model.value,task:selected?.id,revision:selected?.revision,token})
    if(!body.isConnected)return
    path=next;render(state)
    if(!next.length&&innerWidth<=840)thread.closest('section').scrollIntoView({block:'start'})
   }catch(e){error.textContent=e.message}
   finally{busy=false;start.disabled=false;setup.disabled=running;actions.inert=false}
  }
  setup.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>choose(+b.dataset.case))
  task.onchange=model.onchange=()=>{ready();start.classList.add('primary')}
  start.onclick=()=>{
   if(running){
    running=false;setup.disabled=false;start.classList.add('primary');ready()
    result.textContent='중단한 연습은 기록하지 않았습니다.'
    return
   }
   token=crypto.randomUUID()
   step([])
  }
  choose(Math.max(0,data.scenarios.indexOf(scenario)))
  if(target?.task&&tasks.some(t=>t.id===target.task))task.value=String(target.task)
  history()
 }
 async function mount(body,tab,p,target){
  body.innerHTML='<p role="status">개발용 설정을 불러오고 있습니다.</p>'
  try{
   const data=await post({action:'open'})
   if(!body.isConnected)return
   if(tab===labels[1])models(body,data)
   else calls(body,p,data,target)
  }catch(e){body.textContent=e.message}
 }
 return {labels,mount}
})()
