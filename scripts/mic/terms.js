'use strict'
;(()=>{
 const ui=id=>el('terms'+id)
 const labels={restore:'기본 복원',add:'직접 등록',edit:'수정',delete:'삭제',approve:'등록',reject:'제외',reopen:'재검토'}
 const origins={default:'기본 용어',manual:'직접 등록',candidate:'자동 수집 승인'}
 let data=null,ticket=0,busy=false
 function status(text,error=false){
  ui('Status').textContent=text
  ui('Status').className=error?'termError':''
 }
 function resetSearch(){
  ui('Search').value=''
  ui('Origin').value=''
 }
 function clear(){
  ui('Dialog').close()
  ui('Import').hidden=ui('Download').hidden=true
  resetSearch()
  ticket++
  data=null
  ui('New').value=''
  ui('Body').hidden=true
  ui('Rows').replaceChildren()
  status('')
 }
 function node(tag,text){
  const element=document.createElement(tag)
  element.textContent=text
  return element
 }
 function action(text,fn){
  const btn=node('button',text)
  btn.type='button'
  btn.onclick=fn
  return btn
 }
 function capacity(){
  if(!data)return
  const sector=ui('Sector').value
  ui('New').disabled=ui('Add').querySelector('button').disabled=!sector
  if(!sector){
   ui('Limit').textContent='직접 등록하려면 업종을 선택하세요.'
   return
  }
  ui('Limit').textContent=sector+' · 다음 대화부터 적용'
 }
 function pagination(){
  const {page,pages}=data
  const bar=ui('Pages')
  bar.replaceChildren()
  bar.hidden=pages<=1
  if(bar.hidden)return
  function link(text,n){
   const button=action(text,()=>load('',n,true))
   button.disabled=n<1||n>pages||n===page
   if(text===String(page))button.setAttribute('aria-current','page')
   bar.append(button)
  }
  link('처음',page===1?0:1)
  link('이전',page-1)
  const start=Math.max(1,Math.min(page-2,pages-4))
  for(let n=start;n<=Math.min(pages,start+4);n++)link(String(n),n)
  link('다음',page+1)
  link('끝',page===pages?pages+1:pages)
 }
 function editor(card,row,edit){
  const form=document.createElement('form')
  const input=node('input','')
  input.value=edit?row.term:row.word
  input.maxLength=12
  input.required=true
  input.pattern='[가-힣]{1,12}'
  input.setAttribute('aria-label',row.sector+' '+input.value+' '+(edit?'수정할':'등록할')+' 단어')
  const save=node('button',edit?'저장':'사전 등록')
  save.className='atPrimary'
  form.append(input,save,action(edit?'취소':'제외',()=>edit?render():decide(row,'reject')))
  form.onsubmit=e=>{
   e.preventDefault()
   if(edit&&input.value===row.term)return render()
   decide(row,edit?'edit':'approve',input.value)
  }
  card.append(form)
  if(edit)input.select()
 }
 function render(){
  if(!data)return
  capacity()
  const filter=ui('Filter').value,sector=ui('Sector').value
  const history=filter==='history'
  const registered=filter==='dictionary'
  const list=data.rows
  for(const id of ['Search','Origin','Reset','Import','Download'])ui(id).hidden=!registered
  const query=ui('Search').value.replace(/\s/g,'').normalize()
  const origin=ui('Origin').value
  const filtered=registered&&!!(query||origin)
  ui('Reset').disabled=!ui('Search').value&&!origin
  ui('Download').disabled=!data.matched
  ui('Count').textContent=data.matched+(filtered?' / '+data.total:'')+'건'+(data.pages>1?' · '+data.page+'/'+data.pages+'쪽':'')
  pagination()
  const box=ui('Rows')
  box.replaceChildren()
  if(!list.length)box.append(node('p',filtered?'검색 결과가 없습니다. 검색어나 출처를 변경해 주세요.':filter==='pending'?'검토할 반복 실패 후보가 없습니다. 새 용어는 위에서 직접 등록하세요.':'해당 항목이 없습니다.'))
  for(const row of list){
   const card=document.createElement('section')
   box.append(card)
   const title=registered?row.term:row.word+(row.term&&row.term!==row.word?' → '+row.term:'')
   if(!sector||!registered)card.append(node('small',row.sector))
   card.append(node('strong',title))
   if(history){
    card.append(node('span',labels[row.action]+' · '+row.reviewer+' · '+dt(row)))
   }else if(filter==='removed'){
    card.append(node('span','최초 표기'),action('기본 복원',()=>decide(row,'restore')))
   }else if(registered){
    const badge=node('span',origins[row.source])
    badge.className='termOrigin '+row.source
    card.append(badge)
    if(row.word&&row.term!==row.word)card.append(node('span',(row.source==='default'?'원래 ':'후보 ')+row.word))
    const buttons=document.createElement('div')
    card.append(buttons)
    buttons.append(action('수정',()=>{buttons.remove();editor(card,row,true)}))
    const remove=action('삭제',()=>{
     buttons.replaceChildren(node('span','삭제할까요?'),action('삭제 확인',()=>decide(row,'delete')),action('취소',render))
    })
    remove.className='termError'
    buttons.append(remove)
    if(row.source==='candidate')buttons.append(action('등록 취소 후 재검토',()=>decide(row,'reopen')))
   }else{
    const stats=node('span','실패 '+row.hits+'회 · Zipformer '+row.zip_hits+'회 · SenseVoice '+row.sense_hits+'회')
    stats.title='최근 '+dt({created:row.last_seen})
    card.append(stats)
    if(filter==='pending')editor(card,row,false)
    else card.append(action('다시 검토',()=>decide(row,'reopen')))
   }
  }
 }
 async function load(notice='',page=data?.page||1,scroll=false){
  if(!['#terms','#failures'].includes(location.hash))return
  const id=++ticket
  try{
   const view=ui('Filter').value
   const params=new URLSearchParams({view,page,size:ui('Size').value})
   if(ui('Sector').options.length)params.set('sector',ui('Sector').value)
   if(view==='dictionary'){
    params.set('origin',ui('Origin').value)
    params.set('q',ui('Search').value.replace(/\s/g,'').normalize())
   }
   ui('Rows').inert=true
   const next=await api('/terms?'+params)
   if(id!==ticket)return
   if(view==='pending')window.dispatchEvent(new Event('review-changed'))
   data=next
   if(!ui('Sector').options.length)choices('termsSector',[['','전체 업종'],...next.sectors.map(s=>[s,s])])
   ui('Sector').value=next.sector
   ui('Rows').inert=false
   ui('Body').hidden=false
   render()
   status(notice)
   if(scroll)ui('Add').scrollIntoView({block:'start'})
  }catch(err){
   if(id!==ticket)return
   clear()
   status(err.message,true)
   ui('Status').append(' ',action('관리자 로그인',openAccount))
  }
 }
 async function decide(row,operation,term){
  if(busy)return
  busy=true
  ui('Body').inert=true
  ui('Reload').disabled=true
  try{
   await api('/terms',{id:row.id,source:row.source,sector:row.sector,version:row.version,action:operation,term})
   if(operation==='add'){
    resetSearch()
    ui('New').value=''
    ui('Sector').value=row.sector
    ui('Filter').value='dictionary'
   }
   await load(row.sector+' · '+(term||row.term||row.word)+' “'+labels[operation]+'” 처리 완료',operation==='add'?1:data?.page)
  }catch(err){
   status(err.message,true)
  }finally{
   busy=false
   ui('Body').inert=false
   ui('Reload').disabled=false
  }
 }
 ui('Add').onsubmit=e=>{
  e.preventDefault()
  if(ui('Sector').value)decide({sector:ui('Sector').value},'add',ui('New').value)
 }
 ui('Search').oninput=ui('Origin').onchange=ui('Filter').onchange=ui('Size').onchange=()=>load('',1)
 ui('Reset').onclick=()=>{
  resetSearch()
  load('',1)
  ui('Search').focus()
 }
 ui('Sector').onchange=()=>{
  ui('New').value=''
  load('',1)
 }
 async function download(template){
  const params=new URLSearchParams({sector:ui('Sector').value,template})
  if(!template){
   params.set('origin',ui('Origin').value)
   params.set('q',ui('Search').value.replace(/\s/g,'').normalize())
  }
  try{
   const res=await fetch('/quality/terms.xlsx?'+params)
   if(!res.ok)throw Error('다운로드에 실패했습니다. 관리자 로그인을 확인하세요.')
   const a=document.createElement('a')
   a.download=(params.get('sector')||'전체업종')+(template?'_전문용어_양식':'_통합사전')+'.xlsx'
   a.href=URL.createObjectURL(await res.blob())
   a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }catch(err){
   if(template)ui('Summary').textContent=err.message
   else status(err.message,true)
  }
 }
 let batch=null,reading=0
 const dialog=ui('Dialog')
 function resetBatch(){
  reading++
  batch=null
  ui('File').value=''
  ui('Summary').textContent=''
  ui('Preview').replaceChildren()
  ui('Commit').disabled=true
  ui('Commit').textContent='신규 등록'
 }
 ui('Download').onclick=()=>download(false)
 ui('Template').onclick=()=>download(true)
 ui('Import').onclick=()=>{
  resetBatch()
  const sector=ui('Sector').value
  ui('Scope').textContent=sector?sector+' · 업종 칸을 비워도 됩니다. 다른 업종은 등록할 수 없습니다.':'전체 업종 · 각 행에 업종을 입력하세요.'
  dialog.showModal()
 }
 dialog.onclose=resetBatch
 dialog.oncancel=e=>{if(busy)e.preventDefault()}
 ui('Close').onclick=()=>dialog.close()
 ui('File').onchange=async e=>{
  const file=e.target.files[0]
  if(!file)return
  const id=++reading
  batch=null
  ui('Preview').replaceChildren()
  ui('Commit').disabled=true
  ui('Commit').textContent='신규 등록'
  ui('Summary').textContent='파일 확인 중…'
  try{
   if(file.size>1048576||!file.name.toLowerCase().endsWith('.xlsx'))throw Error('1MB 이하의 .xlsx 파일을 선택하세요.')
   const encoded=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.onerror=()=>reject(Error('파일을 읽을 수 없습니다.'))
    reader.readAsDataURL(file)
   })
   if(id!==reading)return
   const payload={file:encoded,sector:ui('Sector').value}
   const {rows}=await api('/terms/excel',payload)
   if(id!==reading)return
   const expected=[]
   let errors=0,duplicates=0
   for(const row of rows){
    const line=node('div','')
    if(row.reason==='신규')expected.push(row.row)
    else if(row.reason==='중복'){duplicates++;line.className='duplicate'}
    else{errors++;line.className='invalid'}
    for(const text of [row.row+'행',row.sector||'—',row.term||'—',row.reason])line.append(node('span',text))
    ui('Preview').append(line)
   }
   ui('Summary').textContent='신규 '+expected.length+'건 · 중복 제외 '+duplicates+'건 · 오류 '+errors+'건'+(errors?' — 오류 행을 수정하고 다시 선택하세요.':'')
   if(!errors&&expected.length){
    batch={...payload,expected,commit:true}
    ui('Commit').textContent='신규 '+expected.length+'건 등록'
    ui('Commit').disabled=false
   }
  }catch(err){if(id===reading)ui('Summary').textContent=err.message}
  finally{if(id===reading&&!batch)ui('File').value=''}
 }
 ui('Commit').onclick=async()=>{
  if(!batch||busy)return
  busy=true
  dialog.inert=true
  try{
   const {count}=await api('/terms/excel',batch)
   dialog.close()
   resetSearch()
   await load('엑셀에서 전문용어 '+count+'건을 직접 등록했습니다.',1)
  }catch(err){
   ui('Summary').textContent=err.message
   ui('Commit').disabled=true
  }finally{
   dialog.inert=false
   busy=false
  }
 }
 ui('Reload').onclick=()=>load()
 window.addEventListener('hashchange',()=>{
  if(['#terms','#failures'].includes(location.hash)){ui('Filter').value=location.hash==='#failures'?'pending':'dictionary';load('',1)}
  else clear()
 })
 window.addEventListener('center-auth',()=>{
  if(!['#terms','#failures'].includes(location.hash))return
  if(centerAuth.login!=='admin'||centerAuth.state!=='signedIn'){
   clear()
   status('품질센터 admin 계정으로 로그인하세요.')
   ui('Status').append(' ',action('관리자 로그인',openAccount))
  }else if(!data)load()
 })
 if(location.hash==='#failures')ui('Filter').value='pending'
 load()
})()
