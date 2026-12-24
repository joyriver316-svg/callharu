import {wording} from './store_industry.js'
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
 // The server knows the booking template; the shop profile names the industry.
 const sector=me.profile.sector,{book,done}=wording({policy:{template:state.industry},sector})
 const visit={병원:'진료',학원:'상담',여행사:'상담',숙박업:'입실','CS 콜센터':'통화'}[sector]||'방문'
 const names={...kinds,request:'새 '+book+' 요청',confirmed:book+' 확정',cancelled:book+' 취소',reminder:visit+' 전 안내',feedback:'만족도 질문'}
 const pick=(key,title,text)=>`<label class="smPick"><input name="${key}" type="checkbox" ${prefs[key]?'checked':''}><span>${title}</span><small>${text}</small></label>`
 const before=n=>n%24?n+'시간 전':n/24+'일 전'
 const titles=['손님 문자','사장님 알림','확인하고 켜기']
 root.innerHTML=`${state.live?'<div class="sm-banner sm-live">실제 문자를 보냅니다. 보낼 때마다 이용료가 나옵니다.</div>':'<div class="sm-banner">지금은 연습 상태입니다. 실제 문자는 보내지 않습니다.</div>'}
 ${prefs.paused?'<div class="sm-banner sm-live">문자 발송이 일시 중지되어 있습니다. 예약 관리의 운영 관리에서 해제하세요.</div>':''}
 <nav class="smTabs" aria-label="안내 문자"><button type="button">설정</button><button type="button">보낸 문자</button><button type="button">만족도</button></nav>
 <form autocomplete="off" novalidate><div class="suGrid">
  <div class="suRail" role="navigation" aria-label="문자 설정 단계">${titles.map((t,i)=>`<button type="button" data-go="${i}"><b></b>${t}</button>`).join('')}</div>
  <div class="suCard">
   <div data-pane><div class="suTitle"><h2>손님에게 어떤 문자를 보낼까요?</h2><p>휴대전화 번호를 남긴 손님에게만 보냅니다.</p></div>
    <div class="suBody"><div class="smPicks">${pick('customer',book+' 확정·변경·취소',book+' 상태가 바뀌면 바로 보냅니다.')}
     ${pick('reminder',visit+' 전 안내',visit+' 시간을 잊지 않도록 미리 알립니다.')}
     ${pick('feedback','만족도 질문',done+' 2시간 뒤, 동의한 손님에게 한 번 보냅니다.')}
     ${pick('naver','네이버 예약 손님에게도 보내기','네이버 안내와 겹칠 수 있어 꺼 두는 편이 좋습니다.')}</div>
     <label class="smWhen">${visit} 전 안내 시간<select name="hours">${[1,2,3,6,12,24,48].map(n=>`<option value="${n}" ${n===prefs.hours?'selected':''}>${before(n)}</option>`).join('')}</select></label></div></div>
   <div data-pane><div class="suTitle"><h2>사장님도 알림을 받을까요?</h2><p>승인이 필요한 ${book}을 놓치지 않게 알려 드립니다.</p></div>
    <div class="suBody"><div class="smPicks">${pick('owner','새 '+book+' 요청 알림','웹이나 전화로 요청이 들어오면 문자를 받습니다.')}</div>
     <label class="suLabel">사장님 휴대전화<input type="tel" name="phone" maxlength="24" placeholder="${state.hasPhone?'등록된 번호가 있습니다. 바꿀 때만 입력하세요.':state.live?'010-0000-0000':'연습용 번호 예) 01000000001'}"></label>
     ${state.hasPhone?pick('clearPhone','등록된 번호 지우기','저장하면 번호가 삭제됩니다.'):''}</div></div>
   <div data-pane><div class="suTitle"><h2>문자를 켤까요?</h2><p>저장한 뒤에 바뀐 ${book}부터 적용됩니다.</p></div>
    <div class="suBody"><div class="smPicks">${pick('enabled','안내 문자 사용','끄면 기다리던 문자도 보내지 않습니다.')}</div><dl class="phSummary"></dl></div></div>
   <div class="suFoot"><button type="button" data-prev>이전</button><button type="button" class="primary" data-next>다음</button><button class="primary" type="submit">저장하기</button></div>
  </div>
  <aside class="suSide"><b>문자 미리보기</b><select aria-label="문자 종류">${Object.entries(names).map(([key,title])=>`<option value="${key}">${title}</option>`).join('')}</select>
   <div class="sm-bubble"></div>${state.local?'<a href="/store-feedback#demo" target="_blank" rel="noopener" hidden>손님이 보는 설문 열기</a>':''}</aside>
 </div></form>
 <section class="smLog" hidden>
  <div class="sm-line"><h3>최근 보낸 문자</h3><button type="button">새로고침</button></div>
  <div class="sm-history"></div>
 </section>
 <section class="smLog" hidden>
  <div class="sm-line"><h3>손님 만족도</h3><button type="button">새로고침</button></div>
  <small>최근 30일 동안 받은 답입니다. 2점 이하는 확인이 필요합니다.</small>
  <div class="sm-results"></div>
 </section><div role="status"></div>`
 const tabs=[...root.querySelectorAll('.smTabs button')],panes=[...root.querySelectorAll('form,.smLog')]
 const [form,history,survey]=panes,preview=form.querySelector('aside'),feedback=root.querySelector(':scope>[role=status]')
 const list=history.querySelector('.sm-history'),refresh=history.querySelector('button')
 const selector=preview.querySelector('select')
 selector.value='confirmed'
 selector.onchange=()=>{
  const surveySelected=selector.value==='feedback'
  preview.querySelector('.sm-bubble').textContent=state.preview[selector.value]+(surveySelected?'\n[고객 전용 설문 링크]':'')
  const demo=preview.querySelector('a')
  if(demo)demo.hidden=!surveySelected
 }
 selector.onchange()
 const stepPanes=[...form.querySelectorAll('[data-pane]')],rail=[...form.querySelectorAll('[data-go]')],box=form.elements
 const [prev,next]=['[data-prev]','[data-next]'].map(q=>form.querySelector(q))
 function show(kind){selector.value=kind;selector.onchange()}
 function step(n){
  stepPanes.forEach((p,i)=>{p.hidden=i!==n})
  rail.forEach((b,i)=>{b.classList.toggle('done',i<n);i===n?b.setAttribute('aria-current','step'):b.removeAttribute('aria-current')})
  prev.hidden=!n;next.hidden=n===2;form.querySelector('[type=submit]').hidden=n!==2
  prev.onclick=()=>step(n-1);next.onclick=()=>step(n+1)
  if(n===1)show('request')
  if(n===2){
   const sent=[box.customer.checked&&book+' 확정·변경·취소',box.reminder.checked&&visit+' '+before(+box.hours.value),box.feedback.checked&&'만족도 질문'].filter(Boolean).join(' · ')
   form.querySelector('dl').innerHTML=`<dt>손님 문자</dt><dd>${sent||'보내지 않음'}</dd><dt>네이버 손님</dt><dd>${box.naver.checked?'보냄':'보내지 않음'}</dd><dt>사장님 알림</dt><dd>${box.owner.checked?'받음':'받지 않음'}</dd>`
  }
 }
 rail.forEach((b,i)=>{b.onclick=()=>step(i)})
 form.onchange=e=>{const kind={customer:'confirmed',reminder:'reminder',hours:'reminder',feedback:'feedback',owner:'request'}[e.target.name];if(kind)show(kind)}
 step(0)
 const results=survey.querySelector('.sm-results')
 function draw(){
  const rows=state.responses||[]
  const low=rows.filter(r=>r.score<=2).length
  tabs[2].textContent=low?'만족도 · '+low:'만족도'
  results.innerHTML=rows.length?`<div class="sm-banner">평균 ${(rows.reduce((sum,r)=>sum+r.score,0)/rows.length).toFixed(1)} / 5 · 응답 ${rows.length}건 · 확인 필요 ${low}건</div>`+
   rows.map(r=>`<article><strong>${r.score}점</strong> · 예약 #${r.booking_id} · ${stamp(r.used_at)}
    ${r.score<=2?'<b>확인 필요</b>':''}${r.comment?`<div>${esc(r.comment)}</div>`:''}</article>`).join(''):
   '<small>아직 접수된 응답이 없습니다.</small>'

  list.innerHTML=state.jobs.map(j=>`<details>
   <summary><span>${names[j.kind]} · #${j.booking_id}</span><b data-state="${esc(j.state)}">${states[j.state]||'확인 필요'}</b></summary>
   <small>${j.kind==='request'?'사장님':'고객'} · ${j.live?'실제':'모의'} · 예정 ${stamp(j.due_at)}${j.finished?' · 처리 '+stamp(j.finished):''}</small>
   <div class="sm-bubble">${esc(j.body)}</div>
   ${j.provider_id?`<small>공급자 접수 번호 ${esc(j.provider_id)}</small>`:''}
   ${!state.live&&!j.live&&j.kind==='reminder'&&j.state==='pending'?`<button data-preview="${j.id}">지금 보낼 수 있는지 확인</button><div role="status"></div>`:''}
   ${state.local&&!state.live&&!j.live&&j.kind==='feedback'&&['pending','simulated'].includes(j.state)&&!rows.some(r=>r.booking_id===j.booking_id)?
    `<button data-survey="${j.id}">${j.state==='pending'?'지금 모의 발송하고 설문 열기':'테스트 설문 다시 열기'}</button>`:''}
   ${j.state==='unknown'?`<small>자동 재발송이 중지됐습니다. 공급자 내역을 확인한 뒤 결과를 기록하세요.</small>
    <button data-id="${j.id}" data-result="accepted">접수 확인</button> <button data-id="${j.id}" data-result="failed">실패 확인</button>`:''}
  </details>`).join('')||'<small>아직 보낸 문자가 없습니다. 안내 문자를 켜고 예약을 확정하면 여기에 나옵니다.</small>'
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
  if(n)refresh.onclick()
 }
 tabs.forEach((tab,i)=>tab.onclick=()=>select(i))
 select(0)
 preview.oninput=e=>e.stopPropagation()
 form.onsubmit=async e=>{
  e.preventDefault()
  if(next.hidden===false)return next.click()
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
    toast(data.enabled?'안내 문자를 켰습니다.':'문자 설정을 저장했습니다.')
   }
  }catch(e){feedback.textContent=e.message}finally{button.disabled=false}
 }
}
