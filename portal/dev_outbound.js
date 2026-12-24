'use strict'
// Browser rehearsal only. No dialer or messaging integration.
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
 // The server knows three purposes. Names, notes and the practice customer follow the industry.
 const purposes={
  미용실:['서비스 예약 확인','서비스 문의 회신','서비스 만족도 조사','내일 커트 손님'],네일아트:['서비스 예약 확인','디자인 문의 회신','서비스 만족도 조사','내일 젤 네일 손님'],
  음식점:['테이블 예약 확인','단체 문의 회신','식사 만족도 조사','저녁 4인 예약 손님'],병원:['진료 예약 확인','진료 문의 회신','진료 만족도 조사','내일 진료 예약자'],
  학원:['상담 예약 확인','수강 문의 회신','수업 만족도 조사','상담 예약 학부모'],여행사:['상담 예약 확인','상품 문의 회신','여행 만족도 조사','여행 상담 예약자'],
  숙박업:['입실 예약 확인','객실 문의 회신','숙박 만족도 조사','이번 주 투숙 예정자'],주차장:['방문 접수 확인','정기권 문의 회신','이용 만족도 조사','정기권 신청자'],
  'CS 콜센터':['콜백 예약 확인','문의 처리 회신','상담 만족도 조사','콜백 예약 고객']
 }
 function head(index,title,copy){
  return `<section class="ddIntro"><div><span>모의 테스트 · 실제 발신 없음</span><h2>${title}</h2><p>${copy}</p></div>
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
  const [first,second,third,person]=purposes[p.sector]||[...data.scenarios,'방문자 A'],names=[first,second,third]
  let scenario=target?.scenario||data.scenarios[0],path=[],token='',running=false,busy=false,serial=0
  const {tasks,plan}=data
  body.innerHTML=`<div class="dd ob obLab">
   <div class="ddGrid obGrid">
    <section class="ddCard obPhone">
     <div class="between"><h2>${phone} 통화 연습</h2><span id="obState" class="tag">준비</span></div>
     <div id="obThread" role="log" aria-label="발신 대화"></div>
     <div id="obActions" aria-label="고객 응답"></div>
     <form id="obAsk" hidden><input id="obText" aria-label="고객으로 답변" required maxlength="160" placeholder="고객처럼 답해 보세요">
      <button type="button" id="obMic" aria-label="말로 답변">${svg('mic')}</button><button class="primary">전송</button></form>
     <div class="between obBar"><label><input id="obVoice" type="checkbox" checked> 음성으로 듣기</label>
      <button type="button" class="primary" id="obStart">전화 걸기</button></div>
     <div id="obResult" role="status"></div><div id="obError" role="alert"></div>
    </section>
    <aside class="ddCard obConfig"><h3>왜 전화하나요?</h3>
     <fieldset id="obSetup"><div class="obChoices">${data.scenarios.map((name,i)=>`<button data-case="${i}">${scenarios[i][0]}<span><b>${esc(names[i])}</b><small>${scenarios[i][1]}</small></span></button>`).join('')}</div>
      <label>누구에게 전화하나요?<select id="obTask"></select></label>
      <small id="obTarget"></small>
      <button type="button" id="obCreate">모의 일정 만들기 →</button></fieldset>
     <small class="obSafe">실제 전화·문자 발송이나 예약 변경은 없습니다. 연락처는 입력하지 마세요.</small>
    </aside>
   </div>
   <section class="ddCard obLog"><div class="between"><h3>연습 기록</h3><small>최근 30건</small></div><div id="obHistory"></div></section>
  </div>`
  const setup=$('obSetup'),task=$('obTask'),start=$('obStart'),thread=$('obThread'),status=$('obState'),actions=$('obActions'),result=$('obResult'),error=$('obError')
  const voice=$('obVoice'),form=$('obAsk'),input=$('obText'),mic=$('obMic')
  body.saving=()=>busy;body.dirty=()=>running;body.draftLabel='진행 중인 모의 통화'
  function history(){
   $('obHistory').innerHTML=data.history.map(r=>`<details><summary><span>${stamp(r.created)} · ${esc(names[data.scenarios.indexOf(r.scenario)]||r.scenario)}</span><b>${esc(r.result)}</b><small>약 ${r.seconds}초</small></summary>
    <p>${esc(r.summary||r.result)}${r.job?' · 대기 업무 생성 #'+r.job:''}</p>
    ${renderLines(r.lines)||'<small>통화 연결 전 종료</small>'}</details>`).join('')||'<small>연습을 마치면 대화와 요약이 여기에 남습니다.</small>'
  }
  function silence(){serial++;player?.pause()}
  const clips=new Map()
  async function speak(text,button){
   if(stopMic||!thread.isConnected)return
   silence()
   const id=serial
   button.disabled=true;button.textContent='준비 중…'
   try{
    if(!clips.has(text))clips.set(text,(await post({action:'voice',text})).audio)
    if(id!==serial||!button.isConnected)return
    player=new Audio('data:audio/wav;base64,'+clips.get(text))
    await player.play()
   }catch(e){if(id===serial)error.textContent='음성을 재생하지 못했습니다. 듣기를 다시 눌러 주세요.'}
   finally{button.disabled=false;button.textContent='▶ 듣기'}
  }
  if(document.documentElement.dataset.voice==='off'){
   voice.checked=false;voice.disabled=true
   voice.parentElement.append(' · 서버 연결 필요')
  }
  voice.onchange=()=>{if(!voice.checked)silence()}
  function ready(){
   silence();path=[];input.value='';form.hidden=true;actions.replaceChildren()
   status.textContent='준비';start.classList.add('primary');start.textContent='전화 걸기'
   thread.innerHTML=`<div class="obLine"><small>${esc(data.shop||p.shop)} · ${esc(names[data.scenarios.indexOf(scenario)]||scenario)}</small><p>${esc(task.selectedOptions[0].textContent)}<br>‘전화 걸기’를 누른 뒤 손님이 되어 전화를 받아 보세요.</p></div>`
   result.textContent='실제 전화는 걸리지 않습니다.'
   error.textContent=''
  }
  function choose(i){
   scenario=data.scenarios[i]
   setup.querySelectorAll('[data-case]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.case===i))
   const available=tasks.filter(t=>t.kind===['예약','다시 전화'][i])
   const demo=['예시 · '+person,'예시 · 문의 남긴 고객','예시 · 최근 이용 고객'][i]
   task.innerHTML=`<option value="">${demo}</option>`+available.map(t=>`<option value="${esc(t.id)}">${esc(t.label)} · ${esc(t.slot.replace('T',' '))}</option>`).join('')
   $('obTarget').textContent=i===2?'가상 고객과 연습합니다.':i===0?'확정된 매장 예약과 승인된 모의 일정을 선택할 수 있습니다.':'승인된 다시 전화 업무를 선택할 수 있습니다.'
   $('obCreate').hidden=i===2
   $('obCreate').onclick=()=>business('모의 업무',{kind:i===0?'예약':'다시 전화'})
   ready()
  }
  function render(state,prior){
   const ended=!!state.result
   running=!ended
   status.textContent=ended?'연습 완료':state.lines.length?'대화 중':'연결 대기'
   start.textContent=ended?'다시 연습':'연습 중단'
   start.classList.toggle('primary',ended)
   thread.innerHTML=renderLines(state.lines)||`<div class="obReady">${phone}<b>${ended?esc(state.result):'고객의 응답을 선택하세요'}</b><small>${esc(task.selectedOptions[0].textContent)}</small></div>`
   const replay=[]
   thread.querySelectorAll('.obLine').forEach((node,i)=>{
    const [role,text]=state.lines[i]
    if(role!=='상담사')return
    const b=document.createElement('button')
    b.className='obPlay';b.textContent='▶ 듣기';b.onclick=()=>speak(text,b)
    node.querySelector('small').append(b)
    if(i>=prior)replay.push([text,b])
   })
   thread.scrollTop=thread.scrollHeight
   if(voice.checked&&replay.length)speak(replay.map(x=>x[0]).join(' '),replay[0][1])
   actions.replaceChildren();actions.scrollTop=0
   form.hidden=ended||!state.lines.length||Object.keys(state.options).length<=1
   if(ended){
    result.innerHTML=`<div class="ddSuccess"><b>${esc(state.result)}</b> · 약 ${state.seconds}초<p>${esc(state.summary)}</p>
     ${state.job?'<button data-view="모의 업무">대기 업무 #'+state.job+' 확인 →</button>':''}</div>`
    data.history.unshift({...state,created:Math.floor(Date.now()/1000)})
    data.history.length=Math.min(30,data.history.length);history()
   }else{
    result.textContent=form.hidden?'고객 응답을 선택하세요.':'마이크로 말한 내용은 확인 후 전송하세요.'
    for(const [key,text] of Object.entries(state.options)){
     const btn=document.createElement('button')
     btn.dataset.reply=key;btn.textContent=text
     if(key==='pick'||state.path?.at(-1)?.key==='suggest:'+key)btn.className='primary'
     if(key==='stop')btn.className='danger'
     btn.onclick=()=>step([...path,key])
     actions.append(btn)
    }
   }
  }
  function lock(value){
   busy=value;start.disabled=value;setup.disabled=value||running;actions.inert=value
   input.disabled=value;form.querySelector('.primary').disabled=value
   mic.disabled=value&&!mic.classList.contains('recording')
  }
  async function step(next,text){
   if(busy)return
   silence();lock(true);error.textContent=''
   const prior=next.length||text?thread.querySelectorAll('.obLine').length:0
   const selected=tasks.find(t=>String(t.id)===task.value)
   const old=status.textContent
   status.textContent='응답 준비 중'
   try{
    const state=await post({action:'simulate',scenario,path:next,text,model:plan.model,task:selected?.id,revision:selected?.revision,token})
    if(!body.isConnected)return
    path=state.path||next;input.value='';render(state,prior)
    if(!next.length&&innerWidth<=840)thread.closest('section').scrollIntoView({block:'start'})
   }catch(e){error.textContent=e.message;status.textContent=old}
   finally{lock(false)}
  }
  form.onsubmit=e=>{e.preventDefault();if(input.value.trim())step(path,input.value.trim())}
  mic.onclick=()=>{
   if(stopMic){stopMic(false);return}
   if(busy)return
   silence();error.textContent=''
   mic.classList.add('recording');mic.textContent='중지';mic.setAttribute('aria-label','녹음 중지');lock(true)
   result.textContent='듣고 있어요. 말한 뒤 중지를 눌러 주세요.'
   function reset(){
    mic.classList.remove('recording');mic.innerHTML=svg('mic');mic.setAttribute('aria-label','말로 답변');lock(false)
    result.textContent='인식한 내용을 확인한 뒤 전송하세요.'
   }
   function fail(e){reset();error.textContent=e.message}
   capture(async pcm=>{
    mic.disabled=true;result.textContent='음성을 인식하고 있어요.'
    const r=await post({action:'listen',pcm})
    if(!body.isConnected)return
    reset();input.value=r.text.slice(0,160);input.focus()
    if(r.text.length>160)result.textContent='160자까지만 입력했어요. 내용을 확인한 뒤 전송하세요.'
    if(r.reason)result.textContent=r.reason+' 확인 후 전송하세요.'
   },fail,mic).catch(fail)
  }
  setup.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>choose(+b.dataset.case))
  task.onchange=ready
  start.onclick=()=>{
   if(running){
    running=false;setup.disabled=false;ready()
    result.textContent='중단한 연습은 기록하지 않았습니다.'
    return
   }
   token=crypto.randomUUID()
   step([])
  }
  choose(Math.max(0,data.scenarios.indexOf(scenario)))
  if(target?.task&&tasks.some(t=>t.id===target.task)){task.value=String(target.task);ready()}
  history()
 }
 async function mount(body,tab,p,target){
  body.innerHTML='<p role="status">발신 연습 설정을 불러오고 있습니다.</p>'
  try{
   const data=await post({action:'open'})
   if(!body.isConnected)return
   if(tab===labels[1])models(body,data)
   else calls(body,p,data,target)
  }catch(e){body.textContent=e.message}
 }
 return {labels,mount}
})()
