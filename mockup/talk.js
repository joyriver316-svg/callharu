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
const shopName=s=>s.names[lang]||s.name
const streetName=s=>s.addresses[lang]||s.street
const bilingual=(local,original)=>local===original?original:
  `<span class="pair">${local}<small lang="ko">${original}</small></span>`
const namePair=s=>bilingual(shopName(s),s.name)
const streetPair=s=>bilingual(streetName(s),s.street)
const normalize=q=>q.normalize('NFKC').toLowerCase().replace(/[\s,·-]/g,'')
function results(){
  const query=normalize(state.query)
  return shops.filter(s=>s.area===state.area && (!(foreign()||state.onlyAI)||available(s)) && (!state.onlyOpen||!s.closed)
    && (state.cat==='all'||state.cat===s.cat) && (!query||[...s.names,...s.addresses,copy[s.cat]].some(v=>normalize(v).includes(query))))
    .sort((a,b)=>(state.sort?Number(b.ai)-Number(a.ai):0)||a.dist-b.dist)
}
function layout(){
  document.documentElement.lang=locales[lang]
  const nav=['home','map','mine','log'].map(k=>toggle('page:'+k,icon(k==='home'?'pin':k,21)+t(k),state.page===k,'nav '+k)).join('')
  header.innerHTML=`<div class="brand-group">${btn('page:home','<img src="../home/haru-logo.png" alt="">Callharu <b>TALK</b>','brand')}${btn('about',t('mock'),'demo')}</div>
    <nav>${nav}</nav>${btn('langs',languageLabel(lang)+icon('down',15),'lang',t('language')+' · '+languageNames[lang],'aria-haspopup="dialog"')}`
  if(['home','map'].includes(state.page))explore()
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
     <div class="legend"><span>${iconText('wave','aiOn')}</span>${foreign()?'':'<span>'+iconText('phone','regular')+'</span>'}</div>
     <small class="map-note">${t('demoMap')}</small>
    </div>`
  const input=$('query')
  input.value=state.query
  input.oninput=()=>{state.query=input.value;updateResults()}
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)input.blur()}
  mapActions()
  updateResults()
}
function labels(){
  const g=state.area===0
  const names=[
    [49,56,g?'강남역':'역삼역','station'],[29,43,g?'강남대로':'논현로','vertical'],[72,47,'테헤란로','road'],
    [18,69,g?'서초대로':'테헤란로','road'],[68,10,g?'역삼동':'역삼1동','hood'],[12,40,g?'서초동':'역삼동','hood'],
    [13,53,g?'서초초등학교':'역삼초등학교','landmark'],[85,16,g?'국기원':'역삼공원','green'],
    [84,78,g?'역삼문화센터':'역삼중학교','landmark'],[52,19,g?'강남대로 98길':'논현로 97길','road'],
    [43,86,g?'서초2동':'역삼2동','hood'],[67,84,g?'역삼로':'도곡로','road'],
    [47,49,'','me'],[19,84,'','parkDot'],[78,62,'','parkDot'],[14,48,'','parkDot']
  ]
  return names.map(([x,y,name,cls])=>`<span class="mapLabel ${cls}" style="left:${x}%;top:${y}%" ${cls==='me'?'title="'+t('current')+'"':''}>${name}</span>`).join('')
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
    <div class="actions">${available(s)?btn('voice:'+s.id,iconText('wave','voice'),'tint'):''}
    ${btn('dial:'+s.id,iconText('phone','phone'),'outline')}</div>
    </article>`).join('')||empty('empty','reset','reset')
  $('rows').scrollTop=0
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
// Expand the two-line labels away from the busy map center without moving the pin tip.
function pinAnchor(x){
  if(!foreign()||x<30||x>70)return 50
  return x<50?63:37
}
function moveMap(){
  const map=$('map')
  if(!map)return
  const limX=map.clientWidth*(view.z-1)/2,limY=map.clientHeight*(view.z-1)/2
  view.x=Math.max(-limX,Math.min(view.x,limX))
  view.y=Math.max(-limY,Math.min(view.y,limY))
  $('paper').style.transform=`translate(${view.x}px,${view.y}px) scale(${view.z})`
  $('paper').style.setProperty('--inv',1/view.z)
  document.querySelector('[data-action=minus]').disabled=view.z<=1
  document.querySelector('[data-action=plus]').disabled=view.z>=2
}
function mapActions(){
  const map=$('map')
  let drag
  map.onpointerdown=e=>{
    if(e.target.closest('button')||view.z===1)return
    drag=[e.clientX-view.x,e.clientY-view.y]
    map.setPointerCapture(e.pointerId)
  }
  map.onpointermove=e=>{
    if(!drag)return
    view.x=e.clientX-drag[0];view.y=e.clientY-drag[1];moveMap()
  }
  map.onlostpointercapture=()=>{drag=null}
  moveMap()
}
window.addEventListener('resize',moveMap)
function empty(k,act,label){
  return `<div class="empty">${icon('search',30)}<p>${t(k)}</p>${btn(act,t(label),'outline')}</div>`
}
function records(){
  const mine=state.page==='mine'
  main.className='records'
  const tabs=['upcoming','done','cancelled']
  const tab=b=>tabs.includes(b.status)?b.status:'upcoming'
  const rows=mine?bookings.map((b,i)=>tab(b)===state.tab?btn('booking:'+i,
    `${storefront(shops[b.shop])}<span class="info">${badge(b.status)}<strong>${namePair(shops[b.shop])}</strong><span>${dateText(b)}</span><span>${t(b.item)}</span>${b.request?badge('requestPending'):''}</span>${icon('right')}`,'record'):'').join(''):
    activity.map(e=>btn(e.status==='queued'?'queued:'+e.shop:'shop:'+e.shop,
      `${storefront(shops[e.shop])}<span class="info">${badge(e.status)}<strong>${namePair(shops[e.shop])}</strong><span>${t(e.mode)} · ${e.time}</span></span>${icon('right')}`,'record')).join('')
  main.innerHTML=`<section><h1>${t(state.page)}</h1><p class="sub">${t(mine?'sampleBookings':'recent')}</p>
    ${mine?'<div class="tabs">'+tabs.map(k=>toggle('tab:'+k,t(k)+' '+bookings.filter(b=>tab(b)===k).length,state.tab===k)).join('')+'</div>':''}
    ${rows||empty(mine?'noBooking':'noHistory','page:home','home')}</section>`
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
const shopInfo=(s,showAddress=true)=>`<div class="summary">${storefront(s)}<div>${flag(s)}<h3>${namePair(s)}</h3>${t(s.cat)}${showAddress?(foreign()?streetPair(s):' · '+s.street):''}</div></div>`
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
function detail(s){
  const ai=available(s)
  popup(t('shopDetails'),`${shopInfo(s,false)}
    <div class="facts"><div>${icon('log',17)} ${status(s)} <span>${timeRange(s)}</span></div>
    <div>${icon('pin',17)} ${streetPair(s)} <span>· ${s.dist}m</span></div>
    ${ai?`<div>${icon('world',17)} <span>${languageNames.join(' · ')}</span></div>`:''}</div>
    ${ai?`<h4>${t('topic')}</h4><div class="topics">${['hours','address','check'].map(k=>pressed('topic:'+k,t(k),state.topic===k)).join('')}</div>
    ${primary('voice:'+s.id,'voice','wave')}
    <div class="actions">${btn('dial:'+s.id,iconText('phone','phone'),'outline')}${btn('callback:'+s.id,iconText('callback',queued(s.id)?'queued':'callback'),'outline')}</div>`:btn('call:'+s.id,icon('phone',18)+(foreign()?staffLabel():t('phone')),'primary')}
    ${reminder()}`)
}
function showCalls(s){
  if(!available(s))return confirmCall(s,'call')
  popup(t('callOptions'),shopInfo(s)+['direct','callback','call'].map(k=>btn(k+':'+s.id,
    `${icon(k==='direct'?'wave':k==='callback'?'callback':'phone')}${k==='call'?staffLabel():t(k==='callback'&&queued(s.id)?'queued':k)}${icon('right',17)}`,'option')).join('')+reminder(),'shop:'+s.id)
}
function confirmCall(s,mode){
  if(mode!=='call'&&!available(s))return
  if(mode==='callback'&&queued(s.id))return showQueue(s)
  const back=state.book!=null?'booking:'+state.book:'dial:'+s.id
  popup(mode==='call'?staffLabel():t(mode),shopInfo(s)+(mode==='call'?'':context(s))+
    `<p>${t(({call:'callNote',direct:'aiNote',callback:'backNote'})[mode])}</p>`+
    (mode==='callback'?'<h3>010-••••-1234</h3>'+primary('request','askBack','callback'):primary('simulate:'+mode,'sim','phone'))+
    reminder(),s.ai?back:'shop:'+s.id)
}
function showQueue(s){
  popup(t('queued'),shopInfo(s)+`<p>010-••••-1234 · ${t('queued')}</p>`+
    primary('close','ok')+btn('revoke',t('revoke'),'outline wide')+reminder())
}
function startSession(s,mode){
  if(session||(!s.ai&&mode!=='call'))return
  const v=mode==='voice',b=bookings[state.book]
  session={mode,start:Date.now(),muted:false}
  popup(t(mode),`<div class="call-head"><div class="pulse">${icon(v?'wave':'phone',36)}</div>
    <h3>${namePair(s)}</h3><small>${t('connected')} · <time id="elapsed">00:00</time></small></div>
    ${v?`${context(s)}<div id="transcript" aria-live="polite"><p>${t(b?'bookingHello':'welcome')}</p></div>
    <div class="topics" id="samples">${[...(b?['qBooking']:[]),'qHours','qAddr'].map(k=>btn('ask:'+k,t(k),'chip')).join('')}</div>
    <p class="remark" id="micHint">${t('voiceNote')}</p>`:reminder()}
    <div class="actions">${v?btn('mute',iconText('mic','mute'),'outline','', 'id="mic"'):''}${btn('end',iconText('phone','hang'),'end')}</div>`,'','live')
  timer=setInterval(()=>{
    const sec=Math.floor((Date.now()-session.start)/1000)
    $('elapsed').textContent=[Math.floor(sec/60),sec%60].map(n=>String(n).padStart(2,'0')).join(':')
  },1000)
}
function answer(s,key){
  if(session?.muted)return
  const reply=key==='qAddr'?streetPair(s):key==='qBooking'?dateText(bookings[state.book]):timeRange(s)
  const transcript=$('transcript')
  transcript.insertAdjacentHTML('beforeend',`<p class="me">${t(key)}</p><p>${reply}</p>`)
  transcript.scrollTop=transcript.scrollHeight
}
function showBooking(id){
  state.book=id
  const b=bookings[id],s=shops[b.shop]
  state.current=b.shop
  state.topic='check'
  const active=['waiting','confirmed'].includes(b.status)
  popup(t('detail'),`${shopInfo(s)}<div class="facts">${badge(b.status)}<h3>${dateText(b)}</h3>${t(b.item)}</div>
   ${b.request?`<p>${t(b.request)} ${b.newTime||''} · ${t('requestPending')}</p><p class="sub">${t('review')}</p>`:''}
   ${active&&available(s)?primary('voice:'+s.id,'voice','wave'):''}
   ${active&&!b.request?`<div class="actions">${['change','cancel'].map(k=>btn('edit:'+k,t(k),'outline')).join('')}</div>`:''}
   ${btn('shop:'+s.id,iconText('pin','view'),'text wide')}`)
}
function editBooking(action){
  const b=bookings[state.book]
  popup(t(action),shopInfo(shops[b.shop])+`<p>${dateText(b)}</p>`+
    (action==='change'?`<label>${t('newTime')} <select id="newTime">${['14:00','16:30','19:00'].map(h=>'<option>'+h+'</option>').join('')}</select></label>`:'')+
    `<p class="sub">${t('review')}</p>`+primary('submit:'+action,'submit')+reminder(),'booking:'+state.book)
}
function action(value){
  const [a,arg]=value.split(':'),id=Number(arg)
  if(!sheet.open||a==='shop'){
    state.topic=''
    state.book=null
  }
  if(['shop','voice','dial','direct','callback','call','queued'].includes(a))state.current=id
  const s=shops[state.current]
  switch(a){
    case 'page': state.page=arg;layout();break
    case 'cat': state.cat=arg;explore();break
    case 'reset': Object.assign(state,initial());view={x:0,y:0,z:1};explore();break
    case 'ai': state.onlyAI=!state.onlyAI;updateResults();break
    case 'open': state.onlyOpen=!state.onlyOpen;updateResults();break
    case 'sort': state.sort=!state.sort;updateResults();break
    case 'center': view={x:0,y:0,z:1};moveMap();break
    case 'plus':case 'minus': view.z+=a==='plus' ? .25 : -.25;moveMap();break
    case 'about': popup(t('mock'),reminder()+primary('close','ok'));break
    case 'langs': popup(t('language'),locales.map((code,i)=>btn('lang:'+i,languageLabel(i)+(i===lang?icon('ok'):''),'option '+(i===lang?'chosen':''),'',`aria-pressed="${i===lang}"`)).join(''),'','languages');break
    case 'lang': lang=id;try{localStorage.setItem('callharu.mock.lang',locales[id])}catch{}closePopup();layout();break
    case 'areas': popup(t('place'),`<p class="sub">${t('denied')}</p>`+btn('area:0',iconText('target','current'),'option')+[0,1].map(i=>rowButton('area:'+i,'area'+i,state.area===i)).join(''));break
    case 'area': state.area=id;closePopup();action('reset');break
    case 'shop': detail(s);break
    case 'topic':state.topic=arg===state.topic?'':arg;detail(s);break
    case 'dial':showCalls(s);break
    case 'direct':case 'callback':case 'call':confirmCall(s,a);break
    case 'queued':showQueue(s);break
    case 'request':if(available(s)&&!queued(s.id))record('callback',s.id,'queued');showQueue(s);break
    case 'revoke':queued(s.id).status='cancelled';closePopup();if(state.page==='log')records();note(t('cancelled'));break
    case 'voice':startSession(s,'voice');break
    case 'simulate':startSession(s,arg);break
    case 'mute':
      session.muted=!session.muted
      $('mic').innerHTML=session.muted?iconText('muted','unmute'):iconText('mic','mute')
      $('micHint').textContent=t(session.muted?'muted':'voiceNote')
      $('samples').querySelectorAll('button').forEach(el=>el.disabled=session.muted)
      break
    case 'ask': answer(s,arg);break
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
layout()
