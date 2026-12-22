// Only an authenticated local shop opens a stream. Keep the original recording for fallback.
function localMicrophone(account,revision,show){
 const stream=crypto.randomUUID()
 let seq=0,disabled=false,queue=Promise.resolve(),length=0,closed=false
 function send(chunk,end){
  const current=seq++
  queue=queue.then(async()=>{
   if(disabled)return null
   const r=await api('local-listen',{account,revision,stream,seq:current,chunk,end})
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
 const response=await fetch('/api/local-shop',{method:'POST',headers:{'Content-Type':'application/json','X-Answerly':'1'},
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

async function localShopHome(body, profile){
 body.innerHTML='<p role="status">개발 DB에 저장한 가게 정보를 불러오고 있습니다…</p>'
 let state
 try{state=await api('local-shop',{action:'load'})}
 catch(e){body.textContent=e.message;return}
 if(!body.isConnected)return
 const call=(action,data={})=>api('local-shop',{action,account:state.account,revision:state.revision,...data})
 const bySector={
  음식점:['대표 메뉴','단체 예약','포장','배달','반려동물'],
  미용실:['시술 가격','디자이너','당일 예약','예약 변경'],
  병원:['진료 과목','접수 마감','준비 서류'],
  학원:['수업 시간','수강료','대상 학년','체험 수업','셔틀버스'],
  여행사:['여행 취소','잔금','기한 연장'],숙박업:['입퇴실','조식','예약 취소'],
  주차장:['요금','할인','출차 장애'],'CS 콜센터':['배송','취소·환불','상담원']
 }
 const common=['위치','영업시간','휴무일','브레이크타임','주차','예약 방법']
 const questions={'위치':'어디에 있나요?','영업시간':'몇 시에 문을 여나요?','휴무일':'쉬는 날이 언제예요?',
  '브레이크타임':'브레이크타임이 있나요?','주차':'주차할 수 있나요?','예약 방법':'예약은 어떻게 하나요?',
  '대표 메뉴':'대표 메뉴가 뭔가요?','시술 가격':'시술 가격은 얼마인가요?','추가 안내':'그 밖에 알아둘 게 있나요?'}
 const defaults={shop:profile.shop,sector:profile.sector,voice:profile.voice||'F1',
  firstMode:profile.devStyle?.greeting?'직접 작성':'기본형',first:profile.devStyle?.greeting||'',lastMode:'기본형'}
 for(const [topic,answer] of profile.rules)defaults['r_'+topic]=answer
 const values=state.values||defaults
 const v=k=>values[k]||''
 const field=(name,title,placeholder='',max=160)=>`<label>${esc(title)}<input name="${esc(name)}" maxlength="${max}" value="${esc(v(name))}" placeholder="${esc(placeholder)}"></label>`
 const select=(name,title,list)=>`<label>${title}<select name="${name}">${opts(list,v(name))}</select></label>`
 const choices=(name,title,list)=>`<fieldset><legend>${title}</legend>${list.map(x=>`<button type="button" data-fill="${esc(name)}" aria-pressed="false">${x}</button>`).join('')}</fieldset>`
 const greetings={first:{기본형:'안녕하세요. {가게}입니다. 무엇을 도와드릴까요?',친절형:'반갑습니다. {가게}에 전화 주셔서 감사합니다. 무엇을 도와드릴까요?',간결형:'안녕하세요. {가게}입니다.','AI 안내형':'안녕하세요. {가게} AI 전화 도우미입니다. 편하게 말씀해 주세요.'},
 last:{기본형:'감사합니다. 좋은 하루 보내세요.',방문형:'전화 주셔서 감사합니다. 매장에서 뵙겠습니다.',친절형:'이용해 주셔서 감사합니다. 오늘도 행복한 하루 보내세요.',간결형:'감사합니다.'}}
 const greeting=(key,title)=>`<div class="lsGreeting">${select(key+'Mode',title,[...Object.keys(greetings[key]),'직접 작성'])}
 <button type="button" data-play="${key}">▶ 미리 듣기</button>
 <textarea name="${key}" required aria-label="${title} 문구" rows="2" maxlength="120" placeholder="${title}를 입력하세요">${esc(v(key))}</textarea><small role="status"></small></div>`
 body.innerHTML=`<div id="localShop">
  <div class="lsHead">
   ${creator.art}
   <div class="lsIntro"><h1><span id="lsName"></span>의 AI 전화 도우미</h1>
    <p>가게 정보를 알려주시면 손님 전화를 대신 응대할게요.</p>
   </div>
   <span id="lsState" role="status"></span>
   <div id="lsSteps" role="group" aria-label="가게 정보 입력 현황과 바로가기"></div>
   <svg class="lsWave" viewBox="0 0 260 94" fill="none" aria-hidden="true">
    <g stroke="currentColor" stroke-width="4" stroke-linecap="round">
     ${Array.from({length:37},(_,i)=>{
       const h=2+Math.sin(i*.32)**2*(7+30*Math.sin(i*.11)**2)
       return `<path d="M${4+i*7} ${48-h}v${2*h}"/>`
     }).join('')}
    </g><path fill="#8d8bef" d="M54 1q1 9 10 10-9 1-10 10-1-9-10-10 9-1 10-10M193 68q1 6 7 7-6 1-7 7-1-6-7-7 6-1 7-7"/>
   </svg>
  </div>
  <div class="lsLayout">
  <form id="lsForm">
   <section><h2><b>1</b>기본 정보</h2>
   <div class="lsPair">${field('shop','가게 이름','가게 이름을 입력하세요',60)}${select('sector','업종',sectors)}</div>
   ${field('r_위치','주소와 찾아오는 길','예: 서울시 중구 …, 시청역 2번 출구')}</section>
   <section><h2><b>2</b>영업시간과 휴무</h2>
   <div class="lsPair"><label>문 여는 시간<input type="time" name="open" value="${esc(v('open'))}"></label><label>문 닫는 시간<input type="time" name="close" value="${esc(v('close'))}"></label></div>
   ${field('r_영업시간','영업시간 안내','시간을 고르거나 요일별로 직접 적어 주세요')}
   ${choices('r_휴무일','정기 휴무일',['월','화','수','목','금','토','일','연중무휴'])}
   <input aria-label="휴무일 상세" name="r_휴무일" maxlength="160" value="${esc(v('r_휴무일'))}" placeholder="여러 요일 선택 또는 직접 입력">
   ${choices('r_브레이크타임','브레이크타임',['없음','15:00 ~ 17:00','직접 입력'])}
   <input aria-label="브레이크타임 상세" name="r_브레이크타임" maxlength="160" value="${esc(v('r_브레이크타임'))}" placeholder="예: 평일 오후 3시부터 5시까지">
   </section>
   <section><h2><b>3</b>이용 안내</h2>
   ${choices('r_주차','주차',['무료','1시간 무료','유료','불가','직접 입력'])}
   <input name="r_주차" aria-label="주차 상세" maxlength="160" value="${esc(v('r_주차'))}" placeholder="예: 1시간 무료 이후 10분당 500원">
   ${choices('r_예약 방법','예약 방법',['전화','네이버','현장','예약 불가','직접 입력'])}
   <input name="r_예약 방법" aria-label="예약 상세" maxlength="160" value="${esc(v('r_예약 방법'))}" placeholder="여러 방법 선택 또는 직접 입력">
   <div id="lsSpecial"></div>
   <label>추가 안내<textarea name="r_추가 안내" maxlength="300" rows="2" placeholder="예: 유아용 의자가 준비되어 있습니다.">${esc(v('r_추가 안내'))}</textarea></label>
   <div class="lsTools"><button type="button" id="lsDictate">${svg('mic')} 말로 입력</button><label class="lsFile">짧은 안내문 불러오기 (.txt)<input id="lsUpload" type="file" accept=".txt,text/plain"></label></div>
   </section>
   <section><h2><b>4</b>전화 인사말</h2><p>예시를 고른 뒤 문구를 자유롭게 바꿀 수 있어요.</p>
   <label>목소리<select name="voice">${['F1','F2','M1'].map((id,i)=>`<option value="${id}" ${id===v('voice')?'selected':''}>${['여성 1','여성 2','남성 1'][i]}</option>`).join('')}</select></label>
   ${greeting('first','첫인사')}${greeting('last','마지막 인사')}</section>
   <button class="lsPrimary" type="submit">저장하고 답변 테스트하기 →</button>
   <aside class="lsMore"><strong>상담 자료 <small>선택</small></strong>
    <p>업종을 저장하면 상담 자료에서 업종에 맞는 엑셀 샘플 3종을 내려받거나 직접 작성할 수 있습니다.</p>
    <div class="lsTools"><button type="button" data-view="상담 자료">상담 자료 관리하기 →</button>
    <button type="button" id="lsSample">↓ 샘플 문서 다운로드</button></div>
   </aside>
  </form>
  <aside id="lsTest"><section>
   <h2>${svg('mic')} AI 답변 테스트</h2>
   <p id="lsHelp">저장하면 입력한 정보로 추천 질문이 만들어져요.</p>
   <button id="lsSave" class="lsPrimary" form="lsForm">저장하고 테스트하기 →</button>
   <div id="lsPreview" hidden>
   <div class="lsHello"></div><div id="lsIdeas"></div>
   <div id="lsAnswer" aria-live="polite"></div>
   <form id="lsAsk"><input name="question" aria-label="직접 질문" required maxlength="160" placeholder="손님처럼 질문해 보세요">
   <button type="button" id="lsMic" aria-label="말로 질문">${svg('mic')}</button><button class="lsPrimary">질문</button></form>
   <div class="lsTools"><label><input type="checkbox" id="lsVoice" checked> 음성으로 듣기</label><button id="lsEnd">통화 마치기</button>
   <button id="lsInbox" data-view="확인할 상담">답변 학습${state.pending?" · "+state.pending+"건":""}</button></div>
   <button id="lsBack">↑ 가게 정보로 이동</button></div>
   <details id="lsGraph"><summary>개발용 · 저장된 정보 관계 보기</summary><div aria-live="polite"></div></details>
   <small>음성 처리와 일부 미해결 질문의 의미 분류에 서버 모델을 사용합니다. 답변은 등록한 정보에서 가져옵니다. <span id="lsPhoneState">개발 전화 · ${esc(state.phoneStatus||"미연결")}</span></small>
  </section></aside></div></div>`
 const form=$('lsForm'),el=k=>form.elements.namedItem(k),panel=$('lsTest'),preview=$('lsPreview')
 $('lsSample').onclick=()=>downloadMaterial(call,'가게 안내서')
 const status=$('lsState'),box=$('lsAnswer'),ask=$('lsAsk'),input=ask.elements.question
 const extra=new Set(profile.rules.map(([t])=>t).filter(t=>![...common,'추가 안내',...Object.values(bySector).flat()].includes(t)))
 const cache={...values}
 let dirty=false, busy=false, serial=0, context=''
 body.dirty=()=>dirty
 body.saving=()=>busy
 body.draftLabel='우리 가게 정보'
 el('shop').required=true
 const sections=[...form.querySelectorAll('section')]
 const steps=['기본 정보','영업시간','이용 안내','전화 인사말'].map((title,i)=>{
  const section=sections[i],button=document.createElement('button')
  section.id='lsPart'+i
  section.tabIndex=-1
  section.setAttribute('aria-label',title)
  button.type='button'
  button.innerHTML='<span aria-hidden="true"></span>'+title
  button.setAttribute('aria-controls',section.id)
  button.onclick=()=>{
   section.focus({preventScroll:true})
   section.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
  }
  $('lsSteps').append(button)
  return button
 })
 function updateBanner(){
  const filled=k=>Boolean(el(k).value.trim())
  $('lsName').textContent=el('shop').value.trim()||'우리 가게'
  const complete=[
   filled('shop')&&filled('sector'),
   filled('r_영업시간'),
   [...sections[2].querySelectorAll('[name]')].some(input=>input.value.trim()),
   filled('first')&&filled('last')
  ]
  steps.forEach((button,i)=>{
   const label=button.textContent
   button.dataset.filled=String(complete[i])
   button.setAttribute('aria-label',label+(complete[i]?' 입력됨':' 미입력')+' · 이동')
  })
 }
 const examples={
  '포장':'전 메뉴 포장 가능하며 준비에 15분 정도 걸립니다.',
  '배달':'배달의민족과 쿠팡이츠에서 주문할 수 있습니다.',
  '반려동물':'야외 좌석에서만 동반할 수 있습니다.',
  '대표 메뉴':'김치찌개 9,000원, 제육볶음 11,000원',
  '단체 예약':'최대 20명까지 하루 전 예약해 주세요.',
  '셔틀버스':'오후 3시에 정문에서 출발합니다.',
  '당일 예약':'방문 2시간 전까지 전화로 예약해 주세요.',
  '시술 가격':'커트 20,000원, 염색 60,000원부터',
  '디자이너':'원하는 디자이너를 예약할 때 알려 주세요.',
  '진료 과목':'내과, 소아청소년과', '접수 마감':'진료 종료 30분 전',
  '준비 서류':'신분증과 진료 의뢰서', '수업 시간':'월·수·금 오후 4시부터 6시까지',
  '수강료':'월 20만 원, 교재비 별도', '대상 학년':'초등학교 3~6학년',
  '체험 수업':'첫 수업은 무료입니다.', '입퇴실':'오후 3시 입실, 오전 11시 퇴실',
  '조식':'오전 7시부터 9시까지 1층 식당에서 제공합니다.'
 }
 function special(){
  const topics=[...(bySector[el('sector').value]||[]),...extra]
  $('lsSpecial').innerHTML=topics.map(t=>{
   const key='r_'+t
   const hint=examples[t]?'예) '+examples[t]:creator.prompts[t]||t+' 안내를 입력해 주세요.'
   if(['포장','배달','반려동물','셔틀버스','당일 예약'].includes(t))
    return choices(key,t,['가능','불가'])+`<input name="${esc(key)}" aria-label="${esc(t)} 상세" placeholder="${esc(hint)}" maxlength="160">`
   return field(key,t,hint)
  }).join('')
  for(const t of topics)el('r_'+t).value=cache['r_'+t]||''
  mark()
 }
 function updateGreeting(k){
  const text=greetings[k][el(k+'Mode').value]
  if(text)el(k).value=text.replace('{가게}',()=>el('shop').value.trim()||'우리 가게')
 }
 function mark(){
  for(const btn of form.querySelectorAll('[data-fill]')){
   const text=btn.textContent, val=el(btn.dataset.fill).value
   btn.setAttribute('aria-pressed',text!=='직접 입력'&&
    (val===text||val.split(', ').includes(text+'요일')||val.split(', ').includes(text))?'true':'false')
  }
 }
 special()
 for(const k of ['first','last'])updateGreeting(k)
 updateBanner()
 function changed(){
  context=''
  updateBanner()
  dirty=true;clearPreview();serial++;player?.pause()
  status.textContent='저장 전';preview.hidden=true;$('lsSave').hidden=false
  $('lsHelp').textContent='변경한 내용을 저장하고 바로 질문해 보세요.'
  mark()
 }
 form.oninput=e=>{
  const name=e.target.name
  if(!name)return
  if(name==='sector'){Object.assign(cache,Object.fromEntries(new FormData(form)));special()}
  if((name==='firstMode'||name==='lastMode')&&e.target.value==='직접 작성'){
   const text=el(name.replace('Mode',''))
   text.focus();text.select()
  }
  if(name==='shop'||name==='firstMode')updateGreeting('first')
  if(name==='lastMode')updateGreeting('last')
  if(name==='first'||name==='last')el(name+'Mode').value='직접 작성'
  if(name==='open'||name==='close'){
   const a=el('open').value,b=el('close').value
   el('r_영업시간').value=a&&b?(a===b?'24시간 영업합니다.':a+'부터 '+(a>b?'다음 날 ':'')+b+'까지 영업합니다.'):''
  }
  if(name==='r_영업시간')el('open').value=el('close').value=''
  changed()
 }
 form.onclick=e=>{
  const b=e.target.closest('[data-fill]')
  if(!b)return
  const key=b.dataset.fill, target=el(key),label=b.textContent
  if(label==='직접 입력'){target.focus();target.select();return}
  const days=key==='r_휴무일'&&label.length===1
  const multi=days||key==='r_예약 방법'&&label!=='예약 불가'
  const item=days?label+'요일':label
  const set=new Set(multi?target.value.split(', ').filter(x=>days?/^[월화수목금토일]요일$/.test(x):['전화','네이버','현장'].includes(x)):[])
  if(set.has(item))set.delete(item)
  else if(multi||target.value!==item)set.add(item)
  target.value=[...set].join(', ')
  changed()
 }
 function rules(){
  const rows=[{topic:'가게 이름',answer:el('shop').value.trim()+'입니다.',question:'가게 이름이 뭔가요?'}]
  for(const [key,value] of new FormData(form)){
   if(!key.startsWith('r_')||!value.trim())continue
   const topic=key.slice(2)
   let answer=value.trim()
   if(topic==='휴무일'&&/^[월화수목금토일]요일(, [월화수목금토일]요일)*$/.test(answer))answer='매주 '+answer+'은 휴무입니다.'
   if(answer==='연중무휴')answer='연중무휴입니다.'
   if(topic==='주차'&&['무료','1시간 무료','유료','불가'].includes(answer))answer=answer==='불가'?'주차가 어렵습니다.':answer+' 주차가 가능합니다.'
   if(topic==='예약 방법'&&/^(전화|네이버|현장)(, (전화|네이버|현장))*$/.test(answer))answer=answer+' 예약이 가능합니다.'
   if(answer==='예약 불가')answer='예약을 받지 않습니다.'
   if(topic==='브레이크타임')answer=answer==='없음'?'브레이크타임은 없습니다.':/^\d\d:/.test(answer)?'브레이크타임은 '+answer+'입니다.':answer
   if(['가능','불가'].includes(answer))answer=topic+' '+(answer==='가능'?'가능합니다.':'불가합니다.')
   rows.push({topic,answer,question:questions[topic]||topic+'에 대해 알려주세요.'})
  }
  return rows
 }
 let pendingButton
 function clearPreview(){
  if(!pendingButton)return
  pendingButton.removeAttribute('aria-busy')
  pendingButton.disabled=false
  pendingButton.parentElement.querySelector('[role="status"]').textContent=''
  pendingButton=null
 }
 async function play(text,button){
  if(stopMic)return toast('녹음을 마친 후 들어 주세요.')
  if(!text.trim())return toast('먼저 문구를 입력해 주세요.')
  cleanup()
  clearPreview()
  if(button){
   pendingButton=button
   button.disabled=true
   button.setAttribute('aria-busy','true')
   button.parentElement.querySelector('[role="status"]').textContent='음성을 준비하고 있습니다'
  }
  const id=++serial
  try{
   const voice=el('voice').value
   const fetchAudio=async text=>(await call('voice',{voice,text})).audio
   const [first,...tail]=localParts(text)
   await localSequence(await fetchAudio(first),tail,fetchAudio,()=>id===serial&&panel.isConnected,()=>{if(id===serial)clearPreview()})
  }catch(e){
   if(id===serial)toast('음성을 재생하지 못했습니다. '+e.message)
  }finally{
   if(id===serial)clearPreview()
  }
 }
 for(const b of form.querySelectorAll('[data-play]'))b.onclick=()=>play(el(b.dataset.play).value,b)
 function reply(q,a,tag){
  box.innerHTML=`${q?'<p>'+esc(q)+'</p>':''}<strong>${esc(a)}</strong><div class="lsTools"><small>${esc(tag)}</small><button>▶ 듣기</button></div>`
  box.querySelector('button').onclick=()=>play(a)
  if($('lsVoice').checked)play(a)
 }
 const graph=$('lsGraph'),tree=graph.querySelector('div')
 graph.ontoggle=async()=>{
  if(!graph.open)return
  tree.textContent='관계를 불러오는 중입니다.'
  try{
   const groups=await call('graph')
   tree.replaceChildren()
   if(!Object.keys(groups).length){tree.textContent='저장된 관계가 없거나 그래프를 사용할 수 없습니다.';return}
   const title=document.createElement('strong')
   title.textContent=groups['기본 안내']?.['상호']||'가게'
   tree.append(title)
   for(const [group,facts] of Object.entries(groups)){
    const branch=document.createElement('details'),label=document.createElement('summary')
    label.textContent=group+' · '+Object.keys(facts).length+'개'
    branch.append(label)
    for(const [key,value] of Object.entries(facts)){
     const row=document.createElement('p')
     row.textContent=key+' → '+(typeof value==='boolean'?(value?'예':'아니요'):value)
     branch.append(row)
    }
    tree.append(branch)
   }
  }catch(e){tree.textContent=e.message}
 }
 let warmId=0
 async function warmStatus(id){
  if(id!==warmId||dirty||!panel.isConnected)return
  try{
   const r=await call('warm')
   if(id!==warmId||dirty||!panel.isConnected||!r.total)return
   status.textContent='개발 DB에 저장됨 · '+(r.ready===r.total?'음성 준비 완료':r.done?'미준비 음성은 요청 시 생성':'음성 준비 중 '+r.ready+'/'+r.total)
   if(!r.done)setTimeout(()=>warmStatus(id),1800)
  }catch{}
 }
 function showTest(){
  graph.open=false;tree.replaceChildren()
  context=''
  dirty=false;status.textContent='개발 DB에 저장됨'
  warmStatus(++warmId)
  preview.hidden=false;$('lsSave').hidden=true;box.replaceChildren()
  $('lsHelp').textContent='한 번에 여러 가지를 묻거나 이어서 질문해 보세요.'
  const hello=preview.querySelector('.lsHello')
  hello.innerHTML='<small>첫인사</small>'+esc(el('first').value)+' <button>▶ 듣기</button>'
  hello.querySelector('button').onclick=()=>play(el('first').value)
  const ideas=$('lsIdeas')
  ideas.replaceChildren()
  for(const row of rules()){
   const b=document.createElement('button')
   b.textContent=row.question;b.onclick=()=>test(row.question);ideas.append(b)
  }
 }
 async function test(q){
  if(!q.trim()||dirty||busy)return
  if(stopMic)return toast('녹음을 마친 후 질문해 주세요.')
  cleanup();clearPreview();serial++;busy=true;box.textContent='답변을 확인하고 있어요…'
  try{
   const r=await call('ask',{question:q.trim(),context})
   if(!dirty&&panel.isConnected){
    context=r.context||''
    input.value=''
    reply(q,r.answer,r.review?'등록 정보 확인 필요':r.source||r.topic)
    if(r.pending){
     localReviewButton(box,r.pending)
     $('lsInbox').textContent='답변 학습 · 확인할 질문 있음'
    }
    localFeedback(box,r,call)
    box.scrollIntoView({block:'nearest'})
   }
  }catch(e){box.textContent=e.message}
  finally{busy=false}
 }
 ask.onsubmit=e=>{e.preventDefault();test(input.value)}
 $('lsVoice').onchange=()=>{clearPreview();serial++;cleanup()}
 $('lsEnd').onclick=()=>{if(!busy){context='';input.value='';reply('',el('last').value,'마지막 인사')}}
 $('lsBack').onclick=()=>steps[0].click()
 form.onsubmit=async e=>{
  e.preventDefault()
  if(busy)return
  if(stopMic)return toast('녹음을 마친 후 저장해 주세요.')
  if(!!el('open').value!==!!el('close').value){toast('여는 시간과 닫는 시간을 모두 선택해 주세요.');return}
  const data=Object.fromEntries(new FormData(form)),rows=rules()
  for(const k of ['shop','first','last'])if(!data[k].trim()){el(k).focus();return toast('이름과 인사말을 입력해 주세요.')}
  busy=true;status.textContent='저장 중…'
  clearPreview();serial++
  const buttons=[...form.querySelectorAll('button,input,select,textarea'),$('lsSave')]
  buttons.forEach(b=>b.disabled=true)
  try{
   const r=await call('save',{values:data,rules:rows})
   state.revision=r.revision
   $('lsPhoneState').textContent='개발 전화 · '+(r.phoneStatus||'미연결')
   buttons.forEach(b=>b.disabled=false)
   showTest();panel.scrollTop=0;panel.scrollIntoView({block:'start'})
  }catch(err){status.textContent='저장 실패';toast(err.message)}
  finally{busy=false;buttons.forEach(b=>b.disabled=false)}
 }
 $('lsUpload').onchange=async e=>{
  const file=e.target.files[0];if(!file)return
  e.target.value=''
  const t=el('r_추가 안내')
  if(file.size>4096)return toast('짧은 텍스트 파일을 선택해 주세요.')
  const text=[t.value,(await file.text()).trim()].filter(Boolean).join('\n')
  if(text.length>300)return toast('추가 안내는 300자까지 입력할 수 있습니다.')
  t.value=text;changed()
 }
 function dictate(btn,target){
  btn.onclick=()=>{
   if(stopMic){stopMic(false);return}
   const old=btn.innerHTML
   btn.textContent='중지'
   const finish=err=>{btn.innerHTML=old;if(err)toast(err.message)}
   capture(async pcm=>{
    try{
     const r=await api('listen',{sector:el('sector').value,pcm,dictating:true,personal:true})
     const next=target===input?r.text:[target.value,r.text].filter(Boolean).join(' ')
     if(next.length>target.maxLength)return toast('입력 가능한 길이를 초과했습니다.')
     target.value=next;if(target!==input)changed();target.focus()
    }finally{finish()}
   },finish,btn,true).catch(finish)
  }
 }
 dictate($('lsDictate'),el('r_추가 안내'));dictate($('lsMic'),input)
 if(state.values)showTest()
 else status.textContent='로컬 체험'
}


// Both test screens read the same account and revision. Stale tabs fail closed.
async function localShopTest(body,profile,target){
 body.textContent='개발 DB의 가게 정보를 불러오고 있습니다…'
 try{
  const {values,rules,account,revision}=await api('local-shop',{action:'load'})
  if(!body.isConnected)return
  if(!values){
   body.innerHTML='<section class="card stack"><h2>상담 테스트</h2><p>홈에서 가게 정보를 먼저 저장해 주세요. 저장한 내용으로 질문에 답합니다.</p><button class="primary" data-view="내 홈">가게 정보 등록하기</button></section>'
   return
  }
  const request=(action,data)=>api('local-shop',{action,account,revision,...data})
  const audio=async text=>(await request('voice',{voice:values.voice,text})).audio
  const prompts=rules.flatMap(([topic,,sample])=>topic==='영업시간'?['가게 오픈 시간은 몇 시예요?','몇 시에 문을 닫나요?','영업시간이 어떻게 되나요?']:[sample])
  if(['영업시간','주차'].every(t=>rules.some(row=>row[0]===t)))prompts.unshift('몇 시에 열고 주차도 되나요?')
  let promptAudio=''
  request('wait',{voice:values.voice}).then(r=>{promptAudio=r.audio||''}).catch(()=>{})
  const local={prompts,audio,microphone:show=>crypto.randomUUID?localMicrophone(account,revision,show):null,last:values.last,feedback:(node,r)=>localFeedback(node,r,request),first(r){
   const [first,...tail]=localParts(r.answer)
   r.tail=tail
   if(!tail.length)return audio(first)
   return localSpokenReply(account,revision,values.voice,[first,...tail],tail).catch(()=>{
    tail.cancel?.();delete tail.read;return audio(first)
   })
  },waiting(node){
   let clip
   const timer=setTimeout(()=>{
    if(!node.isConnected||!promptAudio)return
    clip=new Audio('data:audio/wav;base64,'+promptAudio)
    clip.play().catch(()=>{})
   },1100)
   return ()=>{clearTimeout(timer);if(clip)clip.pause()}
  },async ask(question,spoken,context,fromMic,uncertain,recognition){
   const received=performance.now()
   const r=await request('ask',{question,context,spoken:fromMic,uncertain,alternate:recognition?.alternate,warning:recognition?.reason,candidate:recognition?.candidate,streamed:recognition?.streamed})
   if(spoken&&fromMic)r.timing={received,resolved:performance.now()}
   if(spoken&&body.isConnected){
    try{r.audio=await local.first(r)}
    catch(e){r.notice=e.message}
   }
   return r
  }}
  studio(body,{...profile,shop:values.shop,sector:values.sector,voice:values.voice,
   rules:rules.map(([t,a])=>[t,a]),devStyle:{greeting:values.first}},[],target,'상담 테스트',local)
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
  const {account,revision,values,library}=await api('local-shop',{action:'load'})
  if(!body.isConnected)return
  localLibraryHeader(body,values?.sector||me.profile.sector,library)
  const call=(action,data={})=>api('local-shop',{account,revision,action,...data})
  async function refresh(){
   const data=await call('review')
   rows=data.rows;options=data.options
   if(body.isConnected)render()
  }
  function render(){
   const items=rows.filter(x=>x.state===active)
   body.innerHTML=`<section id="lsReview">
    <div class="lrIntro"><strong>답변 학습</strong><span>검토한 답변은 개발 DB의 현재 매장에만 적용됩니다.</span></div>
    <div class="lrBar">
    <div class="lrTabs">${Object.entries(tabs).map(([key,title])=>`<button data-tab="${key}" aria-pressed="${key===active}">${title} · ${rows.filter(x=>x.state===key).length}</button>`).join('')}</div>
    <label>정렬 <select id="lrSort"><option value="recent">최근 순</option><option value="count">질문 많은 순</option><option value="reports">오답 신고 우선</option></select></label>
    <label>검토 유형 <select id="lrFilter"><option value="">전체</option><option>오답 신고</option><option>학습 후보</option><option>오안내 주의</option><option>복합 질문</option><option>미답변</option><option>정보 부족</option></select></label></div>
    <div class="lrItems"></div>
    <p role="status"></p></section>`
   const root=$('lsReview'),list=root.querySelector('.lrItems')
   for(const b of root.querySelectorAll('[data-tab]'))b.onclick=()=>{
    if(saving||!leave())return
    active=b.dataset.tab;render()
   }
   if(!items.length)list.innerHTML=`<div class="card">${tabs[active]} 항목이 없습니다. <button data-view="상담 테스트">전화 테스트로 이동 →</button></div>`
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
    card.className='card'
    const learned=active==='learned',ignored=active==='ignored'
    const tags=[row.category||'미답변',...(row.partial?['복합 질문']:[])]
    Object.assign(card.dataset,{tags:tags.join('|'),recent:row.last,count:row.count,reports:+!!row.reported})
    const answer=row.topic?options[row.topic]:row.answer
    card.innerHTML=`<div class="lrLine">${!learned?'<span class="lrBadge">'+esc(tags.join(' · '))+'</span>':''}<strong>${esc(row.question)}</strong><small>${row.count}회 질문 · ${stamp(row.last)}</small></div>
     ${row.reported?'<small>신고 당시 근거 · '+esc(row.reportedSource||'상담 자료')+'</small>':''}
     ${(!learned||row.reported)?(row.preview?'<p class="lrPrevious">이전 답변　'+esc(row.preview)+'</p>':''):''}
     ${learned?'<p>'+esc(answer)+'</p><small>'+esc(row.topic?'홈 · '+row.topic:'직접 작성')+esc(row.aliases.length?' · 다른 표현 '+row.aliases.length+'개':'')+'</small>':''}
     ${row.protected?'<p>사람이 직접 확인해야 하는 요청입니다. 자동 답변에 연결할 수 없습니다.</p>':''}
     <div class="lrActions">
      ${row.document&&!ignored?'<button class="primary" data-doc>등록 자료 수정</button>':!ignored&&!row.protected?`<button class="primary" aria-expanded="false" data-edit>${learned?'답변 수정':'답변 검토하기'}</button>`:''}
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
   button.textContent='검토 접기'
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
