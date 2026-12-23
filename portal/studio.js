'use strict'
import {confirmVoice} from './service.js'
// refreshMe replaces the profile after policy edits. Share only within that snapshot.
const guides=new WeakMap()
let guideRetryAt=0
function loadGuide(profile){
 const cached=guides.get(profile)
 if(cached&&cached.until>Date.now())return cached.request
 if(Date.now()<guideRetryAt)return Promise.reject(Object.assign(new Error('점검 대기 중'),{status:429}))
 const entry={until:Infinity}
 entry.request=api('studio-guide',{}).then(result=>{
  entry.until=Date.now()+15000
  return result
 }).catch(error=>{
  if(error.status===429)guideRetryAt=Date.now()+60000
  if(guides.get(profile)===entry)guides.delete(profile)
  throw error
 })
 guides.set(profile,entry)
 return entry.request
}
const narrowStudio=matchMedia('(max-width:960px)')
narrowStudio.addEventListener('change',event=>{
 const panel=document.querySelector('#studio .testTools .suggestions')
 if(panel)panel.open=!event.matches
})

function arrangeStudio(box,page,ready){
 const practice=box.querySelector('.practice')
 const knowledge=box.querySelector('.knowledge')
 const check=$('guidePanel')
 const docPanel=$('expectedPanel')
 if(page==='상담 지식'){
  practice.hidden=true
  const library=document.createElement('section')
  library.className='card stack library'
  const list=$('docList')
  library.append(list.previousElementSibling,list)
  if(docPanel)library.append(docPanel)
  library.insertAdjacentHTML('beforeend','<button class="primary" data-view="상담 테스트">상담 테스트로 이동 →</button>')
  box.append(library,check)
 }else if(page==='상담 테스트'){
  knowledge.hidden=true
  if(docPanel)knowledge.append(docPanel)
  const tools=document.createElement('aside')
  tools.className='testTools'
  tools.setAttribute('aria-label','상담 도구')
  tools.innerHTML=`<details class="card suggestions" open><summary>추천 질문</summary></details>
   <section class="card evidence"><h3>최근 답변 근거</h3><p id="answerSource" role="status">질문을 보내면 근거 자료와 위치가 표시됩니다.</p>
    <button data-view="상담 지식">자료 관리 →</button></section>
   <div class="card records"></div>`
  const suggestions=tools.querySelector('.suggestions')
  $('question').placeholder='질문을 입력하세요'
  const chips=$('chips')
  suggestions.append(chips)
  suggestions.hidden=!chips.childElementCount
  suggestions.open=!narrowStudio.matches
  tools.querySelector('.records').append($('recentBox'),$('voiceTerms'))
  tools.append(check)
  box.append(practice,tools)
  if(!ready)$('output').insertAdjacentHTML('beforeend','<button class="primary" data-view="상담사 만들기">첫 답변 만들기 →</button> <button data-view="상담 지식">자료 등록하기 →</button>')
 }
}

function suggest(label){
 const examples={'주소':'매장 위치가 어디인가요?', '영업시간':'영업시간이 어떻게 되나요?', '공휴일':'공휴일도 영업하나요?', '휴무일':'쉬는 날은 언제인가요?', '접수 마감':'마지막 접수는 언제인가요?', '주차':'주차할 수 있나요?', '예약 방법':'어떻게 예약하나요?', '예약 변경':'예약 변경은 언제까지 가능한가요?', '할인':'할인 조건이 궁금해요.'}
 if(Object.hasOwn(examples,label))return examples[label]
 if(/커트|펌$|염색$|클리닉$/.test(label))return label.replace(/^(남성|여성|어린이)(커트)$/,'$1 $2')+' 가격은 얼마인가요?'
 return label+' 안내 부탁드려요.'
}

export function studio(body,p,docs,target=null,page='',local=null){
 const facts=docs.flatMap(d=>d.facts)
 const ready=facts.length||p.rules.length||p.bookingAvailable
 if(page==='상담 테스트'&&!ready&&p.bookingAvailable===undefined){
  const waiting=document.createElement('p')
  waiting.textContent='예약 안내를 확인하고 있습니다…'
  body.replaceChildren(waiting)
  const args=Array.from(arguments)
  fetch('/api/store-booking/guidance',{cache:'no-store',headers:{'X-Booking-Session':me.bookingSession}})
   .then(r=>r.ok?r.json():null).catch(()=>null).then(data=>{
    if(!waiting.isConnected)return
    args[1]={...p,bookingAvailable:Boolean(data?.rows.length||me.profile.rules.length)}
    studio(...args)
   })
  return
 }
 const labels=local?local.prompts:docs.some(d=>d.salon)?['커트 가격','영업시간','휴무일','시술 예약','예약 변경','예약 취소','주차','할인']:[...new Set([...docs.flatMap(d=>d.suggestions?.length?d.suggestions:d.facts.map(f=>f.subject)),...p.rules.map(r=>r[0])])].slice(0,8)
 const modeBtn=(mode,label)=>`<button type="button" data-mode="${mode}">${label}</button>`
 body.innerHTML=`<div id="studio">
 <section id="guidePanel" class="launchCheck">
  <div id="launchScore" role="status">AI 정책 완성도 점검 중…</div>
  <div id="guideQueue"><small>업종별로 빠진 정책을 찾고 있습니다.</small></div>
 <div id="rehearsal"></div>
 </section>
 <section class="card stack knowledge">
  <div class="between"><h2>${p.sector==='미용실'?'추가 상담 자료':'상담 지식 등록'}</h2><span class="tag">등록 자료 ${docs.filter(d=>d.kind!=='보완').length}/30 · 보완 답변 ${docs.filter(d=>d.kind==='보완').length}개</span></div>

  <div class="studioModes">${modeBtn('문서','문서 업로드')}${modeBtn('텍스트','직접 입력')}${modeBtn('음성','음성 입력')}</div>
  <form class="stack tight" id="knowledgeForm">
   <div id="studioEntry"></div>
   <small>고객에게 공개할 정보만 등록하세요. 개인정보는 제외해 주세요.</small>
   <div class="error" id="knowledgeError" role="alert"></div>
   <button class="primary" type="submit">등록하고 바로 적용</button>
  </form>
  <div class="between"><h3>등록한 자료</h3><small>${labels.length?new Set(facts.map(f=>f.subject)).size:0}개 개념 · ${facts.length}개 관계</small></div>
  <div id="docList">${docs.map((d,i)=>`<details><summary>${esc(d.name)} <small>${d.facts.length}건</small></summary>
   <div class="between"><small>${esc(d.kind)} · ${stamp(d.created)}</small>${d.salon?'<button data-view="이전 미용실 자료">이전 자료 관리</button>':'<button data-remove="'+d.id+'">삭제</button>'}</div>
   <div class="facts" data-index="${i}"></div></details>`).join('')||'<p>자료를 등록하면 상담 지식과 출처가 여기에 표시됩니다.</p>'}</div>
  <button data-view="상담 규정">목소리 설정 · 자주 묻는 질문 ${p.rules.length}개</button>
 </section>
 <section class="card stack practice">
  <div class="between testHead"><h2>${svg('mic')} AI 답변 테스트</h2><span class="tag">${ready?'사용 가능':'자료 등록 전'}</span></div>
  <div id="output" aria-live="polite"><div class="reply">${typeof devDesk!=='undefined'&&p.devStyle?.greeting?esc(p.devStyle.greeting):ready?'안녕하세요. '+esc(p.shop)+'입니다. 무엇을 도와드릴까요?':'자료를 등록하면 바로 질문할 수 있어요. 가격표나 영업시간부터 시작해 보세요.'}</div></div>
  <div id="chips">${labels.map(t=>'<button>'+esc(t)+'</button>').join('')}</div>
  <form id="studioAsk"><input aria-label="상담 질문" id="question" maxlength="160" required placeholder="예) 월요일에도 영업하나요?"><button id="mic" type="button" aria-label="마이크로 질문">${svg('mic')}</button><button class="primary">전송</button></form>
  <div class="between testActions"><label><input type="checkbox" id="autoVoice" ${local?'checked':''}> 음성으로 듣기</label>
   ${local?'<button type="button" id="endCall">통화 마치기</button>':''}</div>
  <button hidden type="button" id="goRehearsal" data-view="개통 전 리허설">AI 상담 준비 점검으로 이동 →</button>
  <small id="studioState" role="status">질문과 답변은 30일간 보관합니다.</small>
  ${docs.some(d=>d.kind==='문서')?'<div id="expectedPanel"><small role="status">문서로 예상 고객 질문을 만들고 있어요…</small></div>':''}
  <details id="voiceTerms"><summary>음성 인식 사전 <small id="termCount"></small></summary>
  <p>고객과 테스트 담당자가 서로 다른 녹음에서 같은 표현을 두 번 고치면 이 매장에만 적용합니다. 숫자·금액은 학습하지 않습니다.</p>
  <div id="termList" aria-live="polite"></div></details>
  <details id="recentBox"><summary>최근 상담</summary><div id="recent">${historyList(me.rows.slice(0,4))}</div></details>
 </section></div>`
 const entry=$('studioEntry'),box=$('studio'),record=$('mic'),out=$('output'),state=$('studioState')
 let mode,busy=false,draft='',source='',fileInput
 box.dataset.modePage=page
 arrangeStudio(box,page,ready)
 if(page==='개통 전 리허설'){
  import('./readiness.js').then(m=>{
   if(box.isConnected)m.mount(box,p,me.bookingSession,on=>{
    if(on&&busy)return false
    busy=on
    return true
   })
  }).catch(()=>{if(box.isConnected)toast('준비 점검을 열지 못했습니다. 새로고침해 주세요.')})
 }
 body.draftLabel=p.sector==='미용실'?'추가 상담 자료':'상담 지식'
 body.dirty=()=>Boolean((box.querySelector('#material')?.value??draft)||
  (box.querySelector('#sourceName')?.value??source)||fileInput?.files.length)
 const draftsByTopic=target?.guideDrafts||new Map()
 let forwarding=false
 if(page==='대화형 설정'){
  const materialDirty=body.dirty
  body.draftLabel='대화형 설정'
  body.dirty=()=>materialDirty()||(!forwarding&&draftsByTopic.size>0)
 }
 const prompt='예시 · '+(config.examples[p.sector]?.[1]?.[0]?.[2]||'월요일은 휴무입니다.')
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
   <textarea required id="material" aria-label="상담 내용" maxlength="20000" rows="5" placeholder="${esc(prompt)}"></textarea></div>`
  if($('policyFile')){
   if(fileInput)$('policyFile').replaceWith(fileInput)
   fileInput=$('policyFile')
   const label=$('fileLabel')
   fileInput.onchange=()=>label.textContent=fileInput.files[0]?.name||'파일 찾아보기'
   fileInput.onchange()
  }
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
 async function rebuild(msg,check,retry,destination=view){
  await refreshMe()
  if(!box.isConnected)return
  const score=$('prepPercent')?.textContent.replace('%','')
  const previous=$('launchPercent')?.textContent.replace('%','')
  const next=retry||(check&&view!=='대화형 설정')?'개통 전 리허설':destination
  forwarding=next==='대화형 설정'&&view==='대화형 설정'
  try{
   business(next,forwarding?{launchAudit:check,retry,guideDrafts:draftsByTopic}:retry||check?{launchAudit:check,retry}:null)
  }finally{forwarding=false}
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
   const name=$('sourceName')?.value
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
   }else{data.text=$('material').value;data.name=name.trim()||mode+' 안내 '+(docs.length+1)}
   const result=await api('knowledge',data)
   if(!box.isConnected)return
   if(mode==='문서')fileInput.value=''
   else if($('material').value===data.text&&$('sourceName').value===name){
    $('material').value=draft=''
    $('sourceName').value=source=''
   }
   await rebuild((p.sector==='미용실'?'추가 상담 자료 ':'상담 지식 ')+result.count+'건을 적용했습니다.',null,null,'상담 테스트')
   if(!box.isConnected){
    document.querySelector('#studio .practice')?.scrollIntoView({block:'nearest'})
    $('question')?.focus({preventScroll:true})
   }
  }catch(error){
   if(!box.isConnected)return
   const input=$('material')||$('policyFile')
   input.setAttribute('aria-describedby','knowledgeError')
   // Let the form announce the error before restoring keyboard focus.
   requestAnimationFrame(()=>{
    if(!input.isConnected)return
    input.focus()
    if(document.activeElement!==input)btn.focus()
   })
   throw error
  }finally{busy=false;btn.textContent='등록하고 바로 적용'}
 })
 const autoVoice=$('autoVoice')
 const offline=document.documentElement.dataset.voice==='off'
 autoVoice.disabled=offline||!ready
 if(offline)autoVoice.checked=false
 autoVoice.onchange=()=>{
  if(!autoVoice.checked){
   playbackId++
   player?.pause()
  }
 }
 const q=$('question')
 if(target?.question){
  q.value=target.question
  if(target.send)requestAnimationFrame(()=>{if(box.isConnected)ask()})
  else if(target.fromBuilder){
   state.classList.add('savedHint')
   state.textContent='저장했습니다. 아래 질문을 확인하고 전송을 누르세요.'
   $('studioAsk').before(state)
   q.placeholder='고객처럼 질문해 보세요'
   requestAnimationFrame(()=>{if(q.isConnected&&q.getBoundingClientRect().bottom>innerHeight-82)q.scrollIntoView({block:'center'})})
  }else q.focus({preventScroll:true})
 }
 let playbackId=0
 function play(audio,started,tail=[]){
  if(local){
   cleanup()
   const id=++playbackId
   localSequence(audio,tail,local.audio,()=>box.isConnected&&id===playbackId,started)
    .catch(()=>state.textContent='다시 듣기를 눌러 주세요.')
   return
  }
  cleanup();player=new Audio('data:audio/wav;base64,'+audio)
  if(started)player.addEventListener('playing',started,{once:true})
  player.play().catch(()=>state.textContent='다시 듣기를 눌러 주세요.')
 }
 const dictionary=$('voiceTerms'),list=$('termList'),count=$('termCount')
 let revision=0
 async function loadTerms(change={}){
  const version=++revision
  try{
   const {terms}=await api('voice-terms',change)
   if(!dictionary.isConnected||version!==revision)return
   count.textContent='적용 '+terms.filter(t=>t.active).length+' · 후보 '+terms.filter(t=>t.enabled&&!t.active).length
   list.innerHTML=terms.map(t=>`<div class="termRow"><div><strong>${esc(t.phrase)}</strong>
    <small>${t.active?'적용 중':!t.enabled?'중지':t.samples<2?'한 번 더 확인 필요':'적용 대기'} · ${t.samples}회${t.samples>=20?' 이상':''}</small></div>
    <button type="button" aria-label="${esc(t.phrase)} ${t.enabled?'중지':'재개'}">${t.enabled?'중지':'재개'}</button></div>`).join('')||'<small>아직 수정된 표현이 없습니다.</small>'
   list.querySelectorAll('button').forEach((b,i)=>b.onclick=async()=>{
    b.disabled=true
    await loadTerms({phrase:terms[i].phrase,enabled:!terms[i].enabled})
    list.querySelectorAll('button')[i]?.focus({preventScroll:true})
   })
  }catch(e){if(version===revision){list.textContent=e.message;count.textContent='다시 열어 주세요'}}
 }
 dictionary.ontoggle=()=>{if(dictionary.open)loadTerms()}
 let endedCall=false
 let restartConversation
 if(local){
  box.querySelector('.practice .tag').remove()
  state.textContent=offline?'음성 답변 미연결 · 글로 질문할 수 있어요.':'한 번에 여러 가지를 묻거나 이어서 질문해 보세요.'
  q.placeholder='손님처럼 질문해 보세요'
  q.form.querySelector('.primary').textContent='질문'
  box.querySelector('.records').hidden=true
  $('guidePanel').hidden=true
  const edit=box.querySelector('.evidence button')
  edit.textContent='홈에서 수정 →'
  edit.dataset.view='시작 홈'
  const first=out.firstElementChild.textContent
  const end=$('endCall')
  function greeting(text,label){
   const node=document.createElement('div')
   node.className='reply testGreeting'
   node.innerHTML=`<small>${label}</small><span>${esc(text)}</span><button type="button">▶ 듣기</button>`
   const button=node.querySelector('button')
   button.hidden=offline
   button.onclick=async()=>{
    if(busy||stopMic)return
    const id=++playbackId
    cleanup()
    button.disabled=true
    try{
     const r={answer:text}
     const audio=await local.first(r)
     if(node.isConnected&&id===playbackId)play(audio,null,r.tail)
    }catch(e){if(id===playbackId)state.textContent=e.message}
    finally{button.disabled=false}
   }
   return node
  }
  out.replaceChildren(greeting(first,'첫인사'))
  const restart=document.createElement('button')
  restart.type='button'
  restart.textContent='새 대화'
  restartConversation=()=>{
   playbackId++;cleanup()
   context=''
   endedCall=false
   end.disabled=false
   out.replaceChildren(greeting(first,'첫인사'))
   if($('answerSource'))$('answerSource').textContent='질문을 보내면 답변 근거가 표시됩니다.'
   state.textContent='새 대화를 시작합니다.'
  }
  restart.onclick=()=>{
   if(busy||stopMic)return toast('답변이나 녹음이 끝난 뒤 눌러 주세요.')
   restartConversation()
   q.value=''
   q.focus()
  }
  end.onclick=()=>{
   if(busy||stopMic)return toast('답변이나 녹음이 끝난 뒤 눌러 주세요.')
   playbackId++;cleanup()
   context='';endedCall=true;end.disabled=true;q.value=''
   const last=greeting(local.last||'감사합니다. 좋은 하루 보내세요.','마지막 인사')
   out.append(last);out.scrollTop=out.scrollHeight
   state.textContent='통화를 마쳤습니다. 질문하면 새 대화가 시작됩니다.'
   if(autoVoice.checked)last.querySelector('button').click()
  }
  box.querySelector('.practice .between').append(restart)
 }else loadTerms()
 let context=''
 async function ask(reviewId,fromMic=false,stopWaiting=null,startedAt=0,uncertain=false,recognition=null){
  const question=q.value.trim()
  if(busy||!question||!ready)return
  if(endedCall)restartConversation()
  busy=true;playbackId++;cleanup()
  if(state.classList.contains('savedHint')){
   state.classList.remove('savedHint')
   $('goRehearsal').after(state)
  }
  const spoken=autoVoice.checked
  state.textContent=spoken?'답변과 음성을 준비하고 있습니다.':'상담 지식을 확인하고 있습니다.'
  try{
   const r=local?await local.ask(question,spoken,context,fromMic,uncertain,recognition):await api('speak',{personal:true,question,chat:!spoken,reviewId,context})
   context=r.context||''
   if(!box.isConnected)return
   if(reviewId)loadTerms()
   const turn=document.createElement('div')
   turn.innerHTML=`<div class="query">${esc(r.recognized||question)}</div><div class="reply">${esc(r.answer)}
    <div class="testMeta"><small>${r.review?'확인 필요':'근거'} · ${esc(r.source||r.topic)}</small><button type="button">▶ 듣기</button></div></div>`
   turn.querySelector('button').hidden=offline||r.voiceAvailable===false
   turn.querySelector('button').onclick=async e=>{
    if(busy||stopMic)return
    const b=e.currentTarget;b.disabled=true
    const id=++playbackId
    try{if(!r.audio){
      if(local)state.textContent='음성을 준비하고 있습니다.'
      r.audio=local?await local.first(r):(await api('read-trial',{id:r.id})).audio
      if(local)state.textContent='다음 질문을 입력하거나 말해 주세요.'
     }
     if(box.isConnected&&id===playbackId)play(r.audio,null,r.tail)
    }catch(e){state.textContent=e.message}finally{b.disabled=false}
   }
   if(!local&&typeof devDesk!=='undefined')devDesk.turn(turn,question,r)
   if(local&&r.pending)localReviewButton(turn,r.pending)
   local?.feedback?.(turn,r)
   out.append(turn);out.scrollTop=out.scrollHeight;q.value=''
   if($('answerSource'))$('answerSource').textContent=r.review?'확인 필요 · '+(r.source||r.topic):r.source||r.topic
   state.textContent=r.notice||'다음 질문을 입력하거나 말해 주세요.'
   if(r.audio&&autoVoice.checked){
    stopWaiting?.()
    play(r.audio,local&&startedAt?()=>{
     if(turn.isConnected){
      const ended=performance.now()
      const note=turn.querySelector('small')
      note.append(' · 답변 시작 '+((ended-startedAt)/1000).toFixed(2)+'초')
      if(r.timing){
       const {received,resolved}=r.timing
       const detail=document.createElement('details')
       detail.innerHTML='<summary>음성 응답 시간</summary>'
       const seconds=ms=>(ms/1000).toFixed(2)+'초'
       detail.append('인식 '+seconds(received-startedAt)+' · 답변 검색 '+seconds(resolved-received)+' · 음성 준비 및 재생 시작 '+seconds(ended-resolved))
       note.parentElement.after(detail)
       out.scrollTop=out.scrollHeight
      }
     }
    }:null,r.tail)
    if(!local)$('goRehearsal').hidden=false
   }
   if(local)return
   await refreshMe()
   $('trialSteps')?.dispatchEvent(new Event('update'))
  }catch(e){state.textContent=e.message}finally{stopWaiting?.();busy=false}
 }
 let audit,documentItems=docs.some(d=>d.kind==='문서')?null:[],answerDocument
 function updateCheck(){
  if(!box.isConnected||!audit)return
  const panel=$('launchScore')
  const rehearsal=$('rehearsal')
  if(page==='상담 테스트'){
   const done=audit.passed.length+(documentItems||[]).filter(x=>!x.review).length
   const size=audit.total+(documentItems||[]).length
   const value=documentItems===null||!size?'점검 중':Math.round(100*done/size)+'%'
   panel.innerHTML=`<div class="launchLine">상담 준비도<strong id="launchPercent">${value}</strong></div>
    <button data-view="개통 전 리허설">AI 상담 준비 점검 →</button>`
   return
  }
  if(page!=='상담 지식'&&documentItems!==null&&!rehearsal.hasChildNodes()){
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
  if(page==='개통 전 리허설'){
   box.readiness={topic:items[0]?.topic,linked:passed.filter(r=>r.source?.startsWith('예약 설정')).length,basic:items.length,total,docs:list.length,gaps:open.length,waiting}
   box.dispatchEvent(new Event('audit-ready'))
  }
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
   if(page==='개통 전 리허설')guides.delete(p)
   audit=await (target?.launchAudit||loadGuide(p))
   if(!panel.isConnected)return
   const {items,model}=audit
   updateCheck()
   if(page==='상담 테스트'){
    panel.hidden=true
    return
   }
   panel.innerHTML=''
   if(!items.length){
    panel.innerHTML='<div class="guideFinish"><b>기본 안내 등록 완료</b><small>서비스를 시작하려면 음성 리허설도 통과해야 합니다.</small></div>'
    if(view==='대화형 설정'){
     const button=document.createElement('button')
     button.className='primary'
     button.id='tryVoice'
     button.textContent=offline?'채팅으로 테스트 →':'음성 상담 테스트 →'
     button.onclick=()=>{business('상담 테스트');$(offline?'question':'mic')?.focus({preventScroll:true})}
     panel.firstElementChild.append(button)
    }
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
   const choice=$('guideTopic'),answer=$('guideAnswer'),hint=$('guideHint')
   for(const topic of draftsByTopic.keys())if(!items.some(i=>i.topic===topic))draftsByTopic.delete(topic)
   function rememberDraft(){
    const topic=items[index].topic
    if(answer.value.trim())draftsByTopic.set(topic,{value:answer.value,spoken:answer.dataset.spoken})
    else draftsByTopic.delete(topic)
    for(const [i,option] of Array.from(choice.options).entries()){
     option.label=items[i].topic+(draftsByTopic.has(items[i].topic)?' · 작성 중':'')
    }
   }
   function compareVoice(){
    const review=$('guideReview'),topic=items[index].topic
    const check={'계약금':/예약\s*금|계악금/,'잔금':/장금/,'체크인':/체크\s*아웃/,'체크아웃':/체크\s*인/,'휴무일':/휴무인/}[topic]
    review.hidden=true
    if(!answer.dataset.spoken||!check||!check.test(answer.value)||answer.value.includes(topic))return
    const suggested=answer.value.replace(check,topic).replace(/여행\s*요금에\s*(?=\d+\s*%)/,'여행 요금의 ')
    review.hidden=false
    review.innerHTML='<b>질문과 다른 용어가 들렸어요.</b><div>수정안 · '+esc(suggested)+'</div><button type="button" id="useSuggestion">수정안 사용</button> <button type="button" id="keepSpoken">원문 유지</button>'
    $('useSuggestion').onclick=()=>{answer.value=suggested;rememberDraft();review.hidden=true;hint.textContent='수정한 답변을 확인하고 적용하세요.'}
    $('keepSpoken').onclick=()=>{review.hidden=true;hint.textContent='인식된 문장을 그대로 사용합니다.'}
   }
   answer.oninput=()=>{rememberDraft();compareVoice()}
   let index=0
   function change(n,initial=false){
    if(busy&&!initial){choice.selectedIndex=index;return}
    if(!initial)rememberDraft()
    index=n;choice.selectedIndex=index
    const restored=draftsByTopic.get(items[n].topic)
    answer.value=restored?.value||''
    answer.dataset.spoken=restored?.spoken||''
    rememberDraft()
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
   change(Math.max(0,items.findIndex(x=>draftsByTopic.has(x.topic))),true)
   choice.onchange=()=>change(choice.selectedIndex)
   $('guideNext').onclick=()=>change((index+1)%items.length)
   $('guideMic').onclick=()=>listen($('guideMic'),true,answer,hint)
   form('guideForm',async()=>{
    if(busy)throw Error('음성 인식이나 상담이 끝난 후 적용하세요.')
    if(!$('guideReview').hidden)throw Error('수정안과 원문 중 하나를 선택해 주세요.')
    busy=true
    const item=items[index]
    answer.readOnly=true
    try{
     const {check}=await api('studio-answer',{topic:item.topic,answer:answer.value.trim(),method:answer.dataset.spoken?'음성':'텍스트'})
     draftsByTopic.delete(item.topic)
     await rebuild(item.topic+' 답변을 적용했습니다.',check)
     if($('question')){
      $('question').value=item.topic+'에 대해 알려 주세요.'
      $('studioState').textContent='보완한 내용으로 바로 질문해 보세요.'
      $('guidePanel').scrollIntoView({block:'nearest'})
     }
    }finally{busy=false;answer.readOnly=false}
   })
  }catch(e){
   if(!panel.isConnected)return
   $('launchScore').textContent='정책 점검을 완료하지 못했습니다.'
   if(e.status===429){
    panel.innerHTML='<small role="status"></small><button id="retryGuide" disabled>다시 확인</button>'
    const retry=panel.querySelector('button')
    const wait=Math.max(0,guideRetryAt-Date.now())
    const status=panel.querySelector('small')
    status.textContent='점검 요청이 많습니다. '+Math.ceil(wait/1000)+'초 후 다시 확인해 주세요.'
    setTimeout(()=>{
     if(!retry.isConnected)return
     retry.disabled=false
     retry.onclick=guide
     status.textContent='다시 점검할 수 있습니다.'
    },wait)
    return
   }
   panel.innerHTML='<small>'+esc(e.message)+'</small><button id="retryGuide">다시 확인</button>'
   panel.querySelector('button').onclick=guide
  }
 }
 if(!local)guide()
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
   const status=gaps?'보완 필요 '+gaps+'개':'점검한 질문 모두 답변 가능'
   panel.innerHTML=`<div class="prep" role="status" aria-atomic="true">
     <div class="between"><b>문서 질문 준비도</b><div class="prepScore">${change}<strong id="prepPercent">${percent}%</strong></div></div>
     <progress aria-label="예상 고객 질문 답변 가능 비율" value="${percent}" max="100"></progress>
     <div class="between"><small>${new Set(items.map(x=>x.topic)).size}개 주제 · 예상 질문 ${items.length}개 중 ${count}개 답변 가능</small><small class="prepStatus">${status}</small></div>
    </div>
    ${row(items[0],0)}${items.length>1?'<details><summary>다른 질문 '+(items.length-1)+'개 보기</summary>'+items.slice(1).map((x,i)=>row(x,i+1)).join('')+'</details>':''}`
   panel.querySelectorAll('button').forEach(b=>b.onclick=()=>{
    if(busy)return toast('진행 중인 상담이 끝나면 다시 시도해 주세요.')
    const x=items[b.dataset.index]
    if(!x.review){
     if(['상담 지식','개통 전 리허설'].includes(page))business('상담 테스트',{question:x.question,send:true})
     else{q.value=x.question;ask();out.scrollIntoView({block:'nearest'})}
     return
    }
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
     await rebuild(null,null,null,['상담 지식','개통 전 리허설'].includes(page)?'상담 테스트':view)
     if($('question')){
      $('question').value=variant||x.question
      $('studioState').textContent='답변을 적용했습니다. 전송을 눌러 확인해 보세요.'
      $('question').focus()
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
      guides.delete(p)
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
  busy=true;playbackId++;cleanup()
  const note=hint||(dictating?$('dictationState'):state),original=button.innerHTML
  if(!dictating&&endedCall)restartConversation()
  button.textContent='중지';button.classList.add('recording')
  if(!dictating)button.setAttribute('aria-label','녹음 중지')
  note.textContent='듣고 있습니다. 말을 마치면 중지를 누르세요.'
  function reset(){busy=false;button.innerHTML=original;button.classList.remove('recording');if(!dictating)button.setAttribute('aria-label','마이크로 질문')}
  function fail(err){reset();note.textContent=err.message}
  const live=!dictating&&local?.microphone?.(text=>{
   if(button.isConnected&&button.classList.contains('recording'))note.textContent='듣는 중 · '+text
  })||null
  capture(async pcm=>{
   const startedAt=performance.now()
   const finishWait=local&&!dictating&&autoVoice.checked?local.waiting?.(box):null
   try{
   note.textContent='음성을 인식하고 있습니다.'
   const r=(await live?.finish())||await api('listen',{sector:p.sector,pcm,verify:!!local&&!dictating,dictating:local?true:dictating,personal:true})
   if(!box.isConnected||!button.isConnected)return
   reset()
   if(dictating){
    const area=field||$('material')
    if(field)field.dataset.spoken='yes'
    if(area.value.length+r.text.length+(area.value?1:0)>area.maxLength){note.textContent='입력 한도를 초과합니다. 더 짧게 말해 주세요.';return}
    area.value+=(area.value?'\n':'')+r.text
    if(field)field.dispatchEvent(new Event('input'))
    note.textContent='시간과 금액을 확인한 후 등록하세요.'
   }else if(r.confirm){
    busy=true
    state.textContent='인식한 질문을 확인해 주세요.'
    confirmVoice($('studioAsk'),r,text=>{
     busy=false;q.value=text;ask(r.reviewId,true)
    },()=>{busy=false;record.click()},()=>{
     busy=false;state.textContent='질문을 취소했습니다.';record.focus()
    })
   }else{q.value=r.text;await ask(undefined,true,finishWait,startedAt,!!r.reason,r)}
   }finally{finishWait?.()}
  },fail,button,false,live).catch(fail)
 }
 record.onclick=()=>listen(record,false)
 $('studioAsk').onsubmit=e=>{e.preventDefault();ask()}
 for(const b of $('chips').children){
  const label=b.textContent
  const prompt=local?label:p.rules.some(([t])=>t===label)&&!suggest(label).replace(/\s/g,'').includes(label.replace(/\s/g,''))?label+'에 대해 알려주세요':suggest(label)
  if(page==='상담 테스트')b.textContent=prompt
  b.onclick=()=>{
   if(busy)return
   q.value=prompt
   if(page==='상담 테스트'&&narrowStudio.matches){
    b.closest('details').open=false
    out.scrollIntoView({block:'nearest'})
   }
   ask()
  }
 }
 $('studioAsk').querySelectorAll('input,button').forEach(b=>b.disabled=!ready)
}
