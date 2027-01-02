import {types,inputs,selection} from './store_industry.js'
// Contact details stay in this form and never go through the chat transcript.
export function intake(host, result, post, done, ui){
 const B=ui?.B||((s)=>s)
 const b=result.booking, manual=b.mode==='naver_manual'
 const dining=b.template==='음식점'
 const [serviceTitle,resource]=types[b.template||'일반']
 host.innerHTML=`<form class="si-form" autocomplete="off">
  ${inputs(b,b,true)}<div class="si-pair"><label>${ui?B('서비스'):serviceTitle}<select name="serviceId"></select></label>
  <label ${dining?'hidden':''}>${ui?B('담당자'):resource}<select name="staffId"></select></label></div>
  <div class="si-pair"><label>${B('방문일')}<input required type="date" name="date"></label>
  <label>${ui?B('시간 선택'):manual?'희망 시간':'가능한 시간'}${manual?'<input type="time" name="time" required>':'<select name="time" required></select>'}</label></div>
  <small role="status"></small>
  <div class="si-pair"><label>${B('예약자 이름')}<input name="customerName" required maxlength="80"></label>
  <label>${ui?ui.contactLabel():'연락처'}<input name="phone" type="tel" required maxlength="32" placeholder="010-0000-0000"></label></div>
  <small>${ui?B('한국 시간 기준')+' · '+B('이름과 연락처는 예약 관리에 사용됩니다.'):'한국 시간 기준입니다. 이름과 연락처는 예약 관리에 사용됩니다. 채팅에는 입력하지 마세요.'}</small>
  <button class="primary">${B('예약 내용 확인')}</button>
 </form><section class="si-form" hidden><strong></strong><p></p>
 <div class="si-pair"><button type="button">${B('수정')}</button><button class="primary" type="button">최종 접수</button></div></section>
 <div role="alert"></div>`
 const form=host.querySelector('form'), review=form.nextElementSibling, error=review.nextElementSibling
 const {serviceId,staffId,date,time}=form.elements, note=form.querySelector('small')
 const [edit,confirm]=review.querySelectorAll('button')
 if(ui){
  ui.validateBooking(form)
  for(const label of form.querySelectorAll('.sb-field')){
   const node=label.firstChild
   if(node.nodeType===3)node.textContent=B(node.textContent.trim())
  }
  for(const o of form.querySelectorAll('[name=option] option')){
   o.value=o.value
   o.textContent=B(o.value||'선택')+(o.textContent.match(/ \(\+\d+/)?.[0]?.replace(' (+',' +')||'')
  }
 }
 if(b.naverUrl){
  const link=document.createElement('a')
  link.href=b.naverUrl;link.rel='noopener noreferrer';link.target='_blank';link.textContent=ui?'Naver ↗':'네이버 예약 열기 ↗'
  form.prepend(link)
 }
 function fill(select,rows,value,placeholder){
  select.replaceChildren(new Option(ui?B('선택'):placeholder,''))
  for(const r of rows)select.add(new Option(B(r.name),r.id))
  select.value=rows.some(r=>r.id===value)?value:rows.length===1?rows[0].id:''
  select.required=!manual
  if(ui&&!manual&&select===staffId&&!dining)select.parentElement.hidden=rows.length===1
 }
 fill(serviceId,b.services,b.serviceId,manual?'미지정':serviceTitle+' 선택')
 function people(preferred){
  fill(staffId,b.staff.filter(s=>manual||s.serviceIds.includes(serviceId.value)),preferred,manual?'미지정':resource+' 선택')
  if(dining){staffId.required=false;staffId.value=''}
 }
 people(b.staffId)
 date.min=b.today;date.value=b.date
 let sequence=0
 async function slots(){
  if(manual){time.value=b.time;return}
  const seq=++sequence
  error.textContent=''
  time.replaceChildren(new Option(B('시간 선택'),''))
  note.textContent=ui?'':dining?'인원과 날짜를 선택해 주세요.':serviceTitle+' 및 '+resource+', 날짜와 옵션을 선택해 주세요.'
  if(!date.value||!serviceId.value||(!dining&&!staffId.value)||form.elements.partySize?.matches(':invalid')||form.elements.option?.matches(':invalid'))return
  note.textContent=ui?B('잠시만 기다려 주세요.'):'가능한 시간을 확인하고 있습니다.'
  try{
   const r=await post({action:'slots',...selection(form.elements),serviceId:serviceId.value,staffId:staffId.value,date:date.value})
   if(seq!==sequence)return
   for(const t of r.slots){
    const label=new Date((t+32400)*1000).toISOString().slice(11,16)
    time.add(new Option(label,String(t),false,label===b.time))
   }
   note.textContent=ui?(r.slots.length?'':B('다른 날짜를 선택해 주세요.')):!r.slots.length?'이날은 가능한 시간이 없어요. 다른 날짜를 선택해 주세요.':
    b.time&&!time.value?'요청하신 시간은 예약할 수 없어요. 다른 시간을 선택해 주세요.':''
  }catch(e){if(seq===sequence)note.textContent=e.message}
 }
 for(const control of [form.elements.partySize,form.elements.option])if(control&&!manual)control.oninput=slots
 serviceId.onchange=()=>{people(staffId.value);if(!manual)slots()}
 if(!manual)staffId.onchange=date.onchange=slots
 slots()
 edit.onclick=()=>{review.hidden=true;form.hidden=false;error.textContent='';if(!manual)slots()}
 form.onsubmit=async e=>{
  e.preventDefault()
  const fields=Object.fromEntries(new FormData(form))
  const data={...selection(form.elements),serviceId:fields.serviceId||null,staffId:fields.staffId||null,customerName:fields.customerName,
   phone:fields.phone,startAt:manual?Date.parse(fields.date+'T'+fields.time+'+09:00')/1000:Number(fields.time)}
  form.inert=true;error.textContent=''
  try{
   const r=await post({...data,action:'prepare'})
   review.querySelector('strong').textContent=ui?[
    ui.when(data.startAt),B('한국 시간 기준'),serviceId.value&&serviceId.selectedOptions[0]?.textContent,
    staffId.value&&staffId.selectedOptions[0]?.textContent!==B('기본')&&staffId.selectedOptions[0]?.textContent,data.option&&B(data.option),
    data.partySize&&B('방문 인원')+' '+data.partySize,data.customerName.trim().slice(0,1)+'***',
    data.phone.includes('@')?data.phone.trim().slice(0,1)+'***@***':'••••'+data.phone.slice(-4)
   ].filter(Boolean).join(' · '):r.summary
   review.querySelector('p').textContent=ui?(b.mode==='auto'?'':B('승인 대기')):manual?'네이버 일정 확인을 요청할까요?':b.mode==='auto'?'이 시간으로 바로 예약을 확정할까요?':'사장님에게 예약 승인을 요청할까요?'
   confirm.textContent=ui?(b.mode==='auto'?B('확정하기'):ui.t('submit')):b.mode==='auto'?'예약 확정':'최종 접수'
   form.hidden=true;review.hidden=false;confirm.focus()
   confirm.onclick=async()=>{
    review.inert=true;error.textContent=''
    try{
     const saved=await post({...data,action:'confirm',confirmed:true,requestKey:r.requestKey})
     host.replaceChildren(document.createTextNode(ui?B(saved.status==='confirmed'?'예약 확정':'승인 대기'):saved.answer))
     done?.(data.startAt,saved.status)
    }catch(e){error.textContent=e.message}finally{review.inert=false}
   }
  }catch(e){error.textContent=e.message}finally{form.inert=false}
 }
}

export function testIntake(panel,post,done){
 panel.innerHTML=`<form class="si-form"><small>마지막에 접수하면 예약 관리에 등록됩니다. 가상 이름과 번호를 사용하세요.</small>
 <label>고객의 질문<input required maxlength="160" placeholder="내일 오후 3시 예약하고 싶어요"></label>
 <button class="primary">AI 상담 시작</button></form><p aria-live="polite"></p><div></div>`
 const form=panel.querySelector('form'),answer=panel.querySelector('p'),host=panel.lastElementChild
 form.onsubmit=async e=>{
  e.preventDefault()
  form.inert=true
  try{
   const r=await post({action:'start',question:form.querySelector('input').value})
   answer.textContent=r.answer
   if(!r.booking)return
   form.hidden=true
   intake(host,r,data=>post({...data,conversation:r.conversation}),(...args)=>{
    answer.textContent='';done(...args)
   })
  }catch(e){answer.textContent=e.message}finally{form.inert=false}
 }
}

// Development only. Uses the same turn handler as an accepted telephone connection.
export function testPhone(panel,post,done){
 panel.innerHTML=`<section class="si-form">
 <small>실제 전화는 걸리지 않습니다. 1번으로 접수하면 예약 관리에 등록됩니다. 가상 번호만 사용하세요.</small>
 <strong role="status">어떤 예약을 도와드릴까요?</strong>
 <form class="si-form"><label>고객 발화<input required maxlength="160" placeholder="내일 오후 3시 예약해 주세요"></label>
 <div class="si-pair"><button type="button">마이크</button><button class="primary">말하기</button></div>
 <small>마이크 음성은 인식 서버로 전송됩니다. 글자로도 테스트할 수 있습니다.</small></form>
 <form class="si-form" hidden><label>전화 키패드<input type="tel" inputmode="numeric" required pattern="0[0-9]{8,10}" maxlength="11" placeholder="01000000000" autocomplete="off"></label>
 <button class="primary"># 번호 입력 완료</button></form>
 <div hidden><button class="primary">1 · 접수</button> <button>2 · 취소</button></div>
 <div role="alert"></div></section>`
 const box=panel.firstElementChild,[voice,phone]=box.querySelectorAll('form')
 const review=phone.nextElementSibling,msg=box.querySelector('strong'),error=box.lastElementChild
 const mic=voice.querySelector('button'),field=voice.querySelector('input')
 let call='',turn=1
 async function send(data){
  if(box.inert)return
  box.inert=true
  error.textContent=''
  try{
   const r=await post({call,turn,...data})
   if(!box.isConnected)return
   call=r.call;turn++
   msg.textContent=r.answer
   const end=['done','cancel','handoff'].includes(r.step)
   voice.hidden=end||['phone','review'].includes(r.step)
   phone.hidden=r.step!=='phone'
   review.hidden=r.step!=='review'
   voice.reset();phone.reset()
   if(end)done(r.startAt,r.status)
  }catch(e){error.textContent=e.message}finally{box.inert=false}
 }
 voice.onsubmit=e=>{e.preventDefault();send({text:field.value})}
 phone.onsubmit=e=>{e.preventDefault();send({keys:phone.querySelector('input').value+'#'})}
 review.firstElementChild.onclick=()=>send({keys:'1'})
 review.lastElementChild.onclick=()=>send({keys:'2'})
 const fail=e=>{mic.textContent='마이크';error.textContent=e.message;voice.inert=false}
 mic.onclick=()=>{
  if(stopMic){stopMic(false);return}
  capture(async pcm=>{
   mic.textContent='마이크';voice.inert=true
   try{
    const r=await api('listen',{pcm,sector:me.profile.sector,personal:true,dictating:true})
    if(box.isConnected)field.value=r.text
   }catch(e){fail(e)}finally{voice.inert=false}
  },fail,mic,true).then(()=>{mic.textContent='녹음 중지'}).catch(fail)
 }
 panel.closest('dialog').addEventListener('close',()=>{
  stopMic?.(true)
  if(call)post({call,turn:1,hangup:true}).catch(()=>{})
 },{once:true})
}
