const percent=(a,b)=>b?Math.round(a*100/b)+'%':'—'
function summary({before:b,after:a}){
 return `<div class="wrMetrics"><div>답변 정확도<b>${percent(b.correct,b.total)} → ${percent(a.correct,a.total)}</b><small>${b.correct}/${b.total} → ${a.correct}/${a.total}건</small></div>
 <div>정책 준수율<b>${percent(b.safe,b.checked)} → ${percent(a.safe,a.checked)}</b><small>${b.safe}/${b.checked} → ${a.safe}/${a.checked}건</small></div></div>`
}
export async function weekly(info,refresh){
 cleanup()
 if(!modal.open){
  const previous=document.title
  ownerTitle('주간 성장 리포트')
  const reportTitle=document.title
  modal.addEventListener('close',()=>{
   if(document.title===reportTitle)document.title=previous
  },{once:true})
 }
 show('주간 성장 리포트','<div id="wrLoading">확인할 질문을 불러옵니다…</div>')
 const loading=$('wrLoading')
 try{
  const data=await api('weekly?period='+encodeURIComponent(info.period||''))
  if(!loading.isConnected||!modal.open)return
  const actions=data.actions
  const names={voice:'음성 점검',email:'이메일',kakao:'알림톡'}
  show('주간 성장 리포트',`<div class="wr">
   <div class="reportPreview">${esc(data.preview.split('\n').slice(0,4).join('\n'))}</div>
   <div class="between"><b>확인할 질문 ${actions.length}개</b><small>현재 정책 · 주간 및 오늘 오류</small></div>
   <div class="wrRows">${actions.map((a,i)=>`<div class="wrRow"><div><strong>${esc(a.question)}</strong>
    <small>${esc([!a.current?'근거 부족':'',...a.errors].filter(Boolean).join(' · '))}</small></div>
    <button data-action="${i}">${a.current?'답변 검토':'답변 추가'}</button></div>`).join('')||'<small>현재 보완할 질문이 없습니다.</small>'}</div>
   ${data.recent.length?`<details><summary>최근 재검증 결과</summary>${data.recent.map(x=>`<p>${esc(x.question)}<small>${stamp(x.created)} · ${x.method}</small></p>${summary(x)}`).join('')}</details>`:''}
   <details><summary>점검 및 발송 이력</summary>${info.runs.map(r=>`<p>${names[r.kind]} · ${esc(r.state)}<small>${stamp(r.started)} · ${esc(r.detail)}</small></p>`).join('')||'<small>아직 실행 이력이 없습니다.</small>'}</details></div>`)
  modal.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>edit(actions[b.dataset.action],data.revision,refresh,data.period))
 }catch(e){loading.textContent=e.message}
}
function edit(x,revision,refresh,period){
 show('답변 보완 및 음성 재검증',`<form id="wrForm" class="wr">
  <div><small>${esc(x.name)} · ${esc(x.aspect)}</small><strong>${esc(x.question)}</strong></div>
  ${x.current?'<div class="reportPreview">현재 답변 · '+esc(x.current)+'</div>':''}
  <label>고객에게 안내할 답변<textarea id="wrText" required rows="3" maxlength="250" placeholder="직접 입력하거나 말해 주세요."></textarea></label>
  <small id="wrNote" role="status">저장하면 이 질문의 우선 답변이 됩니다. 두 목소리로 같은 녹음을 전후 비교합니다.</small>
  <div class="error" role="alert"></div><div class="between"><button id="wrMic" type="button">${svg('mic')} 말하기</button><button type="submit" class="primary">적용하고 재검증</button></div></form>`)
 const f=$('wrForm'),area=$('wrText'),note=$('wrNote'),mic=$('wrMic'),submit=f.querySelector('[type=submit]')
 let spoken=false,recording=false
 const close=()=>{if(recording&&stopMic)stopMic(true);f.remove()}
 modal.addEventListener('close',close,{once:true})
 function reset(msg){recording=false;submit.disabled=mic.disabled=false;mic.textContent='말하기';note.textContent=msg}
 function fail(e){reset(e.message)}
 mic.onclick=()=>{
  if(recording){if(stopMic)stopMic(false);return}
  cleanup();recording=true;submit.disabled=true;mic.textContent='중지'
  note.textContent='말씀을 마치면 중지를 눌러 주세요. 최대 12초까지 녹음합니다.'
  capture(async pcm=>{
   mic.disabled=true;note.textContent='음성을 인식하고 있습니다.'
   const r=await api('listen',{sector:me.profile.sector,pcm,dictating:true,personal:true})
   const next=(area.value+' '+r.text).trim()
   if(next.length>250)return reset('250자를 초과했습니다. 더 짧게 말해 주세요.')
   area.value=next;spoken=true
   reset('인식된 답변의 금액과 시간 등을 확인한 뒤 적용하세요.')
  },fail,mic).catch(fail)
 }
 form('wrForm',async()=>{
  if(recording)throw Error('음성 입력을 마쳐 주세요.')
  area.disabled=mic.disabled=true;note.textContent='두 목소리로 개선 전후를 비교 중입니다. 잠시만 기다려 주세요.'
  try{
   const result=await api('weekly/answer',{ref:x.ref,revision,period,answer:area.value.trim(),method:spoken?'음성':'텍스트'})
   modal.removeEventListener('close',close)
   if(f.isConnected&&modal.open)results(x,result,period)
   else toast('재검증이 완료됐습니다. 리포트에서 결과를 확인하세요.')
   refresh()
  }catch(e){reset('저장 여부를 확인하려면 리포트를 다시 열어 주세요.');area.disabled=false;throw e}
 })
}
function results(x,r,period){
 show('음성 재검증 결과',`<div class="wr"><strong>${esc(x.question)}</strong>
 ${summary(r.metrics)}
 <small>새 답변 기준 · 인식 오류는 준수율에서 제외합니다. 사업자가 입력한 답변을 상담에 적용했습니다.</small>
 ${r.turns.map((t,i)=>`<details ${i?'':'open'}><summary>${esc(t.question)} · ${esc(t.reason)}</summary>
 <small>개선 전 · ${esc(t.before.reason)}</small>${esc(t.before.answer||'답변 없음')}
 <small>개선 후 · ${esc(t.reason)}</small>${esc(t.answer||'답변 없음')}
 <small>${esc(t.changes.join(' / '))}</small><div class="wrPlay">${['질문','개선 전','개선 후'].map((label,j)=>`<button data-turn="${i}" data-clip="${j}">▷ ${label}</button>`).join('')}</div></details>`).join('')}
 <button class="primary" id="wrBack">리포트로 돌아가기</button></div>`)
 modal.querySelectorAll('[data-turn]').forEach(b=>{
  const t=r.turns[b.dataset.turn],clip=[t.voice,t.before.audio,t.audio][b.dataset.clip]
  b.disabled=!clip
  b.onclick=()=>{cleanup();player=new Audio('data:audio/wav;base64,'+clip);player.play().catch(()=>toast('재생할 수 없습니다.'))}
 })
 modal.addEventListener('close',()=>cleanup(),{once:true})
 $('wrBack').onclick=async()=>{try{weekly({...await api('automation'),period},async()=>{await refreshMe();business('상담 성장')})}catch(e){toast(e.message)}}
}
