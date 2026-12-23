'use strict'
const $=id=>document.getElementById(id),root=$('root'),modal=$('modal')
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const opts=(list,value)=>list.map(s=>'<option '+(value===s?'selected':'')+'>'+esc(s)+'</option>').join('')
const icons={
 phone:'M6 3H3v3c0 8 7 15 15 15h3v-5l-5-2-2 2a16 16 0 0 1-6-6l2-2-2-5Z',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3',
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
let config,sectors,selected='미용실',timer
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'X-Answerly':'1','Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 const data=await res.json()
 if(!res.ok)throw Object.assign(new Error(data.detail||'요청을 처리하지 못했습니다.'),{status:res.status})
 return data
}
function toast(msg){
 $('toast').textContent=msg;$('toast').hidden=false;clearTimeout(timer)
 timer=setTimeout(()=>$('toast').hidden=true,4000)
}
function show(title,html){
 $('mt').textContent=title;$('content').innerHTML=html
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
$('close').onclick=()=>modal.close()
function form(id,fn){
 const el=$(id)
 el.onsubmit=async e=>{
  e.preventDefault()
  const b=el.querySelector('[type=submit]'),err=el.querySelector('.error')
  if(b.disabled)return
  b.disabled=true;err.textContent=''
  const d=new FormData(el)
  try{await fn(Object.fromEntries(d),d)}
  catch(error){err.textContent=error.message}
  finally{b.disabled=false}
 }
}
const submit=t=>'<div class="error" role="alert"></div><button class="primary" type=submit>'+t+'</button>'
function applyForm(){
 const live=config.site.live
 show('무료 사전예약',`${live?'':'<div class="preview">사전예약 준비 중 · 입력 화면 미리보기입니다. 정보는 저장되거나 전송되지 않습니다.</div>'}<p class="sub">베타 도입 상담을 신청하세요. 실제 전화 회선 연결은 별도 협의합니다.</p>
 <form id="apply" class="stack" style="margin-top:15px">
 <div class="grid2 tight"><label>업종<select name="sector">${opts(sectors,selected)}</select></label><label>하루 전화량<select name="volume">${opts(config.volumes)}</select></label></div>
 <label>회사·매장명<input name="shop" required maxlength="50" autocomplete="organization" placeholder="예) 오후헤어"></label>
 <div class="grid2 tight"><label>담당자 이름<input name="contact" required maxlength="25" autocomplete="name"></label><label>연락처<input name="phone" type="tel" maxlength="18" placeholder="010-0000-0000" required autocomplete="tel"></label></div>
 ${config.receipts?.length?`<div class="grid2 tight"><label>접수 안내 (선택)<select name="receipt"><option value="">받지 않음</option>${config.receipts.map(c=>'<option value="'+c+'">'+(c==='email'?'이메일':'카카오 알림톡 · 위 연락처')+'</option>').join('')}</select></label><label id="receiptAddr" hidden>수신 이메일<input name="receiptEmail" type="email" disabled maxlength="254" autocomplete="email"></label></div><label class="check" id="followConsent" hidden><input type="checkbox" name="updates" disabled>상담 일정·리마인드 및 도입 진행 안내 받기 (선택)</label><label class="check" hidden id="bothSchedule"><input type="checkbox" name="both" disabled>상담 일정과 리마인드를 카카오톡으로도 받기</label><small>선택한 채널로 접수 안내를 1회 보냅니다. 진행 안내에 동의하면 상태 변경 시 같은 채널로 안내합니다. 수신처와 발송 이력은 신청일부터 90일 보관합니다.</small>`:''}
 <fieldset><legend>필요한 기능 · 1개 이상 선택</legend><div class="grid2 tight">${config.needs.map(n=>'<label class="check"><input type="checkbox" name="needs" value="'+esc(n)+'">'+esc(n)+'</label>').join('')}</div></fieldset>
 <input name="website" hidden tabindex="-1" autocomplete="off"><small>${esc(config.site.company)} · 개인정보 문의 및 신청 철회 ${esc(config.site.contact)}<br>도입 상담을 위해 위 항목과 유입 경로를 수집하고 신청일로부터 90일 보관합니다. 동의를 거부하면 신청이 제한됩니다. 동일 상호와 번호는 한 번만 접수합니다.</small>
 <label class="check"><input required type="checkbox" name="consent">개인정보 수집·이용에 동의합니다 (필수)</label>${live?submit('사전예약 신청하기'):'<button type=button class=primary id=previewClose>미리보기 닫기</button>'}</form>`)
 if(!live){
  $('apply').onsubmit=e=>e.preventDefault()
  for(const input of $('apply').querySelectorAll('input,select'))input.disabled=true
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
  data.updates=fd.has('updates');data.both=fd.has('both')
  data.needs=fd.getAll('needs');data.consent=fd.has('consent')
  if(!data.needs.length)throw new Error('필요한 기능을 하나 이상 선택해 주세요.')
  data.channel=(new URLSearchParams(location.search).get('utm_source')||'직접 방문').slice(0,50)
  const result=await api('apply',data)
  show('사전예약이 접수됐습니다.','도입 상담은 입력하신 연락처로 진행합니다. 중복 신청은 한 번만 접수됩니다.')
  offerAppointment(result.appointment)
 })
}

function callCard(){
 return `<form id="callback" class="callcard" autocomplete="off">
 <label for="mobile">내 휴대폰으로 하루와 통화하기</label>
 <div class="dial"><div class="mobile"><span>+82</span><input id="mobile" type="tel" inputmode="tel" autocomplete="tel-national" maxlength="18" required placeholder="010-1234-5678"></div>
 <button type="submit" class="primary">${svg('phone')}하루에게 전화 받기</button></div>
 <input name="website" hidden tabindex="-1" autocomplete="off">
 <label class="check"><input type="checkbox" required name="consent">[필수] 내 번호로 체험 전화 받기에 동의합니다.</label>
 <details><summary>개인정보 수집·이용 안내</summary><p>미리보기에서는 입력한 번호를 저장하거나 전송하지 않아요.</p></details>
 <small>화면 체험용 · 번호는 전송되지 않으며 실제 전화가 오지 않아요.</small>
 <div class="error" role="alert"></div></form>`
}
function wireCall(){
 const phone=$('mobile')
 phone.oninput=()=>{
  const n=phone.value.replace(/^\+82[ -]?0?/,'0').replace(/[^0-9]/g,'').slice(0,12)
  phone.value=n.replace(/^(\d{3})(\d{1,4})(\d{1,4})?$/,(_,a,b,c)=>[a,b,c].filter(Boolean).join('-'))
 }
 form('callback',async()=>{
  const n=phone.value.replaceAll('-','')
  if(!/^010[0-9]{8}$/.test(n))throw Error('010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')
  $('callback').reset()
  show('전화 체험 미리보기',`<div class="result incoming">
   <img src="/haru.png" alt=""><h3>AI 상담사 하루</h3>
   <p>010-****-${n.slice(-4)} 번호로 걸려오는 전화</p>
   <small>화면에서만 진행하는 체험입니다. 실제 발신이나 녹음은 없어요.</small>
   <div class="pick"><button id="decline">${svg('phone')} 거절</button><button id="answer">${svg('phone')} 받기</button></div>
   <button id="goApply">무료 사전예약</button></div>`)
  $('decline').onclick=()=>modal.close()
  $('answer').onclick=()=>{
   modal.close()
   $('demo').scrollIntoView()
   $('listen').click()
  }
  $('goApply').onclick=applyForm
 })
}
function landing(){
 $('links').innerHTML='<a href="#about">서비스 소개</a><a href="#demo">상담 체험</a><a href="#faq">자주 묻는 질문</a>'
 $('actions').innerHTML='<button class="primary" data-apply>사전예약</button>'
 root.innerHTML=`
 <section class="intro" id="about"><div class="wrap stage">
 <div class="pitch">
 <span class="early"><i></i> AI 전화 상담사 · 베타 사전예약</span>
 <h1>전화 걱정 없는 하루,<br><em>콜하루</em></h1>
 <p>바쁜 순간에도 고객 전화는 하루가 받아요.<br>반복 문의는 안내하고, 확인이 필요한 일은 알려드려요.</p>
 ${callCard()}<div class="buttons"><button data-apply>무료 사전예약 ${svg('arrow')}</button><a href="#demo">${svg('play')} 상담 체험하기</a></div>
 </div>
 <div class="scene">
 <svg class="orbit" viewBox="0 0 530 450" aria-hidden="true"><path d="M24 350C-59 214 470 26 511 132S150 488 24 350" fill="none" stroke="white" stroke-width="2" stroke-dasharray="6 8"/></svg>
 <span class="spark s1">✦</span><span class="spark s2">✦</span><span class="spark s3">✦</span>
 <img src="/haru.png" alt="라벤더색 헤드셋을 쓰고 손을 흔드는 구름 상담사 하루">
 <div class="hello"><i></i> 제가 받을게요!</div>
 </div></div></section>
 <section id="demo" class="wrap listen">
 <div class="kicker">상담 체험</div><h2>하루는 어떻게 응대할까요?</h2>
 <p>업종과 질문을 골라 하루의 답변을 확인해 보세요.</p>
 <div class="sample">
 <div class="kinds">${sectors.map(k=>'<button data-kind="'+esc(k)+'">'+svg(icons[k]?k:'mic')+esc(k)+'</button>').join('')}</div>
 <div class="exchange"><div><h3 id="store"></h3><div class="stack tight" id="chips"></div></div>
 <div class="answer"><strong><img src="/haru.png" alt="">AI 상담사 하루</strong><p id="output" aria-live="polite"></p>
 <button id="listen">${svg('play')} 답변 듣기</button><audio id="player" controls hidden></audio></div></div>
 <small>가상 사업장의 상담 예시입니다. 실제 안내 내용은 우리 회사의 규정에 맞춰 설정할 수 있어요.</small>
 </div></section>
 <section class="why"><div class="wrap"><div class="kicker">콜하루가 하는 일</div><h2>반복되는 전화에 쓰던 시간을 돌려드려요.</h2>
 <div class="reasons">${[['shield','우리 회사 기준으로 안내','영업시간부터 취소 규정까지, 미리 정한 기준에 따라 답해요.'],['CS 콜센터','AI가 걸어온 전화도 응대','고객을 대신한 AI가 여러 번 물어봐도 같은 기준으로 안내해요.'],['note','담당자 확인이 필요할 때','예외 요청은 확인할 수 있도록 기록해요. 환불이나 예약을 임의로 처리하지 않아요.']].map(([i,t,d])=>'<article>'+svg(i)+'<h3>'+t+'</h3><p>'+d+'</p></article>').join('')}</div></div></section>
 <section id="faq" class="wrap questions"><h2>자주 묻는 질문</h2>
 ${[['사전예약을 하면 어떻게 되나요?','신청하신 연락처로 도입 상담을 진행합니다. 자주 받는 문의와 예상 통화량을 바탕으로 적용 방법을 함께 정해요.'],['지금 쓰는 전화번호로 받을 수 있나요?','기존 번호 착신과 직원 연결은 현재 사용 중인 회선에 따라 달라요. 도입 상담에서 확인해 드립니다.'],['사전예약에 비용이 드나요?','사전예약과 상담 체험은 무료입니다. 사전예약만으로 유료 서비스가 시작되지 않아요. 실제 회선 연결과 이용 요금은 별도로 안내합니다.']].map(([t,d])=>'<details><summary>'+t+'</summary><p>'+d+'</p></details>').join('')}
 </section>
 <section class="last"><h2>우리 회사 전화도 하루에게 맡겨보세요.</h2><button class="primary" data-apply>무료 사전예약 ${svg('arrow')}</button></section>
 <footer class="wrap between">© CallHaru <span>${esc(config.site.company)} ${config.site.contact?' · 개인정보 문의 '+esc(config.site.contact):''}</span></footer>`
 document.querySelectorAll('[data-apply]').forEach(b=>b.onclick=()=>{stopAudio();applyForm()})
 wireCall()
 const audio=$('player')
 let src
 function stopAudio(){
  audio.pause();audio.hidden=true;audio.removeAttribute('src');audio.load()
  $('listen').hidden=false
  $('listen').innerHTML=svg('play')+' 답변 듣기'
  if('speechSynthesis' in window)speechSynthesis.cancel()
 }
 function choose(k){
  selected=k
  document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.kind===k))
  const [name,rows]=config.examples[k]
  $('store').textContent=name+'에 걸려온 전화'
  $('chips').replaceChildren()
  rows.forEach(([,q,a],i)=>{
   const btn=document.createElement('button')
   btn.textContent=q
   btn.onclick=()=>{
    stopAudio()
    for(const chip of $('chips').children)chip.setAttribute('aria-pressed',chip===btn)
    $('output').textContent=a
    src='/audio/'+sectors.indexOf(k)+'/'+i
   }
   $('chips').append(btn)
  })
  $('chips').firstChild.click()
 }
 $('listen').onclick=async()=>{
  if(window.speechSynthesis?.speaking){stopAudio();return}
  const current=src
  try{
   if(location.protocol==='file:')throw Error()
   audio.src=current
   await audio.play()
   if(current===src){audio.hidden=false;$('listen').hidden=true}
  }catch(err){
   if(current!==src||err.name==='AbortError')return
   if(!window.speechSynthesis)return toast('지금은 글로만 답변을 확인할 수 있어요.')
   const speech=new SpeechSynthesisUtterance($('output').textContent)
   speech.lang='ko-KR'
   speech.onend=()=>{$('listen').textContent='답변 다시 듣기'}
   speech.onerror=e=>{if(!['interrupted','canceled'].includes(e.error))toast('기기에서 한국어 음성을 재생할 수 없어요.');$('listen').textContent='답변 듣기'}
   $('listen').textContent='기기 음성 재생 중 · 정지'
   speechSynthesis.speak(speech)
  }
 }
 document.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>choose(b.dataset.kind))
 choose(selected)
}
api('options').then(data=>{
 config=data;sectors=Object.keys(data.examples);landing()
}).catch(()=>root.textContent='페이지를 불러오지 못했습니다. 잠시 후 새로고침해 주세요.')
