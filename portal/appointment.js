'use strict'
function offerAppointment(token){
 if(!token)return
 $('content').insertAdjacentHTML('beforeend','<div class="apptLink"><button id="myAppointment">상담 예약 · 내 일정</button><small>전용 링크를 저장하세요. 링크를 가진 사람이 일정을 확인하고 변경하거나 취소할 수 있습니다.</small></div>')
 $('myAppointment').onclick=()=>{location.hash='appointment='+token}
}
async function myAppointment(){
 const token=location.hash.match(/^#appointment=([a-zA-Z0-9_-]{43})$/)?.[1]
 if(!token||!['/','/features','/demo','/faq'].includes(location.pathname))return
 show('내 상담 일정','<p>일정을 확인하고 있습니다.</p>')
 function draw(a,message=''){
  const pending=a.latest?.status==='검토 중'
  const status=a.closed?'상담 종료':a.day?'확정 일정':'상담 예약'
  show('내 상담 일정',`<div id="mySchedule" data-version="${a.version}" class="stack tight">
   <div class="appointmentHero"><small>${status} · 한국 시간</small><strong>${a.day?esc(a.day)+'　'+esc(a.clock?a.clock+' · '+a.duration+'분':'시간 미정'):a.closed?'상담이 종료되었습니다.':'원하는 시간을 선택하세요.'}</strong></div>
   ${a.advisor?'<div class="between"><b>#'+String(a.number).padStart(3,'0')+' · '+esc(a.advisor)+' 담당자</b><a href="/calendar" target="_blank" rel="noopener">캘린더 ↗</a></div>':''}
   ${a.advisor?'<div data-inbox hidden role="status"></div>':''}
   ${message?'<b role="status">'+esc(message)+'</b>':''}
   ${a.closed?'':'<div id="bookingPicker"></div>'}
   <div id="bookingError" class="error" role="alert"></div>
   ${a.latest && (pending || a.latest.status==="반려")?`<div class="guide">희망 일정　${esc(a.latest.day)} ${esc(a.latest.clock)} · <b>${esc(a.latest.status)}</b></div>`:''}
   ${pending?'<small>담당자가 검토 중입니다. 승인 전까지 기존 일정이 유지됩니다.</small>':a.day&&!a.advisor?`<details id="otherTime"><summary>다른 시간으로 변경 요청</summary><form id="requestTime" class="stack tight">
    <div class="grid2 tight"><label>희망 날짜<input name="day" type="date" required></label><label>희망 시각<input name="clock" type="time" required></label></div>
    <small>관리자가 승인하면 새 일정이 확정됩니다.</small>${submit('변경 요청 보내기')}</form></details>`:''}
   <div class="prefLine"><button id="copySchedule">전용 링크 복사</button><button id="refreshSchedule">새로고침</button>${a.cancelable?'<button id="cancelBook">예약 취소</button>':''}</div>
   <small id="copyHint" role="status">신청일부터 90일간 유효합니다. 링크를 다른 사람과 공유하지 마세요.</small>
  </div>`)
  async function save(change){
   $('mySchedule').inert=true
   try{
    const next=await api('appointment',{token,version:a.version,...change})
    draw(next,change.action==='cancel'?'예약을 취소했습니다. 사전 신청은 유지됩니다.':a.day?'예약을 변경했습니다.':'예약이 확정되었습니다.')
   }catch(e){$('bookingError').textContent=e.message}
   finally{if($('mySchedule'))$('mySchedule').inert=false}
  }
  if(!a.closed)bookingPicker(a,save)
  if($('cancelBook'))$('cancelBook').onclick=()=>{
   if(confirm(a.day+' '+a.clock+' 상담 예약을 취소할까요? 사전 신청은 유지됩니다.'))save({action:'cancel'})
  }
  $('refreshSchedule').onclick=myAppointment
  $('copySchedule').onclick=async()=>{
   try{await navigator.clipboard.writeText(location.href);$('copyHint').textContent='링크를 복사했습니다.'}
   catch{$('copyHint').textContent='브라우저 주소창에서 링크를 복사하세요.'}
  }
  if($('requestTime'))form('requestTime',async d=>draw(await api('appointment',{...d,token,version:a.version,request:true})))
 }
 try{draw(await api('appointment',{token}))}catch(e){show('내 상담 일정','<p>'+esc(e.message)+'</p>')}
}
window.addEventListener('hashchange',myAppointment)
window.addEventListener('DOMContentLoaded',myAppointment)

function bookingPicker(a,save){
 const days=Object.keys(a.slots),root=$('bookingPicker')
 let day=days.find(d=>a.slots[d].length),clock='',offset=Math.max(0,Math.floor(days.indexOf(day)/7)*7)
 if(!day){
  root.innerHTML='<div class="guide">현재 바로 예약할 수 있는 시간이 없습니다. 담당자와 일정을 조율해 주세요.</div>'
  return
 }
 const label=d=>Number(d.slice(5,7))+'월 '+Number(d.slice(8))+'일'
 const weekday=d=>'일월화수목금토'[new Date(d+'T00:00:00Z').getUTCDay()]
 function paint(){
  const week=days.slice(offset,offset+7)
  root.innerHTML=`<div class="bookHead"><strong>${label(week[0])} – ${label(week.at(-1))}</strong>
   <small id="bookLength">${day&&new Set(Object.values(a.durations[day])).size===1?Object.values(a.durations[day])[0]+"분 상담":""}</small><button aria-label="이전 주" id="bookPrev" ${offset?'':'disabled'}>‹</button><button aria-label="다음 주" id="bookNext" ${offset+7<days.length?'':'disabled'}>›</button></div>
   <div class="bookDays">${week.map(d=>`<button aria-label="${label(d)} ${weekday(d)}요일" data-date="${d}" aria-pressed="${day===d}" ${a.slots[d].length?'':'disabled'}><span>${weekday(d)}</span>${Number(d.slice(8))}</button>`).join('')}</div>
   <div class="bookTimes" aria-label="예약 가능 시간">${day?a.slots[day].map(t=>`<button data-time="${t}" aria-pressed="false">${t}${new Set(Object.values(a.durations[day])).size>1?'<small>'+a.durations[day][t]+'분</small>':''}</button>`).join(''):'<small>이번 주는 예약이 마감되었습니다.</small>'}</div>
   <button class="primary" id="confirmBook" disabled>시간을 선택하세요</button>
   <small>담당자는 자동 배정됩니다.${a.day?' 변경을 확정하면 기존 시간은 해제됩니다.':''}</small>`
  $('bookPrev').onclick=()=>page(-7)
  $('bookNext').onclick=()=>page(7)
  root.querySelectorAll('[data-date]').forEach(b=>b.onclick=()=>{day=b.dataset.date;paint();root.querySelector('[aria-pressed=true]').focus()})
  root.querySelectorAll('[data-time]').forEach(b=>b.onclick=()=>{
   clock=b.dataset.time
   $('bookLength').textContent=a.durations[day][clock]+'분 상담'
   root.querySelectorAll('[data-time]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)))
   $('confirmBook').textContent=label(day)+' '+clock+(a.day?'로 변경 확정':' 예약 확정')
   $('confirmBook').disabled=false
  })
  const times=root.querySelector('.bookTimes')
  if(times.scrollHeight>times.clientHeight){
   const more=document.createElement('small')
   more.textContent='아래로 스크롤하면 이후 시간도 볼 수 있습니다.'
   times.after(more)
   times.onscroll=()=>{more.textContent=times.scrollTop+times.clientHeight>=times.scrollHeight-1?'예약 가능한 마지막 시간입니다.':'아래로 스크롤하면 이후 시간도 볼 수 있습니다.'}
  }
  $('confirmBook').onclick=()=>save({action:'book',day,clock,duration:a.durations[day][clock]})
 }
 function page(n){
  offset+=n
  day=days.slice(offset,offset+7).find(d=>a.slots[d].length)
  paint()
 }
 paint()
}
