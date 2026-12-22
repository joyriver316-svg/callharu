import {voiceController} from './advisor_voice.js'

import {watchPanel} from './management_watch.js'

export function assistantPanel(){
 const panel=document.createElement('section')
 panel.className='card bizChat'
 panel.innerHTML=`<div class="between"><h3>AI 경영 비서</h3><div class="bizVoiceTools"><button type="button" class="talkMode" aria-pressed="false">음성 대화</button><button type="button" class="talkStop" hidden>읽기 중지</button><button type="button" class="bizClear">대화 지우기</button></div></div>
 <button type="button" class="bizPast" hidden aria-expanded="false"></button>
 <div class="bizLog" role="log" aria-label="경영 질문과 답변"></div>
 <div class="bizChips"></div>
 <form class="bizAsk">
 <input aria-label="경영 질문" required maxlength="300" autocomplete="off" placeholder="예를 들어 이번 달 영업이익은 왜 변했어?">
 <button type="button" class="bizMic">음성 입력</button><button class="bizSend">질문하기</button>
 </form>
 <div class="bizNote" role="status"></div>
 <details><summary>광고비 계산 조건</summary>
 <label>유료 1곳 획득 단가 (원) <input class="bizCpa" type="number" min="1" max="999999999" placeholder="목표에 저장한 단가"></label>
 <small>입력값은 이 화면에서만 적용됩니다. 광고비와 실적은 변경하지 않습니다. <a href="/leads#goals">목표와 원가 설정 ↗</a></small></details>`
 const get=s=>panel.querySelector(s)
 const form=get('form'),q=get('input'),rec=get('.bizMic'),send=get('.bizSend')
 const log=get('.bizLog'),note=get('.bizNote'),chips=get('.bizChips'),cpa=get('.bizCpa')
 const past=get('.bizPast')
 past.onclick=()=>{
  const open=log.classList.toggle('expanded')
  past.setAttribute('aria-expanded',String(open))
  past.textContent=open?'이전 대화 접기':'이전 대화 '+(log.children.length-1)+'건 보기'
  log.scrollTop=0
 }
 const starters=['매출과 영업이익이 왜 변했어?','광고비 100만 원 더 쓰면?','어떻게 개선할까?','개선 업무 성과는?','매출 회복 방법 추천해 줘','예상 매출 회복액은?']
 let context={},busy=false,listening=false
 const voice=voiceController(panel,()=>form.requestSubmit(),()=>busy||listening)
 const watcher=watchPanel(panel,voice,item=>{context={risk:item.kind,month:item.month}})
 panel.querySelector('.between').after(watcher)
 function suggest(items){
  chips.replaceChildren(...items.map(t=>{
   const b=document.createElement('button')
   b.type='button'
   b.textContent=t
   b.onclick=()=>{if(!busy){q.value=t;form.requestSubmit()}}
   return b
  }))
 }
 function lock(value){
  busy=value
  panel.querySelectorAll('button:not(.talkStop),input').forEach(b=>b.disabled=value)
  if(voice.active())get('.talkMode').disabled=false
 }
 function reset(){
  voice.reset()
  context={}
  q.value=''
  log.replaceChildren()
  past.hidden=true
  log.classList.remove('expanded')
  note.textContent=voice.active()?'마이크 켜짐 · 이어서 말씀하세요.':'음성 대화를 켜면 답변 중에도 질문할 수 있습니다. 이어폰을 권장합니다.'
  suggest(starters)
 }
 reset()
 get('.bizClear').onclick=reset
 function fail(e){
  listening=false
  rec.textContent='음성 입력'
  lock(false)
  note.textContent=e.message
 }
 rec.onclick=async()=>{
  if(listening){stopMic?.(false);return}
  if(busy||stopMic)return
  voice.cut()
  lock(true)
  try{
   await capture(async pcm=>{
    listening=false
    rec.disabled=true
    rec.textContent='음성 입력'
    note.textContent='질문 인식 중…'
    if(!panel.isConnected)return
    const data=await api('advisor',{pcm})
    q.value=data.text
    note.textContent=(data.amount?'인식 금액 '+data.amount.toLocaleString('ko-KR')+'원 · ':'')+'인식 내용을 확인하고 질문하기를 눌러주세요.'
    lock(false);q.focus()
   },fail,rec)
   listening=true
   rec.disabled=false
   rec.textContent='녹음 끝내기'
   note.textContent='듣고 있습니다. 최대 12초까지 말씀하세요.'
  }catch(e){fail(e)}
 }
 form.onsubmit=async e=>{
  e.preventDefault()
  if(busy||!q.value.trim())return
  if(!cpa.validity.valid){panel.querySelector(':scope > details').open=true;cpa.reportValidity();return}
  voice.cut()
  const auto=voice.active()
  lock(true)
  try{
   const question=q.value.trim()
   note.textContent='질문을 분석하고 있습니다.'
   const a=await api('advisor',{question,context,cpa:cpa.value?cpa.valueAsNumber:null})
   context=a.context
   const row=document.createElement('article')
   row.innerHTML=`<div class="bizQ">${esc(question)}</div>
    <div class="bizA"><small>${esc(a.month)} · 경영 비서</small><button type="button" class="talkRead">▶ 답변 듣기</button><div>${esc(a.text)}</div>
    ${a.details.length?'<details><summary>계산 근거</summary>'+a.details.map(t=>'<div>'+esc(t)+'</div>').join('')+'</details>':''}</div>`
   row.querySelector('.talkRead').onclick=()=>voice.speak(a.text)
   log.append(row)
   if(log.children.length>20)log.firstElementChild.remove()
   log.classList.remove('expanded')
   past.hidden=log.children.length<2
   past.setAttribute('aria-expanded','false')
   past.textContent='이전 대화 '+(log.children.length-1)+'건 보기'
   log.scrollTop=0
   q.value=''
   suggest(a.follow.filter(t=>t.replaceAll(' ','')!==question.replaceAll(' ','')))
   if(a.text.includes('획득 단가를 입력')){
    panel.querySelector(':scope > details').open=true
    q.value=question
   }
   note.textContent='후속 질문은 직전 주제와 기준 월을 이어갑니다.'
   lock(false)
   if(auto&&voice.active()&&panel.isConnected&&!panel.hidden)voice.speak(a.text)
  }catch(e){fail(e)}
 }
 return panel
}
