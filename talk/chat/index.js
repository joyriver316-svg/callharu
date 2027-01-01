function questionKey(message){
  if(/주소|위치|어디|address|where|場所|住所|地址|địa chỉ|ที่อยู่|ที่ไหน/i.test(message))return 'qAddr'
  if(/영업|시간|몇 시|hours?|open|close|営業|営業時間|营业|營業|giờ|เปิด|ปิด/i.test(message))return 'qHours'
  if(bookings[state.book]&&/예약|book|予約|预约|預約|lịch|จอง/i.test(message))return 'qBooking'
  return null
}
function startChat(s){
  if(session||!available(s))return
  session={mode:'chat'}
  const b=bookings[state.book]
  const engine=window.callharuPhone?.usesEngine(s)
  popup(t('chat'),`<h3>${namePair(s)}</h3>${context(s)}
    <div id="transcript" aria-live="polite"><p>${t(b?'bookingHello':'welcome')}</p></div>
    <p class="sub">${engine?window.callharuPhone.hint():t('chatHint')}</p>
    <div class="topics">${[...(b?['qBooking']:[]),'qHours','qAddr'].map(k=>btn('ask:'+k,t(k),'chip')).join('')}</div>
    <form class="field" id="compose"><input id="message" maxlength="${engine?120:300}" autocomplete="off" placeholder="${t('message')}" aria-label="${t('message')}"><button aria-label="${t('send')}">${icon('send')}</button></form>
    ${btn('end',t('hang'),'outline wide')}`)
  if(!foreign()){
    for(const question of window.callharuPhone?.sample(s)?.questions||[]){
      const chip=document.createElement('button')
      chip.type='button'
      chip.className='chip'
      chip.textContent=question
      chip.onclick=()=>answer(s,null,question)
      sheet.querySelector('.topics').append(chip)
    }
  }
  $('compose').onsubmit=e=>{
    e.preventDefault()
    const message=$('message').value.trim()
    if(!message)return
    if(session.pending)return
    answer(s,questionKey(message),message)
    $('message').value=''
  }
}
