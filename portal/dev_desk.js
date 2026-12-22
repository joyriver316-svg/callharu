'use strict'
// Loaded only in the loopback portal.
const devDesk=(()=>{
 const pages=['답변 개선','말투·목소리','모의 업무',...outboundLab.labels]
 const nav=(index,label=pages[index])=>`<button data-view="${pages[index]}">${esc(label)} →</button>`
 const intro=(n,heading,copy)=>`<section class="ddIntro"><div><span>개발 전용 · ${pages[n]}</span><h2>${heading}</h2><p>${copy}</p></div><button data-view="상담 테스트">상담 테스트 →</button></section>`
 const empty=(s)=>`<div class="ddEmpty">${s}</div>`
 function overview(body,p,step){
  const pending=me.rows.filter(r=>r.review&&!r.done).length
  const next=step===2?['첫 답변을 확인해 보세요','고객이 자주 묻는 질문을 보내고 등록한 내용과 맞는지 살펴보세요.','상담 테스트','첫 질문 보내기']:
   pending?['확인이 필요한 질문이 '+pending+'건 있어요','답변을 보완하면 같은 질문으로 다시 검사할 수 있어요.',pages[0],'답변 보완하기']:
   ['상담 준비를 점검해 보세요','실제 전화를 연결하기 전에 예외 요청과 반복 문의에 어떻게 답하는지 확인하세요.','개통 전 리허설','리허설 시작하기']
  const group=(title,items)=>`<section class="journeyCard"><h2>${title}</h2>${items.map(([dest,name,desc])=>`<button data-view="${dest}"><span><b>${name}</b><small>${desc}</small></span><span aria-hidden="true">›</span></button>`).join('')}</section>`
  body.innerHTML=`<div class="journey">
   <section class="journeyTop"><div><small>${esc(p.shop)} · ${esc(p.sector)}</small><h1>${next[0]}</h1><p>${next[1]}</p>
    <button class="primary" data-view="${next[2]}">${next[3]} →</button></div>${ownerArt}</section>
   ${creator.summary(p)}
   <div class="journeyGroups">
   ${group('매장 정보와 말투',[
    ['대화형 설정','질문에 답하며 설정','빠진 정보를 하나씩 채우기'],
    [pages[1],'말투·목소리','첫인사와 응대 방식 확인'],
    [p.sector==='미용실'?'미용실 간편 설정':'상담 지식',p.sector==='미용실'?'미용실 간편 설정':'상담 자료 추가','세부 영업 정보와 가격 등록']])}
   ${group('답변 확인과 개선',[
    ['상담 테스트','고객처럼 질문하기','답변과 근거를 직접 확인'],
    [pages[0],'답변 개선','반복 질문을 보완하고 재검사'],
    ['개통 전 리허설','개통 전 점검','일반 문의와 예외 요청 연습']])}
   ${group('전화 업무 연습',[
    [pages[2],'예약·업무 연습','접수부터 승인·변경까지'],
    [pages[3],'AI 발신 연습','전화 없이 고객 반응별 대화 연습'],
    [pages[4],'모델 비교','통화량에 따른 예상 비용 계산']])}
   </div></div>`
 }
 function shortcuts(){
  const n=me.rows.filter(r=>r.review&&!r.done).length
  return `<nav class="ddLinks" aria-label="개발 도구">${nav(0,n?'답변 개선 · '+n+'건':'답변 개선')}${nav(1)}${nav(2,'예약·업무 연습')}${nav(3)}${nav(4)}</nav>`
 }
 const hasContact=s=>/\d{7,}|@/.test(s.replace(/[\s.-]/g,''))
 function quality(body,focus){
  const rows=me.rows, groups=new Map()
  for(const r of rows.filter(r=>r.review&&!r.done)){
   const k=r.question.trim().replace(/[\s?!.？。！]+$/g,'')
   if(!groups.has(k))groups.set(k,[])
   groups.get(k).push(r)
  }
  const list=[...groups.values()].sort((a,b)=>b.length-a.length)
  const pending=list.reduce((n,g)=>n+g.length,0)
  body.innerHTML=`<div class="dd">${intro(0,'자주 놓치는 질문부터 고쳐 보세요','최근 30일 상담 테스트 최대 100건을 분석합니다. 문장 끝의 문장부호와 공백만 다른 질문은 한데 모았습니다.')}
  <div class="ddStats">${[['테스트',rows.length],['근거 있는 답변',rows.filter(r=>!r.review).length],['미확인 질문',pending],['반복 질문 유형',list.filter(g=>g.length>1).length]].map(([k,v])=>`<div>${k}<strong>${v}</strong></div>`).join('')}</div>
  ${list.length?`<div class="ddGrid"><section class="ddCard"><h3>보완할 질문 · ${list.length}개</h3><div class="ddList">${list.map(([r,...rest],i)=>`<button data-pick="${i}"><b>${esc(r.question)}</b><span>${rest.length+1}회</span></button>`).join('')}</div></section>
  <section class="ddCard" id="ddFix"></section></div>`:empty('아직 보완할 질문이 없습니다. 고객처럼 질문한 뒤 답변이 부족하면 여기에서 고칠 수 있습니다.')}
  <div class="ddLinks"><button data-view="상담 이력">테스트 기록</button><button data-view="상담 규정">기존 규정 수정</button><button data-view="학습 이력">학습 이력</button></div></div>`
  if(!list.length){
   const action=document.createElement('button')
   const ready=me.profile.rules.length||me.sources?.some(s=>s.facts.length)
   action.dataset.view=ready?'상담 테스트':'상담사 만들기'
   action.textContent=ready?'상담 테스트 하기':'첫 답변 만들기'
   body.querySelector('.ddEmpty').append(document.createElement('br'),action)
   return
  }
  let dirty=false,busy=false
  body.dirty=()=>dirty
  body.saving=()=>busy
  body.draftLabel='답변 개선'
  function pick(i){
   dirty=false
   const r=list[i][0],box=$('ddFix'),q=r.question
   body.querySelectorAll('[data-pick]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.pick===i)))
   box.innerHTML=`<div class="ddBubble"><small>고객 질문</small><h3>${esc(q)}</h3></div>
   <div><small>이전 답변</small><p>${esc(r.answer)}</p></div>
   <button id="ddRecheck">현재 자료로 다시 검사</button>
   <label>규정 이름<input id="ddTopic" maxlength="32" value="${esc(q.length<=32&&!hasContact(q)?q:'')}" placeholder="질문에 포함된 핵심 단어"></label>
   <label>새 안내 문구<textarea id="ddAnswer" maxlength="160" rows="3" placeholder="고객에게 공개해도 되는 내용만 적어 주세요."></textarea></label>
   <small>최근 질문에 연결된 기존 규정이 달라지면 저장을 중단합니다. 개인정보는 제외하세요. 기존 규정은 유지하며 검사를 통과한 후에만 새 규정을 추가합니다.</small>
   <div id="ddResult" role="status"></div><button class="primary" id="ddCheck">저장 전 답변 검사</button>
   <button id="ddRefer">담당자 확인 연습 →</button>`
   const answer=$('ddAnswer'),topic=$('ddTopic'),result=$('ddResult'),check=$('ddCheck')
   if(matchMedia('(max-width:840px)').matches&&list.length>1&&i>0)box.scrollIntoView({block:'start'})
   let tested=false
   answer.oninput=topic.oninput=()=>{dirty=true;tested=false;result.textContent='';check.textContent='저장 전 답변 검사'}
   $('ddRefer').onclick=()=>business(pages[2],{kind:'직원 확인',question:q})
   async function run(action){
    if(busy)return
    const data={action,id:r.id,topic:topic.value.trim(),answer:answer.value.trim(),base:me.profile.rules}
    if(action!=='recheck'&&(!data.topic||!data.answer)){result.textContent='규정 이름과 답변을 모두 입력해 주세요.';return}
    busy=true;box.inert=true
    try{
     const ret=await api('dev-improve',data)
     if(!box.isConnected)return
     if(!ret.passed){
      result.textContent='확인 필요 · '+ret.answer+' 질문에 포함된 규정 이름을 사용하거나 기존 자료를 확인하세요.'
      tested=false;check.textContent='저장 전 답변 검사';return
     }
     if(action==='preview'){
      result.innerHTML='<div class="ddBubble"><b>검사 통과 · 새 답변</b><p>'+esc(ret.answer)+'</p><small>'+esc(ret.source)+'</small></div>'
      tested=true;check.textContent='이 규정 저장하고 재검사';return
     }
     dirty=false
     await refreshMe()
     if(!body.isConnected)return
     busy=false
     business(pages[0])
     $('body').querySelector('.ddIntro').insertAdjacentHTML('afterend',`<div class="ddSuccess" role="status"><b>${ret.count}건 재검사 통과 · 확인 완료</b><p>${esc(ret.answer)}</p><small>근거 · ${esc(ret.source)}</small></div>`)
     const retry=document.createElement('button')
     retry.textContent='같은 질문으로 상담 테스트'
     retry.onclick=()=>business('상담 테스트',{question:q,send:true})
     $('body').querySelector('.ddSuccess').append(retry)
    }catch(e){result.textContent=e.message}
    finally{busy=false;box.inert=false}
   }
   check.onclick=()=>run(tested?'save':'preview')
   $('ddRecheck').onclick=()=>{if(!dirty||confirm('입력한 초안을 제외하고 검사합니다. 통과하면 질문이 완료 처리됩니다. 계속할까요?'))run('recheck')}
  }
  body.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>{if(!busy&&(!dirty||confirm('작성 중인 답변을 버리고 다른 질문을 볼까요?')))pick(+b.dataset.pick)})
  pick(Math.max(0,list.findIndex(group=>group.some(r=>r.id===focus))))
 }
 function style(body,p){
  const settings=p.devStyle||{},before=[p.voice,p.speed,p.devStyle||null]
  const tones={'기본':'','친절':'문의해 주셔서 감사합니다. ','정중':'문의하신 내용에 대해 안내드리겠습니다. ','간결':''}
  const greeting='안녕하세요. '+p.shop+'입니다. 무엇을 도와드릴까요?'
  const options=[['기본','서버 연결 시 자동 안내'],['친절','감사 인사로 시작'],['정중','격식 있는 안내'],['간결','규정 원문만 전달']]
  body.innerHTML=`<div class="dd">${intro(1,'우리 매장에 어울리는 말투','첫인사와 말투는 개발 상담 테스트에 적용됩니다. 목소리와 속도는 기존 상담 규정 화면과 공유합니다.')}
  <div class="ddGrid"><form id="ddStyle" class="ddCard">
   <h3>상담 스타일</h3><div class="ddTones">${options.map(([v,h])=>`<label><input type="radio" name="tone" value="${v}" ${v===(settings.tone||'기본')?'checked':''}><b>${v}</b><small>${h}</small></label>`).join('')}</div>
   <label>첫인사<textarea name="greeting" rows="3" maxlength="120" placeholder="${esc(greeting)}">${esc(settings.greeting||'')}</textarea></label>
   <div class="grid2 tight"><label>목소리<select name="voice">${['F1','F2','M1'].map((v,i)=>`<option value="${v}" ${v===p.voice?'selected':''}>${['여성 1','여성 2','남성 1'][i]}</option>`).join('')}</select></label>
   <label>말하는 속도<select name="speed">${[.9,1,1.1].map(v=>`<option value="${v}" ${v===p.speed?'selected':''}>${v}배</option>`).join('')}</select></label></div>
   <small>말투는 안내 문구 앞에만 적용합니다. 금액·시간·조건과 확인이 필요한 답변은 그대로 유지합니다.</small>
   ${submit('저장하고 상담 테스트')}</form>
   <section class="ddCard"><h3>대화 미리보기</h3><small>${esc(p.shop)} · ${p.rules.length?'저장한 첫 번째 규정':'예시 규정'}</small>
   <button type="button" id="ddExample">매장 이름으로 첫인사 채우기</button>
   <div class="ddBubble" id="ddHello"></div><div class="ddCustomer">${esc(p.rules[0]?.[0]||'영업시간')}에 대해 알려주세요.</div>
   <div class="ddBubble" id="ddReply"></div><small id="ddVoiceInfo"></small>
   <button disabled id="ddListen">▷ 첫인사 듣기</button><small id="ddAudio" role="status">서버 연결 확인 중</small></section></div></div>`
  const f=$('ddStyle'),listen=$('ddListen'),msg=$('ddAudio')
  const data=()=>({...Object.fromEntries(new FormData(f)),speed:+f.elements.speed.value})
  const initial=JSON.stringify(data())
  body.draftLabel='말투·목소리';body.dirty=()=>JSON.stringify(data())!==initial
  function update(){
   const d=data()
   $('ddHello').textContent=d.greeting.trim()||greeting
   const sample=p.rules[0]?.[1]||'평일 오전 10시부터 오후 6시까지 영업합니다.'
   $('ddReply').textContent=(sample.startsWith(tones[d.tone])?'':tones[d.tone])+sample
   $('ddVoiceInfo').textContent=f.elements.voice.selectedOptions[0].text+' · '+d.speed+'배'
  }
  $('ddExample').onclick=()=>{
   const field=f.elements.greeting
   if(field.value.trim()&&field.value!==greeting&&!confirm('작성한 첫인사를 기본 문구로 바꿀까요?'))return
   field.value=greeting;update();field.focus()
  }
  f.oninput=update;update()
  fetch('/__models').then(r=>r.json()).then(r=>{
   listen.disabled=!r.connected
   msg.textContent=r.connected?'듣기를 누르면 첫인사만 서버로 보냅니다.':'서버 모델 미연결 · 지금은 글로만 미리 볼 수 있어요.'
  }).catch(()=>msg.textContent='음성 서버 상태를 확인하지 못했습니다.')
  listen.onclick=async()=>{
   listen.disabled=true
   try{const r=await api('dev-style',{...data(),action:'listen'});if(body.isConnected){cleanup();player=new Audio('data:audio/wav;base64,'+r.audio);await player.play()}}
   catch(e){msg.textContent=e.message}
   finally{listen.disabled=false}
  }
  form('ddStyle',async()=>{
   body.saving=()=>true;f.inert=true
   try{
    await api('dev-style',{action:'save',...data(),before})
    await refreshMe()
    if(!body.isConnected)return
    body.dirty=null;body.saving=null
    business('상담 테스트');toast('상담 스타일을 저장했습니다.')
   }finally{body.saving=null;f.inert=false}
  })
 }
 async function tasks(body,target){
  let filter='진행 중',busy=false,items=[],today=''
  const kinds=['예약','다시 전화','직원 확인']
  body.innerHTML=`<div class="dd">${intro(2,'예약과 후속 업무 연습','개발 계정에만 저장합니다. 실제 예약, 전화, 문자 발송은 일어나지 않습니다.')}
   <div class="ddGrid ddTasks"><form class="ddCard" id="ddTask"><h3 id="ddTaskTitle">모의 업무 접수</h3>
   <label>업무 유형<select name="kind">${opts(kinds,target?.kind||'예약')}</select></label>
   <label>테스트 별칭<input name="label" placeholder="예) 방문자 A" maxlength="32" required></label>
   <label>요청 내용<textarea name="note" rows="3" maxlength="160" required placeholder="예) 커트 1명, 담당자 지정 없음"></textarea></label>
   <small>실명, 연락처 등 개인정보를 넣지 마세요.</small>
   <button type="button" id="ddTaskJump">업무 목록으로 ↓</button>
   <div class="ddTime"></div><div class="ddBubble" id="ddTicket"></div>
   ${submit('모의 접수하기')}</form>
   <section class="ddCard"><div class="between"><h3>업무 목록</h3><button id="ddReload">새로고침</button></div>
   <div class="ddFilters">${['진행 중','승인','완료','취소','전체'].map(x=>`<button>${x}</button>`).join('')}</div>
   <div id="ddList" aria-live="polite">불러오는 중…</div></section></div></div>`
  const f=$('ddTask'),fields=f.elements,list=$('ddList')
  const schedule=(slot='',minutes=30)=>`<label>희망 일시 · 한국 시간<input type="datetime-local" name="slot" required value="${esc(slot)}"></label>
    <label>소요 시간<select name="minutes">${[15,30,60,90].map(m=>`<option value="${m}" ${m===minutes?'selected':''}>${m}분</option>`).join('')}</select></label>
    <small>한 명이 처리하는 일정으로 연습합니다. 대기와 승인 모두 시간을 차지합니다.</small>`
  f.querySelector('.ddTime').innerHTML=schedule()+'<div id="ddSlots"></div>'
  const jump=$('ddTaskJump'),board=list.closest('section')
  jump.onclick=()=>board.scrollIntoView({block:'start'})
  f.prepend(jump)
  function slots(){
   const node=$('ddSlots')
   node.replaceChildren()
   if(!today)return
   const midnight=Date.parse(today+'T00:00:00+09:00')
   const duration=Number(fields.minutes.value)*60000
   for(let hour=10;hour<=18&&node.childElementCount<3;hour++){
    const start=midnight+(24+hour)*3600000
    if(items.some(t=>{
     if(!t.slot||!['대기','승인'].includes(t.state))return false
     const other=Date.parse(t.slot+'+09:00')
     return other<start+duration&&other+t.minutes*60000>start
    }))continue
    const button=document.createElement('button')
    button.type='button';button.textContent='내일 '+hour+'시'
    button.onclick=()=>{
     fields.slot.value=new Date(start+9*3600000).toISOString().slice(0,16)
     preview()
    }
    node.append(button)
   }
  }
  fields.minutes.onchange=slots
  if(target?.question&&!hasContact(target.question))fields.note.value=target.question
  function preview(){
   const timed=fields.kind.value!=='직원 확인'
   f.querySelector('.ddTime').hidden=!timed
   f.querySelector('.error').textContent=''
   fields.slot.disabled=!timed
   $('ddTicket').textContent='접수 안내 예시 · '+(fields.label.value||'고객')+'님, '+(timed&&fields.slot.value?fields.slot.value.replace('T',' ')+' ':'')+fields.kind.value+' 요청을 접수했습니다. 담당자 확인 후 안내드립니다.'
  }
  f.oninput=preview;f.onchange=preview;preview()
  body.dirty=()=>!!(fields.label.value||fields.note.value||fields.slot.value)
  body.draftLabel='모의 업무';body.saving=()=>busy
  async function request(data){
   if(busy)throw Error('처리 중입니다.')
   busy=true
   try{
    const res=await api('dev-tasks',data)
    if(!body.isConnected)return
    items=res.items;today=res.today
    fields.slot.min=today+'T00:00'
    jump.textContent='진행 중인 업무 '+items.filter(t=>['승인','대기'].includes(t.state)).length+'건 · 목록 보기 ↓'
    slots()
    if(data.action!=='list')filter=({cancel:'취소',finish:'완료'})[data.action]||'진행 중'
    render()
   }finally{busy=false}
  }
  function render(){
   body.querySelectorAll('.ddFilters button').forEach(b=>{
    b.setAttribute('aria-pressed',String(filter===b.textContent))
    b.onclick=()=>{filter=b.textContent;render()}
   })
   const shown=items.filter(x=>filter==='전체'||(filter==='진행 중'?['대기','승인'].includes(x.state):x.state===filter))
   list.innerHTML=shown.map(t=>{
    const open=['대기','승인'].includes(t.state)
    return `<article data-id="${t.id}"><div class="between"><b>${esc(t.kind)} · ${esc(t.label)}</b><span class="tag">${esc(t.state)}</span></div>
    <p>${esc(t.note)}</p><small>${t.slot?esc(t.slot.replace('T',' '))+' · '+t.minutes+'분':'시간 미지정'} · #${t.id}</small>
    ${open?`<div class="row"><button class="primary" data-act="${t.state==='대기'?'approve':'finish'}">${t.state==='대기'?'승인':'완료'}</button>
    ${t.state==='승인'&&t.slot?'<button data-outbound>발신 연습</button>':''}
    ${t.slot?'<button data-act="move">일정 변경</button>':''}<button class="danger" data-act="cancel">취소</button></div>`:''}</article>`
   }).join('')||empty('해당하는 모의 업무가 없습니다.')
   list.querySelectorAll('[data-outbound]').forEach(b=>b.onclick=()=>{
    const t=items.find(x=>x.id===+b.closest('article').dataset.id)
    business(pages[3],{task:t.id,scenario:t.kind==='예약'?'예약 확인':'상담 회신'})
   })
   list.querySelectorAll('[data-act]').forEach(b=>b.onclick=()=>{
    const t=items.find(x=>x.id===+b.closest('article').dataset.id)
    const action=b.dataset.act
    show('모의 업무 · '+b.textContent,`<form class="stack" id="ddAction"><b>${esc(t.kind)} · ${esc(t.label)}</b><p>${esc(t.note)}</p>
     ${action==='move'?schedule(t.slot,t.minutes)+'<small>변경하면 다시 승인 대기 상태가 됩니다.</small>':esc(t.slot.replace('T',' '))}
     <small>개발용 기록만 바뀝니다. 외부 연락은 발송되지 않습니다.</small>
     ${submit(b.textContent+' 확인')}</form>`)
    form('ddAction',async d=>{
     if(!body.isConnected)return
     await request({action,id:t.id,revision:t.revision,slot:d.slot,minutes:+d.minutes})
     modal.close();toast('모의 업무에 반영했습니다.')
    })
   })
  }
  form('ddTask',async d=>{
   await request({...d,minutes:+d.minutes,action:'add'})
   if(!body.isConnected)return
   f.reset();preview();slots()
   if(matchMedia('(max-width:840px)').matches)board.scrollIntoView({block:'start'})
   else toast('승인 대기 목록에 접수했습니다.')
  })
  $('ddReload').onclick=()=>request({action:'list'}).catch(e=>toast(e.message))
  try{await request({action:'list'})}catch(e){list.textContent=e.message}
 }
 function mount(body,tab,p,target){
  if(tab===pages[0])return quality(body,target?.id)
  if(tab===pages[1])return style(body,p)
  if(outboundLab.labels.includes(tab))return outboundLab.mount(body,tab,p,target)
  return tasks(body,target)
 }
 function turn(node,question,r){
  const kind=/예약|방문|일정/.test(question)?'예약':/전화|연락/.test(question)?'다시 전화':'직원 확인'
  const tools=document.createElement('div')
  tools.className='ddLinks'
  function add(label,i,target){
   const b=document.createElement('button')
   b.textContent=label
   b.onclick=async()=>{
    if(i===0){
     try{await refreshMe()}catch(e){toast(e.message);return}
     if(!b.isConnected)return
    }
    business(pages[i],target)
   }
   tools.append(b)
  }
  if(r.review)add('답변 개선',0,{id:r.id})
  if(r.review||kind!=='직원 확인')add('모의 '+kind,2,{kind,question})
  if(tools.children.length)node.append(tools)
 }
 return {pages,mount,shortcuts,turn,overview}
})()
