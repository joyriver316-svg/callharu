const fs=require("fs"),assert=require("assert")
let Gate
global.currentTime=0
global.AudioWorkletProcessor=class{constructor(){this.port={postMessage:()=>{}}}}
global.registerProcessor=(_,C)=>{Gate=C}
require("../admin/monitoring/mic.js")
function check(x){
 const events=[]
 const g=new Gate({processorOptions:{fast:true,rapid:true}})
 g.port.postMessage=m=>{if(m.type)events.push([m.type,currentTime])}
 for(let i=0;i<x.length;i+=480){
  global.currentTime=i/24000
  g.process([[x.subarray(i,i+480)]])
 }
 return events
}
if(process.argv.length>2){
 for(const name of process.argv.slice(2)){
 const bytes=fs.readFileSync(name)
 const x=Float32Array.from(new Int16Array(bytes.buffer,bytes.byteOffset+44,(bytes.length-44)/2),v=>v/32768)
 console.log(name.split(/[/\\]/).pop(),check(Float32Array.from([...x,...new Float32Array(24000)])).filter(e=>['mic','commit'].includes(e[0])))
 }
}else{
 const x=new Float32Array(72000)
 for(let i=0;i<x.length;i++)x[i]=.045*Math.sin(2*Math.PI*75*i/24000)
 assert(!check(x).length)
 for(let i=24000;i<48000;i++)if(i<33600||i>38400)x[i]+=.045*Math.sin(2*Math.PI*800*i/24000)
 assert.deepStrictEqual(check(x).map(e=>e[0]),['mic','preview','resume','preview','commit'])
 console.log('Gate tests passed')
}
