'use strict'
const $=id=>document.getElementById(id),root=$('root'),modal=$('modal')
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const opts=(list,value)=>list.map(s=>'<option '+(value===s?'selected':'')+'>'+esc(s)+'</option>').join('')
const icons={
 phone:'M6 3H3v3c0 8 7 15 15 15h3v-5l-5-2-2 2a16 16 0 0 1-6-6l2-2-2-5Z',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3',
 speaker:'M4 9v6h4l5 4V5L8 9ZM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11',
 send:'m4 12 8-8 8 8M12 4v16',play:'M6 4v16l13-8Z',arrow:'M4 12h16m-7-7 7 7-7 7',
 미용실:'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 8l13 12M8 16 21 4',
 병원:'M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z',
 여행사:'M2 14 11 10V5a2 2 0 0 1 4 0v5l7 4v2l-7-2-1 5 3 2H8l3-2v-5l-9 2Z',
 주차장:'M3 3H21V21H3ZM9 17V7h4a3 3 0 0 1 0 6H9',
 숙박업:'M3 20V5m0 10h18v5M3 12h7V8H3m7 7V9h8a3 3 0 0 1 3 3v3',
 학원:'m2 9 10-5 10 5-10 5ZM6 11v6q6 5 12 0v-6M22 9v7',
 음식점:'M4 3v6q3 4 6 0V3M7 3v18M19 3v18M19 3q-6 4-5 11h5',
 'CS 콜센터':'M3 14v-3a9 9 0 0 1 18 0v5q0 5-9 5M3 11h4v6H3ZM21 11h-4v6h4Z',
 shield:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6ZM8 12l3 3 5-6',note:'M5 3h14v18H5ZM9 8h6m-6 4h6m-6 4h3'
}
const svg=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg>'
// Haru's picture stays as drawn. A small overlay covers an eye or the mouth only while it moves.
const calm=matchMedia('(prefers-reduced-motion:reduce)')
let faces=0
const haru=(alt='')=>{
 const id='haru'+ ++faces
 const eye=(x,y,rx,ry,tilt,skin,[hx,hy],[sx,sy])=>`<g class="eye" visibility="hidden"><ellipse cx="${x}" cy="${y}" rx="${rx+7}" ry="${ry+8}" transform="rotate(${tilt} ${x} ${y})" fill="${skin}" filter="url(#${id}s)"/>
  <g class="open" data-at="${x} ${y}"><ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" transform="rotate(${tilt} ${x} ${y})" fill="#143168"/><ellipse cx="${hx}" cy="${hy}" rx="9" ry="13.5" transform="rotate(25 ${hx} ${hy})" fill="#fff"/><circle cx="${sx}" cy="${sy}" r="5.4" fill="#fff"/></g>
  <path class="shut" d="M${x-32} ${y+4}q32 24 64 0" transform="rotate(9 ${x} ${y})" fill="none" stroke="#143168" stroke-width="9" stroke-linecap="round"/></g>`
 return `<span class="haru"><img src="/haru.png" alt="${esc(alt)}"><svg viewBox="0 0 1254 1254" aria-hidden="true"><defs><filter id="${id}s" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3"/></filter>
  <linearGradient id="${id}g"><stop stop-color="#f7f8fd"/><stop offset="1" stop-color="#eff4fc"/></linearGradient><clipPath id="${id}c"><path class="lips"/></clipPath></defs>
  ${eye(434,556.5,30,57,16,'#f9f9fc',[431,525],[446.3,566.6])}${eye(666.5,596.5,34,59,16,`url(#${id}g)`,[663,563],[680.8,606.6])}
  <g class="mouth" visibility="hidden"><ellipse cx="534" cy="661" rx="86" ry="58" transform="rotate(8 534 661)" fill="#f8f9fc" filter="url(#${id}s)"/>
  <g transform="translate(535 642) rotate(8)"><path class="lips" fill="#17397a" stroke="#143168" stroke-width="13" stroke-linejoin="round"/><g clip-path="url(#${id}c)"><ellipse class="tongue" cx="0" fill="#ff8f8a"/></g></g></g></svg></span>`
}
// Half width, upper lip and lower lip of each mouth shape. The first one is the smile in the picture.
const lips=[[57,42,73],[38,4,88],[46,24,64],[23,-8,72],[42,25,48],[33,10,70]]
function wake(node){
 if(calm.matches)return {talk(){}}
 const eyes=[...node.querySelectorAll('.eye')],mouth=node.querySelector('.mouth'),shapes=node.querySelectorAll('.lips'),tongue=node.querySelector('.tongue')
 let blink=performance.now()+1200,again=false,until=0,from=lips[0],to=lips[0],start=0,length=1,rest=true,seen=true
 new IntersectionObserver(list=>{seen=list.at(-1).isIntersecting}).observe(node)
 function eyelids(now){
  const t=now-blink
  // Closing is quicker than opening.
  const open=t<0?1:t<80?1-t/80:t<125?0:t<270?(t-125)/145:1
  for(const e of eyes){
   const [x,y]=e.querySelector('.open').dataset.at.split(' ').map(Number),squash=Math.max(open,.05)
   e.setAttribute('visibility',open<1?'visible':'hidden')
   e.querySelector('.open').setAttribute('transform',`translate(${x} ${y+8*(1-open)}) rotate(9) scale(1 ${squash}) rotate(-9) translate(${-x} ${-y})`)
   e.querySelector('.open').style.opacity=open>.14?1:0
   e.querySelector('.shut').style.opacity=open>.14?0:1
  }
  if(t>=270){again=!again&&Math.random()<.18;blink=now+(again?130:2300+Math.random()*3200)}
 }
 function speak(now){
  const talking=now<until
  if(now>=start+length){
   if(!talking&&to===lips[0]){if(!rest){rest=true;mouth.setAttribute('visibility','hidden')}return}
   from=to;start=now
   // Syllables alternate between open and nearly closed shapes, with a short breath now and then.
   to=!talking?lips[0]:from===lips[4]||from===lips[0]?lips[[1,2,3,5][Math.random()*4|0]]:Math.random()<.55?lips[4]:lips[[2,5][Math.random()*2|0]]
   length=talking?(Math.random()<.1?210:85+Math.random()*65):150
  }
  rest=false;mouth.setAttribute('visibility','visible')
  const k=Math.min(1,(now-start)/length),s=k*k*(3-2*k),[w,top,low]=from.map((v,i)=>v+(to[i]-v)*s)
  shapes.forEach(p=>p.setAttribute('d',`M${-w} 0Q0 ${top} ${w} 0C${w} ${low} ${-w} ${low} ${-w} 0Z`))
  const gap=.75*low-top/2
  tongue.setAttribute('cy',.75*low+3);tongue.setAttribute('rx',w*.56);tongue.setAttribute('ry',Math.max(0,(gap-32)*.42))
 }
 requestAnimationFrame(function frame(now){
  if(!node.isConnected)return
  if(seen){eyelids(now);speak(now)}
  requestAnimationFrame(frame)
 })
 return {talk(ms){until=ms?performance.now()+ms:0}}
}
let config,sectors,selected='미용실',timer
// Ends the call that is playing, if any. The dialog's close event can come late, so closing calls it directly too.
let hush=()=>{}
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 const data=await res.json()
 if(!res.ok)throw Object.assign(new Error(data.detail||'요청을 처리하지 못했습니다.'),{status:res.status})
 return data
}
function toast(msg){
 $('toast').textContent=msg;$('toast').hidden=false;clearTimeout(timer)
 timer=setTimeout(()=>$('toast').hidden=true,4000)
}
function show(title,html){
 hush()
 $('mt').textContent=title;$('content').innerHTML=html
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
$('close').onclick=()=>{hush();modal.close()}
modal.addEventListener('cancel',()=>hush())
modal.addEventListener('close',()=>{if(!modal.open)hush()})
function form(id,fn){
 const el=$(id)
 el.onsubmit=async e=>{
  e.preventDefault()
  const b=el.querySelector('[type=submit]'),err=[...el.querySelectorAll('.error')].at(-1)
  if(b.disabled)return
  b.disabled=true;err.textContent=''
  const d=new FormData(el)
  try{await fn(Object.fromEntries(d),d)}
  catch(error){err.textContent=error.message}
  finally{b.disabled=false}
 }
}
const submit=t=>'<div class="error" role="alert"></div><button class="primary" type=submit>'+t+'</button>'
const loginPage=document.documentElement.dataset.login
// Kakao, Naver or Google sign-in is on: joining is by their button on the login page, not by the form here.
const social=document.documentElement.dataset.social
let signed=false
// Settled once it is known whether somebody is signed in.
let asked=Promise.resolve()
// What the visitor typed, shared by the reservation and the sign-up in the same window.
const draft={}
const shared={shop:'shop',sector:'sector',phone:'phone',contact:'contact',name:'contact',business:'business'}
function keep(el){for(const f of el.elements)if(shared[f.name])draft[shared[f.name]]=f.value}
// What a signed-in member gave at sign-up. It fills whatever the visitor has not typed.
const own={}
let known=Promise.resolve()
function fill(el){for(const f of el.elements){const k=shared[f.name],v=k&&(draft[k]||own[k]);if(v)f.value=v}}
async function learn(){
 const r=await fetch('/api/member',{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:'{"action":"shops"}'})
 if(!r.ok)return
 const {current,shops,phone,name,business}=await r.json(),shop=shops.find(s=>s.id===current)
 if(!phone||!shop)return
 const number={value:phone};dashPhone(number)
 Object.assign(own,{shop:shop.shop,sector:shop.sector,contact:name,phone:number.value,business:(business||'').replace(/^(\d{3})(\d{2})(\d{5})$/,'$1-$2-$3')})
}
const digits=el=>el.value.replace(/[^0-9]/g,'')
function dashPhone(el){
 const n=el.value.replace(/^\+82[ -]?0?/,'0').replace(/[^0-9]/g,'').slice(0,11)
 el.value=n.replace(/^(\d{3})(\d{1,4})(\d{1,4})?$/,(_,a,b,c)=>[a,b,c].filter(Boolean).join('-'))
}
function validBusiness(n){
 if(!/^\d{10}$/.test(n))return false
 const d=[...n].map(Number),sum=[1,3,7,1,3,7,1,3,5].reduce((t,w,i)=>t+w*d[i],0)+Math.floor(d[8]*5/10)
 return (10-sum%10)%10===d[9]
}
function tabs(now){
 return loginPage&&!social?`<div class="tabs">${[['join','회원가입'],['apply','사전예약']].map(([k,t])=>`<button type="button" data-tab="${k}" aria-pressed="${k===now}">${t}</button>`).join('')}</div>`:''
}
function wireTabs(el){
 for(const b of $('content').querySelectorAll('[data-tab]'))b.onclick=()=>{
  if(b.getAttribute('aria-pressed')==='true')return
  if(el)keep(el)
  b.dataset.tab==='join'?joinForm():applyForm()
 }
}
function joinForm(){
 if(signed&&!document.documentElement.dataset.mock){location.href='/connect';return}
 // On a server that keeps the shop's pages on their own address, joining happens there.
 if(document.documentElement.dataset.join){location.href=document.documentElement.dataset.join;return}
 if(social){location.href=loginPage+'#join';return}
 const test=document.documentElement.dataset.test
 show('회원가입',`${tabs('join')}<p class="sub">이미 가입한 번호면 새 매장이 추가되고, 비밀번호는 여기서 정한 것으로 바뀝니다.${signed?' 가입하면 지금 매장 대신 새 매장으로 로그인됩니다.':''}</p>
 <form id="signup" class="stack tight" novalidate>
 <div class="grid2 tight"><label>이름<input name="name" maxlength="25" autocomplete="name"></label><label>매장명<input name="shop" maxlength="50" autocomplete="organization" placeholder="예) 오후헤어"></label></div>
 <div class="grid2 tight"><label>업종<select name="sector">${opts(sectors,selected)}</select></label><label>휴대폰 번호<input name="phone" type="tel" inputmode="numeric" maxlength="13" placeholder="010-0000-0000" autocomplete="username"></label></div>
 <div class="withButton"><label>인증번호<input name="code" inputmode="numeric" maxlength="6" placeholder="6자리 숫자" autocomplete="one-time-code"></label><button type="button" id="sendCode">인증번호 받기</button></div>
 <div class="preview" id="codeNote" role="status" ${test?'':'hidden'}>테스트 중에는 <b>010-0000-0001</b>처럼 010-0000으로 시작하는 번호를 쓰세요. 인증번호가 여기에 나옵니다.</div>
 <div class="grid2 tight"><label>비밀번호<input name="password" type="password" maxlength="128" placeholder="8자 이상" autocomplete="new-password"></label><label>비밀번호 확인<input name="again" type="password" maxlength="128" autocomplete="new-password"></label></div>
 <label class="check"><input type="checkbox" name="terms">[필수] 서비스 이용약관에 동의합니다.</label>
 <label class="check"><input type="checkbox" name="privacy">[필수] 개인정보 수집·이용에 동의합니다.</label>
 ${submit('가입하기')}</form><p class="sub swap">이미 가입하셨나요? <a href="${esc(loginPage)}">로그인</a></p>`)
 const el=$('signup'),f=el.elements,error=el.querySelector('.error'),send=$('sendCode'),note=$('codeNote')
 fill(el);wireTabs(el)
 if(f.shop.value===own.shop)f.shop.value=''   // signing up again is for another shop
 el.oninput=e=>{
  if(e.target.name==='phone')dashPhone(e.target)
  if(e.target.name==='code')e.target.value=digits(e.target)
  error.textContent=''
 }
 const mobile=()=>{if(!/^010\d{8}$/.test(digits(f.phone))){f.phone.focus();throw Error('010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')}}
 function cool(left){
  if(!send.isConnected)return
  send.disabled=left>0;send.textContent=left>0?left+'초 뒤 다시':'다시 받기'
  if(left>0)setTimeout(()=>cool(left-1),1000)
 }
 send.onclick=async()=>{
  error.textContent=''
  try{mobile()}catch(x){error.textContent=x.message;return}
  send.disabled=true
  try{
   const {code,wait}=await api('member',{action:'code',phone:digits(f.phone)})
   note.innerHTML=code?`문자는 가지 않는 체험 번호입니다. 인증번호 <b>${esc(code)}</b> 을 입력하세요.`:'문자로 인증번호를 보냈습니다. 3분 안에 입력해 주세요.'
   f.code.focus();cool(wait||0)
  }catch(x){note.textContent=x.message;send.disabled=false}
  note.hidden=false
 }
 form('signup',async()=>{
  const need=(name,ok,message)=>{if(!ok){f[name].focus();throw Error(message)}}
  need('name',f.name.value.trim(),'이름을 입력해 주세요.')
  need('shop',f.shop.value.trim(),'매장명을 입력해 주세요.')
  mobile()
  need('code',/^\d{6}$/.test(f.code.value),'인증번호 6자리를 입력해 주세요.')
  need('password',f.password.value.length>=8,'비밀번호는 8자 이상이어야 합니다.')
  need('again',f.again.value===f.password.value,'비밀번호가 서로 다릅니다.')
  need('terms',f.terms.checked,'필수 약관에 동의해 주세요.');need('privacy',f.privacy.checked,'필수 약관에 동의해 주세요.')
  await api('member',{action:'join',phone:digits(f.phone),password:f.password.value,code:f.code.value,name:f.name.value.trim(),shop:f.shop.value.trim(),sector:f.sector.value,terms:true,privacy:true})
  keep(el);signed=true
  // Other open tabs of the app ask again who is signed in.
  try{localStorage.setItem('callharu-owner-change','1');localStorage.removeItem('callharu-owner-change')}catch{}
  account()
  show('회원가입이 끝났습니다.',`<div class="result"><p><b>${esc(draft.shop)}</b>의 AI 상담사를 바로 만들 수 있어요.</p><a class="primary goShop" href="/app">우리 가게로 가기</a><button id="toApply">사전예약도 신청하기</button></div>`)
  $('toApply').onclick=applyForm
 })
}
// The reservation is for someone signed in: anyone else signs in (or joins) first and comes back to it.
async function reserve(){
 await asked
 if(loginPage&&!signed){location.href=loginPage+'?next=apply';return}
 applyForm()
}
function applyForm(){
 const live=config.site.live
 show('무료 사전예약',`${tabs('apply')}${live?'':'<div class="preview">사전예약 준비 중 · 입력 화면 미리보기입니다. 정보는 저장되거나 전송되지 않습니다.</div>'}<p class="sub">베타 도입 상담을 신청하세요. 실제 전화 회선 연결은 별도 협의합니다.<span id="filled" hidden><br>가입하신 정보를 채워 두었습니다. 다르면 고쳐 주세요.</span></p>
 <form id="apply" class="stack tight">
 <div class="grid2 tight"><label>업종<select name="sector">${opts(sectors,selected)}</select></label><label>하루 전화량<select name="volume">${opts(config.volumes)}</select></label></div>
 <div class="grid2 tight"><label>회사·매장명<input name="shop" required maxlength="50" autocomplete="organization" placeholder="예) 오후헤어"></label><label>사업자번호 <small>(선택)</small><input name="business" inputmode="numeric" maxlength="12" placeholder="000-00-00000" autocomplete="off"></label></div>
 <div class="error" id="businessError" role="alert"></div>
 <div class="grid2 tight"><label>담당자 이름<input name="contact" required maxlength="25" autocomplete="name"></label><label>연락처<input name="phone" type="tel" maxlength="18" placeholder="010-0000-0000" required autocomplete="tel"></label></div>
 ${config.receipts?.length?`<div class="grid2 tight"><label>접수 안내 (선택)<select name="receipt"><option value="">받지 않음</option>${config.receipts.map(c=>'<option value="'+c+'">'+(c==='email'?'이메일':'카카오 알림톡 · 위 연락처')+'</option>').join('')}</select></label><label id="receiptAddr" hidden>수신 이메일<input name="receiptEmail" type="email" disabled maxlength="254" autocomplete="email"></label></div><label class="check" id="followConsent" hidden><input type="checkbox" name="updates" disabled>상담 일정·리마인드 및 도입 진행 안내 받기 (선택)</label><label class="check" hidden id="bothSchedule"><input type="checkbox" name="both" disabled>상담 일정과 리마인드를 카카오톡으로도 받기</label><small>선택한 채널로 접수 안내를 1회 보냅니다. 진행 안내에 동의하면 상태 변경 시 같은 채널로 안내합니다. 수신처와 발송 이력은 신청일부터 90일 보관합니다.</small>`:''}
 <fieldset class="needs"><legend>필요한 기능 · 1개 이상 선택</legend><div class="grid2 tight">${config.needs.map(n=>'<label class="check"><input type="checkbox" name="needs" value="'+esc(n)+'">'+esc(n)+'</label>').join('')}</div></fieldset>
 <input name="website" hidden tabindex="-1" autocomplete="off"><small>${esc(config.site.company)} · 개인정보 문의 및 신청 철회 ${esc(config.site.contact)}<br>도입 상담을 위해 위 항목과 유입 경로를 수집하고 신청일로부터 90일 보관합니다. 동의를 거부하면 신청이 제한됩니다. 동일 상호와 번호는 한 번만 접수합니다.</small>
 <label class="check"><input required type="checkbox" name="consent">개인정보 수집·이용에 동의합니다 (필수)</label>${live?submit('사전예약 신청하기'):'<button type=button class=primary id=previewClose>미리보기 닫기</button>'}</form>${loginPage&&!social?'<p class="sub swap">회원가입이 필요하신가요? <button type="button" data-tab="join">회원가입</button></p>':''}`)
 const el=$('apply'),business=el.elements.business
 const prefill=()=>{fill(el);$('filled').hidden=!own.phone}
 prefill();wireTabs(el)
 // Opened before the member's details arrived: fill in then, unless typing has begun.
 if(!own.phone)known.then(()=>{if(el.isConnected&&own.phone&&!['shop','contact','phone'].some(k=>el.elements[k].value))prefill()})
 el.elements.phone.oninput=e=>{if(/^(01|\+82)/.test(e.target.value))dashPhone(e.target)}
 business.oninput=()=>{
  business.value=digits(business).slice(0,10).replace(/^(\d{3})(\d{1,2})(\d{1,5})?$/,(_,a,b,c)=>[a,b,c].filter(Boolean).join('-'))
  $('businessError').textContent=''
 }
 const checkBusiness=()=>!business.value||validBusiness(digits(business))
 business.onchange=()=>{$('businessError').textContent=checkBusiness()?'':'사업자번호 10자리를 다시 확인해 주세요.'}
 if(!live){
  $('apply').onsubmit=e=>e.preventDefault()
  $('previewClose').onclick=()=>modal.close()
  return
 }
 if($('receiptAddr'))$('apply').elements.receipt.onchange=e=>{
  const updates=$('apply').elements.updates
  $('followConsent').hidden=updates.disabled=!e.target.value
  updates.checked=false
  const both=$('apply').elements.both
  updates.onchange=()=>{
   $('bothSchedule').hidden=both.disabled=!(updates.checked&&e.target.value==='email'&&config.receipts.includes('kakao'))
   if(both.disabled)both.checked=false
  }
  updates.onchange()
  const email=e.target.value==='email',input=$('apply').elements.receiptEmail
  $('receiptAddr').hidden=input.disabled=!email;input.required=email
 }
 form('apply',async (data,fd)=>{
  if(!checkBusiness()){business.focus();throw new Error('사업자번호 10자리를 다시 확인해 주세요.')}
  keep(el)
  data.updates=fd.has('updates');data.both=fd.has('both')
  data.needs=fd.getAll('needs');data.consent=fd.has('consent')
  if(!data.needs.length)throw new Error('필요한 기능을 하나 이상 선택해 주세요.')
  data.channel=(new URLSearchParams(location.search).get('utm_source')||'직접 방문').slice(0,50)
  const result=await api('apply',data)
  show('사전예약이 접수됐습니다.','도입 상담은 입력하신 연락처로 진행합니다. 중복 신청은 한 번만 접수됩니다.')
  offerAppointment(result.appointment)
  if(loginPage&&!signed){
   const more=document.createElement('button')
   more.type='button';more.className='joinNext';more.textContent='이 정보로 회원가입하기';more.onclick=joinForm
   $('content').append(more)
  }
 })
}

function callCard(){
 return `<form id="callback" class="callcard" autocomplete="off">
 <strong class="callTitle">우리 업종 상담을 직접 들어보기</strong>
 <div class="ways"><select id="callWay" aria-label="대화 방법: 전화 받기 또는 스피커와 마이크"><option value="phone" title="전화 받기">📞</option><option value="mic" title="스피커와 마이크 사용">🎤🔊</option></select>
  <select id="callModel" aria-label="답변 모델"><option value="sllm">모델: sLLM</option><option value="llm">모델: LLM</option></select>
  <select id="callEngine" aria-label="음성 인식과 음성 변환"><option value="api">음성: API</option><option value="own">음성: 자체 엔진</option><option value="llm">음성: LLM</option></select></div>
 <div class="dial"><select id="callKind" required aria-label="업종"><option value="">업종 선택</option>${opts(sectors)}</select><div class="mobile"><span>+82</span><input id="mobile" type="tel" inputmode="tel" autocomplete="tel-national" maxlength="18" required aria-label="휴대폰 번호" placeholder="010-1234-5678"></div>
 <button type="submit" class="primary" id="callGo">${svg('phone')}전화 받기</button></div>
 <div class="verify" id="callVerify" hidden><input id="callCode" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="문자로 받은 인증번호 6자리" aria-label="인증번호"><button type="button" id="callAgain">다시 받기</button></div>
 <input name="website" hidden tabindex="-1" autocomplete="off">
 <label class="check"><input type="checkbox" required name="consent"><span id="callAgree"></span></label>
 <details><summary>개인정보 수집·이용 안내</summary><p>입력한 번호는 인증번호 문자를 보내고 체험 전화를 거는 데 씁니다. 대화는 녹음되고, 하신 말은 글자로 바꾸고 답변을 만들기 위해 외부 AI 서비스(네이버 클라우드, SiliconFlow, OpenAI)로 전달될 수 있습니다. 주민등록번호, 카드번호 같은 정보는 말하지 마세요.</p></details>
 <small id="callHint"></small>
 <div class="error" role="alert"></div></form>`
}
function wireCall(choose){
 const phone=$('mobile'),kind=$('callKind'),engine=$('callEngine'),model=$('callModel'),ways=$('callWay')
 const go=$('callGo'),code=$('callCode'),consent=$('callback').elements.consent
 // asked: the number a code was texted to. proof: a number already proved, and its pass (core/calls/callback.py).
 let way='phone',asked='',proof=null
 try{proof=JSON.parse(sessionStorage.getItem('callProof'))}catch{}
 const number=()=>phone.value.replaceAll('-','')
 const known=n=>proof&&proof.n===n
 function label(){
  const mic=way==='mic'
  go.innerHTML=svg(mic?'mic':'phone')+(mic?'대화 시작':asked?'확인하고 전화 받기':known(number())?'전화 받기':'인증번호 받기')
 }
 // The button works only once what it needs is there.
 function able(){
  const n=number()
  if(asked&&asked!==n){asked='';$('callVerify').hidden=true;code.value=''}
  go.disabled=!kind.value||!consent.checked||way!=='mic'&&(!/^010[0-9]{8}$/.test(n)||!!asked&&!/^[0-9]{6}$/.test(code.value))
  label()
 }
 async function text(n){
  await api('callback/code',{phone:n,consent:true})
  asked=n;code.value='';$('callVerify').hidden=false
  $('callHint').textContent='문자로 보낸 인증번호를 넣어 주세요. 3분 안에 넣어야 합니다.'
  code.focus()
 }
 // Two choices, four cases: the phone or this device's microphone, Naver's API or the server's own speech.
 function pick(next){
  way=ways.value=next
  const mic=way==='mic'
  phone.closest('.mobile').hidden=mic;phone.required=!mic
  if(mic){asked='';$('callVerify').hidden=true}
  $('callAgree').textContent=mic?'[필수] 이 기기의 마이크로 체험 대화를 하고, 대화가 녹음되는 것에 동의합니다.':'[필수] 내 번호로 체험 전화를 받고, 통화가 녹음되는 것에 동의합니다.'
  $('callHint').textContent=mic?'이 기기의 마이크와 스피커로 바로 대화합니다. 최대 3분.':'문자로 본인 번호를 확인한 뒤 실제 전화가 걸려 옵니다. 최대 3분.'
  able()
 }
 ways.onchange=()=>pick(ways.value)
 pick(way)
 // What this server can do (core/calls/callback.py): a way or a speech it lacks is shown but cannot be picked.
 fetch('/api/callback').then(r=>r.ok?r.json():null).then(can=>{
  if(!can)return
  for(const [box,have] of [[engine,can.engines],[model,can.models]]){
   for(const o of box.options){o.disabled=!have[o.value];if(o.disabled)o.textContent+=' (준비 중)'}
   if(box.selectedOptions[0].disabled)box.value=([...box.options].find(o=>!o.disabled)||box.options[0]).value
  }
  for(const o of ways.options)o.disabled=!can[o.value]
  if(!can.phone&&can.mic)pick('mic')
 }).catch(()=>{})
 // The examples further down follow the industry picked here.
 kind.onchange=()=>{if(kind.value)choose(kind.value);able()}
 phone.oninput=()=>{dashPhone(phone);able()}
 code.oninput=()=>{code.value=code.value.replace(/[^0-9]/g,'');able()}
 consent.onchange=able
 $('callAgain').onclick=async()=>{
  const err=$('callback').querySelector('.error')
  err.textContent=''
  try{await text(number())}catch(e){err.textContent=e.message}
  able()
 }
 // form() frees the button when the request is over: put it back to what the fields allow.
 form('callback',()=>run().finally(()=>setTimeout(able)))
 async function run(){
  if(way==='mic'){
   if(!navigator.mediaDevices||!window.WebSocket)throw Error('이 브라우저에서는 마이크로 대화할 수 없습니다.')
   let stream
   try{stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}
   catch{throw Error('마이크를 쓸 수 없습니다. 브라우저에서 마이크를 허용해 주세요.')}
   let id
   try{({id}=await api('callback',{sector:kind.value,via:'mic',engine:engine.value,model:model.value,consent:true}))}
   catch(e){stream.getTracks().forEach(t=>t.stop());throw e}
   consent.checked=false
   choose(kind.value)
   return calling(kind.value,'',id,stream)
  }
  const n=number()
  if(!/^010[0-9]{8}$/.test(n))throw Error('010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')
  // A real call, only to a number proved by the code texted to it (core/calls/callback.py).
  if(!asked&&!known(n))return text(n)
  let made
  try{made=await api('callback',{sector:kind.value,phone:n,engine:engine.value,model:model.value,consent:true,...(asked?{code:code.value}:{pass:proof.pass})})}
  catch(e){
   if(e.status!==401)throw e
   proof=null;sessionStorage.removeItem('callProof')     // the pass ran out: prove the number again
   return text(n)
  }
  proof={n,pass:made.pass};try{sessionStorage.setItem('callProof',JSON.stringify(proof))}catch{}
  asked='';$('callVerify').hidden=true;code.value=''
  phone.value='';consent.checked=false
  choose(kind.value)
  calling(kind.value,n.slice(-4),made.id)
 }
}
// This device's microphone and speaker as the line (phone/callback/callback_call.py, mic): the line's own
// sound, 8 kHz 16-bit, in the messages KAT uses. Returns what ends it.
function voiceLine(id,stream,ended){
 const ctx=new (window.AudioContext||window.webkitAudioContext)()
 let ws
 const src=ctx.createMediaStreamSource(stream),tap=ctx.createScriptProcessor(2048,1,1),mute=ctx.createGain()
 mute.gain.value=0;src.connect(tap);tap.connect(mute);mute.connect(ctx.destination)
 const step=ctx.sampleRate/8000
 let pos=0,sum=0,count=0,open=true
 // Wait for the audio device before receiving PCM.
 const timeout=setTimeout(connect,1500)
 const playback=haruLiveOutput(ctx,()=>{
  toast('연속 재생을 사용할 수 없어 기본 재생으로 전환했습니다.')
  connect()
 },event=>{if(event==='ready')connect()})
 ctx.resume().catch(()=>{close();ended()})
 function connect(){
  if(!open||ws)return
  clearTimeout(timeout)
  ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/phone/talk/'+encodeURIComponent(id))
  ws.onmessage=receive
  ws.onclose=()=>{close();ended()}
 }
 tap.onaudioprocess=e=>{
  if(ws?.readyState!==1)return
  const x=e.inputBuffer.getChannelData(0),out=[]
  for(let i=0;i<x.length;i++){
   sum+=x[i];count++;pos++
   if(pos>=step){pos-=step;const v=Math.max(-1,Math.min(1,sum/count));out.push(v<0?v*32768:v*32767);sum=count=0}
  }
  const bytes=new Uint8Array(new Int16Array(out).buffer)
  let text=''
  for(const b of bytes)text+=String.fromCharCode(b)
  ws.send(JSON.stringify({event:'media',media:{payload:btoa(text)}}))
 }
 function receive(e){
  let m
  try{m=JSON.parse(e.data)}catch{return}
  if(m.event!=='media'||!open)return
  playback.push(m.media.payload)
 }
 function close(){
  if(!open)return
  open=false
  clearTimeout(timeout)
  try{ws?.close()}catch{}
  playback.close()
  tap.onaudioprocess=null;tap.disconnect();src.disconnect()
  stream.getTracks().forEach(t=>t.stop())
  ctx.close().catch(()=>{})
 }
 return close
}
// The phone rings for real, or this device's microphone is the line. This window shows what is said, as it is said.
function calling(kind,last,id,stream){
 const [shop]=config.examples[kind],mic=!!stream
 const words=mic?{calling:'연결하고 있어요',talking:'대화 중',ended:'대화를 마쳤습니다',missed:'연결하지 못했어요',failed:'연결하지 못했어요'}
  :{calling:'전화를 걸고 있어요',talking:'통화 중',ended:'통화를 마쳤습니다',missed:'전화를 받지 않았어요',failed:'전화를 연결하지 못했어요'}
 show(kind+(mic?' 체험 대화':' 체험 전화'),`<div class="result oncall">
  <div class="who">${haru()}<div><h3>AI 상담사 하루</h3><small>${esc(shop)} · <span id="callState">${words.calling}</span></small></div></div>
  <div class="lines" id="lines" aria-live="polite" tabindex="0" aria-label="대화 내용"></div>
  ${mic?'<button type="button" class="primary" id="hangUp">대화 끝내기</button>':''}
  <small>${mic?'이 기기의 마이크와 스피커로 대화합니다. 손님처럼 물어보세요. 대화는 녹음되고 최대 3분입니다.':'010-****-'+last+' 번호로 전화가 갑니다. 받으면 손님처럼 물어보세요. 통화는 녹음되고 최대 3분입니다.'}</small></div>`)
 const face=wake(document.querySelector('.oncall .haru')),lines=$('lines')
 let shown=0,timer,alive=true,misses=0
 function say(who,text){
  const p=document.createElement('p')
  p.className=who;p.textContent=text;lines.append(p);lines.scrollTop=lines.scrollHeight
 }
 say('note',mic?'하루가 인사하면 말씀해 주세요.':'전화가 오면 받아 주세요.')
 const hang=mic?voiceLine(id,stream,()=>{if($('hangUp'))$('hangUp').hidden=true}):()=>{}
 if(mic)$('hangUp').onclick=hang
 async function look(){
  if(!alive)return
  try{
   const res=await fetch('/api/callback/'+encodeURIComponent(id))
   if(!alive)return
   if(!res.ok)throw Error()
   const {state,turns}=await res.json()
   misses=0
   // The greeting is known before the call is answered: show it once the call is.
   if(state!=='calling'&&state!=='missed'&&state!=='failed')for(;shown<turns.length;shown++){
    say(turns[shown].role==='guest'?'guest':'haruSays',turns[shown].text)
    if(turns[shown].role!=='guest')face.talk(1500)
   }
   $('callState').textContent=words[state]||''
   if(state==='ended'||state==='missed'||state==='failed'){
    say('note',state==='ended'?(mic?'대화를 마쳤습니다.':'통화를 마쳤습니다.')+' 우리 가게 전화도 하루가 이렇게 받아요.':state==='missed'?'전화를 받지 않아 끝났습니다. 다시 시도해 주세요.':'연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.')
    return
   }
  }catch{
   if(++misses>=5){say('note','대화 내용을 불러오지 못했습니다.');return}
  }
  timer=setTimeout(look,mic?600:1000)
 }
 hush=()=>{hush=()=>{};alive=false;clearTimeout(timer);face.talk(0);hang()}
 look()
}
// One subject a page. The address keeps it, so back and bookmarks work.
const views={about:'서비스 소개',features:'콜하루가 하는 일',demo:'상담 체험',faq:'자주 묻는 질문'}
const address=view=>view==='about'?(document.documentElement.dataset.mock?'/':'/business'):'/'+view
let page='',quiet=()=>{}
function turnPage(view){
 // Earlier links kept the subject after a #.
 const earlier=location.hash.slice(1)
 if(!view&&views[earlier])history.replaceState(null,'',address(earlier))
 const name=view||location.pathname.slice(1),now=views[name]?name:'about'
 if(now===page)return
 page=now;quiet()
 for(const el of root.querySelectorAll('[data-page]'))el.hidden=el.dataset.page!==now
 for(const a of $('menu').children)a.dataset.view===now?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current')
 scrollTo({top:0,behavior:'instant'})
}
function wirePages(stop){
 quiet=stop
 document.addEventListener('click',e=>{
  const a=e.target.closest('a[data-view]')
  if(!a||e.ctrlKey||e.metaKey||e.shiftKey)return
  e.preventDefault()
  // A saved copy of the page (file://) has no addresses to move between.
  if(a.dataset.view!==page)try{history.pushState(null,'',address(a.dataset.view))}catch{}
  turnPage(a.dataset.view)
 })
 onpopstate=()=>turnPage()
 turnPage()
}
function wireMenu(){
 const burger=$('burger'),menu=$('menu')
 const open=on=>{menu.hidden=!on;burger.setAttribute('aria-expanded',on)}
 burger.onclick=()=>{open(menu.hidden);if(!menu.hidden)menu.querySelector('a').focus()}
 menu.onclick=e=>{if(e.target.closest('a'))open(false)}
 document.addEventListener('click',e=>{if(!$('links').contains(e.target))open(false)})
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!menu.hidden){open(false);burger.focus()}})
}
// Someone already signed in sees the shop's name, which leads straight back to it.
function account(){
 const link=$('actions').querySelector('.login')
 if(!link)return
 link.style.visibility='hidden'
 asked=fetch('/api/me').then(async r=>{
  if(!r.ok)return
  const {shop}=(await r.json()).profile
  signed=true
  known=learn().catch(()=>{})
  const join=root.querySelector('[data-join]')
  if(join&&!document.documentElement.dataset.mock)join.innerHTML='매장 찾기·등록 '+svg('arrow')
  link.href='/app';link.classList.add('shop');link.textContent=link.title=shop
  const out=document.createElement('button')
  out.type='button';out.className='logout';out.textContent='로그아웃'
  out.onclick=async()=>{
   out.disabled=true
   if((await fetch('/api/logout',{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:'{}'}).catch(()=>null))?.ok)location.reload()
   else out.disabled=false
  }
  $('actions').querySelector('.logout')?.remove()
  $('actions').append(out)
 }).catch(()=>{}).finally(()=>{link.style.visibility=''})
}
function landing(){
 $('links').innerHTML='<button type="button" id="burger" aria-label="메뉴" aria-expanded="false" aria-controls="menu"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button><div id="menu" hidden>'+Object.entries(views).map(([k,t])=>'<a href="'+address(k)+'" data-view="'+k+'">'+t+'</a>').join('')+'</div>'
 wireMenu()
 // Shown only where a login page is served, so the public page has no dead link.
 $('actions').innerHTML=(loginPage&&!document.documentElement.dataset.mock?'<a class="toCaller" href="/">고객으로 이용</a>':'')+(loginPage?'<a class="login" href="'+esc(loginPage)+'">로그인</a>':'')+'<button class="primary" data-apply>사전예약</button>'
 account()
 root.innerHTML=`
 <div data-page="about"><section class="intro"><div class="wrap stage">
 <div class="pitch">
 <h1>전화 걱정 없는 하루,<br><em>콜하루</em></h1>
 <p>바쁜 순간에도 고객 전화는 하루가 받아요.<br>반복 문의는 안내하고, 확인이 필요한 일은 알려드려요.</p>
 ${callCard()}<div class="buttons">${loginPage?'<button data-join>회원가입 '+svg('arrow')+'</button>':''}<button data-apply>무료 사전예약 ${svg('arrow')}</button><a href="/demo" data-view="demo">${svg('play')} 상담 체험하기</a></div>
 </div>
 <div class="scene">
 <svg class="orbit" viewBox="0 0 530 450" aria-hidden="true"><path d="M24 350C-59 214 470 26 511 132S150 488 24 350" fill="none" stroke="white" stroke-width="2" stroke-dasharray="6 8"/></svg>
 <span class="spark s1">✦</span><span class="spark s2">✦</span><span class="spark s3">✦</span>
 ${haru('하늘색 헤드셋을 쓰고 손을 흔드는 구름 상담사 하루')}
 <div class="hello"><i></i> 제가 받을게요!</div>
 </div></div></section>
 </div><section data-page="features" class="why" hidden><div class="wrap"><h2>콜하루가 하는 일</h2>
 <div class="reasons">${[['shield','우리 회사 기준으로 안내','영업시간부터 취소 규정까지, 미리 정한 기준에 따라 답해요.'],['CS 콜센터','AI가 걸어온 전화도 응대','고객을 대신한 AI가 여러 번 물어봐도 같은 기준으로 안내해요.'],['note','담당자 확인이 필요할 때','예외 요청은 기록해요. 환불이나 예약을 임의로 처리하지 않아요.']].map(([i,t,d])=>'<article>'+svg(i)+'<div><h3>'+t+'</h3><p>'+d+'</p></div></article>').join('')}</div></div></section>
 <section data-page="demo" class="wrap listen" hidden>
 <h2>하루는 어떻게 응대할까요?</h2>
 <p>업종과 질문을 골라 하루의 답변을 확인해 보세요.</p>
 <div class="sample">
 <div class="kinds">${sectors.map(k=>'<button data-kind="'+esc(k)+'">'+svg(icons[k]?k:'mic')+esc(k)+'</button>').join('')}</div>
 <div class="exchange"><div><h3 id="store"></h3><div class="stack tight" id="chips"></div></div>
 <div class="answer"><strong>${haru()}AI 상담사 하루</strong><p id="output" aria-live="polite"></p>
 <button id="listen">${svg('play')} 답변 듣기</button><audio id="player" controls hidden></audio></div></div>
 <small>가상 사업장의 상담 예시입니다. 실제 안내 내용은 우리 회사의 규정에 맞춰 설정할 수 있어요.</small>
 </div></section>
 <section data-page="faq" class="wrap questions" hidden><h2>자주 묻는 질문</h2>
 ${[['사전예약을 하면 어떻게 되나요?','신청하신 연락처로 도입 상담을 진행합니다. 자주 받는 문의와 예상 통화량을 바탕으로 적용 방법을 함께 정해요.'],['지금 쓰는 전화번호로 받을 수 있나요?','기존 번호 착신과 직원 연결은 현재 사용 중인 회선에 따라 달라요. 도입 상담에서 확인해 드립니다.'],['사전예약에 비용이 드나요?','사전예약과 상담 체험은 무료입니다. 사전예약만으로 유료 서비스가 시작되지 않아요. 실제 회선 연결과 이용 요금은 별도로 안내합니다.']].map(([t,d])=>'<details name="faq"><summary>'+t+'</summary><p>'+d+'</p></details>').join('')}</section>
 <footer class="wrap between">© CallHaru <span>${esc(config.site.company)} ${config.site.contact?' · 개인정보 문의 '+esc(config.site.contact):''}</span></footer>`
 document.querySelectorAll('[data-apply]').forEach(b=>b.onclick=()=>{stopAudio();reserve()})
 // Back from signing in for the reservation (app/settings/login.js).
 if(new URLSearchParams(location.search).has('apply')){
  try{history.replaceState(null,'',location.pathname)}catch{}
  reserve()
 }
 document.querySelectorAll('[data-join]').forEach(b=>{b.onclick=()=>{
  if(document.documentElement.dataset.mock||document.documentElement.dataset.join||signed)return joinForm()
  location.href='/connect#enroll'
 }})
 wireCall(choose)
 const audio=$('player'),scene=document.querySelector('.scene'),host=wake(scene.querySelector('.haru')),guide=wake(document.querySelector('.answer .haru'))
 // On the first screen Haru says the line in the bubble from time to time.
 function greet(){
  if(!scene.isConnected||calm.matches)return
  host.talk(1500)
  scene.classList.remove('saying');void scene.offsetWidth;scene.classList.add('saying')
  setTimeout(greet,6500+Math.random()*3000)
 }
 setTimeout(greet,1000)
 audio.onplaying=()=>guide.talk(3e5)
 audio.onpause=audio.onended=audio.onwaiting=audio.onemptied=()=>guide.talk(0)
 let src
 function stopAudio(){
  audio.pause();audio.hidden=true;audio.removeAttribute('src');audio.load()
  $('listen').hidden=false
  $('listen').innerHTML=svg('play')+' 답변 듣기'
 }
 function choose(k){
  selected=k
  document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.kind===k))
  const [name,rows]=config.examples[k]
  $('store').textContent=name+'에 걸려온 전화'
  $('chips').replaceChildren()
  rows.forEach(([,q,a,clip],i)=>{
   const btn=document.createElement('button')
   btn.textContent=q
   btn.onclick=()=>{
    stopAudio()
    for(const chip of $('chips').children)chip.setAttribute('aria-pressed',chip===btn)
    $('output').textContent=a
    src=clip||'/audio/'+sectors.indexOf(k)+'/'+i
   }
   $('chips').append(btn)
  })
  $('chips').firstChild.click()
 }
 $('listen').onclick=async()=>{
  const current=src
  try{
   audio.src=current
   await audio.play()
   if(current===src){audio.hidden=false;$('listen').hidden=true}
  }catch(err){
   if(current!==src||err.name==='AbortError')return
   toast('하루의 음성을 불러오지 못했어요. 잠시 후 다시 눌러 주세요.')
  }
 }
 document.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{choose(b.dataset.kind);$('callKind').value=b.dataset.kind})
 choose(selected)
 wirePages(stopAudio)
}
api('options').then(data=>{
 config=data;sectors=Object.keys(data.examples);landing()
}).catch(()=>root.textContent='페이지를 불러오지 못했습니다. 잠시 후 새로고침해 주세요.')
