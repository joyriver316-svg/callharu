(() => {
 'use strict'
 const el = name => document.getElementById('ir-'+name)
 const languages = {ko:'한국어', en:'영어', ja:'일본어', 'zh-Hans':'중국어 간체', 'zh-Hant':'중국어 번체', vi:'베트남어', th:'태국어'}
 const states = {pending:'검토 대기',active:'등록 완료',rejected:'반려',revoked:'등록 해제'}
 const audio = el('audio')
 let selected, offset=0, busy=false, media, listened=false
 const filters = () => ({scope:el('scope').value, language:el('language').value, status:el('status').value})
 let current=filters()
 const values = () => ({
  intent:el('intent').value.trim(), text:el('text').value.trim(),
  aliases:el('aliases').value.split('\n').map(s=>s.trim()).filter(Boolean)
 })
 const dirty = () => selected && (selected.intent!==values().intent || selected.text!==values().text ||
                                    selected.aliases.join('\n')!==values().aliases.join('\n'))
 const leave = () => !dirty() || confirm('저장하지 않은 수정 내용을 버릴까요?')
 const status = (text,error=false) => {
  el('message').textContent=text
  el('message').classList.toggle('ir-error',error)
 }
 async function request(action,extra={}) {
  const body = {action,...extra}
  if(action!=='list') Object.assign(body,{id:selected.id,version:selected.version,scope:selected.scope})
  const response=await fetch('/quality/intent-reviews',{
   method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
  })
  if(!response.ok) {
   const data=await response.json().catch(()=>({}))
   throw Error(typeof data.detail==='string'?data.detail:'개발 품질센터 연결과 로그인 상태를 확인하세요.')
  }
  return action==='listen'?response.blob():response.json()
 }
 async function run(fn) {
  if(busy) return
  busy=el('controls').disabled=el('refresh').disabled=true
  status('불러오는 중…')
  try {
   const result=await fn()
   status(result||'')
  } catch(e) {status(e.message,true)}
  finally {busy=el('controls').disabled=el('refresh').disabled=false}
 }
 function clearAudio(){
  audio.pause()
  audio.hidden=true
  audio.removeAttribute('src')
  if(media)URL.revokeObjectURL(media)
  media=null
  listened=false
 }
 function check() {
  if(!selected)return
  const editable=selected.status==='pending'&&!selected.stale
  el('generate').disabled=!values().intent || !values().text
  el('register').disabled=!editable || !listened || dirty()
  audio.hidden=!media || dirty()
  if(audio.hidden) audio.pause()
  el('note').textContent=selected.stale?'매장 자료가 변경되어 사용할 수 없습니다. 새로 수집한 답변을 검토하세요.':
   !editable?'':dirty()||!media?'문구를 확인한 뒤 음원을 생성하세요.':
   listened?'음원을 확인했습니다. 등록하면 개발 전화에 바로 적용됩니다.':'음원을 끝까지 들으면 등록 버튼이 활성화됩니다.'
 }
 async function select(row) {
  clearAudio()
  selected=row
  for(const button of el('list').children)button.setAttribute('aria-pressed',String(button.dataset.id===row.id))
  const edit=row.status==='pending'&&!row.stale
  el('info').textContent=[row.shop,languages[row.language],row.model,states[row.status],new Date(row.last).toLocaleString('ko-KR')].join(' · ')
  el('question').textContent=row.question
  el('facts').replaceChildren(...row.evidence.map(ref=>{
   const li=document.createElement('li')
   li.textContent=ref
   return li
  }))
  el('source').textContent=row.language==='ko'?'':'한국어 답변  '+row.answer
  if(row.original!==row.text)el('source').textContent+='\n생성 당시 답변  '+row.original
  el('source').hidden=!el('source').textContent
  el('intent').value=row.intent
  el('aliases').value=row.aliases.join('\n')
  el('label').textContent=languages[row.language]+' 답변'
  el('text').value=row.text
  for(const id of ['text','aliases','intent'])el(id).readOnly=!edit
  el('generate').hidden=el('register').hidden=!edit
  el('close').hidden=!['pending','active'].includes(row.status)
  el('close').textContent=row.status==='active'?'등록 해제':'반려'
  check()
  if(row.seconds!==null) {
   media=URL.createObjectURL(await request('listen'))
   audio.src=media
   check()
  }
 }
 function draw(row){
  const button=document.createElement('button')
  button.dataset.id=row.id
  const title=document.createElement('strong'),desc=document.createElement('span'),detail=document.createElement('span')
  title.textContent=row.question
  desc.textContent=row.shop+' · '+languages[row.language]+' · '+row.model
  detail.textContent=(row.stale?'자료 변경':states[row.status])+' · '+row.count+'회'
  button.append(desc,title,detail)
  button.onclick=()=>{if(leave())run(()=>select(row))}
  return button
 }
 async function load(start=0) {
  const params=filters()
  const data=await request('list',{...params,offset:start})
  if(!data.rows.length && start) return load(0)
  current=params
  offset=start
  el('scope').replaceChildren(new Option('전체 매장',''),...data.shops.map(s=>new Option(s.name+' · '+s.code,s.code)))
  el('language').replaceChildren(new Option('전체 언어',''),...data.languages.map(k=>new Option(languages[k],k)))
  for(const [key,value] of Object.entries(params))el(key).value=value
  el('count').textContent=data.total>50?(start+1)+'–'+(start+data.rows.length)+' / '+data.total+'건':data.total+'건'
  el('prev').hidden=!start
  el('next').hidden=start+data.rows.length>=data.total
  el('list').replaceChildren(...data.rows.map(draw))
  el('grid').hidden=!data.rows.length
  el('empty').hidden=!!data.rows.length
  el('empty').textContent=params.status==='pending'?'검토할 답변이 없습니다. 개발 전화에서 모델이 새 답변을 만들면 여기에 표시됩니다.':'선택한 조건에 해당하는 답변이 없습니다.'
  clearAudio()
  selected=null
  if(data.rows.length)await select(data.rows[0])
 }
 for(const id of ['scope','language','status'])el(id).onchange=()=>{
  if(leave()) run(()=>load())
  else el(id).value=current[id]
 }
 for(const id of ['text','aliases','intent'])el(id).oninput=check
 audio.onended=()=>{listened=true; check()}
 el('generate').onclick=()=>run(async()=>{
  status('검토용 음원을 생성하고 있습니다…')
  const row=await request('generate',values())
  const old=el('list').querySelector('[aria-pressed=true]')
  old.replaceWith(draw(row))
  await select(row)
  return '검토용 음원을 생성했습니다.'
 })
 function decide(action,label) {
  if(!confirm(selected.shop+' · '+languages[selected.language]+' 답변을 '+label+'하시겠습니까?'))return
  run(async()=>{
   await request(action)
   await load(offset)
   return label+'했습니다.'
  })
 }
 el('register').onclick=()=>decide('register','고정 답변으로 등록')
 el('close').onclick=()=>selected.status==='active'?decide('revoke','등록 해제'):decide('reject','반려')
 el('refresh').onclick=()=>{if(leave())run(()=>load(offset))}
 el('prev').onclick=()=>{if(leave())run(()=>load(offset-50))}
 el('next').onclick=()=>{if(leave())run(()=>load(offset+50))}
 const open=()=>{if(!dirty())run(()=>load(offset))}
 window.addEventListener('quality-page', e=>{if(e.detail==='intent-reviews')open()})
 if(location.hash==='#intent-reviews')open()
})()
