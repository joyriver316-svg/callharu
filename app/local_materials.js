async function downloadMaterial(call,name){
 try{
  const file=await call('sample',{name})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(file.content),c=>c.charCodeAt(0))]))
  a.download=file.filename
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
 }catch(e){toast(e.message)}
}

// Titles of the sector's three guides, kept so the neighbouring tabs show them too.
let lmTitles={}
function localLibraryTabs(body,sector){
 const page=body.closest('.ownerPage')
 const paint=titles=>['상담 자료','메뉴 및 가격표','상담 시나리오'].forEach((key,i)=>{
  const button=page?.querySelector('.ownerSub [data-view="'+key+'"]')
  if(button)button.textContent=titles[i]
 })
 if(lmTitles[sector])return paint(lmTitles[sector])
 api('shop',{action:'load'}).then(d=>{if(d?.library)paint(lmTitles[sector]=d.library.titles)}).catch(()=>{})
}
function localLibraryHeader(body,sector,library){
 lmTitles[sector]=library.titles
 const page=body.closest('.ownerPage')
 if(!page)return
 page.classList.add('lmPage')
 const title=page.querySelector('.ownerTitle')
 const badge=title.querySelector('small')
 if(sector&&badge)badge.textContent=badge.textContent.replace(/^[^·]+/,sector+' ')
 ;['상담 자료','메뉴 및 가격표','상담 시나리오'].forEach((key,i)=>{
  const button=page.querySelector('[data-view="'+key+'"]')
  if(button)button.textContent=library.titles[i]
 })
}

async function localMaterials(body,tab,imported,documentId){
 const doc=tab==='상담 자료',scenario=tab==='상담 시나리오',menu=tab==='메뉴 및 가격표',kind=doc?'문서':tab
 const keys=menu?['product','price','description']:['category','question','answer']
 const limits=menu?[60,16,240]:[40,160,350]
 let state,items=[]
 body.textContent='상담 자료를 불러오는 중입니다.'
 const call=(action,data={})=>api('shop',{action,account:state.account,revision:state.revision,...data})
 try{
  state=await api('shop',{action:'load'})
  items=(await call('materials')).materials
 }catch(e){body.textContent=e.message;return}
 if(!body.isConnected)return
 const sector=state.values?.sector||me.profile.sector,library=state.library
 const index=doc?0:menu?1:2,heading=library.titles[index]
 const columns=library.columns[index],hints=library.hints[index]
 localLibraryHeader(body,sector,library)
 // rows is the open draft; null while the registered list is shown.
 let rows=null,id='',title='',source='',dirty=false,busy=false,context=''
 body.draftLabel=heading
 body.dirty=()=>dirty
 body.saving=()=>busy
 const guide=doc?'손님이 자주 묻는 질문과 답변을 등록하면 AI가 그대로 안내합니다.':
  scenario?'바로 답하기 어려운 전화에서 AI가 할 말을 정합니다. 예약이나 직원 연결은 실행되지 않습니다.':
  '이름과 금액을 등록하면 AI가 가격 문의에 답합니다.'
 body.innerHTML=`<div id="materials"><div class="suGrid"><section class="suCard" id="mtMain"></section><aside class="suSide" id="mtSide"></aside></div>
  <input type="file" id="mtFile" hidden accept="${menu?'.xlsx':'.xlsx,.docx,.pdf,.txt'}"></div>`
 const main=$('mtMain'),side=$('mtSide'),file=$('mtFile')
 const own=()=>items.filter(t=>doc?['문서','자주 묻는 질문'].includes(t.kind):t.kind===kind)
 const plain=text=>text.replace(/[\s?？!.。]+/g,'')
 const known=()=>new Set([...(state.rules||[]).map(r=>r[2]),...items.flatMap(t=>t.entries.map(e=>e.product||e.question))].filter(Boolean).map(plain))
 const leave=()=>!busy&&(!dirty||confirm('작성 중인 내용을 지우고 계속할까요?'))
 const head=(step,name,help)=>`<div class="suTitle">${step?`<small>${step} / 2 단계</small>`:''}<h2 tabindex="-1">${esc(name)}</h2><p>${esc(help)}</p></div>`

 // The Excel samples hold the usual questions of each industry, so they also serve as suggestions.
 let ideas=null
 async function suggestions(){
  if(!ideas){
   const sample=await call('sample',{name:['가게 안내서','메뉴 및 가격표','상담 시나리오'][index]})
   ideas=(await call('preview',{name:sample.filename,content:sample.content})).entries
  }
  const used=known()
  for(const r of rows||[])used.add(plain(r.product||r.question||''))
  return ideas.filter(e=>!used.has(plain(e.product||e.question))).slice(0,10)
 }
 // Sample answers and prices are only examples. Scenario wording can be used as it is.
 const draft=e=>menu?{product:e.product,example:e}:scenario?{...e}:{category:e.category,question:e.question,example:e}
 async function ideaChips(node,pick){
  try{
   const list=await suggestions()
   if(!node.isConnected)return
   node.closest('.mtIdeas').hidden=!list.length
   node.innerHTML=list.map((e,i)=>`<button type="button" data-idea="${i}">＋ ${esc(e.product||e.question)}</button>`).join('')
   for(const b of node.children)b.onclick=()=>pick(list[b.dataset.idea],b)
  }catch{if(node.isConnected)node.closest('.mtIdeas').hidden=true}
 }

 function list(){
  rows=null;id='';title='';source='';dirty=false
  const group=own(),count=group.reduce((n,t)=>n+t.entries.length,0)
  main.innerHTML=(count?`<div class="between">${head(0,heading,guide)}<button class="primary" data-start>＋ 추가</button></div>
   ${group.map(t=>`<article class="mtDoc"><div class="between"><h3>${esc(t.title)} <small>${t.entries.length}개</small></h3><div><button data-edit="${t.id}">수정</button><button data-remove="${t.id}">삭제</button></div></div>
    ${t.paused?'<p class="mtPaused">가게 정보가 바뀌어 AI가 사용하지 않습니다. 내용을 확인하고 다시 저장해 주세요.</p>':''}
    <dl>${t.entries.map(e=>`<dt>${esc(menu&&e.product||e.question)}</dt><dd>${esc(menu&&e.product?Number(e.price).toLocaleString('ko-KR')+'원'+(e.description?' · '+e.description:''):e.answer)}</dd>`).join('')}</dl></article>`).join('')}
   `:start())+`<div class="mtIdeas" hidden><h3>${count?(menu?'이런 항목도 등록해 보세요':'이런 질문도 자주 들어옵니다'):'추천으로 시작하기'}</h3><p>누르면 작성 화면에 담깁니다.</p><div class="suChips"></div></div>`
  wireStart()
  for(const b of main.querySelectorAll('[data-start]'))b.onclick=choose
  for(const b of main.querySelectorAll('[data-edit]'))b.onclick=()=>edit(items.find(t=>t.id===b.dataset.edit))
  for(const b of main.querySelectorAll('[data-remove]'))b.onclick=()=>{
   const item=items.find(t=>t.id===b.dataset.remove)
   if(!busy&&confirm('“'+item.title+'” 자료를 삭제할까요? 되돌릴 수 없습니다.'))save('remove',{id:item.id})
  }
  if(state.values)ideaChips(main.querySelector('.mtIdeas .suChips'),e=>edit({entries:[draft(e)]}))
  testPanel()
 }
 const start=()=>head(1,heading+' 등록',guide)+(state.values?`<div class="mtWays">
   <button type="button" data-way="write"><b>직접 쓰기</b><small>${menu?'이름과 금액을 한 줄씩 입력':'질문과 답변을 하나씩 입력'}</small></button>
   <button type="button" data-way="file"><b>파일 올리기</b><small>${menu?'Excel':'Excel, Word, PDF, TXT'} · 400KB 이하</small></button>
   <button type="button" data-way="sample"><b>엑셀 양식 받기</b><small>${esc(sector)} 예시가 채워진 양식</small></button></div>`:
   '<p class="mtPaused">홈에서 기본 정보를 먼저 저장해 주세요. <button data-view="내 홈">홈으로</button></p>')
 function wireStart(){
  for(const b of main.querySelectorAll('[data-way]'))b.onclick=()=>({
   write:()=>edit({}),file:()=>file.click(),
   sample:()=>downloadMaterial(call,['가게 안내서','메뉴 및 가격표','상담 시나리오'][index])
  })[b.dataset.way]()
 }
 function choose(){
  main.innerHTML=start()+'<div class="mtIdeas" hidden><h3>추천으로 시작하기</h3><p>누르면 작성 화면에 담깁니다.</p><div class="suChips"></div></div><div class="suFoot"><button type="button" data-back>목록으로</button></div>'
  wireStart()
  main.querySelector('[data-back]').onclick=list
  ideaChips(main.querySelector('.mtIdeas .suChips'),e=>edit({entries:[draft(e)]}))
  main.querySelector('h2').focus()
 }

 function edit(item){
  id=item.id||'';title=item.title||'';source=item.text||''
  rows=(item.entries?.length?item.entries:[{}]).map(e=>({...e}))
  if(menu)for(const r of rows)if(r.price)r.price=Number(String(r.price).replace(/[,원\s]/g,''))?Number(String(r.price).replace(/[,원\s]/g,'')).toLocaleString('ko-KR'):String(r.price)
  dirty=!item.id
  context=''
  write()
  main.querySelector('h2').focus({preventScroll:true})
  scrollTo({top:0,behavior:'instant'})
 }
 const hint=(r,k)=>{const e=r.example||{};return '예) '+(e[k]?(k==='price'?Number(e[k]).toLocaleString('ko-KR'):e[k]):hints[keys.indexOf(k)])}
 const input=(r,k,label,tag='input')=>{
  const at=keys.indexOf(k),common=`data-key="${k}" maxlength="${limits[at]}" aria-label="${esc(label)}" placeholder="${esc(hint(r,k))}"`
  return tag==='input'?`<input ${common} ${k==='price'?'inputmode="numeric"':''} value="${esc(r[k]??'')}">`:`<textarea rows="1" ${common}>${esc(r[k]??'')}</textarea>`
 }
 function write(){
  main.innerHTML=head(2,id?heading+' 수정':'내용 작성',menu?'손님에게 안내할 실제 금액을 입력해 주세요.':'AI가 이 답변을 그대로 말합니다. 짧은 문장이 듣기 좋습니다.')+
   (source?`<details class="mtSource" ${rows.some(r=>r.question||r.product)?'':'open'}><summary>올린 파일의 원문 보기</summary><pre>${esc(source)}</pre></details>`:'')+
   `<form novalidate><div class="mtRows ${menu?'mtPrices':''}">${rows.map((r,i)=>menu?
    `<div class="mtRow" data-i="${i}">${input(r,'product',columns[0])}${input(r,'price',columns[1])}${input(r,'description',columns[2])}<button type="button" data-drop aria-label="${i+1}번 삭제">×</button></div>`:
    `<div class="mtRow" data-i="${i}"><div class="between"><b>${i+1}</b><button type="button" data-drop aria-label="${i+1}번 삭제">삭제</button></div>
     <label>${esc(columns[1])}${input(r,'question',columns[1])}</label><label>${esc(columns[2])}${input(r,'answer',columns[2],'textarea')}</label>
     <details ${r.aliases?.length?'open':''}><summary>다른 표현·분류</summary><label>같은 뜻의 다른 질문<textarea rows="2" data-key="aliases" placeholder="한 줄에 하나씩 최대 8개">${esc((r.aliases||[]).join('\n'))}</textarea></label><label>${esc(columns[0])}${input(r,'category',columns[0])}</label></details></div>`).join('')}</div>
    <button type="button" class="suAdd" data-more ${rows.length>29?'disabled':''}>＋ ${menu?'항목':'질문'} 추가 <small>${rows.length} / 30</small></button>
    <div class="mtIdeas" hidden><h3>추천에서 더하기</h3><div class="suChips"></div></div>
    <label class="mtName">자료 이름 (선택)<input id="mtTitle" maxlength="80" value="${esc(title)}" placeholder="비워 두면 첫 항목이 이름이 됩니다."></label>
    <p class="mtTip">엑셀에서 복사한 여러 칸을 입력칸에 붙여넣을 수 있습니다. 손님에게 공개할 내용만 적어 주세요.</p>
    <div class="suFoot"><button type="button" data-back>취소</button><button class="primary">저장하고 테스트하기</button></div></form>`
  const form=main.querySelector('form'),table=form.querySelector('.mtRows')
  const grow=t=>{t.style.height='auto';t.style.height=t.scrollHeight+2+'px'}
  table.querySelectorAll('textarea').forEach(grow)
  table.oninput=e=>{
   const key=e.target.dataset.key,r=rows[e.target.closest('.mtRow').dataset.i]
   r[key]=key==='aliases'?e.target.value.split('\n').map(x=>x.trim()).filter(Boolean):e.target.value
   if(e.target.matches('textarea'))grow(e.target)
   dirty=true;preview()
  }
  table.onchange=e=>{
   const n=e.target.value.replace(/[,원\s]/g,'')
   if(e.target.dataset.key==='price'&&/^\d+$/.test(n)){
    e.target.value=Number(n).toLocaleString('ko-KR')
    rows[e.target.closest('.mtRow').dataset.i].price=e.target.value
    preview()
   }
  }
  table.onpaste=paste
  table.onclick=e=>{
   const b=e.target.closest('[data-drop]')
   if(!b)return
   rows.splice(b.closest('.mtRow').dataset.i,1)
   if(!rows.length)rows.push({})
   dirty=true;write()
  }
  $('mtTitle').oninput=e=>{title=e.target.value;dirty=true}
  form.querySelector('[data-more]').onclick=()=>{rows.push({});write();main.querySelector('.mtRow:last-child [data-key]').focus()}
  form.querySelector('[data-back]').onclick=()=>{if(leave())list()}
  form.onsubmit=submit
  ideaChips(form.querySelector('.mtIdeas .suChips'),(e,b)=>{
   if(rows.length>29)return toast('한 자료에 30개까지 담을 수 있습니다.')
   if(rows.length===1&&!keys.some(k=>rows[0][k]))rows.length=0
   rows.push(draft(e));dirty=true;write()
   main.querySelector('.mtRow:last-child [data-key="'+(menu?'price':'answer')+'"]').focus()
  })
  preview()
 }
 // Excel places rectangular selections on the clipboard as tab-separated lines.
 function paste(e){
  const cell=e.target.closest('[data-key]'),text=e.clipboardData?.getData('text/plain')||''
  if(!cell||!keys.includes(cell.dataset.key)||!text.includes('\t'))return
  e.preventDefault()
  const block=text.replace(/\r/g,'').replace(/\n+$/,'').split('\n').map(line=>line.split('\t'))
  if(block[0].join('')===columns.join('')||(!menu&&block[0].join('')==='질문답변'))block.shift()
  if(!block.length)return
  const at=Number(cell.closest('.mtRow').dataset.i)
  const col=block.every(a=>a.length===3)?0:!menu&&block.every(a=>a.length===2)?1:keys.indexOf(cell.dataset.key)
  if(at+block.length>30||block.some(a=>a.length+col>3||a.some((v,j)=>v.length>limits[col+j])))return toast('붙여넣을 행 수와 열 위치, 글자 수를 확인해 주세요.')
  if(block.some((a,i)=>a.some((_,j)=>rows[at+i]?.[keys[col+j]]))&&!confirm('선택한 범위의 기존 내용을 바꿀까요?'))return
  block.forEach((a,i)=>{
   rows[at+i]||={}
   a.forEach((v,j)=>{rows[at+i][keys[col+j]]=v.trim()})
  })
  dirty=true;write()
 }
 function submit(e){
  e.preventDefault()
  const need=menu?['product','price']:['question','answer'],entries=[]
  for(const [i,r] of rows.entries()){
   const row=Object.fromEntries(keys.map(k=>[k,String(r[k]??'').trim()]))
   if(!keys.some(k=>row[k])&&!r.aliases?.length)continue
   const blank=need.find(k=>!row[k])
   if(blank||menu&&!/^[\d,]+\s*원?$/.test(row.price)){
    const key=blank||'price'
    main.querySelector(`[data-i="${i}"] [data-key="${key}"]`).focus()
    return toast(`${i+1}번의 ${columns[keys.indexOf(key)]} 항목을 ${blank?'입력해 주세요.':'숫자로 입력해 주세요.'}`)
   }
   if(r.aliases?.length>8)return toast(`${i+1}번의 다른 표현은 8개까지 입력할 수 있습니다.`)
   if(!menu)row.aliases=r.aliases||[]
   entries.push(row)
  }
  if(!entries.length)return toast('한 개 이상 입력해 주세요.')
  save('publish',{kind,id,title:title.trim()||(entries[0].product||entries[0].question).slice(0,80),entries})
 }
 async function save(action,data){
  if(busy)return
  busy=true;main.inert=true
  try{
   const r=await call(action,data)
   if(!body.isConnected)return
   state.revision=r.revision;items=r.materials;context=''
   list()
   toast(action==='publish'?'저장했습니다. 바로 질문해 보세요.':'자료를 삭제했습니다.')
   if(action==='publish'&&innerWidth<=1080)side.scrollIntoView({block:'start'})
  }catch(e){toast(e.message)}
  finally{busy=false;main.inert=false}
 }

 const bubble=(text,cls='')=>`<p class="${cls}">${esc(text)}</p>`
 function preview(){
  const talk=rows.filter(r=>r.product||r.question).map(r=>{
   if(!menu)return bubble(r.question,'me')+(r.answer?bubble(r.answer):bubble('답변을 입력해 주세요.','empty'))
   const code=r.product.trim().charCodeAt(r.product.trim().length-1)-0xac00,name=r.product.trim()+(code>=0&&code<11172&&code%28?'은':'는')
   return bubble(name+' 얼마인가요?','me')+(r.price?bubble(`${name} ${String(r.price).replace(/\s*원$/,'')}원입니다. ${r.description||''}`.trim()):bubble('금액을 입력해 주세요.','empty'))
  }).join('')
  side.innerHTML=`<div class="between"><h3>통화 미리보기</h3><span class="tag">${esc(sector)}</span></div><div class="suTalk">${talk||bubble('입력하면 대화가 만들어집니다.','empty')}</div>`
 }
 function testPanel(){
  const asks=own().filter(t=>!t.paused).flatMap(t=>t.entries.map(e=>e.question)).slice(0,12)
  side.innerHTML=`<h3>${svg('mic')} AI 답변 테스트</h3><div class="suTalk" id="mtTalk" aria-live="polite">${bubble('등록한 내용을 손님처럼 물어보세요.')}</div>
   <div class="suIdeas">${asks.map(q=>`<button type="button">${esc(q)}</button>`).join('')}</div>
   <form id="mtAsk"><input name="question" maxlength="160" required aria-label="직접 질문" placeholder="직접 질문하기"><button class="primary">질문</button></form>
   <div class="suLinks"><span></span><button type="button" data-view="상담 테스트">전화로 테스트 →</button></div>`
  const ask=$('mtAsk'),talk=$('mtTalk')
  for(const b of side.querySelectorAll('.suIdeas button'))b.onclick=()=>test(b.textContent)
  ask.onsubmit=e=>{e.preventDefault();test(ask.elements.question.value)}
  async function test(question){
   if(!question.trim()||busy)return
   if(!state.values)return toast('홈에서 가게 정보를 먼저 저장해 주세요.')
   busy=true;ask.reset()
   talk.insertAdjacentHTML('beforeend',bubble(question,'me')+'<div class="suReply"><p>답변을 찾고 있습니다…</p></div>')
   const box=talk.lastElementChild
   talk.scrollTop=talk.scrollHeight
   try{
    const r=await call('ask',{question:question.trim(),context})
    if(!box.isConnected)return
    context=r.context||''
    box.innerHTML=bubble(r.answer)+`<small>${esc(r.source||r.topic)}</small>`
    if(r.pending)localReviewButton(box,r.pending)
    localFeedback(box,r,call)
   }catch(e){box.textContent=e.message}
   finally{busy=false;talk.scrollTop=talk.scrollHeight}
  }
 }

 file.onchange=async()=>{
  const f=file.files[0]
  file.value=''
  if(!f||!leave())return
  if(f.size>409600)return toast('400KB 이하 파일을 선택해 주세요.')
  busy=true;main.inert=true
  try{
   const content=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.onerror=()=>reject(reader.error)
    reader.readAsDataURL(f)
   })
   const r=await call('preview',{name:f.name,content})
   const pack={...r,title:f.name.replace(/\.[^.]+$/,'').slice(0,80)}
   const target=r.layout||(menu?'상담 자료':tab)
   busy=false;dirty=false
   if(target!==tab)return business(target,{imported:pack})
   takeFile(pack)
  }catch(e){toast(e.message)}
  finally{busy=false;main.inert=false}
 }
 function takeFile(pack){
  edit(pack)
  toast(pack.entries.length?pack.entries.length+'개 항목을 불러왔습니다. 확인하고 저장해 주세요.':'원문을 보면서 질문과 답변을 작성해 주세요.')
 }
 const target=items.find(x=>x.id===documentId)
 if(imported)takeFile(imported)
 else if(target)edit(target)
 else list()
}
