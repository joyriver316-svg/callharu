'use strict'
window.talkMemory=(()=>{
  if(!window.guestBookings)return
  const read=key=>{try{return localStorage.getItem(key)}catch{return null}}
  function save(key,value){
    try{
      if(value)localStorage.setItem(key,value)
      else localStorage.removeItem(key)
    }catch{note('이 기기에 상담을 저장하거나 삭제할 수 없습니다.')}
  }
  function button(text,click,secondary=false){
    const b=document.createElement('button')
    b.type='button'
    b.textContent=text
    if(secondary)b.className='mutedButton'
    b.onclick=click
    return b
  }
  function verify(box,api,fields,success,back){
    box.innerHTML=`<form class="realForm">
      <small>${lang?(fields.memory?B('다시 인증해 주세요.'):B('기억 안내')):fields.memory?'상담을 기억할 때 사용한 휴대폰 번호로 인증해 주세요.':'이 기기에 최근 문의 주제 두 개와 상담일, 휴대폰 끝 두 자리를 암호화해 기억합니다. 대화 원문은 저장하지 않으며 180일간 미사용 시 만료됩니다. 공용 기기에서는 사용하지 마세요.'}</small>
      <label>${B('한국 휴대폰 번호')}<input required type="tel" autocomplete="tel" name="phone" maxlength="18" placeholder="010-1234-5678"></label>
      <small role="status"></small>
      <label hidden>${B('인증번호 6자리')}<input required disabled name="otp" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}"></label>
      <button type="submit">${B('인증번호 받기')}</button><div role="alert"></div></form>`
    const form=box.firstElementChild,{phone,otp}=form.elements
    const submit=form.querySelector('button'),error=form.querySelector('[role=alert]')
    const retry=button(B('연락처 변경 · 재전송'),()=>verify(box,api,fields,success,back),true)
    retry.hidden=true
    form.append(retry,button(t('back'),back,true))
    form.onsubmit=async e=>{
      e.preventDefault()
      if(form.inert)return
      form.inert=true
      error.textContent=''
      try{
        if(otp.disabled){
          const r=await api('send',{phone:phone.value})
          phone.readOnly=true
          otp.parentElement.hidden=otp.disabled=retry.hidden=false
          form.querySelector('[role=status]').textContent=r.code?B('개발용 인증번호')+' '+r.code:B('3분 안에 인증번호를 입력하세요.')
          submit.textContent=lang?B(fields.memory?'이전 상담':'상담 기억하기'):fields.memory?'이전 상담 확인':'동의하고 기억하기'
          form.inert=false
          otp.focus()
        }else{
          const result=await api('verify',{...fields,phone:phone.value,otp:otp.value})
          if(form.isConnected)success(result)
        }
      }catch(e){error.textContent=bookingError(e,otp.disabled?'send':'verify')}finally{form.inert=false}
    }
  }
  function open(s,begin){
    const shop=callharuPhone?.sample(s)
    if(!shop?.demo||s.cat==='clinic'||session)return begin()
    const key='callharu.memory.v1.'+shop.code
    const api=(op,fields)=>callharuPhone.post('memory',{code:shop.code,op,...fields})
    const prior=read(key)
    const topicsText=result=>result.topics.map(k=>k==='영업시간'?t('hours'):k==='위치'?t('address'):B(k)).join(' → ')
    function launch(token=null,summary=null){
      begin()
      if(!session)return
      const active=session,box=document.createElement('div')
      box.className='realForm memoryBox'
      sheet.querySelector('.modal-body').append(box)
      let stored=token?prior:null,topics=[],test=summary?.test
      function menu(){
        box.replaceChildren()
        if(token){
          if(test&&!lang)box.append(button('개발용 · 30일 뒤 재방문 테스트',async()=>{
            try{
              const before=stored
              const result=await api('simulate',{memory:token})
              if(session!==active||before!==stored||read(key)!==before)return
              save(key,result.memory)
              closePopup()
              open(s,begin)
            }catch(e){note(e.message)}
          },true))
          box.append(button(lang?B('기억 삭제'):'이 기기에서 상담 기억 삭제',()=>{
            save(key,null)
            token=stored=null
            topics=[]
            if(box.previousElementSibling?.classList.contains('memoryHint'))box.previousElementSibling.remove()
            menu()
          },true))
        }else{
          box.append(button(lang?B('상담 기억하기'):'이 기기에서 상담 기억하기',()=>{
            verify(box,api,{topics},result=>{
              save(key,result.memory)
              test=result.test
              if(read(key)===result.memory)stored=token=result.memory
              menu()
            },menu)
          },true))
        }
      }
      if(summary?.topics.length){
        const hint=document.createElement('small')
        hint.className='memoryHint'
        hint.textContent=lang?B('이전 상담')+' · '+topicsText(summary):'이전 상담 · '+summary.topics.join(' → ')+'  ·  “다시 알려줘”라고 하시면 마지막 주제를 안내해 드려요.'
        box.before(hint)
      }
      menu()
      active.memory={
        fields:()=>({remember:true,memory:stored&&read(key)===stored?token:undefined}),
        update(reply){
          if(reply.topic)topics.splice(0,topics.length,...topics.filter(k=>k!==reply.topic).slice(-1),reply.topic)
          if(token&&stored===read(key)&&reply.memory){
            save(key,reply.memory)
            stored=token=reply.memory
          }
        }
      }
    }
    if(!prior)return launch()
    popup(B('이전 상담'),`<div class="realForm" id="memoryPrompt" aria-live="polite">${B('잠시만 기다려 주세요.')}</div>`)
    const box=$('memoryPrompt')
    const fresh=()=>{if(read(key)===prior)save(key,null);launch()}
    function prompt(result){
      if(!box.isConnected)return
      if(read(key)!==prior||result.expired)return fresh()
      if(result.age<8&&!result.memory)return launch(prior,result)
      box.replaceChildren()
      const message=document.createElement('strong')
      const detail=document.createElement('small')
      const start=button(B('새로 상담하기'),fresh,true)
      const forget=button(lang?B('기억 삭제'):'제 상담이 아니에요 · 기억 삭제',fresh,true)
      if(result.locked){
        message.textContent=lang?B('다시 인증해 주세요.'):'오랜만에 방문하셨네요. 이전 상담을 확인할까요?'
        detail.textContent=lang?B('새로 시작하면 이전 기억이 삭제됩니다.'):'30일 이상 지난 상담은 휴대폰 인증 후에만 볼 수 있어요. 새로 시작하면 이전 기억이 삭제됩니다.'
        box.append(message,detail,button(lang?B('한국 휴대폰 번호'):'휴대폰 인증하기',()=>verify(box,api,{memory:prior},prompt,()=>prompt(result))),start,forget)
      }else{
        message.textContent=lang?B('이어서 상담하기')+'?':'이 대화에 이어서 상담할까요?'
        const date=new Date(result.last*1000).toLocaleDateString(locales[lang],{timeZone:'Asia/Seoul'})
        detail.textContent=[shop.name,date,result.masked].join(' · ')
        if(result.questions.length){
          const excerpt=document.createElement('p')
          excerpt.textContent=lang?topicsText(result):'지난 질문 요약 · '+result.questions.join(' / ')
          detail.append(excerpt)
        }
        const resume=button(B('이어서 상담하기'),()=>{
          if(read(key)!==prior)return fresh()
          launch(result.memory||prior,result)
        })
        const warning=document.createElement('small')
        warning.textContent=B('새로 시작하면 이전 기억이 삭제됩니다.')
        box.append(message,detail,warning)
        if(result.age>=90){start.className='';resume.className='mutedButton';box.append(start,resume)}
        else box.append(resume,start)
        box.append(forget)
        setTimeout(()=>{if(resume.isConnected)closePopup()},300000)
      }
    }
    api('inspect',{memory:prior}).then(prompt).catch(e=>{
      if(box.isConnected)box.replaceChildren(bookingError(e),button(B('새로 상담하기'),()=>launch()))
    })
  }
  return {open}
})()
