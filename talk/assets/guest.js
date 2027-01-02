'use strict'
// Only the development portal and the development TALK site enable this flow.
window.guestBookings=(()=>{
  if(!['dev.callharu.kr','talk-dev.callharu.kr','localhost','127.0.0.1'].includes(location.hostname))return
  const formURL=new URL('store_intake.js',document.currentScript.src).href
  const api=async(op,data={})=>{
    try{return await callharuPhone.post('booking',{...data,op,language:locales[lang]})}
    catch(e){throw Error(bookingError(e,op))}
  }
  const label=key=>B(key)
  function place(name){
    const s=shops.find(s=>s.name===name)
    return lang&&s?shopName(s)+' · '+name:name
  }
  function button(shop){
    const el=document.createElement('button')
    el.textContent=label('예약하기','Book')
    el.onclick=()=>start(shop)
    return el
  }
  async function start(shop){
    if(!shop?.booking)return
    popup(label('예약하기','Book'),'<div class="realForm"><strong></strong><small></small><div id="guestIntake" class="realForm" aria-live="polite"></div></div>')
    const view=$('guestIntake')
    view.previousElementSibling.previousElementSibling.textContent=place(shop.name)
    view.previousElementSibling.textContent=shop.demo?B('연습 예약입니다. 실제 방문 예약이 아닙니다.'):B('한국 시간 기준')
    view.textContent=B('잠시만 기다려 주세요.')
    try{
      const code=shop.code
      const [{intake},result]=await Promise.all([import(formURL),api('start',{code})])
      if(!view.isConnected)return
      const submit=({action,...fields})=>api(action,{...fields,code,conversation:result.conversation})
      intake(view,result,submit,(at)=>{
        const date=document.createElement('strong')
        date.textContent=when(at)
        const check=document.createElement('button')
        check.textContent=t('mine')
        check.onclick=()=>{
          const contact=number.value
          closePopup()
          action('page:mine')
          main.querySelector('input[name=phone]').value=contact
        }
        view.append(date,check)
      },{B,contactLabel,validateBooking,when,t})
      const number=view.querySelector('[name=phone]')
      number.type='text';number.maxLength=254;number.autocapitalize='none';number.autocomplete='email'
      number.placeholder=lang?'name@example.com':'010-1234-5678'
    }catch(e){view.textContent=e.message}
  }
  const when=at=>Intl.DateTimeFormat.supportedLocalesOf(locales[lang]).length
    ?new Date(at*1000).toLocaleString(locales[lang],{timeZone:'Asia/Seoul',dateStyle:'medium',timeStyle:'short',hourCycle:'h23'})
    :new Date((at+32400)*1000).toISOString().slice(0,16).replace('T',' ')
  function controls(card,row,done){
    const actions=document.createElement('div')
    actions.className='guestActions'
    card.append(actions)
    function menu(){
      actions.innerHTML=`<button type="button">${label('예약 변경','Reschedule')}</button>
        <button type="button" class="mutedButton">${lang?B('취소하기'):'예약 취소'}</button>`
      actions.firstElementChild.onclick=()=>edit(true)
      actions.lastElementChild.onclick=()=>edit(false)
    }
    function edit(move){
      const title=row.approval?t(move?'change':'cancel'):B(move?'변경 확정':'취소 확정')
      const day=at=>new Date((at+32400)*1000).toISOString().slice(0,10)
      const ticket=row.ticket
      actions.innerHTML=`<form class="realForm">
        ${move?`<label>${label('새 방문일','New date')}<input type="date" required name="date" min="${day(Date.now()/1000)}" value="${day(row.startAt)}"></label>
         <label>${label('새 방문 시간','New time')}${row.manual?'<input type="time" name="time" required>':'<select name="time" required></select>'}</label>`:''}
        <small role="status"></small>
        <small>${row.approval?t('review'):
          move?label('확인하면 새 시간으로 바로 변경됩니다.','The new time takes effect immediately.'):
          label('이 예약을 취소할까요? 취소하면 되돌릴 수 없어요.','Cancel this booking? This cannot be undone.')}</small>
        <div role="alert"></div>
        <div class="guestActions"><button type="button" class="mutedButton">${t('back')}</button>
        <button type="submit">${title}</button></div>
      </form>`
      const form=actions.firstElementChild
      validateBooking(form)
      const {date,time}=form.elements,submit=form.querySelector('[type=submit]')
      const error=form.querySelector('[role=alert]'),status=form.querySelector('[role=status]')
      form.querySelector('[type=button]').onclick=menu
      let seq=0
      async function times(){
        const current=++seq
        submit.disabled=true
        time.replaceChildren(new Option(label('시간 선택','Select time'),''))
        error.textContent=status.textContent=''
        if(!date.validity.valid)return
        status.textContent=B('잠시만 기다려 주세요.')
        try{
          const r=await api('times',{ticket,date:date.value})
          if(seq!==current)return
          for(const at of r.slots)time.add(new Option(new Date((at+32400)*1000).toISOString().slice(11,16),String(at)))
          submit.disabled=!r.slots.length
          status.textContent=r.slots.length?'':B('다른 날짜를 선택해 주세요.')
        }catch(e){if(seq===current){status.textContent='';error.textContent=e.message}}
      }
      if(move&&!row.manual){date.onchange=times;times()}
      form.onsubmit=async e=>{
        e.preventDefault()
        if(form.inert||submit.disabled)return
        form.inert=true
        error.textContent=''
        const fields={ticket}
        if(move)fields.startAt=row.manual?Date.parse(date.value+'T'+time.value+'+09:00')/1000:Number(time.value)
        try{
          const result=await api(move?'move':'cancel',fields)
          if(form.isConnected)done(result.booking)
        }catch(e){error.textContent=e.message}finally{form.inert=false}
      }
    }
    menu()
  }
  function show(view,rows,suffix){
    const status={confirmed:['예약 확정','Confirmed'],requested:['승인 대기','Pending'],
      cancelled:['예약 취소','Cancelled'],declined:['예약 거절','Declined'],
      completed:['방문 완료','Completed'],no_show:['미방문','No show']}
    view.replaceChildren()
    const tip=document.createElement('small')
    tip.textContent=suffix+' · '+(rows.length?label('한국 시간 기준','Korea time'):t('noBooking'))
    view.append(tip)
    function renderCard(row){
      const card=document.createElement('article')
      const tag=document.createElement('b'),shop=document.createElement('strong'),info=document.createElement('span')
      tag.textContent=(row.demo?B('연습')+' · ':'')+label(...(status[row.status]||['확인 필요','Check with shop']))
      shop.textContent=place(row.shop)
      info.textContent=when(row.startAt)+' · '+B(row.service)
      card.append(tag,shop,info)
      if(row.pending){
        const pending=document.createElement('small')
        pending.textContent=row.pending==='move'?B('변경 승인 대기')+' · '+when(row.proposed):label('취소 승인 대기','Cancellation pending')
        card.append(pending)
      }else if(row.ticket){
        controls(card,row,updated=>{
          card.replaceWith(renderCard(updated))
          note(updated.pending?t('requestPending'):
            updated.status==='cancelled'?B('예약 취소'):B('예약 확정')+' · '+when(updated.startAt))
        })
      }
      return card
    }
    for(const row of rows)view.append(renderCard(row))
    const clear=document.createElement('button')
    clear.textContent=lang?t('close'):'조회 종료'
    clear.onclick=mine
    view.append(clear)
    setTimeout(()=>{if(clear.isConnected)mine()},300000)
  }
  function mine(){
    main.className='guestMine'
    main.innerHTML=`<h1>${t('mine')}</h1><section class="realForm">
      <form class="realForm">
        <small>${B('예약 시 입력한 연락처로 인증하세요.')}</small>
        <label>${contactLabel()}<input name="phone" type="text" autocomplete="email" autocapitalize="none" required maxlength="254" placeholder="${lang?'name@example.com':'010-1234-5678'}"></label>
        <button type="submit" name="send">${label('인증번호 받기','Send code')}</button>
        <small role="status"></small>
        <label hidden>${label('인증번호 6자리','6-digit code')}<input disabled name="otp" autocomplete="one-time-code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}"></label>
        <button hidden type="submit" name="check">${label('예약 확인','View bookings')}</button>
        <button hidden type="button" class="mutedButton" name="resetPhone">${B('연락처 변경 · 재전송')}</button>
        <div role="alert"></div>
      </form></section>`
    const form=main.querySelector('form'), view=form.parentElement
    const {phone,otp,send,check,resetPhone}=form.elements
    validateBooking(form)
    resetPhone.onclick=mine
    form.onsubmit=async e=>{
      e.preventDefault()
      if(form.inert)return
      form.inert=true
      const error=form.querySelector('[role=alert]')
      error.textContent=''
      try{
        if(otp.disabled){
          const r=await api('code',{phone:phone.value})
          phone.readOnly=true
          send.disabled=send.hidden=true
          otp.disabled=otp.parentElement.hidden=check.hidden=resetPhone.hidden=false
          form.querySelector('[role=status]').textContent=r.code?B('개발용 인증번호')+' '+r.code:B('3분 안에 인증번호를 입력하세요.')
          form.inert=false
          otp.focus()
        }else{
          const r=await api('mine',{phone:phone.value,otp:otp.value})
          if(view.isConnected)show(view,r.bookings,phone.value.includes('@')?phone.value.trim().slice(0,1)+'***@***':'010-••••-'+phone.value.slice(-4))
        }
      }catch(e){error.textContent=e.message}finally{form.inert=false}
    }
  }
  window.addEventListener('pagehide',()=>{if(state.page==='mine')mine()})
  return {start,button,mine}
})()
