'use strict'
const qualityHostLabel=window.qualityHosted?'품질 서버':'이 PC'
const el=id=>document.getElementById(id)
let active=null, ready=false, improved=true, recent=[], sampleCount=0
const practiceMic=()=>el('micTarget').value==='practice'
const assistedMic=()=>practiceMic()||el('engine').value==='own'&&el('useAssist').checked
const originalConsent=el('micConsent').textContent,originalPrivacy=el('micPrivacy').textContent
let defaults={},wordSector='',savedWords=[],personal=false
const wordKey=sector=>'callharu.s01.terms.'+sector
const collectionKey='callharu.s01.collect'
try{el('collectTerms').checked=localStorage.getItem(collectionKey)!=='off'}catch{}
el('collectTerms').addEventListener('change',event=>{
 try{localStorage.setItem(collectionKey,event.target.checked?'on':'off')}catch{}
})
const questionCollectionKey='callharu.s01.collectQuestions'
try{el('collectQuestions').checked=localStorage.getItem(questionCollectionKey)!=='off'}catch{}
el('collectQuestions').addEventListener('change',event=>{
 try{localStorage.setItem(questionCollectionKey,event.target.checked?'on':'off')}catch{}
})
let approvedWords={}
function showApproved(){
 const {count,examples}=approvedWords[el('sector').value]||{count:0,examples:[]}
 const more=count>examples.length?' 외 '+(count-examples.length)+'개':''
 el('approvedWords').textContent=count?qualityHostLabel+' 추가 용어 '+count+'개 · '+examples.join(', ')+more+' (다음 대화부터 전체 사전 대조)':'이 업종에 추가로 등록된 용어가 없습니다.'
}
async function refreshApproved(){
 if(location.hash!=='#s01')return
 try{
  const [response,base]=await Promise.all([fetch('/quality/mic-approved'),fetch('/quality/mic-terms')])
  if(!response.ok||!base.ok)throw Error()
  approvedWords=await response.json()
  defaults=await base.json()
  if(!personal&&!dirtyWords())wordSector=''
  loadWords()
  controls()
 }catch{el('approvedWords').textContent='승인 용어를 불러오지 못했습니다.'}
}
for(const event of ['DOMContentLoaded','focus','hashchange'])window.addEventListener(event,refreshApproved)
function loadWords(){
 showApproved()
 const sector=el('sector').value
 if(!defaults[sector]||wordSector===sector)return
 wordSector=sector
 el('wordSector').textContent=sector
 personal=false
 savedWords=defaults[sector]
 try{
  const custom=JSON.parse(localStorage.getItem(wordKey(sector)))
  if(Array.isArray(custom)&&custom.length){savedWords=custom;personal=true}
 }catch{}
 el('wordList').value=savedWords.join(', ')
 el('wordState').textContent=''
}
function saveWords(reset){
 const words=reset?defaults[wordSector]:el('wordList').value.split(/[,\n]/).map(w=>w.trim()).filter(Boolean)
 if(!words||(!reset&&!words.length)||words.length>24||words.some(w=>!(/^[가-힣]{1,12}$/).test(w))||new Set(words).size!==words.length){
  el('wordState').textContent='중복 없이 한글 단어 1~24개를 입력하세요.'
  return
 }
 try{
  if(reset)localStorage.removeItem(wordKey(wordSector))
  else localStorage.setItem(wordKey(wordSector),JSON.stringify(words))
  personal=!reset
  savedWords=words
  el('wordList').value=words.join(', ')
  el('wordState').textContent=reset?'기본값으로 복원했습니다.':'저장했습니다. 다음 대화부터 적용됩니다.'
  controls()
 }catch{el('wordState').textContent='브라우저 저장 설정을 확인하세요.'}
}
el('saveWords').onclick=()=>saveWords(false)
el('resetWords').onclick=()=>saveWords(true)
el('wordList').oninput=()=>{el('wordState').textContent='저장 전 변경 사항이 있습니다.';controls()}
const dirtyWords=()=>el('wordList').value!==savedWords.join(', ')
function micOptions(){
 loadWords()
 const practice=practiceMic(), assisted=assistedMic()
 const localLLM=practice&&el('model').value.startsWith('qwen')
 el('micAssist').hidden=el('engine').value!=='own'&&!practice
 el('streamLabel').hidden=!(assisted&&el('micTarget').value==='local'&&centerAuth.streaming&&centerAuth.target==='local'&&centerAuth.state==='signedIn')
 el('bufferLabel').hidden=!(localLLM&&el('model').value.endsWith('_live')||!el('streamLabel').hidden&&el('streamAnswer').checked)
 el('micBuffer').querySelector('[value="intent"]').hidden=!practice
 if(!practice&&el('micBuffer').value==='intent')el('micBuffer').value='guide'
 el('bufferHint').textContent=el('micBuffer').value==='intent'?'확정된 답변은 저장된 음성으로 재생합니다. 첫 AI 요청은 모델 준비 시간이 걸립니다.':el('micBuffer').value==='guide'?'안내 음성을 재생하면서 핵심부터 짧게 답변을 생성합니다.':el('micBuffer').value==='adaptive'?'구간 대기가 예상되면 첫 재생을 최대 약 0.6초 늦춥니다.':'첫 구간이 준비되면 즉시 재생합니다.'
 el('micWords').hidden=!assisted
 el('collectLabel').hidden=!assisted
 el('collectQuestionLabel').hidden=el('bufferLabel').hidden||!practice||el('micBuffer').value!=='intent'
 el('useAssist').disabled=practice||!!active||saving
 el('micConsent').textContent=practice?'이 PC에서 마이크 음성을 처리하는 데 동의합니다.':assisted?'인식한 문장의 상담 서버 전송과 AI 호출에 동의합니다.':originalConsent
 el('micPrivacy').textContent=localLLM?'이 PC에서만 음성 인식과 답변 생성, 합성을 처리합니다. 로컬 모델의 실험용 답변으로 실제 예약은 진행되지 않습니다.':practice?'마이크 음성과 인식 문장은 외부로 보내지 않습니다. 인식한 내용을 읽어 드립니다.':assisted?'이 PC에서 인식과 합성을 처리합니다. 인식된 문장만 선택한 서버의 답변 모델로 전송하며 API 비용이 발생할 수 있습니다. 개인정보를 말하지 마세요.':originalPrivacy
 el('micHint').textContent=localLLM?(el('model').value.endsWith('_live')?'첫 문장이 완성되면 합성하고 다음 답변을 생성하면서 재생합니다.':'답변 전체 생성이 끝난 뒤 첫 구간을 합성해 재생합니다.'):practice?'입력할 준비가 되면 ‘지금 말씀하세요’가 표시됩니다. 비용과 로그인 없이 인식 결과를 확인하세요.':assisted?'선택한 상담 서버의 테스트 계정으로 로그인하세요. 음성만 확인하려면 상담 서버에서 ‘이 PC · 인식 연습’을 선택하세요.':'사용 가능한 모델만 표시됩니다. 고정 예시는 모델을 호출하지 않습니다.'
 el('start').textContent=localLLM?'로컬 상담 시작':practice?'인식 연습 시작':'대화 시작'
 if(window.qualityHosted&&practice){
  if(localLLM)el('start').textContent='자체 모델 상담 시작'
  el('micConsent').textContent='마이크 음성을 품질 서버로 전송해 처리하는 데 동의합니다.'
  el('micPrivacy').textContent='품질 서버에서 음성을 인식하고 합성합니다. 실제 예약은 진행되지 않습니다. 개인정보를 말하지 마세요.'
  if(!localLLM)el('micHint').textContent='‘지금 말씀하세요’가 표시되면 한 단어씩 말해 보세요.'
 }
 if(window.qualityHosted&&!practice&&assisted){
  el('micPrivacy').textContent='품질 서버에서 마이크 음성을 인식하고 합성합니다. 인식된 문장을 상담 서버로 전송하며 API 비용이 발생할 수 있습니다. 개인정보를 말하지 마세요.'
  el('micHint').textContent='음성만 확인하려면 상담 환경에서 품질 서버를 선택하세요.'
 }
}
if(location.hash==='#s01'&&new URLSearchParams(location.search).get('mode')==='practice')el('micTarget').value='practice'
el('sector').addEventListener('change',()=>{loadWords();controls()})
el('useAssist').onchange=()=>{el('consent').checked=false;controls()}

function controls(){
 micOptions()
 const busy=!!active||saving, talking=active?.live
 if(window.shopReady)shopPanel.sync(busy)
 el('qwenPanel').hidden=!(practiceMic()&&el('model').value==='qwen8_live'&&el('micBuffer').value==='intent')
 for(const id of ['qwenMode','micBuffer','streamAnswer','model','engine','refresh','sector','micTarget','wordList','saveWords','resetWords','collectTerms','collectQuestions'])el(id).disabled=busy
 el('sample').disabled=busy||!!pending
 el('import').disabled=busy||!!pending
 el('start').disabled=busy||!!pending||!ready||!el('model').value||!el('engine').value||!el('consent').checked||assistedMic()&&(!wordSector||dirtyWords())
 el('consent').disabled=busy
 el('end').disabled=!talking
 el('mute').disabled=!talking||!active.stream
 el('again').disabled=saving||!!talking||!recent.length
 el('again').textContent=active&&!talking?'재생 중단':'다시 듣기'
 el('clear').disabled=busy
}
let repeatMic=null
const requestedBuffer=new URLSearchParams(location.search).get('buffer')
el('micBuffer').value=['direct','adaptive','guide','intent'].includes(requestedBuffer)?requestedBuffer:(practiceMic()?'intent':'guide')
if(new URLSearchParams(location.search).get('qwenMode')==='base')el('qwenMode').value='base'
let requestedModel=new URLSearchParams(location.search).get('model')
async function check(){
 clearTimeout(check.timer)
 if(active||location.hash!=='#s01')return
 const ticket=check.ticket=Symbol(),target=el('micTarget').value
 const label=practiceMic()?qualityHostLabel:target==='dev'?'개발 서버':'8030 로컬 앱'
 ready=false
 controls()
 el('status').textContent=label+' 모델 확인 중…'
 let cfg
 if(practiceMic()){
  cfg={ready:true,models:['echo'],engines:['own']}
  try{
   const res=await fetch('/quality/mic-models')
   if(res.ok)cfg.models=await res.json()
  }catch{}
 }
 else try{
  const res=await fetch('/status?target='+target)
  if(res.ok)cfg=await res.json()
 }catch{}
 if(active||ticket!==check.ticket||target!==el('micTarget').value)return
 ready=!!cfg?.ready
 for(const [id,values,names] of [['model',cfg?.models,models],['engine',cfg?.engines,engines]]){
  const old=repeatMic?.[id]||(id==='model'&&practiceMic()&&requestedModel)||el(id).value
  const preferred=id==='engine'?'own':practiceMic()?values?.find(v=>v.endsWith('_live')):null
  choices(id,values?.length?values.map(x=>[x,names[x]]):[['','사용 가능한 모델 없음']])
  if(values?.includes(old))el(id).value=old
  else if(values?.includes(preferred))el(id).value=preferred
 }
 if(practiceMic())requestedModel=null
 if(ready&&repeatMic){
  const ok=el('model').value===repeatMic.model&&el('engine').value===repeatMic.engine
  message(ok?'이전 설정을 선택했습니다. 동의 후 대화를 시작하세요.':'이전 모델을 사용할 수 없습니다. 다른 모델을 선택하세요.',!ok)
  repeatMic=null
 }
 el('status').textContent=label+(ready?' · 상담 준비 완료':' 연결과 모델 상태를 확인하세요.')
 controls()
 if(!ready)check.timer=setTimeout(check,15000)
}
function select(after){
 improved=after
 el('new').setAttribute('aria-pressed',String(after))
 el('old').setAttribute('aria-pressed',String(!after))
 if(!active)return
 for(const [gain,on] of [[active.a,!after],[active.b,after]]){
  const now=active.ctx.currentTime
  gain.gain.cancelScheduledValues(now)
  gain.gain.setValueAtTime(gain.gain.value,now)
  gain.gain.linearRampToValueAtTime(on?1:0,now+.012)
 }
}
el('old').onclick=()=>select(false)
el('new').onclick=()=>select(true)
el('consent').onchange=controls
function clear(){
 recent=[]
 sampleCount=0
 el('lines').replaceChildren()
 el('micDiagnosis').hidden=true
 el('micTimings').hidden=true
 el('stat').textContent='두 방식에 같은 AI 음성을 보냅니다.'
 el('clock').textContent='00:00 / 03:00'
 controls()
}
el('clear').onclick=clear
function stop(s,message=''){
 if(active!==s)return
 active=null
 clearInterval(s.timer)
 clearTimeout(s.timeout)
 clearTimeout(s.sender)
 s.stream?.getTracks().forEach(t=>t.stop())
 s.tap?.disconnect()
 s.player?.close()
 s.ws?.close()
 s.ctx.close().catch(()=>{})
 el('meter').value=0
 el('mute').textContent='마이크 끄기'
 el('notice').textContent=message
 el('status').textContent=s.live?'상담 종료':'재생 종료'
 el('consent').checked=false
 if(s.live)analyze(s,!s.stream?'device':!s.connected?'connection':message?'interrupted':'ok')
 controls()
}
el('end').onclick=()=>stop(active)
window.addEventListener('pagehide',()=>{if(active)stop(active)})
el('mute').onclick=()=>{
 const t=active.stream.getAudioTracks()[0]
 t.enabled=!t.enabled
 el('mute').textContent=t.enabled?'마이크 끄기':'마이크 켜기'
}
function display(s){
 el('stat').textContent='수신 '+s.count+'프레임 · 연속 버퍼 초과 '+s.drops+'회 · '+s.ctx.sampleRate/1000+' kHz'
}
function feed(s,payload){
 const len=atob(payload).length/2
 if(!Number.isInteger(len)||!len)return
 if(s.live){
  s.frames.push(payload)
  recent.push({payload,len})
  sampleCount+=len
  while(sampleCount>80000)sampleCount-=recent.shift().len
 }
 s.next=scheduleHaruFrame(s.ctx,payload,s.next,s.a)
 s.player.push(payload)
 if(++s.count%10===1)display(s)
}
function replay(s){
 let n=0,due=performance.now()
 function tick(){
  if(active!==s)return
  const f=recent[n++]
  feed(s,f.payload)
  due+=f.len/8
  const wait=Math.max(0,due-performance.now())
  if(n<recent.length)s.sender=setTimeout(tick,wait)
  else s.sender=setTimeout(()=>stop(s),wait+650)
 }
 el('status').textContent='AI 음성 다시 듣는 중'
 tick()
}
function sendMic(s){
 const ctx=s.ctx, src=ctx.createMediaStreamSource(s.stream)
 const tap=s.tap=ctx.createScriptProcessor(2048,1,1),mute=ctx.createGain()
 mute.gain.value=0
 src.connect(tap);tap.connect(mute);mute.connect(ctx.destination)
 const step=ctx.sampleRate/(s.enhanced?16000:8000)
 let pos=0,sum=0,count=0
 tap.onaudioprocess=e=>{
  if(active!==s)return
  const x=e.inputBuffer.getChannelData(0),out=[]
  let peak=0
  for(const sample of x){
   peak=Math.max(peak,Math.abs(sample))
   sum+=sample;count++;pos++
   if(pos>=step){
    pos-=step
    const v=Math.max(-1,Math.min(1,sum/count))
    out.push(v<0?v*32768:v*32767)
    sum=count=0
   }
  }
  el('meter').value=Math.min(1,peak*3)
  if(s.connected&&(!s.enhanced||s.listening)&&s.ws.readyState===1)s.ws.send(new Int16Array(out))
 }
}
function responseLabel(t){
 return t.retry?'재질문':t.route==='fixed'?'고정 답변':t.route==='hybrid'?'고정 답변 + 추가 설명':t.route==='fallback'?'일반 질문':t.guide?'고정 안내':'답변'
}
function timingLine(t){
 const ms=v=>v==null?'—':v+'ms'
 const hybrid=t.route==='hybrid'
 return (t.loadMs!=null?'모델 확보 '+ms(t.loadMs)+' · ':'')+(t.prefixMs!=null?'업종 선처리 '+ms(t.prefixMs)+' (재사용 '+t.cachedTokens+'토큰) · 질문 후 준비 대기 '+ms(t.waitMs)+' · ':'')+(t.sendLag!=null?'최대 전송 지연 '+ms(t.sendLag)+' · ':'')+(t.guide?(hybrid?'추가 설명 시작 추정 ':'본답변 시작 추정 ')+ms(t.detail==null?null:t.elapsed+t.detail)+(hybrid?' · 고정 답변 길이 ':' · 안내 길이 ')+ms(t.guideMs)+(hybrid?' · 추가 설명 대기 ':' · 안내 후 대기 ')+ms(t.guideGap)+' · ':'')+'종료 감지 '+ms(t.vad)+' · 인식 '+ms(t.stt)+(t.token!=null?' · 첫 토큰 '+ms(t.token)+' · 첫 문장 '+ms(t.sentence)+' · 생성 완료 '+(t.answer==null?'진행 중':ms(t.answer)):' · 답변 요청 '+(t.answer==null?(t.guide?'진행 중':'생략'):ms(t.answer)))+
  (t.fixed?' · 고정 음성 로드 ':' · 첫 구간 합성 ')+ms(t.guide&&t.detail==null?null:t.first)+(t.adaptive&&!t.guide?' · 버퍼 '+ms(t.buffer):'')+' · 재생 준비 '+ms(t.play)+
  ' · '+t.parts+'구간'+(t.total==null?'':(t.fixed?'':' · 합성 합계 '+ms(t.total))+' · 구간 대기 '+ms(t.gap)+(t.longest!=null?' (최장 '+ms(t.longest)+')':''))+(t.pauses!=null?' · 재생 중단 '+t.pauses+'회 / '+ms(t.silence):'')
}
function showTiming(s){
 const t=s.timings.at(-1)
 if(!t)return
 window.updateTurn?.(s,t)
 const box=el('micTimings')
 box.hidden=false
 const heading=document.createElement('b')
 heading.textContent=s.timings.length+'회 · '+responseLabel(t)+' 재생 시작 약 '+(t.elapsed/1000).toFixed(2)+'초'
 const detail=document.createElement('div')
 detail.textContent=timingLine(t)
 box.replaceChildren(heading,detail)
}
function playbackStarted(s,delay=0){
 if(active!==s||!s.response)return
 const t=s.response
 s.response=null
 const now=performance.now()+delay
 t.play=Math.max(0,Math.round(now-s.audioReady))
 t.elapsed=t.vad+Math.round(now-s.detected)
 if(improved){
  t.pauses=0
  t.silence=0
  s.playingTurn=t
 }
 s.timings.push(t)
 showTiming(s)
}
function connect(s){
 const socket=s.ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+(s.enhanced?'/quality/mic':'/mic'))
 el('status').textContent='AI 상담 연결 중…'
 socket.onopen=()=>{if(active===s)socket.send(JSON.stringify({consent:true,qwenMode:s.qwenMode,shop:s.shop,collect:s.collect,collectQuestions:s.collectQuestions,streaming:s.streaming,adaptive:s.adaptive,guided:s.guided,intent:s.intent,words:s.enhanced?s.words:undefined,target:s.target,sector:s.sector,model:s.model,engine:s.engine}))}
 socket.onclose=e=>stop(s,e.reason||(e.code===1000&&s.connected?'':'상담 연결에 실패했습니다. 다시 시작해 주세요.'))
 socket.onmessage=e=>{
  if(active!==s)return
  const msg=JSON.parse(e.data)
  if(msg.ready){
   clearTimeout(s.timeout)
   s.connected=true
   el('status').textContent='대화 중 · 인사 후 말씀하세요'
   const began=Date.now()
   s.timer=setInterval(()=>{
    const t=Math.floor((Date.now()-began)/1000)
    el('clock').textContent=[Math.floor(t/60),t%60].map(v=>String(v).padStart(2,'0')).join(':')+' / 03:00'
    if(t>=180)stop(s)
   },500)
  }
  if(msg.phase)el('status').textContent=msg.phase
  if(msg.listening!==undefined){
   s.listening=msg.listening
   s.playingTurn=null
   s.emptied=null
   if(!msg.listening){
    s.turnRows=[]
    s.question=''
    s.turnTiming=null
    s.generating=true
    s.detected=performance.now()
    socket.send('paused')
   }
  }
  if(msg.diagnostic){
   const info=el('micDiagnosis')
   info.hidden=false
   info.dataset.failed=String(msg.failures>0)
   info.textContent=(msg.failures?'연속 실패 '+msg.failures+'회 · ':'')+msg.diagnostic+' · '+msg.seconds+'초'
  }
  if(msg.detailTiming){
   const t=s.response||s.timings.at(-1)
   if(t)Object.assign(t,msg.detailTiming)
   if(!s.response)showTiming(s)
  }
  if(msg.generationDone!=null&&!s.generating){
   const current=s.response||s.timings.at(-1)
   if(current)current.answer=msg.generationDone
   if(!s.response)showTiming(s)
  }
  if(msg.timing){
   s.generating=false
   s.response=msg.timing
   s.turnTiming=s.response
   s.audioReady=performance.now()
  }
  if(msg.audio){
   feed(s,msg.audio)
   if(s.response&&!improved)playbackStarted(s,Math.max(0,(s.next-.02-s.ctx.currentTime)*1000))
  }
  if(msg.synthesis){
   const t=s.response||s.timings.at(-1)
   if(t)Object.assign(t,msg.synthesis)
   showTiming(s)
  }
  for(const turn of msg.turns||[]){
   if(turn.role==='guest')s.turns++
   const row=document.createElement('div')
   row.className=turn.role==='guest'?'guest':'ai'
   row.textContent=(turn.role==='guest'?'나 · ':'하루 · ')+turn.text
   if(turn.role==='guest')s.question=turn.text
   else if(s.turnRows){
    s.turnRows.push(row)
    if(s.turnTiming?.elapsed!=null)window.updateTurn?.(s,s.turnTiming)
   }
   el('lines').append(row)
   el('lines').scrollTop=el('lines').scrollHeight
  }
 }
}
async function begin(live){
 if(active||live&&(!ready||!el('consent').checked))return
 if(live){
  if(saving||pending||!el('model').value||!el('engine').value)return
  if(assistedMic()&&!practiceMic()&&(centerAuth.state!=='signedIn'||centerAuth.target!==el('micTarget').value)){
   el('notice').textContent=window.qualityHosted?'개발 서버 계정을 확인하세요.':'상담 서버와 같은 대상으로 로그인하세요. 로그인 없이 사용하려면 이 PC · 인식 연습을 선택하세요.'
   openAccount()
   el('accountTarget').value=el('micTarget').value
   return
  }
  clear()
  message('')
  el('current').replaceChildren()
 }
 el('notice').textContent=''
 const ctx=new AudioContext()
 const s=active={live,qwenMode:live&&!el('qwenPanel').hidden?el('qwenMode').value:undefined,shopName:live&&shopPanel.selected()?el('shopPick').selectedOptions[0].text:'',shop:live&&shopPanel.selected()||undefined,ctx,timings:[],collectQuestions:live&&!el('collectQuestionLabel').hidden&&el('collectQuestions').checked,intent:live&&practiceMic()&&!el('bufferLabel').hidden&&el('micBuffer').value==='intent',guided:live&&!el('bufferLabel').hidden&&['guide','intent'].includes(el('micBuffer').value),adaptive:live&&!el('bufferLabel').hidden&&el('micBuffer').value!=='direct',streaming:live&&!el('streamLabel').hidden&&el('streamAnswer').checked,enhanced:live&&assistedMic(),collect:assistedMic()&&el('collectTerms').checked,words:personal?savedWords:undefined,target:el('micTarget').value,sector:el('sector').value,model:el('model').value,engine:el('engine').value,turns:0,began:performance.now(),frames:[],a:ctx.createGain(),b:ctx.createGain(),count:0,next:0,drops:0}
 s.a.gain.value=improved?0:1
 s.b.gain.value=improved?1:0
 s.a.connect(ctx.destination);s.b.connect(ctx.destination)
 controls()
 el('status').textContent=live?'마이크 권한 확인 중…':'재생 준비 중…'
 let deviceReady=false
 function proceed(){
  if(active!==s||!deviceReady||live&&!s.stream||s.started)return
  s.started=true
  clearTimeout(s.timeout)
  if(live){
   s.timeout=setTimeout(()=>stop(s,'AI 연결 시간이 초과됐습니다.'),35000)
   connect(s)
  }else replay(s)
 }
 s.timeout=setTimeout(()=>stop(s,'장치 또는 마이크 권한을 확인하고 다시 시도하세요.'),45000)
 s.player=haruLiveOutput(ctx,()=>stop(s,'AudioWorklet을 불러오지 못했습니다. Chrome 또는 Edge에서 다시 열어 주세요.'),event=>{
  if(event==='ready'){deviceReady=true;proceed()}
  if(event==='empty'&&s.playingTurn)s.emptied=performance.now()
  if(event==='start'){
   if(s.playingTurn&&s.emptied!=null){
    s.playingTurn.pauses++
    s.playingTurn.silence+=Math.round(performance.now()-s.emptied)
    s.emptied=null
    showTiming(s)
   }
   playbackStarted(s)
  }
  if(event==='overflow'){s.drops++;display(s)}
 },s.b)
 try{
  await ctx.resume()
  if(live&&active===s){
   const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
   if(active!==s){stream.getTracks().forEach(t=>t.stop());return}
   s.stream=stream
   stream.getAudioTracks()[0].onended=()=>stop(s,'마이크 연결이 끊겼습니다.')
   sendMic(s)
   controls()
   proceed()
  }
 }catch(e){stop(s,e.name==='NotAllowedError'?'주소창의 사이트 설정에서 마이크를 허용하세요.':'오디오 입력과 출력 장치를 확인하세요.')}
}
el('start').onclick=()=>begin(true)
el('again').onclick=()=>active?stop(active):begin(false)
el('micTarget').onchange=()=>{
 if(practiceMic()&&el('micBuffer').value==='guide'&&!requestedBuffer)el('micBuffer').value='intent'
 repeatMic=null
 el('consent').checked=false
 check()
}
window.addEventListener('center-auth',()=>{if(!active)controls()})
el('refresh').onclick=check
el('qwenMode').onchange=el('collectQuestions').onchange=el('micBuffer').onchange=el('streamAnswer').onchange=el('model').onchange=el('engine').onchange=()=>{el('consent').checked=false;controls()}
window.addEventListener('DOMContentLoaded',()=>{controls();check()})
window.addEventListener('hashchange',check)
