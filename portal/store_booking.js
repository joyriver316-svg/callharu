import {types,kind,info,daily,capacity} from './store_industry.js'
import {openSettings} from './store_booking_settings.js'
import {openNew, openDetail, openBlock, openMove} from './store_booking_actions.js'

const statuses={requested:'승인 대기',confirmed:'확정',completed:'방문 완료',cancelled:'취소',declined:'거절',no_show:'노쇼'}
const modes={off:'사용 안 함',owner:'사장님 승인',auto:'AI 자동 확정',naver_manual:'네이버 수동 확인'}
const icons={
 plus:'M5 12h14M12 5v14',back:'m15 6-6 6 6 6',next:'m9 6 6 6-6 6',
 reload:'M20 10a8 8 0 1 0-.6 6M20 4v6h-6',
 settings:'M4 7h4m4 0h8M4 17h9m4 0h3M8 5h4v4H8zM13 15h4v4h-4z',
 block:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM6 6l12 12',
 calendar:'M3 6a1 1 0 0 1 1-1h16a1 1 0 0 1 1 1v14H3ZM7 3v4m10-4v4M3 10h18M7 14h2m3 0h2m3 0h1M7 17h2m3 0h2',
 check:'M4 12l5 5L20 6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2'
}
const icon=name=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`
const dateKey=ms=>new Date(ms+9*3600000).toISOString().slice(0,10)
const today=()=>dateKey(Date.now())
const shift=(day,n)=>dateKey(Date.parse(day)+n*86400000)
const clock=sec=>new Date(sec*1000+9*3600000).toISOString().slice(11,16)
const dateLabel=day=>day.slice(5).replace('-', '/')
const stamp=sec=>dateLabel(dateKey(sec*1000))+'  '+clock(sec)
const names='일월화수목금토'

function week(day,ctx){
 const start=shift(day,-((new Date(day).getUTCDay()+6)%7))
 return Array.from({length:7},(_,i)=>{
  const key=shift(start,i)
  const n=ctx.counts.get(key)
  const count=n===undefined?'':n+'건'
  return `<button type="button" data-date="${key}" class="sb-day" aria-label="${key} ${count}" aria-pressed="${key===day}" ${key===today()?'aria-current="date"':''}>
    <span>${names[(i+1)%7]}</span><strong>${Number(key.slice(-2))}</strong><small>${count||" "}</small></button>`
 }).join('')
}

function age(seconds){
 const mins=Math.max(0,Math.floor(Date.now()/60000-seconds/60))
 return mins<1?'방금':mins<60?mins+'분 전':mins<1440?Math.floor(mins/60)+'시간 전':Math.floor(mins/1440)+'일 전'
}

function entry(item,queue=false,next=false){
 const {id,status,startAt,endAt,snapshot={},change}=item
 const title=item.customerName||snapshot.name||'예약 #'+id
 const fields=[item.source==='owner'&&'직접 등록',item.source==='web'&&'웹 AI 상담',info(snapshot),item.source==='phone'&&'수신 전화',item.customerName&&snapshot.name,snapshot.staffName||(snapshot.template==='음식점'?'테이블 미정':'담당 미정')].filter(Boolean)
 const label=change?(change.kind==='move'?'변경 요청':'취소 요청'):statuses[status]
 const notice=item.needsReview?'일정 대조 필요':item.urgent?'방문 임박':''
 const quick=(act,text)=>`<button data-quick="${act}" data-target-id="${id}" type="button">${text}</button>`
 const future=startAt>Date.now()/1000
 let shortcuts=''
 if(change)shortcuts=quick('detail','요청 확인')
 else if(status==='requested'){
  shortcuts=(future?quick(item.staffId&&item.mode!=='naver_manual'?'confirm':'detail','승인'):'')+
   quick('decline','거절')+quick('move','변경')
 }else if(status==='confirmed'){
  shortcuts=future?quick('move','변경'):quick(item.feedbackEnabled&&item.phone?'detail':'complete','방문 완료')
 }
 return `<div class="bk-row ${next?'bk-next':''}"><button class="sb-entry" data-id="${id}" type="button">
   <span class="sb-time">${queue?'<small>'+dateLabel(dateKey(startAt*1000))+'</small>':''}${clock(startAt)}${!queue&&endAt>startAt?'<small>'+clock(endAt)+'</small>':''}</span>
   <span class="sb-person"><b>${next?'<span class="bk-soon">다음</span> ':''}${esc(title)}</b><small>${esc(fields.join(' · '))}</small>
    ${item.phone?'<small class="sb-phone">'+esc(item.phone)+'</small>':''}
    ${item.longWait?'<em>30분 이상 대기</em>':''}
    ${notice?'<em>'+notice+'</em>':''}</span>
   <span class="sb-tag"><span class="sb-state sb-${change?'requested':status}">${label}</span>
    ${queue?'<small>'+age(change?.createdAt||item.createdAt)+'</small>':''}</span>${icon('next')}</button>
   ${shortcuts?`<div class="bk-short">${shortcuts}</div>`:''}</div>`
}

function empty(message,kind='calendar'){
 return `<div class="sb-empty">${icon(kind)}<p>${message}</p></div>`
}

function openOperations(ctx){
 const cfg=ctx.config, ops=cfg.operations
 const labels={pause_intake:'접수 중지',resume_intake:'접수 중지 해제',pause_messages:'문자 중지',resume_messages:'문자 중지 해제'}
 const row=(target,title,paused,enabled,caption)=>{
  const state=paused?'일시 중지':enabled?'사용 중':'사용 안 함'
  const button=paused?'중지 해제':'일시 중지'
  return `<section><div><strong>${title}</strong><span>${state}</span></div>
   <p>${caption}</p>
   ${paused||enabled?`<button data-target="${target}" class="${paused?'sb-primary':'sb-danger'}">${title} ${button}</button>`:''}</section>`
 }
 const panel=ctx.open('운영 관리',`<div class="sb-ops">
  ${row('intake','신규 접수',ops.intakePaused,cfg.mode!=='off',cfg.mode==='off'?
    '예약 설정에서 예약 방식을 켜 주세요.':'직접 등록, AI 상담, 수신 전화의 신규 접수만 멈춥니다. 기존 예약은 계속 관리할 수 있어요.')}
  ${row('messages','문자 발송',ops.messagesPaused,ops.messagesEnabled,
    (ops.live?'실제 유료 발송':'모의 발송')+' · 대기 '+ops.queued+'건 · 처리 중 '+ops.sending+'건<br>'+
    (!ops.messagesEnabled?'예약 설정의 문자·리마인드에서 켤 수 있어요.':'중지하면 대기 문자가 제외됩니다. 해제해도 지난 문자는 다시 보내지 않습니다.'))}
  ${ops.unknown?`<p class="sb-warn">결과 확인 필요 ${ops.unknown}건 · 문자 처리 내역에서 확인하세요.</p>`:''}
  ${ops.last?`<small>최근 변경 · ${ctx.stamp(ops.last.at)} · ${labels[ops.last.action]}</small>`:''}
 </div>`)
 for(const button of panel.querySelectorAll('[data-target]')){
  button.onclick=()=>{
   const target=button.dataset.target, sms=target==='messages'
   const paused=!(sms?ops.messagesPaused:ops.intakePaused)
   const warning=sms?(paused?'대기 문자는 제외되며 이미 처리 중인 문자는 발송될 수 있어요.':
      ops.live&&ops.messagesEnabled?'이후 예약부터 실제 문자 비용이 발생할 수 있어요.':'이전 대기 문자는 다시 보내지 않습니다.'):'기존 예약은 유지됩니다.'
   if(!confirm(button.textContent+' 작업을 진행할까요?\n'+warning))return
   ctx.save('operations',{target,paused,revision:sms?ops.messageRevision:cfg.revision},button,'운영 상태를 변경했습니다.')
  }
 }
}

function dashboard(ctx,day,pending,todays,showQueue){
 const {config:cfg,date,staffId}=ctx
 const [,resource]=types[kind(cfg)]
 const summary=daily(cfg,day)
 const staff=cfg.policy.staff||[], manual=cfg.mode==='naver_manual'
 const count=status=>todays.bookings.filter(b=>b.status===status).length
 const waiting=pending.length
 const filters=staff.map(p=>`<option value="${esc(p.id)}" ${p.id===staffId?'selected':''}>${esc(p.name)}</option>`).join('')
 const schedule=[...day.bookings,...day.blocks.map(b=>({...b,block:true}))]
  .filter(b=>!staffId||b.staffId===staffId||(b.block&&!b.staffId))
  .sort((a,b)=>a.startAt-b.startAt)
 const ended=b=>['completed','cancelled','declined','no_show'].includes(b.status)
 const past=schedule.filter(ended)
 const next=date===today()&&schedule.find(b=>b.status==='confirmed'&&b.startAt>=Date.now()/1000)
 const rows=schedule.filter(b=>!ended(b)).map(b=>{
  if(!b.block)return entry(b,false,b===next)
  const who=b.staffId?(staff.find(p=>p.id===b.staffId)?.name||'이전 담당자'):'매장 전체'
  return `<button class="sb-entry sb-block" data-block="${b.id}"><span class="sb-time">${clock(b.startAt)}<small>${clock(b.endAt)}</small></span>
   <span class="sb-person"><b>${esc(b.reason||'예약 차단')}</b><small>${esc(who)}</small></span><span class="sb-state">차단</span>${icon('next')}</button>`
 }).join('')
 const ops=cfg.operations||{}
 const paused=cfg.mode==='off'
 const stopped=[ops.intakePaused?'신규 접수':'',ops.messagesPaused?'문자 발송':''].filter(Boolean)
 return `<div class="sb-tools">
   <div><span class="sb-mode ${ops.intakePaused||paused?'sb-inactive':''}">${ops.intakePaused?'접수 중지':modes[cfg.mode]}</span><button class="sb-refresh" aria-label="새로고침" title="새로고침" data-do="refresh">${icon('reload')}</button></div>
   <div>${!paused?'<button data-do="settings">예약 설정</button>':''}${cfg.revision&&cfg.operations?'<button data-do="operations">운영 관리</button>':''}
   ${paused?'<button data-do="settings">접수 설정</button>':ops.intakePaused?'':
    `<button class="sb-primary" data-do="new">${icon('plus')}예약 등록</button>`}</div></div>
  ${stopped.length?`<p class="sb-warn sb-paused">${stopped.join(' · ')} 일시 중지 · 운영 관리에서 해제하세요.</p>`:''}
  ${manual?`<p class="sb-note">Answerly에서 접수한 건만 표시합니다. 네이버에서 실제 일정을 확인하세요.
   <strong>마지막 수동 확인 ${day.lastExternalCheckedAt?stamp(day.lastExternalCheckedAt):'기록 없음'}</strong></p>`:''}
  <div class="sb-totals">
   <button data-do="queue" class="sb-wait" ${waiting?"":"disabled"}><span>승인·변경 대기</span><strong>${waiting}</strong>
   ${waiting?'<small>최장 대기 · '+age(pending[0].change?.createdAt||pending[0].createdAt)+'</small>':''}</button>
   <button data-do="today"><span>오늘 확정</span><strong>${count('confirmed')}</strong></button>
   <button data-do="today"><span>방문 완료</span><strong>${count('completed')}</strong></button>
  </div>
  ${showQueue&&waiting?`<section class="sb-queue bk-requests"><h2>처리할 요청 <span>${waiting}건</span><button data-do="list">접기</button></h2>
   ${pending.map(b=>entry(b,true)).join('')}</section>`:''}
  <div class="bk-agenda">
   <section class="sb-list">
    <div class="sb-dates">
     <label class="sb-pick">${Number(date.slice(0,4))}년 ${Number(date.slice(5,7))}월 ${icon('calendar')}
      <input type="date" aria-label="날짜 선택" min="1971-01-01" max="2999-12-31" value="${date}"></label>
     <div><button data-do="today">오늘</button>
      <button data-do="prev" aria-label="이전 주">${icon('back')}</button>
      <button data-do="next" aria-label="다음 주">${icon('next')}</button></div>
    </div>
    <div class="sb-week" aria-label="날짜별 매장 예약 수, 취소 및 거절 제외">${week(date,ctx)}</div>
    ${summary?`<div class="sb-industry">${esc(summary)}</div>`:''}
    ${capacity(cfg,day,clock)}
    <div class="sb-filter"><select aria-label="${resource} 필터"><option value="">전체 ${resource}</option>${filters}</select>
     ${manual||paused?'':`<button data-do="block">${icon('block')}시간 차단</button>`}</div>
    ${rows||(!past.length?empty(staffId?'선택한 일정이 없습니다.':'이날 예약이 없습니다.'):'')}
    ${past.length?`<details class="bk-history"><summary>완료·취소·거절·노쇼 ${past.length}건</summary>${past.map(b=>entry(b)).join('')}</details>`:''}
   </section>
  </div>`
}

export function mountStoreBooking(root,bookingSession,initialSection='overview',links={}){
  const local=document.documentElement.dataset.storeBooking==='local'
 root.innerHTML=`  <div class="sb-long" role="status"><button hidden></button></div>
  <div class="sb-inline" hidden></div>
  <div class="sb-board"></div><p class="sb-error" role="alert" hidden></p>
  <dialog id="sb-dialog" aria-labelledby="sb-title"><div class="sb-heading">
   <h2 id="sb-title"></h2><button aria-label="닫기" type="button">×</button></div>
   <div class="sb-panel"></div><div role="alert" class="sb-error" hidden></div></dialog>`
 const inline=root.querySelector('.sb-inline')
 const waitButton=root.querySelector('.sb-long button')
 function updateAlert(items){
  const count=items.filter(item=>item.longWait).length
  waitButton.hidden=!items.length||active!=='overview'
  waitButton.textContent=(count?'30분 이상 대기 '+count+'건':'처리할 요청 '+items.length+'건')+' · 요청 보기 ›'
 }
 waitButton.onclick=()=>{
  if(active!=='overview')return
  showQueue=true
  if(day)draw()
  board.querySelector('.sb-queue')?.scrollIntoView({block:'nearest'})
 }
 let active=''
 const board=root.querySelector('.sb-board'),failure=board.nextElementSibling
 const dialog=root.querySelector('dialog'),panel=dialog.querySelector('.sb-panel'),error=panel.nextElementSibling
 const abort=new AbortController(),signal=abort.signal
 const ctx={counts:new Map(),links,esc,clock,stamp,open,close,save,get,date:links.date||today(),staffId:''}
 let day, pending, todayData, showQueue=!!links.queue, busy=false, sequence=0, timer, retry, dirty=false
 let lastRender=''
 const closeButton=dialog.querySelector('button')
 root.saving=()=>busy
 root.dirty=()=>dirty
 root.draftLabel='예약 관리'
 root.disposeBooking=dispose
 function dispose(){
  if(signal.aborted)return
  clearInterval(timer)
  abort.abort()
  if(dialog.open)dialog.close()
  root.replaceChildren()
  root.disposeBooking=null
  root.dirty=root.saving=null
  lastRender=''
  day=pending=todayData=ctx.config=retry=null
  dirty=false
 }
 function open(title,html){
  dirty=false
  dialog.querySelector('h2').textContent=title
  panel.innerHTML=html
  error.hidden=true
  retry=null
  if(!dialog.open)dialog.showModal()
  dialog.scrollTop=0
  return panel
 }
 function close(){
  if(busy)return
  dirty=false
  dialog.close()
  panel.replaceChildren()
  retry=null
 }
 function dismiss(){
  if(!dirty||confirm('작성 중인 내용을 버릴까요?'))close()
 }
 panel.oninput=()=>{dirty=true}
 panel.onclick=e=>{
  if(e.target.closest('[data-add],[data-remove]'))dirty=true
 }
 dialog.oncancel=e=>{e.preventDefault();dismiss()}
 closeButton.onclick=dismiss
 window.addEventListener('pagehide',dispose,{signal})
 window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()},{once:true})
 function sessionChanged(){
  dispose()
  location.replace('/app')
 }
 window.addEventListener('storage',event=>{
  if(event.key==='answerly-owner-change'&&event.newValue)sessionChanged()
 },{signal})
 async function get(path,body){
  const init={signal,cache:'no-store',headers:{'X-Booking-Session':bookingSession}}
  if(body)Object.assign(init,{method:'POST',headers:{...init.headers,'X-Answerly':'1','Content-Type':'application/json'},body:JSON.stringify(body)})
  const res=await fetch('/api/store-booking/'+path,init)
  if(res.status===401&&!signal.aborted){
   sessionChanged()
   throw new Error('로그인이 만료되었습니다.')
  }
  const data=await res.json()
  if(!res.ok){
   const details=data.detail
   const msg=typeof details==='string'?details:details?.message||'입력한 날짜, 시간과 필수 항목을 확인해 주세요.'
   throw Object.assign(new Error(msg),{status:res.status,ids:details?.bookingIds})
  }
  return data
 }
 function selectSection(key){
  active=key
  dirty=false
  retry=null
  updateAlert(pending||[])
  board.hidden=key!=='overview'
  inline.hidden=!board.hidden
  inline.replaceChildren()
  failure.hidden=true
  if(key==='settings'){
   openSettings({...ctx,container:inline})
  }else if(key==='report'){
   const holder=document.createElement('div')
   holder.className='sr-report'
   inline.append(holder)
   import('./store_report.js').then(m=>{
    if(holder.isConnected)m.mountReport(holder,get,local)
   }).catch(()=>holder.textContent='예약 리포트를 열 수 없습니다. 새로고침해 주세요.')
  }else if(key==='messages'){
   inline.innerHTML='<div class="sm-root">문자 설정을 불러오는 중…</div>'
   const holder=inline.firstElementChild
   import('./store_messages.js').then(m=>m.mount(holder,get,esc,()=>{
    if(holder.isConnected)dirty=false
   })).catch(()=>holder.textContent='문자 설정을 불러오지 못했습니다.')
  }else if(key==='test'&&local){
   inline.innerHTML=ctx.config.intakePaused?'<div class="sb-note">신규 접수가 중지되었습니다. 예약 관리의 운영 관리에서 해제하세요.</div>':ctx.config.mode==='off'
    ?'<div class="sb-note">예약 방식을 켜고 저장하면 테스트할 수 있어요. <button data-do="settings">예약 접수 설정하기</button></div>'
    :'<div class="si-pair"><button class="si-test" data-do="intake">AI 예약 상담 테스트</button><button class="si-test" data-do="phone-test">수신 전화 테스트</button></div>'
   inline.insertAdjacentHTML('afterbegin','<p class="sb-note">가상 고객으로 상담부터 접수까지 확인하세요. 최종 접수하면 개발 DB의 예약 관리와 리포트에 반영됩니다. 전화와 문자는 발송되지 않습니다.</p>')
  }
  if(key!=='overview'){
   const back=document.createElement('div')
   back.className='bk-back'
   back.innerHTML='<button data-view="매장 예약">← 예약 관리</button>'+(key==='messages'?'<button data-view="예약 설정">예약 설정</button>':'')
   inline.prepend(back)
  }
 }
 function navigate(key){
  if(!key||key===active||busy||dialog.open||board.inert)return
  if(links.go)return links.go(key)
  if(dirty&&!confirm('작성 중인 내용을 버릴까요?'))return
  ++sequence
  selectSection(key)
  if(key==='overview')refresh()
 }
 inline.oninput=panel.oninput
 inline.onclick=e=>{
  if(active==='settings')panel.onclick(e)
  if(active==='test')board.onclick(e)
 }
 async function save(path,data,button,message){
  if(busy||!button.isConnected||signal.aborted)return false
  const target=path==='config'?inline:panel
  const error=target===inline?inline.querySelector('[role=alert]'):panel.nextElementSibling
  const payload=JSON.stringify([path,data])
  if(retry?.payload!==payload)retry={payload,key:crypto.getRandomValues(new Uint32Array(4)).join('-')}
  busy=target.inert=closeButton.disabled=true
  if(target===panel)error.hidden=true
  try{
   const result=await get(path,{...data,commandKey:retry.key})
   if(signal.aborted)return false
   busy=false
   close()
   if(path==='config'){
    ctx.staffId=''
    showQueue=false
    if(links.go){
     links.go('overview')
     toast('예약 설정을 저장했습니다.')
     return true
    }
    selectSection('overview')
   }
   if(data.startAt){
    ctx.date=dateKey(data.startAt*1000)
    ctx.staffId=''
    showQueue=false
   }
   toast(result.contactExpiresBeforeVisit?'방문 전 연락처가 만료됩니다. 별도 확인이 필요합니다.':
     result.needsReview?'일정이 겹칩니다. 네이버에서 확인하세요.':message||'저장했습니다.')
   await refresh(false,true)
   return true
  }catch(e){
   if(signal.aborted)return false
   const stale=e.status===409
   const info=e.ids?.length?' (예약 '+e.ids.map(id=>'#'+id).join(', ')+')':''
   error.innerHTML=(stale?'다른 화면에서 변경됐거나 예약 조건이 달라졌어요. ':'')+
    esc(e.status?e.message+info:'연결이 끊겼습니다. 같은 내용으로 다시 시도해 주세요.')+
    (stale?' <button type="button">새로고침</button>':'')
   error.hidden=false
   if(stale)error.querySelector('button').onclick=()=>{
    if(target===inline){
     if(!confirm('입력 내용을 버리고 최신 설정을 불러올까요?'))return
     active=''
     inline.replaceChildren()
    }
    close()
    refresh()
   }
   error.scrollIntoView({block:'nearest'})
   return false
  }finally{
   busy=target.inert=closeButton.disabled=false
  }
 }
 function draw(){
  const html=dashboard(ctx,day,pending,todayData,showQueue)
  if(lastRender===html)return
  lastRender=html
  const expanded=board.querySelector('.bk-history')?.open&&board.querySelector('.sb-pick input')?.value===ctx.date
  board.innerHTML=html
  if(expanded&&board.querySelector('.bk-history'))board.querySelector('.bk-history').open=true
 }
 // Warm the visible week without blocking today's schedule or retaining other days' contacts.
 let weekAt=0,weekKey=''
 function updateWeek(selected,summary,force){
  const start=shift(selected.date,-((new Date(selected.date).getUTCDay()+6)%7))
  const remember=data=>ctx.counts.set(data.date,data.bookings.filter(b=>!['declined','cancelled'].includes(b.status)).length)
  if(start!==weekKey||force){ctx.counts.clear();weekAt=0;weekKey=start}
  remember(selected)
  if(summary)remember(summary)
  if(Date.now()-weekAt<120000)return
  const token=weekAt=Date.now()
  const keys=Array.from({length:7},(_,i)=>shift(start,i)).filter(k=>k!==selected.date&&k!==summary?.date)
  async function fetchDays(){
   while(keys.length&&!signal.aborted&&token===weekAt){
    const key=keys.shift()
    try{
     const data=await get('day?date='+key)
     if(token!==weekAt||signal.aborted)return
     if(key!==ctx.date)remember(data)
     const el=board.querySelector('[data-date="'+key+'"]')
     if(el&&ctx.counts.has(key)){
      const text=ctx.counts.get(key)+'건'
      el.querySelector('small').textContent=text
      el.setAttribute('aria-label',key+' '+text)
     }
    }catch{if(signal.aborted)return}
   }
  }
  fetchDays()
  fetchDays()
 }
 async function refresh(background=false,force=false){
  if(!root.isConnected||signal.aborted)return
  const seq=++sequence, date=ctx.date, current=today()
  if(!active&&initialSection!=='overview'){
   try{
    ctx.config=await get('config')
    if(seq!==sequence||signal.aborted)return
    selectSection(initialSection)
   }catch{
    if(signal.aborted)return
    failure.innerHTML='예약 정보를 불러오지 못했습니다. <button>다시 시도</button>'
    failure.hidden=false
    failure.querySelector('button').onclick=()=>refresh()
   }
   return
  }
  if(!background){board.setAttribute('aria-busy','true');board.inert=true}
  try{
   const [cfg,selected,queue,summary]=await Promise.all([get('config'),get('day?date='+date),
    get('pending'),current===date?null:get('day?date='+current)])
   if(seq!==sequence||signal.aborted||!root.isConnected)return
   if(dialog.open)return
   ctx.config=cfg
   if(!cfg.policy.staff?.some(p=>p.id===ctx.staffId))ctx.staffId=''
   day=selected
   todayData=summary||selected
   pending=queue.pending
   updateAlert(pending)
   if(!active)selectSection('overview')
   if(active!=='overview')return
   if(!pending.length)showQueue=false
   updateWeek(selected,summary,force)
   draw()
   failure.hidden=true
  }catch(e){
   if(seq!==sequence||signal.aborted)return
   if(!background){board.replaceChildren();lastRender=''}
   failure.innerHTML=esc(e.status?e.message:'예약을 불러오지 못했습니다.')+' <button>다시 시도</button>'
   failure.hidden=false
   failure.querySelector('button').onclick=()=>refresh()
  }finally{
   if(seq===sequence){board.removeAttribute('aria-busy');board.inert=false}
  }
 }
 function changeDate(date){
  if(!date||date<'1971-01-01'||date>'2999-12-31'){
   board.querySelector('[type=date]').value=ctx.date
   return
  }
  ctx.date=date
  showQueue=false
  refresh()
 }
 board.onchange=e=>{
  if(e.target.matches('select')){ctx.staffId=e.target.value;draw()}
  if(e.target.type==='date')changeDate(e.target.value)
 }
 board.onclick=e=>{
  const b=e.target.closest('button')
  if(!b||board.hasAttribute('aria-busy'))return
  const d=b.dataset
  if(d.quick){
   const rows=b.closest('.sb-queue')?pending:day.bookings
   const item=rows.find(r=>r.id===Number(d.targetId))
   if(!item||busy)return
   if(d.quick==='move')return openMove(ctx,item)
   openDetail(ctx,item)
   if(d.quick!=='detail')panel.querySelector('[data-action="'+d.quick+'"]')?.click()
   return
  }
  if(d.id){
   const rows=b.closest('.sb-queue')?pending:day.bookings
   return openDetail(ctx,rows.find(item=>item.id===Number(d.id)))
  }
  if(d.block)return openBlock(ctx,day.blocks.find(item=>item.id===Number(d.block)))
  if(d.date)return changeDate(d.date)
  switch(d.do){
   case 'operations':return openOperations(ctx)
   case 'phone-test':
   case 'intake':{
    const phone=d.do==='phone-test'
    const container=open(phone?'수신 전화 테스트':'AI 예약 상담 테스트','<p>상담 준비 중…</p>')
    import('./store_intake.js').then(({testIntake,testPhone})=>{
     if(!dialog.open||!container.querySelector(':scope > p'))return
     const run=phone?testPhone:testIntake
     const post=data=>{
      if((phone?data.keys==='1':data.action==='confirm')&&
        !confirm('개발 DB에 예약을 등록할까요? 예약 시간과 통계에 반영됩니다. 연습만 하려면 취소하세요.')){
       return Promise.reject(new Error('접수하지 않았습니다. 창을 닫으면 연습을 마칩니다.'))
      }
      return get(d.do,data)
     }
     run(container,post,(start,status)=>{
      dirty=false
      if(!start)return
      const view=document.createElement('button')
      view.textContent=status==='requested'?'예약 관리에서 승인하기':'예약 관리에서 일정 보기'
      view.onclick=()=>{close();if(links.go)return links.go('overview',{date:dateKey(start*1000),queue:status==='requested'});selectSection('overview');ctx.staffId='';ctx.date=dateKey(start*1000);showQueue=status==='requested';refresh()}
      container.append(view)
     })
    }).catch(()=>{container.textContent='상담을 열지 못했습니다. 새로고침해 주세요.'})
    return
   }
   case 'settings':return navigate('settings')
   case 'new':return openNew(ctx)
   case 'block':return openBlock(ctx)
   case 'today':ctx.staffId='';return changeDate(today())
   case 'next':return changeDate(shift(ctx.date,7))
   case 'prev':return changeDate(shift(ctx.date,-7))
   case 'refresh':return refresh(false,true)
   case 'list':case 'queue':
    showQueue=d.do==='queue'&&pending.length>0
    draw()
    if(showQueue&&b.classList.contains('sb-wait'))board.querySelector('.sb-queue').scrollIntoView({block:'nearest'})
  }
 }
 function poll(){
  if(!root.isConnected)return dispose()
  if(document.hidden||busy||board.hasAttribute('aria-busy'))return
  if(initialSection!=='overview'&&active!=='overview')return
  if(dialog.open){
   const seq=sequence
   get('pending').then(data=>{
    if(seq===sequence&&!signal.aborted)updateAlert(data.pending)
   }).catch(()=>{})
  }
  else refresh(true)
 }
 document.addEventListener('visibilitychange',poll,{signal})
 timer=setInterval(poll,30000)
 refresh()
}
