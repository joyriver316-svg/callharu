const triggers=[['request','고객이 직원 연결 요청'],['unknown','답변 근거 부족'],['approval','승인·처리 권한 필요'],['complaint','불만·항의 접수']]
const mark=x=>x?'checked':''
export async function manage(body,inboxFirst=false,onStarted){
 const section=document.createElement('section')
 section.className='sv stack'
 body.replaceChildren(section)
 let state=await api('service')
 if(!section.isConnected)return
 function render(){
  const d=state,c=d.config
  const label=!d.valid?'리허설 필요':d.running?(d.opened?'상담 중':'운영시간 외'):d.access?'일시정지':'시작 전'
  section.innerHTML=`<div class="card svTop"><div><h2>AI 상담 서비스 <span class="tag">${label}</span></h2>
   <small>${d.valid?'음성 검증 통과 · '+stamp(d.checked):'현재 정책과 목소리로 음성 리허설을 통과하면 시작할 수 있습니다.'}</small></div>
   <div class="svButtons">${d.access?`<a class="btn" href="/app#call/${d.access}" target="_blank" rel="noopener">고객 상담 열기 ↗</a>`:''}
   ${!d.valid?'<button data-view="개통 전 리허설">리허설로 이동</button>':`<button class="primary" id="toggleService" ${d.configured?'':'disabled'}>${d.running?'일시정지':d.access?'서비스 재개':'서비스 시작'}</button>`}</div></div>
   <form id="serviceForm" class="card stack"><fieldset ${d.valid?'':'disabled'}>
   <div class="svGrid"><div class="stack tight"><div class="between"><h3>상담 운영시간</h3><small>한국 시간</small></div>
   <div class="svDays">${Array.from('월화수목금토일',(t,i)=>`<label><input type="checkbox" name="days" value="${i}" ${mark(c.days.includes(i))}><span>${t}</span></label>`).join('')}</div>
   <div class="svHours"><div class="svRange"><input aria-label="시작 시간" name="start" type="time" required value="${c.start}">–<input aria-label="종료 시간" name="end" type="time" required value="${c.end}"></div><label><input type="checkbox" name="allDay" ${mark(c.allDay)}>24시간</label></div>
   <small class="svTimeInfo"></small>
   <h3>담당자 연결 조건</h3><div class="svTriggers">${triggers.map(([v,t])=>`<label><input type="checkbox" name="triggers" value="${v}" ${mark(c.triggers.includes(v))}>${t}</label>`).join('')}</div></div>
   <div class="stack tight"><h3>운영시간 외 대응</h3>
   <select name="away" aria-label="부재중 대응"><option value="message">안내만 제공</option><option value="queue" ${c.away==='queue'?'selected':''}>안내 후 담당자에게 접수</option></select>
   <label>부재중 안내 문구<textarea rows="3" maxlength="160" name="message" required>${esc(c.message)}</textarea></label>
   <small>고객용 웹 상담에 적용됩니다. 담당자 요청은 아래 목록에서 답변하세요. 전화 착신은 연결되지 않습니다.</small>
   <small>정책이나 목소리를 바꾸면 다시 검증해야 합니다. 일시정지 중에는 부재중 접수도 멈춥니다.</small></div></div>
   <div class="between svFoot"><small role="status">${d.configured?'저장 시 운영 설정에 바로 반영됩니다.':'운영 설정을 저장한 뒤 시작하세요.'}</small><button class="primary">설정 저장</button></div></fieldset></form>
   <section class="card" id="svInbox"><div class="between"><h3>담당자 요청 · ${d.pending.length}건</h3><button id="serviceReload">새로고침</button></div>
   <small>최근 30일 미답변 요청 중 오래된 순으로 최대 50건을 표시합니다.</small>
   ${d.pending.map(r=>`<details><summary>${esc(r.reason)} · ${stamp(r.created)}</summary><p>${esc(r.question)}</p><form class="svReply" data-id="${r.id}"><input aria-label="담당자 답변" required maxlength="300" placeholder="이 고객에게 보낼 답변"><button>답변 보내기</button></form></details>`).join('')||'<p>대기 중인 요청이 없습니다.</p>'}</section>`
  if(inboxFirst)section.prepend($('svInbox'))
  const f=$('serviceForm'),toggle=$('toggleService')
  const times=()=>{
   const full=f.elements.allDay.checked
   f.querySelector('.svRange').hidden=full
   f.querySelector('.svTimeInfo').textContent=full?'선택한 요일에 하루 종일 운영합니다.':'종료가 시작보다 이르면 다음 날까지 운영합니다.'
   for(const k of ['start','end'])f.elements[k].disabled=full
  }
  times()
  f.oninput=()=>{f.querySelector('[role=status]').dataset.dirty='yes';times();if(toggle&&!d.running)toggle.disabled=true;f.querySelector('[role=status]').textContent='변경사항을 저장하세요.'}
  async function change(action,button,extra={}){
   if(action!=='save'&&action!=='pause'&&f.querySelector('[role=status]').dataset.dirty&&!confirm('저장하지 않은 운영 설정을 버리고 계속할까요?'))return
   button.disabled=true
   try{
    state=action==='refresh'?await api('service'):await api('service',{action,revision:d.revision,...extra})
    if(!section.isConnected)return
    if(action==='start'&&state.running&&onStarted){onStarted(state);return}
    render();$('trialSteps')?.dispatchEvent(new Event('update'))
    if(action==='save')section.querySelector('[role=status]').textContent='운영 설정을 저장했습니다.'
   }catch(e){toast(e.message)}finally{button.disabled=false}
  }
  f.onsubmit=e=>{
   e.preventDefault()
   const data=new FormData(f)
   change('save',f.querySelector('button'),{days:data.getAll('days').map(Number),start:f.elements.start.value,end:f.elements.end.value,
    allDay:data.has('allDay'),triggers:data.getAll('triggers'),away:data.get('away'),message:data.get('message')})
  }
  if(toggle)toggle.onclick=()=>change(d.running?'pause':'start',toggle)
  $('serviceReload').onclick=e=>change('refresh',e.currentTarget)
  section.querySelectorAll('.svReply').forEach(form=>form.onsubmit=e=>{
   e.preventDefault()
   change('reply',form.querySelector('button'),{id:Number(form.dataset.id),reply:form.querySelector('input').value})
  })
 }
 render()
 async function updateInbox(){
  if(!section.isConnected)return
  try{
   const old=state
   const latest=await api('service')
   if(!section.isConnected||old!==state)return setTimeout(updateInbox,15000)
   const editing=section.querySelector('details[open]')||section.querySelector('#serviceForm:focus-within')
   const pendingChanged=JSON.stringify(state.pending)!==JSON.stringify(latest.pending)
   const dirty=section.querySelector('[role=status]').dataset.dirty
   if(!dirty&&!editing&&(pendingChanged||state.revision!==latest.revision||state.opened!==latest.opened||state.valid!==latest.valid)){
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
