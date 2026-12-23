const kinds={request:'신규 요청',confirmed:'예약 확정',changed:'일정 변경',cancelled:'예약 취소',reminder:'방문 안내',feedback:'방문 만족도'}
const states={pending:'대기',claimed:'준비 중',sending:'처리 중',simulated:'모의 완료',accepted:'발송 접수',
 failed:'실패',unknown:'결과 확인 필요',skipped:'발송 제외'}
const stamp=t=>new Date((t+32400)*1000).toISOString().slice(5,16).replace('T',' ')
const path='messages'

export async function mount(root,get,esc,saved){
 if(!document.getElementById('sm-style')){
  const style=document.createElement('link')
  style.id='sm-style';style.href='/portal/store_messages.css';style.rel='stylesheet'
  document.head.append(style)
 }

 let state=await get(path)
 if(!root.isConnected)return
 const prefs=state.prefs
 const checkbox=(key,title)=>`<label><input name="${key}" type="checkbox" ${prefs[key]?'checked':''}>${title}</label>`
 root.innerHTML=`<div class="sm-banner ${state.live?'sm-live':''}">${state.live?'실제 문자 발송 · 이용료 발생':'모의 발송 · 실제 문자는 전송되지 않습니다'}</div>
 ${prefs.paused?'<div class="sm-banner sm-live">발송 일시 중지 · 설정을 저장해도 발송되지 않습니다. 예약 현황의 운영 관리에서 해제하세요.</div>':''}
 <nav aria-label="예약 문자"><button type="button">설정</button><button type="button">문자 미리보기</button><button type="button">처리 내역</button><button type="button">만족도</button></nav>
 <form autocomplete="off">
  ${checkbox('enabled','예약 문자 자동화 사용')}
  <small>저장 후 확정·변경·방문 완료 처리한 예약부터 적용됩니다. 끄면 대기 중인 문자도 중단됩니다.</small>
  <h3>고객 안내</h3>
  ${checkbox('customer','확정 · 변경 · 취소 문자')}
  <div class="sm-line">${checkbox('reminder','방문 리마인드')}
   <select name="hours" aria-label="방문 전 발송 시점">${[1,2,3,6,12,24,48].map(n=>`<option value="${n}" ${n===prefs.hours?'selected':''}>${n}시간 전</option>`).join('')}</select></div>
  <small>휴대전화 번호가 없거나 안내 시각이 지난 경우에는 방문 안내를 생략합니다.</small>
  ${checkbox('naver','네이버 수동 확인 예약에도 고객 문자 보내기')}
  <small>네이버 안내와 중복될 수 있어 기본으로 꺼져 있습니다.</small>
  <h3>방문 후 설문</h3>
  ${checkbox('feedback','방문 후 만족도 설문 · 완료 2시간 후')}
  <small>방문 완료 시 별도 동의를 확인한 고객에게 한 번 보냅니다. 네이버 수동 확인 예약은 제외됩니다.</small>
  <h3>사장님 알림</h3>
  ${checkbox('owner','웹 · 전화로 승인 요청이 들어오면 알림')}
  <input type="tel" name="phone" maxlength="24" aria-label="사장님 휴대전화" placeholder="${state.hasPhone?'등록된 번호 유지 · 변경 시 입력':state.live?'사장님 휴대전화 번호':'가상 번호 예시 01000000001'}">
  ${state.hasPhone?checkbox('clearPhone','등록된 번호 삭제'):''}
  <button class="sb-primary" type="submit">문자 설정 저장</button>
 </form>
 <section hidden>
  <h3>${esc(state.industry)} · 예시 문자</h3>
  <select aria-label="문자 종류">${Object.entries(kinds).map(([key,title])=>`<option value="${key}">${title}</option>`).join('')}</select>
  <div class="sm-bubble"></div>
  ${state.local?'<a href="/store-feedback#demo" target="_blank" rel="noopener" hidden>고객 설문 체험하기 · 저장 안 함</a>':''}
  <small>예시 예약으로 문구를 확인합니다. 예약 내역에 영향을 주지 않습니다.</small>
 </section>
 <section hidden>
  <div class="sm-line"><h3>최근 50건</h3><button type="button">새로고침</button></div>
  <div class="sm-history"></div>
 </section>
 <section hidden>
  <div class="sm-line"><h3>고객 만족도</h3><button type="button">새로고침</button></div>
  <small>최근 30일 응답 중 최신 50건 · 2점 이하는 확인 필요로 표시됩니다.</small>
  <div class="sm-results"></div>
 </section><div role="status"></div>`
 const tabs=[...root.querySelectorAll('nav button')],panes=[...root.querySelectorAll('form,section')]
 const [form,preview,history,survey]=panes,feedback=root.querySelector('[role=status]')
 const list=history.querySelector('.sm-history'),refresh=history.querySelector('button')
 const selector=preview.querySelector('select')
 selector.value='reminder'
 selector.onchange=()=>{
  const surveySelected=selector.value==='feedback'
  preview.querySelector('.sm-bubble').textContent=state.preview[selector.value]+(surveySelected?'\n[고객 전용 설문 링크]':'')
  const demo=preview.querySelector('a')
  if(demo)demo.hidden=!surveySelected
 }
 selector.onchange()
 const results=survey.querySelector('.sm-results')
 function draw(){
  const rows=state.responses||[]
  const low=rows.filter(r=>r.score<=2).length
  tabs[3].textContent=low?'만족도 · '+low:'만족도'
  results.innerHTML=rows.length?`<div class="sm-banner">평균 ${(rows.reduce((sum,r)=>sum+r.score,0)/rows.length).toFixed(1)} / 5 · 응답 ${rows.length}건 · 확인 필요 ${low}건</div>`+
   rows.map(r=>`<article><strong>${r.score}점</strong> · 예약 #${r.booking_id} · ${stamp(r.used_at)}
    ${r.score<=2?'<b>확인 필요</b>':''}${r.comment?`<div>${esc(r.comment)}</div>`:''}</article>`).join(''):
   '<small>아직 접수된 응답이 없습니다.</small>'

  list.innerHTML=state.jobs.map(j=>`<details>
   <summary><span>${kinds[j.kind]} · #${j.booking_id}</span><b data-state="${esc(j.state)}">${states[j.state]||'확인 필요'}</b></summary>
   <small>${j.kind==='request'?'사장님':'고객'} · ${j.live?'실제':'모의'} · 예정 ${stamp(j.due_at)}${j.finished?' · 처리 '+stamp(j.finished):''}</small>
   <div class="sm-bubble">${esc(j.body)}</div>
   ${j.provider_id?`<small>공급자 접수 번호 ${esc(j.provider_id)}</small>`:''}
   ${!state.live&&!j.live&&j.kind==='reminder'&&j.state==='pending'?`<button data-preview="${j.id}">방문 안내 모의 실행</button><div role="status"></div>`:''}
   ${state.local&&!state.live&&!j.live&&j.kind==='feedback'&&['pending','simulated'].includes(j.state)&&!rows.some(r=>r.booking_id===j.booking_id)?
    `<button data-survey="${j.id}">${j.state==='pending'?'지금 모의 발송하고 설문 열기':'테스트 설문 다시 열기'}</button>`:''}
   ${j.state==='unknown'?`<small>자동 재발송이 중지됐습니다. 공급자 내역을 확인한 뒤 결과를 기록하세요.</small>
    <button data-id="${j.id}" data-result="accepted">접수 확인</button> <button data-id="${j.id}" data-result="failed">실패 확인</button>`:''}
  </details>`).join('')||'<small>아직 처리 내역이 없습니다. 자동화를 켜고 연락처가 있는 예약을 확정해 보세요.</small>'
 }
 refresh.onclick=async()=>{
  refresh.disabled=true
  try{state=await get(path);draw()}catch(e){feedback.textContent=e.message}finally{refresh.disabled=false}
 }
 survey.querySelector('button').onclick=refresh.onclick
 draw()
 list.onclick=async e=>{
  const link=e.target.closest('[data-survey]')
  if(link){
   const tab=window.open('about:blank','_blank')
   if(!tab){feedback.textContent='설문을 열려면 팝업을 허용해 주세요.';return}
   tab.opener=null
   link.disabled=true
   try{
    const response=await get(path+'/'+link.dataset.survey+'/survey',{})
    tab.location.replace(response.url)
    await refresh.onclick()
   }catch(e){tab.close();feedback.textContent=e.message;link.disabled=false}
   return
  }
  const test=e.target.closest('[data-preview]')
  if(test){
   const result=test.nextElementSibling
   try{
    const response=await get(path+'/'+test.dataset.preview+'/preview',{})
    result.textContent=response.ready?'발송 조건 충족 · 실제 예약 시각과 대기 상태는 유지됩니다.':'현재 발송 조건을 충족하지 않습니다.'
   }catch(e){result.textContent=e.message}
   return
  }
  const button=e.target.closest('[data-result]')
  if(!button||!confirm('공급자 결과를 확인했나요? 결과만 기록하고 다시 보내지 않습니다.'))return
  try{await get(path+'/'+button.dataset.id+'/resolve',{outcome:button.dataset.result});await refresh.onclick()}
  catch(e){feedback.textContent=e.message}
 }
 function select(n){
  feedback.textContent=''
  tabs.forEach((tab,i)=>{tab.setAttribute('aria-pressed',String(i===n));panes[i].hidden=i!==n})
  if(n>=2)refresh.onclick()
 }
 tabs.forEach((tab,i)=>tab.onclick=()=>select(i))
 select(0)
 preview.oninput=e=>e.stopPropagation()
 form.onsubmit=async e=>{
  e.preventDefault()
  const f=form.elements,button=form.querySelector('[type=submit]')
  if(state.live&&f.enabled.checked&&!confirm('실제 유료 문자 발송을 사용하시겠습니까?'))return
  const data={revision:prefs.revision,hours:Number(f.hours.value),phone:f.phone.value}
  for(const key of ['enabled','customer','reminder','feedback','owner','naver','clearPhone'])data[key]=!!f[key]?.checked
  button.disabled=true
  try{
   await get(path,data)
   if(root.isConnected){
    saved()
    await mount(root,get,esc,saved)
    root.querySelector('[role=status]').textContent='문자 설정을 저장했습니다.'
   }
  }catch(e){feedback.textContent=e.message}finally{button.disabled=false}
 }
}
