// Mono 24 kHz frames. Keep pre-roll local until speech starts.
class Gate extends AudioWorkletProcessor{
 constructor(options){
  super()
  this.local=options?.processorOptions?.fast
  this.pause=this.local && !options?.processorOptions?.rapid ? 18 : 28
  this.low=0;this.mid=0;this.noise=[];this.age=0
  this.frame=new Float32Array(480);this.i=0;this.talk=false
  this.history=[];this.floor=.002;this.hits=0;this.quiet=0;this.frames=0
  this.port.onmessage=e=>{if(e.data==='finish'&&this.talk)this.finish()}
 }
 finish(){
  this.port.postMessage({type:'commit',silence:this.quiet*20})
  this.talk=false;this.quiet=this.hits=this.frames=0;this.history=[]
 }
 process(inputs){
  const channel=inputs[0]?.[0]
  if(!channel)return true
  for(let x of channel){
   this.frame[this.i++]=x
   if(this.i!==480)continue
   this.i=0
   let sum=0
   const samples=new Int16Array(480)
   for(let j=0;j<480;j++){
    const y=this.frame[j]
    // Two high-pass sections for the detector only. Keep the original audio for ASR.
    this.low+=.075*(y-this.low)
    const hp=y-this.low
    this.mid+=.075*(hp-this.mid)
    const band=hp-this.mid
    sum+=band*band
    samples[j]=Math.round(32767*Math.max(-1,Math.min(1,y)))
   }
   const level=Math.sqrt(sum/480)
   if(!this.talk){
    this.age++
    this.noise.push(level)
    if(this.noise.length>90)this.noise.shift()
    const sorted=this.noise.slice().sort((a,b)=>a-b)
    this.floor=Math.min(.035,sorted[Math.floor(sorted.length*.28)])
   }
   const threshold=Math.max(this.talk ? .0018 : .0032,this.floor*(this.talk?1.85:2.9))
   const voiced=level>threshold && (this.age>8||level>.045)
   if(!this.talk){
    this.history.push(samples.buffer);if(this.history.length>16)this.history.shift()
    this.hits=voiced?this.hits+1:0
    if(this.hits>=3){
     this.talk=true;this.port.postMessage({type:'mic',time:currentTime})
     for(let b of this.history)this.port.postMessage(b,[b])
     this.history=[]
    }
   }else{
    this.port.postMessage(samples.buffer,[samples.buffer])
    if(this.local&&voiced&&this.quiet>=5)this.port.postMessage({type:'resume'})
    this.quiet=voiced?0:this.quiet+1
    if(this.local&&this.quiet===5)this.port.postMessage({type:'preview'})
    if(++this.frames>=690||this.quiet>=this.pause)this.finish()
   }
  }
  return true
 }
}
registerProcessor('speech-gate',Gate)

