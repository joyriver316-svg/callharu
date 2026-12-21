// Audio is kept in this tab. Only completed turns go to the local recognizer.
function pcm64(frames,hz){
 const raw=new Float32Array(frames.reduce((n,a)=>n+a.length,0))
 let at=0
 for(const a of frames){raw.set(a,at);at+=a.length}
 const scale=hz/16000
 const pcm=new Int16Array(Math.min(192000,Math.floor(raw.length/scale)))
 for(let i=0;i<pcm.length;i++){
  let sum=0,n=0
  for(let j=Math.floor(i*scale);j<Math.floor((i+1)*scale);j++){sum+=raw[j];n++}
  pcm[i]=Math.max(-1,Math.min(1,sum/Math.max(n,1)))*32767
 }
 let bytes=''
 for(const value of new Uint8Array(pcm.buffer))bytes+=String.fromCharCode(value)
 return btoa(bytes)
}

export function voiceController(panel,submit,blocked){
 const find=s=>panel.querySelector(s)
 const toggle=find('.talkMode'),stop=find('.talkStop'),note=find('.bizNote'),q=find('.bizAsk input')
 let ctx,stream,input,processor,source,controller,timeout
 let mode=false,turn=0,session=0,recording=false,decoding=false,lastAnswer=''
 let reference=null
 let frames=[],seconds=0,quiet=0,voiced=0,floor=.003
 const visible=()=>panel.isConnected&&!panel.hidden&&!document.hidden
 const status=t=>{note.textContent=t}
 function ready(){
  if(!ctx||ctx.state==='closed')ctx=new AudioContext()
  return ctx.resume()
 }
 function idle(){
  clearTimeout(timeout)
  if(mode)timeout=setTimeout(()=>{close();status('2분 동안 대화가 없어 마이크를 껐습니다.')},120000)
 }
 function cut(){
  turn++
  controller?.abort()
  if(source){source.stop();source.disconnect();source=null}
  stop.hidden=true
  panel.classList.remove('talking')
 }
 function clearFrames(){
  frames=[];recording=false;seconds=quiet=voiced=0
 }
 function close(){
  session++;mode=false;decoding=false;reference=null;lastAnswer=""
  clearTimeout(timeout)
  cut();clearFrames()
  if(processor){processor.onaudioprocess=null;processor.disconnect();processor=null}
  input?.disconnect();input=null
  stream?.getTracks().forEach(t=>t.stop());stream=null
  ctx?.close().catch(()=>{});ctx=null
  toggle.textContent='음성 대화'
  toggle.setAttribute('aria-pressed','false')
  find('.bizMic').hidden=false
  status('음성 대화 종료 · 대화 내용은 유지됩니다.')
 }
 async function speak(text){
  cut()
  const token=turn
  controller=new AbortController()
  const signal=controller.signal
  stop.hidden=false
  status('답변 음성 준비 중…')
  try{
   await ready()
   if(turn!==token)return
   const context=ctx
   lastAnswer=text
   const lines=text.split(/(?<=[.!?])\s+/).filter(Boolean)
   async function synthesize(line){
    const res=await fetch('/api/advisor/voice',{method:'POST',signal,
     headers:{'Content-Type':'application/json','X-Answerly':'1'},body:JSON.stringify({text:line})})
    const data=await res.json()
    if(!res.ok)throw Error(data.detail||'음성 생성에 실패했습니다.')
    return context.decodeAudioData(Uint8Array.from(atob(data.audio),c=>c.charCodeAt(0)).buffer)
   }
   let pending=synthesize(lines[0])
   for(let i=0;i<lines.length;i++){
    const buffer=await pending
    if(turn!==token||!visible())return
    const current=context.createBufferSource()
    source=current
    current.buffer=buffer
    current.connect(context.destination)
    const ended=new Promise(resolve=>{current.onended=resolve})
    reference={samples:buffer.getChannelData(0),start:context.currentTime}
    current.start()
    panel.classList.add('talking')
    status(mode?'답변 중 · 바로 말씀하시면 멈춥니다.':'답변을 읽고 있습니다.')
    if(i+1<lines.length){
     pending=synthesize(lines[i+1])
     pending.catch(()=>{})
    }
    await ended
    if(turn!==token)return
    current.disconnect();source=null
   }
   cut();idle()
   status(mode?'듣고 있습니다. 이어서 질문하세요.':'답변 재생 완료')
   return true
  }catch(e){
   if(turn===token){cut();status(e.message)}
  }
 }
 stop.onclick=()=>{cut();status(mode?'듣고 있습니다.':'재생을 멈췄습니다.')}
 async function finish(){
  const token=session
  const pcm=pcm64(frames,ctx.sampleRate)
  clearFrames();decoding=true
  status('질문 인식 중…')
  try{
   const data=await api('advisor',{pcm})
   if(!mode||token!==session||!visible())return
   const normalized=s=>s.replace(/[^가-힣0-9]/g,'')
   const heard=normalized(data.text)
   if(!heard||heard.length<2||heard.length>=6&&normalized(lastAnswer).includes(heard)){
    status('질문을 다시 말씀해 주세요.');return
   }
   if(q.value.trim()){status('작성 중인 질문이 있습니다.');return}
   q.value=data.text
   if(data.amount||/원|퍼센트|%/.test(data.text)){
    status((data.amount?'인식 금액 '+data.amount.toLocaleString('ko-KR')+'원 · ':'')+'확인 후 질문하기를 눌러주세요.')
    return
   }
   submit()
  }catch(e){if(token===session)status(e.message)}
  finally{if(token===session){decoding=false;idle()}}
 }
 // Echo cancellation is not supported by every device. Suppress a delayed
 // copy of our own waveform before it can trigger a false interruption.
 function echo(frame){
  if(!reference)return false
  const {samples,start}=reference
  const end=Math.round((ctx.currentTime-start)*ctx.sampleRate)
  const lo=Math.max(0,end-Math.round(ctx.sampleRate*.38))
  const hi=Math.min(end,samples.length-frame.length)
  if(lo>hi){if(lo>samples.length)reference=null;return false}
  let micPower=0
  for(let n=0;n<frame.length;n+=8)micPower+=frame[n]**2
  if(!micPower)return false
  let best=0,lag=0
  for(let i=lo;i<=hi;i+=4){
   let power=0,dot=0
   for(let n=0;n<frame.length;n+=8){
    const x=samples[i+n]
    power+=x*x
    dot+=frame[n]*x
   }
   const score=power>0?dot*dot/(power*micPower):0
   if(score>best){best=score;lag=i}
  }
  if(best<.19)return false
  // Fit the direct echo path without discarding simultaneous speech.
  let index=lag,gain=0
  best=0
  for(let i=Math.max(lo,lag-4);i<=Math.min(hi,lag+4);i++){
   let power=0,dot=0
   for(let n=0;n<frame.length;n++){power+=samples[i+n]**2;dot+=frame[n]*samples[i+n]}
   if(power>0&&dot*dot/power>best){best=dot*dot/power;gain=dot/power;index=i}
  }
  for(let n=0;n<frame.length;n++)frame[n]-=gain*samples[index+n]
  return true
 }
 function process(event){
  if(!mode||!visible())return
  if(blocked()||decoding||q.value.trim()){clearFrames();return}
  const frame=event.inputBuffer.getChannelData(0).slice(),dt=frame.length/ctx.sampleRate
  let energy=0
  for(const v of frame)energy+=v*v
  let level=Math.sqrt(energy/frame.length)
  if(level>.009&&echo(frame)){
   energy=0
   for(const v of frame)energy+=v*v
   level=Math.sqrt(energy/frame.length)
  }
  const loud=level>Math.max(source ? .019 : .013,Math.min(.045,2.6*floor))
  if(!recording&&!loud)floor=.96*floor+.04*level
  frames.push(frame)
  if(!recording){
   while(frames.length*dt>.32&&frames.length>1)frames.shift()
   voiced=loud?voiced+dt:0
   if(voiced<.095)return
   recording=true
   cut();idle()
   status('듣고 있습니다. 말을 마치면 자동으로 질문합니다.')
  }
  seconds+=dt
  quiet=loud?0:quiet+dt
  if(quiet>.74||seconds>11.5)finish()
 }
 toggle.onclick=async()=>{
  if(mode){close();return}
  if(!navigator.mediaDevices?.getUserMedia){status('마이크를 사용할 수 없는 환경입니다.');return}
  const id=++session
  mode=true
  toggle.textContent='대화 종료'
  toggle.setAttribute('aria-pressed','true')
  find('.bizMic').hidden=true
  try{
   await ready()
   if(!mode||id!==session)return
   const mic=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}})
   if(!mode||id!==session||!visible()){mic.getTracks().forEach(t=>t.stop());return}
   stream=mic
   stream.getAudioTracks()[0].onended=()=>{if(id===session)close()}
   input=ctx.createMediaStreamSource(stream)
   processor=ctx.createScriptProcessor(1024,1,1)
   processor.onaudioprocess=process
   input.connect(processor);processor.connect(ctx.destination)
   idle();status('마이크 켜짐 · 답변 중에도 말씀하세요. 금액은 확인 후 전송합니다.')
  }catch(e){if(id===session){close();status('마이크 권한과 연결을 확인하세요.')}}
 }
 const observer=new MutationObserver(()=>{
  if(!panel.isConnected){dispose()}
  else if(panel.hidden&&ctx)close()
 })
 observer.observe(root,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden']})
 function hide(){if(document.hidden&&ctx)close()}
 function dispose(){
  observer.disconnect()
  document.removeEventListener('visibilitychange',hide)
  window.removeEventListener('pagehide',close)
  close()
 }
 document.addEventListener('visibilitychange',hide)
 window.addEventListener('pagehide',close)
 return {active:()=>mode,idle:()=>visible()&&!blocked()&&!q.value.trim()&&!recording&&!decoding&&stop.hidden,cut,close,speak,ready,reset:()=>{cut();clearFrames();lastAnswer='';idle()}}
}
