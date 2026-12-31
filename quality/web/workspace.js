// The conversation transcript and drill-down stay in this tab only.
(()=>{
 const $=el
 const ms=v=>v==null?'—':Math.round(v)+' ms'
 const labels={shops:'매장 관리',templates:'업종별 공통 템플릿',fixed:'고정 답변 관리',coverage:'고정 답변 적중률',questions:'미등록 질문 검토',cache:'음성 캐시 관리',latency:'S01 응답 속도'}
 const source=t=>t.retry?'인식 실패':t.route==='hybrid'?'혼합 답변':t.route==='fixed'?'고정 답변':t.route==='fallback'||t.token!=null?'AI 생성':'일반 답변'
 function turnDetails(s,t,question,name){
  const list=$('turnInfo')
  list.replaceChildren()
  const values={'인식 결과':question||'인식 문장 없음','처리 방식':name,'상담 매장':s.shopName||'—',
   '적용 항목':t.items?.join(' · ')||'—','공통 템플릿':t.templates?.join(' ')||'—','LLM 호출':t.retry||t.route==='fixed'||s.model==='echo'?'없음':s.target==='practice'?'로컬 Qwen':'서버 처리',
   '첫 재생 추정':ms(t.elapsed),'고정 답변 조회':ms(t.lookup),'단계별 시간':timingLine(t)}
  for(const [label,value] of Object.entries(values)){
   const dt=document.createElement('dt'),dd=document.createElement('dd')
   dt.textContent=label;dd.textContent=value;list.append(dt,dd)
  }
  if(!$('turnDialog').open)$('turnDialog').showModal()
 }
 $('turnClose').onclick=()=>$('turnDialog').close()
 window.updateTurn=(s,t)=>{
  if(t!==s.turnTiming)return
  const question=s.question
  const name=s.model==='echo'&&!t.retry?'인식 결과':s.shop&&t.route==='fixed'?
   (t.items?.includes('확인')?'정보 미등록':'매장 정보'):source(t)
  for(const row of s.turnRows||[]){
   let button=row.querySelector('button')
   if(!button){
    button=document.createElement('button')
    button.className='turnBadge'
    button.dataset.kind=t.retry?'retry':t.route||'ai'
    button.onclick=()=>turnDetails(s,t,question,name)
    row.append(button)
   }
   button.textContent=name+' · '+ms(t.elapsed)+' ›'
   button.title='인식 결과와 처리 시간 보기'
  }
 }
 let seq=0,cacheSeq=0
 const scope=()=>$('toolSector').value
 function error(e){$('toolMessage').textContent=e.message}
 async function badges(){
  try{
   const stats=await api('/fixed/stats?days=1')
   const count=stats.reduce((a,r)=>a+r.pending,0)
   $('questionCount').textContent=count||''
   let terms=0
   if(centerAuth.login==='admin'&&centerAuth.state==='signedIn'){
    try{terms=(await api('/terms?view=pending&sector=&size=10')).total}catch{}
   }
   $('failureCount').textContent=terms||''
   $('pendingBadge').hidden=!(count+terms)
   $('pendingBadge').textContent=count+terms
   $('pendingBadge').title='검토 대기 · 미등록 질문 '+count+'건 / 조회 가능한 인식 실패 '+terms+'건'
  }catch{}
 }
 function cell(row,text){row.insertCell().textContent=text}
 const player=$('cachePlayer')
 function stop(){player.pause();player.removeAttribute('src');player.hidden=true}
 async function cache(shop='',notice=''){
  const ticket=++cacheSeq,sector=scope()
  stop()
  $('cacheRows').replaceChildren()
  $('cacheStatus').textContent='음성 상태 조회 중…'
  const result=await api('/cache?'+new URLSearchParams({sector,shop}))
  if(ticket!==cacheSeq)return
  choices('cacheSource',[['','업종 고정 답변'],...result.shops.map(s=>[s.id,s.name])])
  $('cacheSource').value=shop
  const status=$('cacheStatus')
  status.textContent=notice+'전체 '+result.rows.length+'개 · 준비 '+result.rows.filter(r=>r.ready).length+'개'
  for(const item of result.rows){
   const row=$('cacheRows').insertRow()
   cell(row,item.name);cell(row,item.text);cell(row,item.ready?'준비 완료':'누락 또는 오류')
   const actions=row.insertCell(),listen=document.createElement('button'),build=document.createElement('button')
   listen.disabled=!item.ready
   listen.textContent='듣기'
   listen.onclick=()=>{
    player.src=shop?'/quality/shops/audio?'+new URLSearchParams({sector,shop,item:item.id}):'/quality/fixed/audio?'+new URLSearchParams({sector,key:item.id})
    player.hidden=false
    player.play().catch(()=>{if(ticket===cacheSeq)status.textContent='음성을 재생하지 못했습니다. 다시 합성해 주세요.'})
   }
   build.textContent='재합성'
   build.onclick=async()=>{
    stop()
    const controls=[...$('cacheRows').querySelectorAll('button:not(:disabled)')]
    controls.forEach(b=>b.disabled=true)
    status.textContent=item.name+' · '+qualityHostLabel+'에서 합성 중…'
    try{
     await api('/cache',{sector,shop,id:item.id,version:item.version})
     if(ticket===cacheSeq)await cache(shop,item.name+' 재합성 완료 · ')
    }catch(e){
     if(ticket===cacheSeq)status.textContent='재합성 실패 · '+e.message
    }finally{controls.forEach(b=>b.disabled=false)}
   }
   actions.append(listen,build)
  }
 }
 $('cacheSource').onchange=$('cacheReload').onclick=()=>cache($('cacheSource').value).catch(error)
 function percentile(values,p=.5){
  const a=values.filter(Number.isFinite).sort((x,y)=>x-y)
  if(!a.length)return '—'
  return ms(p===.5?(a[Math.floor((a.length-1)/2)]+a[Math.floor(a.length/2)])/2:a[Math.ceil(a.length*p)-1])
 }
 async function speed(){
  const days=Number($('speedPeriod').value),groups=new Map()
  const {runs}=await api('')
  let count=0
  for(const r of runs){
   if(r.scenario!=='S01'||r.source!=='mic'||r.sector!==scope()||days&&Date.now()-Date.parse(r.created.replace(' ','T')+'Z')>days*86400000)continue
   for(const t of r.timings||[]){
    const key=t.retry?'인식 실패':r.shop&&t.route==='fixed'?'매장별 고정 답변':r.model==='echo'?'인식 결과':source(t)
    if(!groups.has(key))groups.set(key,[])
    groups.get(key).push(t);count++
   }
  }
  $('speedRows').replaceChildren()
  for(const [key,rows] of groups){
   const row=$('speedRows').insertRow()
   for(const value of [key,rows.length,percentile(rows.map(t=>t.stt)),percentile(rows.map(t=>t.elapsed)),
     percentile(rows.map(t=>t.elapsed),.95),percentile(rows.map(t=>t.guide?(t.detail==null?null:t.elapsed+t.detail):t.elapsed)),
     percentile(rows.map(t=>t.gap))])cell(row,value)
  }
  $('speedSummary').textContent=count?'총 '+count+'건 · 미측정 항목은 — 로 표시합니다.':'선택한 업종과 기간에 저장된 S01 응답이 없습니다.'
 }
 $('speedPeriod').onchange=$('speedReload').onclick=()=>speed().catch(error)
 async function display(route){
  const ticket=++seq
  ++cacheSeq;stop()
  $('toolMessage').textContent=''
  for(const dialog of [...$('toolContent').children]){dialog.open=false;document.body.append(dialog)}
  if(window.clearReview)window.clearReview()
  $('panel-terms').querySelector('h1').textContent=route==='failures'?'인식 실패 검토':'전문용어 관리'
  if(!labels[route])return
  $('toolTitle').textContent=labels[route]
  $('toolScope').hidden=['fixed','coverage','questions'].includes(route)
  $('cacheView').hidden=route!=='cache'
  $('speedView').hidden=route!=='latency'
  if(!$('toolSector').options.length){
   const rows=await api('/fixed/stats?days=1')
   if(seq!==ticket)return
   choices('toolSector',rows.map(r=>[r.sector,r.sector]))
   if($('sector').value)$('toolSector').value=$('sector').value
  }
  if(route==='cache')return cache()
  if(route==='latency')return speed()
  const shop=['shops','templates'].includes(route)
  const room=$(shop?'shopRoom':'fixedRoom')
  if(shop){
   if(!await shopPanel.manage(route==='templates'?'templates':'facts',scope()))throw Error('매장 정보를 불러오지 못했습니다.')
  }else await window.fixedPage(route,scope()||$('sector').value)
  if(ticket!==seq)return
  room.open=true
  $('toolContent').append(room)
 }
 $('toolSector').onchange=()=>display(location.hash.slice(1)).catch(error)
 window.addEventListener('review-changed',badges)
 function route(name){
  if(labels[name]&&$('toolSector').options.length&&lastRoute==='s01')$('toolSector').value=$('sector').value
  lastRoute=name
  display(name).catch(error)
  badges()
 }
 let lastRoute=''
 window.addEventListener('quality-page',e=>route(e.detail))
 window.addEventListener('center-auth',badges)
 route(location.hash.slice(1))
})()
