'use strict'
const box=document.querySelector('.lg')
// The mockup has a sample number without a password, and no sign-in by ID.
const mock=document.documentElement.dataset.mock
const connecting=location.pathname==='/connect'
let callerLogin=new URLSearchParams(location.search).get('next')==='caller'
let returnToLookup=false
if(['#social','#link','#social-fail'].includes(location.hash))try{
 returnToLookup=Date.now()-Number(sessionStorage.getItem('callharu-lookup'))<900000
 if(Date.now()-Number(sessionStorage.getItem('callharu-caller-login'))<900000){
  callerLogin=true
  history.replaceState(null,'','/login?next=caller'+location.hash)
 }
 sessionStorage.removeItem('callharu-caller-login')
 sessionStorage.removeItem('callharu-lookup')
}catch{}
let searchText=''
const hint=document.documentElement.dataset.test?'<div class="preview">테스트 중에는 <b>010-0000-0001</b>처럼 010-0000으로 시작하는 번호를 쓰세요. 문자 대신 인증번호가 화면에 나옵니다.</div>':''
const phoneField='<label>휴대폰 번호<input name="phone" type="tel" inputmode="numeric" maxlength="13" placeholder="010-0000-0000" autocomplete="username"></label>'
const newPassword=`<label>새 비밀번호<input name="password" type="password" maxlength="128" placeholder="8자 이상" autocomplete="new-password"></label>
 <label>비밀번호 확인<input name="again" type="password" maxlength="128" autocomplete="new-password"></label>`
const code=`<div class="code"><label>인증번호<input name="code" inputmode="numeric" maxlength="6" placeholder="6자리 숫자" autocomplete="one-time-code"></label><button type="button" id="send">인증번호 받기</button></div><div class="preview" id="note" role="status" hidden></div>`
const verify=hint+phoneField+code+newPassword
const kinds=['미용실','네일아트','병원','여행사','주차장','숙박업','학원','음식점','CS 콜센터']
const back='<p class="foot">비밀번호를 알고 계신가요? <a href="#">로그인</a></p>'
const shopFields='<label>이름<input name="name" maxlength="25" autocomplete="name"></label><label>매장명<input name="shop" maxlength="50" autocomplete="organization" placeholder="예) 하루헤어"></label><label>업종<select name="sector"><option value="">업종을 선택해 주세요</option>'+kinds.map(k=>`<option>${k}</option>`).join('')+'</select></label>'
const agree='<label class="check"><input type="checkbox" name="terms">[필수] 서비스 이용약관에 동의합니다.</label><label class="check"><input type="checkbox" name="privacy">[필수] 개인정보 수집·이용에 동의합니다.</label>'
// Kakao, Naver, Google: the ones this server has keys for (app/settings/social.py). None in the mockup.
const services={kakao:'카카오',naver:'네이버',google:'구글'}
const offered=(document.documentElement.dataset.social||'').split(',').filter(k=>services[k])
const social=offered.length?`<div class="social"><p>간편 로그인</p>${offered.map(k=>`<a class="${k}" href="/api/social/${k}/start">${services[k]}로 계속하기</a>`).join('')}</div>`:''
// waiting: the account that came back from one of them and is not tied to a number yet.
// A new account signs up in three steps: the terms, the phone number, then the shop (only for a number nobody joined with).
let waiting=null,step=0,kept={}
// Optional: a shop may join before it is registered. The last digit checks the others.
const bizField='<label>사업자번호 <small>(선택)</small><input name="business" inputmode="numeric" maxlength="12" placeholder="000-00-00000" autocomplete="off"></label>'
const shopDetails=mock?'':'<label>매장 주소 <small>(선택 · 주소로도 검색할 수 있어요)</small><input name="address" maxlength="160" autocomplete="street-address" placeholder="도로명 주소와 층·호수"></label>'+bizField
function validBusiness(n){
 if(!/^\d{10}$/.test(n))return false
 const d=[...n].map(Number),sum=[1,3,7,1,3,7,1,3,5].reduce((t,w,i)=>t+w*d[i],0)+Math.floor(d[8]*5/10)
 return (10-sum%10)%10===d[9]
}
// Sent here by the public page's reservation button (?next=apply): once signed in, back to that form.
if(new URLSearchParams(location.search).get('next')==='apply')try{sessionStorage.setItem('callharu-next',Date.now())}catch{}
const stepNames=['약관 동의','휴대폰 확인',callerLogin?'회원 정보':'점주 정보']
const steps=()=>`<ol class="steps" aria-label="가입 단계">${stepNames.map((n,i)=>`<li${i===step?' aria-current="step"':i<step?' class="done"':''}><b>${i+1}</b>${n}</li>`).join('')}</ol>`
const views={
 '':{title:'로그인',sub:'콜하루에 오신 것을 환영합니다.',action:'login',button:'로그인',
  fields:phoneField+'<label>비밀번호<input name="password" type="password" maxlength="128" autocomplete="current-password"></label>',
  after:`${social}<nav class="links" aria-label="계정 도움말"><a href="#find">비밀번호 찾기</a><a href="#join">회원가입</a></nav>
   <section class="new"><h2>콜하루가 처음이신가요?</h2><p>가입하면 업종에 맞는 AI 상담사를 바로 만들 수 있습니다.</p>
   <div class="ways">${mock?'<a class="go" href="#join">회원가입</a>':'<a class="go" href="/connect">매장 찾기·등록</a>'}<button type="button" id="trial">가입 없이 둘러보기</button></div></section>${mock?'':'<p class="foot">아이디로 가입하셨나요? <a href="/app?id">아이디로 로그인</a></p>'}`},
 enroll:{title:'점주 회원가입',action:'enroll',button:'가입하고 매장 찾기',
  sub:'먼저 본인 휴대폰을 인증해 주세요. 가입 후 기존 매장을 찾거나 새 매장을 등록할 수 있습니다.',
  fields:'<label>이름<input name="name" maxlength="25" autocomplete="name"></label>'+verify.replace('새 비밀번호','비밀번호')+agree,
  after:'<p class="foot">이미 가입하셨나요? <a href="#">로그인</a></p>'},
 join:{title:connecting?'신규 매장 직접 등록':'회원가입',action:connecting?'register':'join',button:connecting?'가입하고 매장 연결':'가입하기',
  sub:connecting?'휴대폰을 인증하면 새 매장이 계정에 연결됩니다. 기존 회원은 로그인 후 추가해 주세요.':'휴대폰을 인증하면 매장이 계정에 연결됩니다. 이미 가입한 번호면 새 매장이 추가되고, 비밀번호는 여기서 정한 것으로 바뀝니다.',
  fields:shopFields+shopDetails+verify.replace('새 비밀번호','비밀번호')+agree,
  after:social+'<p class="foot">이미 가입하셨나요? <a href="#">로그인</a></p>'},
 add:{title:'신규 매장 직접 등록',sub:'등록하면 지금 로그인한 계정에 새 매장이 연결됩니다. 지점이 여러 곳이면 지점명도 함께 입력해 주세요.',action:'add',button:'등록하고 매장 연결',
  fields:shopFields.replace(/<label>이름.*?<\/label>/,'')+shopDetails,after:'<p class="foot"><a href="#">내 매장 찾기로 돌아가기</a></p>'},
 link:{action:'link',
  get title(){return ['간편 가입','휴대폰 번호 확인',callerLogin?'회원 정보 입력':'점주 정보 입력'][step]},
  get button(){return ['동의하고 계속','확인하고 계속하기',callerLogin?'가입하고 고객 화면으로':'가입하고 매장 찾기'][step]},
  get sub(){return [callerLogin?'약관에 동의하고 휴대폰 번호를 확인하면 기존 콜하루 계정으로도 로그인할 수 있습니다.':`${esc(waiting.service)} 계정으로 처음 오셨습니다. 약관에 동의하면 가입을 시작합니다. 이미 콜하루 회원이면 다음 단계에서 휴대폰 번호만 확인하면 기존 매장과 연결됩니다.`,
   `휴대폰 번호를 한 번만 확인하면 다음부터는 ${esc(waiting.service)} 버튼만 눌러 로그인됩니다.`,
   callerLogin?'이름을 확인하고 고객 화면으로 돌아갑니다.':'이름을 확인하면 가입이 끝납니다. 다음 화면에서 기존 매장을 찾거나 직접 등록하세요.'][step]},
  get fields(){return steps()+[agree,hint+phoneField+code,`<div class="preview">휴대폰 번호 <b>${esc(kept.shown)}</b> 확인됨 · <a href="#link" id="again">번호 다시 확인</a></div><label>이름<input name="name" maxlength="25" autocomplete="name"></label>`][step]},
  after:'<p class="foot">다른 방법으로 로그인하시겠어요? <a href="#">로그인</a></p>'},
 find:{title:'비밀번호 찾기',sub:'가입한 휴대폰 번호를 확인하고 새 비밀번호를 정합니다.',action:'reset',button:'비밀번호 변경',fields:verify,after:back+(mock?'<p class="foot">비밀번호를 정한 적이 없으신가요? <a href="#first">처음 정하기</a></p>':'')},
 first:{title:'처음 들어오기',sub:'등록된 휴대폰 번호를 확인하고 사용할 비밀번호를 정합니다.',action:'first',button:'비밀번호 정하기',fields:verify,
  after:back+'<div class="preview">목업 체험 번호 · 010-0000-0001</div>'}
}
if(callerLogin){
 Object.assign(views[''],{title:'고객 로그인',sub:'로그인 후 콜하루에서 매장을 계속 둘러보세요.',
  after:'<nav class="links"><a href="#find">비밀번호 찾기</a><a href="#enroll">회원가입</a></nav>'})
 Object.assign(views.enroll,{title:'콜하루 회원가입',button:'가입하고 고객 화면으로',sub:'이름과 휴대폰 번호를 확인해 주세요.'})
}
async function post(body){
 const res=await fetch('/api/member',{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:JSON.stringify(body)})
 const data=await res.json()
 if(!res.ok)throw Error(data.detail||'요청을 처리하지 못했습니다.')
 return data
}
const digits=el=>el.value.replace(/\D/g,'')
function problem(f,only){
 const rules=[['name',el=>el.value.trim(),'이름을 입력해 주세요.'],['shop',el=>el.value.trim(),'매장명을 입력해 주세요.'],['sector',el=>el.value,'업종을 선택해 주세요.'],
  ['phone',el=>/^010\d{8}$/.test(digits(el)),'010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.'],
  ['code',el=>/^\d{6}$/.test(el.value),'인증번호 6자리를 입력해 주세요.'],
  ['password',el=>f.again?el.value.length>=8:el.value,f.again?'비밀번호는 8자 이상이어야 합니다.':'비밀번호를 입력해 주세요.'],
  ['again',el=>el.value===f.password.value,'비밀번호가 서로 다릅니다.'],
  ['business',el=>!el.value||validBusiness(digits(el)),'사업자번호 10자리를 다시 확인해 주세요.'],
  ['terms',el=>el.checked,'필수 약관에 동의해 주세요.'],['privacy',el=>el.checked,'필수 약관에 동의해 주세요.']]
 for(const [name,ok,message] of rules){
  if(!f[name]||only&&name!==only)continue
  if(!ok(f[name])){f[name].setAttribute('aria-invalid','true');f[name].focus();return message}
 }
}
// The login form always starts empty; earlier versions kept the last shop and number here.
try{localStorage.removeItem('haruLast')}catch{}
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`)
const account=()=>post({action:'shops'}).catch(()=>null)
const shopOf=state=>state.shops.find(s=>s.id===state.current)?.shop||''
let signed=null
// Opens the chosen shop; one number can own several.
function enterApp(){
 // Other open tabs of the app ask again who is signed in.
 try{localStorage.setItem('callharu-owner-change','1');localStorage.removeItem('callharu-owner-change')}catch{}
 let next=0
 try{next=Number(sessionStorage.getItem('callharu-next'));sessionStorage.removeItem('callharu-next')}catch{}
 location.href=Date.now()-next<1800000?new URL('/business?apply=1',document.querySelector('.brand').href).href:'/app'
}
async function open(id){
 await post({action:'switch',shop:signed.shops.find(s=>String(s.id)===id).id})
 enterApp()
}
function welcome(){
 document.title='로그인 | 콜하루'
 if(connecting&&signed.listing)return publishListing()
 if(signed.phone&&!mock){
  document.title='내 매장 찾기 | 콜하루'
  box.innerHTML=`<h1>내 매장 찾기</h1><p class="sub">기존 매장을 검색하고 등록된 대표번호로 인증하면 내 계정에 연결됩니다.</p>
   <div class="shopLookup">
    <label for="shopSearch">매장명 또는 주소</label>
    <div class="searchLine"><input id="shopSearch" type="search" maxlength="160" placeholder="예) 하루헤어, 강남구" autocomplete="off">
     <button id="searchDirectory" type="button">검색</button></div>
    <p id="directoryStatus" role="status"></p>
    <div id="places"></div>
    <p id="shopCount" role="status"></p>
    <div class="ways" id="shopResults"></div>
    <div class="error" role="alert"></div>
    <a class="primary" href="#add">신규 매장 직접 등록</a>
   </div><div class="ways"><button id="out" type="button">로그아웃</button></div>`
  const input=box.querySelector('#shopSearch'),results=box.querySelector('#shopResults')
  const normalize=s=>s.normalize('NFKC').replace(/\s+/g,'').toLowerCase()
  input.value=searchText
  function filter(){
   searchText=input.value
   const query=normalize(searchText)
   const matches=signed.shops.filter(s=>[s.shop,s.address||''].some(value=>normalize(value).includes(query)))
   box.querySelector('#shopCount').textContent=matches.length?'연결된 매장 '+matches.length+'곳':query&&signed.shops.length?'연결된 매장 중 검색 결과가 없습니다.':''
   results.innerHTML=matches.map(s=>`<button type="button" class="pickShop" data-id="${esc(s.id)}">
     <span><b>${esc(s.shop)}</b><small>${esc(s.sector)}${s.address?' · '+esc(s.address):''}</small></span>
     <strong>${s.id===signed.current?'현재 매장':'열기'} ›</strong></button>`).join('')
  }
  input.oninput=filter
  directory(input,box.querySelector('#places'),box.querySelector('#searchDirectory'),box.querySelector('#directoryStatus'))
  filter()
 }else{
 const many=signed.shops.length>1
 box.innerHTML=`<h1>${many?'매장 선택':esc(shopOf(signed))}</h1><p class="sub">${many?'어느 매장으로 들어갈까요?':'이미 로그인되어 있습니다.'}</p>
 <div class="ways">${many?signed.shops.map(s=>`<button type="button" class="go pickShop" data-id="${esc(s.id)}"><b>${esc(s.shop)}</b><span>${esc(s.sector)}</span></button>`).join(''):'<a class="go" href="/app">우리 가게로 가기</a>'}
 <a href="#join">다른 매장 추가하기</a><button type="button" id="out">로그아웃</button></div><div class="error" role="alert"></div>`
 }
 box.onclick=e=>{
  const b=e.target.closest('.pickShop')
  if(b)open(b.dataset.id).catch(x=>{box.querySelector('.error').textContent=x.message})
 }
 box.querySelector('#out').onclick=async e=>{
  e.target.disabled=true
  const res=await fetch('/api/logout',{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:'{}'}).catch(()=>null)
  if(res?.ok){signed=null;searchText='';draw()}
  else{e.target.disabled=false;box.querySelector('.error').textContent='로그아웃하지 못했습니다. 다시 시도해 주세요.'}
 }
}
// With a key for Kakao, Naver or Google the number and password are not asked: the button signs in, and signs up
// whoever is new. Someone signed in still reaches the join form, which adds a shop to their number.
function start(name){
 const lookup=connecting||returnToLookup
 document.title=lookup?'내 매장 찾기 | 콜하루':'로그인 | 콜하루'
 box.innerHTML=`<h1>${lookup?'내 매장 찾기':'로그인 · 회원가입'}</h1><p class="sub">${lookup?'로그인 후 매장명이나 주소로 검색하고 대표번호를 인증해 주세요. 처음이시면 가입부터 시작합니다.':offered.map(k=>services[k]).join(', ')+' 계정으로 바로 시작하세요. 처음이시면 가입으로 이어집니다.'}</p>
 <div class="social only">${offered.map(k=>`<a class="${k}" href="/api/social/${k}/start">${services[k]}로 시작하기</a>`).join('')}</div>
 <div class="error" role="alert">${name==='social-fail'||name==='social'?'간편 로그인을 완료하지 못했습니다. 다시 시도해 주세요.':''}</div>
 <section class="new"><h2>먼저 살펴보고 싶으신가요?</h2><p>가입하지 않고 예시 매장으로 기능을 확인할 수 있습니다.</p>
 <div class="ways"><button type="button" id="trial">가입 없이 둘러보기</button></div></section><p class="foot">아이디로 가입하셨나요? <a href="/app?id">아이디로 로그인</a></p>`
 const trial=box.querySelector('#trial'),error=box.querySelector('.error')
 if(callerLogin){
  document.title='고객 로그인 | 콜하루'
  box.querySelector('h1').textContent='고객 로그인'
  box.querySelector('.sub').textContent='로그인 후 고객 화면으로 돌아갑니다. 처음이시면 가입부터 시작합니다.'
  box.querySelector('.new').remove()
  box.querySelector('.foot').remove()
 }
 box.querySelectorAll('.social a').forEach(a=>a.onclick=()=>{
  try{if(callerLogin)sessionStorage.setItem('callharu-caller-login',Date.now());else sessionStorage.removeItem('callharu-caller-login')}catch{}
  try{if(lookup)sessionStorage.setItem('callharu-lookup',Date.now());else sessionStorage.removeItem('callharu-lookup')}catch{}
 })
 trial.onclick=async()=>{
  trial.disabled=true
  try{await post({action:'trial'});enterApp()}
  catch(x){error.textContent=x.message;trial.disabled=false}
 }
}
function draw(){
 const name=location.hash.slice(1),member=signed?.phone
 // With a key the number is never typed to join: a member adds a shop, anyone else starts by the button.
 const route=name==='join'&&!mock&&!connecting?'enroll':name
 const asked=(route==='first'&&!mock||route==='enroll'&&mock)?views['']:views[route]||views['']
 if(asked===views.enroll&&member)return welcome()
 if(asked===views.enroll&&offered.length)return start(name)
 let view=asked
 if(asked===views.join||asked===views.add){
  if(member&&!mock)view=views.add
  else if(offered.length||asked===views.add)view=views['']
 }
 const home=view===views['']
 if(home&&signed&&asked===view)return welcome()
 if(offered.length&&(home||view===views.find))return start(name)
 if(view!==views.link){step=0;kept={}}
 else if(!waiting){
  // Asked once: without a sign-in under way there is nothing to tie, and the login form says so.
  post({action:'social'}).then(x=>{waiting=x;draw()},()=>{location.hash='social-fail'})
  return
 }
 document.title=view.title+' | 콜하루'
 const find=connecting&&home
 box.innerHTML=`<h1>${find?'내 매장 찾기':view.title}</h1><p class="sub">${find?'로그인 후 매장명이나 주소로 검색하고 대표번호를 인증해 주세요.':view.sub}</p>
 <form novalidate>${view.fields}<div class="error" role="alert"></div>
 <button type="submit" class="primary">${view.button}</button></form>${find?'<nav class="links"><a href="#find">비밀번호 찾기</a><a href="/app?id">아이디 로그인</a></nav><section class="new"><h2>처음이신가요?</h2><div class="ways"><a class="go" href="#enroll">가입하고 기존 매장 찾기</a><a href="#join">신규 매장 직접 등록</a></div></section>':view.after}`
 const form=box.querySelector('form'),f=form.elements,error=form.querySelector('.error'),button=form.querySelector('[type=submit]'),send=box.querySelector('#send')
 if(view===views.add)f.shop.value=searchText.trim().slice(0,50)
 // Back from Kakao, Naver or Google without a session: refused there, timed out, or cookies are off.
 if(name==='social-fail'||name==='social')error.textContent='간편 로그인을 완료하지 못했습니다. 다시 시도해 주세요.'
 form.oninput=e=>{
  const el=e.target
  if(el.name==='phone')el.value=digits(el).slice(0,11).replace(/^(\d{3})(\d{1,4})(\d{1,4})?$/,(_,a,b,c)=>[a,b,c].filter(Boolean).join('-'))
  if(el.name==='code')el.value=digits(el)
  if(el.name==='business')el.value=digits(el).slice(0,10).replace(/^(\d{3})(\d{1,2})(\d{1,5})?$/,(_,a,b,c)=>[a,b,c].filter(Boolean).join('-'))
  el.removeAttribute('aria-invalid');error.textContent=''
 }
 const again=box.querySelector('#again')
 if(again)again.onclick=e=>{e.preventDefault();step=1;draw()}
 const trial=box.querySelector('#trial')
 if(trial)trial.onclick=async()=>{
  trial.disabled=true
  try{await post(mock?{action:'login',phone:'01000000000',password:'haru1234'}:{action:'trial'});enterApp()}
  catch(x){error.textContent=x.message;trial.disabled=false}
 }
 const cool=left=>{
  send.disabled=left>0
  send.textContent=left>0?left+'초 뒤 다시':'다시 받기'
  if(left>0)setTimeout(()=>cool(left-1),1000)
 }
 if(send)send.onclick=async()=>{
  error.textContent=problem(f,'phone')||''
  if(error.textContent)return
  send.disabled=true
  try{
   const {code,wait}=await post({action:'code',phone:digits(f.phone)})
   box.querySelector('#note').hidden=false
   box.querySelector('#note').innerHTML=code?`${hint?'테스트 번호라':'체험 화면이라'} 문자는 가지 않습니다.<br>인증번호 <b>${code}</b> 을 입력하세요.`:'문자로 인증번호를 보냈습니다. 3분 안에 입력해 주세요.'
   f.code.focus();cool(wait||0)
  }catch(x){
   box.querySelector('#note').hidden=false
   box.querySelector('#note').textContent=x.message
   send.disabled=false
  }
 }
 form.onsubmit=async e=>{
  e.preventDefault()
  error.textContent=problem(f)||''
  if(error.textContent||button.disabled)return
  button.disabled=true
  try{
   const linking=view===views.link
   if(linking&&step===0){step=1;draw();box.querySelector('input').focus();return}
   const state=await post({action:view.action,enroll:linking&&step===2,phone:f.phone?digits(f.phone):kept.phone,password:f.password?.value,code:f.code?f.code.value:kept.code,name:f.name?.value?.trim(),shop:f.shop?.value.trim(),sector:f.sector?.value,address:f.address?.value.trim(),business:f.business?digits(f.business):undefined,terms:linking||f.terms?.checked,privacy:linking||f.privacy?.checked})
   if(state.need==='join'){
    // A number nobody joined with: the shop is asked next. The code is still good.
    kept={phone:digits(f.phone),code:f.code.value,shown:f.phone.value}
    step=2;draw()
    const g=box.querySelector('form').elements
    g.name.value=waiting.name||'';g.name.focus()
    return
   }
   if(callerLogin)return location.replace('/')
   if(!['join','register','add'].includes(view.action)&&(state.shops.length!==1||connecting&&view.action==='login'||returnToLookup&&linking)){
    signed=state
    if(location.hash)location.hash='';else draw()
    return
   }
   enterApp()
  }catch(x){error.textContent=x.message;button.disabled=false}
 }
}
addEventListener('hashchange',()=>{draw();scrollTo(0,0);box.querySelector('input')?.focus()})
account().then(state=>{
 signed=state
 if(callerLogin&&signed&&location.hash!=='#link')return location.replace('/')
 // Back from Kakao, Naver or Google and signed in: one shop opens at once, several are chosen from.
 if(location.hash==='#social'&&signed?.shops.length===1&&!returnToLookup)return enterApp()
 draw()
})
