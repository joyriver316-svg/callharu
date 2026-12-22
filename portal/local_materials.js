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

function localLibraryHeader(body,sector,library){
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
 let state,items=[],id='',dirty=false,busy=false,context=''
 body.draftLabel=kind
 body.dirty=()=>dirty
 body.saving=()=>busy
 body.textContent='상담 자료를 불러오는 중입니다.'
 const call=(action,data={})=>api('local-shop',{action,account:state.account,revision:state.revision,...data})
 try{
  state=await api('local-shop',{action:'load'})
  items=(await call('materials')).materials
 }catch(e){body.textContent=e.message;return}
 if(!body.isConnected)return
 const sector=state.values?.sector||me.profile.sector,clinic=sector==='병원'
 const library=state.library
 localLibraryHeader(body,sector,library)
 const index=doc?0:menu?1:2
 const {titles,presets}=library
 const columns=library.columns[index],hints=library.hints[index],heading=titles[index]
 body.draftLabel=heading
 body.innerHTML=`<div id="localShop" class="lm">
  <div class="lsLayout"><div class="lmColumn">
  <section><h2>${heading}</h2>
   <p>${scenario?'상황별로 고객에게 들려줄 문구를 적어 주세요. 예약이나 직원 연결은 실행되지 않습니다.':clinic&&menu?'병원에서 확인한 비용을 입력하세요. 샘플의 빈 비용은 입력하거나 해당 행을 삭제해 주세요.':menu?'샘플 금액을 실제 금액으로 바꿔 주세요. 세 번째 열은 선택 사항입니다.':'자주 묻는 질문과 답변을 적어 주세요. 첫 번째 열은 비워도 됩니다.'}</p>
   ${!state.values?'<div class="lmNotice">등록하려면 홈에서 먼저 기본 정보를 저장하세요. <button data-view="내 홈">홈으로 →</button></div>':''}
   <div class="lmSamples"><small>엑셀 샘플</small>${['가게 안내서','메뉴 및 가격표','상담 시나리오'].map((n,i)=>`<button data-sample="${n}">↓ ${titles[i]}</button>`).join('')}</div>
   <div class="lmUpload"><button type="button" id="lmPick">파일 불러오기</button><small>${menu?'Excel':'Excel, Word, PDF, TXT'} / 400KB 이하</small>
   <input hidden type="file" id="lmFile" accept="${menu?'.xlsx':'.xlsx,.docx,.pdf,.txt'}"></div>
   <details class="lmHelp"><summary>입력 방법</summary><small>한 줄에 한 항목씩 최대 30행까지 입력하세요. 엑셀에서 여러 셀을 복사해 아래 표에 붙여넣을 수 있습니다. ${menu?'금액은 원 단위로 적어 주세요.':'질문은 160자, 답변은 350자까지 입력할 수 있습니다. 기존 질문과 답변 두 열짜리 엑셀도 지원합니다. Word, PDF, TXT는 질문과 답변 앞에 각각 ‘질문:’과 ‘답변:’을 적어 주세요. 스캔 이미지는 지원하지 않습니다.'}</small></details>
   <details id="lmOriginal" hidden><summary>읽어 온 원문 확인</summary><pre></pre></details>
   <form id="lmEditor">
   ${scenario?`<label>상황 선택<select id="lmPreset"><option value="">직접 작성</option>${Object.keys(presets).map(n=>`<option>${n}</option>`).join('')}</select></label>`:''}
   <label>자료 이름<input id="lmTitle" maxlength="80" placeholder="비워 두면 첫 항목을 이름으로 사용합니다."></label>
   <table class="lmSheet" aria-label="상담 자료 직접 입력"><thead><tr><th>#</th>${columns.map(c=>`<th>${c}</th>`).join('')}<th>삭제</th></tr></thead><tbody id="lmRows"></tbody></table>
   <div class="lsTools"><button type="button" id="lmAdd">＋ 행 추가</button><small id="lmCount"></small></div>
   <small>고객에게 공개할 내용만 입력하세요. 원본 파일은 저장하지 않습니다.</small>
   <div class="lsTools"><button type="button" id="lmClear">새로 작성</button><button class="lsPrimary" id="lmSave" ${state.values?'':'disabled'}>저장하고 적용하기</button></div>
   </form><small role="status" id="lmStatus"></small>
  </section>
  <section><h2 id="lmHeading"></h2><div id="lmList"></div></section>
  </div><aside id="lsTest"><section>
   <h2>${svg('mic')} AI 답변 테스트</h2>
   <p>저장한 질문을 선택하거나 직접 물어보세요.</p>
   <div id="lsIdeas"></div><div id="lsAnswer" aria-live="polite"></div>
   <form id="lsAsk"><input name="question" maxlength="160" required placeholder="직접 질문해 보세요" aria-label="직접 질문"><button class="lsPrimary">질문</button></form>
   <div class="lsTools"><button id="lmReset">새 대화</button><button data-view="상담 테스트">전화 상담 테스트 →</button></div>
   <small>이 PC에 저장한 기본 정보와 상담 자료를 사용합니다.</small>
  </section></aside></div></div>`
 const form=$('lmEditor'),rows=$('lmRows'),title=$('lmTitle'),status=$('lmStatus'),file=$('lmFile')
 const ask=$('lsAsk'),answer=$('lsAnswer'),ideas=$('lsIdeas')
 const btn=(text,fn)=>{
  const b=document.createElement('button')
  b.type='button';b.textContent=text;b.onclick=fn
  return b
 }
 const replaceOK=()=>!busy&&(!dirty||confirm('현재 작성 중인 내용을 지우고 계속할까요?'))
 function count(){
  $('lmCount').textContent=rows.children.length+' / 30행'
  $('lmAdd').disabled=rows.children.length>=30
  Array.from(rows.children).forEach((tr,i)=>{
   tr.querySelector('th').textContent=i+1
   tr.querySelector('button').setAttribute('aria-label',(i+1)+'행 삭제')
   tr.querySelectorAll('[data-col]').forEach((input,j)=>input.setAttribute('aria-label',(i+1)+'행 '+columns[j]))
  })
 }
 function add(entry={}){
  const tr=document.createElement('tr')
  tr.className='lmEntry'
  tr.innerHTML='<th scope="row"></th>'+keys.map((k,i)=>`<td data-label="${columns[i]}"><textarea rows="2" data-col="${k}" maxlength="${limits[i]}" placeholder="${rows.children.length===0?hints[i]:''}"></textarea></td>`).join('')+'<td></td>'
  tr.querySelectorAll('[data-col]').forEach((input,i)=>{
   input.value=entry[keys[i]]??''
   if(menu&&i===1)input.inputMode='numeric'
  })
  if(!menu){
   const more=document.createElement('details')
   more.innerHTML='<summary>다른 표현</summary><textarea rows="2" aria-label="다른 질문 표현" placeholder="한 줄에 하나씩 최대 8개"></textarea>'
   more.querySelector('textarea').value=(entry.aliases||[]).join('\n')
   if(entry.aliases?.length)more.open=true
   tr.children[2].append(more)
  }
  const del=btn('×',()=>{
   if(rows.children.length===1){tr.querySelectorAll('textarea').forEach(x=>x.value='')}
   else tr.remove()
   dirty=true;count()
  })
  del.title='행 삭제'
  tr.lastElementChild.append(del);rows.append(tr);count()
  return tr
 }
 function readRow(tr){
  const values=Object.fromEntries([...tr.querySelectorAll('[data-col]')].map(c=>[c.dataset.col,c.value.trim()]))
  if(!menu)values.aliases=tr.querySelector('details textarea').value.split('\n').map(x=>x.trim()).filter(Boolean)
  return values
 }
 // Excel places rectangular selections on the clipboard as tab-separated lines.
 rows.onpaste=e=>{
  const cell=e.target.closest('[data-col]')
  const text=e.clipboardData?.getData('text/plain')||''
  if(!cell||!text.includes('\t'))return
  e.preventDefault()
  const block=text.replace(/\r/g,'').replace(/\n+$/,'').split('\n').map(line=>line.split('\t'))
  if(block[0].join('')===columns.join('')||(!menu&&block[0].join('')==='질문답변'))block.shift()
  if(!block.length)return
  const start=Array.from(rows.children).indexOf(cell.closest('tr'))
  const col=!menu&&block.every(a=>a.length===2)?1:keys.indexOf(cell.dataset.col)
  if(start+block.length>30||block.some(a=>a.length+col>3||a.some((v,j)=>v.length>limits[col+j])))return toast('붙여넣을 행 수와 열 위치, 글자 수를 확인해 주세요.')
  if(block.some((a,i)=>a.some((_,j)=>rows.children[start+i]?.querySelectorAll('[data-col]')[col+j].value))&&!confirm('선택한 범위의 기존 내용을 바꿀까요?'))return
  block.forEach((a,i)=>{
   const tr=rows.children[start+i]||add()
   a.forEach((v,j)=>tr.querySelectorAll('[data-col]')[col+j].value=v)
  })
  dirty=true
 }
 function edit(item={}){
  id=item.id||'';title.value=item.title||'';rows.replaceChildren()
  if(file){file.value='';$('lmOriginal').hidden=true;$('lmOriginal').querySelector('pre').textContent=''}
  if(scenario)$('lmPreset').value=''
  for(const entry of item.entries||[{},{},{}])add(entry)
  $('lmSave').textContent=id?'수정하고 적용하기':'저장하고 적용하기'
  status.textContent='';dirty=false
 }
 function list(){
  const group=items.filter(t=>doc?['문서','자주 묻는 질문'].includes(t.kind):t.kind===kind),node=$('lmList')
  node.replaceChildren();ideas.replaceChildren()
  $('lmHeading').textContent='등록한 '+heading+' · '+group.length
  if(!group.length)node.textContent='아직 등록한 자료가 없습니다.'
  for(const item of group){
   const line=document.createElement('div')
   line.className='lmLine'
   const name=document.createElement('strong')
   name.textContent=(item.kind==='자주 묻는 질문'?'[FAQ] ':'')+item.title+' · '+item.entries.length+'건'+(item.paused?' (가게 변경 후 재확인 필요)':'')
   line.append(name,btn('수정',()=>{if(replaceOK()){edit(item);title.focus()}}),
    btn('삭제',()=>{if(!busy&&confirm('“'+item.title+'” 자료를 삭제할까요?'))save('remove',{id:item.id})}))
   node.append(line)
   if(!item.paused)for(const e of item.entries)ideas.append(btn(e.question,()=>test(e.question)))
  }
 }
 async function save(action,data){
  if(busy)return
  busy=true;form.inert=true;status.textContent='저장하고 있습니다.'
  try{
   const r=await call(action,data)
   state.revision=r.revision;items=r.materials
   if(action==='publish'||id===data.id)edit()
   list();context='';answer.replaceChildren()
   status.textContent=action==='publish'?'저장했습니다. AI 답변 테스트에서 질문해 보세요.':'자료를 삭제했습니다.'
   toast(status.textContent)
  }catch(e){status.textContent=e.message;toast(e.message)}
  finally{busy=false;form.inert=false}
 }
 form.oninput=e=>{if(e.target.id!=='lmPreset')dirty=true}
 form.onsubmit=e=>{
  e.preventDefault()
  const entries=[]
  for(const tr of rows.children){
   const row=readRow(tr)
   if(!keys.some(k=>row[k])&&!row.aliases?.length)continue
   for(const i of menu?[0,1]:[1,2]){
    if(!row[keys[i]]){
     tr.querySelectorAll('[data-col]')[i].focus()
     return toast(tr.querySelector('th').textContent+'행의 '+columns[i]+' 항목을 입력해 주세요.')
    }
   }
   entries.push(row)
  }
  if(!entries.length)return toast('한 행 이상 입력해 주세요.')
  const label=title.value.trim()||(entries[0].product||entries[0].question).slice(0,80)
  save('publish',{kind,id,title:label,entries})
 }
 $('lmAdd').onclick=()=>{add().querySelector('[data-col]').focus();dirty=true}
 $('lmPick').onclick=()=>file.click()
 $('lmClear').onclick=()=>{if(replaceOK())edit()}
 for(const b of body.querySelectorAll('[data-sample]'))b.onclick=()=>downloadMaterial(call,b.dataset.sample)
 if(scenario)$('lmPreset').onchange=e=>{
  const name=e.target.value
  if(!name){if(replaceOK())edit();return}
  if(!replaceOK()){e.target.value='';return}
  const [question,answer]=presets[name]
  edit({title:name,entries:[{category:name,question,answer}]})
  e.target.value=name;dirty=true
 }
 file.onchange=async()=>{
  const f=file.files[0]
  file.value=''
  if(!f||!replaceOK())return
  if(f.size>409600)return toast('400KB 이하 파일을 선택해 주세요.')
  busy=true;form.inert=true;file.disabled=true
  try{
   const content=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.onerror=()=>reject(reader.error)
    reader.readAsDataURL(f)
   })
   const r=await call('preview',{name:f.name,content})
   const packageData={...r,title:f.name.replace(/\.[^.]+$/,'').slice(0,80)}
   if(r.layout&&r.layout!==tab){
    dirty=false;busy=false
    return business(r.layout,{imported:packageData})
   }
   if(menu&&!r.layout){
    dirty=false;busy=false
    return business('상담 자료',{imported:packageData})
   }
   takeFile(packageData)
  }catch(e){toast(e.message)}
  finally{busy=false;form.inert=false;file.disabled=false}
 }
 async function test(question){
  if(!question.trim()||busy)return
  if(dirty)return toast('작성 중인 자료를 먼저 저장해 주세요.')
  if(!state.values)return toast('홈에서 가게 정보를 먼저 저장해 주세요.')
  busy=true;answer.textContent='답변을 찾고 있습니다.'
  try{
   const r=await call('ask',{question,context})
   context=r.context||''
   answer.innerHTML='<p>'+esc(question)+'</p><strong>'+esc(r.answer)+'</strong><small>'+esc(r.source||r.topic)+'</small>'
   if(r.pending)localReviewButton(answer,r.pending)
   localFeedback(answer,r,call)
   ask.reset()
  }catch(e){answer.textContent=e.message}
  finally{busy=false}
 }
 ask.onsubmit=e=>{e.preventDefault();test(ask.elements.question.value)}
 $('lmReset').onclick=()=>{if(!busy){context='';answer.replaceChildren();ask.reset()}}
 function takeFile(r){
  edit({title:r.title,entries:r.entries.length?r.entries:[{}]})
  const original=$('lmOriginal')
  original.hidden=false;original.open=!r.entries.length;original.querySelector('pre').textContent=r.text
  dirty=true
  toast(r.entries.length?r.entries.length+'개 항목을 불러왔습니다. 저장 전에 확인해 주세요.':'원문을 참고해 질문과 답변을 작성해 주세요.')
 }
 if(imported)takeFile(imported)
 else edit(items.find(x=>x.id===documentId))
 list()
}
