import {assistantPanel} from './advisor.js'
const won=n=>n.toLocaleString('ko-KR')+'원'
const label={email:'이메일',kakao:'카카오톡'}
function report(b){
 return `<div class="brMetrics">
  <div><small>이번 달 매출</small><strong>${won(b.sales)}</strong><small>${b.day} · ${b.time} 기준</small></div>
  <div><small>영업이익</small><strong>${won(b.profit)}</strong><small>${esc(b.basis)}</small></div>
  <div><small>목표 달성 전망</small><strong>${esc(b.phase)}</strong><small>${esc(b.hint)}</small></div>
 </div>
 <div class="brGrid">
 <section class="card"><div class="between"><h3>오늘의 우선 업무</h3><a href="/leads#progress">달성 코치 ↗</a></div>
 <ol>${b.tasks.map(t=>`<li>${esc(t)}</li>`).join('')}</ol></section>
 <section class="card"><div class="between"><h3>전날 실행 결과</h3><b>완료 ${b.done.length}건</b></div>
 ${b.done.length?'<p>'+b.done.map(esc).join(' · ')+'</p>':''}
 ${b.effects.map(e=>`<p class="brEffect">${esc(e)}</p>`).join('')}
 <small>실행 후 관찰한 잠정 수치입니다. 효과는 7·14·30일에 다시 확인합니다.</small></section></div>`
}

export async function mount(root){
 const page=document.createElement('div')
 page.id='briefing'
 page.textContent='경영 실적 확인 중…'
 root.replaceChildren(page)
 const panel=assistantPanel()
 async function refresh(body){
  try{
   const {live,history,config:c,offline,email,phone}=await api('briefing',body)
   if(!page.isConnected)return
   page.innerHTML=`<div class="between"><h1>대표이사 브리핑</h1><div class="hqTools">
    <select id="brPeriod" aria-label="브리핑 기준일"><option value="">지금 실적</option>${history.map((h,i)=>`<option value="${i}">${h.snapshot.day} 아침</option>`).join('')}</select>
    <button id="brReload">새로고침</button></div></div>
    <div id="brView">${report(live)}</div>
    <section class="card"><div class="between"><h3>아침 브리핑 수신</h3><a href="/leads#settings">사이트 · 알림 설정 ↗</a></div>
    <form id="brForm">
    <label>매일 오전 · 한국 시간<input name="clock" type="time" min="05:00" max="11:59" required value="${c.clock}"></label>
    <label><span><input type="checkbox" name="email" ${c.email?'checked':''}>이메일</span><small>${esc(email||'수신처 미등록')}</small></label>
    <label><span><input type="checkbox" name="kakao" ${c.kakao?'checked':''}>카카오톡</span><small>${esc(phone||'휴대폰 미등록')}</small></label>
    <label>브리핑 알림톡 템플릿 ID<input type="text" name="template" maxlength="100" value="${esc(c.template)}" placeholder="SOLAPI 승인 ID"></label>
    <button>설정 저장</button></form>
    <div role="status">${body?'설정을 저장했습니다. ':''}${offline?'집 PC는 외부 발송이 차단돼 아침 기록만 저장합니다.':c.email||c.kakao?'선택한 채널에 하루 한 번 발송합니다.':'외부 발송 꺼짐'}</div>
    <details><summary>수신 방법과 최근 발송 기록</summary>
    <p>사이트 · 알림 설정에서 관리자 수신처와 발송 서버를 등록하세요. 카카오톡은 #{안내문구}, #{접수번호} 변수를 쓰는 승인된 전용 템플릿이 필요합니다. 수신처를 바꾸면 브리핑 설정도 다시 저장하세요.</p>
    <p>예약 시각부터 정오 전까지 서버가 실행되면 아침 기록을 남깁니다. 예약 시각 이후에 저장하면 다음 날부터 발송합니다. 발송 접수는 실제 수신 확인과 다릅니다.</p>
    ${history.map(h=>`<p>${h.snapshot.day} · ${Object.entries(h.channels).map(([ch,v])=>label[ch]+' '+esc(v)).join(' / ')||'기록만 저장'}</p>`).join('')||'<small>아직 아침 기록이 없습니다.</small>'}
    </details></section>`
   $('brView').after(panel)
   $('brPeriod').onchange=e=>{
    $('brView').innerHTML=report(e.target.value===''?live:history[e.target.value].snapshot)
    panel.hidden=e.target.value!==''
   }
   panel.hidden=false
   $('brReload').onclick=()=>refresh()
   $('brForm').onsubmit=e=>{
    e.preventDefault()
    const f=new FormData(e.target)
    refresh({...Object.fromEntries(f),email:f.has('email'),kakao:f.has('kakao')})
   }
  }catch(e){(page.querySelector('[role=status]')||page).textContent=e.message}
 }
 await refresh()
}
