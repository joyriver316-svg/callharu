'use strict'
export function studio(body,p,docs,target=null){
 const facts=docs.flatMap(d=>d.facts)
 const ready=facts.length||p.rules.length
 const labels=[...new Set([...facts.map(f=>f.subject),...p.rules.map(r=>r[0])])].slice(0,5)
 const modeBtn=(mode,label)=>`<button type="button" data-mode="${mode}">${label}</button>`
 body.innerHTML=`<div id="studio">
 <section id="guidePanel" class="launchCheck">
  <div id="launchScore" role="status">AI 정책 완성도 점검 중…</div>
  <div id="guideQueue"><small>업종별로 빠진 정책을 찾고 있습니다.</small></div>
 <div id="rehearsal"></div>
 </section>
 <section class="card stack knowledge">
  <div class="between"><h2>상담 지식 등록</h2><span class="tag">자료 ${docs.filter(d=>d.kind!=='보완').length} / 30</span></div>

  <div class="studioModes">${modeBtn('문서','문서 업로드')}${modeBtn('텍스트','직접 입력')}${modeBtn('음성','음성 입력')}</div>
  <form class="stack tight" id="knowledgeForm">
   <div id="studioEntry"></div>
   <small>고객에게 공개할 정보만 등록하세요. 개인정보는 제외해 주세요.</small>
   ${submit('등록하고 바로 적용')}
  </form>
  <div class="between"><h3>등록한 자료</h3><small>${labels.length?new Set(facts.map(f=>f.subject)).size:0}개 개념 · ${facts.length}개 관계</small></div>
  <div id="docList">${docs.map((d,i)=>`<details><summary>${esc(d.name)} <small>${d.facts.length}건</small></summary>
   <div class="between"><small>${esc(d.kind)} · ${stamp(d.created)}</small><button data-remove="${d.id}">삭제</button></div>
   <div class="facts" data-index="${i}"></div></details>`).join('')||'<p>자료를 등록하면 상담 지식과 출처가 여기에 표시됩니다.</p>'}</div>
  <button data-view="상담 규정">목소리 설정 · 자주 묻는 질문 ${p.rules.length}개</button>
 </section>
 <section class="card stack practice">
  <div class="between"><h2>상담 테스트</h2><span class="tag">${ready?'사용 가능':'자료 등록 전'}</span></div>
  <div class="studioModes"><button id="chatMode" aria-pressed="true">채팅</button><button id="voiceMode" aria-pressed="false">음성</button></div>
  <div id="output" aria-live="polite"><div class="reply">${ready?'안녕하세요. '+esc(p.shop)+'입니다. 무엇을 도와드릴까요?':'자료를 등록하면 바로 질문할 수 있어요. 가격표나 영업시간부터 시작해 보세요.'}</div></div>
  <div id="chips">${labels.map(t=>'<button>'+esc(t)+'</button>').join('')}</div>
  <form id="studioAsk"><input aria-label="상담 질문" id="question" maxlength="160" required placeholder="예) 월요일에도 영업하나요?"><button id="mic" type="button" aria-label="마이크로 질문">${svg('mic')}</button><button class="primary">전송</button></form>
  <small id="studioState" role="status">마이크로 질문하면 음성으로 답합니다. 질문과 답변은 30일간 보관합니다.</small>
  ${docs.some(d=>d.kind==='문서')?'<div id="expectedPanel"><small role="status">문서로 예상 고객 질문을 만들고 있어요…</small></div>':''}
  <details id="recentBox"><summary>최근 상담</summary><div id="recent">${historyList(me.rows.slice(0,4))}</div></details>
 </section></div>`
 const entry=$('studioEntry'),box=$('studio'),record=$('mic'),out=$('output'),state=$('studioState')
 let mode,voice=false,busy=false,draft='',source=''
 const prompt='영업시간은 오전 10시부터 오후 8시까지입니다.\n매주 월요일은 휴무입니다.\n남성 커트는 2만 원입니다.'
 function choose(next){
  if(busy)return
  if($('material')){draft=$('material').value;source=$('sourceName').value}
  mode=next
  box.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode))
  entry.innerHTML=mode==='문서'?`<label class="upload">${svg('note')}<b>정책 문서 또는 가격표 선택</b>
   <small>PDF · DOCX · XLSX / 12MB 이하 · 스캔 이미지 제외</small>
   <span id="fileLabel">파일 찾아보기</span><input required type="file" accept=".pdf,.xlsx,.docx" id="policyFile"></label>`:
   `<div class="stack tight"><input id="sourceName" maxlength="100" placeholder="자료 이름 (선택)" aria-label="자료 이름">
   ${mode==='음성'?'<button id="dictate" type="button">● 말로 등록하기 · 한 번에 12초</button><small id="dictationState" role="status">인식된 내용을 확인하고 수정하세요. 여러 번 이어서 말할 수 있어요.</small>':''}
   <textarea required id="material" aria-label="상담 내용" maxlength="20000" rows="5" placeholder="${prompt}"></textarea></div>`
  if($('policyFile'))$('policyFile').onchange=e=>$('fileLabel').textContent=e.target.files[0]?.name||'파일 찾아보기'
  if($('material')){$('material').value=draft;$('sourceName').value=source}
  if($('dictate'))$('dictate').onclick=()=>listen($('dictate'),true)
  $('knowledgeForm').querySelector('.error').textContent=''
 }
 box.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>choose(b.dataset.mode))
 choose('문서')
 box.querySelectorAll('#docList details').forEach(el=>el.ontoggle=()=>{
  const list=el.querySelector('.facts')
  if(!el.open||list.childElementCount)return
  list.innerHTML=docs[list.dataset.index].facts.map(f=>`<article><b>${esc(f.subject)}</b> <em>${esc(f.predicate)}</em> ${esc(f.object)}
  <small>${esc(f.place)}${f.aliases.length?' · 관련 표현 '+esc(f.aliases.join(', ')):''}</small></article>`).join('')
 })
 async function rebuild(msg,check,retry){
  await refreshMe()
  if(!box.isConnected)return
  const score=$('prepPercent')?.textContent.replace('%','')
  const previous=$('launchPercent')?.textContent.replace('%','')
  business('홈',retry||check?{launchAudit:check,retry}:null)
  if(previous && $('launchScore'))$('launchScore').dataset.previous=previous
  if(score && $('expectedPanel'))$('expectedPanel').dataset.previous=score
  if(msg)toast(msg)
 }
 box.querySelectorAll('[data-remove]').forEach(b=>b.onclick=async()=>{
  if(!busy&&confirm('이 자료와 연결된 상담 지식을 삭제할까요?')){
   try{await api('knowledge/'+b.dataset.remove,{});await rebuild('삭제했습니다.')}catch(e){toast(e.message)}
  }
 })
 form('knowledgeForm',async()=>{
  if(busy)throw Error('진행 중인 작업이 끝난 후 등록하세요.')
  busy=true
  const btn=$('knowledgeForm').querySelector('[type=submit]')
  btn.textContent='상담 지식 구성 중…'
  try{
   let data={kind:mode}
   if(mode==='문서'){
    const file=$('policyFile').files[0]
    if(!file||file.size>12*1024**2)throw Error('12MB 이하의 문서를 선택하세요.')
    data.name=file.name
    data.file=await new Promise((resolve,reject)=>{
     const reader=new FileReader()
     reader.onload=()=>resolve(reader.result.split(',')[1])
     reader.onerror=()=>reject(Error('파일을 읽을 수 없습니다.'));reader.readAsDataURL(file)
    })
   }else{data.text=$('material').value;data.name=$('sourceName').value.trim()||mode+' 안내 '+(docs.length+1)}
   const result=await api('knowledge',data)
   await rebuild('상담 지식 '+result.count+'건을 적용했습니다.')
   document.querySelector('#studio .practice')?.scrollIntoView({block:'nearest'})
   $('question')?.focus({preventScroll:true})
  }finally{busy=false;btn.textContent='등록하고 바로 적용'}
 })
 function setVoice(v){
  voice=v
  $('chatMode').setAttribute('aria-pressed',!v);$('voiceMode').setAttribute('aria-pressed',v)
  state.textContent=v?'마이크를 누르고 질문하세요. 입력한 질문에도 음성으로 답합니다.':'질문을 입력하거나 마이크를 눌러 주세요.'
 }
 $('chatMode').onclick=()=>setVoice(false);$('voiceMode').onclick=()=>setVoice(true)
 const q=$('question')
 function play(audio){
  cleanup();player=new Audio('data:audio/wav;base64,'+audio)
  player.play().catch(()=>state.textContent='다시 듣기를 눌러 주세요.')
 }
 async function ask(){
  const question=q.value.trim()
  if(busy||!question||!ready)return
  busy=true;cleanup()
  state.textContent=voice?'답변과 음성을 준비하고 있습니다.':'상담 지식을 확인하고 있습니다.'
  const spoken=voice
  try{
   const r=await api('speak',{personal:true,question,chat:!spoken})
   if(!box.isConnected)return
   const turn=document.createElement('div')
   turn.innerHTML=`<div class="query">${esc(question)}</div><div class="reply">${esc(r.answer)}
    <small>${r.review?'확인 필요':'근거'} · ${esc(r.source||r.topic)}</small><button>▷ ${r.audio?'다시 듣기':'답변 듣기'}</button></div>`
   turn.querySelector('button').onclick=async e=>{
    const b=e.currentTarget;b.disabled=true
    try{if(!r.audio)r.audio=(await api('read-trial',{id:r.id})).audio
     if(box.isConnected)play(r.audio)
    }catch(e){state.textContent=e.message}finally{b.disabled=false}
   }
   out.append(turn);out.scrollTop=out.scrollHeight;q.value=''
   state.textContent='다음 질문을 입력하거나 말해 주세요.'
   if(r.audio)play(r.audio)
   await refreshMe()
   $('trialSteps')?.dispatchEvent(new Event('update'))
  }catch(e){state.textContent=e.message}finally{busy=false}
 }
 let audit,documentItems=docs.some(d=>d.kind==='문서')?null:[],answerDocument
 function updateCheck(){
  if(!box.isConnected||!audit)return
  const panel=$('launchScore')
  const rehearsal=$('rehearsal')
  if(documentItems!==null&&!rehearsal.hasChildNodes()){
   import('/portal/rehearsal.js').then(m=>m.mount(rehearsal,on=>{
    if(on&&busy)return false
    busy=on
    return true
   },{listen,rebuild,retry:target?.retry})).catch(()=>{rehearsal.textContent='리허설을 불러올 수 없습니다. 새로고침해 주세요.'})
  }
  const {items,total,passed}=audit
  const waiting=documentItems===null
  const list=documentItems||[],open=list.filter(x=>x.review)
  const size=total+list.length,done=size-items.length-open.length
  const pct=done===size?100:Math.min(99,Math.round(100*done/size))
  const delta=pct-Number(panel.dataset.previous)
  const change=delta&&!waiting?`<span class="scoreDiff">${delta>0?'+':''}${delta}%p</span>`:''
  panel.innerHTML=`<div class="between"><b>AI 정책 완성도 점검</b><small>${esc(p.sector)}</small></div>
   <div class="launchLine">상담 준비도 ${change}<strong id="launchPercent">${waiting?'점검 중':pct+'%'}</strong></div>
   <progress aria-label="통합 상담 준비도" max="${size}" value="${done}"></progress>
   <small>업종 기본 ${passed.length}/${total} · 문서 질문 ${waiting?'분석 중':list.length?(list.length-open.length)+'/'+list.length:docs.some(d=>d.kind==='문서')?'질문 없음':'등록 전'}</small>
   <small>${waiting?'문서 분석 후 최종 비율을 표시합니다.':done===size?'점검 완료 · 실제 음성으로 확인하세요.':`답변 가능 ${done}개 · 보완 필요 ${size-done}개`}</small>
   ${open.length?'<button type="button" id="launchDoc">문서 질문 보완 · '+open.length+'개</button>':''}
   <details><summary>점검 기준과 확인한 답변</summary><small>업종별 대표 문의와 문서 예상 질문 중 근거가 있는 답변을 찾은 비율입니다. 실제 통화 정확도는 음성 검증에서 확인하세요.</small>
   ${passed.map(x=>`<p><b>${esc(x.topic)}</b> ${esc(x.answer)}<br><small>${esc(x.source)}</small></p>`).join('')}</details>`
  if(open.length)$('launchDoc').onclick=()=>busy?toast('상담이 끝난 후 다시 시도하세요.'):answerDocument(open[0])
 }
 async function guide(){
  const panel=$('guideQueue')
  if(!panel)return
  try{
   audit=await (target?.launchAudit||api('studio-guide',{}))
   if(!panel.isConnected)return
   const {items,model}=audit
   updateCheck()
   panel.innerHTML=''
   if(!items.length){
    panel.insertAdjacentHTML('beforeend','<small>기본 항목을 모두 확인했습니다. 상담 테스트에서 답변을 확인하세요.</small>')
    return
   }
   panel.insertAdjacentHTML('beforeend',`<form id="guideForm" class="stack tight">
    <div class="between"><select id="guideTopic" aria-label="보완할 항목">${items.map(x=>'<option>'+esc(x.topic)+'</option>').join('')}</select>
    <small id="gapReason"></small></div>
    <label id="guideQuestion" for="guideAnswer"></label>
    <textarea id="guideAnswer" rows="2" maxlength="250" required placeholder="상담사가 안내할 답변을 입력하거나 말해 주세요."></textarea>
    <button id="fixExisting" type="button" hidden>학습 이력에서 수정</button>
    <div id="guideReview" hidden></div><small id="guideHint" role="status"></small><div class="error" role="alert"></div>
    <div class="guideActions"><button type="button" id="guideNext" ${items.length<2?'hidden':''}>다음 질문</button>
    <button type="button" id="guideMic">${svg('mic')} 말하기</button><button type="submit" class="primary">답변 적용</button></div>
   </form>`)
   const choice=$('guideTopic'),answer=$('guideAnswer'),hint=$('guideHint'),drafts=new Map()
   function compareVoice(){
    const review=$('guideReview'),topic=items[index].topic
    const check={'계약금':/예약\s*금|계악금/,'잔금':/장금/,'체크인':/체크\s*아웃/,'체크아웃':/체크\s*인/,'휴무일':/휴무인/}[topic]
    review.hidden=true
    if(!answer.dataset.spoken||!check||!check.test(answer.value)||answer.value.includes(topic))return
    const suggested=answer.value.replace(check,topic).replace(/여행\s*요금에\s*(?=\d+\s*%)/,'여행 요금의 ')
    review.hidden=false
    review.innerHTML='<b>질문과 다른 용어가 들렸어요.</b><div>수정안 · '+esc(suggested)+'</div><button type="button" id="useSuggestion">수정안 사용</button> <button type="button" id="keepSpoken">원문 유지</button>'
    $('useSuggestion').onclick=()=>{answer.value=suggested;review.hidden=true;hint.textContent='수정한 답변을 확인하고 적용하세요.'}
    $('keepSpoken').onclick=()=>{review.hidden=true;hint.textContent='인식된 문장을 그대로 사용합니다.'}
   }
   answer.oninput=compareVoice
   let index=0
   function change(n,initial=false){
    if(busy&&!initial){choice.selectedIndex=index;return}
    drafts.set(index,{value:answer.value,spoken:answer.dataset.spoken})
    index=n;choice.selectedIndex=index
    answer.value=drafts.get(n)?.value||''
    answer.dataset.spoken=drafts.get(n)?.spoken||''
    const existing=!!items[n].existing
    $('gapReason').textContent=existing?'저장한 답변을 다시 확인하세요':items[n].partial?'조건 보완 필요':model&&!n?'AI 추천 · 우선 확인':'미등록'
    for(const el of [answer,$('guideMic'),$('guideForm').querySelector('[type=submit]')])el.hidden=el.disabled=existing
    $('fixExisting').hidden=!existing
    $('guideQuestion').textContent=items[n].question
    hint.textContent=''
    compareVoice()
    $('guideForm').querySelector('.error').textContent=''
   }
   $('fixExisting').onclick=()=>business('학습 이력')
   change(0,true)
   choice.onchange=()=>change(choice.selectedIndex)
   $('guideNext').onclick=()=>change((index+1)%items.length)
   $('guideMic').onclick=()=>listen($('guideMic'),true,answer,hint)
   form('guideForm',async()=>{
    if(busy)throw Error('음성 인식이나 상담이 끝난 후 적용하세요.')
    if(!$('guideReview').hidden)throw Error('수정안과 원문 중 하나를 선택해 주세요.')
    busy=true
    const item=items[index]
    try{
     const {check}=await api('studio-answer',{topic:item.topic,answer:answer.value.trim(),method:answer.dataset.spoken?'음성':'텍스트'})
     await rebuild(item.topic+' 답변을 적용했습니다.',check)
     if($('question')){
      $('question').value=item.topic+'에 대해 알려 주세요.'
      $('studioState').textContent='보완한 내용으로 바로 질문해 보세요.'
      $('guidePanel').scrollIntoView({block:'nearest'})
     }
    }finally{busy=false}
   })
  }catch(e){
   if(box.isConnected)$('launchScore').textContent='정책 점검을 완료하지 못했습니다.'
   panel.innerHTML='<small>'+esc(e.message)+'</small><button id="retryGuide">다시 확인</button>'
   panel.querySelector('button').onclick=guide
  }
 }
 guide()
 async function expected(){
  const panel=$('expectedPanel')
  if(!panel)return
  try{
   let result
   do{
    result=await api('expected',{})
    if(!panel.isConnected)return
   }while(result.more)
   const items=result.items
   documentItems=items
   answerDocument=openAnswer
   updateCheck()
   if(!items.length){panel.textContent='문서에서 예상 질문을 만들지 못했습니다. 구체적인 정책을 추가해 주세요.';return}
   const gaps=items.filter(x=>x.review).length
   function row(x,i){
    return `<div class="expRow"><div><small>${esc(x.name)} · ${esc(x.aspect)}</small>
     <strong>${esc(x.question)}</strong>${x.review?'':'<span>'+esc(x.answer)+'</span>'}</div>
     <button data-index="${i}" data-aspect="${esc(x.aspect)}" class="${x.review?'primary':''}">${x.review?'답변 추가':'테스트'}</button></div>`
   }
   const count=items.length-gaps
   const percent=gaps?Math.min(99,Math.round(count*100/items.length)):100
   const previous=Number(panel.dataset.previous)
   const gain=percent-previous
   const change=gain>0?'<span class="gain">+'+gain+'%p</span>':''
   const status=gaps?'보완 필요 '+gaps+'개':'모두 답변 가능'
   panel.innerHTML=`<div class="prep" role="status" aria-atomic="true">
     <div class="between"><b>문서 질문 준비도</b><div class="prepScore">${change}<strong id="prepPercent">${percent}%</strong></div></div>
     <progress aria-label="예상 고객 질문 답변 가능 비율" value="${percent}" max="100"></progress>
     <div class="between"><small>예상 고객 질문 ${items.length}개 중 ${count}개 답변 가능</small><small class="prepStatus">${status}</small></div>
    </div>
    ${row(items[0],0)}${items.length>1?'<details><summary>다른 질문 '+(items.length-1)+'개 보기</summary>'+items.slice(1).map((x,i)=>row(x,i+1)).join('')+'</details>':''}`
   panel.querySelectorAll('button').forEach(b=>b.onclick=()=>{
    if(busy)return toast('진행 중인 상담이 끝나면 다시 시도해 주세요.')
    const x=items[b.dataset.index]
    if(!x.review){q.value=x.question;ask();out.scrollIntoView({block:'nearest'});return}
    openAnswer(x)
   })
   function openAnswer(x,variant=''){
    show('상담 답변 보완',`<form id="expForm" class="stack">
     <small>${esc(x.name)} · ${esc(x.place)}</small><b>${esc(variant||x.question)}</b>
     <label>고객에게 어떻게 안내할까요?<textarea id="expAnswer" rows="3" maxlength="250" required placeholder="고객에게 들려줄 문장으로 알려 주세요."></textarea></label>
     <small role="status" id="expHint">원본은 유지되고 답변은 별도의 상담 지식으로 저장됩니다.</small>
     <div class="error" role="alert"></div><div class="expActions"><button type="button" id="expMic">${svg('mic')} 말하기</button><button class="primary" type="submit">답변 적용</button></div>
    </form>`)
    const area=$('expAnswer'),mic=$('expMic')
    mic.onclick=()=>listen(mic,true,area,$('expHint'))
    modal.addEventListener('close',()=>{
     if(mic.classList.contains('recording')){if(stopMic)stopMic(true);busy=false}
     mic.remove()
    },{once:true})
    form('expForm',async()=>{
     if(busy)throw Error('음성 인식이 끝난 후 적용하세요.')
     await api('expected-answer',{ref:x.ref,variant,answer:area.value.trim(),method:area.dataset.spoken?'음성':'텍스트'})
     modal.close()
     await rebuild()
     if($('question')){
      $('question').value=variant||x.question
      $('studioState').textContent='답변을 적용했습니다. 전송을 눌러 확인해 보세요.'
      $('guidePanel').scrollIntoView({block:'nearest'})
     }
    })
   }
   panel.insertAdjacentHTML('beforeend',`<div id="practiceBox">
     <div class="between"><b>실전 검증 · 자동 개선</b><button id="runPractice">음성 검증 시작</button></div>
     <select id="practiceChoice" aria-label="검증할 질문">${items.length>1?'<option value="-1">목록 첫 '+Math.min(3,items.length)+'개 질문 검증</option>':''}${items.map((x,i)=>'<option value="'+i+'">'+esc(x.question)+'</option>').join('')}</select>
     <small id="practiceNote" role="status">두 목소리로 질문하고 같은 녹음으로 개선 전후를 비교합니다.</small>
     <div id="practiceScores"></div><div id="practiceTurns"></div>
   </div>`)
   const run=$('runPractice'),choice=$('practiceChoice'),note=$('practiceNote'),scores=$('practiceScores'),turns=$('practiceTurns')
   let running=false,cancel=false
   run.onclick=async()=>{
    if(running){cancel=true;run.disabled=true;note.textContent='현재 질문을 마친 뒤 중지합니다.';return}
    if(busy)return toast('진행 중인 상담을 마친 후 시작해 주세요.')
    const batch=choice.value==='-1'?items.slice(0,3):[items[Number(choice.value)]]
    running=busy=true;cancel=false;choice.disabled=true;cleanup()
    run.textContent='중지';scores.replaceChildren();turns.replaceChildren()
    let total=0,correct=0,checked=0,safe=0,improved=0
    const prev={correct:0,checked:0,safe:0}
    const rate=(n,d)=>d?Math.round(n/d*100)+'%':'—'
    try{
     for(const x of batch){
      if(!box.isConnected||cancel)break
      note.textContent=(total/2+1)+' / '+batch.length+' · '+x.question+' 음성 비교 중…'
      const {reference,turns:rows}=await api('practice',{ref:x.ref})
      if(!box.isConnected)return
      for(const t of rows){
       const old=t.before
       prev.correct+=Number(old.correct)
       if(old.compliant!==null){prev.checked++;prev.safe+=Number(old.compliant)}
       if(t.changes.length)improved++
       total++;correct+=Number(t.correct)
       if(t.compliant!==null){checked++;safe+=Number(t.compliant)}
       const d=document.createElement('details')
       d.innerHTML=`<summary><span class="${t.correct?'pass':'needsReview'}">${t.changes.length?'개선 적용':esc(t.reason)}</span> ${esc(t.question)}</summary>
        ${t.changes.length?'<div class="learned">'+t.changes.map(esc).join('<br>')+'</div>':''}
        <small>개선 전 · ${esc(old.reason)}</small><div>${esc(old.heard||'인식 실패')}<br>${esc(old.answer||'답변 없음')}</div>
        <small>개선 후 · ${t.model?'AI 변형':'기본 변형'} · 인식한 질문</small><div>${esc(t.heard||'인식 실패')}</div>
        <small>상담 답변</small><div>${esc(t.answer||'답변 없음')}</div>
        <small>기준 답변 · ${esc(reference.source||x.name)}</small><div>${esc(reference.answer)}</div>
        <div class="buttons"><button>질문 듣기</button>${t.audio?'<button>개선 후 듣기</button>':''}${old.audio?'<button data-old>개선 전 듣기</button>':''}</div>`
       d.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>play(i?b.hasAttribute('data-old')?old.audio:t.audio:t.voice))
       if(!t.correct && (reference.review||t.compliant!==null)){
        const fix=document.createElement('button')
        fix.textContent=reference.review?'답변 추가':'답변 바로잡기'
        fix.onclick=()=>{if(!busy)openAnswer(x,reference.review?'':t.heard)}
        d.querySelector('.buttons').append(fix)
        if(!turns.querySelector('[open]'))d.open=true
       }
       turns.append(d)
      }
      const metric=(label,old,n,oldD,d)=>`<span>${label}<strong>${rate(old,oldD)} → ${rate(n,d)}</strong><small>${old}/${oldD} → ${n}/${d}건</small></span>`
      scores.innerHTML=metric('답변 정확도',prev.correct,correct,total,total)+metric('정책 준수율',prev.safe,safe,prev.checked,checked)
     }
     note.textContent=(cancel?'중지 · ':'')+total+'회 비교 · '+improved+'건 자동 보완 · 인식 오류 '+(total-prev.checked)+' → '+(total-checked)+'건. 인식 오류는 준수율에서 제외하며 답변 보류는 준수로 봅니다.'
    }catch(e){note.textContent=e.message}
    finally{running=busy=false;choice.disabled=run.disabled=false;run.textContent='다시 검증'}
   }
   if(target&&!target.launchAudit&&!target.retry){
    const index=items.findIndex(x=>x.ref===target.ref)
    if(index>=0)choice.value=String(index)
    $('practiceBox').scrollIntoView({block:'center'})
    if(index>=0 && items[index].review && target.fill)openAnswer(items[index])
    else if(target.ref && index<0)toast('질문이 변경되었습니다. 다시 선택해 주세요.')
    else run.focus({preventScroll:true})
   }
  }catch(e){
   if(box.isConnected&&documentItems===null)$('launchScore').textContent='문서 질문 점검을 마치지 못했습니다. 문서 질문에서 다시 확인해 주세요.'
   panel.innerHTML='<small>'+esc(e.message)+'</small> <button>다시 확인</button>'
   panel.querySelector('button').onclick=expected
  }
 }
 expected()
 function listen(button,dictating,field,hint){
  if(stopMic){if(button.classList.contains('recording'))stopMic(false);return}
  if(busy)return
  busy=true;cleanup()
  const note=hint||(dictating?$('dictationState'):state),original=button.innerHTML
  if(!dictating)setVoice(true)
  button.textContent='중지';button.classList.add('recording')
  note.textContent='듣고 있습니다. 말을 마치면 중지를 누르세요.'
  function reset(){busy=false;button.innerHTML=original;button.classList.remove('recording')}
  function fail(err){reset();note.textContent=err.message}
  capture(async pcm=>{
   note.textContent='음성을 인식하고 있습니다.'
   const r=await api('listen',{sector:p.sector,pcm,dictating,personal:true})
   if(!box.isConnected||!button.isConnected)return
   reset()
   if(dictating){
    const area=field||$('material')
    if(field)field.dataset.spoken='yes'
    if(area.value.length+r.text.length+(area.value?1:0)>area.maxLength){note.textContent='입력 한도를 초과합니다. 더 짧게 말해 주세요.';return}
    area.value+=(area.value?'\n':'')+r.text
    if(field)field.dispatchEvent(new Event('input'))
    note.textContent='시간과 금액을 확인한 후 등록하세요.'
   }else{q.value=r.text;await ask()}
  },fail,button).catch(fail)
 }
 record.onclick=()=>listen(record,false)
 $('studioAsk').onsubmit=e=>{e.preventDefault();ask()}
 for(const b of $('chips').children)b.onclick=()=>{if(!busy){q.value=b.textContent+'에 대해 알려 주세요.';ask()}}
 $('studioAsk').querySelectorAll('input,button').forEach(b=>b.disabled=!ready)
}
