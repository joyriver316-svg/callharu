'use strict'
const css=document.createElement('link')
css.rel='stylesheet';css.href='/portal/booking_demo.css';document.head.append(css)
const weekdays='월화수목금토일'
const code=n=>'#'+String(n).padStart(3,'0')
const plus=(day,n)=>new Date(Date.parse(day+'T00:00:00Z')+n*86400000).toISOString().slice(0,10)
const dow=day=>(new Date(day+'T00:00:00Z').getUTCDay()+6)%7
const short=d=>d.slice(5).replace('-','/')
const staffCard=(s,k,i)=>{
 const a=s.shifts[k],off=[...weekdays].filter((_,j)=>!a.days.includes(j)).join('·')
 return `<details class="person c${i}"><summary><div><b>${s.names[k]}</b> <strong>${a.duration}분</strong></div><span>${a.start}–${a.end} · ${off} 휴무</span></summary>
 <small>준비 ${a.buffer}분 · ${a.horizon}일간 예약</small>
 ${a.blocks.map(b=>`<small>${b.kind} ${b.date?short(b.date):''} ${b.start}–${b.end}</small>`).join('')}</details>`
}
function profiles(s){return Object.keys(s.names).map((k,i)=>staffCard(s,k,i)).join('')}
const calLink='<a class="btn" target="_blank" rel="noopener" href="/calendar">관리자 캘린더 ↗</a>'
async function demoBooking(){
 config=await api('options')
 sectors=Object.keys(config.examples)
 const info=await api('demo-state')
 document.title='상담 예약 체험 · Answerly'
 $('actions').innerHTML=calLink
 root.innerHTML=`<section class="demoPage intro"><small>로컬 체험 · 가상 신청</small>
 <h1>상담 예약 체험</h1>
 <p>신청하면 담당자가 배정됩니다. 시간을 바꾸면 상담 가능한 담당자로 다시 배정될 수 있습니다.</p>
 <div data-inbox hidden role="status"></div><div class="people">${profiles(info)}</div>
 <small>이름을 눌러 휴게시간과 개인 일정을 확인하세요.</small>
 <button class="primary" id="demoApply">사전 신청 시작</button><button id="demoReturn" hidden>내 예약 다시 열기</button>
 <small>관리자 캘린더를 함께 열어 배정 과정을 확인하세요. 실제 연락이나 알림 발송은 없습니다.</small>
 </section>`
 const restore=()=>{
  const key=localStorage.getItem('demoAppointment')
  $('demoReturn').hidden=!key
  $('demoReturn').onclick=()=>location.hash==='#appointment='+key?myAppointment():location.hash='appointment='+key
 }
 restore()
 listenDemo()
 $('demoApply').onclick=()=>{
  applyForm()
  const fields=$('apply').elements
  fields.shop.value='체험 매장 '+crypto.randomUUID().slice(0,8)
  fields.contact.value='테스트 신청자'
  fields.phone.value='01000000000'
  for(const key of ['shop','contact','phone'])fields[key].readOnly=true
  $('apply').querySelector('[name=needs]').checked=true
  $('content').querySelector('p').textContent='가상 정보로 신청합니다. 업종과 필요 기능을 선택하세요.'
 }
 window.addEventListener('hashchange',restore)
}

function demoReceipt(token,result){
 localStorage.setItem('demoAppointment',token)
 $('demoReturn').hidden=false
 $('demoReturn').onclick=()=>location.hash==='#appointment='+token?myAppointment():location.hash='appointment='+token
 show('사전 신청 완료',`<div class="guide">${code(result.number)} · ${esc(result.advisor)} 담당자에게 자동 배정됐습니다.</div>${calLink}`)
 offerAppointment(token)
 $('myAppointment').onclick=$('demoReturn').onclick
}

function listenDemo(){
 let last='',revision=''
 const chosen=()=>location.hash.match(/^#appointment=([a-zA-Z0-9_-]{43})$/)?.[1]||localStorage.getItem('demoAppointment')
 async function check(){
  const token=chosen()
  try{
   if(token){
    const a=await api('demo-inbox',{token})
    if(token!==chosen())return
    const target=$('mySchedule')
    if(target&&modal.open&&!target.inert&&Number(target.dataset.version)<a.version){
     await myAppointment()
    }
    if(token!==chosen())return
    const sig=token+':'+(a.notices[0]?.id||0)
    const notices=a.notices.map(n=>`<article class="msg"><b>${n.test?'테스트 · ':''}${esc(n.title)}</b> <small>${new Date((n.at+32400)*1000).toISOString().slice(5,19).replace('T',' ')}</small><div>${esc(n.message)}</div></article>`)
    const content=notices.length?notices[0]+(notices.length>1?'<details><summary>이전 알림 '+(notices.length-1)+'건</summary>'+notices.slice(1).join('')+'</details>':''):''
    for(const el of document.querySelectorAll('[data-inbox]')){
     if(el.dataset.inbox!==sig){
      el.dataset.inbox=sig;el.innerHTML=content;el.hidden=!content
     }
    }
    if(last&&sig!==last&&a.notices.length&&revision===token){
     const el=modal.open?$('mySchedule')?.querySelector('[data-inbox]'):root.querySelector('[data-inbox]')
     if(el)el.scrollIntoView({block:'nearest'})
     if(!modal.open)toast('상담 '+a.notices[0].title+' 알림이 도착했습니다.')
    }
    last=sig;revision=token
   }
  }catch(e){if(e.status===404&&localStorage.getItem('demoAppointment')===token)localStorage.removeItem('demoAppointment')}
  finally{setTimeout(check,1000)}
 }
 check()
}
function connectBoard(getState){
 const week=$('week')
 let dragging
 week.onclick=e=>{
  const card=e.target.closest('[data-book]')
  if(card)editBooking(getState(),Number(card.dataset.book))
 }
 week.ondragstart=e=>{
  const card=e.target.closest('[data-book]')
  if(!card)return
  dragging=Number(card.dataset.book)
  e.dataTransfer.setData('text/plain',String(dragging))
  e.dataTransfer.effectAllowed='move'
  card.classList.add('moving')
 }
 const clear=()=>week.querySelectorAll('.target').forEach(x=>x.classList.remove('target'))
 week.ondragover=e=>{
  if(!dragging)return
  clear()
  const cell=e.target.closest('td:not(.rest)')
  if(cell){e.preventDefault();e.dataTransfer.dropEffect='move';cell.classList.add('target')}
 }
 week.ondragleave=clear
 week.ondragend=()=>{clear();dragging=null;week.querySelector('.moving')?.classList.remove('moving')}
 week.ondrop=e=>{
  e.preventDefault()
  const cell=e.target.closest('td:not(.rest)')
  if(cell&&dragging)editBooking(getState(),dragging,cell.dataset.owner,cell.dataset.day)
  week.ondragend()
 }
}

function editBooking(s,id,owner,day){
 const r=s.rows.find(x=>x.id===id)
 if(!r?.clock)return
 const original=r.follow+' '+r.clock+' · '+s.names[r.owner]+' · '+r.minutes+'분'
 show('예약 관리 '+code(id),`<div id="editDemo" class="stack tight">
 <div class="guide"><small>현재 예약 · ${esc(r.sector)}</small><br><b>${original}</b></div>
 <div class="editPair"><label>담당자<select id="who">${Object.keys(s.names).map(k=>`<option value="${k}">${s.names[k]} · ${s.shifts[k].duration}분</option>`).join('')}</select></label>
 <label>날짜<select id="whenDay"></select></label></div>
 <b>변경할 시간</b><div id="moveTimes" class="bookTimes"></div>
 <div id="moveError" role="alert" class="error"></div>
 <div class="editPair"><button id="cancelDemo">예약 취소</button><button class="primary" id="moveDemo" disabled>변경 확정</button></div>
 <div class="demoTests"><b>신청자 화면 알림 테스트</b>
 <small>예약은 유지됩니다. 이메일·카카오톡은 발송되지 않습니다.</small>
 <div class="editPair"><button id="testChange">변경 알림 테스트</button><button id="testCancel">취소 알림 테스트</button></div>
 <small id="noticeResult" role="status"></small></div></div>`)
 const who=$('who'),date=$('whenDay'),times=$('moveTimes'),save=$('moveDemo'),error=$('moveError'),box=$('editDemo')
 const post=action=>api('demo-booking',{id,version:r.version,action,owner:who.value,day:date.value,clock})
 let slots={},clock='',serial=0
 who.value=owner||r.owner
 function display(){
  clock=''
  save.disabled=true
  save.textContent='변경 확정'
  const choices=slots[date.value]||[]
  times.innerHTML=choices.map(t=>`<button data-clock="${t}" aria-pressed="false">${t}</button>`).join('')||'<small>빈 시간이 없습니다. 날짜나 담당자를 바꿔 주세요.</small>'
  times.querySelectorAll('button').forEach(b=>b.onclick=()=>{
   clock=b.dataset.clock
   times.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(b===x)))
   save.disabled=false;save.textContent=clock+' 변경 확정'
  })
  times.querySelector('[data-clock="'+r.clock+'"]')?.click()
 }
 async function loadSlots(preferred){
  const n=++serial
  date.disabled=true;save.disabled=true;error.textContent='';times.textContent='빈 시간 확인 중…'
  try{
   const data=await post('options')
   if(n!==serial)return
   slots=data.slots
   date.innerHTML=Object.keys(slots).map(d=>`<option value="${d}">${short(d)} (${weekdays[dow(d)]}) · ${slots[d].length}개</option>`).join('')
   if(slots[preferred])date.value=preferred
   else {date.prepend(new Option('날짜 선택','',true,true));date.value='';error.textContent='예약 기간을 벗어났습니다. 날짜를 다시 선택하세요.'}
   date.disabled=false;display()
  }catch(e){if(n===serial){times.textContent='';error.textContent=e.message}}
 }
 who.onchange=()=>loadSlots(date.value)
 date.onchange=()=>{error.textContent='';display()}
 async function submitAction(action){
  if(action==='cancel'&&!confirm(original+' 예약을 취소하고 신청자 화면에 알릴까요?'))return
  box.inert=true
  error.textContent=''
  try{
   const result=await post(action)
   if(action.startsWith('test')){
    $('noticeResult').textContent='신청자 알림함에 '+(action==='testChange'?'변경':'취소')+' 테스트 알림을 등록했습니다.'
   }else{
    modal.close()
    toast('예약을 '+(action==='move'?'변경':'취소')+'하고 신청자 알림함에 등록했습니다.')
   }
  }catch(e){error.textContent=e.message}
  finally{box.inert=false}
 }
 save.onclick=()=>submitAction('move')
 $('cancelDemo').onclick=()=>submitAction('cancel')
 for(const k of ['testChange','testCancel'])$(k).onclick=()=>submitAction(k)
 loadSlots(day||r.follow)
}
async function dashboard(){
 document.title='체험 관리자 캘린더 · Answerly'
 $('actions').innerHTML='<a class="btn" href="/" target="_blank" rel="noopener">신청자 화면 ↗</a>'
 root.innerHTML=`<section class="demoPage board">
 <div class="between"><h1>상담 캘린더</h1><span id="live" role="status">연결 중</span></div>
 <div id="staffCards" class="people"></div>
 <div class="panelDemo"><div class="between"><b id="period"></b><div class="controls">
 <button id="earlier" aria-label="이전 7일">‹</button><button id="todayDemo">오늘</button><button id="later" aria-label="다음 7일">›</button></div></div>
 <small class="boardHint">예약을 원하는 날짜와 담당자 칸으로 드래그하세요. 카드를 누르면 변경·취소와 알림 테스트가 열립니다.</small>
 <div class="weekFrame"><table class="demoWeek" id="week"></table></div>
 <div id="queue"></div></div>
 <div class="panelDemo"><div class="between"><b>배정·예약 이력</b><small>최근 100건 · 한국 시간</small></div><div id="events"></div></div></section>`
 let s,start,last='',seq=0
 connectBoard(()=>s)
 const eventLabel={'관리자 예약 취소':'관리자 취소','관리자 예약 변경':'관리자 변경','자동 배정':'자동 배정','신청자 예약':'예약 확정','신청자 예약 취소':'취소','신청자 예약 변경':'변경'}
 const stamp=v=>(s.names[v.owner]||'미배정')+(v.day?' '+short(v.day)+' '+v.clock:'')
 function draw(){
  const days=Array.from({length:7},(_,i)=>plus(start,i))
  $('period').textContent=start.slice(0,4)+' · '+short(start)+' – '+short(days[6])
  $('week').innerHTML='<thead><tr><th>담당자</th>'+days.map(d=>`<th class="${d===s.today?'now':''}">${short(d)} ${weekdays[dow(d)]}</th>`).join('')+'</tr></thead><tbody>'+
   Object.entries(s.names).map(([id,name],i)=>{
    const a=s.shifts[id]
    return `<tr class="c${i}"><th>${name}<small>${a.duration}분</small></th>`+days.map(d=>{
     const off=!a.days.includes(dow(d))||a.off.includes(d)
     const events=s.rows.filter(r=>r.follow===d&&r.owner===id).sort((x,y)=>x.clock.localeCompare(y.clock))
     const personal=a.blocks.filter(b=>b.date===d).map(b=>'<small>개인 '+b.start+'–'+b.end+'</small>').join('')
     return `<td data-owner="${id}" data-day="${d}" class="${off?'rest':''}">${off?'휴무':personal}
      ${events.map(r=>`<button draggable="true" data-book="${r.id}"><b>${r.clock}</b> ${code(r.id)}<small>${esc(r.sector)} · ${r.minutes}분</small></button>`).join('')}</td>`
    }).join('')+'</tr>'
   }).join('')+'</tbody>'
  const waiting=s.rows.filter(r=>!r.follow&&r.stage==='신규 신청')
  $('queue').innerHTML='<b>예약 대기 '+waiting.length+'건</b>'+waiting.map(r=>`<span>${code(r.id)} ${esc(r.sector)} → ${s.names[r.owner]||'배정 중'}</span>`).join('')
  $('events').innerHTML=s.events.map(e=>{
   const changed=e.before&&e.before.owner!==e.owner
   const before=e.before&&(changed||e.before.day)?stamp(e.before):''
   const at=new Date((e.at+32400)*1000).toISOString().slice(5,19).replace('T',' ')
   return `<div class="history"><time>${at}</time><b>${code(e.lead)}</b><span class="eventType" data-action="${eventLabel[e.action]}">${eventLabel[e.action]||'접수'}</span>
    <div>${before?'<s>'+before+'</s> → ':''}${e.action.endsWith('예약 취소')?'시간 해제':stamp(e)}${changed?' · 재배정':''}</div>
    ${e.day||e.before?.day?'<button data-go="'+(e.day||e.before.day)+'">날짜 보기</button>':''}</div>`
  }).join('')||'<p>신청을 접수하면 배정 과정이 여기에 표시됩니다.</p>'
 }
 $('events').onclick=e=>{if(e.target.dataset.go){start=e.target.dataset.go;draw();$('week').scrollIntoView({block:'center'})}}
 $('earlier').onclick=()=>{start=plus(start,-7);draw()}
 $('later').onclick=()=>{start=plus(start,7);draw()}
 $('todayDemo').onclick=()=>{start=s.today;draw()}
 async function tick(){
  try{
   const data=await api('demo-state')
   const next=JSON.stringify(data)
   if(next!==last){
    s=data
    if(!start){start=s.today;$('staffCards').innerHTML=profiles(s)}
    const newest=s.events[0],day=newest?.day||newest?.before?.day
    if(last&&newest?.seq>seq&&day&&(day<start||day>plus(start,6)))start=day
    draw()
    if(last&&newest?.seq>seq){
     $('events').scrollTop=0
     const cell=document.querySelector('[data-book="'+newest.lead+'"]')
     if(cell)cell.closest('.weekFrame').scrollLeft=cell.offsetLeft-110
    }
    seq=newest?.seq||0;last=next
   }
   $('live').textContent='● 실시간 · 1초 갱신'
  }catch{$('live').textContent='연결 재시도 중'}
  setTimeout(tick,1000)
 }
 await tick()
}
;(location.pathname==='/calendar'?dashboard():demoBooking()).catch(e=>root.textContent=e.message)
