// Legacy baseline for comparison and unsupported browsers.
function scheduleHaruFrame(ctx, payload, next, output=ctx.destination) {
 const raw=atob(payload), n=raw.length>>1
 if(!n)return next
 const buf=ctx.createBuffer(1,n,8000), ch=buf.getChannelData(0)
 for(let i=0;i<n;i++){
  const v=raw.charCodeAt(2*i) | (raw.charCodeAt(2*i+1)<<8)
  ch[i]=(v>32767?v-65536:v)/32768
 }
 const node=ctx.createBufferSource()
 node.buffer=buf
 node.connect(output)
 const at=Math.max(ctx.currentTime+.08,next)
 node.start(at)
 return at+n/8000
}

// The shared worklet is used by both voiceLine and the S01 offline packet clock.
function haruPCM(payload){
 const raw=atob(payload)
 if(!raw.length||raw.length%2)throw Error('잘못된 PCM 프레임입니다.')
 const samples=new Int16Array(raw.length/2)
 for(let i=0;i<samples.length;i++)samples[i]=raw.charCodeAt(2*i)|(raw.charCodeAt(2*i+1)<<8)
 return samples
}
async function haruWorklet(ctx,frames){
 if(!ctx.audioWorklet)throw Error('AudioWorklet을 사용할 수 없습니다. 로컬 주소 또는 HTTPS에서 열어 주세요.')
 await ctx.audioWorklet.addModule('/portal/haru_playback.js')
 return new AudioWorkletNode(ctx,'haru-playback',{
  numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[1],processorOptions:{frames}
 })
}

function haruLiveOutput(ctx,onFallback,notify,output=ctx.destination){
 let node=null, closed=false, fallback=false, next=0
 const pending=[]
 function legacy(payload){next=scheduleHaruFrame(ctx,payload,next,output)}
 function recover(){
  if(closed||fallback)return
  fallback=true
  node?.disconnect()
  node?.port.close()
  pending.splice(0).forEach(legacy)
  onFallback()
 }
 function push(payload){
  if(closed)return
  if(fallback)return legacy(payload)
  if(!node){
   pending.push(payload)
   if(pending.length>=20)recover()
   return
  }
  const pcm=haruPCM(payload)
  node.port.postMessage(pcm,[pcm.buffer])
 }
 haruWorklet(ctx).then(player=>{
  if(closed||fallback){player.port.close();return}
  node=player
  if(notify)node.port.onmessage=e=>notify(e.data)
  node.onprocessorerror=recover
  node.connect(output)
  pending.splice(0).forEach(push)
 }).catch(recover)
 return {push,close(){
  closed=true
  pending.length=0
  if(node){
   node.port.postMessage('stop')
   node.disconnect()
   node.port.close()
  }
 }}
}

// Both local quality views use the same S01 signal comparison.
const haruCompare=(()=>{
 function framesFor(samples){
  const frames=[]
  for(let i=0;i<samples.length;i+=160){
   let raw=''
   for(const x of samples.subarray(i,i+160)){
    const v=Math.round(Math.max(-1,Math.min(1,x))*32767)
    raw+=String.fromCharCode(v&255,(v>>8)&255)
   }
   frames.push(btoa(raw))
  }
  return frames
 }
 async function render(frames,count,rate){
  // Remove exactly the 80ms startup delay shared with voiceLine.
  const start=rate*.08, length=Math.ceil(count*rate/8000)
  const ctx=new OfflineAudioContext(1,start+length,rate)
  let next=0
  for(const frame of frames)next=scheduleHaruFrame(ctx,frame,next)
  if(Math.abs(next-.08-count/8000)>.00001)throw Error('프레임 재생 길이가 입력과 다릅니다.')
  return (await ctx.startRendering()).getChannelData(0).slice(start)
 }
 async function compare(frames,count,rate){
  // Independent continuous reference: future player changes cannot change the baseline.
  const pcm=frames.map(p=>atob(p)).join('')
  const ctx=new OfflineAudioContext(1,Math.ceil(count*rate/8000),rate)
  const source=ctx.createBufferSource(), block=ctx.createBuffer(1,count,8000)
  const samples=block.getChannelData(0)
  const view=new DataView(Uint8Array.from(pcm,c=>c.charCodeAt(0)).buffer)
  for(let i=0;i<count;i++)samples[i]=view.getInt16(i*2,true)/32768
  source.buffer=block
  source.connect(ctx.destination)
  source.start()
  const whole=(await ctx.startRendering()).getChannelData(0)
  const split=await render(frames,count,rate)
  const start=Math.round(rate*.08)
  const out=new OfflineAudioContext(1,start+whole.length,rate)
  const player=await haruWorklet(out,frames.map(haruPCM))
  player.connect(out.destination)
  let failed=false
  player.onprocessorerror=()=>{failed=true}
  const fixed=(await out.startRendering()).getChannelData(0).slice(start)
  player.disconnect()
  player.port.close()
  if(failed||!fixed.some(x=>x!==0))throw Error('AudioWorklet 출력이 없습니다.')
  const before=measure(whole,split,rate,frames.length)
  const after=measure(whole,fixed,rate,frames.length)
  return {whole,before,after,metrics:{rate,before:before.metrics,after:after.metrics}}
 }
 function measure(whole,split,rate,frameCount){
  const delta=new Float32Array(whole.length), stride=rate/50, peaks=new Float32Array(frameCount)
  let power=0,error=0,edge=0,affected=0
  for(let i=0;i<whole.length;i++){
   const d=split[i]-whole[i], j=Math.floor(i/stride)
   delta[i]=d
   peaks[j]=Math.max(peaks[j],Math.abs(d))
   power+=whole[i]**2
   error+=d*d
   const boundary=Math.round(i/stride)*stride
   if(boundary>0&&boundary<whole.length&&Math.abs(i-boundary)<=rate/1000)edge+=d*d
  }
  for(const peak of peaks)if(peak>=.01)affected++
  if(!Number.isFinite(power+error)||power/whole.length<1e-7)throw Error('무음이거나 유효한 기준 출력이 없습니다.')
  const relative=Math.sqrt(error/power), share=error?edge/error:0
  // S01 provisional screening thresholds, not a perceptual quality score.
  const state=relative<.005?'통과':share>=.8&&affected>=3?'경계 차이':'판정 보류'
  return {output:split,delta,peaks,power,error,edge,metrics:{relative,share,affected,state}}
 }
 return {framesFor,compare}
})()
