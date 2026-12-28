import {quickReplies} from './store_industry.js'
const triggers=[['request','고객이 직원 연결 요청'],['unknown','답변 근거 부족'],['approval','승인·처리 권한 필요'],['complaint','불만·항의 접수']]
// Industry wording for the launch steps. Conditions and hours are the same for every shop.
const calls={
 미용실:['서비스 부작용이나 재작업 요청','지금은 상담 시간이 아닙니다. 원하시는 서비스와 날짜를 남겨 주시면 영업시간에 연락드리겠습니다.'],
 네일아트:['서비스 후 통증이나 보수 요청','지금은 상담 시간이 아닙니다. 원하시는 디자인과 날짜를 남겨 주시면 영업시간에 연락드리겠습니다.'],
 음식점:['단체 예약이나 음식 불편 접수','지금은 영업시간이 아닙니다. 방문 날짜와 인원을 남겨 주시면 영업시간에 연락드리겠습니다.'],
 병원:['증상 상담이나 검사 결과 문의','지금은 진료 시간이 아닙니다. 응급 상황이면 119에 연락하시거나 가까운 응급실을 이용해 주세요.'],
 학원:['환불이나 학생 안전 관련 문의','지금은 상담 시간이 아닙니다. 학생의 학년과 궁금하신 점을 남겨 주시면 연락드리겠습니다.'],
 여행사:['출발 임박 변경이나 현지 문제','지금은 상담 시간이 아닙니다. 여행 중이시면 출발 안내문에 적힌 현장 담당자에게 연락해 주세요.'],
 숙박업:['객실 고장이나 야간 소음 신고','지금은 상담 시간이 아닙니다. 투숙 중이시면 객실 안내문에 적힌 번호로 연락해 주세요.'],
 주차장:['차단기 고장이나 차량 사고','지금은 상담 시간이 아닙니다. 출차가 안 되면 정산기 옆 호출 버튼을 눌러 주세요.'],
 'CS 콜센터':['환불 지연이나 반복 민원','지금은 상담 시간이 아닙니다. 주문하신 상품과 문의 내용을 남겨 주시면 순서대로 연락드리겠습니다.']
}
const help={request:'“사람이랑 통화할게요”라고 할 때',unknown:'등록한 자료에 답이 없을 때',approval:'할인·환불처럼 사장님 결정이 필요할 때',complaint:'화가 났거나 불편을 말할 때'}
const steps=[['상담 시간','AI가 전화를 받는 요일과 시간을 정합니다.'],['직원 연결','이런 전화는 AI가 답하지 않고 고객 요청으로 넘깁니다.'],
 ['시간 외 안내','상담 시간이 아닐 때 손님이 듣는 말입니다.'],['시작하기','설정을 확인하고 상담을 시작합니다.']]
const weekdays='월화수목금토일'
async function launch(body,onStarted){
 const sector=me.profile.sector,[risky,closed]=calls[sector]||calls['CS 콜센터']
 let state=await api('service'),step=0,busy=false,dirty=false,c
 if(!body.isConnected)return
 const take=()=>{
  c=structuredClone(state.config)
  // Offer the industry's wording until the owner has saved their own.
  if(!state.configured)c.message=closed
  dirty=false
 }
 take()
 step=state.configured?3:0
 body.draftLabel='상담 시작'
 body.dirty=()=>dirty
 body.saving=()=>busy
 body.innerHTML='<div id="phoneDesk"><div class="suGrid"><nav class="suRail" aria-label="상담 시작 단계"></nav><form class="suCard" novalidate></form></div></div>'
 const nav=body.querySelector('nav'),form=body.querySelector('form')
 const label=()=>!state.valid?'리허설 필요':state.running?(state.opened?'상담 중':'상담 시간 외'):state.access?'일시정지':'시작 전'
 const hours=()=>(c.days.length===7?'매일':[...c.days].sort().map(d=>weekdays[d]).join('·'))+' '+(c.allDay?'24시간':c.start+'~'+c.end+(c.end<=c.start?' (다음 날)':''))
 const pick=(on,attr,text,small='')=>`<button type="button" ${attr} aria-pressed="${on}">${text}${small?'<small>'+esc(small)+'</small>':''}</button>`
 const views=[
  ()=>`<div class="suField"><span class="suLabel">요일</span><div class="suChips suDays">${[...weekdays].map((t,i)=>pick(c.days.includes(i),`data-day="${i}"`,t)).join('')}</div></div>
   <div class="suField"><span class="suLabel">시간</span><div class="suChips">${pick(!c.allDay,'data-all="0"','시간 정하기')}${pick(c.allDay,'data-all="1"','24시간')}</div>
   ${c.allDay?'':`<div class="suPair"><label>시작<select name="start" required>${timeOptions(c.start)}</select></label><label>종료<select name="end" required>${timeOptions(c.end)}</select></label></div><small>종료가 시작보다 이르면 다음 날까지 받습니다.</small>`}</div>`,
  ()=>`<div class="phPicks">${triggers.map(([v,t])=>pick(c.triggers.includes(v),`data-trigger="${v}"`,`<b>${t}</b>`,help[v]+(v==='complaint'?' · 예) '+risky:''))).join('')}</div>`,
  ()=>`<div class="suField"><span class="suLabel">상담 시간이 아닐 때 전화가 오면</span><div class="phPicks two">${pick(c.away==='message','data-away="message"','<b>안내만 하기</b>','문의를 받지 않습니다')}${pick(c.away==='queue','data-away="queue"','<b>안내하고 문의 받기</b>','고객 요청에 쌓입니다')}</div></div>
   <label class="suLabel">안내 문구<textarea name="message" rows="3" maxlength="160" required>${esc(c.message)}</textarea><small>${c.message===closed?esc(sector)+' 추천 문구입니다. 가게에 맞게 고쳐 주세요.':''}</small></label>
   ${c.message===closed?'':'<div class="suChips"><button type="button" data-suggest>추천 문구 넣기</button></div>'}`,
  ()=>`<div class="phStatus ${state.running?'on':''}"><b>${label()}</b><span>${!state.valid?'준비 점검의 리허설을 통과해야 시작할 수 있습니다.':state.running?'웹 상담 주소로 손님의 질문을 받고 있습니다.':'리허설을 통과했습니다. 시작을 누르면 상담을 받습니다.'}</span></div>
   <dl class="phSummary"><dt>상담 시간</dt><dd>${esc(hours())}</dd><dt>직원 연결</dt><dd>${esc(triggers.filter(([v])=>c.triggers.includes(v)).map(([,t])=>t).join(' · ')||'연결하지 않음')}</dd><dt>시간 외</dt><dd>${c.away==='queue'?'안내하고 문의 받기':'안내만 하기'}<br>“${esc(c.message)}”</dd></dl>
   ${state.access?`<a class="btn" href="/app#call/${state.access}" target="_blank" rel="noopener">손님이 보는 상담 화면 열기 ↗</a>`:''}
   <p class="phNote">지금은 웹 상담에만 적용됩니다. 매장 전화번호 연결은 포함되지 않습니다.</p>
   <div class="suLinks"><span>직원 답변을 기다리는 요청 ${state.pending.length}건</span><button type="button" data-view="고객 문의함">고객 요청 보기</button></div>`
 ]
 const main=()=>step<3?'다음':!state.valid?'준비 점검으로 이동':dirty||!state.configured?(state.running?'변경 내용 저장':'저장하고 상담 시작'):state.running?'일시정지':state.access?'다시 시작':'상담 시작'
 function render(focus){
  nav.innerHTML=steps.map(([name],i)=>`<button type="button" data-step="${i}" class="${i<step||state.configured?'done':''}" ${i===step?'aria-current="step"':''}><b>${i<step||state.configured?'✓':''}</b>${name}</button>`).join('')
  form.innerHTML=`<div class="suTitle"><h2 tabindex="-1">${steps[step][0]}</h2><p>${steps[step][1]}</p></div><div class="suBody">${views[step]()}</div>
   <div class="suFoot">${step?'<button type="button" data-prev>이전</button>':''}<button class="primary">${main()}</button></div>`
  if(focus)form.querySelector('h2').focus({preventScroll:true})
 }
 function valid(){
  if(!c.days.length){step=0;render();toast('상담할 요일을 하나 이상 선택해 주세요.');return false}
  if(!c.allDay&&(!c.start||!c.end)){step=0;render();toast('시작과 종료 시간을 입력해 주세요.');return false}
  if(!c.allDay&&c.start===c.end){step=0;render();toast('시작과 종료 시간을 다르게 정해 주세요.');return false}
  if(!c.message.trim()){step=2;render();toast('시간 외 안내 문구를 입력해 주세요.');return false}
  return true
 }
 async function change(){
  if(!valid())return
  busy=true;form.inert=true
  try{
   const wasRunning=state.running
   const save=dirty||!state.configured
   if(save){
    state=await api('service',{action:'save',revision:state.revision,days:c.days,start:c.start,end:c.end,allDay:c.allDay,triggers:c.triggers,away:c.away,message:c.message.trim()})
    take()
   }
   if(!save||!wasRunning)state=await api('service',{action:wasRunning?'pause':'start',revision:state.revision})
   if(!body.isConnected)return
   busy=false
   onStarted?.(state)
   toast(!wasRunning&&state.running?'AI 상담을 시작했습니다.':state.running?'저장했습니다.':'상담을 일시정지했습니다.')
   render()
  }catch(e){toast(e.message)}
  finally{busy=false;form.inert=false}
 }
 nav.onclick=e=>{const b=e.target.closest('[data-step]');if(b&&!busy){step=+b.dataset.step;render(true)}}
 form.oninput=e=>{if(e.target.name){c[e.target.name]=e.target.value;dirty=true}}
 form.onclick=e=>{
  const b=e.target.closest('button'),d=b?.dataset
  if(!d||busy)return
  if('prev' in d){step--;return render(true)}
  const flip=(list,v)=>list.includes(v)?list.filter(x=>x!==v):[...list,v]
  if(d.day)c.days=flip(c.days,+d.day).sort()
  else if(d.all)c.allDay=d.all==='1'
  else if(d.trigger)c.triggers=flip(c.triggers,d.trigger)
  else if(d.away)c.away=d.away
  else if('suggest' in d)c.message=closed
  else return
  const at=[...form.querySelectorAll('button')].indexOf(b)
  dirty=true;render();form.querySelectorAll('button')[at]?.focus()
 }
 form.onsubmit=e=>{
  e.preventDefault()
  if(busy)return
  if(step<3){step++;return render(true)}
  if(!state.valid)return business('개통 전 리허설')
  change()
 }
 render()
}
export async function manage(body,inboxFirst=false,onStarted){
 if(!inboxFirst)return launch(body,onStarted)
 const section=document.createElement('section')
 section.className='sv stack'
 body.replaceChildren(section)
 let state=await api('service')
 if(!section.isConnected)return
 function render(){
  const d=state
  const label=!d.valid?'리허설 필요':d.running?(d.opened?'상담 중':'운영시간 외'):d.access?'일시정지':'시작 전'
  section.innerHTML=`<section class="card" id="svInbox"><div class="between"><h3>답변할 요청 ${d.pending.length}건</h3><button id="serviceReload">새로고침</button></div>
   <small>AI가 답하지 못했거나 고객이 직원을 찾은 문의입니다. 최근 30일, 오래된 순으로 50건까지 보입니다.</small>
   <div class="svQueue">${d.pending.map(r=>`<article><div class="between"><span class="tag">${esc(r.reason)}</span><small>${stamp(r.created)}</small></div>
    <h4>${esc(r.question)}</h4><form class="svReply" data-id="${r.id}"><div class="bk-chips">${quickReplies(me.profile.sector).map(t=>`<button type="button" data-fill>${esc(t)}</button>`).join('')}</div>
    <div class="svSend"><input aria-label="담당자 답변" required maxlength="300" placeholder="이 고객에게 보낼 답변"><button class="primary">답변 보내기</button></div></form></article>`).join('')||'<p class="bk-clear">답변을 기다리는 고객이 없습니다.</p>'}</div></section>`
  section.classList.add('svDesk')
  section.insertAdjacentHTML('beforeend',`<div class="card between"><div><b>상담 서비스 · ${label}</b><br><small>상담 시간과 직원 연결 조건은 전화 메뉴에서 바꿉니다.</small></div><button data-view="개통 관리">상담 시작 설정</button></div>`)
  async function change(action,button,extra={}){
   button.disabled=true
   try{
    state=action==='refresh'?await api('service'):await api('service',{action,revision:d.revision,...extra})
    if(!section.isConnected)return
    render();$('trialSteps')?.dispatchEvent(new Event('update'))
   }catch(e){toast(e.message)}finally{button.disabled=false}
  }
  $('serviceReload').onclick=e=>change('refresh',e.currentTarget)
  for(const b of section.querySelectorAll('[data-fill]'))b.onclick=()=>{
   const field=b.closest('form').querySelector('input')
   field.value=b.textContent
   field.focus()
  }
  section.querySelectorAll('.svReply').forEach(form=>form.onsubmit=e=>{
   e.preventDefault()
   change('reply',form.querySelector('.primary'),{id:Number(form.dataset.id),reply:form.querySelector('input').value})
  })
 }
 render()
 async function updateInbox(){
  if(!section.isConnected)return
  try{
   const old=state
   const latest=await api('service')
   if(!section.isConnected||old!==state)return setTimeout(updateInbox,15000)
   const editing=[...section.querySelectorAll('.svReply input')].some(i=>i.value||i===document.activeElement)
   const pendingChanged=JSON.stringify(state.pending)!==JSON.stringify(latest.pending)
   if(!editing&&(pendingChanged||state.revision!==latest.revision||state.opened!==latest.opened||state.valid!==latest.valid)){
    state=latest
    render()
   }else if(pendingChanged)section.querySelector('#serviceReload').textContent='새 요청 확인'
  }catch(e){if(e.status===401){section.textContent=e.message;return}}
  setTimeout(updateInbox,15000)
 }
 setTimeout(updateInbox,15000)
}


// Only the reviewed text may continue to the consultation endpoint.
export function confirmVoice(form,result,accept,repeat,cancel){
 cleanup()
 const panel=document.createElement('form')
 panel.className='voiceReview'
 panel.innerHTML=`<div><strong>다시 확인할게요</strong><small>${esc(result.reason)}</small></div>
 <label>질문을 확인하거나 고쳐 주세요
 <textarea maxlength="160" rows="2" required></textarea></label>
 <small class="termNotice">고친 표현은 이 매장의 음성 인식 개선에 사용됩니다.</small>
 <div><button type="button" data-cancel>취소</button><button type="button" data-retry>다시 말하기</button>
 <button class="primary" type="submit">확인 후 전송</button></div>`
 const text=panel.querySelector('textarea')
 text.value=result.text
 const submit=panel.querySelector('[type=submit]')
 text.oninput=()=>{submit.disabled=!text.value.trim()}
 text.oninput()
 form.hidden=true
 form.before(panel)
 const finish=cb=>{
  if(!panel.isConnected)return
  cleanup();panel.remove();form.hidden=false;cb()
 }
 panel.onsubmit=e=>{e.preventDefault();if(text.value.trim())finish(()=>accept(text.value.trim()))}
 panel.querySelector('[data-retry]').onclick=()=>finish(repeat)
 panel.querySelector('[data-cancel]').onclick=()=>finish(cancel)
 panel.onkeydown=e=>{if(e.key==='Escape')finish(cancel)}
 text.focus({preventScroll:true})
 panel.scrollIntoView({block:'nearest'})
 if(result.audio){
  player=new Audio('data:audio/wav;base64,'+result.audio)
  player.play().catch(()=>{})
 }
}

export async function customer(access){
 const info=await api('service/chat',{access,info:true})
 document.title=info.shop+' · AI 상담'
 root.innerHTML=`<section class="sv svCall card stack"><div class="between"><h2>${esc(info.shop)}</h2><span class="tag">AI 상담</span></div>
 <small>개인정보를 입력하지 마세요. 담당자에게 접수된 문의와 답변은 최대 30일간 보관하며, 이 창에서만 답변을 받을 수 있습니다.</small>
 <div id="svLog" aria-live="polite"><p>${info.active?(info.opened?'무엇을 도와드릴까요?':'지금은 운영시간 외입니다.'):'현재 상담이 일시정지되었습니다.'}</p></div>
 <form class="svReply"><input required maxlength="160" aria-label="상담 질문" placeholder="질문을 입력하세요"><button type="button" id="svMic">말하기</button><button class="primary">전송</button></form>
 <small role="status" id="svStatus">음성은 최대 12초까지 인식합니다.</small></section>`
 const log=$('svLog'),f=root.querySelector('form'),note=$('svStatus'),mic=$('svMic')
 const busy=value=>Array.from(f.elements).forEach(el=>el.disabled=value)
 function fail(e){busy(false);note.textContent=e.message;mic.textContent='말하기'}
 let conversation=''
 async function send(data){
  busy(true);cleanup();note.textContent='답변 준비 중…'
  try{
   const r=await api('service/chat',{access,conversation,...data})
   if(r.confirm){
    note.textContent='확인 전에는 답변이나 담당자 접수가 진행되지 않습니다.'
    confirmVoice(f,r,question=>send({question,voice:true,reviewId:r.reviewId}),()=>mic.click(),()=>{
     note.textContent='질문을 취소했습니다.';mic.focus()
    })
    return
   }
   log.querySelector('.svSolved')?.remove()
   conversation=r.receipt?'':r.conversation
   const turn=document.createElement('div')
   turn.innerHTML=`<p class="svQ">${esc(r.question)}</p><p>${esc(r.answer)}</p>${r.audio?'<audio controls src="data:audio/wav;base64,'+r.audio+'"></audio>':''}`
   log.append(turn);log.scrollTop=log.scrollHeight
   if(r.audio){player=turn.querySelector('audio');player.play().catch(()=>{})}
   root.querySelector('.si-public')?.remove()
   if(r.booking){
    const {intake}=await import('/portal/store_intake.js')
    const box=document.createElement('section')
    box.className='si-public'
    const prompt=document.createElement('strong')
    prompt.textContent=r.answer
    const host=document.createElement('div')
    const cancel=document.createElement('button')
    cancel.type='button';cancel.textContent='상담으로 돌아가기'
    box.append(prompt,host,cancel)
    f.before(box)
    log.hidden=f.hidden=true
    cancel.onclick=()=>{box.remove();log.hidden=f.hidden=false;f.querySelector('input').focus()}
    intake(host,r,fields=>api('service/booking',{access,conversation:r.conversation,...fields}),()=>{
     prompt.textContent=''
     turn.append(document.createTextNode(host.textContent))
    })
   }
   if(r.receipt)waitReply(turn,r.receipt)
   if(r.canResolve){
    const solved=document.createElement('button')
    solved.className='svSolved'
    solved.textContent='해결됐어요 ✓'
    turn.append(solved)
    solved.onclick=async()=>{
     if(f.elements[0].disabled)return
     busy(true);solved.disabled=true
     try{
      await api('service/resolved',{conversation:r.conversation})
      conversation=''
      solved.replaceWith('해결 확인 · 다음 질문은 새 상담으로 시작됩니다.')
     }catch(e){note.textContent=e.message;solved.disabled=false}finally{busy(false)}
    }
   }
   log.scrollTop=log.scrollHeight
   f.reset();note.textContent=r.booking?'':'다음 질문을 입력하거나 말해 주세요.'
  }catch(e){fail(e)}finally{busy(false)}
 }
 async function waitReply(turn,receipt){
  const check=document.createElement('button')
  turn.append(check)
  check.textContent='담당자 답변 확인'
  let timer
  async function read(){
   clearTimeout(timer)
   if(!turn.isConnected)return
   check.disabled=true
   try{
    const d=await api('service/receipt',{receipt})
    if(d.reply){check.replaceWith('담당자 · '+d.reply);log.scrollTop=log.scrollHeight;return}
    check.textContent='답변 대기 중 · 다시 확인'
    timer=setTimeout(read,12000)
   }catch(e){check.textContent=e.message}finally{check.disabled=false}
  }
  check.onclick=read
  timer=setTimeout(read,6000)
 }
 f.onsubmit=e=>{e.preventDefault();send({question:f.querySelector('input').value})}
 mic.onclick=()=>{
  if(stopMic){stopMic(false);return}
  cleanup();busy(true);note.textContent='마이크 준비 중…'
  capture(async pcm=>{mic.textContent='말하기';await send({pcm,voice:true})},fail,mic).then(()=>{
   mic.disabled=false;mic.textContent='중지';note.textContent='말씀을 마치면 중지를 누르세요.'
  }).catch(fail)
 }
}
