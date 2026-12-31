function startSession(s,mode){
  if(session||(!s.ai&&mode!=='call'))return
  const v=mode==='voice',b=bookings[state.book]
  session={mode,start:Date.now(),muted:false}
  popup(t(mode),`<div class="call-head"><div class="pulse">${icon(v?'wave':'phone',36)}</div>
    <h3>${namePair(s)}</h3><small>${t('connected')} · <time id="elapsed">00:00</time></small></div>
    ${v?`${context(s)}<div id="transcript" aria-live="polite"><p>${t(b?'bookingHello':'welcome')}</p></div>
    <div class="topics" id="samples">${[...(b?['qBooking']:[]),'qHours','qAddr'].map(k=>btn('ask:'+k,t(k),'chip')).join('')}</div>
    <p class="remark" id="micHint">${t('voiceNote')}</p>`:reminder()}
    <div class="actions">${v?btn('mute',iconText('mic','mute'),'outline','', 'id="mic"'):''}${btn('end',iconText('phone','hang'),'end')}</div>`,'','live')
  timer=setInterval(()=>{
    const sec=Math.floor((Date.now()-session.start)/1000)
    $('elapsed').textContent=[Math.floor(sec/60),sec%60].map(n=>String(n).padStart(2,'0')).join(':')
  },1000)
}
