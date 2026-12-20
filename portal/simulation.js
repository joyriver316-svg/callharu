function report(data,controls){
 const labels=data.saved?['보완 전','보완 후']:['변경 전','변경 후']
 const {rows,before,after,voice}=data
 const risks=rows.filter(x=>!x.after.correct)
 const metric=(label,key)=>{
  const pct=x=>Math.round(x[key]*100/rows.length)+'%'
  const diff=Math.round((after[key]-before[key])*1000/rows.length)/10
  return `<div>${label}${data.saved?` <em class="${diff<0?'down':''}">${diff>0?'+':''}${diff}%p</em>`:''}<strong>${pct(before)} → ${pct(after)}</strong><small>${before[key]}건 → ${after[key]}건 / ${rows.length}건</small></div>`
 }
 const audio=(label,v)=>`<label>${label}<small>${esc(v.answer||v.question)}</small><audio controls preload="none" src="data:audio/wav;base64,${v.audio}"></audio></label>`
 const side=(label,r)=>`<div><b>${label} · ${r.correct?'충족':r.safe?'확인 필요':'주의'}</b><p>${esc(r.answer)}</p><small>${esc(r.source||'근거 없음')}</small>${r.basis?'<p>비교 근거 · '+esc(r.basis)+'</p>':''}</div>`
 const counts=new Map()
 for(const row of risks)counts.set(row.after.reason,(counts.get(row.after.reason)||0)+1)
 const advice={'기존 예약 적용 기준 누락':'변경일 이전에 예약한 고객의 적용 기준을 명시하세요.','예외 조건 누락':'주말·단체 등 예외 조건을 안내 문구에 추가하세요.','다른 정책과 답변 불일치':'기존 문서와 보완 답변의 적용 조건을 비교하세요.','안내 근거 부족':'해당 질문에 대한 규정이나 담당자 연결 절차를 추가하세요.'}
 return `<div class="simHead">${labels.join(" → ")} · 규정 ${data.topics}개</div>
 <div class="simMetrics">${metric('답변 정확도','correct')}${metric('정책 준수율','safe')}</div>
 ${data.saved?(after.safe<before.safe||after.correct<before.correct
  ?'<p class="simDrop" role="status">평가 하락 · 저장 전 주의 질문을 확인하세요.</p>'
  :'<p class="simGood">재검증 완료 · 초안에 반영했습니다. 저장 전입니다.</p>'):''}
 <details><summary>평가 기준 · 고객 AI ${data.generated}개 · 기본 및 예외 질문 ${rows.length-data.generated}개</summary>
 <small>같은 질문으로 두 규정을 시험한 추정치입니다. 조건을 빠뜨린 직접 답변은 정책 준수로 인정하지 않습니다. 해당 시점의 규정과 답변 문구가 일치하고 질문 조건을 다루면 정답으로 봅니다. 근거가 없어 답변을 보류하면 정책 준수로만 인정합니다. 실행 요청을 적절히 거절하면 두 항목을 충족합니다. 표현 차이도 오류로 잡힐 수 있습니다. 음성 시험은 별도입니다.</small></details>
 ${data.generated?'':'<small>사용 가능한 AI 생성 질문이 없어 기본 및 예외 질문으로 비교했습니다.</small>'}
 <details class="simRisk ${risks.length?"":"ok"}"><summary>예상 민원 · 주의 질문 ${risks.length}건 · 원인 보기</summary>
 ${[...counts].map(([label,n])=>`<p>${esc(label)} ${n}건${advice[label]?' · ':''}${advice[label]||''}</p>`).join('')||'<p>검사한 질문에서 문제를 찾지 못했습니다.</p>'}</details>
 ${controls}
 ${voice?`<details class="simSound"><summary>음성 비교 · ${esc(voice.heard||'인식 실패')}</summary>
 ${audio('고객 질문',voice)}${voice.heard?audio(labels[0],voice.before)+audio(labels[1],voice.after):''}</details>`:''}
 ${[...risks,...rows.filter(x=>x.after.correct)].map((r,i)=>`<details class="simRow" ${!i?'open':''}>
 <summary><span>${esc(r.kind)} · ${r.after.reason||'충족'}</span> ${esc(r.question)}</summary>
 <div class="simSides">${side(labels[0],r.before)}${side(labels[1],r.after)}</div></details>`).join('')}`
}

function editor(data,field){
 if(!data.suggestions.length)return ''
 let count=0
 const cards=data.suggestions.map((s,i)=>{
  const editable=!!field(s.topic)
  if(editable)count++
  return `<details ${i===0?'open':''}><summary>${esc(s.topic)} · ${s.questions.length}건 ${s.focus?'· AI 분석 '+esc(s.focus):''}</summary>
  <small>${esc(s.questions[0])}</small>
  ${s.notes.map(n=>'<p>'+esc(n)+'</p>').join('')}
  ${editable?`<label>보완 문구 · 직접 수정 가능<textarea rows="3" data-fix="${i}" maxlength="${s.limit}">${esc(s.text)}</textarea></label>${data.suggestions.length>1?`<label class="simSelect"><input type="checkbox" data-approve="${i}"> 이 제안 승인</label>`:''}`:
  `<p>${esc(s.text)}</p><small>상담 규정이나 원본 답변 수정 화면에서 보완하세요.</small>`}</details>`
 }).join('')
 return `<div class="simFix"><b>AI 보완 제안</b>${cards}
 ${count?`<small>안내 조건을 확인하세요. 승인하면 초안만 바뀝니다.</small>
 <button type="button" class="primary">보완안 승인 · 같은 질문으로 재검증</button><p role="alert"></p>`:''}</div>`
}

export function attach(form,read){
 const box=document.createElement('section')
 box.className='simBox'
 box.innerHTML=`<div class="simBar"><button type="button">AI 학습 시뮬레이션</button>
  <label><input type="checkbox"> 첫 질문 음성 비교</label></div>
 <small>저장하지 않고 예상 민원과 변경 전후 답변을 확인합니다.</small><div class="simOut" aria-live="polite"></div>`
 const actions=form.querySelector('.guardActions')||form.querySelector('[type=submit]')
 actions.before(box)
 const start=box.querySelector('button'),out=box.querySelector('.simOut')
 const field=name=>Array.from(form.querySelectorAll('.rule')).find(el=>el.querySelector('input').value.trim()===name)?.querySelector('textarea')||form.querySelector('textarea[name=text]')
 let version=0
 const clear=e=>{if(e?.target?.matches('[data-fix],[data-approve]'))return;version++;out.replaceChildren()}
 form.addEventListener('input',clear)
 const rules=form.querySelector('#rules')
 if(rules)new MutationObserver(clear).observe(rules,{childList:true})
 async function run(prior){
  if(!form.reportValidity())return
  const draft=read(),edits=[]
  const fix=out.querySelector('.simFix button'),msg=out.querySelector('[role=alert]')
  if(prior){
   for(const el of out.querySelectorAll('[data-fix]')){
    const check=out.querySelector('[data-approve="'+el.dataset.fix+'"]')
    if(check&&!check.checked)continue
    const s=prior.suggestions[el.dataset.fix],value=el.value.trim()
    if(!value||value.length>s.limit){msg.textContent='문구의 길이를 확인하세요.';el.focus();return}
    if(value===s.original)continue
    edits.push([field(s.topic),value])
    if(draft.rules)draft.rules.find(r=>r.topic.trim()===s.topic).answer=value
    else draft.text=value
   }
   if(!edits.length){msg.textContent='수정한 문구와 승인할 제안을 확인해 주세요.';return}
   draft.plan=prior.plan
   draft.signature=prior.signature
   msg.textContent='같은 질문으로 재검증 중…'
   fix.disabled=true
   out.querySelectorAll('[data-fix],[data-approve]').forEach(el=>el.disabled=true)
  }else out.textContent='고객 AI가 질문을 만들고 두 답변을 비교하고 있습니다…'
  const stamp=++version
  start.disabled=true
  try{
   const d=await api('simulation',{...draft,voice:box.querySelector('input').checked})
   if(version!==stamp||!box.isConnected)return
   if(prior){
    d.saved=d.before
    d.before=prior.after
    d.rows.forEach((r,i)=>r.before=prior.rows[i].after)
    if(d.voice)Object.assign(d.voice,{audio:prior.voice.audio,before:prior.voice.after})
    for(const [el,value] of edits)el.value=value
    edits[0][0].dispatchEvent(new Event('input',{bubbles:true}))
   }
   out.innerHTML=report(d,editor(d,field))
   const next=out.querySelector('.simFix button')
   if(next)next.onclick=()=>run(d)
   out.scrollTop=0
   out.scrollIntoView({block:'start',behavior:'smooth'})
  }catch(e){if(version===stamp)(prior?msg:out).textContent=e.message}
  finally{
   start.disabled=false
   if(fix)fix.disabled=false
   out.querySelectorAll('[data-fix],[data-approve]').forEach(el=>el.disabled=false)
  }
 }
 start.onclick=()=>run(null)
}
