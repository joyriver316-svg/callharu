// Collect unmodified mono samples off the UI thread.
class SpeechCapture extends AudioWorkletProcessor {
 constructor(){
  super()
  this.block=new Float32Array(1024)
  this.offset=0
  this.port.onmessage=()=>{
   if(this.offset)this.port.postMessage(this.block.slice(0,this.offset))
   this.offset=0
   this.port.postMessage(null)
  }
 }
 process(inputs){
  const channel=inputs[0]?.[0]
  if(channel){
   for(const sample of channel){
    this.block[this.offset++]=sample
    if(this.offset===this.block.length){
     this.port.postMessage(this.block,[this.block.buffer])
     this.block=new Float32Array(1024)
     this.offset=0
    }
   }
  }
  return true
 }
}
registerProcessor('speech-capture',SpeechCapture)
