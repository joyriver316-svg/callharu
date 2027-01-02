'use strict'
const $ = id=>document.getElementById(id)
const header=$('header'),main=$('main'),sheet=$('sheet')
const browserLocale=new Intl.Locale(navigator.language||'en')
const preferred=browserLocale.language==='zh'?'zh-'+browserLocale.maximize().script:browserLocale.language
let lang=locales.indexOf(locales.includes(preferred)?preferred:'en')
try{
  const saved=locales.indexOf(localStorage.getItem('callharu.mock.lang'))
  if(saved>=0)lang=saved
}catch{}
const t=k=>copy[k].split('|')[lang]
const foreign=()=>locales[lang]!=='ko'
const staffLabel=()=>t('call')+(foreign()?' · '+t('staffOnly'):'')
const languageLabel=i=>languageFlag(locales[i])+'<span lang="'+locales[i]+'">'+languageNames[i]+'</span>'
const iconText=(i,k)=>icon(i,18)+t(k)
const btn=(act,html,cls='',label='',attr='')=>`<button type="button" data-action="${act}" class="${cls}" ${label?'aria-label="'+label+'"':''} ${attr}>${html}</button>`
const toggle=(act,html,on,cls='')=>btn(act,html,cls+(on?' on':''),'',`aria-pressed="${on}"`)
const pressed=(act,html,on)=>toggle(act,html,on,'chip')
const flag=s=>s.ai?`<span class="tag ai">${iconText('wave','ai')}</span>`:`<span class="tag">${t('regular')}</span>`
const status=s=>`<span class="hours ${s.closed?'off':''}">${t(s.closed?'closed':'open')}</span>`
const timeRange=s=>s.end==='24:00'?t('always'):s.start+' – '+s.end
const hoursText=s=>s.end==='24:00'?t('always'):lang===0||lang===2?(s.closed?s.start:s.end)+' '+t(s.closed?'next':'until'):t(s.closed?'next':'until')+' '+(s.closed?s.start:s.end)
const badge=k=>`<span class="tag ${k}">${t(k)}</span>`
const dateText=b=>{
  const d=new Date()
  d.setDate(d.getDate()+b.days)
  return d.toLocaleDateString(locales[lang],{month:'short',day:'numeric',weekday:'short'})+' · '+b.time
}
const initial=()=>({query:'',cat:'all',onlyAI:false,onlyOpen:false,sort:false})
const state={page:'home',area:0,...initial(),tab:'upcoming',current:null,topic:'',book:null}
const activity=[]
let timer,session,dialogAction,toastTimer
let view={x:0,y:0,z:1}
const qMobile=matchMedia('(max-width: 800px)')
const available = s=>Boolean(s.ai) // The mock uses translated sample replies, not live speech.
function channels(s){
  const reserve=window.guestBookings && window.callharuPhone?.sample(s)?.booking
  const book=reserve?btn('reserve:'+s.id,B('예약하기'),'reserve wide'):''
  if(chatOnly())return book+(available(s)?btn('chat:'+s.id,iconText('chat','chat'),'outline wide'):'')
  return book+`<div class="actions channels">${available(s)
    ?btn('chat:'+s.id,iconText('chat','chat'),'tint')+btn('voice:'+s.id,iconText('wave','voice'),'tint')+btn('dial:'+s.id,iconText('phone','aiCall'),'outline')
    :btn('dial:'+s.id,iconText('phone','phone'),'outline')}</div>`
}
const shopName=s=>s.names[lang]||s.name
const streetName=s=>s.addresses[lang]||s.street
const bilingual=(local,original)=>local===original?original:
  `<span class="pair">${local}<small lang="ko">${original}</small></span>`
const namePair=s=>bilingual(shopName(s),s.name)
const streetPair=s=>bilingual(streetName(s),s.street)
const normalize=q=>q.normalize('NFKC').toLowerCase().replace(/[\s,·-]/g,'')
function layout(){
  document.documentElement.lang=locales[lang]
  if(typeof liveDirectory==='function')return liveDirectory()
  const nav=['home','map','mine','log'].map(k=>toggle('page:'+k,icon(k==='home'?'pin':k,21)+t(k),state.page===k,'nav '+k)).join('')
  header.innerHTML=`<div class="brand-group">${btn('page:home','<img src="../shared/assets/logos/haru-logo.png" alt="">Callharu <b>TALK</b>','brand')}${btn('about',t('mock'),'demo')}</div>
    <nav>${nav}</nav><div class="tools">${btn('help',icon('help',18)+'<span>'+helpSteps[locales[lang]][0]+'</span>','help',helpSteps[locales[lang]][0],'aria-haspopup="dialog"')}${btn('langs',languageLabel(lang)+icon('down',15),'lang',t('language')+' · '+languageNames[lang],'aria-haspopup="dialog"')}</div>`
  window.callharuRoles?.render()
  window.haruPreview?.talkHeader()
  if(['home','map'].includes(state.page))explore()
  else if(state.page==='mine'&&window.guestBookings)guestBookings.mine()
  else records()
}
function explore(){
  main.className='explore '+(state.page==='map'?'map-mode':'')
  main.innerHTML=`<section class="panel">
    <div class="search">
    <div class="areaRow">
     <h1>${btn('areas',icon('pin',24)+t('area'+state.area)+icon('down',20),'location')}</h1>
     ${btn(state.page==='map'?'page:home':'page:map',state.page==='map'?iconText('list','list'):iconText('map','showMap'),'mobileMap')}
    </div>
    <div class="field">${icon('search',22)}<input id="query" type="search" aria-label="${t('find')}" placeholder="${t('find')}"></div>
    <div class="categories">${categories.map(k=>toggle('cat:'+k,`<span>${icon(k,23)}</span>${t(k)}`,k===state.cat,'category '+k)).join('')}</div>
    </div>
    <div id="filters"></div><div id="rows"></div>
    </section>
    <div id="map" role="region" aria-label="${t('demoMap')}">
     <div id="paper">${streetPlan(state.area)}${labels()}<div id="markers"></div></div>
     <div id="maptools">${btn('center',icon('target',21),'',t('center'))}<div>${btn('plus',icon('plus'),'',t('zoomIn'))}${btn('minus',icon('minus'),'',t('zoomOut'))}</div></div>
     <div class="legend"><span>${iconText(chatOnly()?'chat':'wave','aiOn')}</span>${foreign()?'':'<span>'+iconText('phone','regular')+'</span>'}</div>
     <small class="map-note">${t('demoMap')}</small>
    </div>`
  const input=$('query')
  input.value=state.query
  input.oninput=()=>{state.query=input.value;updateResults()}
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)input.blur()}
  mapActions()
  updateResults()
}
function updateResults(){
  const items=results()
  $('filters').innerHTML=`<h2>${t('nearby')} <b>${items.length}</b></h2>
    ${foreign()?'':pressed('ai',icon('wave',15)+t('ai'),state.onlyAI)}
    ${pressed('open',t('open'),state.onlyOpen)}
    ${foreign()?'<span class="filter-note">'+icon('wave',15)+t('supportedOnly')+'</span>':btn('sort',icon('sort',15)+t(state.sort?'orderAI':'distance'),'order')}`
  $('rows').innerHTML=items.map(s=>`<article data-shop="${s.id}">
    ${btn('shop:'+s.id,storefront(s)+`<span class="info">
       <span class="title"><strong>${namePair(s)}</strong>${foreign()?'':flag(s)}</span>
       <span class="meta">${s.dist}m<i></i>${t(s.cat)}<i></i>${foreign()?flag(s):s.street}</span>
       ${foreign()?streetPair(s):''}
       <span class="meta">${status(s)}<i></i>${hoursText(s)}</span>
    </span>`,'shopline')}
    ${channels(s)}
    </article>`).join('')||empty('empty','reset','reset')
  $('rows').scrollTop=0
  window.callharuPhone?.render()
  $('markers').innerHTML=items.map(s=>btn('shop:'+s.id,
    `<span class="pin-icon">${icon(s.ai?'wave':'phone',18)}</span>${namePair(s)}`,'marker '+(s.ai?'partner':'')+(foreign()?' bilingual':''),[...new Set([shopName(s),s.name]),t(s.ai?'aiOn':'regular')].join(' · '),
    `id="pin${s.id}" style="left:${s.x}%;top:${s.y}%;--anchor:${pinAnchor(s.x)}%"`)).join('')||
    `<div class="mapEmpty">${empty('empty','reset','reset')}</div>`
  document.querySelectorAll('article[data-shop]').forEach(el=>{
    const pin=$('pin'+el.dataset.shop)
    for(const type of ['pointerenter','focusin','pointerleave','focusout']){
      el.addEventListener(type,()=>pin.classList.toggle('active',['pointerenter','focusin'].includes(type)))
    }
  })
}
function empty(k,act,label){
  return `<div class="empty">${icon('search',30)}<p>${t(k)}</p>${btn(act,t(label),'outline')}</div>`
}
function popup(title,body,back='',cls=''){
  dialogAction=back
  sheet.className=cls
  sheet.innerHTML=`<div class="modal-head">${back?btn('back',icon('back'),'round',t('back')):''}<h2 id="dialog-title">${title}</h2>${btn('close',icon('x'),'round',t('close'))}</div><div class="modal-body">${body}</div>`
  if(!sheet.open)sheet.showModal()
  sheet.scrollTop=0
  sheet.querySelector('button').focus({preventScroll:true})
}
function closePopup(){
  if(session){
    session.stop?.()
    record(session.mode,state.current,'done')
    session=null
    clearInterval(timer)
    if(state.page==='log')records()
  }
  sheet.close()
  sheet.innerHTML=''
}
sheet.oncancel=e=>{e.preventDefault();closePopup()}
sheet.onclick=e=>{
  const r=sheet.getBoundingClientRect()
  if(e.target===sheet&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))closePopup()
}
function note(msg){
  clearTimeout(toastTimer)
  $('notice').textContent=msg
  toastTimer=setTimeout(()=>{$('notice').textContent=''},2600)
}
const rowButton=(act,key,selected)=>btn(act,t(key)+(selected?icon('ok'):icon('right')),'option '+(selected?'chosen':''))
const primary=(a,k,i)=>btn(a,i?iconText(i,k):t(k),'primary')
const reminder=()=>`<p class="remark">${t('hint')}</p>`
const queued=id=>activity.find(e=>e.shop===id&&e.status==='queued')
function record(mode,id,status){
  activity.unshift({mode,shop:id,status,time:new Date().toLocaleTimeString(locales[lang],{hour:'2-digit',minute:'2-digit'})})
  if(state.page==='log')records()
}
function context(s){
  const b=bookings[state.book]
  return `<div class="context">${languageLabel(lang)}${state.topic?' · '+t(state.topic):''}${b?'<br>'+dateText(b):''}</div>`
}
async function answer(s,key,message=t(key)){
  if(!session||session.muted||session.pending)return
  const current=session
  const transcript=$('transcript')
  const user=document.createElement('p')
  user.className='me'
  user.textContent=message
  transcript.append(user)
  const reply=document.createElement('p')
  transcript.append(reply)
  const request=window.callharuPhone?.ask(s,message)
  if(request){
    current.pending=true
    reply.textContent='…'
    transcript.scrollTop=transcript.scrollHeight
    const controls=sheet.querySelectorAll('.topics button,#compose button,#speak')
    controls.forEach(button=>button.disabled=true)
    try{reply.textContent=await request}
    catch(error){reply.textContent=error.message}
    if(session!==current)return
    current.pending=false
    controls.forEach(button=>button.disabled=current.muted)
  }else if(key==='qAddr')reply.innerHTML=streetPair(s)
  else reply.textContent=key==='qBooking'?dateText(bookings[state.book]):key==='qHours'?timeRange(s):t('chatHint')
  transcript.scrollTop=transcript.scrollHeight
  current.speak?.(key==='qAddr'&&!request?streetName(s):reply.textContent)
}
function action(value){
  const [a,arg]=value.split(':'),id=Number(arg)
  if(!sheet.open||a==='shop'){
    state.topic=''
    state.book=null
  }
  if(['shop','chat','voice','dial','direct','callback','call','queued'].includes(a))state.current=id
  const s=shops[state.current]
  switch(a){
    case 'page': state.page=arg;layout();break
    case 'reserve':guestBookings.start(callharuPhone.sample(shops[id]));break
    case 'cat': state.cat=arg;explore();break
    case 'reset': Object.assign(state,initial());view={x:0,y:0,z:1};explore();break
    case 'ai': state.onlyAI=!state.onlyAI;updateResults();break
    case 'open': state.onlyOpen=!state.onlyOpen;updateResults();break
    case 'sort': state.sort=!state.sort;updateResults();break
    case 'center': view={x:0,y:0,z:1};moveMap();break
    case 'plus':case 'minus': view.z+=a==='plus' ? .25 : -.25;moveMap();break
    case 'about':
    case 'help':{
      const [title,...steps]=helpSteps[locales[lang]]
      if(chatOnly()){
        popup(title,['home','chat','mine'].map((key,i)=>`<div class="help-row"><h4>${t(key)}</h4><p>${steps[i]}</p></div>`).join('')+primary('close','ok'))
        break
      }
      if(window.SpeechRecognition||window.webkitSpeechRecognition)steps[2]=voiceLabels.hint[lang]
      const phoneHelp=window.callharuPhone?.help()
      if(phoneHelp)steps[3]=phoneHelp
      const rows=[['pin','home'],['chat','chat'],['wave','voice'],['phone','aiCall'],['mine','mine']]
      const install=window.callharuInstall?.label()
      popup(title,rows.map(([ico,key],i)=>`<div class="help-row">${icon(ico,21)}<div><h4>${t(key)}</h4><p>${steps[i]}</p></div></div>`).join('')+(phoneHelp?'':reminder())+(install?btn('install',install,'option'):'')+primary('close','ok'))
      break
    }
    case 'install': closePopup();window.callharuInstall?.open();break
    case 'langs': popup(t('language'),locales.map((code,i)=>btn('lang:'+i,languageLabel(i)+(i===lang?icon('ok'):''),'option '+(i===lang?'chosen':''),'',`aria-pressed="${i===lang}"`)).join(''),'','languages');break
    case 'lang': lang=id;try{localStorage.setItem('callharu.mock.lang',locales[id])}catch{}closePopup();layout();break
    case 'areas': popup(t('place'),`<p class="sub">${t('denied')}</p>`+btn('area:0',iconText('target','current'),'option')+[0,1].map(i=>rowButton('area:'+i,'area'+i,state.area===i)).join(''));break
    case 'area': state.area=id;closePopup();action('reset');break
    case 'shop': detail(s);break
    case 'topic':state.topic=arg===state.topic?'':arg;detail(s);break
    case 'dial':if(!window.callharuPhone?.open(s))showCalls(s);break
    case 'direct':case 'callback':case 'call':confirmCall(s,a);break
    case 'queued':showQueue(s);break
    case 'request':if(available(s)&&!queued(s.id))record('callback',s.id,'queued');showQueue(s);break
    case 'revoke':queued(s.id).status='cancelled';closePopup();if(state.page==='log')records();note(t('cancelled'));break
    case 'chat':case 'voice':{
      const begin=()=>a==='chat'?startChat(s):startSession(s,'voice')
      if(window.talkMemory)talkMemory.open(s,begin)
      else begin()
      break
    }
    case 'simulate':startSession(s,arg);break
    case 'mute':
      session.muted=!session.muted
      $('mic').innerHTML=session.muted?iconText('muted','unmute'):iconText('mic','mute')
      session.stop()
      $('micHint').textContent=session.muted?t('muted'):session.hint
      sheet.querySelectorAll('#samples button,#speak').forEach(el=>el.disabled=session.muted||session.pending)
      break
    case 'ask': session?.stop?.();answer(s,arg);break
    case 'end':closePopup();note(t('done'));break
    case 'tab':state.tab=arg;records();break
    case 'booking':showBooking(id);break
    case 'edit':editBooking(arg);break
    case 'submit':Object.assign(bookings[state.book],{request:arg,newTime:$('newTime')?.value});records();showBooking(state.book);break
    case 'back':action(dialogAction);break
    case 'close':closePopup();break
  }
}
document.addEventListener('click',e=>{
  const button=e.target.closest('button[data-action]')
  if(button&&!button.disabled)action(button.dataset.action)
})
qMobile.addEventListener('change',()=>{if(!qMobile.matches&&state.page==='map'){state.page='home';layout()}})
window.callharuRoles?.restore()
window.haruPreview?.restoreTalk()
layout()
