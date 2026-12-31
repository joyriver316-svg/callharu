(()=>{
 const $=id=>document.getElementById('fx'+id)
 const room=document.getElementById('fixedRoom')
 let data,selected,sector,pending=false
 const status=text=>$('Status').textContent=text
 const btn=(label,click)=>{
  const b=document.createElement('button')
  b.type='button';b.textContent=label;b.onclick=click
  return b
 }
 async function request(url,options){
  const opts={...options}
  if(key&&(url.startsWith('/questions')||review))opts.headers={...opts.headers,'X-S01-Review':key}
  const res=await fetch('/quality/fixed'+url,opts)
  const body=await res.json()
  if(!res.ok)throw Object.assign(Error(body.detail||'처리할 수 없습니다.'),{code:res.status})
  if(options?.method==='POST')window.dispatchEvent(new Event('review-changed'))
  return body
 }
 function busy(value){
  room.dataset.busy=String(value)
  pending=value
  room.querySelectorAll('button,input,select,textarea').forEach(node=>node.disabled=value)
 }
 function mode(){
  $('Extra').hidden=$('Mode').value==='fixed'
  $('Follow').required=!$('Extra').hidden
 }
 let draftURL
 function stopAudio(){
  $('Player').pause()
  if(draftURL)URL.revokeObjectURL(draftURL)
  draftURL=null
 }
 function edit(row){
  selected=row
  stopAudio()
  $('Player').removeAttribute('src')
  $('Player').hidden=!row?.ready
  if(row?.ready)$('Player').src='/quality/fixed/audio?'+new URLSearchParams({sector,key:row.id})
  $('Name').value=row?.name||''
  $('Text').value=row?.text||''
  $('Aliases').value=row?.aliases.join('\n')||''
  $('Aliases').required=!row?.base
  $('Base').textContent=row?.base?'기본 질문은 유지됩니다. 추가 표현을 입력하세요.':'띄어쓰기와 문장 부호를 제외한 전체 질문을 비교합니다.'
  $('Mode').value=row?.follow?'hybrid':'fixed'
  $('Follow').value=row?.follow||''
  $('Delete').hidden=!row
  mode()
  render()
 }
 function render(){
  if(!data)return
  const q=$('Search').value.replace(/\s/g,'').toLowerCase()
  const rows=data.rows.filter(r=>[r.name,r.text,...r.aliases].join(' ').replace(/\s/g,'').toLowerCase().includes(q))
  $('Rows').replaceChildren()
  $('Count').textContent=rows.length+'개'
  for(const row of rows){
   const card=btn('',()=>{status(''); edit(row)})
   card.className='fxCard'
   card.setAttribute('aria-pressed',String(selected?.id===row.id))
   const name=document.createElement('b'), stats=document.createElement('small'), line=document.createElement('span')
   name.textContent=row.name
   stats.textContent=[row.base?'기본':'직접 등록',row.ready?(row.follow?'AI 추가':'고정'):'음성 필요',row.hits+'회',row.avg==null?'—':row.avg+'ms'].join(' · ')
   line.textContent=row.text
   card.append(name,stats,line)
   $('Rows').append(card)
  }
  if(!rows.length)$('Rows').textContent='일치하는 답변이 없습니다.'
  $('Removed').replaceChildren(...data.deleted.map(r=>btn(r.id+' 복원',()=>change('restore',r))))
 }
 async function load(next,id){
  const result=await request('?'+new URLSearchParams({sector:next}))
  sector=next; data=result
  $('Sector').replaceChildren(...data.sectors.map(s=>new Option(s,s)))
  $('Sector').value=sector
  $('Search').value=''
  edit(data.rows.find(r=>r.id===id)||data.rows[0])
  $('Rows').querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'})
 }
 async function run(fn){
  if(pending)return
  busy(true)
  try{await fn()}catch(e){status(e.message);$('Sector').value=sector||''}
  finally{busy(false)}
 }
 function change(action,row=selected){
  const payload={sector,action,id:row?.id,version:row?.version}
  if(review)payload.review={id:review.id,revision:review.revision}
  if(action==='save')Object.assign(payload,{name:$('Name').value,text:$('Text').value,
   aliases:$('Aliases').value.split('\n').map(s=>s.trim()).filter(Boolean),follow:$('Extra').hidden?'':$('Follow').value})
  run(async()=>{
   status(action==='save'?qualityHostLabel+'에서 음성 생성 및 검증 중…':'처리 중…')
   const result=await request('',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
   if(review){
    await queue(page)
    status('승인했습니다. 다음 질문부터 등록한 답변을 사용합니다.')
    return
   }
   await load(sector,result.id)
   status(action==='save'?'저장했습니다. 아래에서 새 음성을 들어보세요.':action==='restore'?'기본 답변을 복원했습니다.':'삭제했습니다.')
  })
 }
 let requestedSector=''
 window.fixedPage=async (route,scope)=>{
  resetReview()
  const next=requestedSector||scope
  requestedSector=''
  if(route==='coverage')return showStats()
  await run(()=>load(next))
  if(route==='questions'&&location.hash==='#questions')openQueue(next)
 }
 window.clearReview=resetReview
 room.oncancel=e=>{if(pending)e.preventDefault()}

 $('Text').oninput=()=>{stopAudio();$('Player').hidden=true}
 $('Preview').onclick=()=>run(async()=>{
  stopAudio()
  status('음성 생성 중…')
  const res=await fetch('/quality/fixed/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:$('Text').value})})
  if(!res.ok)throw Error((await res.json()).detail||'미리 듣기에 실패했습니다.')
  draftURL=URL.createObjectURL(await res.blob())
  $('Player').src=draftURL
  $('Player').hidden=false
  status('작성 중인 답변입니다. 저장하면 상담에 반영됩니다.')
  await $('Player').play()
 })
 $('Close').onclick=()=>room.close()
 $('Form').onsubmit=e=>{e.preventDefault();change('save')}
 $('Delete').onclick=()=>{if(confirm(selected.name+' 답변을 삭제할까요?'))change('delete')}
 $('New').onclick=()=>{status('');edit(null);$('Name').focus()}
 $('Mode').onchange=mode
 $('Sector').onchange=()=>run(async()=>{await load($('Sector').value);status('')})
 $('Search').oninput=render
 let key='',review=null,page=1
 function panel(name){
  stopAudio()
  status('')
  review=null
  $('Decision').hidden=true
  $('Editor').classList.remove('fxApproving')
  $('Save').textContent='저장 및 음성 생성'
  for(const [section,tab] of [['Editor','List'],['Analytics','Stats'],['Inbox','Review']]){
   $(section).hidden=name!==section
   $(tab).setAttribute('aria-pressed',String(section===name))
  }
 }
 const showStats=()=>run(async()=>{
  panel('Analytics')
  const rows=await request('/stats?days='+$('Days').value)
  const sum=field=>rows.reduce((n,r)=>n+r[field],0)
  const total=sum('total'),hits=sum('fixed')+sum('hybrid')
  $('Summary').textContent=total?'전체 적중률 '+(100*hits/total).toFixed(1)+'%　·　'+total+'건 중 '+hits+'건 적중　·　미등록 '+sum('miss')+'건':'해당 기간에 집계된 질문이 없습니다.'
  $('Rates').replaceChildren()
  for(const r of rows){
   const row=$('Rates').insertRow()
   for(const value of [r.sector,r.total,r.fixed,r.hybrid,r.miss,r.unavailable]){
    row.insertCell().textContent=value
   }
   const rate=row.insertCell()
   rate.textContent=r.rate==null?'—':r.rate.toFixed(1)+'%'
   if(r.total){
    const bar=document.createElement('progress')
    bar.max=100;bar.value=r.rate
    rate.append(bar)
   }
   row.insertCell().append(btn(r.pending+'건 보기',()=>{requestedSector=r.sector;location.hash='questions'}))
  }
 })
 async function queue(n=1){
  panel('Inbox')
  $('Questions').replaceChildren()
  $('Queue').hidden=true
  $('Unlock').hidden=true
  const params=new URLSearchParams({sector:$('Industry').value,state:$('State').value,q:$('Query').value,page:n})
  let result
  try{result=await request('/questions?'+params)}
  catch(e){
   if(e.code!==403)throw e
   $('Unlock').hidden=false
   if(key)status('관리자 코드를 확인하세요.')
   key=''
   return
  }
  $('Queue').hidden=false
  page=result.page
  $('Info').textContent=result.total?'총 '+result.total+'개 · 수집 횟수가 많은 순서입니다.':'해당 질문이 없습니다.'
  $('Page').textContent=page+' / '+Math.max(1,Math.ceil(result.total/10))
  $('Prev').hidden=page===1
  $('Next').hidden=page*10>=result.total
  const state=$('State').value
  for(const item of result.rows){
   const box=document.createElement('div'),line=document.createElement('div')
   box.className='fxQuestion'
   const label=document.createElement('b'),meta=document.createElement('small')
   label.textContent=item.question
   meta.textContent=item.hits+'회 · 마지막 질문 '+item.last+(item.reviewed?' · 처리 '+item.reviewed:'')
   line.append(label,meta);box.append(line)
   if(state==='pending'){
    box.append(btn('검토 및 등록',()=>approve(item)),btn('제외',()=>decide(item,'exclude')))
   }else if(state==='excluded')box.append(btn('검토 복귀',()=>decide(item,'reopen')))
   else box.append(btn('답변 보기',()=>run(async()=>{
    panel('Editor')
    await load($('Industry').value,item.answer_id)
    if(selected?.id!==item.answer_id){edit(null);status('등록했던 답변이 삭제되었습니다.')}
   })))
   box.append(btn('삭제',()=>decide(item,'remove')))
   $('Questions').append(box)
  }
 }
 function openQueue(next){
  if(!data)return
  $('Industry').replaceChildren(...data.sectors.map(s=>new Option(s,s)))
  $('Industry').value=next
  $('Query').value=''
  $('State').value='pending'
  run(()=>queue())
 }
 function decide(item,action){
  if(action==='remove'&&!confirm('수집한 질문 기록을 삭제할까요?'))return
  run(async()=>{
   await request('/questions',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:item.id,revision:item.revision,action,sector:$('Industry').value})})
   await queue(page)
  })
 }
 function link(){
  const row=data.rows.find(r=>r.id===$('Link').value)
  edit(row)
  $('Aliases').value=[...(row?.aliases||[]),review.question].join('\n')
  $('Delete').hidden=true
  $('Save').textContent='승인 및 등록'
 }
 function approve(item){
  run(async()=>{
   await load($('Industry').value)
   panel('Editor')
   review=item
   $('Decision').hidden=false
   $('Editor').classList.add('fxApproving')
   $('Prompt').textContent=sector+' · '+item.question+' ('+item.hits+'회)'
   $('Link').replaceChildren(new Option('새 고정 답변 등록',''),...data.rows.map(r=>new Option('기존 답변 · '+r.name,r.id)))
   link()
  })
 }
 function resetReview(){
  key=''
  $('Key').value=''
  $('Questions').replaceChildren()
  $('Prompt').textContent=''
  if(review)edit(null)
  panel('Editor')
 }
 $('Unlock').onsubmit=e=>{
  e.preventDefault()
  key=$('Key').value.trim()
  $('Key').value=''
  run(()=>queue())
 }
 $('Stats').onclick=$('Refresh').onclick=$('Days').onchange=showStats
 $('List').onclick=()=>run(async()=>{panel('Editor');await load(sector)})
 $('Review').onclick=()=>openQueue(sector)
 $('Industry').onchange=$('State').onchange=$('Find').onclick=()=>run(()=>queue())
 $('Query').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();run(()=>queue())}}
 $('Prev').onclick=()=>run(()=>queue(page-1))
 $('Next').onclick=()=>run(()=>queue(page+1))
 $('Link').onchange=link
 $('Cancel').onclick=()=>run(()=>queue(page))
 $('Lock').onclick=()=>{resetReview();location.hash='coverage'}
 room.onclose=resetReview
})()
