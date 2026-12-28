// Only an authenticated local shop opens a stream. Keep the original recording for fallback.
function localMicrophone(account,revision,show){
 const stream=crypto.randomUUID()
 let seq=0,disabled=false,queue=Promise.resolve(),length=0,closed=false
 function send(chunk,end){
  const current=seq++
  queue=queue.then(async()=>{
   if(disabled)return null
   const r=await api('shop-listen',{account,revision,stream,seq:current,chunk,end})
   if(!closed&&r.partial)show(r.partial)
   return r
  }).catch(()=>{disabled=true;return null})
  return queue
 }
 return {
  chunk(samples,rate){
   if(rate!==16000){disabled=true;return}
   const n=Math.min(samples.length,192000-length)
   if(n<=0)return
   length+=n
   const pcm=new Int16Array(n)
   for(let i=0;i<n;i++)pcm[i]=Math.max(-1,Math.min(1,samples[i]))*32767
   send(btoa(String.fromCharCode(...new Uint8Array(pcm.buffer))),false)
  },
  finish(){
   closed=true
   return length>=3200?send('',true):null
  },
  cancel(){closed=disabled=true}
 }
}

// Each line contains a complete playable WAV. Fall back per sentence on an interrupted response.
async function localSpokenReply(account,revision,voice,parts,tail){
 const response=await fetch('/api/shop',{method:'POST',headers:{'Content-Type':'application/json','X-Callharu':'1'},
  body:JSON.stringify({action:'voice',account,revision,voice,text:parts.join(' '),sequence:true})})
 if(!response.ok||!response.body||!response.headers.get('content-type')?.includes('ndjson'))throw Error('음성 연결을 확인해 주세요.')
 const reader=response.body.getReader(),decoder=new TextDecoder()
 let buffer='',next=0
 async function read(i){
  if(i!==next++)throw Error('재생 순서를 확인해 주세요.')
  while(!buffer.includes('\n')){
   const {done,value}=await reader.read()
   if(done)throw Error('음성이 중단되었습니다.')
   buffer+=decoder.decode(value,{stream:true})
  }
  const pos=buffer.indexOf('\n'),part=JSON.parse(buffer.slice(0,pos))
  buffer=buffer.slice(pos+1)
  if(part.index!==i||!part.audio)throw Error('음성 준비를 완료하지 못했습니다.')
  if(i===parts.length-1)reader.releaseLock()
  return part.audio
 }
 tail.read=read
 tail.cancel=()=>reader.cancel().catch(()=>{})
 return read(0)
}

function localParts(text){
 const parts=text.trim().split(/(?<=[.!?。！？])\s+(?=\S)/u)
 const head=parts[0]
 if(Array.from(head).length>=25){
  for(const m of head.matchAll(/(?<=[,，])\s+|(?<=며)\s+|(?<=고요)\s+|(?<=는데요)\s+|(?<=드립니다만)\s+|(?<=되며)\s+|(?<=하시고)\s+|(?<=있으며)\s+|(?<=주세요,)\s+/gu)){
   const left=head.slice(0,m.index),right=head.slice(m.index+m[0].length)
   if(Array.from(left).length>=11&&Array.from(left).length<=44&&Array.from(right).length>=9&&!/\p{N}/u.test(left.at(-2))){
    parts.splice(0,1,left,right)
    break
   }
  }
 }
 return parts.length>8?[...parts.slice(0,7),parts.slice(7).join(' ')]:parts
}

// Fetch only one sentence ahead. A paused or replaced player cancels its tail.
async function localSequence(first,tail,fetchAudio,valid,started){
 let audio=first
 for(let i=0;valid();i++){
  const clip=player=new Audio('data:audio/wav;base64,'+audio)
  if(!i&&started)clip.addEventListener('playing',started,{once:true})
  if(i===tail.length)return clip.play()
  const finished=new Promise((resolve,reject)=>{
   clip.onended=()=>resolve(true)
   clip.onpause=()=>resolve(clip.ended)
   clip.onerror=reject
  })
  const request=tail.read?tail.read(i+1).catch(()=>{tail.cancel?.();delete tail.read;return fetchAudio(tail[i])}):fetchAudio(tail[i])
  const [,ended,next]=await Promise.all([clip.play(),finished,request])
  if(!ended||player!==clip||!valid()){tail.cancel?.();return}
  audio=next
 }
}

'use strict'

// Both test screens read the same account and revision. Stale tabs fail closed.
async function localShopTest(body,profile,target){
 body.textContent='가게 정보를 불러오고 있습니다…'
 try{
  const {values,rules,account,revision,library}=await api('shop',{action:'load'})
  if(!body.isConnected)return
  if(!values){
   body.innerHTML='<section class="card stack"><h2>상담 테스트</h2><p>홈에서 가게 정보를 먼저 저장해 주세요. 저장한 내용으로 질문에 답합니다.</p><button class="primary" data-view="내 홈">가게 정보 등록하기</button></section>'
   return
  }
  if(profile.devStyle){
   values.voice=profile.voice
   values.first=profile.devStyle.greeting||values.first
  }
  const request=(action,data)=>api('shop',{action,account,revision,...data})
  const audio=async text=>(await request('voice',{voice:values.voice,text})).audio
  const groups=[['등록한 내용',rules.map(([,,sample])=>sample).filter(Boolean)],
   [values.sector+' 손님이 자주 하는 말',Object.values(library?.presets||{}).map(([question])=>question)],
   ['대답하기 어려운 말',[...(['영업시간','주차'].every(t=>rules.some(row=>row[0]===t))?['몇 시에 열고 주차도 되나요?']:[]),'규정보다 더 할인해 주세요.','직원과 통화하고 싶어요.']]]
  const seen=new Set()
  for(const group of groups)group[1]=group[1].filter(q=>!seen.has(q)&&seen.add(q))
  const prompts=[...seen]
  const local={prompts,audio,microphone:show=>crypto.randomUUID?localMicrophone(account,revision,show):null,last:values.last,feedback:(node,r)=>localFeedback(node,r,request),first(r){
   const [first,...tail]=localParts(r.answer)
   r.tail=tail
   if(!tail.length)return audio(first)
   return localSpokenReply(account,revision,values.voice,[first,...tail],tail).catch(()=>{
    tail.cancel?.();delete tail.read;return audio(first)
   })
  },async ask(question,spoken,context,fromMic,uncertain,recognition){
   const received=performance.now()
   const preview=document.documentElement.dataset.storeBooking==='local'
   const linked=async text=>(await api('store-booking/guide-answer',{account,question:text})).hit
   const direct=preview&&!fromMic?await linked(question):null
   let r=direct?{...direct,context:''}:await request('ask',{question,context,spoken:fromMic,uncertain,alternate:recognition?.alternate,warning:recognition?.reason,candidate:recognition?.candidate,streamed:recognition?.streamed})
   if(preview&&fromMic&&r.recognized&&!r.clarify&&!uncertain){
    const hit=await linked(r.recognized)
    if(hit)r={...hit,recognized:r.recognized,context:''}
   }
   mark(r.recognized||question,r)
   if(spoken&&fromMic)r.timing={received,resolved:performance.now()}
   if(spoken&&body.isConnected){
    try{r.audio=await local.first(r)}
    catch(e){r.notice=e.message}
   }
   return r
  }}
  const mark=(question,r)=>{
   const chip=[...body.querySelectorAll('#chips button')].find(b=>b.textContent===question)
   if(chip)chip.dataset.heard=r.review||r.pending||r.clarify?'no':'yes'
   count()
  }
  const count=()=>{body.querySelector('.suggestions summary').textContent=`이렇게 물어보세요 · ${body.querySelectorAll('#chips [data-heard]').length} / ${prompts.length}`}
  studio(body,{...profile,shop:values.shop,sector:values.sector,voice:values.voice,
   rules:rules.map(([t,a])=>[t,a]),devStyle:{greeting:values.first}},[],target,'상담 테스트',local)
  body.firstElementChild.classList.add('callTest')
  const chips=[...body.querySelectorAll('#chips button')]
  let at=0
  for(const [name,list] of groups){
   if(list.length)chips[at].insertAdjacentHTML('beforebegin',`<h4>${esc(name)}</h4>`)
   at+=list.length
  }
  count()
  body.querySelector('.suggestions summary').insertAdjacentHTML('afterend','<p class="phTip">✓ 답변함 · ! 답변 못 함 또는 직원 확인</p>')
  body.querySelector('.testTools').insertAdjacentHTML('beforeend',`<section class="card phNext">
   ${ownerRoutes.has('booking-test')?'<button data-view="예약 상담 테스트">예약 전화 테스트</button>':''}<button class="primary" data-view="개통 전 리허설">다음: 준비 점검 →</button></section>`)
 }catch(e){if(body.isConnected)body.textContent=e.message}
}

// The question stays pending until the owner explicitly confirms a response.
async function localShopReview(body,target){
 const tabs={pending:'확인할 질문',learned:'학습 완료',ignored:'제외한 질문'}
 let active=target?.reviewState==='learned'?'learned':'pending',rows=[],options={},dirty=false,saving=false
 body.draftLabel='답변 학습'
 body.dirty=()=>dirty
 body.saving=()=>saving
 body.textContent='질문을 불러오는 중입니다…'
 try{
  const {account,revision,values,library}=await api('shop',{action:'load'})
  if(!body.isConnected)return
  localLibraryHeader(body,values?.sector||me.profile.sector,library)
  const call=(action,data={})=>api('shop',{account,revision,action,...data})
  async function refresh(){
   const data=await call('review')
   rows=data.rows;options=data.options
   if(body.isConnected)render()
  }
  function render(){
   const items=rows.filter(x=>x.state===active)
   const waiting=rows.filter(x=>x.state==='pending').length
   body.innerHTML=`<section id="lsReview" class="suCard">
    <h2>답변 학습</h2><p class="lrLead">${waiting?`AI가 답하지 못한 질문이 <b>${waiting}개</b> 있습니다. 답변을 쓰면 다음부터 AI가 안내합니다.`:'확인할 질문이 없습니다. AI가 답하지 못한 질문이 생기면 여기에 모입니다.'}</p>
    <div class="lrBar">
    <div class="lrTabs">${Object.entries(tabs).map(([key,title])=>`<button data-tab="${key}" aria-pressed="${key===active}">${title} <b>${rows.filter(x=>x.state===key).length}</b></button>`).join('')}</div>
    <div class="lrTools" ${items.length>1?'':'hidden'}><select id="lrSort" aria-label="정렬"><option value="recent">최근 순</option><option value="count">질문 많은 순</option><option value="reports">오답 신고 우선</option></select><select id="lrFilter" aria-label="질문 유형"><option value="">모든 유형</option><option>오답 신고</option><option>학습 후보</option><option>오안내 주의</option><option>음성 재확인</option><option>복합 질문</option><option>미답변</option><option>정보 부족</option></select></div></div>
    <div class="lrItems"></div>
    <p role="status"></p></section>`
   const root=$('lsReview'),list=root.querySelector('.lrItems')
   for(const b of root.querySelectorAll('[data-tab]'))b.onclick=()=>{
    if(saving||!leave())return
    active=b.dataset.tab;render()
   }
   if(!items.length)list.innerHTML=`<div class="lrEmpty"><p>${{pending:'새로 확인할 질문이 없습니다.',learned:'아직 학습한 답변이 없습니다.',ignored:'제외한 질문이 없습니다.'}[active]}</p>${active==='pending'?'<button data-view="상담 테스트">전화 테스트하기 →</button>':''}</div>`
   const filter=$('lrFilter')
   $('lrSort').onchange=e=>{
    const mode=e.target.value
    for(const c of [...list.children].sort((a,b)=>Number(b.dataset[mode])-Number(a.dataset[mode])))list.append(c)
   }
   let lastFilter=''
   filter.onchange=()=>{
    if(saving||!leave()){filter.value=lastFilter;return}
    lastFilter=filter.value
    for(const card of list.children)card.hidden=!!filter.value&&!card.dataset.tags?.split('|').includes(filter.value)
    root.querySelector('[role=status]').textContent=list.children.length&&![...list.children].some(c=>!c.hidden)?'이 유형에 해당하는 질문이 없습니다.':''
   }
   for(const row of items){
    const card=document.createElement('article')
    const learned=active==='learned',ignored=active==='ignored'
    const tags=[row.category||'미답변',...(row.partial?['복합 질문']:[])]
    Object.assign(card.dataset,{tags:tags.join('|'),recent:row.last,count:row.count,reports:+!!row.reported})
    const answer=row.topic?options[row.topic]:row.answer
    // An unanswered question has nothing to compare: its old reply is only the hand-over sentence.
    const plain=learned||tags.join()==='미답변'
    card.innerHTML=`<div class="lrLine"><strong>${esc(row.question)}</strong><small>${plain?'':'<span class="lrBadge">'+esc(tags.join(' · '))+'</span>'}${row.count}회 질문 · ${stamp(row.last)}</small></div>
     ${row.reported?'<small>신고 당시 근거 · '+esc(row.reportedSource||'상담 자료')+'</small>':''}
     ${(!plain||row.reported)?(row.preview?'<p class="lrPrevious">이전 답변　'+esc(row.preview)+'</p>':''):''}
     ${learned?'<p>'+esc(answer)+'</p><small>'+esc(row.topic?'홈 · '+row.topic:'직접 작성')+esc(row.aliases.length?' · 다른 표현 '+row.aliases.length+'개':'')+'</small>':''}
     ${row.protected?'<p>사람이 직접 확인해야 하는 요청입니다. 자동 답변에 연결할 수 없습니다.</p>':''}
     <div class="lrActions">
      ${row.document&&!ignored?'<button class="primary" data-doc>등록 자료 수정</button>':!ignored&&!row.protected?`<button class="primary" aria-expanded="false" data-edit>${learned?'수정':plain?'답변 쓰기':'답변 확인하기'}</button>`:''}
      ${learned?'<button data-test>다시 질문하기</button>':''}
      <button data-change>${ignored?'다시 검토':learned?'학습 취소':'제외'}</button>
     </div>`
    if(row.document&&!ignored){
     card.querySelector('[data-doc]').onclick=async()=>{
      try{
       const item=(await call('materials')).materials.find(x=>x.id===row.document)
       if(!item)return toast('현재 자료를 다시 확인해 주세요.')
       business(['문서','자주 묻는 질문'].includes(item.kind)?'상담 자료':item.kind,{documentId:item.id})
      }catch(e){toast(e.message)}
     }
     if(target?.pending===row.id)requestAnimationFrame(()=>card.scrollIntoView({block:'nearest'}))
    }
    const edit=card.querySelector('[data-edit]')
    if(edit)edit.onclick=()=>{
     const open=edit.getAttribute('aria-expanded')==='true'
     if(saving||!leave())return
     if(!open)editor(card,row)
    }
    card.querySelector('[data-change]').onclick=()=>{
     if(saving||!leave())return
     submit(row,active==='pending'?'ignore':'undo',{})
    }
    const test=card.querySelector('[data-test]')
    if(test)test.onclick=()=>business('상담 테스트',{question:row.question,send:true})
    list.append(card)
    if(target?.pending===row.id&&edit){
     target=null;editor(card,row)
    }
   }
  }
  function leave(){
   if(dirty&&!confirm('작성 중인 답변을 지우고 이동할까요?'))return false
   dirty=false
   const edit=body.querySelector('[data-edit][aria-expanded=true]')
   if(edit){
    edit.setAttribute('aria-expanded','false')
    edit.removeAttribute('aria-controls')
    edit.textContent=edit.dataset.label
    edit.focus({preventScroll:true})
   }
   body.querySelector('.lrEdit')?.remove()
   return true
  }
  function editor(card,row){
   const form=document.createElement('form')
   form.className='lrEdit'
   form.id='lrEditor'
   const button=card.querySelector('[data-edit]')
   button.dataset.label=button.textContent
   button.setAttribute('aria-expanded','true')
   button.setAttribute('aria-controls',form.id)
   button.textContent='접기'
   const chair=/유아(용)?의자|아기의자/.test(row.question.replace(/\s/g,''))
   const placeholder=chair?'유아 의자 제공 여부와 이용 방법을 적어 주세요.':'고객에게 안내할 내용을 적어 주세요.'
   const selected=row.topic&&options[row.topic]?row.topic:(row.category==='학습 후보'&&row.suggested)||''
   form.innerHTML=`${!selected&&row.suggested?'<button type="button" data-suggest>추천 · '+esc(row.suggested)+' 연결하기</button>':''}<label>답변 방법<select name="topic"><option value="">직접 작성</option>
     ${Object.keys(options).map(t=>`<option value="${esc(t)}" ${t===selected?'selected':''}>홈 정보 연결 · ${esc(t)}</option>`).join('')}</select></label>
    <label>고객에게 들려줄 답변<textarea required name="answer" rows="2" maxlength="350" placeholder="${placeholder}">${esc(row.answer||(row.category==='학습 후보'&&!selected?row.preview:''))}</textarea></label>
    <small class="lrHint"></small>
    <details class="lrMore" ${row.aliases.length||row.expand?'open':''}><summary>비슷한 질문 설정 (선택)</summary><label>같은 뜻의 다른 질문<textarea name="aliases" rows="2" placeholder="한 줄에 한 가지씩 최대 8개까지 적어 주세요.">${esc(row.aliases.join('\n'))}</textarea></label>
    <label class="lrExpand"><input type="checkbox" name="expand" ${row.expand?'checked':''}> 승인한 답변을 비슷한 말투에도 적용</label>
    <small>${row.variants?.length?'예시 · '+esc(row.variants.slice(0,3).join(' / ')):'질문 앞의 ‘혹시’, ‘저기요’와 같은 표현도 인식합니다.'}</small>
    <small>띄어쓰기와 일부 말끝 차이는 자동으로 인식합니다. 금액이나 날짜가 다른 질문은 묶지 마세요.</small></details>
    <div class="lrActions"><button class="primary" type="submit">확인하고 학습하기</button><button type="button">취소</button></div>`
   const {topic,answer,aliases}=form.elements
   if(chair)aliases.placeholder='예) 아기 의자 있나요?\n유아용 의자가 있나요?'
   const tone=form.querySelector('.lrExpand')
   form.querySelector('.lrMore').after(tone)
   let draft=answer.value
   function sync(){
    answer.readOnly=Boolean(topic.value)
    answer.value=topic.value?options[topic.value]:draft
    form.querySelector('.lrHint').textContent=topic.value?'홈에서 이 항목을 수정하면 답변에도 반영됩니다.':'실제로 안내할 내용만 입력하세요.'
   }
   answer.oninput=()=>draft=answer.value
   topic.onchange=sync
   form.oninput=()=>dirty=true
   if(row.proposal){
    const panel=document.createElement('div')
    panel.className='lrProposal'
    panel.innerHTML='<small>추천 상담 자료 · '+esc(row.proposal.title)+'</small><strong>'+esc(row.proposal.question)+'</strong><span>'+esc(row.proposal.answer)+'</span><button type="button">추천 답변 가져오기</button><small>수정 후 확인하고 학습하면 별도 답변으로 저장됩니다.</small>'
    panel.querySelector('button').onclick=()=>{
     if(!topic.value&&answer.value.trim()&&answer.value!==row.proposal.answer&&!confirm('작성한 내용을 추천 답변으로 교체할까요?'))return
     topic.value=''
     draft=row.proposal.answer
     dirty=true
     sync()
     answer.focus()
    }
    const approved=row.proposal.approved
    if(approved&&approved.aliases.length<8){
     const link=document.createElement('button')
     link.type='button'
     link.textContent='승인한 답변에 같은 뜻의 질문으로 추가'
     link.onclick=()=>{
      if(dirty&&!confirm('작성 중인 내용은 저장하지 않고 기존 답변에 질문을 추가할까요?'))return
      submit(approved,'learn',{topic:approved.topic,answer:row.proposal.answer,expand:true,aliases:[...approved.aliases,row.question]})
     }
     panel.append(link)
    }
    form.prepend(panel)
   }
   const suggest=form.querySelector('[data-suggest]')
   if(suggest)suggest.onclick=()=>{topic.value=row.suggested;dirty=true;sync()}
   form.querySelector('.lrActions [type=button]').onclick=()=>{if(!saving)leave()}
   form.onsubmit=e=>{
    e.preventDefault()
    submit(row,'learn',{expand:form.elements.expand.checked,topic:topic.value,answer:answer.value.trim(),aliases:aliases.value.split('\n').map(t=>t.trim()).filter(Boolean)})
   }
   sync();card.append(form)
   requestAnimationFrame(()=>{
    if(!form.isConnected)return
    if(!answer.readOnly)answer.focus({preventScroll:true})
    card.scrollIntoView({block:'nearest'})
   })
  }
  async function submit(row,action,data){
   if(saving)return
   saving=true
   const controls=[...body.querySelectorAll('button,textarea,select,input')]
   controls.forEach(b=>b.disabled=true)
   try{
    await call(action,{id:row.id,version:row.version,...data})
    dirty=false
    active=action==='learn'?'learned':'pending'
    await refresh()
    if(body.isConnected)toast(action==='learn'?'학습했습니다. 홈과 전화에서 바로 테스트할 수 있어요.':'질문 상태를 변경했습니다.')
   }catch(e){toast(e.message)}
   finally{saving=false;controls.forEach(b=>b.disabled=false)}
  }
  await refresh()
 }catch(e){if(body.isConnected)body.textContent=e.message}
}

function localFeedback(node,r,call){
 if(r.unresolved?.length){
  const missing=document.createElement('small')
  missing.textContent='확인할 내용 · '+r.unresolved.join(' / ')
  node.append(missing)
 }
 if(!r.ticket)return
 const button=document.createElement('button')
 button.type='button'
 button.className='lrLink'
 button.textContent='오답 신고'
 button.onclick=async()=>{
  button.disabled=true
  try{
   const item=await call('report',{ticket:r.ticket})
   button.textContent='신고한 답변 검토 →'
   button.onclick=()=>business('확인할 상담',{pending:item.id,reviewState:item.state})
   toast('답변 학습에 기록했습니다. 검토 전에는 기존 답변이 유지됩니다.')
  }catch(e){toast(e.message)}finally{button.disabled=false}
 }
 node.append(button)
}
function localReviewButton(node,id){
 const link=document.createElement('button')
 link.type='button'
 link.textContent='답변 학습하기 →'
 link.className='lrLink'
 link.onclick=()=>business('확인할 상담',{pending:id})
 node.append(link)
}
