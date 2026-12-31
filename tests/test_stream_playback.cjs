const test=require("node:test")
const assert=require("node:assert/strict")
const html=require("node:fs").readFileSync(require("node:path").join(__dirname,"../admin/monitoring/stream.html"),"utf8")
const code=html.slice(html.indexOf("function tick(s)"),html.indexOf("$('priceNote').innerHTML"))+
 html.slice(html.indexOf("function failAfterAudio"),html.indexOf("function handle("))
function run(s){
 const events=[]
 const emit=key=>()=>events.push(key)
 const f=Function('live','finish','schedule','mark','cut','send','off','rate',code+';return {tick,failAfterAudio}')
 return {...f(s,emit('finish'),emit('schedule'),emit('mark'),emit('cut'),emit('send'),emit('off'),24000),events}
}
test('let caller finish on failure of a prefetched reply',()=>{
 const s={ctx:{currentTime:4},cur:{id:2,role:1,end:6,done:{}},cfg:{mode:"auto"}}
 const f=run(s)
 f.failAfterAudio(s,'발화 생성 실패')
 f.tick(s)
 assert.deepEqual(f.events,[])
 s.ctx.currentTime=6
 f.tick(s)
 assert.deepEqual(f.events,['finish'])
})
test('automatic interruption never cuts caller',()=>{
 const s={ctx:{currentTime:4},cur:{id:2,role:1,end:6,done:{},parts:[{at:1}]},pending:{role:0},expectBarge:true,cfg:{mode:'auto'}}
 const f=run(s)
 f.tick(s)
 assert.deepEqual(f.events,[])
})
