'use strict'
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)]
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt()+';')
const form=$('.rg-form'),f=form.elements,sections=$$('[data-step]'),error=form.querySelector('.error')
const sectors=['미용실','네일아트','병원','음식점','숙박업','학원','여행사','주차장','CS 콜센터']
const days='월화수목금토일'
const voices=[['F1','여성 1','차분한 안내'],['F2','여성 2','밝은 응대'],['M1','남성 1','편안한 응대']]
let step=0,greetingEdited=false

const pick=(type,name,value,label,checked)=>`<label class="rg-pick"><input type="${type}" name="${name}" value="${value}" ${checked?'checked':''}><span>${label}</span></label>`
$('.rg-sectors').innerHTML=sectors.map((s,i)=>pick('radio','sector',s,s,!i)).join('')
$('.rg-days').innerHTML=[...days].map(d=>pick('checkbox','closed',d,d)).join('')
$('.rg-voices').innerHTML=voices.map(([v,name,copy],i)=>pick('radio','voice',v,name+'<small>'+copy+'</small>',!i)).join('')

const time=t=>{const [h,m]=t.split(':').map(Number);return (h<12?'오전 ':'오후 ')+(h%12||12)+'시'+(m?' '+m+'분':'')}
const closed=()=>$$('[name=closed]:checked').map(x=>x.value)
const sentence=t=>/[.!?]$/.test(t)?t:t+'.'
function rules(){
 const list=[['영업시간',`${time(f.open.value||'10:00')}부터 ${f.close.value<f.open.value?'다음 날 ':''}${time(f.close.value||'20:00')}까지 영업합니다.`,'몇 시까지 하나요?']]
 list.push(['휴무일',closed().length?`매주 ${closed().map(d=>d+'요일').join(', ')}은 쉽니다.`:'정기 휴무일 없이 영업합니다.','쉬는 날이 언제예요?'])
 if(f.address.value.trim())list.push(['위치',sentence(f.address.value.trim()),'위치가 어디예요?'])
 if(f.parking.value.trim())list.push(['주차',sentence(f.parking.value.trim()),'주차되나요?'])
 if(f.price.value.trim())list.push(['가격',sentence(f.price.value.trim()),'가격이 어떻게 되나요?'])
 return list
}
function preview(){
 if(!greetingEdited)f.first.value=`안녕하세요. ${f.shop.value.trim()||'우리 가게'}입니다. 무엇을 도와드릴까요?`
 $('#pvSector').textContent=f.sector.value
 $('.rg-chat').innerHTML=`<p>${esc(f.first.value)}</p>`+rules().map(r=>`<p class="me">${r[2]}</p><p>${esc(r[1])}</p>`).join('')
}
function draw(){
 sections.forEach((s,i)=>s.hidden=i!==step)
 $('.rg-steps').innerHTML=sections.map((s,i)=>`<li class="${i<step?'done':''}" ${i===step?'aria-current="step"':''}><b>${i<step?'✓':i+1}</b>${s.dataset.step}</li>`).join('')
 $('.rg-back').hidden=!step
 form.querySelector('[type=submit]').textContent=step===sections.length-1?'등록 완료':'다음'
 error.textContent=''
 preview()
}
function problem(){
 const labels={owner:'대표자 이름을 입력해 주세요.',mobile:'휴대폰 번호를 확인해 주세요.',login:'아이디는 영문·숫자 4자 이상으로 입력해 주세요.',
  password:'비밀번호는 8자 이상이어야 합니다.',again:'비밀번호가 서로 다릅니다.',terms:'필수 약관에 동의해 주세요.',privacy:'필수 약관에 동의해 주세요.',
  shop:'상호명을 입력해 주세요.',tel:'매장 전화번호를 확인해 주세요.',address:'주소를 입력해 주세요.',open:'영업시간을 확인해 주세요.',close:'영업시간을 확인해 주세요.',first:'첫인사를 입력해 주세요.'}
 const digits=el=>el.value.replace(/\D/g,'')
 const bad=[...sections[step].querySelectorAll('[name]')].filter(el=>{
  const wrong=!el.checkValidity()||(el.required&&el.type!=='checkbox'&&!el.value.trim())
   ||(el.name==='mobile'&&!/^010\d{8}$/.test(digits(el)))||(el.name==='tel'&&!/^0\d{7,10}$/.test(digits(el)))
   ||(el.name==='again'&&el.value!==f.password.value)||(el.name==='close'&&el.value===f.open.value)
  el.setAttribute('aria-invalid',wrong)
  return wrong
 })
 if(bad.length){error.textContent=labels[bad[0].name]||'입력 내용을 확인해 주세요.';bad[0].focus()}
 return bad.length
}
async function post(path,body){
 const res=await fetch('/api/'+path,{method:'POST',headers:{'X-Answerly':'1','Content-Type':'application/json'},body:JSON.stringify(body)})
 const data=await res.json()
 if(!res.ok)throw Error(data.detail||'등록하지 못했습니다.')
 return data
}
async function finish(){
 const values={shop:f.shop.value.trim(),sector:f.sector.value,voice:f.voice.value,first:f.first.value.trim(),last:'이용해 주셔서 감사합니다.'}
 // The mockup only needs the shop. Account details never leave this page.
 await post('join',{shop:values.shop,sector:values.sector})
 const now=await post('shop',{action:'load'})
 await post('shop',{action:'save',account:now.account,revision:now.revision,values,rules:rules().map(([topic,answer,question])=>({topic,answer,question}))})
 document.querySelector('main').innerHTML=`<section class="card rg-done"><svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="24" fill="#dcf2ff"/><path d="m14 25 7 7 14-15" fill="none" stroke="#0f6ca2" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>
 <div><h1 tabindex="-1">${esc(values.shop)} 등록이 끝났어요</h1><p class="sub">이제 손님처럼 질문해 보고 답변을 다듬어 보세요.</p></div>
 <dl><dt>업종</dt><dd>${esc(values.sector)}</dd><dt>영업시간</dt><dd>${time(f.open.value)} ~ ${time(f.close.value)}</dd><dt>휴무일</dt><dd>${closed().map(d=>d+'요일').join(', ')||'없음'}</dd><dt>전화번호</dt><dd>${esc(f.tel.value)}</dd><dt>목소리</dt><dd>${voices.find(v=>v[0]===values.voice)[1]}</dd></dl>
 <div class="row"><a class="btn" href="/app">내 가게로 이동</a><a class="btn primary" href="/app#test">상담 테스트하기</a></div></section>`
 document.querySelector('.rg-done h1').focus()
 scrollTo(0,0)
}
form.onsubmit=async e=>{
 e.preventDefault()
 if(problem())return
 if(step<sections.length-1){step++;draw();scrollTo(0,0);sections[step].querySelector('input').focus();return}
 const button=form.querySelector('[type=submit]')
 button.disabled=true
 try{await finish()}catch(x){error.textContent=x.message;button.disabled=false}
}
$('.rg-back').onclick=()=>{step--;draw()}
const terms=()=>$$('.rg-terms [name]')
form.oninput=e=>{
 const el=e.target
 if(el.id==='all')terms().forEach(x=>x.checked=el.checked)
 else if(el.closest('.rg-terms'))$('#all').checked=terms().every(x=>x.checked)
 if(el.name==='first')greetingEdited=true
 if('phone' in el.dataset){
  const n=el.value.replace(/\D/g,'').slice(0,11),a=n.startsWith('02')?2:3
  el.value=n.length<=a?n:n.length<=a+4?n.slice(0,a)+'-'+n.slice(a):n.slice(0,a)+'-'+n.slice(a,-4)+'-'+n.slice(-4)
 }
 error.textContent=''
 el.removeAttribute('aria-invalid')
 preview()
}
draw()
