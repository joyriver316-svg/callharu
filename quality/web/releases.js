(()=>{
 'use strict'
 const get=name=>document.getElementById('rel-'+name)
 const label={pending:'승인 대기',approved:'승인 완료',rejected:'반려',failed:'검증 실패'}
 let state, busy=false
 const target=()=>state.targets.find(t=>t.service===get('target').value)
 function add(parent,tag,value,style=''){
  const item=document.createElement(tag)
  item.textContent=value
  item.className=style
  parent.append(item)
  return item
 }
 function status(text,error=false){
  get('status').textContent=text
  get('status').className=error?'rel-error':''
 }
 async function api(body){
  const res=await fetch('/quality/releases',body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
  const data=await res.json()
  if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'요청 크기와 로그인 상태를 확인하세요.')
  return data
 }
 function history(openId){
  const box=get('history'), t=target()
  box.replaceChildren()
  if(!t)return
  const rows=state.versions.filter(r=>r.project===t.project)
  if(!rows.length)add(box,'p','아직 이 매장에 검증한 버전이 없습니다. 첫 버전의 답변을 비교해 보세요.','rel-empty')
  for(const r of rows){
   const d=add(box,'details','')
   d.open=r.id===openId||(!openId&&r===rows[0])
   const h=add(d,'summary','')
   add(h,'span',label[r.status],'rel-tag '+r.status)
   add(h,'b',r.note)
   add(d,'p',new Date(r.created).toLocaleString('ko-KR')+' · 버전 '+r.id+' · 정책 '+r.revision)
   if(r.reviewer)add(d,'p','심사자 '+r.reviewer+' · '+new Date(r.reviewed).toLocaleString('ko-KR'))
   if(r.rules.terms.length)add(d,'p','자체 음성 인식용 전문용어 · '+r.rules.terms.join(', ')+' (네이버 인식에는 미적용)')
   for(const result of r.results){
    const line=add(d,'div','','rel-result')
    add(line,'strong',(result.passed?'통과 · ':'실패 · ')+result.question,result.passed?'':'rel-error')
    add(line,'p','기대 문구 · '+result.expected)
    add(line,'p','기존 · '+result.before)
    add(line,'div','변경 후 · '+result.after)
    add(line,'small',result.plan)
   }
   const edit=add(d,'button','이 버전으로 다시 작성')
   edit.onclick=()=>{
    fill(t,r.rules)
    get('note').value=r.note
    get('cases').value=r.cases.map(x=>x.question+' | '+x.expected).join('\n')
    get('note').focus()
   }
  }
 }
 function fill(t,rules){
  const box=get('source'), source=state.source[t.sector]
  box.replaceChildren()
  const active=state.projects[t.project]
  get('base').textContent=active.stale?'정책 변경으로 기존 설정 중지됨':active.active?'개발 적용 중 · '+active.active.note:'개발 적용 중 · 매장 기본 정책'
  get('answers').value=rules.answers.map(x=>x.question+' | '+x.answer).join('\n')
  for(const word of new Set([...rules.terms,...source.terms])){
   const l=add(box,'label','','rel-word')
   const input=add(l,'input','')
   input.type='checkbox'
   input.value=word
   input.checked=rules.terms.includes(word)
   l.append(word)
  }
  if(source.answers.length){
   const select=add(box,'select','')
   select.setAttribute('aria-label','고정 답변 추가')
   select.add(new Option('수정한 고정 답변 선택',''))
   source.answers.forEach((ans,i)=>select.add(new Option(ans.question,i)))
   select.onchange=()=>{
    if(!select.value)return
    const ans=source.answers[select.value]
    get('answers').value=[get('answers').value.trim(),ans.question+' | '+ans.answer].filter(Boolean).join('\n')
    select.value=''
   }
  }
  if(!box.children.length)add(box,'p','수정한 고정 답변이나 등록된 전문용어가 없습니다. 아래에 직접 입력할 수 있습니다.')
  add(box,'a','고정 답변 관리 ↗').href='#fixed'
  add(box,'a','전문용어 관리 ↗').href='#terms'
 }
 function change(){
  const t=target()
  if(!t)return
  get('cases').value=get('note').value=''
  const project=state.projects[t.project]
  fill(t,(!project.stale&&project.active?.rules)||{answers:[],terms:[]})
  history()
 }
 async function refresh(){
  if(busy)return
  busy=true
  get('fields').disabled=true
  status('개발 엔진과 연결 중…')
  try{
   const last=get('target').value
   state=await api()
   const select=get('target')
   select.replaceChildren()
   for(const t of state.targets)select.add(new Option(t.binding.filter(Boolean).join(' · ')+' ('+t.service+')',t.service))
   if(state.targets.some(t=>t.service===last))select.value=last
   if(!target())throw Error('활성 매장의 서비스 코드와 적용 중인 정책 문서가 필요합니다.')
   get('fields').disabled=false
   status(state.ready?'':'개발 서명 키가 없어 승인 기능이 잠겨 있습니다.',!state.ready)
   change()
  }catch(e){status(e.message,true)}
  finally{busy=false}
 }
 function entries(id,field){
  return get(id).value.split('\n').map(v=>v.trim()).filter(Boolean).map(line=>{
   const parts=line.split('|').map(s=>s.trim())
   if(parts.length!==2||!parts[0]||!parts[1])throw Error('한 줄마다 질문과 내용을 | 로 구분하세요.')
   return {question:parts[0],[field]:parts[1]}
  })
 }
 get('form').onsubmit=async e=>{
  e.preventDefault()
  if(busy)return
  busy=true
  get('fields').disabled=true
  status('개발 상담 엔진에서 기존 답변과 변경 후 답변을 비교하고 있습니다.')
  try{
   const {service,sector}=target()
   const terms=[...get('source').querySelectorAll('input:checked')].map(i=>i.value)
   const row=await api({service,sector,note:get('note').value,
    rules:{terms,answers:entries('answers','answer')},cases:entries('cases','expected')})
   state.versions.unshift(row)
   history(row.id)
   status(row.passed?'검증을 통과해 승인 대기에 등록했습니다.':'검증에 실패했습니다. 질문별 변경 후 답변을 확인하세요.',!row.passed)
   if(matchMedia('(max-width: 800px)').matches)get('history').scrollIntoView({block:'start'})
  }catch(e){status(e.message,true)}
  finally{busy=false;get('fields').disabled=false}
 }
 get('target').onchange=change
 get('reload').onclick=refresh
 window.addEventListener('quality-page',e=>{if(e.detail==='releases')refresh()})
 if(location.hash==='#releases')refresh()
})()
