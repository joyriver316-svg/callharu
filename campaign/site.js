'use strict'
const $=id=>document.getElementById(id),root=$('root'),modal=$('modal')
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const opts=(list,value)=>list.map(s=>'<option '+(value===s?'selected':'')+'>'+esc(s)+'</option>').join('')
const icons={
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
let config,sectors,selected='미용실',timer,player,stopMic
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
 if(!config.site.live){
  show('사전 신청 오픈 준비 중','<p>아직 신청 정보를 수집하지 않습니다. 문의는 '+esc(config.site.contact)+'로 보내 주세요.</p>');return
 }
 show('무료 사전 신청',`<p class="sub">베타 도입 상담을 신청하세요. 실제 전화 회선 연결은 별도 협의합니다.</p>
 <form id="apply" class="stack" style="margin-top:15px">
 <div class="grid2 tight"><label>업종<select name="sector">${opts(sectors,selected)}</select></label><label>하루 전화량<select name="volume">${opts(config.volumes)}</select></label></div>
 <label>상호명<input name="shop" required maxlength="50" autocomplete="organization" placeholder="예) 오후헤어"></label>
 <div class="grid2 tight"><label>담당자 이름<input name="contact" required maxlength="25" autocomplete="name"></label><label>연락처<input name="phone" type="tel" maxlength="18" placeholder="010-0000-0000" required autocomplete="tel"></label></div>
 ${config.receipts?.length?`<div class="grid2 tight"><label>접수 안내 (선택)<select name="receipt"><option value="">받지 않음</option>${config.receipts.map(c=>'<option value="'+c+'">'+(c==='email'?'이메일':'카카오 알림톡 · 위 연락처')+'</option>').join('')}</select></label><label id="receiptAddr" hidden>수신 이메일<input name="receiptEmail" type="email" disabled maxlength="254" autocomplete="email"></label></div><label class="check" id="followConsent" hidden><input type="checkbox" name="updates" disabled>상담 일정·리마인드 및 도입 진행 안내 받기 (선택)</label><label class="check" hidden id="bothSchedule"><input type="checkbox" name="both" disabled>상담 일정과 리마인드를 카카오톡으로도 받기</label><small>선택한 채널로 접수 안내를 1회 보냅니다. 진행 안내에 동의하면 상태 변경 시 같은 채널로 안내합니다. 수신처와 발송 이력은 신청일부터 90일 보관합니다.</small>`:''}
 <fieldset><legend>필요한 기능 · 중복 선택 가능</legend><div class="grid2 tight">${config.needs.map(n=>'<label class="check"><input type="checkbox" name="needs" value="'+esc(n)+'">'+esc(n)+'</label>').join('')}</div></fieldset>
 <input name="website" hidden tabindex="-1" autocomplete="off"><small>${esc(config.site.company)} · 개인정보 문의 및 신청 철회 ${esc(config.site.contact)}<br>도입 상담을 위해 위 항목과 유입 경로를 수집하고 신청일로부터 90일 보관합니다. 동의를 거부하면 신청이 제한됩니다. 동일 상호와 번호는 한 번만 접수합니다.</small>
 <label class="check"><input required type="checkbox" name="consent">개인정보 수집·이용에 동의합니다 (필수)</label>${submit('무료로 신청하기')}</form>`)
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
  data.channel=(new URLSearchParams(location.search).get('utm_source')||'직접 방문').slice(0,50)
  const result=await api('apply',data)
  show('사전 신청이 접수됐습니다.','도입 상담은 입력하신 연락처로 진행합니다. 중복 신청은 한 번만 접수됩니다.')
  offerAppointment(result.appointment)
 })
}

function demo(){
 return `<div class="demo" id="demo"><div class="between"><h3>AI 상담 미리 듣기</h3><select id="industry" aria-label="업종">${opts(sectors,selected)}</select></div>
 <div class="screen"><div class="row"><span class="dot"></span><b id="store"></b><small>AI 합성 음성</small></div>
 <svg class="wave" viewBox="0 0 430 76" aria-hidden="true">${Array.from({length:72},(_,i)=>{
 const h=4+Math.floor((Math.sin(i*.23)**2*35+Math.sin(i*.11)**2*30)*(.38+.62*Math.sin(i*5)**2))
 return '<rect x="'+(i*6)+'" y="'+(38-h/2)+'" width="3.7" height="'+h+'" rx="2" fill="hsl('+(168+i*1.08)+' 90% 75%)" style="animation-delay:-'+i*.13+'s"/>'
 }).join('')}</svg>

 <div id="output" role="status">질문을 선택해 답변을 들어보세요.</div>
 </div><div id="chips" class="stack tight" style="margin-top:12px"></div>
 <audio id="player" style="width:100%;height:38px;margin-top:12px" controls hidden></audio>
 <small class="note">가상 매장의 예시 규정으로 제작한 음성입니다.</small></div>`
}
function wireDemo(){
 const audio=$('player')
 function choose(k){
  audio.pause();audio.hidden=true;audio.removeAttribute('src')
  selected=$('industry').value=k
  document.querySelectorAll('[data-kind]').forEach(b=>b.classList.toggle('active',b.dataset.kind===k))
  const [name,rows]=config.examples[k]
  $('store').textContent=name
  $('output').textContent='질문을 선택해 답변을 들어보세요.'
  $('chips').replaceChildren()
  rows.forEach(([,q,a],i)=>{
   const btn=document.createElement('button')
   btn.textContent='▷　'+q
   btn.onclick=()=>{
    $('output').textContent=a
    audio.src='/audio/'+sectors.indexOf(k)+'/'+i;audio.hidden=false
    audio.play().catch(()=>toast('재생 버튼을 눌러 주세요.'))
   }
   $('chips').append(btn)
  })
 }
 audio.onplaying=()=>$('demo').classList.add('on')
 audio.onpause=()=>$('demo').classList.remove('on')
 $('industry').onchange=e=>choose(e.target.value)
 document.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{choose(b.dataset.kind);$('demo').scrollIntoView({block:'center'})})
 choose(selected)
}
function landing(){
 $('links').innerHTML='<a href="#industries">업종별 체험</a><a href="#about">서비스 소개</a><a href="#faq">자주 묻는 질문</a>'
 $('actions').innerHTML='<button class="primary" data-apply>무료 사전 신청</button>'
 root.innerHTML=`<section class="hero"><div class="wrap grid2"><div>
 <span class="tag">소상공인 · 기업 무료 베타 모집</span>
 <h1>고객의 AI가 전화해도<br><em>우리 가게답게.</em></h1>
 <p class="lead">예약 변경부터 반복되는 환불 문의까지.<br>Answerly가 우리 가게의 규정에 맞춰 답합니다.</p>
 <div class="row cta"><button class="primary" data-apply>무료 사전 신청 ${svg('arrow')}</button><button id="hear">${svg('play')} 상담 들어보기</button></div>
 <small>회원가입 없이 음성 체험 · 결제 정보 불필요</small></div>
 ${demo()}</div></section>
 <section id="industries" class="wrap section"><h2>우리 업종에서는 어떻게 답할까요?</h2>
 <p class="lead">업종을 선택해 질문별 음성 답변을 들어보세요.</p>
 <div class="sectorList">${sectors.map(k=>'<button data-kind="'+k+'">'+svg(k)+'<span>'+k+'<small>'+config.examples[k][1].map(r=>r[0]).slice(0,2).join(' · ')+'</small></span></button>').join('')}</div></section>
 <div class="tint"><section class="wrap section" id="about"><h2>답변은 일관되게, 중요한 결정은 직접.</h2>
 <div class="features">${[['note','우리 가게 규정으로 안내','영업시간, 예약과 취소 기준을 등록하세요. 직접 정한 문구를 음성으로 확인할 수 있어요.'],['shield','권한 밖의 요청은 구분','등록한 기준에서 답을 찾기 어려우면 담당자 확인으로 남겨요. 환불이나 예약을 실행하지 않아요.'],['mic','통화 전에 먼저 테스트','목소리와 말하는 속도를 고르고 질문해 보세요. 상담 기록에서 보완할 내용을 찾을 수 있어요.']].map(([i,t,d])=>'<article class="card">'+svg(i)+'<h3>'+t+'</h3><p>'+d+'</p></article>').join('')}</div></section></div>
 <section class="wrap section" id="faq"><h2>자주 묻는 질문</h2><br>
 ${[['지금 실제 전화를 받을 수 있나요?','현재는 브라우저에서 직접 AI와 대화하는 체험 단계입니다. 기존 번호 착신, 담당자 연결과 회선 비용은 도입 상담 시 확인합니다.'],['무료로 어디까지 쓸 수 있나요?','홈페이지에서 무료로 업종별 상담 예시를 들을 수 있어요. 전화 요금제는 아직 확정되지 않았어요.'],['AI가 대신 건 전화에도 대응하나요?','AI 대리인의 반복 요청에도 매장 기준으로 답하는 서비스를 준비하고 있어요. 체험에서 환불 문의 예시를 들어 보세요.'],['음성은 어떻게 처리하나요?','이 페이지에서는 마이크를 사용하지 않습니다. 가상 매장의 예시 질문에 대한 AI 합성 음성을 제공합니다.']].map(([t,d])=>'<details><summary>'+t+'</summary><p>'+d+'</p></details>').join('')}
 <div class="banner between"><div><h2>우리 가게의 첫 상담을 만들어 보세요.</h2></div><button data-apply>무료 사전 신청 ${svg('arrow')}</button></div>
 <footer class="between">© Answerly　·　서비스 체험판<span>${esc(config.site.company)} · 개인정보 문의 ${esc(config.site.contact)}</span></footer></section>`
 document.querySelectorAll('[data-apply]').forEach(b=>b.onclick=applyForm)
 $('hear').onclick=()=>{$('demo').scrollIntoView({block:'center'});$('chips').firstChild?.click()}
 wireDemo()
}


api('options').then(data=>{
 config=data;sectors=Object.keys(data.examples);landing()
 if(!data.site.live)document.querySelectorAll('[data-apply]').forEach(b=>b.textContent='사전 신청 준비 중')
}).catch(()=>root.textContent='페이지를 불러오지 못했습니다.')
