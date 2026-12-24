'use strict'
const $=id=>document.getElementById(id),root=$('root'),modal=$('modal')
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const opts=(list,value)=>list.map(s=>'<option '+(value===s?'selected':'')+'>'+esc(s)+'</option>').join('')
const icons={
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3',
 send:'m4 12 8-8 8 8M12 4v16',play:'M6 4v16l13-8Z',arrow:'M4 12h16m-7-7 7 7-7 7',
 미용실:'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 8l13 12M8 16 21 4',
 네일아트:'M10 3h4v7h-4ZM8 10h8l1 3v7a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1v-7ZM7 15h10',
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
 show('무료 사전 신청',`<p class="sub">베타 도입 상담을 신청하세요. 실제 전화 회선 연결은 별도 협의합니다.</p>
 <form id="apply" class="stack" style="margin-top:15px">
 <div class="grid2 tight"><label>업종<select name="sector">${opts(sectors,selected)}</select></label><label>하루 전화량<select name="volume">${opts(config.volumes)}</select></label></div>
 <label>상호명<input name="shop" required maxlength="50" autocomplete="organization" placeholder="예) 오후헤어"></label>
 <div class="grid2 tight"><label>담당자 이름<input name="contact" required maxlength="25" autocomplete="name"></label><label>연락처<input name="phone" type="tel" maxlength="18" placeholder="010-0000-0000" required autocomplete="tel"></label></div>
 ${config.receipts?.length?`<div class="grid2 tight"><label>접수 안내 (선택)<select name="receipt"><option value="">받지 않음</option>${config.receipts.map(c=>'<option value="'+c+'">'+(c==='email'?'이메일':'카카오 알림톡 · 위 연락처')+'</option>').join('')}</select></label><label id="receiptAddr" hidden>수신 이메일<input name="receiptEmail" type="email" disabled maxlength="254" autocomplete="email"></label></div><label class="check" id="followConsent" hidden><input type="checkbox" name="updates" disabled>상담 일정·리마인드 및 도입 진행 안내 받기 (선택)</label><label class="check" hidden id="bothSchedule"><input type="checkbox" name="both" disabled>상담 일정과 리마인드를 카카오톡으로도 받기</label><small>선택한 채널로 접수 안내를 1회 보냅니다. 진행 안내에 동의하면 상태 변경 시 같은 채널로 안내합니다. 수신처와 발송 이력은 신청일부터 90일 보관합니다.</small>`:''}
 <fieldset><legend>필요한 기능 · 중복 선택 가능</legend><div class="grid2 tight">${config.needs.map(n=>'<label class="check"><input type="checkbox" name="needs" value="'+esc(n)+'">'+esc(n)+'</label>').join('')}</div></fieldset>
   <small>${esc(config.site.company)} · 개인정보 문의 ${esc(config.site.contact)}<br>도입 상담을 위해 위 항목과 유입 경로를 수집하고 신청일로부터 90일 보관합니다. 동의를 거부하면 신청이 제한됩니다. 동일 상호와 번호는 한 번만 접수합니다.</small>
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
  if(typeof demoReceipt==='function')return demoReceipt(result.appointment,result)
  show('사전 신청이 접수됐습니다.',`<div class="stack"><p>도입 상담은 입력하신 연락처로 진행합니다. 지금은 무료 체험 계정을 만들어 매장 규정을 테스트할 수 있어요.</p><a class="btn primary" href="/app?join=1&sector=${encodeURIComponent(data.sector)}">우리 가게 AI 만들기</a></div>`)
  offerAppointment(result.appointment)
 })
}
function cleanup(){if(stopMic)stopMic(true);player?.pause()}
function demo(personal=false){
 return `<div class="demo" id="demo">
 <div class="between"><h3>${personal?'우리 가게 상담 테스트':'AI 음성 체험'}</h3>${personal?'<span class="tag">내 규정</span>':'<select id="industry" aria-label="체험 업종">'+opts(sectors,selected)+'</select>'}</div>
 <div class="screen" id="screen"><div class="row"><span class="dot"></span><b id="store"></b><small id="state">질문 대기</small></div>
 <svg class="wave" viewBox="0 0 430 76" aria-hidden="true">${Array.from({length:72},(_,i)=>{
 const h=4+Math.floor((Math.sin(i*.23)**2*35+Math.sin(i*.11)**2*30)*(.38+.62*Math.sin(i*5)**2))
 return '<rect x="'+(i*6)+'" y="'+(38-h/2)+'" width="3.7" height="'+h+'" rx="2" fill="hsl('+(168+i*1.08)+' 90% 75%)" style="animation-delay:-'+i*.13+'s"/>'
 }).join('')}</svg>
 <div id="output" role="status"></div></div>
 <div id="chips" class="chips"></div>
 <form id="ask" class="ask"><input id="question" required maxlength="160" aria-label="직접 질문" placeholder="궁금한 내용을 입력하세요"><button type="button" class="icon" id="mic" aria-label="마이크로 질문" title="마이크로 질문">${svg('mic')}</button><button class="primary" aria-label="질문 보내기">${svg('send')}</button></form>
 <span class="note">마이크를 다시 누르면 인식합니다 · 최대 12초 · 음성 원본 미저장</span>
 <span class="note">${personal?'질문과 답변은 30일간 저장됩니다.':'가상 매장 규정으로 답합니다.'} 개인정보는 입력하지 마세요.</span></div>`
}
async function capture(done,fail,control=$('mic'),dictation=false,live=null){
 if(!navigator.mediaDevices?.getUserMedia)throw Error('마이크는 HTTPS 또는 이 PC의 로컬 주소에서 사용할 수 있어요.')
 // Match the recognition API's 16 kHz input for owner dictation. Avoid
 // filtering soft syllables twice in browser and server preprocessing.
 let ctx
 try{ctx=(dictation||live)?new AudioContext({sampleRate:16000}):new AudioContext()}
 catch{ctx=new AudioContext()}
 const audio=dictation?{autoGainControl:false,noiseSuppression:false,echoCancellation:false}:true
 const stream=await navigator.mediaDevices.getUserMedia({audio}).catch(e=>{ctx.close();throw Error('마이크 사용 권한을 확인해 주세요.')})
 if(!control?.isConnected){stream.getTracks().forEach(t=>t.stop());ctx.close();return}
 const source=ctx.createMediaStreamSource(stream),proc=ctx.createScriptProcessor(4096,1,1),chunks=[]
 proc.onaudioprocess=e=>{const x=e.inputBuffer.getChannelData(0).slice();chunks.push(x);live?.chunk(x,ctx.sampleRate)}
 source.connect(proc);proc.connect(ctx.destination)
 const timeout=setTimeout(()=>stopMic?.(false),12000)
 stopMic=cancel=>{
  clearTimeout(timeout);stopMic=null;proc.disconnect();source.disconnect();stream.getTracks().forEach(t=>t.stop());ctx.close()
  if(cancel){live?.cancel();return}
  const raw=new Float32Array(chunks.length*4096)
  chunks.forEach((x,i)=>raw.set(x,i*4096))
  const stride=ctx.sampleRate/16000,pcm=new Int16Array(Math.min(192000,Math.floor(raw.length/stride)))
  for(let i=0;i<pcm.length;i++){
   let sum=0,n=0
   for(let j=Math.floor(i*stride);j<Math.floor((i+1)*stride);j++){sum+=raw[j];n++}
   pcm[i]=Math.max(-1,Math.min(1,sum/Math.max(n,1)))*32767
  }
  let binary='';for(const v of new Uint8Array(pcm.buffer))binary+=String.fromCharCode(v)
  done(btoa(binary)).catch(fail)
 }
}
function wireDemo(profile,refresh){
 const box=$('demo'),state=$('state'),out=$('output'),q=$('question'),mic=$('mic')
 const busy=v=>box.querySelectorAll('input,button,select').forEach(b=>b.disabled=v)
 function fail(e){busy(false);state.textContent='다시 시도';out.textContent=e.message;mic.classList.remove('rec')}
 function reset(){
  cleanup();state.textContent='질문 대기';q.value=''
  $('store').textContent=profile?profile.shop:config.examples[selected][0]
  out.textContent='안녕하세요. '+$('store').textContent+'입니다. 아래 주제를 누르거나 직접 질문해 보세요.'
  $('chips').replaceChildren()
  const rows=profile?profile.rules:config.examples[selected][1]
  for(const r of rows){
   const b=document.createElement('button');b.textContent=r[0];b.title=profile?r[0]:r[1]
   b.onclick=()=>{q.value=profile?r[0]+'에 대해 알려 주세요.':r[1];ask()}
   $('chips').append(b)
  }
  document.querySelectorAll('[data-kind]').forEach(b=>b.classList.toggle('active',b.dataset.kind===selected))
 }
 async function ask(){
  if(!q.value.trim()||q.disabled)return
  cleanup();busy(true);state.textContent='답변 준비 중';out.textContent='규정을 확인하고 목소리를 만들고 있어요. 첫 응답은 시간이 조금 걸릴 수 있습니다.'
  try{
   const r=await api('speak',{personal:!!profile,sector:selected,question:q.value.trim()})
   if(!box.isConnected)return
   out.textContent=r.answer
   const audio=player=new Audio('data:audio/wav;base64,'+r.audio),again=document.createElement('button')
   const play=()=>audio.play().catch(()=>state.textContent='재생을 눌러 주세요')
   again.textContent='▶ 재생';again.onclick=()=>{if(audio.paused)play();else audio.pause()};out.append(again)
   audio.onplaying=()=>{again.textContent='Ⅱ 정지';state.textContent='답변 중';box.classList.add('on')}
   audio.onpause=()=>{again.textContent='▶ 재생';state.textContent=r.topic;box.classList.remove('on')}
   if(profile)await refresh()
   if(box.isConnected)play()
  }catch(e){fail(e)}finally{busy(false)}
 }
 $('ask').onsubmit=e=>{e.preventDefault();ask()}
 mic.onclick=async()=>{
  if(stopMic){stopMic(false);return}
  cleanup();busy(true)
  try{
   await capture(async pcm=>{
    mic.disabled=true;mic.classList.remove('rec');state.textContent='인식 중'
    const r=await api('listen',{pcm,sector:profile?.sector||selected})
    if(!box.isConnected)return
    q.value=r.text;busy(false);await ask()
   },fail)
   if(stopMic){mic.disabled=false;mic.classList.add('rec');state.textContent='듣는 중';out.textContent='질문을 마치면 빨간 마이크를 눌러 주세요.'}
  }catch(e){fail(e)}
 }
 if(!profile){
  $('industry').onchange=e=>{selected=e.target.value;reset()}
  document.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{
   if(q.disabled)return
   selected=$('industry').value=b.dataset.kind;reset();box.scrollIntoView({block:'center'})
  })
 }
 reset()
}
function landing(){
 $('links').innerHTML='<a href="#industries">업종별 체험</a><a href="#about">서비스 소개</a><a href="#faq">자주 묻는 질문</a>'
 $('actions').innerHTML='<a href="/app">로그인</a><a class="btn primary" href="/app?join=1">무료 시작</a>'
 root.innerHTML=`<section class="hero"><div class="wrap grid2"><div>
 <span class="tag">사업자 무료 체험</span>
 <h1>우리 가게 AI 상담사,<br><em>직접 만들어 보세요.</em></h1>
 <p class="lead">가격표를 올리거나 매장 정보를 말해 주세요.<br>가입 후 바로 채팅과 음성으로 테스트할 수 있어요.</p>
 <div class="row cta"><a class="btn primary" href="/app?join=1">무료로 AI 상담사 만들기 ${svg('arrow')}</a><button id="hear">${svg('play')} 상담 들어보기</button></div>
 <small>회원가입 없이 음성 체험 · 결제 정보 불필요</small></div>
 ${demo()}</div></section>
 <section id="industries" class="wrap section"><h2>우리 업종에서는 어떻게 답할까요?</h2>
 <p class="lead">업종을 선택하고 평소 자주 받는 질문을 해보세요.</p>
 <div class="sectorList">${sectors.map(k=>'<button data-kind="'+k+'">'+svg(k)+'<span>'+k+'<small>'+config.examples[k][1].map(r=>r[0]).slice(0,2).join(' · ')+'</small></span></button>').join('')}</div></section>
 <div class="tint"><section class="wrap section" id="about"><h2>답변은 일관되게, 중요한 결정은 직접.</h2>
 <div class="features">${[['note','우리 가게 규정으로 안내','영업시간, 예약과 취소 기준을 등록하세요. 직접 정한 문구를 음성으로 확인할 수 있어요.'],['shield','권한 밖의 요청은 구분','등록한 기준에서 답을 찾기 어려우면 담당자 확인으로 남겨요. 환불이나 예약을 실행하지 않아요.'],['mic','통화 전에 먼저 테스트','목소리와 말하는 속도를 고르고 직접 질문하세요. 상담 기록에서 보완할 내용을 찾을 수 있어요.']].map(([i,t,d])=>'<article class="card">'+svg(i)+'<h3>'+t+'</h3><p>'+d+'</p></article>').join('')}</div></section></div>
 <section class="wrap section" id="faq"><h2>자주 묻는 질문</h2><br>
 ${[['지금 실제 전화를 받을 수 있나요?','현재는 브라우저에서 직접 AI와 대화하는 체험 단계입니다. 기존 번호 착신, 담당자 연결과 회선 비용은 도입 상담 시 확인합니다.'],['무료로 어디까지 쓸 수 있나요?','샘플 음성 체험과 무료 계정의 상담 자료 30개 등록, 채팅과 음성 테스트를 이용할 수 있어요. 전화 요금제는 아직 확정되지 않았어요.'],['AI가 대신 건 전화에도 대응하나요?','AI 대리인의 반복 요청에도 매장 기준으로 답하는 서비스를 준비하고 있어요. 체험에서 고객 대신 질문해 보세요.'],['음성은 어떻게 처리하나요?','마이크 음성은 로컬 서버에서 인식 후 음성 파일로 보관하지 않습니다. 로그인한 고객의 체험 질문과 답변은 30일간 저장됩니다.']].map(([t,d])=>'<details><summary>'+t+'</summary><p>'+d+'</p></details>').join('')}
 <div class="banner between"><div><h2>전화 연결이나 도입 상담이 필요하신가요?</h2></div><button data-apply>도입 상담 신청 ${svg('arrow')}</button></div>
 <footer class="between">© 콜하루　·　${esc(config.site.company)}　·　개인정보 문의 ${esc(config.site.contact)}<a href="/app?join=1">무료 체험 계정 만들기 →</a></footer></section>`
 document.querySelectorAll('[data-apply]').forEach(b=>b.onclick=applyForm)
 $('hear').onclick=()=>{$('demo').scrollIntoView({block:'center'});$('chips').firstChild?.click()}
 wireDemo()
}
window.addEventListener('pagehide',cleanup)
