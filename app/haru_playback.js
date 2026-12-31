// 8 kHz mono PCM -> device clock. Keep phase and the adjacent sample across packets.
class HaruPlayback extends AudioWorkletProcessor {
 constructor({processorOptions:options={}}){
  super()
  this.ring=new Float32Array(4096)
  this.read=0
  this.size=0
  this.phase=0
  this.wait=0
  this.playing=false
  this.stopped=false
  this.fade=0
  this.tail=0
  this.last=0
  // The offline test delivers packets on the render clock, independent of main-thread timers.
  this.fixture=options.frames
  this.packet=0
  this.clock=0
  this.port.onmessage=({data})=>{
   if(data==='stop'){this.stopped=true;this.size=0}
   else if(data instanceof Int16Array)this.enqueue(data)
  }
 }
 enqueue(frame){
  if(!frame.length||this.stopped)return
  if(this.size+frame.length>this.ring.length){
   // A stalled device must not replay an ever growing backlog.
   this.port.postMessage('overflow')
   this.size=this.phase=this.wait=0
   this.playing=false
   this.tail=0
   this.fade=32
  }
  const n=Math.min(frame.length,this.ring.length)
  for(let i=frame.length-n;i<frame.length;i++){
   this.ring[(this.read+this.size++)&4095]=frame[i]/32768
  }
 }
 process(inputs,outputs){
  if(this.stopped)return false
  if(!this.fixture&&this.clock===0)this.port.postMessage('ready')
  const out=outputs[0][0]
  for(let i=0;i<out.length;i++){
   if(this.fixture&&this.packet<this.fixture.length&&this.clock>=this.packet*sampleRate/50){
    this.enqueue(this.fixture[this.packet++])
   }
   this.clock++
   if(!this.playing){
    if(this.size&&this.wait++>=Math.round(sampleRate*.08)){
     this.playing=true
     if(!this.fixture)this.port.postMessage('start')
     this.wait=0
    }else{
     if(this.tail>0)out[i]=this.last*(--this.tail/32)
     continue
    }
   }
   const a=this.ring[this.read]
   const b=this.size>1?this.ring[(this.read+1)&4095]:a
   let value=a+(b-a)*(this.phase/sampleRate)
   if(this.fade>0)value*=1-(--this.fade/32)
   out[i]=this.last=value
   this.phase+=8000
   if(this.phase>=sampleRate){
    this.phase-=sampleRate
    this.read=(this.read+1)&4095
    if(--this.size===0){
     this.playing=false
     if(!this.fixture)this.port.postMessage('empty')
     this.phase=0
     this.tail=this.fade=32
    }
   }
  }
  return true
 }
}
registerProcessor('haru-playback',HaruPlayback)
