// Used by the real portal only. No phone number from this form is accepted as a claim target.
function directory(input, results, button, status){
 let revision=0
 input.addEventListener('input',()=>{
  revision++
  results.replaceChildren()
  status.textContent=''
  button.disabled=false
 })
 input.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing){e.preventDefault();button.click()}
 })
 button.onclick=async()=>{
  const query=input.value.trim(),now=++revision
  if(query.replace(/\s/g,'').length<2){status.textContent='매장명 또는 주소를 두 글자 이상 입력해 주세요.';input.focus();return}
  button.disabled=true
  results.replaceChildren()
  status.textContent='기존 매장을 찾고 있습니다…'
  try{
   const data=await post({action:'search',query})
   if(now!==revision||!input.isConnected)return
   const places=data.results
   if(!box.querySelector('.pickShop'))box.querySelector('#shopCount').textContent=''
   status.textContent=(places.length?'검색된 매장 '+places.length+'곳':data.maps?'검색 결과가 없습니다. 주소나 지점명으로 다시 찾아보세요.':'콜하루에 공개된 매장 중 검색 결과가 없습니다.')+(data.warning?' '+data.warning:'')
   results.innerHTML=places.map((s,i)=>`<article class="place">
     <small>${esc(s.source)}</small>
     <b>${esc(s.shop)}</b><p>${esc(s.address)}</p>
     ${s.channel?`<p>대표번호 ${esc(s.masked)} · ${s.channel==='voice'?'음성전화':'문자'} 인증</p>
       <button type="button" data-claim="${i}">이 매장 연결하기</button>`:
       `<strong>${s.taken?'이미 연결된 매장':'인증 가능한 대표번호가 없습니다'}</strong>`}
    </article>`).join('')
   results.querySelectorAll('[data-claim]').forEach(b=>b.onclick=()=>claimPlace(places[Number(b.dataset.claim)],query))
  }catch(e){if(now===revision)status.textContent=e.message}
  finally{if(now===revision)button.disabled=false}
 }
}

function claimPlace(place,query){
 const voice=place.channel==='voice',external=place.source==='카카오맵'
 document.title='대표번호 인증 | 콜하루'
 box.innerHTML=`<h1>대표번호 인증</h1>
 <p class="sub">매장과 주소가 맞는지 확인해 주세요.</p>
 <div class="place selected"><small>${esc(place.source)}</small><b>${esc(place.shop)}</b><p>${esc(place.address)}</p></div>
 <form>
 ${external?'<label>매장 업종<select name="sector" required><option value="">업종을 선택해 주세요</option>'+kinds.map(k=>'<option>'+esc(k)+'</option>').join('')+'</select></label>':''}
 <p class="claimHint">등록된 대표번호 <b>${esc(place.masked)}</b>로 ${voice?'인증 전화가 걸려 옵니다. 전화를 받고 안내하는 여섯 자리를 입력하세요.':'인증 문자를 보냅니다. 문자에 적힌 여섯 자리를 입력하세요.'}</p>
 <button id="sendClaim" type="button">${voice?'인증 전화 받기':'인증 문자 받기'}</button>
 <p id="claimStatus" role="status"></p>
 <label>인증번호<input id="claimCode" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" placeholder="숫자 6자리" disabled required></label>
 <div class="error" role="alert"></div>
 <button class="primary" id="confirmClaim" disabled>인증하고 매장 연결</button>
 <button id="cancelClaim" type="button">다른 매장 찾기</button></form>`
 const form=box.querySelector('form'),send=form.querySelector('#sendClaim'),code=form.querySelector('#claimCode')
 const confirm=form.querySelector('#confirmClaim'),status=form.querySelector('#claimStatus'),error=form.querySelector('.error')
 const selected={ref:place.ref,query}
 let ticket='',timer,submitting=false
 form.querySelector('#cancelClaim').onclick=()=>{clearInterval(timer);welcome();box.querySelector('#searchDirectory').click()}
 code.oninput=()=>{code.value=digits(code);error.textContent=''}
 send.onclick=async()=>{
  if(external&&!form.elements.sector.reportValidity())return
  clearInterval(timer)
  code.disabled=confirm.disabled=send.disabled=true
  code.value=error.textContent=''
  status.textContent='요청하고 있습니다…'
  try{
   const start=Date.now(),answer=await post({action:'challenge',...selected})
   if(!form.isConnected)return
   ticket=answer.ticket
   code.disabled=confirm.disabled=false
   code.focus()
   function tick(){
    if(!form.isConnected){clearInterval(timer);return}
    const elapsed=Math.floor((Date.now()-start)/1000),left=answer.valid-elapsed
    send.disabled=submitting||elapsed<answer.wait
    send.textContent=elapsed<answer.wait?'다시 받기 ('+(answer.wait-elapsed)+'초)':'인증번호 다시 받기'
    status.textContent=(voice?'인증 전화를 요청했습니다.':'인증 문자를 보냈습니다.')+' 남은 시간 '+Math.floor(left/60)+'분 '+left%60+'초'
    if(left<=0){clearInterval(timer);code.disabled=confirm.disabled=true;status.textContent='인증 시간이 지났습니다. 다시 받아 주세요.'}
   }
   timer=setInterval(tick,1000);tick()
  }catch(e){error.textContent=e.message;status.textContent='';send.disabled=false}
 }
 form.onsubmit=async e=>{
  e.preventDefault()
  if(confirm.disabled||!ticket)return
  submitting=confirm.disabled=send.disabled=true
  form.querySelector('#cancelClaim').disabled=true
  try{
   await post({action:'confirm',...selected,ticket,code:code.value,sector:form.elements.sector?.value})
   clearInterval(timer)
   enterApp()
  }catch(e){submitting=false;error.textContent=e.message;confirm.disabled=code.disabled;form.querySelector('#cancelClaim').disabled=false}
 }
 scrollTo(0,0)
}

function publishListing(){
 const listing=signed.listing
 document.title='매장 연결 설정 | 콜하루'
 box.innerHTML=`<h1>매장 연결 설정</h1><p class="sub"><b>${esc(shopOf(signed))}</b> · ${listing.number?'매장 검색에 공개 중입니다.':'기존 아이디 매장을 휴대폰 계정으로 옮길 수 있습니다.'}</p>
 <form><label>공개할 매장 주소<input name="address" maxlength="160" required value="${esc(listing.address)}"></label>
 <label>매장 대표번호<input type="tel" name="number" required maxlength="20" placeholder="02-123-4567" value="${esc(listing.number)}"></label>
 <label>현재 아이디 비밀번호<input type="password" name="password" required autocomplete="current-password"></label>
 <p class="claimHint">연결하려는 점주는 별도 브라우저나 로그아웃 후 휴대폰 계정으로 매장을 찾으세요. 인증하면 기존 매장 데이터가 해당 계정으로 연결되고 이 아이디의 로그인 권한은 종료됩니다.</p>
 <label class="check"><input type="checkbox" name="consent" required>매장명, 주소, 대표번호 끝 네 자리 공개와 대표번호 인증 후 관리 권한 이전에 동의합니다.</label>
 <div class="error" role="alert"></div>
 <button class="primary" type="submit">${listing.number?'공개 정보 수정':'매장 검색에 공개하기'}</button>
 ${listing.number?'<button type="button" id="withdraw">연결 허용 철회</button>':''}
 <a href="/app" class="foot">내 매장으로 돌아가기</a></form>`
 const f=box.querySelector('form'),error=f.querySelector('.error')
 async function save(action){
  if(!f.elements.password.reportValidity())return
  f.querySelectorAll('button').forEach(b=>b.disabled=true)
  try{
   await post({action,password:f.elements.password.value,number:f.elements.number.value,address:f.elements.address.value,consent:f.elements.consent.checked})
   signed=await post({action:'shops'})
   publishListing()
   scrollTo(0,0)
  }catch(e){error.textContent=e.message;f.querySelectorAll('button').forEach(b=>b.disabled=false)}
 }
 f.onsubmit=e=>{e.preventDefault();save('publish')}
 if(listing.number)f.querySelector('#withdraw').onclick=()=>save('withdraw')
}
