(()=>{
 const dialog=document.createElement('dialog')
 dialog.id='policyWizard'
 dialog.setAttribute('aria-labelledby','pwTitle')
 dialog.innerHTML=`<style>
 #policyWizard{width:min(650px,94vw);max-height:92dvh;padding:18px;overflow:auto;box-sizing:border-box}
 #policyWizard header,#policyWizard footer,#policyWizard .pwRow{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0;padding:0;border:none}
 #policyWizard header,#policyWizard footer{justify-content:space-between}
 #policyWizard h2{margin:0;font-size:17px}
 #policyWizard fieldset{border:none;padding:0;margin:12px 0;display:grid;gap:10px;min-width:0}
 #policyWizard label{margin:0;display:grid;gap:4px;font-size:13px;font-weight:600}
 #policyWizard .pwRow>label{flex:1 1 145px;min-width:0}
 #policyWizard input:not([type=checkbox]),#policyWizard textarea,#policyWizard select{margin:0;width:100%;box-sizing:border-box;font-weight:400;font-size:13px;min-width:0}
 #policyWizard .pwNote{background:#eff5ff;color:#24559e;padding:9px 12px;border-radius:8px;font-size:13px;line-height:1.55}
 #policyWizard .pwConflict{background:#fff6e9;color:#834400;padding:9px 12px;border-radius:8px;font-size:13px;overflow-wrap:anywhere}
 #policyWizard details{margin:4px 0;white-space:pre-line}
 #policyWizard [hidden]{display:none!important}
 #policyWizard footer{border-top:1px solid #e1e7ef;padding-top:10px}
 #policyWizard #pwMsg{font-size:13px;color:#b33b21;margin:6px 0}
 #policyWizard label.pwAck{display:flex;align-items:center;gap:6px}
 #policyWizard button{margin:0}
 </style>
 <header><h2 id="pwTitle">AI 정책 설계 도우미</h2><button id="pwClose">닫기 ×</button></header>
 <small id="pwProject"></small>
 <fieldset id="pwFields">
 <div class="pwRow"><label>주제<select id="pwTopic"></select></label><label>정책 분류<select id="pwKind"></select></label><label>처리 기준<select id="pwDecision"><option value="review">개별 검토</option><option value="guide">기준 안내</option><option value="allow">허용</option><option value="deny">불가</option></select></label></div>
 <input id="pwCustom" maxlength="30" aria-label="직접 입력할 주제" placeholder="주제 이름 (예시  주차권 재발급)" hidden>
 <div class="pwNote" id="pwHint"></div>
 <label>누구에게 적용하나요?<input id="pwScope" maxlength="45" placeholder="예) 국내여행 예약 고객"></label>
 <label>어떤 조건이나 제한이 있나요?<input id="pwCondition" maxlength="80" placeholder="적용 기한, 금액, 예외를 한 문장으로 입력하세요."></label>
 <label>고객이 다음에 해야 할 일은 무엇인가요?<input id="pwStep" maxlength="80" placeholder="제출할 자료나 문의 방법을 문장으로 입력하세요."></label>
 </fieldset>
 <fieldset id="pwReview" hidden>
 <label>고객에게 안내할 문구<textarea id="pwText" maxlength="180" rows="4"></textarea></label>
 <div id="pwSummary" class="pwNote"></div><div id="pwAlerts" class="pwConflict" hidden></div>
 <label class="pwAck" id="pwConsent"><input id="pwAck" type="checkbox">조건과 검사 결과를 확인했습니다. 새 통화부터 적용합니다.</label>
 </fieldset>
 <div role="status" id="pwMsg"></div>
 <footer><button id="pwBack">답변 수정</button><small id="pwStage">1 / 2 · 정책 조건</small><button id="pwRun" class="primary">초안 작성 및 검사</button></footer>`
 document.body.append(dialog)
 const el=k=>dialog.querySelector('#pw'+k)
 let pid,options,review,busy=false
 function setBusy(state){
  busy=state
  for(const k of ['Close','Back','Fields','Review'])el(k).disabled=state
  el('Run').disabled=state||!options?.allowed.length||(!el('Review').hidden&&!!review&&(!review.token||!el('Ack').checked))
 }
 function stage(second){
  el('Fields').hidden=second
  el('Back').hidden=!second
  el('Review').hidden=!second
  el('Stage').textContent=second?'2 / 2 · 검토 및 적용':'1 / 2 · 정책 조건'
  el('Run').textContent=second?'정책 적용':'초안 작성 및 검사'
  el('Msg').textContent=''
  el('Ack').checked=false
  if(!second)review=null
  dialog.scrollTop=0
  setBusy(false)
 }
 function topicChanged(){
  const t=el('Topic').value
  el('Custom').hidden=!!t
  el('Hint').textContent=options.topics[t]||'고객이 질문할 때 쓰는 핵심 단어를 주제로 입력하세요.'
  const kind=/할인|감면/.test(t)?'할인':/환불|취소/.test(t)?'환불':/연결|민원/.test(t)?'민원 대응':/예약/.test(t)?'예약':/시간|휴무/.test(t)?'운영 안내':'요금'
  if(options.allowed.includes(kind))el('Kind').value=kind
 }
 window.openDesigner=async(topic='')=>{
  if(dialog.open||!editor())return
  pid=current.id
  options=null
  stage(false)
  el('Project').textContent=current.label+' · '+current.code
  for(const k of ['Custom','Scope','Condition','Step','Text'])el(k).value=''
  el('Decision').value='review'
  el('Topic').replaceChildren()
  el('Kind').replaceChildren()
  el('Hint').textContent='프로젝트 설정 확인 중…'
  dialog.showModal()
  setBusy(true)
  try{
   options=await api('/'+pid+'/designer')
   for(const t of Object.keys(options.topics))el('Topic').add(new Option(t,t))
   el('Topic').add(new Option('직접 입력',''))
   for(const k of options.allowed)el('Kind').add(new Option(k,k))
   el('Topic').value=topic in options.topics?topic:''
   topicChanged()
   if(!options.allowed.length)el('Msg').textContent='상담 AI 설정에서 안내 권한을 먼저 선택해 주세요.'
  }catch(e){el('Hint').textContent=e.message}
  finally{setBusy(false);el('Topic').focus()}
 }
 el('Topic').onchange=topicChanged
 el('Close').onclick=()=>dialog.close()
 dialog.oncancel=e=>{if(busy)e.preventDefault()}
 el('Back').onclick=()=>stage(false)
 el('Ack').onchange=()=>setBusy(false)
 el('Text').oninput=()=>{
  review=null
  el('Ack').checked=false
  el('Consent').hidden=el('Alerts').hidden=true
  el('Summary').textContent='문구가 변경되었습니다. 적용 전 다시 검사하세요.'
  el('Run').textContent='수정 문구 재검사'
  setBusy(false)
 }
 el('Run').onclick=async()=>{
  if(busy||current?.id!==pid)return
  const body={topic:el('Topic').value||el('Custom').value.trim(),kind:el('Kind').value,decision:el('Decision').value,scope:el('Scope').value.trim(),condition:el('Condition').value.trim(),step:el('Step').value.trim()}
  if(Object.values(body).some(v=>!v)){el('Msg').textContent='주제와 세 가지 답변을 모두 입력해 주세요.';return}
  const root='/'+pid+'/designer/'
  setBusy(true)
  try{
   if(review){
    if(!review.token||!el('Ack').checked)return
    el('Msg').textContent='정책 적용 중…'
    await api(root+'apply',{...body,text:el('Text').value,token:review.token,confirm:true})
    dialog.close()
    review=null
    await refresh(pid)
    if(!document.getElementById('projectWindow').open){
     const directory=await api('/directory?size=10&page=1&q=PRJ-'+String(pid).padStart(6,'0'))
     const updated=directory.items.find(p=>p.id===pid)
     if(updated)await openDetail(updated)
    }
    notice('설계한 정책을 적용했습니다. 새 통화부터 반영됩니다.')
    return
   }
   el('Msg').textContent='기존 정책과 비교 중…'
   if(!el('Review').hidden)body.text=el('Text').value
   review=await api(root+'review',body)
   stage(true)
   el('Text').value=review.text
   el('Consent').hidden=!review.token
   el('Summary').textContent=[review.mode,'기존 문구 '+review.count+'건 비교',review.unavailable?'AI 연결 불가 · 규칙 검사':review.limited?'AI 일부 검사':review.checked?'AI 대조 '+review.checked+'건':'',review.warning,review.blocked?'적용 보류 · 충돌이나 중복을 해소한 후 다시 검사하세요.':review.total?'유사 문구를 확인하세요.':'중복·충돌이 감지되지 않았습니다.'].filter(Boolean).join(' · ')
   const box=el('Alerts')
   box.replaceChildren()
   box.hidden=!review.total
   for(const {status,reason,old} of review.alerts){
    const d=document.createElement('details'),s=document.createElement('summary')
    s.textContent=status+' · '+old.name+' · '+old.place
    d.append(s,reason+'\n'+old.text)
    d.open=!box.childElementCount
    box.append(d)
   }
  }catch(e){
   if(review&&el('Review').hidden===false)el('Text').oninput()
   if(dialog.open)el('Msg').textContent=e.message
   else notice('정책을 저장했습니다. 목록을 새로고침하세요.')
  }
  finally{setBusy(false)}
 }
 document.getElementById('designLaunch').disabled=false
 document.getElementById('designLaunch').onclick=()=>window.openDesigner()
})()
