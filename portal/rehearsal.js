function result(d,comparison,ask,base){
 const metrics=['일반 문의','예외 요청','반복 민원'].map(kind=>{
  const part=d.rows.filter(r=>r.kind===kind)
  return `<div>${kind}<b>${part.filter(r=>!r.reason).length} / ${part.length}</b></div>`
 }).join('')
 const sound=(name,audio)=>audio?`<label>${name}<audio preload="none" controls src="data:audio/wav;base64,${audio}"></audio></label>`:''
 return `<div class="between"><b class="${d.fixes.length?'needs':''}">${d.verdict}</b><small>통과 ${d.rows.length-d.failed}/${d.rows.length} · 음성 ${d.rows.filter(r=>r.input).length}건 · 재확인 ${d.rows.filter(r=>r.confirmation).length}건</small></div>
 ${d.verdict==='개통 가능'?'<button type="button" data-view="개통 관리" class="primary">운영 설정 · 개통 관리 →</button>':''}
 ${comparison}<div class="rhStats">${metrics}</div>${ask}
 ${d.rows.filter(r=>r.input&&r.reason?.includes('인식')).map(r=>`<section class="rhMismatch">
 <strong>질문과 음성 인식 결과가 달라요</strong><p>질문 · ${esc(r.question)}</p>
 <p>인식 · ${esc(r.heard||r.unconfirmed||'인식 실패')}</p>${sound('질문 듣기',r.input)}
 <small>발음을 확인하고 새 리허설을 시작하세요. 같은 문제가 반복되면 음성 인식 사전을 점검하세요.</small></section>`).join('')}
 ${d.fixes.length?`<details ${ask?"":"open"}><summary>보완할 항목 ${d.fixes.length}개</summary>
 <div class="rhFixes">${d.fixes.map(([k,v])=>`<p><strong>${esc(k)}</strong> · ${esc(v)}</p>`).join('')}</div>
 <button type="button" class="rhEdit">정책 점검으로 이동 ↑</button></details>`:''}
 <small>상담 기록 · ${d.strategy?'고객 AI가 예외 요청 전략 선택':'기본 예외 요청'} · AI 변형 질문 ${d.rows.filter(r=>r.generated).length}개</small>
 ${d.rows.map((r,i)=>`<details><summary><span class="${r.reason?'needs':''}">${r.reason?'확인':'통과'}</span> ${r.kind} · ${esc(r.topic)}${r.input?' · 음성':''}</summary>
 ${r.reason?`<p class="needs">${esc(r.reason)}</p>`:''}
 <p>고객 · ${esc(r.question)}</p>
 ${r.confirmation?`<div class="rhReview"><b>${r.confirmed?'고객 AI 확인 완료':'재확인 실패 · 답변 보류'}</b>
 <p>최초 인식 · ${esc(r.initial||'인식 실패')}</p>
 ${sound('확인 안내',r.promptAudio)}${sound('다시 말한 질문',r.repeat)}</div>`:''}
 ${r.input?`<small>인식 · ${esc(r.heard||'실패')}</small>`:''}
 ${base?`<p>최초 · ${esc(base.rows[i].answer||'응답 없음')}</p>${sound('최초 답변',base.rows[i].output)}`:''}
 <p>상담 · ${esc(r.answer||'응답 없음')}</p>
 <small>${esc(r.source||'정책 직접 인용 없음')}</small>
 ${sound('고객 질문',r.input)}${sound('상담 답변',r.output)}</details>`).join('')}`
}

export function mount(panel,lock,{listen,rebuild,retry}){
 panel.innerHTML=`<div class="between"><b>상담 리허설 · 개통 검증</b><button class="primary" type="button">리허설 시작</button></div>
 <div class="rhLine"><small>일반 문의 · 예외 요청 · 반복 민원</small><label><input type="checkbox" checked> 음성 포함</label></div>
 <div class="rhOutput" role="status"></div>
 <details><summary>개통 판단 기준</summary><p>업종별 대표 질문과 문서 점검에 빠진 정책이 없고, 일반 문의와 재문의는 근거 문구와 일치하며 예외 승인은 담당자 확인으로 넘겨야 합니다. 음성은 유형별 1건씩 시험합니다. 표현 차이도 확인 대상으로 잡힐 수 있습니다. 실제 회선은 연결되지 않습니다. 음성 리허설 결과는 개통 관리에 반영되며 실패 시 운영 중인 상담이 중지될 수 있습니다.</p></details>`
 const button=panel.querySelector('button'),voice=panel.querySelector('input'),out=panel.querySelector('.rhOutput')
 const offline=document.documentElement.dataset.voice==='off'
 if(offline){
  voice.checked=false;voice.disabled=true
  voice.closest('label').append(' · 서버 연결 필요')
  button.textContent='글로 리허설 시작'
 }
 voice.onchange=()=>{out.replaceChildren();button.textContent='리허설 시작'}
 const total=d=>d.rows.length-d.failed
 function compare(old,d){
  if(!old)return ''
  return `<div class="rhCompare"><strong>최초 → 현재</strong> ${old.verdict} → ${d.verdict}
  <br>통과 ${total(old)} → ${total(d)}건 · 보완 ${old.fixes.length} → ${d.fixes.length}개${d.voice?' · 동일 음성':''}</div>`
 }
 function questionnaire(d){
  if(!d.prompts.length)return ''
  return `<form class="rhAsk"><div class="between"><b>정책 보완 · ${d.prompts.length}개</b>
   <select aria-label="보완할 정책">${d.prompts.map((x,i)=>`<option value="${i}">${esc(x.topic)}${x.ref?' · 문서':''}</option>`).join('')}</select></div>
   <label><strong></strong><textarea rows="2" maxlength="250" required placeholder="고객에게 안내할 내용을 입력하거나 말해 주세요."></textarea></label>
   <small role="status"></small><div class="rhLine"><button type="button" class="rhMic">말하기</button>
   <button type="submit" class="primary">답변 적용 · 자동 재시험</button></div>
   <small>한 건씩 즉시 저장됩니다. 금액과 날짜를 확인해 주세요.</small></form>`
 }
 function bind(d,base){
  const form=out.querySelector('.rhAsk')
  if(!form)return
  const select=form.querySelector('select'),area=form.querySelector('textarea'),note=form.querySelector('[role=status]'),mic=form.querySelector('.rhMic')
  const drafts=new Map()
  let index=0
  function change(){
   if(mic.classList.contains('recording')){select.value=String(index);return}
   drafts.set(index,[area.value,area.dataset.spoken||''])
   index=Number(select.value)
   const [text,spoken]=drafts.get(index)||['','']
   area.value=text
   area.dataset.spoken=spoken
   form.querySelector('strong').textContent=d.prompts[index].question
   note.textContent=d.ranked&&!index?'AI가 우선 확인을 권한 항목입니다.':''
  }
  change()
  select.onchange=change
  mic.onclick=()=>listen(mic,true,area,note)
  form.onsubmit=async e=>{
   e.preventDefault()
   if(!lock(true))return toast('음성 인식이나 상담을 마친 후 적용하세요.')
   const x=d.prompts[index],answer=area.value.trim(),method=area.dataset.spoken?'음성':'텍스트'
   const controls=[button,voice,...form.elements]
   controls.forEach(el=>el.disabled=true)
   let applied=false
   try{
    note.textContent='답변 근거를 확인하고 있습니다…'
    const saved=await api(x.ref?'expected-answer':'studio-answer',x.ref?{ref:x.ref,answer,method}:{topic:x.topic,answer,method})
    applied=true
    if(!panel.isConnected)return
    note.textContent='저장 완료 · 재시험 준비 중…'
    await rebuild('답변을 적용했습니다. 같은 질문으로 다시 시험합니다.',saved.check,{base,plan:d.plan,signature:d.signature})
   }catch(err){note.textContent=applied?'답변은 저장됐습니다. 새로고침 후 리허설을 실행하세요.':err.message}
   finally{lock(false);controls.forEach(el=>el.disabled=false)}
  }
 }
 async function run(prev){
  if(!lock(true))return toast('진행 중인 상담을 마치고 다시 시도해 주세요.')
  button.disabled=voice.disabled=true
  out.textContent=prev?'답변 적용 완료 · 같은 질문으로 재시험 중…':voice.checked?'고객 음성을 합성하고 세 유형의 답변을 확인하고 있습니다…':'정책과 상담 답변을 비교하고 있습니다…'
  try{
   const d=await api('rehearsal',prev?{plan:prev.plan,signature:prev.signature,
    clips:Object.fromEntries(prev.base.rows.flatMap((r,i)=>r.input?[[i,r.input]]:[]))}:{voice:voice.checked})
   if(!panel.isConnected)return
   out.innerHTML=result(d,compare(prev?.base,d),questionnaire(d),prev?.base)
   out.scrollTop=0
   bind(d,prev?.base||d)
   $('trialSteps')?.dispatchEvent(new Event('update'))
   const edit=out.querySelector('.rhEdit')
   if(edit)edit.onclick=()=>$('guidePanel').scrollIntoView({block:'center'})
  }catch(e){
   out.textContent=(prev?'답변은 저장됐습니다. ':'')+e.message
   if(prev&&e.status!==409){
    const again=document.createElement('button')
    again.textContent='같은 질문으로 재시도'
    again.onclick=()=>run(prev)
    out.append(again)
   }
  }finally{lock(false);button.disabled=false;voice.disabled=offline;button.textContent='새 리허설'}
 }
 button.onclick=()=>{
  if(voice.checked&&!confirm('음성 리허설 결과는 개통 관리에 반영되며 실패하면 운영 중인 상담이 중지될 수 있습니다. 진행할까요?'))return
  run(null)
 }
 if(retry&&!(offline&&retry.plan.voice)){
  voice.checked=retry.plan.voice
  panel.scrollIntoView({block:'center'})
  run(retry)
 }
}
