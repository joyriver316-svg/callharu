(()=>{
 'use strict'
 const get=id=>document.getElementById(id)
 const status={pending:'승인 대기',failed:'검증 실패',approved:'승인 완료',rejected:'반려'}
 const actionName={activate:'개발 적용',import:'운영 적용',rollback:'복구'}
 const title=r=>r.binding.filter(Boolean).join(' · ')+' ('+r.service+')'
 const date=s=>new Date(s).toLocaleString('ko-KR')
 let busy=false
 function add(parent,tag,value,cls=''){
  const e=document.createElement(tag)
  e.textContent=value
  e.className=cls
  parent.append(e)
  return e
 }
 function message(text,bad=false){
  get('status').textContent=text
  get('status').className=bad?'error':''
 }
 async function api(command){
  const res=await fetch('/admin/quality-releases',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(command)})
  if(!res.ok){
   if(res.status===401||res.status===403)get('sign-in').hidden=false
   const detail=(await res.json()).detail
   throw Error(typeof detail==='string'?detail:'로그인과 관리자 권한을 확인하세요.')
  }
  get('sign-in').hidden=true
  return res.json()
 }
 function details(parent,row){
  add(parent,'h3',row.note)
  add(parent,'p',title(row)+' · 버전 '+row.id)
  if(row.reviewer)add(parent,'p','심사자 '+row.reviewer+' · '+date(row.reviewed))
  if(row.rules.terms.length)add(parent,'p','자체 음성 인식용 전문용어 · '+row.rules.terms.join(', ')+' (네이버 인식에는 미적용)')
  for(const ans of row.rules.answers)add(parent,'div',ans.question+' → '+ans.answer)
  for(const test of row.cases)add(parent,'small','검증 · '+test.question+' → '+test.expected+' ')
 }
 function button(parent,name,command,confirmation,caution=false){
  const b=add(parent,'button',name,caution?'caution':'')
  b.onclick=()=>{if(!confirmation||confirm(confirmation))run(command)}
 }
 function render(state){
  const dev=state.mode==='dev'
  get('env').textContent=dev?'개발 · 심사':'운영 · 적용'
  const box=get('content')
  box.replaceChildren()
  get('import').hidden=dev||!state.ready
  get('preview').replaceChildren()
  get('file').value=''
  add(box,'h2','현재 적용 상태')
  if(!state.targets.length)add(box,'p','적용할 서비스 코드와 정책 문서가 없습니다.')
  const projects=new Set()
  for(const t of state.targets){
   if(projects.has(t.project))continue
   projects.add(t.project)
   const section=add(box,'section','')
   const {active,events,stale}=state.projects[t.project]
   add(section,'b',title(t)+' · 정책 '+t.revision)
   if(active){
    if(stale)add(section,'p','정책이 변경되어 품질 설정 적용이 중지되었습니다.')
    details(section,active)
    button(section,'이전 버전 복구',{action:'rollback',id:active.id,project:t.project},
      title(t)+'의 이전 버전으로 복구할까요? 유효한 이전 버전이 없으면 매장 기본 정책을 사용합니다.',true)
   }else add(section,'p','매장 기본 정책 사용 중')
   if(events.length){
    const log=add(section,'details','')
    add(log,'summary','최근 변경 '+events.length+'건')
    for(const e of events)add(log,'p',date(e.at)+' · '+actionName[e.action]+' · '+e.actor+' · '+(e.previous||'기본')+' → '+(e.id||'기본'))
   }
  }
  if(!dev)return
  add(box,'h2','검증 버전 심사')
  add(box,'p','개발 적용은 새 상담부터 반영됩니다. 승인 후 파일을 내려받고 운영 관리자에서 가져오세요. 승인 시 운영이 자동 변경되지는 않습니다.')
  add(box,'a','품질센터에서 검증하기 ↗').href='https://quality-dev.callharu.kr/#releases'
  for(const row of state.versions){
   const section=add(box,'section','')
   add(section,'strong',status[row.status]+' · '+row.author+' · '+date(row.created))
   details(section,row)
   for(const result of row.results){
    const item=add(section,'article','')
    add(item,'b',(result.passed?'통과 · ':'실패 · ')+result.question)
    add(item,'p','기대 문구 · '+result.expected)
    add(item,'p','기존 · '+result.before)
    add(item,'div','변경 후 · '+result.after+' ('+result.plan+')')
   }
   const action=key=>({action:key,id:row.id})
   const active=state.projects[row.project]?.active?.id===row.id
   if(!active&&['approved','pending'].includes(row.status))
    button(section,'개발 적용',action('activate'),title(row)+'에 이 버전을 개발 적용할까요? 같은 매장의 모든 코드에 적용됩니다.')
   if(row.status==='pending'){
    if(state.ready)button(section,'운영 반영 승인',action('approve'),title(row)+'의 검증 내용 전체를 승인하고 서명할까요?')
    button(section,'반려',action('reject'),'반려할까요? 개발에 적용 중이면 이전 설정으로 돌아갑니다.',true)
   }
   if(row.status==='approved')button(section,'승인 파일 내려받기',action('export'))
  }
 }
 async function run(command){
  if(busy)return
  busy=true
  document.querySelectorAll('button,input').forEach(b=>b.disabled=true)
  try{
   const data=await api(command)
   if(command.action==='export'){
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
    a.download='callharu-'+data.payload.service+'-'+data.payload.id+'.json'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),10000)
   }else if(command.action==='preview'){
    const box=get('preview')
    details(box,data)
    button(box,'재검증 후 운영 적용',{action:'import',bundle:command.bundle},title(data)+'의 품질 설정 전체를 교체할까요? 같은 매장의 모든 코드에 적용됩니다.',true)
    message('승인 서명을 확인했습니다. 적용할 매장과 변경 내용을 확인하세요.')
   }else{
    render(data)
    message(!data.ready?'서명 키 또는 신뢰 공개 키 설정이 필요합니다.':command.action==='state'?'관리자 권한을 확인했습니다.':'처리했습니다. 적용 상태와 이력을 확인하세요.',!data.ready)
   }
  }catch(e){message(e.message,true);window.scrollTo(0,0)}
  finally{busy=false;document.querySelectorAll('button,input').forEach(b=>b.disabled=false)}
 }
 get('file').onchange=async e=>{
  const file=e.target.files[0]
  get('preview').replaceChildren()
  if(!file)return
  try{
   if(file.size>64000)throw Error()
   await run({action:'preview',bundle:JSON.parse(await file.text())})
  }catch{message('올바른 승인 JSON 파일을 선택하세요.',true)}
 }
 get('retry').onclick=()=>run({action:'state'})
 run({action:'state'})
})()
