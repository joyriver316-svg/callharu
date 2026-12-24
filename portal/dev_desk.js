'use strict'
// Owner tools and simulated tasks.
const devDesk=(()=>{
 const pages=['답변 개선','말투·목소리','모의 업무',...outboundLab.labels]
 const nav=(index,label=pages[index])=>`<button data-view="${pages[index]}">${esc(label)} →</button>`
 const intro=(n,heading,copy)=>`<section class="ddIntro"><div><span>${pages[n]}</span><h2>${heading}</h2><p>${copy}</p></div><button data-view="상담 테스트">상담 테스트 →</button></section>`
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
    ['상담 테스트','전화 테스트','답변과 근거를 직접 확인'],
    [pages[0],'답변 개선','반복 질문을 보완하고 재검사'],
    ['개통 전 리허설','준비 점검','상담 답변과 예약 흐름 확인']])}
   ${group('전화 업무 연습',[
    [pages[2],'예약·업무 연습','접수부터 승인·변경까지'],
    [pages[3],'AI가 거는 전화','전화 없이 고객 반응별 대화 연습'],
    [pages[4],'모델 비교','통화량에 따른 예상 비용 계산']])}
   </div></div>`
 }
 function shortcuts(){
  const n=me.rows.filter(r=>r.review&&!r.done).length
  return `<nav class="ddLinks" aria-label="상담 도구">${nav(0,n?'답변 개선 · '+n+'건':'답변 개선')}${nav(1)}${nav(2,'예약·업무 연습')}${nav(3)}${nav(4)}</nav>`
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
  const answered=rows.filter(r=>!r.review).length
  body.innerHTML=`<div class="dd rp"><header class="rpHero"><div><h2>${list.length?`AI가 답하지 못한 질문이 <em>${list.length}개</em> 있습니다`:'AI가 놓친 질문이 없습니다'}</h2><small>최근 30일 전화 테스트 ${rows.length}건 · 답변 ${answered}건 · 확인할 질문 ${pending}건</small></div><button data-view="상담 테스트">전화 테스트</button></header>
  ${list.length?`<div class="rpFix"><div class="ddList" role="group" aria-label="고칠 질문">${list.map(([r,...rest],i)=>`<button data-pick="${i}"><b>${esc(r.question)}</b><span>${rest.length+1}회</span></button>`).join('')}</div>
  <section class="rpCard" id="ddFix"></section></div>`:empty('전화 테스트에서 답하지 못한 질문이 생기면 여기에 모입니다.')}
  <div class="ddLinks"><button data-view="상담 이력">테스트 기록 전체</button><button data-view="학습 이력">답변 변경 이력</button></div></div>`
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
   box.innerHTML=`<div class="rpAsk"><small>손님 질문</small><b>${esc(q)}</b><small>지금 AI의 답 · ${esc(r.answer)}</small></div>
   <label>AI가 할 답변<textarea id="ddAnswer" maxlength="160" rows="3" placeholder="손님에게 그대로 말할 문장을 적어 주세요."></textarea><small>전화번호 같은 개인정보는 넣지 마세요.</small></label>
   <label>핵심 단어<input id="ddTopic" maxlength="32" value="${esc(q.length<=32&&!hasContact(q)?q:'')}" placeholder="질문에 들어 있는 단어"><small>이 말이 들어간 질문에 위 답변으로 안내합니다. 짧게 줄이면 더 많은 질문에 답합니다.</small></label>
   <div id="ddResult" role="status"></div>
   <div class="rpFoot"><button id="ddRecheck" type="button">이미 등록했어요 · 다시 확인</button><button class="primary" id="ddCheck">답변 확인하기</button></div>`
   const answer=$('ddAnswer'),topic=$('ddTopic'),result=$('ddResult'),check=$('ddCheck')
   if(matchMedia('(max-width:840px)').matches&&list.length>1&&i>0)box.scrollIntoView({block:'start'})
   let tested=false
   answer.oninput=topic.oninput=()=>{dirty=true;tested=false;result.textContent='';check.textContent='답변 확인하기'}
   async function run(action){
    if(busy)return
    const data={action,id:r.id,topic:topic.value.trim(),answer:answer.value.trim(),base:me.profile.rules}
    if(action!=='recheck'&&(!data.topic||!data.answer)){result.textContent='답변과 핵심 단어를 모두 입력해 주세요.';return}
    busy=true;box.inert=true
    try{
     const ret=await api('dev-improve',data)
     if(!box.isConnected)return
     if(!ret.passed){
      result.textContent=action==='recheck'?'아직 답하지 못합니다. 위에 답변을 적어 주세요.':'이 단어로는 질문을 찾지 못합니다. 질문에 들어 있는 단어로 바꿔 주세요.'
      tested=false;check.textContent='답변 확인하기';return
     }
     if(action==='preview'){
      result.innerHTML='<div class="ddBubble"><b>이제 이렇게 답합니다</b><p>'+esc(ret.answer)+'</p><small>'+esc(ret.source)+'</small></div>'
      tested=true;check.textContent='저장하기';return
     }
     dirty=false
     await refreshMe()
     if(!body.isConnected)return
     busy=false
     business(pages[0])
     $('body').querySelector('.rpHero').insertAdjacentHTML('afterend',`<div class="ddSuccess" role="status"><b>답변을 저장했습니다</b><p>${esc(ret.answer)}</p></div>`)
     const retry=document.createElement('button')
     retry.textContent='같은 질문으로 전화 테스트'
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
 async function tasks(body,target){
  let filter='진행 중',busy=false,items=[],today=''
  const kinds=['예약','다시 전화','직원 확인']
  body.innerHTML=`<div class="dd ddPractice"><div class="ddNotice"><span><b>모의 연습</b> · 실제 예약, 전화, 문자 발송은 진행되지 않습니다.</span><button data-view="상담 테스트">상담 테스트 →</button></div>
   <div class="ddGrid ddTasks"><form class="ddCard" id="ddTask"><div class="ddHead"><h3 id="ddTaskTitle">모의 업무 접수</h3></div><div class="ddPair">
   <label>업무 유형<select name="kind">${opts(kinds,target?.kind||'예약')}</select></label>
   <label>테스트 별칭<input name="label" placeholder="예) 방문자 A" maxlength="32" required></label>
   </div><label>요청 내용<textarea name="note" rows="2" maxlength="160" required placeholder="예) 커트 1명, 담당자 지정 없음"></textarea></label>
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
    <small>1인 일정 기준으로 대기·승인된 시간은 중복 접수할 수 없습니다.</small>`
  f.querySelector('.ddTime').innerHTML=schedule()+'<div id="ddSlots"></div>'
  const jump=$('ddTaskJump'),board=list.closest('section')
  jump.onclick=()=>board.scrollIntoView({block:'start'})
  f.querySelector('.ddHead').append(jump)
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
    jump.textContent='진행 중 '+items.filter(t=>['승인','대기'].includes(t.state)).length+'건 · 목록 보기 ↓'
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
     <small>모의 기록만 바뀝니다. 외부 연락은 발송되지 않습니다.</small>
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
  if(tab===pages[1])return import('/portal/settings_desk.js').then(m=>m.style(body,p)).catch(e=>toast(e.message))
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
