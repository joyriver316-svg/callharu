'use strict'
// The portal and stand-alone TALK use the same origin-checked endpoint.
window.callharuPhone = (() => {
  if(location.protocol==='file:')return
  const words = {
    consultation:'매장에 궁금한 내용을 질문해 보세요.|OpenAI translates your questions and the shop’s replies.|質問と店舗の回答はOpenAIが翻訳します。|OpenAI 会翻译您的问题和商家的回复。|OpenAI 會翻譯您的問題和商家的回覆。|OpenAI dịch câu hỏi của bạn và câu trả lời của cửa hàng.|OpenAI แปลคำถามของคุณและคำตอบของร้าน',
    guide:'이용 안내|Call guide|ご利用案内|使用说明|使用說明|Hướng dẫn|วิธีใช้',
    info:'실제 전화 상담 매장은 휴대전화 번호, 매장 코드, 상담 언어를 먼저 등록합니다. 체험용 매장은 예시로만 동작합니다.|Live calls register your phone, store code and language first. Demo shops only simulate calls.|実際の通話は電話番号、店舗コード、言語を先に登録します。体験店舗は通話できません。|实际通话先登记电话、店铺代码和语言。体验商户仅供模拟。|實際通話先登記電話、店鋪代碼和語言。體驗商家僅供模擬。|Đăng ký số, mã cửa hàng và ngôn ngữ trước khi gọi. Cửa hàng mẫu chỉ mô phỏng.|ลงทะเบียนเบอร์ รหัสร้าน และภาษาก่อนโทร ร้านตัวอย่างจำลองการโทรเท่านั้น',
    live:'실제 전화 상담 매장|Live AI phone service|AI電話対応店舗|AI 电话商户|AI 電話商家|Cửa hàng có AI điện thoại|ร้านที่โทรหา AI ได้',
    examples:'가상 매장 · AI 전화는 실제 발신됩니다|Demo shops · AI calls use your phone|仮想店舗・AI電話は実際に発信します|模拟商户 · AI 电话会实际拨出|模擬商家 · AI 電話會實際撥出|Cửa hàng mẫu · cuộc gọi thật|ร้านจำลอง · โทรจริง',
    translated:'외국어 상담 시 음성과 상담 문구를 OpenAI에서 처리합니다.|OpenAI processes speech and text for interpreted calls.|外国語の音声とテキストはOpenAIが処理します。|外语通话的语音和文字由 OpenAI 处理。|外語通話的語音和文字由 OpenAI 處理。|OpenAI xử lý giọng nói và văn bản khi phiên dịch.|OpenAI ประมวลผลเสียงและข้อความสำหรับการแปลภาษา',
    phone:'전화를 걸 휴대전화|Mobile number for the call|発信する携帯番号|拨出手机号码|撥出手機號碼|Số gọi đi|เบอร์มือถือที่ใช้โทร',
    verify:'인증번호 받기|Send code|認証番号を送信|发送验证码|傳送驗證碼|Gửi mã|ส่งรหัส',
    otp:'문자 인증번호|SMS code|SMS認証番号|短信验证码|簡訊驗證碼|Mã SMS|รหัส SMS',
    sent:'인증번호를 보냈습니다.|Code sent.|送信しました。|已发送。|已傳送。|Đã gửi mã.|ส่งรหัสแล้ว',
    prepare:'등록 후 전화 걸기|Register and call|登録して電話をかける|登记并拨打|登記並撥打|Đăng ký và gọi|ลงทะเบียนและโทร',
    call:'전화 걸기|Call|電話をかける|拨打|撥打|Gọi|โทร',
    ready:'전화 연결 준비 완료|Ready to call|発信待ち|等待来电|等待來電|Đang chờ cuộc gọi|รอสาย',
    cancel:'연결 요청 취소|Cancel request|接続をキャンセル|取消请求|取消請求|Hủy yêu cầu|ยกเลิกคำขอ',
    choose:'상담 언어 선택|Select a language|言語を選択|选择语言|選擇語言|Chọn ngôn ngữ|เลือกภาษา',
    note:'등록한 휴대전화로 2분 안에 걸면 매장 코드 입력 없이 연결됩니다. 통화료가 부과될 수 있습니다.|Call from this number within 2 minutes to skip entering the store code. Call charges may apply.|この番号から2分以内にお電話ください。通話料がかかる場合があります。|请在2分钟内用此号码拨打，可能收取通话费。|請在2分鐘內用此號碼撥打，可能收取通話費。|Gọi từ số này trong 2 phút. Có thể mất phí.|โทรจากเบอร์นี้ภายใน 2 นาที อาจมีค่าโทร',
    retry:'연결 상태를 확인하고 다시 시도해 주세요.|Please retry.|再試行してください。|请重试。|請重試。|Vui lòng thử lại.|ลองอีกครั้ง'
  }
  const label = key => chatOnly()?({consultation:t('chatHint'),guide:helpSteps[locales[lang]][0],examples:B('연습'),retry:B('잠시 후 다시 시도해 주세요.')}[key]||words[key].split('|')[1]):words[key].split('|')[lang]
  let directory, dial, timer
  const saved = 'callharu.talk.dial'
  const lastPhone = 'callharu.talk.lastPhone'
  window.addEventListener('storage',e=>{
    if(e.key==='callharu-owner-change')try{sessionStorage.removeItem(lastPhone)}catch{}
  })
  function waitForCode(box){
    if(!('OTPCredential' in window) || !navigator.credentials)return ()=>{}
    const controller=new AbortController()
    const {phone,otp}=box.elements
    const number=phone.value
    const timeout=setTimeout(stop,180000)
    const observer=new MutationObserver(()=>{if(!box.isConnected)stop()})
    function stop(){
      controller.abort()
      clearTimeout(timeout)
      observer.disconnect()
      phone.removeEventListener('input',stop)
      otp.removeEventListener('input',stop)
      window.removeEventListener('pagehide',stop)
    }
    observer.observe(sheet,{childList:true,subtree:true})
    phone.addEventListener('input',stop)
    otp.addEventListener('input',stop)
    window.addEventListener('pagehide',stop)
    async function receive(){
      const result=await navigator.credentials.get({otp:{transport:['sms']},signal:controller.signal})
      if(!controller.signal.aborted && box.isConnected && phone.value===number && !otp.value &&
          /^[0-9]{6}$/.test(result?.code))otp.value=result.code
    }
    receive().catch(()=>{}).finally(stop)
    return stop
  }
  async function post(action, fields={}) {
    const res = await fetch('/api/talk/phone', {
      method:'POST', headers:{'Content-Type':'application/json','X-Callharu':'1'},
      body:JSON.stringify({...fields,action})
    })
    const result = await res.json()
    if(!res.ok) throw Object.assign(new Error(typeof result.detail==='string' ? result.detail : label('retry')),{status:res.status})
    return result
  }
  function forget(){
    clearInterval(timer)
    dial = null
    try { sessionStorage.removeItem(saved) } catch {}
    if(sheet.open && $('realDial'))closePopup()
    render()
  }
  function tick(){
    if(!dial)return
    const sec = Math.ceil((dial.until-Date.now())/1000)
    if(sec<=0)return forget()
    if($('dialTime'))$('dialTime').textContent = Math.floor(sec/60)+':'+String(sec%60).padStart(2,'0')
  }
  function remember(record){
    dial = record
    clearInterval(timer)
    timer = setInterval(tick,1000)
    try { sessionStorage.setItem(saved,JSON.stringify(dial)) } catch {}
    render()
  }
  async function refresh(current=dial){
    if(!current)return
    try {
      const result = await post('status',{ticket:current.ticket})
      if(dial && dial!==current)return
      if(!result.active || result.code!==current.code || result.language!==current.language ||
         result.number!==current.number || !Number.isInteger(result.ttl) || result.ttl<=0)return forget()
      current.until = Math.min(current.until, Date.now()+result.ttl*1000)
      if(!dial)remember(current)
      tick()
    } catch { tick() }
  }
  function ready(shop,openPhone=false){
    if(!dial || dial.until<=Date.now())return forget()
    const record = dial
    popup(label('ready'),'<div class="realForm" id="realDial"><strong></strong>'+
      '<small></small><span class="countdown" id="dialTime"></span><a></a>'+
      '<button class="mutedButton" type="button">'+label('cancel')+'</button><div role="alert"></div></div>')
    const view = $('realDial')
    view.querySelector('strong').textContent = shop.name+' · '+languageNames[locales.indexOf(record.language)]
    view.querySelector('small').textContent = '010-••••-'+record.suffix+' · '+label('note')
    const link = view.querySelector('a')
    link.href = 'tel:'+record.number
    link.textContent = label('call')+'  '+record.number
    link.onclick = e=>{
      if(dial!==record || record.until<=Date.now()){e.preventDefault();forget()}
    }
    view.querySelector('button').onclick = async function(){
      this.disabled = true
      try {
        await post('cancel',{ticket:record.ticket})
        if(dial===record)forget()
      } catch(e){
        this.disabled = false
        view.querySelector('[role=alert]').textContent = e.message
      }
    }
    tick()
    // This only requests the OS dialer. The visible link remains available on
    // browsers which require a fresh tap after the asynchronous acknowledgement.
    if(openPhone && !document.hidden)link.click()
  }
  const sample=s=>directory?.shops.find(r=>r.demo && r.name===s?.name)
  function open(s){
    const shop=sample(s)
    if(!shop)return false
    const waiting=directory.shops.find(r=>r.code===dial?.code)
    if(waiting)ready(waiting)
    else form(shop)
    return true
  }
  function preview(s){
    const shop=sample(s)
    if(!shop||lang!==0)return false
    popup('전화 없이 답변 테스트','<form id="demoTest" class="realForm"><strong></strong>'+
      '<small>가상 매장 · 한국어 상담 엔진에 한 질문씩 전달합니다. 전화나 예약은 진행되지 않습니다.</small>'+
      '<div class="demoChoices"></div><label>직접 질문하기<input name="question" maxlength="120" required placeholder="예) 영업시간이 어떻게 돼요?"></label>'+
      '<button type="submit">답변 확인</button><output aria-live="polite"></output>'+
      '<button class="mutedButton" type="button" id="demoDial">실제 AI 전화 걸기</button></form>')
    const box=$('demoTest'), field=box.elements.question, result=box.querySelector('output')
    box.querySelector('strong').textContent=shop.name+' · '+shop.code
    for(const question of shop.questions){
      const chip=document.createElement('button')
      chip.type='button'
      chip.textContent=question
      chip.onclick=()=>{field.value=question;box.requestSubmit()}
      box.querySelector('.demoChoices').append(chip)
    }
    $('demoDial').onclick=()=>open(s)
    box.onsubmit=async e=>{
      e.preventDefault()
      const question=field.value.trim()
      if(!question||field.disabled)return
      const inputs=box.querySelectorAll('button,input')
      inputs.forEach(b=>b.disabled=true)
      result.textContent='답변을 확인하고 있습니다…'
      try{
        const reply=await post('preview',{code:shop.code,question})
        result.textContent=reply.answer
      }catch(error){result.textContent=error.message}
      finally{inputs.forEach(b=>b.disabled=false)}
    }
    return true
  }
  function form(shop){
    const member = directory.suffix
    popup(t('aiCall'),'<form class="realForm" id="realPhone"><strong></strong>'+
      '<label>'+label('choose')+'<select name="language" required></select></label>'+
      (member?'<small id="verifiedPhone"></small>':
        '<label>'+label('phone')+'<input name="phone" type="tel" autocomplete="tel" required placeholder="010-1234-5678"></label>'+
        '<button type="button" class="mutedButton" id="dialVerify">'+label('verify')+'</button>'+
        '<span role="status"></span><label>'+label('otp')+'<input name="otp" inputmode="numeric" autocomplete="one-time-code" required maxlength="6" pattern="[0-9]{6}"></label>')+
      '<small id="dialTranslation" hidden>'+label('translated')+'</small><small>'+label('note')+'</small><div role="alert"></div><button type="submit">'+label('prepare')+'</button></form>')
    const box = $('realPhone'), fields = box.elements, error = box.querySelector('[role=alert]')
    box.querySelector('strong').textContent = shop.name+' · '+shop.code
    if(shop.demo){
      const warning=document.createElement('small')
      warning.textContent=label('examples')
      box.querySelector('strong').after(warning)
      if(lang===0){
        const button=document.createElement('button')
        button.type='button'
        button.className='mutedButton'
        button.textContent='전화 없이 답변 테스트'
        button.onclick=()=>preview(shop)
        warning.after(button)
      }
    }
    const selected = locales[lang]
    if(!directory.languages.includes(selected))fields.language.add(new Option(label('choose'),''))
    for(const k of directory.languages)fields.language.add(new Option(languageNames[locales.indexOf(k)],k,false,k===selected))
    fields.language.onchange=()=>{$('dialTranslation').hidden=!fields.language.value || fields.language.value==='ko'}
    fields.language.onchange()
    let stopCode=()=>{}
    async function request(verify){
      error.textContent = ''
      if(!fields.language.reportValidity() || (fields.phone && !fields.phone.reportValidity()))return
      const args = {code:shop.code,language:fields.language.value}
      stopCode()
      if(!member){
        if(verify){
          fields.otp.value=''
          stopCode=waitForCode(box)
        }
        args.phone=fields.phone.value
        if(!verify)args.otp=fields.otp.value
      }
      const buttons = box.querySelectorAll('button,input,select')
      buttons.forEach(b=>b.disabled=true)
      try {
        if(verify){
          const result=await post('verify',args)
          if(!box.isConnected)return
          box.querySelector('[role=status]').textContent = result.code ? 'TEST · '+result.code : label('sent')
          if(result.code){stopCode();fields.otp.value=result.code}
          fields.otp.disabled=false
          fields.otp.focus()
        } else {
          const result=await post('prepare',args)
          const suffix=member || args.phone.replace(/\D/g,'').slice(-4)
          if(result.ready!==true || result.code!==shop.code || result.language!==args.language ||
             result.suffix!==suffix || !/^(?:0[0-9]{8,10}|1[568][0-9]{6})$/.test(result.number) ||
             !/^[a-zA-Z0-9_-]{32}$/.test(result.ticket) ||
             !Number.isInteger(result.ttl) || result.ttl<=0 || result.ttl>directory.ttl)throw Error(label('retry'))
          if(!member)try{sessionStorage.setItem(lastPhone,args.phone)}catch{}
          remember({...result,until:Date.now()+result.ttl*1000})
          if(box.isConnected && sheet.open)ready(shop,true)
        }
      } catch(e){stopCode();error.textContent = e.message || label('retry')}
      finally {buttons.forEach(b=>b.disabled=false)}
    }
    if(member)$('verifiedPhone').textContent = label('phone')+' · 010-••••-'+member
    else {
      try{fields.phone.value=sessionStorage.getItem(lastPhone)||''}catch{}
      fields.phone.oninput=()=>{fields.otp.value=''}
      $('dialVerify').onclick=()=>request(true)
    }
    box.onsubmit=e=>{e.preventDefault();if(!fields.language.disabled)request(false)}
  }
  function render(){
    $('realShops')?.remove()
    $('exampleTitle')?.remove()
    const badge=document.querySelector('#header .demo')
    if(badge && directory?.shops.length)badge.textContent=label('guide')
    if(!$('rows') || !directory?.shops.length)return
    const query=normalize(state.query)
    const matches=directory.shops.filter(s=>(!chatOnly()||s.booking)&&(s.code===dial?.code || (!s.demo && (normalize(s.name).includes(query) || s.code.includes(query)))))
    const demoItems=$('rows').querySelectorAll('article[data-shop]')
    if(demoItems.length && directory.shops.some(s=>s.demo)){
      const hint=document.createElement('h3')
      hint.id='exampleTitle'
      hint.textContent=label('examples')
      $('rows').prepend(hint)
    }
    if(!matches.length)return
    const panel=document.createElement('section')
    panel.id='realShops'
    const title=document.createElement('h3')
    title.textContent=chatOnly()?t('nearby'):label('live')
    panel.append(title)
    for(const shop of matches){
      const row=document.createElement('div'), name=document.createElement('strong'), button=document.createElement('button')
      row.className='realShop'
      name.textContent=shop.name
      const active=dial?.code===shop.code
      button.innerHTML=icon('phone',17)+(active?label('ready'):t('aiCall'))
      button.onclick=()=>{
        const waiting=directory.shops.find(s=>s.code===dial?.code)
        if(waiting)ready(waiting)
        else form(shop)
      }
      row.append(name)
      if(shop.booking && window.guestBookings)row.append(guestBookings.button(shop))
      if(!chatOnly())row.append(button)
      panel.append(row)
    }
    if(demoItems.length && !$('exampleTitle')){
      const hint=document.createElement('h3')
      hint.id='exampleTitle'
      hint.textContent=label('examples')
      $('rows').prepend(hint)
    }else{
      $('rows').querySelector('.empty')?.remove()
    }
    $('rows').prepend(panel)
  }
  window.addEventListener('pageshow',async()=>{
    try {
      directory=await post('list')
      for(const s of shops)if(sample(s))s.ai=true
      let prior
      try { prior=JSON.parse(sessionStorage.getItem(saved)) } catch {}
      if(prior?.until>Date.now() && /^[0-9]{8,11}$/.test(prior.number) && directory.shops.some(s=>s.code===prior.code)){
        await refresh(dial||prior)
      }
      if($('rows') && directory.shops.some(s=>s.demo))updateResults()
      else render()
    } catch { directory=null; render() }
  })
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()})
  const usesEngine=s=>location.hostname==='dev.callharu.kr'||location.hostname==='talk-dev.callharu.kr'||Boolean(sample(s))
  function ask(s,question){
    if(!usesEngine(s))return null
    const shop=sample(s)
    const language=locales[lang],retry=label('retry')
    if(!shop)return Promise.reject(Error(retry))
    const current=session
    const memory=current?.memory
    return post('preview',{code:shop.code,question,language,...memory?.fields()}).then(reply=>{
      if(reply.code!==shop.code||reply.language!==language||typeof reply.answer!=='string'||!reply.answer.trim())throw Error(retry)
      if(current===session && memory===current?.memory)memory?.update(reply)
      return reply.answer
    }).catch(error=>{throw language==='ko'?error:Error(retry)})
  }
  return {render, open, ask, sample, usesEngine, post, hint:()=>label('consultation'), help:()=>directory?.shops.length ? (directory.shops.some(s=>s.demo)?label('examples'):label('info')) : ''}
})()
