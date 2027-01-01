const voiceLabels={
  speak:['말하기','Speak','話す','说话','說話','Nói','พูด'],
  listening:['듣고 있어요…','Listening…','聞いています…','正在听…','正在聽…','Đang nghe…','กำลังฟัง…'],
  hint:['말하기를 누르고 질문하거나 예시를 선택하세요.','Tap Speak to ask a question or choose an example.','「話す」を押して質問するか、例を選んでください。','点击说话提问或选择示例。','點選說話提問或選擇範例。','Nhấn Nói để hỏi hoặc chọn câu hỏi mẫu.','แตะพูดเพื่อถามหรือเลือกคำถามตัวอย่าง'],
  retry:['마이크를 확인하고 다시 시도하거나 예시를 선택하세요.','Check your mic and try again, or choose an example.','マイクを確認して再試行するか、例を選んでください。','请检查麦克风后重试或选择示例。','請檢查麥克風後重試或選擇範例。','Kiểm tra mic và thử lại hoặc chọn câu hỏi mẫu.','ตรวจสอบไมค์แล้วลองอีกครั้งหรือเลือกคำถามตัวอย่าง'],
  silent:['음성을 재생할 수 없어 자막으로 표시합니다.','Audio unavailable. Read the captions.','音声が使えないため字幕で表示します。','无法播放语音，请查看字幕。','無法播放語音，請查看字幕。','Không có âm thanh. Hãy xem phụ đề.','ไม่สามารถเล่นเสียงได้ โปรดอ่านคำบรรยาย']
}
function enableVoice(s){
  const current=session
  const locale=['ko-KR','en-US','ja-JP','zh-CN','zh-TW','vi-VN','th-TH'][lang]
  const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition
  const synth=window.speechSynthesis
  const hint=$('micHint'),button=$('speak')
  let listener,utterance
  current.hint=Recognition?voiceLabels.hint[lang]:t('voiceNote')
  hint.textContent=current.hint
  function stop(){
    const previous=listener
    listener=null
    previous?.abort()
    if(utterance){utterance=null;synth.cancel()}
    button.textContent=voiceLabels.speak[lang]
    button.removeAttribute('aria-pressed')
  }
  current.stop=stop
  button.textContent=voiceLabels.speak[lang]
  current.speak=text=>{
    if(current.muted||session!==current)return
    stop()
    if(!synth||!window.SpeechSynthesisUtterance){hint.textContent=voiceLabels.silent[lang];return}
    const speech=new SpeechSynthesisUtterance(text)
    speech.lang=locale
    speech.onerror=()=>{if(utterance===speech)hint.textContent=voiceLabels.silent[lang]}
    utterance=speech
    synth.speak(speech)
  }
  if(!Recognition)button.remove()
  else button.onclick=()=>{
    if(listener){stop();return}
    if(current.muted||current.pending)return
    stop()
    hint.textContent=current.hint
    try{
      const mic=new Recognition()
      listener=mic
      mic.lang=locale
      mic.onresult=e=>{
        if(listener!==mic||session!==current)return
        const text=e.results[0][0].transcript.trim().slice(0,120)
        stop()
        if(text)answer(s,questionKey(text),text)
      }
      mic.onerror=()=>{if(listener===mic)hint.textContent=voiceLabels.retry[lang]}
      mic.onend=()=>{if(listener===mic){listener=null;stop()}}
      mic.start()
      button.textContent=voiceLabels.listening[lang]
      button.setAttribute('aria-pressed','true')
    }catch{stop();hint.textContent=voiceLabels.retry[lang]}
  }
  current.speak($('transcript').textContent)
}
function startSession(s,mode){
  if(session||(!s.ai&&mode!=='call'))return
  const v=mode==='voice',b=bookings[state.book]
  session={mode,start:Date.now(),muted:false}
  popup(t(mode),`<div class="call-head"><div class="pulse">${icon(v?'wave':'phone',36)}</div>
    <h3>${namePair(s)}</h3><small>${t('connected')} · <time id="elapsed">00:00</time></small></div>
    ${v?`${context(s)}<div id="transcript" aria-live="polite"><p>${t(b?'bookingHello':'welcome')}</p></div>
    <div class="topics" id="samples">${[...(b?['qBooking']:[]),'qHours','qAddr'].map(k=>btn('ask:'+k,t(k),'chip')).join('')}</div>
    ${foreign()&&window.callharuPhone?.usesEngine(s)?`<small>${window.callharuPhone.hint()}</small>`:''}
    <button type="button" class="primary wide" id="speak"></button>
    <p class="remark" role="status" id="micHint"></p>`:reminder()}
    <div class="actions">${v?btn('mute',iconText('mic','mute'),'outline','', 'id="mic"'):''}${btn('end',iconText('phone','hang'),'end')}</div>`,'','live')
  if(v)enableVoice(s)
  timer=setInterval(()=>{
    const sec=Math.floor((Date.now()-session.start)/1000)
    $('elapsed').textContent=[Math.floor(sec/60),sec%60].map(n=>String(n).padStart(2,'0')).join(':')
  },1000)
}
