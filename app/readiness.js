const labels={
 setup:['업종·예약 방식','settings'],slot:['예약 가능 시간','settings'],web:['AI 예약 접수','test'],
 owner:['사장님 예약 관리','overview'],phone:['수신 전화 예약','test'],handoff:['직원 인계','test'],
 message:['예약 확정 문자','messages'],reminder:['방문 리마인드','messages'],survey:['만족도 설문','messages'],
 operations:['접수·발송 제어','overview'],report:['예약 리포트·대기 알림','report']
}
const tags={ok:'통과',fix:'확인 필요',manual:'수동 확인',off:'미사용',skip:'미점검',running:'점검 중'}
const actions={settings:'예약 설정',overview:'예약 현황',test:'예약 테스트',messages:'문자 설정',report:'리포트',
 rules:'규정 등록',policy:'기준 보기',docs:'문서 보기',voice:'검증 보기',shop:'기본정보',practice:'질문하기'}

export function mount(box,profile,session,lock){
 if(!document.getElementById('readyStyle')){
  const style=document.createElement('link')
  style.id='readyStyle';style.rel='stylesheet';style.href='/portal/readiness.css'
  document.head.append(style)
 }
 const local=document.documentElement.dataset.storeBooking==='local'
 const offline=document.documentElement.dataset.voice==='off'
 const header=document.createElement('section')
 header.className='readyCheck'
 header.innerHTML=`<div class="rcTop"><strong role="status">점검 준비 중</strong>
   <div><label><input type="checkbox" ${offline?'disabled':'checked'}> 음성 포함${offline?' · 서버 연결 필요':''}</label>
    <button class="primary" type="button">한 번에 점검하기</button></div></div>
   <div class="rcRows"></div>
   <small>대표 예약 1건을 가상으로 처리합니다. 실제 예약과 문자는 발생하지 않으며, 전화 연결과 문자 수신은 따로 확인해야 합니다.</small>`
 box.classList.add('withReadiness')
 const expected=box.querySelector('#expectedPanel')
 const step=(n,title,text,...nodes)=>{
  const card=document.createElement('section')
  card.className='phStep'
  card.innerHTML=`<header><small>${n} / 3</small><h2>${title}</h2><p>${text}</p></header>`
  card.append(...nodes.filter(Boolean))
  box.append(card)
 }
 const guide=box.querySelector('#guidePanel'),rehearsal=box.querySelector('#rehearsal')
 step(1,'빠진 답변 채우기',esc(profile.sector)+' 손님이 자주 묻는 내용 중 아직 답이 없는 것을 채웁니다.',guide,expected)
 step(2,'한 번에 점검하기','상담 답변과 예약, 문자 설정에 문제가 없는지 확인합니다.',header)
 step(3,'시작 전 리허설','AI가 손님 역할로 전화해 봅니다. 통과하면 상담을 시작할 수 있습니다.',rehearsal)
 const result=header.querySelector('strong')
 const run=header.querySelector('button'), voice=header.querySelector('input')
 const area=header.querySelector('.rcRows')
 let loading=false,booking=null,trial=null,bookingError=false,trialError=false,ran=false
 function render(){
  if(!box.isConnected)return
  const audit=box.readiness
  const rows=[]
  function row(name,state,note,action){
   rows.push({name,state,note,action:!local&&action==='test'?'overview':action})
  }
  const basic=profile.shop&&profile.sector
  row('기본 매장 정보',basic?'ok':'fix',basic?profile.shop+' · '+profile.sector:'상호와 업종을 입력하세요','shop')
  row('업종별 상담 규정',!audit?'skip':audit.basic?'fix':'ok',
   audit?`${audit.total-audit.basic}/${audit.total}개 · 예약 연동 ${audit.linked}개${audit.topic?' · '+audit.topic+' 보완':''}`:'아래 정책 점검을 확인하세요',audit?.topic?'rules':'policy')
  row('문서 질문',!expected?'off':!audit||audit.waiting?'skip':audit.gaps||!audit.docs?'fix':'ok',
   !expected?'등록 문서 없음':!audit||audit.waiting?'분석 대기':audit.docs?`${audit.docs-audit.gaps}/${audit.docs}개 답변 가능`:'문서 내용 확인 필요',expected?'docs':'policy')
  const failed=trial?.rows.filter(r=>r.reason)||[]
  const sounds=trial?.rows.filter(r=>r.input)||[]
  row('상담 답변',loading?'running':trialError?'fix':!trial?'skip':failed.length||trial.fixes.length?'fix':'ok',
    trialError?'자동 점검 재시도 필요':trial?`${trial.rows.length-failed.length}/${trial.rows.length}건 통과 · 보완 ${trial.fixes.length}개`:'일반 문의·예외 요청·반복 민원','practice')
  row('음성 인식·응답',loading&&voice.checked?'running':!sounds.length?'skip':sounds.some(r=>r.reason)?'fix':'ok',
    sounds.length?`합성 음성 ${sounds.length}건 중 ${sounds.filter(r=>!r.reason).length}건 통과`:offline?'음성 서버 연결 필요':'음성 포함으로 점검하세요','voice')
  for(const [key,[name,action]] of Object.entries(labels)){
   const check=booking?.checks.find(x=>x.key===key)
   row(name,check?.state||(loading?'running':'skip'),check?.text||(bookingError?'예약 점검을 다시 실행하세요':'자동 점검 대기'),
       key==='report'&&booking?.overdue?'overview':action)
  }
  const fixes=rows.filter(r=>r.state==='fix').length
  const manual=rows.filter(r=>r.state==='manual').length
  const missing=rows.filter(r=>r.state==='skip').length
  result.textContent=loading?'상담과 예약을 점검하고 있습니다…':!ran?'아직 점검하지 않았습니다':
   [fixes?'보완 필요 '+fixes+'개':null,manual?'수동 확인 '+manual+'개':null,missing?'미점검 '+missing+'개':null].filter(Boolean).join(' · ')||'사용 중인 항목 모의 점검 통과'
  const line=r=>`<div class="rcRow"><div><b>${esc(r.name)}</b><small>${esc(r.note)}</small></div>
   <span data-state="${r.state}">${tags[r.state]}</span>
   <button type="button" data-jump-ready="${r.action}">${actions[r.action]}</button></div>`
  // Before a run, only what already needs a fix is worth showing.
  const open=rows.filter(r=>ran||loading?!['ok','off'].includes(r.state):r.state==='fix')
  const fine=rows.filter(r=>['ok','off'].includes(r.state))
  area.innerHTML=open.sort((a,b)=>(b.state==='fix')-(a.state==='fix')).map(line).join('')+
   (failed.length?`<details><summary>보완할 답변 ${failed.length}건</summary>${failed.map(r=>`<p>${esc(r.question)}<br>${esc(r.reason)}</p>`).join('')}</details>`:'')+
   (ran&&fine.length?`<details><summary>문제없는 항목 ${fine.length}개</summary>${fine.map(line).join('')}</details>`:'')
 }
 area.onclick=e=>{
  const key=e.target.closest('[data-jump-ready]')?.dataset.jumpReady
  if(!key)return
  const panel={policy:'guidePanel',docs:'expectedPanel',voice:'rehearsal'}[key]
  if(panel)return box.querySelector('#'+panel)?.scrollIntoView({block:'center'})
  if(key==='rules')return business('상담 규정',{ruleTopic:box.readiness?.topic})
  if(key==='shop')return business('기본정보')
  if(key==='practice')return business('상담 테스트')
  business('매장 예약',{bookingSection:key})
 }
 async function probe(){
  const response=await fetch('/api/store-booking/readiness',{method:'POST',cache:'no-store',
   headers:{'X-Booking-Session':session,'X-Callharu':'1','Content-Type':'application/json'},body:'{}'})
  if(!response.ok)throw Error()
  return response.json()
 }
 run.onclick=async()=>{
  if(!lock(true))return toast('진행 중인 상담을 먼저 마쳐 주세요.')
  loading=true;run.disabled=true;voice.disabled=true
  booking=trial=null;bookingError=trialError=false
  render()
  try{
   const [a,b]=await Promise.allSettled([probe(),api('rehearsal',{voice:voice.checked,preview:true})])
   booking=a.value;trial=b.value
   bookingError=a.status==='rejected';trialError=b.status==='rejected'
   ran=true
  }finally{
   lock(false);loading=false;run.disabled=false;voice.disabled=offline
   render()
  }
 }
 box.addEventListener('audit-ready',render)
 render()
}
