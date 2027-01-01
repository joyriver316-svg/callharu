'use strict'
let me,studio,view='홈'
const stamp=t=>new Date(t*1000).toLocaleString('ko-KR',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
const link=(s,t)=>'<a href="'+esc(s)+'">'+esc(t)+'</a>'
const stats=items=>'<div class="stats">'+items.map(([k,v])=>'<div class="card"><small>'+k+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>'
function ownerTitle(label){
 document.title=label+' · 콜하루'
}
function notifyOwnerSessionChange(){
 // Send only an invalidation event. Booking requests also verify the session when storage is unavailable.
 try{
  localStorage.setItem('callharu-owner-change','1')
  localStorage.removeItem('callharu-owner-change')
 }catch{}
}
function account(join){
 ownerTitle(join?'우리 가게 등록':'고객 로그인')
 $('actions').innerHTML=link('/','홈페이지')
 root.innerHTML=`<section class="card auth stack"><span><span class="tag">사업자 무료 체험</span></span><h1>${join?'우리 가게 등록':'고객 로그인'}</h1>
 <p>가게 안내 한 줄로 바로 상담을 테스트해 보세요.</p>
 <form id="account" class="stack">
 ${join?'<label>상호명<input name="shop" maxlength="50" required></label><label>업종<select name="sector">'+opts(sectors,new URLSearchParams(location.search).get('sector'))+'</select></label>':''}
 <label>아이디<input autocomplete="username" name="login" placeholder="영문 또는 숫자 4자 이상" required minlength="4" maxlength="50"></label>
 <label>비밀번호<input type="password" autocomplete="${join?'new':'current'}-password" name="password" placeholder="8자 이상" required minlength="8" maxlength="128"></label>
 ${submit(join?'무료 계정 만들기':'로그인')}</form><button id="switch">${join?'이미 계정이 있어요':'무료 체험 계정 만들기'}</button></section>`
 if(join){
  const login=$('account').elements.login
  if(document.documentElement.dataset.storeBooking==='local'){
   const suggested=new URLSearchParams(location.search).get('login')||''
   if(/^[a-zA-Z0-9_.@-]{4,50}$/.test(suggested))login.value=suggested
  }
  login.pattern='[a-zA-Z0-9_.@\\-]{4,50}'
  login.title='영문, 숫자, 마침표, 밑줄, @, 하이픈으로 4~50자를 입력하세요.'
  login.addEventListener('input',()=>login.setCustomValidity(login.validity.patternMismatch?login.title:''))
  const sector=$('account').elements.sector
  if(!sectors.includes(new URLSearchParams(location.search).get('sector'))){
   sector.prepend(new Option('업종을 선택해 주세요','',true,true))
   sector.value=''
   sector.required=true
  }
 }
 creator.login()
 $('switch').onclick=()=>account(!join)
 form('account',async d=>{await api(join?'join':'login',d);notifyOwnerSessionChange();location.replace(ownerRoute(location.hash)!=='내 홈'?'/app'+location.hash:'/app')})
}
async function refreshMe(){
 me=await api('me')
 const t=$('totals')
 if(t)t.innerHTML=stats([['체험 상담',me.rows.length+'건'],['규정 안내',me.rows.filter(r=>!r.review).length+'건'],['확인 필요',me.rows.filter(r=>r.review&&!r.done).length+'건'],['상담 규정',me.profile.rules.length+'/10']])
 if($('recent'))$('recent').innerHTML=historyList(me.rows.slice(0,4))
}
function trialRecords(body,filter=''){
 const rows=me.rows
 const state=r=>r.done?'done':r.review?'pending':'guide'
 const labels={pending:'답변 못 함',guide:'답변함',done:'확인 완료',all:'전체'}
 filter||=rows.some(r=>state(r)==='pending')?'pending':'all'
 const date=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Seoul',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
 body.innerHTML=`<section class="card trialLog">
  <div class="trHead"><div role="group" aria-label="기록 상태">${Object.entries(labels).map(([key,label])=>
   `<button type="button" data-filter="${key}" aria-pressed="${filter===key}">${label} <b>${key==='all'?rows.length:rows.filter(r=>state(r)===key).length}</b></button>`).join('')}</div>
   <small>최근 30일 · 최대 100건 · 실제 고객 전화 제외</small></div>
  <div class="trColumns" aria-hidden="true"><span>일시</span><span>주제</span><span>질문</span><span>AI 답변</span><span>상태</span></div>
  <div class="trRows"></div></section>`
 const list=body.querySelector('.trRows')
 function draw(){
  list.innerHTML=rows.filter(r=>filter==='all'||state(r)===filter).map(r=>{
   const key=state(r)
   const time=date.format(new Date(r.created*1000)).replace(',','')
   return `<details>
    <summary><time>${time}</time><span class="trTopic">${esc(r.topic)}</span><strong>${esc(r.question)}</strong>
     <span class="trAnswer">${esc(r.answer)}</span><span class="trState ${key}">${labels[key]}</span></summary>
    <div class="trDetail"><div><b>질문</b><span>${esc(r.question)}</span></div>
     <div><b>AI 답변</b><span>${esc(r.answer)}</span></div>
     ${key==='pending'?`<footer><small>답변을 등록하면 다음부터 AI가 안내합니다.</small>
       <button type="button" data-done="${r.id}">등록 없이 확인 완료</button>${localLibrary?`<button type="button" class="primary" data-teach="${r.id}">답변 등록하기</button>`:''}</footer>`:''}
    </div></details>`
  }).join('')||'<p>해당하는 테스트 기록이 없습니다.</p>'
 }
 list.onclick=e=>{
  const id=e.target.closest('[data-teach]')?.dataset.teach
  if(id)business('상담 자료',{imported:{title:'',entries:[{question:rows.find(r=>String(r.id)===id).question}]}})
 }
 const filters=body.querySelectorAll('[data-filter]')
 for(const button of filters)button.onclick=()=>{
  filter=button.dataset.filter
  for(const b of filters)b.setAttribute('aria-pressed',String(b===button))
  draw()
 }
 draw()
}
function historyList(rows){
 return rows.length?rows.map(r=>`<div class="item"><div><small>${stamp(r.created)} · ${esc(r.topic)}</small><h3>${esc(r.question)}</h3><p>${esc(r.answer)}</p></div><div class="stack tight"><span class="status ${r.review&&!r.done?'hot':''}">${r.done?'확인 완료':r.review?'확인 필요':'규정 안내'}</span>${r.review&&!r.done?'<button data-done="'+r.id+'">확인 완료</button>':''}</div></div>`).join(''):'<p>표시할 상담이 없습니다.</p>'
}
function rule(topic='',a=''){
 const el=document.createElement('div')
 el.className='rule'
 el.innerHTML='<div class="row"><input aria-label="규정 주제" required maxlength="32" placeholder="예) 예약 변경"><button type="button" class="danger">삭제</button></div><textarea aria-label="안내 문구" required maxlength="160" rows="2" placeholder="AI가 읽을 안내 문구를 입력하세요."></textarea>'
 el.querySelector('input').value=topic;el.querySelector('textarea').value=a
 el.querySelector('button').onclick=()=>el.remove()
 $('rules').append(el)
 return el.querySelector('input')
}
const ownerArt=`<svg class="art" aria-hidden="true" viewBox="0 0 360 186">
<circle cx="197" cy="150" r="142" fill="#c2e9ff"/><path fill="#9fd6f6" d="M23 170q-12-40 14-40t19 26q3-57 31-54t14 68m160 0q-15-50 13-48 27-2 24 26 24-29 38 22"/>
<path d="M40 170h279" stroke="#8dc3e2" stroke-width="2"/><path fill="#fdfbf5" d="M93 74h168v94H93z"/><path d="M93 80h168v15H93z" fill="#deeaf1"/>
<rect x="105" y="101" width="81" height="56" rx="2" fill="#80cbf6" stroke="#194c69" stroke-width="4"/><path d="M108 145l38-41h13l-48 51h-3m20 0 47-51h6l-47 51" fill="white" opacity=".5"/>
<path d="M199 169v-68h49v68" fill="#1b4c69"/><path fill="#9cdbff" d="M204 106h39v47h-39z"/><path d="M210 131v7" stroke="#17455f" stroke-width="3" stroke-linecap="round"/>

<rect x="95" y="46" width="165" height="20" fill="#0e496c" rx="6"/>
${Array.from({length:9},(_,i)=>'<path d="M'+(98+18*i)+' 51h18l'+(i*3-9)+' 25q0 17-21 8v-8Z" fill="'+(i%2?'#fff':'#0a7abb')+'"/>').join('')}
<rect x="75" y="162" width="202" height="8" rx="3" fill="#5688a5"/>
<path d="M73 158q-33-39-13-40t15 32q0-50 18-45t-15 51" fill="#258e89"/><path d="M59 147h33l-5 23H65z" fill="#fc9867"/>
<path d="M251 15h52q15 0 15 15v23q0 14-15 14h-31l-17 13 3-13h-7q-15 0-15-14V30q0-15 15-15" fill="#0f6ca2"/>
<path d="M257 38v7m9-13v19m10-27v34m10-27v20m10-14v8" stroke="white" stroke-width="4" stroke-linecap="round"/>
<path d="M54 48l4 11 11 4-11 4-4 11-4-11-11-4 11-4zM311 86l3 7 7 3-7 3-3 7-3-7-7-3 7-3z" fill="#ffbb43"/><circle cx="76" cy="34" r="4" fill="white"/></svg>`
// Keep home selection separate from legacy studio deep links.
let ownerState=null, homeRequest=0
const ownerMenus=[
 ['홈','내 홈',[]],
 ['전화','상담 테스트',['상담 테스트','상담 이력','확인할 상담','개통 전 리허설','개통 관리']],
 ['예약·업무','매장 예약',['매장 예약','고객 문의함','운영 대시보드']],
 ['리포트','운영 대시보드',['성과 분석','상담 성장','학습 이력']],
 ['설정','계정과 알림',['계정과 알림','상담사 만들기','대화형 설정','상담 지식','요금제·사용량','상담 규정']]
]
const ownerRoutes=new Map([
 ['builder','상담사 만들기'],
 ['salon','미용실 간편 설정'],['knowledge','상담 지식'],['guide','대화형 설정'],
 ['rules','상담 규정'],['test','상담 테스트'],['records','상담 이력'],['review','확인할 상담'],
 ['rehearsal','개통 전 리허설'],['operations','운영 대시보드'],['inbox','고객 문의함'],['bookings','매장 예약'],
 ['service','개통 관리'],['performance','성과 분석'],['growth','상담 성장'],
 ['history','학습 이력'],['usage','요금제·사용량'],['account','계정과 알림']
])
if(typeof devDesk!=='undefined'){
 const [quality,style,tasks,outbound,models]=devDesk.pages
 ownerMenus[1][2].splice(1,0,outbound)
 ownerMenus[2][2].splice(1,0,tasks)
 ownerMenus[3][2].splice(1,0,quality)
 ownerMenus[4][2].splice(1,0,style)
 ownerMenus[4][2].splice(-1,0,models)
 ownerRoutes.set('quality',quality)
 ownerRoutes.set('style',style)
 ownerRoutes.set('tasks',tasks)
 ownerRoutes.set('outbound',outbound)
 ownerRoutes.set('models',models)
}
const localLibrary=typeof localMaterials==='function'
if(localLibrary){
 ownerMenus.splice(1,0,['상담 자료','상담 자료',['상담 자료','메뉴 및 가격표','상담 시나리오','확인할 상담']])
 ownerMenus[2][2]=ownerMenus[2][2].filter(k=>k!=='확인할 상담')
 ownerRoutes.set('materials','상담 자료')
 ownerRoutes.set('faq','상담 자료')
 ownerRoutes.set('prices','메뉴 및 가격표')
 ownerRoutes.set('scenarios','상담 시나리오')
}
const ruleLibrary=ownerMenus.find(([name])=>name==='상담 자료')
const settingsTabs=ownerMenus.at(-1)[2]
settingsTabs.splice(settingsTabs.indexOf('상담 규정'),1)
if(ruleLibrary){
 ruleLibrary[2].push('상담 규정')
}else{
 settingsTabs.splice(settingsTabs.indexOf('상담 지식'),1)
 ownerMenus.splice(1,0,['상담 자료','상담 지식',['상담 지식','상담 규정']])
}
// Keep route keys stable so existing bookmarks and setup links still work.
const bookingPages = {'매장 예약':'overview','예약 리포트':'report','예약 설정':'settings','예약 알림':'messages','예약 상담 테스트':'test'}
if(ownerRoutes.has('bookings')){
 const items=name=>ownerMenus.find(row=>row[0]===name)[2]
 ownerMenus.find(row=>row[0]==='예약·업무')[2]=['매장 예약','고객 문의함']
 const report=items('리포트')
 report.unshift('운영 대시보드')
 report.splice(report.indexOf('상담 성장'),0,'예약 리포트')
 items('설정').splice(1,0,'예약 설정')
 ownerRoutes.set('booking-report','예약 리포트').set('booking-settings','예약 설정').set('booking-messages','예약 알림')
 if(document.documentElement.dataset.storeBooking==='local'){
  ownerRoutes.set('booking-test','예약 상담 테스트')
  if(ownerRoutes.has('tasks'))items('설정').push('모의 업무')
 }
}
// Home and Settings share the same editor. Keep old deep links reachable.
const phoneTabs=['상담 테스트','개통 전 리허설','개통 관리']
const phoneMenu=ownerMenus.find(([name])=>name==='전화')
phoneMenu[2]=[...phoneTabs,...phoneMenu[2].filter(tab=>!phoneTabs.includes(tab))]
ownerRoutes.set('basic','기본정보').set('salon-archive','이전 미용실 자료')
const materialTabs=ownerMenus.find(([name])=>name==='상담 자료')[2]
if(!materialTabs.includes('상담 지식'))materialTabs.push('상담 지식')
const advancedTabs=['models','tasks'].map(key=>ownerRoutes.get(key)).filter(tab=>settingsTabs.includes(tab))
const basicTools=['상담사 만들기','대화형 설정','이전 미용실 자료']
ownerMenus.at(-1)[2]=settingsTabs.filter(tab=>!basicTools.includes(tab)&&tab!=='상담 지식'&&!advancedTabs.includes(tab))
ownerMenus.at(-1)[2].splice(1,0,'기본정보')
if(advancedTabs.length){
 ownerMenus.at(-1)[2].push('고급 설정')
 ownerRoutes.set('advanced','고급 설정')
}
function ownerRoute(hash){
 if(/^#weekly(\/|$)/.test(hash))return '상담 성장'
 if(/^#monthly(\/|$)/.test(hash))return '성과 분석'
 if(/^#trial(\/|$)/.test(hash))return '시작 홈'
 return ownerRoutes.get(hash.slice(1))||'내 홈'
}
function ownerHash(tab){
 const entry=[...ownerRoutes].find(([,name])=>name===tab)
 return entry?'#'+entry[0]:''
}
function openOwnerRoute(){
 const hash=location.hash
 if(hash.startsWith('#call/'))return location.reload()
 const tab=ownerRoute(hash)
 if(modal.open)modal.close()
 if(currentDraft()?.dirty?.()){
  // The browser already moved. Keep the address on the draft until the user decides.
  history.pushState(null,'',$('body').dataset.address)
  if(guardSettings(()=>{history.pushState(null,'','/app'+hash);openOwnerRoute()}))return
 }
 if(tab==='시작 홈'&&me.profile.sector==='미용실')return ownerHome(true)
 business(tab,null,true)
}
const ownerIcons=['M3 10 12 3l9 7v11h-6v-7H9v7H3Z','M3 9v6m5-11v16m5-13v10m5-13v16m4-11v6','M3 4h18v13H9l-6 4zM8 9h8M8 13h4','M3 3v18h18M7 16v-4m5 4V6m5 10V9','M12 3l3 2 4 .5.5 4 2 2.5-2 3-.5 4-4 .5-3 2-3-2-4-.5-.5-4-2-3 2-3 .5-4L9 5z M15.5 12a3.5 3.5 0 1 0-7 0a3.5 3.5 0 1 0 7 0']
if(!ruleLibrary)ownerIcons.splice(1,0,'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14')
ownerIcons.splice(ruleLibrary?1:2,1,'M3 14V11a9 9 0 0 1 18 0v6a4 4 0 0 1-4 4h-5M3 12h4v6H5a2 2 0 0 1-2-2zm18 0h-4v6h3')
if(localLibrary)ownerIcons.splice(1,0,'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14')
function ownerStatus({running,valid,opened,access}){
 return {running,valid,opened,launched:Boolean(access||running),checked:Date.now()}
}
function lastServiceStatus(){
 if(!ownerState)return '아직 확인된 운영 정보가 없습니다.'
 const {launched,running,opened,valid,checked}=ownerState
 const status=!launched?'개통 전':!valid?'리허설 필요':!running?'일시정지':opened?'상담 중':'운영시간 외'
 const when=new Date(checked).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
 return '마지막 확인 · '+when+' (한국 시간) · '+status
}
async function openReportSettings(button){
 const weekly=button.dataset.report==='weekly'
 const title=weekly?'주간 리포트 설정':'월간 리포트 설정'
 show(title,'<p role="status">수신 설정을 불러오고 있습니다…</p>')
 const loading=$('content').firstElementChild
 const active=()=>button.isConnected&&modal.open&&loading.isConnected
 try{
  const [module,data]=await Promise.all([
   weekly?import('/portal/growth.js'):import('/portal/monthly.js'),
   api(weekly?'automation':'monthly')
  ])
  if(!active())return
  if(weekly)module.weeklySettings(data.settings)
  else module.configure(data.settings,()=>{},data.offline)
 }catch(e){
  if(!active())return
  show(title,'<p role="alert">'+esc(e.message)+'</p><button id="retryReport">다시 시도</button>')
  $('retryReport').onclick=()=>openReportSettings(button)
 }
}
async function ownerHome(fromAddress=false){
 const request=++homeRequest
 try{
  const state=await api('service')
  if(request!==homeRequest)return
  ownerState=ownerStatus(state)
  if(ownerState.launched)return business('운영 홈',null,fromAddress)
  let salon
  if(location.hash.startsWith('#trial')&&me.profile.sector==='미용실'){
   try{salon=await api('salon',{action:'get'})}
   catch(e){
    if(request!==homeRequest)return
    if(e.status===401)return location.replace('/app')
    return business('시작 홈',{statusError:'저장된 매장 정보를 확인하지 못했습니다.'},fromAddress)
   }
   if(request!==homeRequest)return
  }
  business('시작 홈',salon?{salon}:null,fromAddress)
 }catch(e){
  if(request!==homeRequest)return
  if(e.status===401)return location.replace('/app')
  business('시작 홈',{statusError:'상담 운영 상태를 확인하지 못했습니다.'},fromAddress)
 }
}
function ownerLayout(tab,p,target){
 const isSalon=p.sector==='미용실'
 const salon=target?.salon
 const home=['시작 홈','운영 홈'].includes(tab)
 const selectedTab=basicTools.includes(tab)?'기본정보':advancedTabs.includes(tab)?'고급 설정':tab==='예약 알림'?'예약 설정':tab==='예약 상담 테스트'?'상담 테스트':tab
 const group=home?0:ownerMenus.findIndex(([, ,items])=>items.includes(selectedTab))
 const live=tab==='운영 홈', guided=tab==='대화형 설정'
 const labels={'매장 예약':'예약 관리','고객 문의함':'고객 요청','상담 이력':'테스트 기록','확인할 상담':typeof localShopReview==='function'?'답변 학습':'확인할 테스트','상담 규정':'상담 규정','상담사 만들기':'업종별 설정','상담 지식':'매장 자료','상담 테스트':'전화 테스트','개통 전 리허설':'준비 점검','모의 업무':'개발용 연습'}
 labels['상담 지식']='추가 상담 자료'
 labels['개통 관리']='상담 시작'
 Object.assign(labels,{'운영 대시보드':'오늘 현황','성과 분석':'상담 성과','답변 개선':'놓친 질문','예약 리포트':'예약 현황','상담 성장':'음성 검증','학습 이력':'답변 변경 이력'})
 labels['예약 상담 테스트']='예약 전화 테스트'
 labels['계정과 알림']='설정 홈'
 labels['예약 알림']='안내 문자'
 labels['모의 업무']='예약·업무 연습'
 labels['고급 설정']='연습 도구'
 labels['모델 비교']='통화 비용 비교'
 if(typeof devDesk!=='undefined')labels[devDesk.pages[3]]='AI가 거는 전화'
 ownerTitle(localLibrary&&group===1?'상담 자료':tab==='시작 홈'?'내 홈':labels[tab]||tab)
 const nav=(key,label,on)=>`<button data-view="${key}" ${on?'aria-current="page"':''}>${label}</button>`
 if(localLibrary){labels['상담 자료']=p.sector==='병원'?'병원 안내서':'가게 안내서';if(p.sector==='병원')labels['메뉴 및 가격표']='진료 항목 및 비용'}
 const menus=ownerMenus.map(([name,key],i)=>nav(key,`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ownerIcons[i]}"/></svg>${name}`,group===i)).join('')
  +(me.apiTest?'<a class="apiTestLink" href="/api-test" style="margin-left:6px;padding:9px 13px;border-radius:10px;font-weight:600;color:#0e5d8b;border:1px dashed #9cc9e6">API 테스트</a>':'')   // development server, test account only
 const subs=[...(ownerMenus[group]?.[2]||[])]

 document.body.classList.add('owner')
 document.body.dataset.layout=guided?'guided':'setup'
 const brand=document.querySelector('header .brand')
 brand.href='/'
 brand.onclick=e=>{if(!e.ctrlKey&&!e.metaKey&&guardSettings(()=>location.assign('/')))e.preventDefault()}
 $('actions').innerHTML='<button id="ownerAccount">'+esc(p.shop)+'</button><button id="logout">로그아웃</button>'
 $('ownerAccount').onclick=()=>business('계정과 알림')
 if(!document.documentElement.dataset.mock){
  const caller=document.createElement('button')
  caller.id='toCaller'
  caller.textContent='고객으로 이용'
  caller.onclick=()=>{
   const leave=()=>location.assign('/')
   if(!guardSettings(leave))leave()
  }
  $('actions').insertBefore(caller,$('logout'))
 }
 const logout=async()=>{await api('logout',{});notifyOwnerSessionChange();$('body')?.disposeBooking?.();location.replace('/app')}
 $('logout').onclick=()=>{if(!guardSettings(logout))logout()}
 window.haruPreview?.ownerHeader()
 const ready=p.rules.length||me.sources?.some(d=>d.facts.length)
 const policy=me.sources?.find(d=>d.salon)
 const resume=salon&&(salon.version?salon.changes.length:salon.revision)
 const tested=me.rows.some(row=>!policy||row.created>=policy.created)
 const step=resume||!ready?1:tested?3:2
 const conversation=home&&!target?.statusError&&(step===1||!location.hash.startsWith('#trial'))
 const titles=['',resume?'기본정보에서 이전 자료를 확인하세요':'기본정보를 등록하세요','고객처럼 질문해 보세요','개통 전에 점검해 보세요']
 const hints=['','저장한 기본정보와 예약 설정으로 상담을 준비하세요.','등록한 내용으로 AI가 어떻게 답하는지 확인하세요.','반복 문의와 예외 상황까지 확인할 수 있어요.']
 const status=!ownerState?.valid?'리허설 필요':ownerState.running?(ownerState.opened?'상담 중':'운영시간 외'):'일시정지'
 if(target?.statusError)ownerTitle('홈 상태 확인 필요')
 const hero=target?.statusError?`<section class="ownerIntro" role="alert"><h1>홈을 불러오지 못했습니다</h1>
 <p>${esc(target.statusError)}</p><small class="lastStatus">${esc(lastServiceStatus())}</small>
 ${nav('내 홈','다시 시도')}</section>`:live?`<section class="ownerLive"><div><small>${esc(p.sector)} · ${status}</small><h1>${esc(p.shop)}</h1></div>
 <div>${nav('상담 테스트','상담 테스트')}${ownerState?.valid?nav('개통 관리','운영 설정'):nav('개통 전 리허설','다시 점검하기')}</div></section>`:home?`
 <section class="ownerIntro"><div><small>${esc(p.sector)} · ${esc(me.plan||'무료 체험')} · 상담 준비 ${step}/3</small>
 <h1>${isSalon?titles[step]:['','첫 답변을 만들어 보세요','고객처럼 질문해 보세요','개통 전에 점검해 보세요'][step]}</h1>
 <p>${!isSalon&&step===1?'가격 한 줄로 바로 테스트해 보세요.':hints[step]}</p>
 ${nav('대화형 설정','질문에 답하며 설정')}</div>${ownerArt}</section>
 <div class="ownerSteps" role="navigation" aria-label="상담 준비 단계">${['기본정보','상담 테스트','개통 전 리허설'].map((t,i)=>nav(t,(i+1)+'　'+['기본정보','상담 테스트','준비 점검'][i],step===i+1)).join('')}</div>`:''
 root.innerHTML=`<div class="ownerNav" role="navigation" aria-label="주 메뉴">${menus}</div>
 <div class="ownerPage">${conversation?'':hero}${home?'':`<div class="ownerTitle"><h1>${localLibrary&&group===1?'상담 자료':labels[tab]||tab}</h1><small>${esc(p.sector)} · ${esc(me.plan||'무료 체험')}</small></div>
 <div class="subMenu">
 <div class="ownerSub ${subs.includes('개통 관리')?'phoneSteps':''}" id="subItems" role="navigation" aria-label="세부 메뉴">${subs.map(k=>nav(k,(phoneTabs.includes(k)?'<b>'+(phoneTabs.indexOf(k)+1)+'</b>':'')+(labels[k]||k),selectedTab===k)).join('')}</div>
 ${subs.length>3?'<button id="subToggle" aria-controls="subItems" aria-expanded="false">전체 보기</button>':''}</div>`}

 ${home&&!conversation&&!target?.statusError?creator.summary(p):''}
 ${live&&!conversation&&!target?.statusError&&typeof devDesk!=='undefined'?devDesk.shortcuts():''}
 <div id="body" data-conversation="${conversation}"></div><div id="trialSteps" hidden></div></div>`
 const current=root.querySelector('.ownerSub [aria-current]')
 if(current){
  const list=current.parentElement,toggle=$('subToggle')
  const reveal=()=>{
   if(!list.isConnected||list.parentElement.classList.contains('expanded'))return
   const left=current.offsetLeft-4
   list.scrollLeft=Math.max(0,left)
  }
  reveal()
  document.fonts.ready.then(reveal)
  if(toggle){
   list.onfocusin=e=>{
    if(!list.parentElement.classList.contains('expanded')){
     const item=e.target
     if(item.offsetLeft<list.scrollLeft||item.offsetLeft+item.offsetWidth>list.scrollLeft+list.clientWidth)
      list.scrollLeft=item.offsetLeft-4
    }
   }
   const expand=on=>{
    list.parentElement.classList.toggle('expanded',on)
    toggle.setAttribute('aria-expanded',String(on))
    toggle.textContent=on?'접기':'전체 보기'
    if(on){list.scrollLeft=0;current.focus({preventScroll:true})}
    else{reveal();toggle.focus({preventScroll:true})}
   }
   toggle.onclick=()=>expand(toggle.getAttribute('aria-expanded')!=='true')
   list.parentElement.onkeydown=e=>{
    if(e.key==='Escape'&&toggle.getAttribute('aria-expanded')==='true')expand(false)
   }
  }
 }
 root.tabIndex=-1
 root.focus({preventScroll:true})
 window.scrollTo({top:0,behavior:'instant'})
 return step
}
function currentDraft(){
 return $('settings')||$('body')
}
function guardSettings(leave){
 const draft=currentDraft()
 if(draft?.saving?.()){toast('저장 중입니다. 잠시만 기다려 주세요.');return true}
 if(!draft?.dirty)return false
 const canSave=Boolean(draft.saveAndLeave)
 if(canSave&&draft.querySelector('[type=submit]').disabled){
  toast('저장 중입니다. 잠시만 기다려 주세요.')
  return true
 }
 if(!draft.dirty())return false
 const message=canSave?'변경 내용을 저장하고 이동할까요?':draft.draftLabel+' 화면에서 작성한 내용은 이동하면 사라집니다.'
 show(canSave?'저장하지 않은 규정이 있어요':'작성 중인 내용이 있어요',`<p>${esc(message)}</p>
  <div class="row"><button id="keepEditing">계속 편집</button>
  <button id="discardSettings" class="danger">변경 버리기</button>
  ${canSave?'<button id="saveSettings" class="primary">저장하고 이동</button>':''}</div>`)
 $('keepEditing').onclick=()=>modal.close()
 $('discardSettings').onclick=()=>{modal.close();draft.dirty=null;leave()}
 if(canSave)$('saveSettings').onclick=()=>{modal.close();draft.saveAndLeave(leave)}
 $('keepEditing').focus()
 return true
}
window.addEventListener('beforeunload',e=>{
 if(currentDraft()?.dirty?.()){e.preventDefault();e.returnValue=true}
})
function business(tab='홈',target=null,fromAddress=false){
 if(tab==='매장 예약'&&target?.bookingSection){
  tab=Object.keys(bookingPages).find(k=>bookingPages[k]===target.bookingSection&&ownerHash(k))||tab
 }
 if(tab==='내 홈')return ownerHome()
 if(guardSettings(()=>business(tab,target,fromAddress)))return
 ++homeRequest
 if(tab==='홈')tab=target?.launchAudit||target?.retry?'개통 전 리허설':'상담 테스트'
 if(tab==='미용실 간편 설정'||(tab==='이전 미용실 자료'&&me.profile.sector!=='미용실')){
  tab='기본정보'
  if(fromAddress)history.replaceState(null,'','/app#basic')
 }
 const hash=ownerHash(tab)
 if(!fromAddress&&location.hash!==hash)history.pushState(null,'','/app'+hash)
 $('body')?.disposeBooking?.()
 cleanup();$('toast').hidden=true;view=tab
 const p=me.profile
 const step=ownerLayout(tab,p,target)
 const bar=$('trialSteps')
 const isStudio=['시작 홈','상담 지식','상담 테스트','대화형 설정','개통 전 리허설'].includes(tab)
 const localTest=tab==='상담 테스트'&&typeof localShopTest==='function'
 if(!localTest&&$('body').dataset.conversation!=='true'&&!target?.statusError&&(isStudio||tab==='운영 홈')&&!phoneTabs.includes(tab))import('/portal/activation.js').then(m=>{if(bar.isConnected)m.mount(bar,isStudio?'홈':tab)}).catch(e=>toast(e.message))
 const body=$('body')
 body.dataset.address=location.pathname+location.search+location.hash
 if(localLibrary&&root.querySelector('.ownerSub [data-view="메뉴 및 가격표"]'))localLibraryTabs(body,p.sector)
 if(target?.statusError){
  body.hidden=true
 }else if(window.haruPreview && (tab==='시작 홈'||tab==='운영 홈') && !location.hash){
  window.haruPreview.today(body,p)
 }else if(localLibrary&&['상담 자료','메뉴 및 가격표','상담 시나리오'].includes(tab)){
  localMaterials(body,tab,target?.imported,target?.documentId)
 }else if(tab==='확인할 상담'&&typeof localShopReview==='function'){
  localShopReview(body,target)
 }else if(tab==='기본정보'||body.dataset.conversation==='true'||(tab==='시작 홈'&&step===1)){
  mountBasicInfo(body,p,tab==='운영 홈')
 }else if(tab==='고급 설정'){
  const about={'모의 업무':['예약·업무 연습','실제 예약과 섞이지 않는 연습용 접수 목록입니다.']}
  body.innerHTML='<div id="settingsDesk" class="rp"><section class="rpCard"><h3>연습과 비교</h3>'+advancedTabs.map(name=>{const [title,text]=about[name]||['통화 비용 비교','AI가 거는 전화의 예상 비용을 모델별로 계산합니다.'];return '<div class="rpRow"><div><b>'+title+'</b><small>'+text+'</small></div><button data-view="'+esc(name)+'">열기</button></div>'}).join('')+'</section><p class="rpNote">가게 운영에는 필요하지 않은 도구입니다. 실제 전화와 문자는 보내지 않습니다.</p></div>'
 }else if(typeof devDesk!=='undefined'&&devDesk.pages.includes(tab)){
  devDesk.mount(body,tab,p,target)
  if(tab==='모의 업무'){
   const note=body.querySelector('.ddPractice .ddNotice')
   if(note){
    note.querySelector('span').textContent='연습 기록은 예약 일정과 매출에 반영되지 않으며 전화·문자도 발송되지 않습니다.'
    note.insertAdjacentHTML('beforeend','<button data-view="매장 예약">예약 관리로 이동</button>')
   }
  }
 }else if(tab==='상담사 만들기'){
  creator.mount(body,p)
 }else if(tab==='이전 미용실 자료'){
  body.innerHTML='<p role="status">매장 정보를 불러오고 있습니다…</p>'
  import('/portal/salon.js').then(m=>m.mount(body,p,target?.salon)).catch(()=>{
   if(body.isConnected)body.innerHTML='<div class="card" role="alert">매장 정보를 불러오지 못했습니다. <button data-view="이전 미용실 자료">다시 시도</button></div>'
  })
 }else if(isStudio){
  const mode=tab==='시작 홈'?['','상담 지식','상담 테스트','개통 전 리허설'][step]:tab
  if(mode==='상담 테스트'&&typeof localShopTest==='function'){
   localShopTest(body,p,target)
  }else{
   studio(body,p,me.sources||[],target?.salon?null:target,mode)
   const box=$('studio')
   if(mode==='상담 지식'&&(p.sector==='미용실'||step===1))box.querySelector('[data-mode="텍스트"]').click()
   if(p.sector==='미용실'&&mode==='개통 전 리허설')box.prepend($('guidePanel'))
   if(tab==='대화형 설정')creator.guide(box,p)
   if(mode==='상담 테스트'&&typeof devDesk!=='undefined')box.insertAdjacentHTML('afterend',devDesk.shortcuts())
   if(tab==='대화형 설정')box.insertAdjacentHTML('beforebegin','<p class="ownerHint">질문에 답하고 ‘답변 적용’을 누르세요. 모르는 항목은 ‘다음 질문’으로 건너뛸 수 있습니다.</p>')
  }
 }else if(tab==='계정과 알림'){
  import('/portal/settings_desk.js').then(m=>{if(body.isConnected)return m.overview(body,p)}).catch(e=>toast(e.message))
 }else if(tab==='요금제·사용량'){
  import('/portal/billing.js').then(m=>body.isConnected&&m.mount(body)).catch(e=>body.textContent=e.message)
 }else if(tab==='성과 분석'){
  body.textContent='상담 성과 집계 중…'
  import('/portal/performance.js').then(m=>body.isConnected&&m.mount(body)).catch(e=>body.textContent=e.message)
 }else if(Object.hasOwn(bookingPages,tab)){
  body.textContent='예약을 불러오는 중…'
  import('/portal/store_booking.js').then(m=>{if(body.isConnected)m.mountStoreBooking(body,me.bookingSession,bookingPages[tab],{
   date:target?.date,queue:target?.queue,sector:me.profile.sector,
   go:(key,opts)=>business(Object.keys(bookingPages).find(k=>bookingPages[k]===key),opts),
   home:localLibrary?()=>api('shop',{action:'load'}):null
  })})
   .catch(()=>body.textContent='예약 화면을 열지 못했습니다. 페이지를 새로고침해 주세요.')
 }else if(tab==='운영 대시보드'||tab==='운영 홈'){
  body.textContent='상담 현황을 불러오는 중…'
  import('/portal/operations.js').then(m=>body.isConnected&&m.mount(body)).catch(e=>body.textContent=e.message)
 }else if(tab==='개통 관리'||tab==='고객 문의함'){
  body.textContent='운영 상태 확인 중…'
  import('/portal/service.js').then(m=>body.isConnected&&m.manage(body,tab==='고객 문의함',state=>{ownerState=ownerStatus(state)})).catch(e=>body.textContent=e.message)
 }else if(tab==='상담 성장'){
  body.innerHTML='<p role="status">상담 성장 기록을 확인하고 있습니다…</p>'
  import('/portal/growth.js').then(m=>body.isConnected&&m.growth(body)).catch(()=>{body.textContent='성장 기록을 불러오지 못했습니다.'})
 }else if(tab==='학습 이력'){
  body.innerHTML='<small>학습 이력을 불러오고 있습니다…</small>'
  import('/portal/history.js').then(m=>body.isConnected&&m.timeline(body)).catch(()=>{body.textContent='이력을 열지 못했습니다.'})
 }else if(tab==='상담 규정'){
  body.innerHTML=`<form id="settings" class="ruDesk"><section class="suCard">
   <div class="ruHead"><div><h2>상담 규정 <small id="ruCount"></small></h2><p class="ruLead">AI가 손님에게 그대로 말하는 답변입니다. 개인정보는 적지 마세요.</p></div>
   <div class="ruAdd"><button type="button" id="example">업종 예시 추가</button><button type="button" id="more">＋ 규정 추가</button></div></div>
   <div id="rules"></div>
   <div class="ruFoot"><details class="ruCompare"><summary>저장하기 전에 답변 비교하기</summary></details><button type="button" id="ruCheck">준비 점검</button>${submit('저장하고 상담 테스트')}</div></section>
  <aside class="suSide"><section id="linkedRules"><h3>예약 설정에서 자동 안내</h3>
   <small>예약 설정을 불러오는 중입니다.</small><dl></dl><button type="button" id="editBookingRules">예약 설정 바꾸기 →</button></section>
   <section><h3>목소리와 속도</h3><input type="hidden" name="shop" value="${esc(p.shop)}">
   <div class="ruVoice"><label>목소리<select name="voice">${['F1','F2','M1'].map((v,i)=>'<option value="'+v+'" '+(v===p.voice?'selected':'')+'>'+['여성 1','여성 2','남성 1'][i]+'</option>').join('')}</select></label>
   <label>말하는 속도<select name="speed">${[['0.9','천천히'],['1','보통'],['1.1','빠르게']].map(([v,t])=>`<option value="${v}" ${v===String(p.speed)?'selected':''}>${t}</option>`).join('')}</select></label></div></section></aside></form>`
  const count=()=>{const n=$('rules').childElementCount;$('ruCount').textContent=n?`${n}/10개`:'등록한 규정이 없습니다.'}
  new MutationObserver(count).observe($('rules'),{childList:true});count()
  for(const r of p.rules)rule(...r)
  $('more').onclick=()=>$('rules').childElementCount<10?rule().focus():toast('규정은 최대 10개까지 가능합니다.')
  $('example').onclick=()=>{
   const titles=Array.from(document.querySelectorAll('.rule input'),x=>x.value.trim())
   for(const [k,,a] of config.examples[p.sector][1])if(!titles.includes(k)&&$('rules').childElementCount<10)rule(k,a)
  }
  const settings=$('settings')
  const draftRules=()=>Array.from(settings.querySelectorAll('.rule'),el=>({topic:el.querySelector('input').value,answer:el.querySelector('textarea').value}))
  const snapshot=()=>JSON.stringify([settings.elements.shop.value,settings.elements.voice.value,settings.elements.speed.value,draftRules()])
  let initial=snapshot()
  const linked=$('linkedRules')
  $('editBookingRules').hidden=!ownerRoutes.has('bookings')
  $('editBookingRules').onclick=()=>business('매장 예약',{bookingSection:'settings'})
  $('ruCheck').onclick=()=>business('개통 전 리허설')
  fetch('/api/store-booking/guidance',{cache:'no-store',headers:{'X-Booking-Session':me.bookingSession}})
   .then(r=>{if(!r.ok)throw Error();return r.json()}).then(({rows})=>{
    if(!linked.isConnected)return
    // A topic written here wins over the booking settings, so only the rest is shown.
    const used=rows.filter(r=>!r.override),line=r=>`<dt>${esc(r.topic)}</dt><dd>${esc(r.answer)}</dd>`
    const services=used.filter(r=>r.service)
    linked.querySelector('small').textContent=!rows.length?'예약 방식을 켜고 저장하면 영업시간과 예약 방법이 자동으로 안내됩니다.'
     :used.length?'직접 적지 않아도 AI가 안내합니다.':'모두 왼쪽에 직접 적은 규정으로 안내합니다.'
    linked.querySelector('dl').innerHTML=used.filter(r=>!r.service).map(line).join('')
    if(services.length)linked.querySelector('dl').insertAdjacentHTML('afterend',`<details><summary>항목별 소요 시간 ${services.length}개</summary><dl>${services.map(line).join('')}</dl></details>`)
   }).catch(()=>{linked.querySelector('small').textContent='예약 설정을 읽지 못했습니다. 새로고침해 주세요.'})
  if(target?.ruleTopic){
   const index=p.rules.findIndex(([name])=>name===target.ruleTopic)
   if(index<0&&p.rules.length<10)rule(target.ruleTopic)
   const field=$('rules').children[index<0?p.rules.length:index]?.querySelector('textarea')
   if(field)field.focus()
   else toast('직접 등록한 규정이 10개입니다. 기존 규정을 수정해 주세요.')
  }
  settings.dirty=()=>snapshot()!==initial
  let destination
  settings.saveAndLeave=leave=>{
   if(!settings.reportValidity())return
   destination=leave
   settings.requestSubmit()
  }
  import('/portal/simulation.js').then(m=>{m.attach(settings,()=>({rules:draftRules()}));settings.querySelector('.ruCompare').append(settings.querySelector('.simBox'))})
  form('settings',async d=>{
   d.speed=Number(d.speed);d.rules=draftRules()
   d.baseProfile=p
   const leave=destination,submitted=snapshot()
   destination=null
   await api('profile',d)
   await refreshMe()
   if(!settings.isConnected)return
   initial=submitted
   if(snapshot()!==submitted){toast('저장 중 추가로 변경한 내용이 있습니다. 다시 저장해 주세요.');return}
   settings.dirty=null
   if(leave)leave()
   else business('상담 테스트')
   toast(leave?'저장했습니다.':'저장했습니다. 새 규정으로 질문해 보세요.')
  })
 }else if(tab==='상담 이력'){
  trialRecords(body)
 }else{
  const rows=me.rows.filter(r=>r.review&&!r.done)
  body.innerHTML='<section class="card"><h2>'+tab+' · '+rows.length+'건</h2><p>최근 30일 체험 기록 최대 100건 · 실제 고객 전화는 포함되지 않습니다.</p>'+historyList(rows)+'</section>'
 }
 root.onclick=async e=>{
  const b=e.target.closest('button')
  if(!b)return
  if(b.dataset.report)return openReportSettings(b)
  if(b.dataset.view){
   const dest=b.dataset.view
   if(dest==='개통 관리'&&b.closest('.opsGrid'))business('고객 문의함')
   else business(dest)
  }
  if(b.dataset.done){
   b.disabled=true
   try{
    await api('trials/'+b.dataset.done,{})
    await refreshMe()
    if(!body.isConnected)return
    if(tab==='상담 이력'){
     trialRecords(body,body.querySelector('[data-filter][aria-pressed=true]').dataset.filter)
     toast('검토를 완료했습니다. AI 답변은 그대로 유지됩니다.')
    }else business(view)
   }catch(e){toast(e.message)}finally{b.disabled=false}
  }
 }
}
async function receiptCenter(tab='settings',filter='all',feedback='',stage='상담 예정'){
 let response
 try{response=await api('receipts')}catch(e){if(modal.open)modal.close();toast(e.message);return}
 const {rows}=response,progress=tab==='progress',s=progress?response.templates[stage]:response.settings
 const failed=r=>['실패','결과 미확인'].includes(r.state)
 const count=rows.filter(failed).length
 const btn=(k,t)=>`<button type="button" data-section="${k}" aria-pressed="${tab===k}">${t}</button>`
 show('신청자 자동 안내',`<div id="receipts" class="stack tight">
  <div class="receiptTabs">${btn('settings','접수 안내')}${btn('progress','단계별 안내')}${btn('history','발송 이력 · '+rows.length)}</div>
  <small role="status">${esc(feedback)}</small>
  <div id="receiptPane"></div></div>`)
 document.querySelectorAll('[data-section]').forEach(b=>b.onclick=()=>receiptCenter(b.dataset.section))
 const pane=$('receiptPane')
 if(tab==='history'){
  pane.innerHTML=`<div class="prefLine"><select id="receiptFilter" aria-label="발송 결과"><option value="all">전체 ${rows.length}건</option><option value="failed">확인 필요 ${count}건</option><option value="sent">발송 접수</option><option value="wait">처리 중</option><option value="cancel">취소</option></select><button id="receiptRefresh">새로고침</button></div>
   <small>발송 접수는 업체가 요청을 받은 단계입니다. 최종 도착 여부는 업체에서 확인하세요.</small>
   <div id="receiptList"></div>`
  $('receiptRefresh').onclick=()=>receiptCenter('history',filter)
  const draw=()=>{
   filter=$('receiptFilter').value
   $('receiptList').innerHTML=rows.filter(r=>filter==='all'||filter===(failed(r)?'failed':r.state==='발송 접수'?'sent':r.state==='취소'?'cancel':'wait')).map(r=>{
    const last=r.events[0]
    return `<details><summary><span class="status ${failed(r)?'hot':''}">${esc(r.state)}</span> A-${String(r.lead).padStart(6,'0')} · ${r.channel==='email'?'이메일':'알림톡'} · ${esc(r.stage||'접수 안내')}<small>${esc(r.masked)} · ${stamp(last.at)}</small>
     ${failed(r)?'<span class="error">'+esc(last.reason)+'</span>':''}</summary>
     <div class="guide">${esc(r.subject||'알림톡 · '+r.template)}\n${esc(r.body)}</div>
     ${r.events.map(e=>'<small>'+stamp(e.at)+' · '+esc(e.state)+' '+esc(e.reason)+'</small>').join('')}
     ${failed(r)?'<button data-ticket="'+esc(r.ticket)+'" data-resend="'+r.lead+'">다시 발송</button>':''}</details>`
   }).join('')||'<p class="guide">조건에 맞는 발송 이력이 없습니다.</p>'
   document.querySelectorAll('[data-resend]').forEach(b=>b.onclick=async()=>{
    if(!confirm('업체에서 발송 여부를 확인하셨나요? 기존 안내 문구로 다시 발송합니다.'))return
    b.disabled=true
    try{await api('receipts/'+b.dataset.resend+'/retry?ticket='+encodeURIComponent(b.dataset.ticket),{});await receiptCenter('history','all','재발송을 요청했습니다.')}
    catch(e){b.disabled=false;$('receipts').querySelector('[role=status]').textContent=e.message}
   })
  }
  $('receiptFilter').value=filter;$('receiptFilter').onchange=draw;draw();return
 }
 const toggle=(k,t)=>`<label class="check"><input type="checkbox" name="${k}" ${s[k]?'checked':''}>${t}</label>`
 pane.innerHTML=`<form id="receiptSettings" class="stack tight">
  ${progress?`<label>진행 단계<select id="templateStage">${opts(config.stages,stage)}</select></label><small>접수 안내에서 켠 채널 중 신청자가 진행 안내에 동의한 채널만 사용합니다.</small>`:'<small>사이트 · 알림 설정에서 발송 서버를 등록하세요. 선택한 채널로 접수 안내를 1회 보냅니다.</small>'}
  <div class="prefLine">${toggle('email','이메일 자동 발송')}<button type="button" id="previewReceipt">미리보기</button></div>
  <label>메일 제목<input name="subject" required maxlength="120" value="${esc(s.subject)}"></label>
  <label>메일 본문<textarea name="body" required rows="4" maxlength="1800">${esc(s.body)}</textarea></label>
  <small>자동 입력 변수　{접수번호}　{문의이메일}${progress?"　{진행상태}　{연락일}":""}</small>
  <div class="prefLine receiptRule">${toggle('kakao','카카오 알림톡 자동 발송')}<button type="button" id="receiptHelp" aria-label="알림톡 설정 방법" aria-expanded="false" aria-controls="receiptGuide">?</button></div>
  <div class="guide" id="receiptGuide" hidden>신청자용 SOLAPI 승인 템플릿에 #{안내문구}와 #{접수번호}를 넣고 해당 ID를 입력하세요. 승인된 고정 문장은 SOLAPI에서 변경해야 합니다. 알림톡 요금이 발생할 수 있습니다.</div>
  <label>신청자용 템플릿 ID<input name="template" maxlength="100" value="${esc(s.template)}" placeholder="관리자 알림과 별도 등록"></label>
  <label>안내 문구 · 최대 90자<input name="notice" required maxlength="90" value="${esc(s.notice)}"></label>
  <div id="receiptPreview" class="guide" hidden></div>
  <div class="prefLine"><small>${progress?'저장 후 상태 변경부터 적용됩니다.':'변경 후 새 신청부터 적용됩니다.'}</small>${submit('설정 저장')}</div>
 </form>`
 const f=$('receiptSettings')
 if(progress)$('templateStage').onchange=e=>{
  if(f.dataset.dirty&&!confirm('저장하지 않은 문구를 버리고 다른 단계로 이동할까요?')){e.target.value=stage;return}
  receiptCenter(tab,'all','',e.target.value)
 }
 $('receiptHelp').onclick=()=>{const g=$('receiptGuide');g.hidden=!g.hidden;$('receiptHelp').setAttribute('aria-expanded',!g.hidden)}
 $('previewReceipt').onclick=()=>{
  const p=$('receiptPreview'),d=Object.fromEntries(new FormData(f))
  p.hidden=!p.hidden
  p.textContent=((d.subject+'\n'+d.body).replaceAll('{접수번호}','A-000123').replaceAll('{문의이메일}',config.site.contact)+'\n\n알림톡 변수 예시\n'+d.notice+' · A-000123').replaceAll('{진행상태}',stage).replaceAll('{연락일}','2026-12-23').replaceAll('{문의이메일}',config.site.contact).replaceAll('{접수번호}','A-000123')
  if(!p.hidden)p.scrollIntoView({block:'nearest'})
 }
 f.oninput=e=>{if(e.target.id!=='templateStage')f.dataset.dirty='1';$('receiptPreview').hidden=true;$('receipts').querySelector('[role=status]').textContent=''}
 form('receiptSettings',async(d,fd)=>{
  await api('receipts',{...d,stage:progress?stage:'',email:fd.has('email'),kakao:fd.has('kakao')})
  await receiptCenter(tab,'all','저장했습니다.',stage);await leads()
 })
}

function consultationLog(list=[]){
 return `<details class="resultLog"><summary>상담 결과 이력 · ${list.length}건</summary>${list.map(r=>`<article><b>${esc(r.stage)}</b> · ${esc(r.actor)} · ${stamp(r.at)}<p>${esc(r.summary)}</p>${r.follow?'<small>다음 연락일 '+esc(r.follow)+'</small>':''}</article>`).join('')||'<small>아직 등록한 결과가 없습니다.</small>'}</details>`
}

function setupBlocks(group,initial,today){
 const items=initial.map(x=>({...x}))
 const el=s=>group.querySelector(s)
 const kind=el('[data-kind-block]'),date=el('[data-on]'),from=el('[data-from]'),until=el('[data-until]')
 const list=el('.blockList'),note=el('[data-block-error]')
 function render(){
  el('[data-block-count]').textContent=items.length+'개'
  list.innerHTML=items.map((x,i)=>`<div><b>${x.kind}</b><span>${x.date||'매일'} · ${x.start}–${x.end}${x.end<x.start?' (+1일)':''}</span><button type="button" aria-label="${x.kind} ${x.start} 삭제" data-drop="${i}">×</button></div>`).join('')
  list.querySelectorAll('button').forEach(b=>b.onclick=()=>{items.splice(Number(b.dataset.drop),1);render()})
 }
 kind.onchange=()=>{
  date.hidden=kind.value!=='개인'
  date.value=today
  const pair={점심:['12:00','13:00'],휴게:['15:00','15:30'],개인:['16:00','17:00']}[kind.value]
  from.value=pair[0];until.value=pair[1]
 }
 kind.onchange()
 el('[data-add-block]').onclick=()=>{
  const x={kind:kind.value,date:date.hidden?'':date.value,start:from.value,end:until.value}
  if(!x.start||!x.end||x.start===x.end||(!date.hidden&&!x.date)){note.textContent='날짜와 시작·종료 시각을 확인하세요.';return}
  if(items.some(v=>v.kind===x.kind&&v.date===x.date&&v.start===x.start&&v.end===x.end)){note.textContent='이미 추가한 시간입니다.';return}
  note.textContent=''
  items.push(x);render()
 }
 render()
 return items
}

function calendarView(data,manager){
 const board=$('leadBoard'),toggle=$('calendarToggle'),cal=$('calendar')
 const people=manager?data.staff:[{login:data.user,name:data.name}]
 const shifts=manager?data.routing.config.shifts:{[data.user]:data.shift}
 const active=data.rows.filter(r=>!['상담 완료','서비스 도입 확정','도입 완료'].includes(r.stage))
 const owner=r=>manager?r.owner:data.user
 const day=x=>new Date(x+'T00:00:00Z')
 const add=(x,n)=>new Date(+day(x)+86400000*n).toISOString().slice(0,10)
 const monday=x=>add(x,-((day(x).getUTCDay()+6)%7))
 let start=monday(data.today),filter='',drag=null
 const dateText=x=>x.slice(5).replace('-','.')
 const shift=(id,x)=>{
  if(!people.some(p=>p.login===id))return '미배정'
  const s=Object.hasOwn(shifts,id)?shifts[id]:null
  if(!s)return '종일'
  if(s.off.includes(x))return '지정 휴무'
  const works=k=>s.days.includes((day(k).getUTCDay()+6)%7)&&!s.off.includes(k)
  const parts=[]
  if(s.start>s.end&&s.end!=='00:00'&&works(add(x,-1)))parts.push('00:00–'+s.end)
  if(works(x))parts.push(s.start===s.end?'종일':s.start+'–'+(s.end<s.start?'24:00':s.end))
  return parts.join(' / ')||'휴무'
 }
 function change(r,id=owner(r),x=r.follow){
  const choices=people.map(a=>'<option value="'+esc(a.login)+'" '+(id===a.login?'selected':'')+'>'+esc(a.name)+' ('+esc(a.login)+')</option>').join('')
  show('상담 일정 변경',`<form class="stack tight" id="moveConsult">
   <div class="guide"><strong>${esc(r.shop)}</strong> · ${esc(r.sector)} · ${esc(r.stage)}<br>기존　${esc(owner(r)||'미배정')} · ${esc(r.follow||'날짜 미정')} ${esc(r.clock)}</div>
   <label>담당자<select required name="owner"><option value="">계정 선택</option>${choices}</select></label>
   <div class="grid2 tight"><label>연락일<input required type="date" name="follow" value="${esc(x)}"></label><label>상담 시각 (선택)<input type="time" name="clock" value="${esc(r.clock)}"></label></div>
   <small role="status" id="calHint"></small>
   <small>진행 상태와 메모는 유지됩니다. 담당자가 바뀌면 설정에 따라 배정 알림을 보냅니다.</small>
   ${submit('일정 저장')}</form>`)
  const f=$('moveConsult')
  f.oninput=()=>{
   const {owner,follow}=f.elements
   $('calHint').textContent=owner.value&&follow.value?'근무 · '+shift(owner.value,follow.value)+'　한국 시간':'담당자와 날짜를 선택하세요.'
  }
  f.oninput()
  form('moveConsult',async d=>{
   await api('calendar/'+r.id,{...d,version:r.version})
   modal.close()
   cal.dataset.start=monday(d.follow)
   await leads();toast('상담 일정을 저장했습니다.')
  })
 }
 function render(){
  const dates=Array.from({length:7},(_,i)=>add(start,i))
  cal.dataset.start=start
  const rows=active.filter(r=>!filter||owner(r)===filter)
  const scheduled=rows.filter(r=>dates.includes(r.follow)).sort((a,b)=>(a.clock||'99').localeCompare(b.clock||'99'))
  const unscheduled=rows.filter(r=>!r.follow)
  const personIds=new Set(people.map(a=>a.login))
  const lanes=people.filter(a=>!filter||filter===a.login)
  if(scheduled.some(r=>!personIds.has(owner(r))))lanes.push({login:'',name:'미배정·기타'})
  function card(r){
   return `<button class="booking ${r.overdue?'past':''}" data-book="${r.id}" draggable="${manager}" title="${esc(r.shop)} · ${esc(r.stage)}"><span>${esc(r.clock?r.clock+' · '+(r.duration??30)+'분':'시간 미정')}</span><strong>${esc(r.shop)}</strong></button>`
  }
  function lane(a){
   const id=a.login
   const events=scheduled.filter(r=>id?owner(r)===id:!personIds.has(owner(r)))
   const limit=Object.hasOwn(shifts,id)?shifts[id].limit:0
   return `<tr><th scope="row">${esc(a.name)}<small>${esc(id)} · ${events.length}건</small></th>${dates.map(x=>{
    const list=events.filter(r=>r.follow===x),label=shift(id,x)
    const off=label.includes('휴무')
    const unavailable=off?'':(shifts[id]?.blocks||[]).flatMap(b=>{
     const parts=[]
     if(!b.date||b.date===x)parts.push(b.kind+' '+b.start+'–'+(b.start>b.end?'24:00':b.end))
     if(b.start>b.end&&b.end!=='00:00'&&(!b.date||b.date===add(x,-1)))parts.push(b.kind+' 00:00–'+b.end)
     return parts
    }).sort((a,b)=>a.slice(3).localeCompare(b.slice(3))).map(t=>'<small class="unavailable">'+esc(t)+'</small>').join('')
    return `<td class="${off?'dayOff':x===data.today?'isToday':''}" data-day="${x}" data-person="${esc(id)}">
      <small>${label}</small>${unavailable}${limit?'<small>'+list.length+' / '+limit+'건</small>':''}${list.map(card).join('')}</td>`
   }).join('')}</tr>`
  }
  cal.innerHTML=`<div class="calBar"><div class="row"><button id="weekPrev" aria-label="이전 주">‹</button><strong>${start.slice(0,4)}. ${dateText(start)} – ${dateText(dates[6])}</strong><button id="weekNext" aria-label="다음 주">›</button><button id="weekNow">이번 주</button></div>
    ${manager?'<select id="calPerson" aria-label="담당자 필터"><option value="">전체 담당자</option>'+people.map(a=>'<option value="'+esc(a.login)+'">'+esc(a.name)+'</option>').join('')+'</select>':''}
    ${manager?'<button id="calRequests">변경 요청 '+data.appointments.pending.length+'</button>':''}<button id="calRefresh">새로고침</button></div>
    <div class="calFrame"><table><thead><tr><th>담당자</th>${dates.map((x,i)=>'<th class="'+(x===data.today?'isToday':'')+'">'+dateText(x)+' '+ '월화수목금토일'[i]+'</th>').join('')}</tr></thead>
    <tbody>${lanes.map(lane).join('')}</tbody></table></div>
    <div class="calNote"><small>주간 일정 ${scheduled.length}건 · 한국 시간</small><small>${manager?'카드를 드래그하거나 눌러 날짜와 담당자를 변경하세요.':'카드를 눌러 상담 결과를 등록하세요.'}</small></div>
    <details class="noDate" ${unscheduled.length?'open':''}><summary>연락일 미정 · ${unscheduled.length}건</summary><div>${unscheduled.map(card).join('')}</div></details>`
  $('weekPrev').onclick=()=>{start=add(start,-7);render()}
  $('weekNext').onclick=()=>{start=add(start,7);render()}
  $('weekNow').onclick=()=>{start=monday(data.today);render()}
  $('calRefresh').onclick=leads
  if(manager)$('calRequests').onclick=()=>$('apptManage').click()
  if(manager){
   $('calPerson').value=filter
   $('calPerson').onchange=e=>{filter=e.target.value;render()}
  }
  const frame=cal.querySelector('.calFrame')
  const today=frame.querySelector('thead .isToday')
  if(today&&frame.scrollWidth>frame.clientWidth)frame.scrollLeft=today.offsetLeft-frame.querySelector('th').offsetWidth-10
  for(const b of cal.querySelectorAll('[data-book]')){
   const r=active.find(v=>v.id===Number(b.dataset.book))
   b.onclick=()=>manager?change(r):data.openRecord(r.id)
   if(!manager)continue
   b.ondragstart=e=>{drag=r;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',String(r.id))}
   b.ondragend=()=>{drag=null;cal.querySelectorAll('.dropTarget').forEach(el=>el.classList.remove('dropTarget'))}
  }
  for(const cell of cal.querySelectorAll('td[data-person]')){
   if(!manager||!cell.dataset.person)continue
   cell.ondragover=e=>{if(drag){e.preventDefault();cell.classList.add('dropTarget')}}
   cell.ondragleave=e=>{if(!cell.contains(e.relatedTarget))cell.classList.remove('dropTarget')}
   cell.ondrop=e=>{
    e.preventDefault();cell.classList.remove('dropTarget')
    if(drag)change(drag,cell.dataset.person,cell.dataset.day)
    drag=null
   }
  }
 }
 function display(on){
  cal.hidden=!on;board.classList.toggle('calendarOpen',on)
  toggle.textContent=on?'목록 보기':'상담 캘린더'
  toggle.setAttribute('aria-pressed',on)
  if(on)render()
 }
 toggle.onclick=()=>display(cal.hidden)
 if(calendarRestore){start=calendarRestore;calendarRestore='';display(true)}
}
let calendarRestore=''
function staffDesk(data){
 const groups={all:'내 신청자',today:'오늘 상담',overdue:'기한 초과',pending:'미처리'}
 const rows=data.rows.sort((a,b)=>Number(b.today)-Number(a.today)||Number(b.overdue)-Number(a.overdue)||(a.follow||'9999').localeCompare(b.follow||'9999'))
 let filter='all'
 root.innerHTML=`<section id="leadBoard" class="staffDesk">
 <div class="prefLine"><div><h1>내 상담 일정</h1><small>${esc(data.name)} · ${data.today} · 한국 시간</small></div><div class="row"><button id="calendarToggle">상담 캘린더</button><button id="deskRefresh">새로고침</button></div></div><section id="calendar" class="card" hidden></section>
 <div class="leadMetrics">${Object.entries(groups).map(([k,v])=>`<button data-group="${k}"><span>${v}</span><strong>${rows.filter(r=>k==='all'||r[k]).length}건</strong></button>`).join('')}</div>
 <section class="card leadResults">
 <div class="prefLine"><h2 id="deskTitle"></h2><input id="deskFind" placeholder="상호, 담당자, 연락처 검색" aria-label="배정된 신청자 검색"></div>
 <div id="list"></div></section></section>`
 function draw(){
  const q=$('deskFind').value.trim().toLowerCase()
  const visible=rows.filter(r=>(filter==='all'||r[filter])&&[r.shop,r.contact,r.phone].join(' ').toLowerCase().includes(q))
  $('deskTitle').textContent=groups[filter]+' · '+visible.length+'건'
  document.querySelectorAll('[data-group]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.group===filter))
  $('list').innerHTML=visible.map(r=>{
   const last=data.results[r.id]?.[0]
   return `<div class="item"><div>
    <small>${r.today?'<span class="dueTag">오늘</span> ':r.overdue?'<span class="dueTag late">지연</span> ':''}${esc(r.follow||'일정 미등록')} ${esc(r.clock)} · ${esc(r.sector)} · A-${String(r.id).padStart(6,'0')}</small>
    <h3>${esc(r.shop)}</h3><p>${esc(r.contact)} · ${esc(r.phone)}</p>
    ${last?'<p class="lastNote">'+esc(last.summary)+'</p>':''}</div>
    <div class="stack tight"><span class="status">${esc(r.stage)}</span><button data-record="${r.id}">결과 등록</button></div></div>`
  }).join('')||'<p>해당하는 상담이 없습니다.</p>'
 }
 $('deskRefresh').onclick=leads
 $('deskFind').oninput=draw
 document.querySelectorAll('[data-group]').forEach(b=>b.onclick=()=>{filter=b.dataset.group;draw()})
 $('list').onclick=e=>data.openRecord(Number(e.target.dataset.record))
 data.openRecord=id=>{
  const r=rows.find(x=>x.id===id);if(!r)return
  show(r.shop,`<form id="callResult" class="stack tight">
   <div class="guide"><b>${esc(r.contact)} · ${esc(r.phone)}</b><br>${esc(r.sector)} · ${esc(r.needs)}${r.memo?'<br>메모 · '+esc(r.memo):''}</div>
   ${consultationLog(data.results[r.id])}
   <div class="grid2 tight"><label>진행 상태<select name="stage">${opts(config.stages,r.stage)}</select></label>
   <label>다음 연락일<input type="date" name="follow" value="${esc(r.follow)}"></label></div>
   <small id="sendHint" role="status"></small>
   <label>상담 결과<textarea name="summary" required maxlength="1000" rows="4" placeholder="상담 내용과 다음 조치를 기록하세요."></textarea></label>
   ${submit('상담 결과 저장')}</form>`)
  const f=$('callResult'),stage=f.elements.stage
  function hint(){
   const sends=data.enabled[r.updates]?.includes(stage.value)&&stage.value!==r.stage
   $('sendHint').textContent=sends?'저장 시 신청자에게 '+(r.updates==='email'?'이메일':'알림톡')+'로 단계 안내를 보냅니다. 상담 결과는 내부에만 저장됩니다.':'상담 결과는 내부에만 저장됩니다.'
  }
  stage.onchange=hint;hint()
  form('callResult',async d=>{
   const result=await api('desk/results/'+r.id,{...d,version:r.version})
   modal.close();await leads();toast('상담 결과를 저장했습니다.'+(result.notification?' '+result.notification:''))
  })
 }
 draw()
 calendarView(data,false)
}

async function leads(){
 calendarRestore=$('calendar')&&!$('calendar').hidden?$('calendar').dataset.start:''
 const origin=location.port==='8020'?location.protocol+'//'+location.hostname+':8017':location.origin   // the management pages: same address, unless the portal runs alone
 $('actions').innerHTML=''
 let account,data,alerts
 try{
  account=await api('desk')
  if(account.admin&&location.hash==='#briefing'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#progress">목표 달성 현황</a>'
   const briefing=await import('/portal/briefing.js')
   return briefing.mount(root)
  }
  if(account.admin&&location.hash==='#progress'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a>'
   const progress=await import('/portal/progress.js')
   return progress.mount(root)
  }
  if(account.admin&&location.hash==='#goals'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#forecast">매출 예측</a>'
   const goals=await import('/portal/goals.js')
   return goals.mount(root)
  }
  if(account.admin&&location.hash==='#forecast'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#billing">고객별 손익</a>'
   const forecast=await import('/portal/forecast.js')
   return forecast.mount(root)
  }
  if(account.admin&&location.hash==='#executive'){
   $('actions').innerHTML='<a href="/leads#conversion">무료 체험 전환</a><a href="/leads#retention">이탈 예방</a><a href="/leads#billing">고객별 손익</a><a href="/leads">신청자 관리</a>'
   const executive=await import('/portal/executive.js')
   return executive.mount(root)
  }
  if(account.admin&&location.hash==='#retention'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#conversion">무료 체험 전환</a><a href="/leads">신청자 관리</a>'
   const retention=await import('/portal/retention.js')
   return retention.mount(root)
  }
  if(account.admin&&location.hash==='#conversion'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#billing">고객별 손익</a><a href="/leads">신청자 관리</a>'
   const conversion=await import('/portal/conversion.js')
   return conversion.mount(root)
  }
  if(account.admin&&location.hash==='#billing'){
   $('actions').innerHTML='<a href="/leads#executive">경영 대시보드</a><a href="/leads#conversion">무료 체험 전환</a><a href="/leads">신청자 관리로 돌아가기</a>'
   const billing=await import('/portal/billing.js')
   return billing.mount(root,true)
  }
  if(account.admin)[data,alerts]=await Promise.all([api('leads'),api('alerts')])
 }catch(e){
  if(e.status!==401){root.textContent=e.message;return}
  root.innerHTML=`<section class="card auth stack"><h2>사전 신청 상담 로그인</h2><small>계정 및 권한에서 발급받은 아이디로 로그인하세요.</small>
   <form id="deskLogin" class="stack tight"><label>아이디<input name="login" maxlength="48" autocomplete="username" required></label>
   <label>비밀번호<input type="password" name="password" maxlength="128" autocomplete="current-password" required></label>
   ${submit('로그인')}</form><small>기존 관리자 화면과 로그인 상태를 공유합니다.</small></section>`
  form('deskLogin',async d=>{await api('desk/login',d);await leads()});return
 }
 $('actions').innerHTML=(account.admin?'<a href="/leads#briefing">대표이사 브리핑</a><a href="/leads#executive">경영 대시보드</a><a href="/leads#retention">이탈 예방</a><a href="/leads#conversion">무료 체험 전환</a><button id="billingOpen">고객별 손익</button>'+link(origin+'/admin','기존 관리자 ↗'):'')+'<button id="signOut">로그아웃</button>'
 $('signOut').onclick=async()=>{
  try{await api('desk/logout',{});location.replace('/leads')}catch(e){toast(e.message)}
 }
 if(!account.admin)return staffDesk(account)
 $('billingOpen').onclick=()=>{location.hash='billing'}
 const names={email:'이메일',kakao:'카카오톡'}
 function configure(active='site',message=''){
  const s=alerts.settings,titles={site:'사이트 정보',email:'이메일 SMTP',kakao:'카카오 알림톡'}
  const help=(k,txt)=>`<div class="prefTitle"><strong>${titles[k]}</strong><button type="button" class="q" aria-label="${titles[k]} 설정 방법" aria-controls="guide-${k}" aria-expanded="false">?</button></div><div class="guide" hidden id="guide-${k}">${txt}</div>`
  const field=(key,label,hint='',type='text',value=s[key])=>`<label>${label}<input name="${key}" type="${type}" value="${esc(value)}" placeholder="${esc(hint)}" autocomplete="${type==='password'?'new-password':'off'}"></label>`
  const check=(key,label)=>`<label class="check"><input type="checkbox" name="${key}" ${s[key]?'checked':''}>${label}</label>`
  function panel(k){
   const mail=k==='email',info=alerts.senders[k]
   const input=(key,label,hint='',secret=false)=>field(key,label,info.stored.includes(key)?'저장됨 · 변경할 때만 입력':hint,secret?'password':'text',secret?'':info.values[key]||(key==='SMTP_PORT'?'587':''))
   const guide=mail?'① 메일 서비스에서 SMTP 사용을 허용하세요.<br>② 호스트명만 입력하고 포트를 지정하세요. 465는 SSL/TLS, 그 외는 STARTTLS로 연결합니다.<br>③ 발신이 허용된 주소와 로그인 계정, 앱 비밀번호를 입력하세요. 인증 없는 서버는 계정과 비밀번호를 모두 비워 두세요.':
    '① SOLAPI에서 카카오톡 채널을 연동하고 발신 프로필 ID를 복사하세요.<br>② #{상태}, #{관리번호} 변수를 쓰는 사전 신청 전용 승인 템플릿 ID를 입력하세요.<br>③ SOLAPI API Key와 Secret을 등록하세요. 문자 대체 발송은 꺼져 있습니다.<br>④ 성장 리포트용 승인 템플릿에는 #{안내문구}와 #{접수번호}, 수신 인증용에는 #{인증번호}를 등록하세요.'
   return `<section data-pane="${k}" class="stack tight">
    ${help(k,guide+'<br>설정을 저장한 뒤 테스트를 발송하고 받은 관리번호 끝 6자리를 입력하세요. 자동 알림을 끈 상태에서도 테스트할 수 있습니다.')}
    <div class="prefLine">${check(k,'새 신청 알림 받기')}<small>${info.local?'전용 설정':'기본 설정'} · ${esc(info.state)}</small></div>
    <div class="prefGrid">${mail?
     field('recipient','수신 이메일','관리자 이메일','email')+input('SMTP_FROM','발신 이메일','notice@example.com')+
     input('SMTP_HOST','SMTP 호스트','smtp.example.com')+input('SMTP_PORT','포트','587')+
     input('SMTP_USER','로그인 계정','메일 계정')+input('SMTP_PASSWORD','비밀번호','앱 비밀번호',true):
     field('phone','수신 휴대폰','010-0000-0000','tel')+field('template','승인 템플릿 ID','사전 신청 전용')+
     field('activation','체험 진행 안내 템플릿 ID','#{안내문구} · #{접수번호}')+field('monthly','월간 경영 리포트 템플릿 ID','#{안내문구} · #{접수번호}')+field('weekly','주간 리포트 템플릿 ID','#{안내문구} · #{접수번호}')+field('verify','리포트 인증 템플릿 ID','#{인증번호}')+
     input('SOLAPI_PF_ID','발신 프로필 ID','PFID')+input('SOLAPI_KEY','API Key','SOLAPI',true)+input('SOLAPI_SECRET','API Secret','SOLAPI',true)}</div>
    ${info.local?check('reset_'+k,'전용 발송 정보 삭제 후 기본 설정 사용'):'<small>발송 정보를 비워 두면 관리자 발송 서버 설정을 사용합니다.</small>'}
    <div class="testBox stack tight">
     <div class="prefLine"><strong>수신 테스트</strong><button type="button" data-send="${k}">테스트 발송</button></div>
     <small>${mail?'저장한 수신 이메일로 보냅니다.':'저장한 번호로 발송하며 알림톡 요금이 발생할 수 있습니다.'} 재발송은 60초 후 가능합니다.</small>
     <div role="status" id="result-${k}">${esc(info.latest)}</div>
     <div id="verify-${k}" class="verify" ${info.latest==='접수 완료'?'':'hidden'}><input id="code-${k}" aria-label="수신 확인 번호" inputmode="numeric" maxlength="6" placeholder="숫자 6자리 · 10분 이내"><button type="button" data-confirm="${k}">수신 확인</button></div>
    </div></section>`
  }
  show('사이트 · 알림 설정',`<form id="alerts" novalidate class="stack">
   <div class="prefTabs">${Object.entries(titles).map(([k,t])=>'<button type="button" data-tab="'+k+'">'+t+'</button>').join('')}</div>
   <section class="stack tight" data-pane="site">
    ${help('site','사업자명과 문의 이메일은 홈페이지에 표시됩니다. 수신처와 발송 정보는 관리자만 볼 수 있습니다. 외부 호스팅과 HTTPS 연결 후 도메인을 입력하고 신청을 허용하세요.')}
    ${field('company','사업자명')+field('contact','개인정보 문의 이메일','','email')+field('domain','공개 도메인 (선택)','example.com')}
    ${check('live','연결된 도메인에서 사전 신청 허용')}
    <small>이메일과 알림톡 탭에서 새 신청 알림을 설정하세요. 신청자 연락처는 발송하지 않습니다.</small>
   </section>${panel('email')+panel('kakao')}
   <div class="prefLine foot"><span role="status" id="saved">${esc(message)}</span>${submit('설정 저장')}</div></form>`)
  const f=$('alerts'),err=f.querySelector('.error'),save=f.querySelector('[type=submit]')
  const all=q=>[...f.querySelectorAll(q)]
  function select(k){
   active=k
   all('[data-pane]').forEach(p=>p.hidden=p.dataset.pane!==k)
   all('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===k))
  }
  select(active)
  all('[data-tab]').forEach(b=>b.onclick=()=>select(b.dataset.tab))
  all('.q').forEach(b=>b.onclick=()=>{
   const g=$(b.getAttribute('aria-controls'));g.hidden=!g.hidden;b.setAttribute('aria-expanded',!g.hidden)
  })
  const initial=new FormData(f)
  const dirty=()=>[...all('input[name]')].some(i=>i.type==='checkbox'?i.checked!==initial.has(i.name):i.value!==initial.get(i.name))
  f.oninput=()=>{$('saved').textContent=dirty()?'변경 후 먼저 저장하세요.':'';err.textContent=''}
  all('[data-send],[data-confirm]').forEach(b=>b.onclick=async()=>{
   if(save.disabled)return
   if(dirty()){err.textContent='변경한 설정을 먼저 저장하세요.';return}
   const k=b.dataset.send||b.dataset.confirm,code=$('code-'+k),result=$('result-'+k)
   const address=k==='email'?s.recipient:s.phone
   if(b.dataset.send && !confirm((address||'수신처 미등록')+'로 테스트를 발송할까요?'+(k==='kakao'?' 알림톡 요금이 발생할 수 있습니다.':'')))return
   b.disabled=save.disabled=true;err.textContent='';result.textContent=b.dataset.send?'발송 중…':'확인 중…'
   try{
    const {state}=await api('alerts/'+(b.dataset.send?'test':'confirm'),{channel:k,address,code:code.value})
    result.textContent=alerts.senders[k].latest=state
    $('verify-'+k).hidden=state!=='접수 완료';code.value=''
    if(state==='접수 완료')code.focus()
   }catch(e){result.textContent=e.message}
   finally{b.disabled=save.disabled=false}
  })
  f.onkeydown=e=>{
   if(e.key==='Enter'&&e.target.id.startsWith('code-')){e.preventDefault();f.querySelector('[data-confirm="'+active+'"]').click()}
  }
  form('alerts',async(d,fd)=>{
   const senders={}
   for(const [k,prefix] of [['email','SMTP_'],['kakao','SOLAPI_']]){
    const keys=Object.keys(d).filter(key=>key.startsWith(prefix))
    if(fd.has('reset_'+k))senders[k]={reset:true}
    else if(keys.some(key=>d[key]!==initial.get(key)))senders[k]=Object.fromEntries(keys.map(key=>[key,d[key]]))
    for(const key of keys)delete d[key]
   }
   await api('alerts',{...d,senders,live:fd.has('live'),email:fd.has('email'),kakao:fd.has('kakao')})
   if(active==='site'){modal.close();await leads();toast('설정을 저장했습니다.');return}
   Object.assign(alerts,await api('alerts'))
   if(f.isConnected&&modal.open)configure(active,'저장했습니다.')
   await leads()
  })
 }
 const ownerFilter=$('ownerFilter')?.value||''
 const owners=[...new Set([...data.rows.map(r=>r.owner).filter(Boolean),...data.staff.map(a=>a.login)])].sort()
 const staffName=id=>data.staff.find(a=>a.login===id)?.name||id
 const old=$('find')?.value||'',filter=$('filter')?.value||''
 const staff=id=>data.staff.find(a=>a.login===id)
 const settings=data.reminders
 const readyFor=id=>{
  const a=staff(id)
  if(!id)return '미배정'
  if(!a)return '계정 확인'
  return [a.email?'이메일':'',a.kakao?'알림톡':''].filter(Boolean).join(' · ')||'수신처 미등록'
 }
 const groups={all:'전체 신청',today:'오늘 연락',pending:'미처리 상담',overdue:'기한 초과',converted:'도입 전환율'}
 let mode=$('leadBoard')?.dataset.mode||'all'
 const count=(rows,key)=>rows.filter(r=>key==='all'||r[key]).length
 const rate=rows=>rows.length?(100*count(rows,'converted')/rows.length).toFixed(1)+'%':'—'
 const agenda=data.rows.filter(r=>r.today||r.overdue).sort((a,b)=>Number(b.today)-Number(a.today)||a.follow.localeCompare(b.follow))
 const logged=Object.values(data.results).flat()
 const workload=[...new Set([...data.rows.map(r=>r.owner),...data.staff.map(a=>a.login),...logged.map(r=>r.actor)])].map(id=>{
  const rows=data.rows.filter(r=>r.owner===id)
  return {id,rows,calls:logged.filter(r=>r.actor===id).length}
 }).sort((a,b)=>count(b.rows,'today')-count(a.rows,'today')||b.rows.length-a.rows.length)
 function appointmentPanel(tab='pending'){
  const {settings:s,pending,jobs}=data.appointments
  show('상담 일정 관리',`<div class="stack tight" id="appointmentPanel">
   <div class="receiptTabs">${[['pending','변경 요청 '+pending.length],['settings','자동 안내'],['log','발송 이력']].map(([k,t])=>'<button data-appt="'+k+'" aria-pressed="'+(tab===k)+'">'+t+'</button>').join('')}</div>
   <div id="apptBody" class="stack tight"></div></div>`)
  document.querySelectorAll('[data-appt]').forEach(b=>b.onclick=()=>appointmentPanel(b.dataset.appt))
  const el=$('apptBody')
  if(tab==='settings'){
   el.innerHTML=`<form class="stack tight" id="appointmentPrefs">
    <strong>일정 등록 · 변경 · 리마인드</strong>
    <div class="row">${Object.keys(names).map(ch=>'<label class="check"><input type="checkbox" name="'+ch+'" '+(s[ch]?'checked':'')+'>'+names[ch]+'</label>').join('')}</div>
    <label>상담 전 알림<select name="minutes">${[[0,'사용 안 함'],[10,'10분 전'],[30,'30분 전'],[60,'1시간 전'],[120,'2시간 전'],[1440,'하루 전']].map(([n,t])=>'<option value="'+n+'" '+(n===s.minutes?'selected':'')+'>'+t+'</option>').join('')}</select></label>
    <label>일정 전용 알림톡 템플릿 ID<input maxlength="100" name="template" value="${esc(s.template)}"></label>
    <small>승인 템플릿 변수　#{상태} · #{관리번호} · #{상담일시} · #{일정링크}</small>
    <div class="guide">신청자는 진행 안내에 동의한 채널, 담당자는 계정의 수신처로 보냅니다. 시각이 없거나 알림 시점이 지난 일정은 사전 알림을 생략합니다.</div>
    <small>신청자에게 링크를 보내려면 공개 도메인 연결과 사전 신청 허용이 필요합니다. 담당자에게는 내부 화면을 안내합니다.</small>
    ${submit('안내 설정 저장')}</form>`
   form('appointmentPrefs',async(d,fd)=>{
    await api('appointment-settings',{...d,minutes:Number(d.minutes),email:fd.has('email'),kakao:fd.has('kakao')})
    modal.close();await leads();toast('일정 안내 설정을 저장했습니다.')
   });return
  }
  if(tab==='log'){
   el.innerHTML='<small>최근 100건 · 대기 건은 예약 시각, 발송 접수는 업체가 요청을 받은 시각입니다.</small>'+jobs.map(j=>`<div class="apptRow"><b>A-${String(j.lead).padStart(6,'0')} · ${esc(j.kind)}</b> · ${esc(j.state)}<small>${esc(j.recipient)} · ${names[j.channel]} · ${stamp(j.state==='대기'?j.due:j.changed)}</small></div>`).join('')+(jobs.length?'':'<small>발송 이력이 없습니다.</small>');return
  }
  el.innerHTML='<div class="prefLine"><small>승인 전까지 기존 일정이 유지됩니다.</small><button id="checkAppt">새로고침</button></div>'+pending.map(r=>`<form class="apptRow stack tight" id="review${r.id}">
    <strong>${esc(r.shop)} · A-${String(r.lead).padStart(6,'0')}</strong>
    <small>현재　${esc(r.follow)} ${esc(r.original||'시간 미정')}</small>
    <div class="guide"><b>희망　${esc(r.day)} ${esc(r.clock)}</b></div>
    <label>상담 담당자<select name="owner"><option value="">선택하세요</option>${data.staff.map(a=>'<option value="'+esc(a.login)+'" '+(a.login===r.owner?'selected':'')+'>'+esc(a.name)+' ('+esc(a.login)+')</option>').join('')}</select></label>
    <div class="prefLine"><button type="button" class="danger">반려</button>${submit('승인하고 변경')}</div></form>`).join('')+(pending.length?'':'<div class="guide">검토할 일정 변경 요청이 없습니다.</div>')
  $('checkAppt').onclick=async()=>{await leads();appointmentPanel()}
  for(const r of pending){
   const id='review'+r.id,f=$(id)
   async function decide(approve,owner){
    await api('appointment-review/'+r.lead,{id:r.id,version:r.version,owner,approve})
    modal.close();await leads();toast(approve?'상담 일정을 변경했습니다.':'기존 일정을 유지합니다.')
   }
   form(id,d=>decide(true,d.owner))
   f.querySelector('.danger').onclick=()=>{if(confirm('요청을 반려하고 기존 일정을 유지할까요?'))decide(false).catch(e=>f.querySelector('.error').textContent=e.message)}
  }
 }
 function board(){
  return `<section id="leadBoard" data-mode="${mode}">
   <div class="prefLine boardTop"><div><h1>사전 신청 관리</h1><small>${data.today} · 한국 시간 · 최근 90일</small></div>
   <div class="row"><button id="calendarToggle">상담 캘린더</button><button id="followSettings">담당자 알림 ${settings.email||settings.kakao?esc(settings.clock):'설정'}</button><button id="notify">사이트 · 알림 설정</button><button id="openReceipts">신청자 자동 안내</button></div></div>
   <section id="calendar" class="card" hidden></section>
   <div class="leadMetrics">${Object.entries(groups).map(([k,t])=>`<button data-group="${k}" aria-pressed="${mode===k}"><span>${t}</span><strong>${k==='converted'?rate(data.rows):count(data.rows,k)+'건'}</strong></button>`).join('')}</div>
   <div class="routeStrip"><button data-route="unassigned">미배정 <b>${unassigned}건</b></button><button data-route="late">${rule.hours}시간 경과 <b>${late}건</b></button><button id="apptManage">일정 변경 요청 ${data.appointments.pending.length} · 알림</button><button id="routeSettings">자동 배정 ${rule.active?'사용 중':'꺼짐'} · 직접 예약 ${rule.active?'켜짐':'꺼짐'}${rule.reassign?' · 재배정 켜짐':''} · 설정</button></div>
   <div class="boardGrid">
    <section class="card"><div class="prefLine"><h2>연락할 신청자</h2><small>오늘 ${count(agenda,'today')} · 지연 ${count(agenda,'overdue')}</small></div>
    <div class="agenda">${agenda.map(r=>`<button data-open="${r.id}"><span class="dueTag ${r.overdue?'late':''}">${r.today?'오늘':r.follow.slice(5)+' 지연'}</span><b>${esc(r.shop)}</b><small>${esc(staffName(r.owner)||'미배정')}　›</small></button>`).join('')||'<p>오늘 연락할 신청자와 기한이 지난 상담이 없습니다.</p>'}</div></section>
    <section class="card"><div class="prefLine"><h2>담당자별 상담 실적</h2><small>이름을 누르면 배정 목록을 봅니다.</small></div>
    <div class="workload"><table><thead><tr><th>담당자</th><th>전체</th><th>오늘</th><th>미처리</th><th>상담 기록</th><th>완료</th><th>전환</th><th>전환율</th></tr></thead><tbody>${workload.map(({id,rows,calls})=>`<tr><td><button data-owner="${esc(id)}" title="${esc(id)}">${esc(staffName(id)||'미배정')}</button></td><td>${rows.length}</td><td>${count(rows,'today')}</td><td>${count(rows,'pending')}</td><td>${calls}</td><td>${rows.filter(r=>r.stage==='상담 완료').length}</td><td>${count(rows,'converted')}</td><td class="rateCell">${rate(rows)}</td></tr>`).join('')}</tbody></table></div></section>
   </div>
   <details><summary>집계 기준 · 도입 ${count(data.rows,'converted')}건 / 신청 ${data.rows.length}건</summary>
    <p>오늘 연락과 기한 초과는 다음 연락일 기준이며 상담 완료, 도입 확정, 도입 완료는 제외합니다. 미처리는 신규 신청, 연락일이 없는 상담 예정, 기한 초과를 중복 없이 셉니다. 항목 간에는 중복될 수 있습니다. 상담 기록은 본인이 저장한 결과 건수이며 재상담도 포함합니다. 완료는 현재 상담 완료 상태인 건수입니다. 담당자별 전환율은 현재 배정 건 기준입니다. 전환율은 현재 서비스 도입 확정과 도입 완료 합계를 전체 신청으로 나눈 비율입니다.</p></details>
   </section>`
 }
 const routing=data.routing,rule=routing.config
 const load=id=>routing.loads[id]||0
 const late=data.rows.filter(r=>r.late).length,unassigned=data.rows.filter(r=>r.unassigned).length
 function routingDialog(){
  const toggle=(k,t)=>`<label class="check"><input type="checkbox" name="${k}" ${rule[k]?'checked':''}>${t}</label>`
  show('자동 배정 · 미처리 알림',`<form id="routingForm" class="stack tight">
   <div class="prefLine">${toggle('active','신규 자동 배정')}${toggle('reassign','미처리 자동 재배정')}<button type="button" id="routeHelp" aria-expanded="false" aria-label="자동 배정 도움말">?</button></div>
   <div class="guide" id="routingGuide" hidden>업종이 맞는 담당자 중 진행 건수가 적은 순으로 배정합니다. 동률이면 마지막 신청 번호가 작은 담당자를 우선합니다. 신규·상담 예정·무료 체험과 연락일이 있는 보류 건을 집계합니다. 상담과 준비는 5분 단위입니다. 준비 시간은 상담 사이에만 적용합니다. 기존 예약의 상담 길이는 유지됩니다. 예약 기간은 오늘 포함 최대 90일이며 신청 링크 만료일까지입니다. 종료가 시작보다 이르면 야간 근무입니다. 하루 한도는 자정부터 배정받은 건수로, 직접 배정도 포함합니다. 수동 변경은 한도와 관계없이 가능합니다.</div>
   <small>담당자를 선택해 업종과 예약 조건을 설정하세요. 신규 자동 배정을 켜면 신청자가 빈 시간을 직접 예약할 수 있습니다.</small>
   <div class="pool">${data.staff.map((a,i)=>{
    const selected=Object.hasOwn(rule.pool,a.login)?rule.pool[a.login]:[]
    const shift=Object.hasOwn(rule.shifts,a.login)?rule.shifts[a.login]:{days:[0,1,2,3,4,5,6],start:'00:00',end:'00:00',limit:0,off:[]}
    return `<details data-staff="${i}" name="shift">
     <summary>${esc(a.name)} · ${esc(a.login)}<span>오늘 ${routing.counts[a.login]||0}/<em>${shift.limit||'∞'}</em>건 · <b>${selected.length}개 업종</b></span></summary>
     <div class="prefLine"><small>${routing.statuses[a.login]} · ${readyFor(a.login)}</small><button type="button" data-all>전체 선택</button></div>
     <div class="sectorChecks">${sectors.map(s=>`<label class="check"><input type="checkbox" value="${esc(s)}" ${selected.includes(s)?'checked':''}>${esc(s)}</label>`).join('')}</div>
     <div class="workDays" role="group" aria-label="근무 요일">${[...'월화수목금토일'].map((day,n)=>`<label><input type="checkbox" value="${n}" ${shift.days.includes(n)?'checked':''}><span>${day}</span></label>`).join('')}</div>
     <div class="shiftTimes"><label>시작<input type="time" data-start required value="${shift.start}"></label><label>종료<input type="time" data-end required value="${shift.end}"></label><label>하루 한도<input type="number" data-limit min="0" max="9999" required value="${shift.limit}"></label></div>
     <small>한국 시간 · 시작과 종료가 같으면 종일 · 0건은 무제한</small>
     <div class="slotRules">
      <div class="shiftTimes">
       <label>상담 (분)<input type="number" data-duration min="10" max="180" step="5" required value="${shift.duration??30}"></label>
       <label>준비 (분)<input type="number" data-buffer min="0" max="120" step="5" required value="${shift.buffer??0}"></label>
       <label>예약 기간 (일)<input type="number" data-horizon min="1" max="90" required value="${shift.horizon??21}"></label>
      </div>
      <small data-preview></small>
     </div>
     <details class="timeBlocks">
      <summary>예약 제외 시간 <span data-block-count></span></summary>
      <div class="blockList"></div>
      <div class="blockFields"><select aria-label="제외 유형" data-kind-block><option>점심</option><option>휴게</option><option>개인</option></select>
       <input type="date" aria-label="개인 일정 날짜" data-on hidden>
       <input aria-label="제외 시작" type="time" data-from><input aria-label="제외 종료" type="time" data-until>
       <button type="button" data-add-block>추가</button></div>
      <small data-block-error role="alert"></small>
      <small>점심·휴게는 매일, 개인 일정은 지정일에 적용됩니다. 종료가 더 이르면 다음 날까지 제외합니다. 기존 예약은 유지됩니다.</small>
     </details>
     <div class="offRow"><label>휴무일<input type="date" data-date></label><button type="button" data-add>+ 휴무일</button></div>
     <div class="offList"></div></details>`
   }).join('')}</div>
   <div class="prefLine"><strong>담당자 배정·해제 알림</strong><div class="row">${toggle('email','이메일')}${toggle('kakao','알림톡')}</div></div>
   <div class="prefLine"><strong>관리자 지연·재배정 알림</strong><div class="row">${toggle('admin_email','이메일')}${toggle('admin_kakao','알림톡')}</div></div>
   <div class="prefGrid"><label>미처리 기준 (시간)<input type="number" required min="1" max="720" name="hours" value="${rule.hours}"></label><label>알림톡 템플릿 ID<input name="template" value="${esc(rule.template)}" placeholder="SOLAPI 승인 ID"></label></div>
   <small>접수·배정·상담 결과 등록 후 경과 시간입니다. 다음 연락일이 있으면 그날이 끝난 뒤부터 계산합니다. 자동 재배정을 켜면 이미 지연된 건도 대상에 포함되며 이전 담당자에게 되돌리지 않습니다.</small>
   <small>담당자는 계정 수신처, 관리자는 사이트 · 알림 설정의 수신처를 사용합니다. 알림톡 변수는 #{상태}, #{관리번호}입니다.</small>
   <details><summary>최근 알림 이력 · ${routing.jobs.length}건</summary><div class="deliveryRows">${routing.jobs.map(j=>`<div><span>${stamp(j.changed)} · A-${String(j.lead).padStart(6,'0')} · ${esc(j.kind)}<br>${['미처리','관리자 재배정'].includes(j.kind)?'관리자':esc(staffName(j.owner))} · ${names[j.channel]}</span><b>${esc(j.state)}</b></div>`).join('')||'발송 기록이 없습니다.'}</div></details>
   ${submit('설정 저장')}</form>`)
  $('routeHelp').onclick=e=>{const g=$('routingGuide');g.hidden=!g.hidden;e.currentTarget.setAttribute('aria-expanded',!g.hidden)}
  const groups=[...document.querySelectorAll('[data-staff]')]
  const timeBlocks=new Map()
  for(const g of groups){
   const all=g.querySelector('[data-all]'),inputs=[...g.querySelectorAll('.sectorChecks input')]
   const login=data.staff[g.dataset.staff].login
   timeBlocks.set(g,setupBlocks(g,rule.shifts[login]?.blocks||[],data.today))
   const off=new Set(rule.shifts[login]?.off||[])
   const day=g.querySelector('[data-date]'),list=g.querySelector('.offList')
   function drawOff(){
    list.innerHTML=[...off].sort().map(t=>'<button type="button" data-off="'+esc(t)+'" aria-label="'+esc(t)+' 휴무 취소">'+esc(t)+' ×</button>').join('')
    list.querySelectorAll('button').forEach(b=>b.onclick=()=>{off.delete(b.dataset.off);drawOff()})
   }
   drawOff()
   g.querySelector('[data-add]').onclick=()=>{if(!day.value){day.focus();return}off.add(day.value);day.value='';drawOff()}
   function sync(){
    const n=inputs.filter(i=>i.checked).length
    g.querySelector('summary b').textContent=n+'개 업종'
    all.textContent=n===inputs.length?'전체 해제':'전체 선택'
   }
   const cap=g.querySelector('[data-limit]')
   cap.oninput=()=>g.querySelector('summary em').textContent=Number(cap.value)||'∞'
   function preview(){
    const read=k=>g.querySelector('[data-'+k+']').value
    const interval=Number(read('duration'))+Number(read('buffer'))
    g.querySelector('[data-preview]').textContent='상담 시작 간격 '+interval+'분 · 오늘 포함 '+read('horizon')+'일간 예약'
   }
   g.oninput=preview
   preview()
   g.onchange=sync
   all.onclick=()=>{const next=inputs.some(i=>!i.checked);inputs.forEach(i=>i.checked=next);sync()};sync()
  }
  form('routingForm',async(d,fd)=>{
   const pool=Object.create(null),shifts=Object.create(null)
   for(const g of groups){
    const query=q=>g.querySelector(q).value
    const days=[...g.querySelectorAll('.workDays input:checked')].map(e=>Number(e.value))
    if(query('[data-date]'))g.querySelector('[data-add]').click()
    const off=[...g.querySelectorAll('[data-off]')].map(b=>b.dataset.off)
    shifts[data.staff[g.dataset.staff].login]={days,off,blocks:timeBlocks.get(g),start:query('[data-start]'),end:query('[data-end]'),limit:Number(query('[data-limit]')),
      duration:Number(query('[data-duration]')),buffer:Number(query('[data-buffer]')),horizon:Number(query('[data-horizon]'))}
    const selected=[...g.querySelectorAll('.sectorChecks input:checked')].map(i=>i.value)
    if(selected.length)pool[data.staff[g.dataset.staff].login]=selected
   }
   for(const k of ['active','reassign','email','kakao','admin_email','admin_kakao'])d[k]=fd.has(k)
   await api('routing',{...d,pool,shifts,hours:Number(d.hours)})
   modal.close();await leads();toast('배정 기준을 저장했습니다.')
  })
 }
 function transfer(r){
  const people=data.staff.filter(a=>a.login!==r.owner).sort((a,b)=>Number(r.choices.includes(b.login))-Number(r.choices.includes(a.login))||load(a.login)-load(b.login))
  show('상담 담당자 변경',`<form class="stack tight" id="transferForm">
    <div class="guide"><strong>${esc(r.shop)} · ${esc(r.sector)}</strong><br>현재 담당자　${esc(staffName(r.owner)||'미배정')} · ${esc(r.stage)}</div>
    <label>새 담당자<select name="owner" required><option value="">담당자 선택</option>${people.map(a=>`<option value="${esc(a.login)}">${esc(a.name)} (${esc(a.login)}) · 진행 ${load(a.login)}건${r.choices.includes(a.login)?' · 배정 가능':' · '+routing.statuses[a.login]}</option>`).join('')}</select></label>
    <small>진행 상태, 상담 이력과 연락일은 유지합니다. 이전 담당자의 조회 권한은 해제됩니다.</small>
    <small id="destHint" role="status"></small>${submit('배정 저장')}</form>`)
  const select=$('transferForm').elements.owner
  select.onchange=()=>{
   const a=staff(select.value)
   $('destHint').textContent=a?'배정 알림 · '+(Object.keys(names).filter(k=>rule[k]&&a[k]).map(k=>names[k]).join(' · ')||'발송 채널 또는 수신처 없음'):''
  }
  form('transferForm',async d=>{
   await api('routing/'+r.id,{...d,version:r.version})
   modal.close();await leads();toast('담당자를 변경했습니다.')
  })
 }
 function followSettings(){
  show('담당자 연락 알림',`<form id="reminderForm" class="stack tight">
   <div class="prefLine"><label class="check"><input type="checkbox" name="email" ${settings.email?'checked':''}>이메일</label><label class="check"><input type="checkbox" name="kakao" ${settings.kakao?'checked':''}>카카오 알림톡</label><label>한국 시간<input type="time" required name="clock" value="${esc(settings.clock)}"></label></div>
   <label>담당자용 알림톡 템플릿 ID<input name="template" value="${esc(settings.template)}" placeholder="SOLAPI 승인 템플릿" maxlength="100"></label>
   <small>알림톡 변수는 #{상태}와 #{관리번호}입니다. 발송 서버는 사이트 · 알림 설정에서 등록하세요.</small>
   <div class="guide">서버가 실행 중일 때 다음 연락일에 담당자별로 신청 한 건당 채널별 1회 발송합니다. 설정 시각 후 배정하거나 알림을 켜면 당일 건부터 발송합니다. 완료·도입 확정 건은 제외합니다.</div>
   <div class="prefLine"><strong>계정별 수신처</strong>${link(origin+'/admin#accounts','계정 및 권한 ↗')}</div>
   <small>각 담당자의 알림 설정에 등록된 주소와 번호를 사용합니다. 담당자에는 계정 아이디를 선택하세요.</small>
   <div class="deliveryRows">${workload.map(({id})=>`<div><b>${esc(staffName(id)||'미배정')} ${id&&staff(id)?'('+esc(id)+')':''}</b><span>${readyFor(id)}</span></div>`).join('')}</div>
   <details><summary>최근 발송 기록 · ${data.jobs.length}건</summary><div class="deliveryRows">${data.jobs.map(j=>`<div><span>${stamp(j.changed)} · A-${String(j.lead).padStart(6,'0')}<br>${esc(staffName(j.owner))} · ${names[j.channel]}</span><b>${esc(j.state)}</b></div>`).join('')||'발송 기록이 없습니다.'}</div></details>
   ${submit('알림 설정 저장')}</form>`)
  form('reminderForm',async(d,fd)=>{
   await api('follow-settings',{...d,email:fd.has('email'),kakao:fd.has('kakao')})
   modal.close();await leads();toast('담당자 알림 설정을 저장했습니다.')
  })
 }
 root.innerHTML=`${board()}
 <section class="card leadResults"><div class="prefLine"><h2 id="resultTitle">신청자 목록</h2><button id="clearLeads">전체 보기</button></div><div class="tools"><input id="find" placeholder="상호, 업종, 이름, 연락처, 담당자 검색" aria-label="신청자 검색"><select id="filter" aria-label="진행 상태"><option value="">전체 상태</option>${opts(config.stages,filter)}</select><select id="ownerFilter" aria-label="상담 담당자"><option value="">전체 담당자</option><option value="!">미배정</option>${owners.map(id=>'<option value="user:'+esc(id)+'">'+esc(staffName(id))+'</option>').join('')}</select><button id="reload">새로고침</button></div>
 <div id="list"></div><small>신청일 기준 90일간 조회 · 연락처는 상세 보기에서 확인하세요.</small></section>`
 function draw(){
  const own=$('ownerFilter').value
  const rows=data.rows.filter(r=>(mode==='all'||r[mode])&&(!own||(own==='!'?!r.owner:'user:'+r.owner===own))&&(!$('filter').value||r.stage===$('filter').value)&&[r.shop,r.sector,r.contact,r.owner,staffName(r.owner),r.phone].join(' ').toLowerCase().includes($('find').value.trim().toLowerCase()))
  $('resultTitle').textContent=(mode==='converted'?'도입 전환':mode==='late'?'처리 지연':mode==='unassigned'?'미배정':groups[mode])+' · '+rows.length+'건'
  document.querySelectorAll('[data-route]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.route===mode))
  $('leadBoard').dataset.mode=mode
  document.querySelectorAll('[data-group]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.group===mode))
  $('list').innerHTML=rows.map(r=>`<div class="item"><div><small>A-${String(r.id).padStart(6,"0")} · ${stamp(r.created)} · ${esc(r.sector)} · ${esc(r.channel)}</small><h3>${esc(r.shop)}</h3><p>${esc(r.contact)} · 끝자리 ${esc(r.phone.slice(-4))} · ${esc(r.volume)}</p><p class="ownerLine">${r.late?'<b class="routeFlag">처리 지연 · </b>':''}담당　${esc(staffName(r.owner)||'미배정')}${r.follow?'　·　연락일 '+esc(r.follow)+' '+esc(r.clock):''}</p></div><div class="leadBtns"><span class="status ${r.stage==='상담 예정'?'hot':''}">${esc(r.stage)}</span><button data-id="${r.id}">상담 관리</button>${['상담 완료','서비스 도입 확정','도입 완료'].includes(r.stage)?'':'<button data-transfer="'+r.id+'">'+(r.owner?'재배정':'배정')+'</button>'}</div></div>`).join('')||'<p>해당하는 신청이 없습니다.</p>'
 }
 $('apptManage').onclick=()=>appointmentPanel()
 calendarView(data,true)
 $('routeSettings').onclick=routingDialog
 document.querySelectorAll('[data-route]').forEach(b=>b.onclick=()=>narrow(b.dataset.route))
 $('followSettings').onclick=followSettings
 function narrow(group='all',owner=''){
  mode=group;$('filter').value=$('find').value='';$('ownerFilter').value=owner;draw()
 }
 $('clearLeads').onclick=()=>narrow()
 document.querySelectorAll('[data-group]').forEach(b=>b.onclick=()=>narrow(b.dataset.group))
 document.querySelectorAll('[data-owner]').forEach(b=>b.onclick=()=>narrow('all',b.dataset.owner?'user:'+b.dataset.owner:'!'))
 document.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>openLead(+b.dataset.open))
 $('notify').onclick=()=>configure()
 $('openReceipts').onclick=()=>receiptCenter()
 if(location.hash==='#settings'){history.replaceState(null,'','/leads');configure()}
 $('ownerFilter').value=ownerFilter
 $('ownerFilter').onchange=draw
 $('find').value=old;$('find').oninput=$('filter').onchange=draw;$('reload').onclick=leads;draw()
 $('list').onclick=e=>{
  if(e.target.dataset.transfer)return transfer(data.rows.find(r=>r.id===Number(e.target.dataset.transfer)))
  openLead(Number(e.target.dataset.id))
 }
 function openLead(id){
  const r=data.rows.find(r=>r.id===id);if(!r)return
  show(r.shop,`<form id="edit" class="stack tight"><p>${esc(r.sector)} · ${esc(r.contact)} · ${esc(r.phone)}${r.business?'<br>사업자번호 '+esc(r.business.replace(/^(\d{3})(\d{2})/,'$1-$2-')):''}<br>${esc(r.needs)}</p>
  <div class="grid2 tight"><label>진행 상태<select name="stage">${opts(config.stages,r.stage)}</select></label><label>상담 담당자<input name="owner" list="staffList" autocomplete="off" placeholder="계정 선택 또는 직접 입력" maxlength="64" value="${esc(r.owner)}"><datalist id="staffList">${data.staff.map(a=>'<option value="'+esc(a.login)+'">'+esc(a.name)+'</option>').join('')}</datalist></label></div>
  <label>다음 연락일<input type="date" name="follow" value="${esc(r.follow)}"></label>
  <small id="followHint"></small>
  <small id="stageHint" class="guide" role="status"></small>
  <label>상담 메모<textarea name="memo" rows="3" maxlength="600">${esc(r.memo)}</textarea></label>
  <details><summary>관리자 접수 알림</summary>${Object.entries(alerts.jobs[r.id]||{}).map(([k,v])=>'<div class="between"><small>'+names[k]+' · '+esc(v)+'</small>'+(!['발송 접수','발송 중','대기','재시도'].includes(v)?'<button type="button" data-retry="'+k+'">다시 발송</button>':'')+'</div>').join('')||'<small>설정 이전 신청</small>'}</details>
  ${consultationLog(data.results[r.id])}
  <details><summary>진행 이력</summary>${(data.changes[r.id]||[]).map(x=>'<p>'+stamp(x.at)+' · '+esc(x.stage)+' · '+esc(x.owner)+' ('+esc(x.actor)+')</p>').join('')}<p>${stamp(r.created)} · 신청 접수</p></details>
  <div class="prefLine"><button class="danger" type="button" id="remove">신청 정보 삭제</button>${submit('저장')}</div></form>`)
  const stage=$('edit').elements.stage
  function hint(){
   const {owner,follow}=$('edit').elements
   const user=staff(owner.value.trim())
   const available=Object.keys(names).filter(k=>settings[k]&&user?.[k]).map(k=>names[k])
   $('followHint').textContent=(!user?'계정 아이디를 선택해야 담당자가 조회할 수 있습니다. ':!r.assigned&&user.login===r.owner?'저장하면 담당자 계정에 연결됩니다. ':'')+'담당자 알림 · '+(!follow.value?'다음 연락일을 등록하세요.':['상담 완료','도입 완료','서비스 도입 확정'].includes(stage.value)?'완료 및 도입 확정 건은 제외됩니다.':follow.value<data.today?'연락일이 지났습니다.':!user?'활성 계정 아이디를 선택하세요.':!settings.email&&!settings.kakao?'꺼짐':available.length?available.join(' · ')+' · '+settings.clock:'수신처 미등록')
   $('stageHint').textContent=!r.updates?'신청자가 진행 안내를 신청하지 않았습니다.':stage.value===r.stage?'진행 안내 · '+names[r.updates]+' 수신 동의 · 상태 변경 시에만 안내합니다.':
    data.enabled[r.updates].includes(stage.value)?'저장 시 '+names[r.updates]+'으로 '+stage.value+' 안내를 보냅니다.':'해당 단계의 '+names[r.updates]+' 안내가 꺼져 있습니다.'
  }
  $('edit').elements.owner.oninput=$('edit').elements.follow.oninput=stage.onchange=hint;hint()
  async function update(d){
   const result=await api('leads/'+r.id,{...d,version:r.version})
   modal.close();await leads();toast(result.notification||'저장했습니다.')
  }
  form('edit',update)
  document.querySelectorAll('[data-retry]').forEach(b=>b.onclick=async()=>{
   if(!confirm('이미 도착했는지 확인하세요. 다시 발송하면 요금이 발생할 수 있습니다.'))return
   try{await api('alerts/'+r.id+'/'+b.dataset.retry,{});modal.close();await leads()}catch(e){$('edit').querySelector('.error').textContent=e.message}
  })
  $('remove').onclick=()=>{if(confirm('신청 정보와 진행 이력을 영구 삭제할까요?'))update({delete:true}).catch(e=>$('edit').querySelector('.error').textContent=e.message)}
 }
}
async function start(){
 if(location.pathname==='/app'&&location.hash.startsWith('#call/')){
  document.body.classList.add('private')
  return (await import('/portal/service.js')).customer(location.hash.slice(6))
 }
 config=await api('options');sectors=Object.keys(config.examples)
 if(['/','/portal'].includes(location.pathname))return landing()
 document.body.classList.add('private')
 if(location.pathname==='/leads'){document.title='신청자 관리 · 콜하루';return leads()}
 studio=(await import('/portal/studio.js')).studio
 document.title='우리 가게 · 콜하루'
 try{await refreshMe();openOwnerRoute()}catch(e){
  if(e.status!==401)throw e
  const query=new URLSearchParams(location.search),join=query.has('join'),login=document.documentElement.dataset.login
  if(login&&!query.has('id'))return location.replace(login+(join?'#join':''))
  account(join)
 }
}
window.addEventListener('hashchange',()=>{
 if(location.pathname==='/leads'&&(['#billing','#conversion','#retention','#executive','#forecast','#goals','#progress','#briefing'].includes(location.hash)||$('billingPanel')||$('conversion')||$('retention')||$('executive')||$('forecast')||$('goals')||$('progress')||$('briefing')))return leads()
 if(location.pathname==='/app'&&me?.profile)openOwnerRoute()
})
start().catch(e=>root.textContent=e.message)
