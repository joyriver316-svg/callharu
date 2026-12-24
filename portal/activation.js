const actions={policy:'정책 입력',test:'질문해 보기',rehearse:'리허설 보기',launch:'개통 설정',share:'상담 링크 보기',usage:'요금제 비교'}
const channels={email:'이메일',kakao:'카카오톡'}
export function advance(g,tab){
 if(me.profile.sector==='미용실'&&g.action==='policy'){
  const box=document.querySelector('.salonBox')
  if(box)box.scrollIntoView({block:'start'})
  else business('미용실 간편 설정')
  return
 }
 if(g.action==='usage')return business('요금제·사용량')
 const service=['launch','share'].includes(g.action)
 const page=service?'개통 관리':'홈'
 if(tab!==page||(!service&&!$('studio')))business(service?page:g.action==='rehearse'?'개통 전 리허설':'상담 테스트')
 const target=$(service?'serviceForm':g.action==='policy'?'knowledgeForm':g.action==='test'?'question':'rehearsal')
 if(!target)return
 if(g.action==='test'){
  if(!target.value)target.value=g.question
  target.focus({preventScroll:true})
 }
 target.scrollIntoView({block:'center',behavior:'smooth'})
}

export function mount(bar,tab){
 let version=0
 async function reload(){
  const current=++version
  try{
   const d=await api('activation',{})
   if(!bar.isConnected||current!==version)return
   const g=d.guide,s=d.settings,on=s.email||s.kakao
   const tip=d.retention
   bar.hidden=!tip&&!g&&!on&&!d.runs.length
   if(bar.hidden)return
   bar.innerHTML=`<div class="trialStrip">
    <div>${g?`<small>서비스 이용 절차</small><div class="trialPath">${['정책 등록','상담 테스트','서비스 개통','유료 전환'].map((name,i)=>`<span class="${i+1===g.stage?'now':''}">${i+1<g.stage?'✓':i+1} ${name}</span>`).join('')}</div>
    <strong>${esc(g.title)}</strong><small>${esc(g.body)}</small>`:'체험 진행 안내가 중지되었습니다.'}</div>
    <div class="trialButtons"><button data-alert>체험 알림${on?' · 켜짐':''}</button>${g?`<button class="primary" data-next>${g.action==='policy'&&me.profile.sector==='미용실'?'매장 정보 등록':actions[g.action]} →</button>`:''}</div></div>`
   if(tip){
    if(!g&&!on&&!d.runs.length)bar.replaceChildren()
    bar.insertAdjacentHTML('afterbegin',`<div class="rtOwner"><div><b>추천 점검 · ${esc(tip.reason)}</b>${esc(tip.text)}</div><button data-tip>${esc(tip.page==='홈'?'리허설 보기':tip.page)} →</button></div>`)
    const card=bar.querySelector('.rtOwner')
    let marked=false
    const mark=()=>{
     if(marked||!card.isConnected)return
     if(document.hidden){
      document.addEventListener('visibilitychange',()=>{
       if(card.isConnected){observer.unobserve(card);observer.observe(card)}
      },{once:true})
      return
     }
     marked=true
     observer.disconnect()
     api('retention/shown',{}).catch(()=>{marked=false;if(card.isConnected)toast('점검 이력을 저장하지 못했습니다. 새로고침해 주세요.')})
    }
    const observer=new IntersectionObserver(entries=>{
     if(!card.isConnected)return observer.disconnect()
     if(entries.some(e=>e.isIntersecting))mark()
    })
    observer.observe(card)
    bar.querySelector('[data-tip]').onclick=()=>{
     mark()
     if(tip.page==='홈')return advance({action:'rehearse'},tab)
     if(tip.page===tab)return $('serviceForm')?.scrollIntoView({block:'center'})
     business(tip.page)
    }
   }
   if(g)bar.querySelector('[data-next]').onclick=()=>advance(g,tab)
   bar.querySelector('[data-alert]')?.addEventListener('click',()=>configure(d,reload))
  }catch(e){if(bar.isConnected)toast(e.message)}
 }
 bar.addEventListener('update',reload)
 reload()
}

export function configure({settings:s,offline,preview,runs,guide},reload){
 const active=s.email||s.kakao
 show('무료 체험 알림',`<form id="trialForm" class="stack">
 <small>마지막 이용 후 선택한 기간이 지나면 다음 단계 안내를 채널별로 한 번 보냅니다. 한국 시간 오전 10시~오후 6시 사이에 발송합니다. 예상 시간은 ${s.slot===1?'오후 2~6시':'오전 10시~오후 2시'}이며, 발송 전 문구와 시간이 조정될 수 있습니다.</small>
 ${offline?'<strong>로컬 모드 · 외부 인증과 발송 중지</strong>':''}
 ${preview?`<details><summary>현재 단계 안내 미리보기</summary><p style="white-space:pre-line">${esc(preview)}</p></details>`:''}
 <label>미접속 기간<select name="days">${[7,14,30].map(n=>`<option value="${n}" ${n===s.days?'selected':''}>${n}일</option>`).join('')}</select></label>
 ${Object.entries(channels).map(([k,label])=>`<div><label for="tr${k}">${label}</label>
 <div class="verify"><input id="tr${k}" name="${k}" value="${esc(s[k])}" placeholder="${k==='email'?'이메일 주소':'휴대폰 번호'}" ${!guide||offline?'readonly':''}>
 <button type="button" data-code="${k}" ${!guide||offline?'disabled':''}>인증번호 받기</button></div>
 <input name="${k}Code" aria-label="${label} 인증번호" maxlength="6" inputmode="numeric" hidden placeholder="인증번호 6자리 · 10분 이내"></div>`).join('')}
 <small role="status">원하는 채널만 인증하세요. 주소를 지우고 저장하면 해당 채널이 해제됩니다.</small>
 <label><input type="checkbox" name="consent" ${active?'checked':''}> 체험 진행 및 유료 요금제 안내 수신에 동의합니다.</label>
 ${runs.length?`<details><summary>최근 발송 이력</summary>${runs.map(r=>`<p>${new Date(r.started*1000).toLocaleDateString('ko-KR')} · ${channels[r.kind.slice(6)]} · ${esc(r.state)}<br>${esc(r.detail)}</p>`).join('')}</details>`:''}
 ${active?'<button type="button" id="trialStop">전체 수신 해제</button>':''}
 ${submit('알림 설정 저장')}</form>`)
 const f=$('trialForm')
 for(const b of f.querySelectorAll('[data-code]')){
  const k=b.dataset.code,input=f.elements[k],code=f.elements[k+'Code'],note=f.querySelector('[role=status]')
  input.oninput=()=>{code.value='';code.hidden=true}
  b.onclick=async()=>{
   b.disabled=true
   try{await api('automation/code',{channel:k,[k]:input.value,activation:true});code.hidden=false;code.focus();note.textContent='인증번호를 입력하고 저장하세요.'}
   catch(e){note.textContent=e.message}finally{b.disabled=false}
  }
 }
 if(active)$('trialStop').onclick=()=>{f.elements.email.value=f.elements.kakao.value='';f.querySelector('[type=submit]').disabled=false;f.requestSubmit()}
 f.querySelector('[type=submit]').disabled=!guide||offline
 form('trialForm',async data=>{
  await api('automation',{...data,activation:true,days:+data.days,consent:!!data.consent})
  modal.close();toast('체험 알림 설정을 저장했습니다.');reload()
 })
}
