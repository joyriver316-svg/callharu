// API reference and test page. Sends the requests the screens send, to the same addresses.
// The catalog format and its rules: app/api_catalog/README.md. scripts/diagnostics/api_test.py runs the same
// catalog from a command line, by the same rules: change the two together.
const $=id=>document.getElementById(id)
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c])
const marks={pass:'✔',fail:'✖',skip:'⏭',manual:'✋',run:'…'}
const words={pass:'통과',fail:'실패',skip:'건너뜀',manual:'수동',run:'실행 중'}
let groups=[],shown=-1,results={},known={},edits={},running=false,halt=false,adminUser=null
// The second view: the same items, by the engine or outside company they reach. docs/callharu-api-test/external.md
let services=[],view='group',service=''
let folded=new Set()   // titles of the sections the user closed
try{folded=new Set(JSON.parse(sessionStorage.getItem('apiTestFolded')||'[]'))}catch{}
const stateWords={fail:'실패',unset:'키 없음',manual:'수동만',ok:'정상',part:'일부 실행',idle:'아직 안 돌림',none:'바로 닿는 API 없음'}

function builtins(){
 const day=n=>{const d=new Date(Date.now()+n*864e5);return [d.getFullYear(),d.getMonth()+1,d.getDate()].map((v,i)=>String(v).padStart(i?2:4,'0')).join('-')}
 return {stamp:Math.floor(Date.now()/1000),today:day(0),tomorrow:day(1),nextweek:day(7),uniq:Math.random().toString(16).slice(2,8).padEnd(6,'0')}
}
class Missing extends Error{}
// A string that is only {{name}} keeps the saved value's own type.
function fill(value){
 if(Array.isArray(value))return value.map(fill)
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,fill(v)]))
 if(typeof value!=='string')return value
 const whole=value.match(/^\{\{(\w+)\}\}$/)
 const get=name=>{if(!(name in known))throw new Missing(name);return known[name]}
 return whole?get(whole[1]):value.replace(/\{\{(\w+)\}\}/g,(_,name)=>String(get(name)))
}
// The same, but a value nobody has made yet stays as {{name}}: what would be sent, as far as it is known.
function preview(value){
 if(Array.isArray(value))return value.map(preview)
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,preview(v)]))
 if(typeof value!=='string')return value
 const whole=value.match(/^\{\{(\w+)\}\}$/)
 return whole&&whole[1] in known?known[whole[1]]:value.replace(/\{\{(\w+)\}\}/g,(all,name)=>name in known?String(known[name]):all)
}
const asked=item=>[...new Set([...(item.path+(edits[item.id]??JSON.stringify(request(item)))).matchAll(/\{\{(\w+)\}\}/g)].map(m=>m[1]))]
// The earlier step to get this value from. Several steps may save it (every write gives a new
// revision); the one that itself needs the fewest values is taken, so that reading the shop is
// preferred to deleting a document, and among equals the nearest.
function maker(group,item,name){
 const before=groups.slice(0,groups.indexOf(group)).flatMap(g=>g.items.map(it=>[g,it]))
 const mine=group.items.slice(0,group.items.indexOf(item)).map(it=>[group,it])
 const cost=it=>(byHandOnly(it)?100:0)+asked(it).filter(n=>!(n in known)).length
 return [...before,...mine].reverse().filter(([,it])=>it.save&&name in it.save).sort((x,y)=>cost(x[1])-cost(y[1]))[0]
}
// The earlier steps this one cannot run without, in the catalog's order, as far as their values are missing.
function leading(group,item,seen=new Set()){
 const steps=[]
 for(const name of asked(item)){
  if(name in known)continue
  const found=maker(group,item,name)
  if(!found||seen.has(found[1].id))continue
  seen.add(found[1].id)
  steps.push(...leading(...found,seen),found)
 }
 const order=all().map(([,it])=>it.id)
 return [...new Map(steps.map(pair=>[pair[1].id,pair])).values()].sort((a,b)=>order.indexOf(a[1].id)-order.indexOf(b[1].id))
}
function dig(data,path){
 for(const part of path.split('.')){
  if(data===null||typeof data!=='object'||!(part in data))throw Error(path)
  data=data[part]
 }
 return data
}
const all=()=>groups.flatMap(g=>g.items.map(item=>[g,item]))
const uses=item=>item.uses||[]
const reaching=id=>all().filter(([,item])=>id?uses(item).includes(id):uses(item).length)
const byHandOnly=item=>item.mode==='manual'||item.method==='WS'
const label=id=>services.find(s=>s.id===id)?.name||id
const request=item=>Object.fromEntries(['query','body','form'].filter(k=>item[k]!==undefined).map(k=>[k,item[k]]))

async function send(group,item,parts){
 const auth=item.auth||group.auth,headers={}
 // The management pages send the first, the shop and sales pages the second. Some sales
 // addresses take the administrator's sign-in but sit behind the shop pages' check.
 if(auth==='admin'&&item.method!=='GET')headers['x-cg-policy']='1'
 if(item.method==='POST')headers['X-Callharu']='1'
 let body
 if(parts.form){
  body=new FormData()
  for(const [name,v] of Object.entries(parts.form)){
   if(v&&typeof v==='object')body.append(name,new Blob([v.text||''],{type:v.type||'application/octet-stream'}),v.file)
   else body.append(name,String(v))
  }
 }else if(parts.body!==undefined){body=JSON.stringify(parts.body);headers['Content-Type']='application/json'}
 Object.assign(headers,fill(item.headers||{}))
 const query=parts.query?'?'+new URLSearchParams(parts.query):''
 const started=performance.now()
 const response=await fetch(parts.path+query,{method:item.method,headers,body,credentials:auth==='none'?'omit':'same-origin',signal:AbortSignal.timeout((item.timeout||60)*1000)})
 const kind=response.headers.get('content-type')||'',raw=await response.blob()
 let data,text=''
 if(kind.includes('json')||kind.startsWith('text/')){
  text=await raw.text()
  if(kind.includes('json'))try{data=JSON.parse(text)}catch{}
 }
 return {status:response.status,kind,data,ms:Math.round(performance.now()-started),
  received:data!==undefined?data:text?text.slice(0,3000):`${kind||'내용 없음'} · ${raw.size} bytes`}
}

function socket(item){
 // A real-time line: only whether the server accepts the connection is checked.
 return new Promise(done=>{
  const started=performance.now(),ws=new WebSocket(location.origin.replace(/^http/,'ws')+fill(item.path))
  const end=(state,reason)=>{done({state,reason,ms:Math.round(performance.now()-started)});try{ws.close()}catch{}}
  ws.onopen=()=>end('pass','연결됨')
  ws.onclose=e=>end('fail',`연결되지 않음 (코드 ${e.code})`)
  setTimeout(()=>end('fail','10초 안에 연결되지 않음'),10000)
 })
}

async function run(group,item,byHand){
 const result={state:'run'}
 results[item.id]=result
 paint(item.id)
 const finish=more=>{Object.assign(result,more);paint(item.id);counts();return result}
 if(!byHand&&(item.mode==='manual'||item.method==='WS'))return finish({state:'manual',reason:item.why||'실시간 연결'})
 if(item.method==='WS')return finish(await socket(item))
 let parts
 try{
  parts=fill(JSON.parse(edits[item.id]??JSON.stringify(request(item))))
  parts.path=fill(item.path)
 }catch(e){
  if(!(e instanceof Missing))return finish({state:'fail',reason:'보낼 내용이 JSON이 아닙니다.'})
  const from=maker(group,item,e.message)
  return finish({state:'skip',reason:`앞 단계의 값이 없음: ${e.message}`+(from?` (만드는 단계: ${from[1].name}${byHandOnly(from[1])?', 수동이라 자동으로 돌리지 않음':''})`:'')})
 }
 result.sent=parts
 if(item.wait)await new Promise(r=>setTimeout(r,item.wait*1000))
 const expect=item.expect||{},wanted=expect.status||[200]
 let answer
 try{
  for(const wait of [21,21,21,0]){
   answer=await send(group,item,parts)
   // The server allows each address only so many calls a minute. That is not the API failing.
   if(answer.status!==429||wanted.includes(429)||!wait)break
   finish({state:'run',reason:'호출 제한에 걸려 기다리는 중'})
   await new Promise(r=>setTimeout(r,wait*1000))
  }
 }catch(e){
  return finish({state:'fail',reason:e.name==='TimeoutError'?`${item.timeout||60}초 안에 응답 없음`:'연결 실패: '+e.message})
 }
 Object.assign(result,{status:answer.status,ms:answer.ms,received:answer.received,reason:''})
 if(!wanted.includes(answer.status)){
  const detail=answer.data&&typeof answer.data==='object'&&answer.data.detail
  return finish({state:'fail',reason:`상태 코드 ${answer.status} (기대 ${wanted.join(', ')})`+(typeof detail==='string'?' · '+detail:'')})
 }
 if(expect.type&&!answer.kind.includes(expect.type))return finish({state:'fail',reason:`응답 종류 ${answer.kind||'없음'} (기대 ${expect.type})`})
 for(const key of expect.has||[]){
  try{dig(answer.data,key)}catch{return finish({state:'fail',reason:`응답에 ${key} 없음`})}
 }
 for(const [name,key] of Object.entries(item.save||{})){
  try{known[name]=dig(answer.data,key)}catch{return finish({state:'fail',reason:`응답에서 ${key} 값을 꺼낼 수 없음`})}
 }
 return finish({state:'pass'})
}

async function runMany(list){
 if(running)return
 const needsAdmin=list.some(([g,item])=>(item.auth||g.auth)==='admin'&&item.mode!=='manual')
 if(needsAdmin&&!adminUser&&!confirm('관리센터에 로그인하지 않았습니다. 관리센터 API는 모두 401로 실패합니다. 그대로 실행할까요?'))return
 running=true;halt=false
 $('stop').hidden=false
 for(const [,item] of list)delete results[item.id]
 draw()
 for(const [group,item] of list){
  if(halt)break
  await run(group,item,false)
 }
 running=false
 $('stop').hidden=true
 keep()
}

// One API asked for by hand: the steps that make its missing values run first, or (whole) every
// step of its group before it, for an API that needs the earlier steps' effects, not only their values.
async function runOne(group,item,whole){
 if(running)return
 running=true;halt=false
 $('stop').hidden=false
 const start=group.items.slice(0,group.items.indexOf(item)).map(it=>[group,it])
 let first=whole?start:leading(group,item),again=''
 const lead=async()=>{
  for(const [g,it] of first){
   if(halt)break
   await run(g,it,false)
  }
 }
 await lead()
 // A step that makes a value may itself lean on what the steps before it did (a document must be
 // uploaded before its questions can be read). Then the group runs from its start.
 const stuck=first.find(([,it])=>['fail','skip'].includes(state(it.id)))
 if(!whole&&!halt&&stuck&&start.length>first.length){
  again=`앞 단계 "${stuck[1].name}"가 혼자서는 통과하지 못해 그룹 처음부터 실행했습니다. `
  first=start
  await lead()
 }
 if(!halt){
  const result=await run(group,item,true)
  result.before=first.map(([,it])=>it.name)
  result.again=again
  // What these steps made is put away again: the group's tidying steps for the values made just now.
  const ran=[...first.map(([,it])=>it),item].filter(it=>state(it.id)==='pass')
  const made=new Set(ran.flatMap(it=>Object.keys(it.save||{})))
  result.after=[]
  for(const it of group.items.slice(group.items.indexOf(item)+1)){
   if(halt)break
   if(!it.tidy||!made.has(it.tidy)||byHandOnly(it))continue
   const tidied=await run(group,it,false)
   if(tidied.state==='pass')Object.keys(it.save||{}).forEach(name=>made.add(name))
   result.after.push(it.name+(tidied.state==='pass'?'':` (${words[tidied.state]||tidied.state})`))
  }
  paint(item.id)
 }
 running=false
 $('stop').hidden=true
 keep()
 // Open cards show what would be sent with the values known now.
 document.querySelectorAll('#items .atItem[open]').forEach(node=>paint(node.id.slice(5)))
}

const state=id=>results[id]?.state
// How a service stands, from its items' results. "No key" is not a failure: the development
// server has no keys for sending, on purpose.
function standing(svc){
 const items=reaching(svc.id).map(([,item])=>item),auto=items.filter(item=>!byHandOnly(item)),t=tally(items)
 let now='idle'
 if(!items.length)now='none'
 else if(t.fail+t.skip)now='fail'
 else if((svc.unset||[]).some(id=>state(id)==='pass'))now='unset'
 else if(!auto.length)now='manual'
 else if(auto.every(item=>state(item.id)==='pass'))now='ok'
 else if(t.pass)now='part'
 const later=all().filter(([,item])=>(item.later||[]).includes(svc.id)).length
 return {now,auto:auto.length,byHand:items.length-auto.length,later,...t}
}
function board(){
 const row=svc=>{
  const s=standing(svc)
  return `<tr data-now="${s.now}"><th><button data-service="${esc(svc.id)}">${esc(svc.name)}</button></th><td>${svc.kind==='engine'?'서버 안의 엔진':'다른 회사 서비스'}</td><td><b>${stateWords[s.now]}</b></td><td>자동 ${s.auto}개 중 통과 ${s.pass}${s.fail+s.skip?` · 실패 ${s.fail+s.skip}`:''}${s.byHand?` · 수동 ${s.byHand}`:''}${s.later?` · 응답 뒤에 이어서 쓰는 API ${s.later}`:''}</td></tr>`
 }
 $('status').hidden=view!=='service'
 $('status').innerHTML=view!=='service'?'':`<details class="atFold" data-fold="외부 서비스 상태"${folded.has('외부 서비스 상태')?'':' open'}><summary><b>외부 서비스 상태</b></summary><table class="atBoard"><tbody>${services.map(row).join('')}</tbody></table></details>`
}
function tally(items){
 const t={pass:0,fail:0,skip:0,manual:0,total:items.length}
 for(const item of items)if(state(item.id) in t)t[state(item.id)]++
 return t
}
function counts(){
 const everything=all().map(([,item])=>item),t=tally(everything)
 const ms=everything.reduce((sum,item)=>sum+(results[item.id]?.ms||0),0)
 $('summary').textContent=`전체 ${t.total}개 · 통과 ${t.pass} · 실패 ${t.fail} · 건너뜀 ${t.skip} · 수동 ${t.manual} · 아직 ${t.total-t.pass-t.fail-t.skip-t.manual} · 응답 시간 합계 ${(ms/1000).toFixed(1)}초`
 const side=(label,items,i)=>{
  const g=tally(items),bad=g.fail+g.skip
  return `<button data-group="${i}" ${shown===i?'aria-current="true"':''}><span>${esc(label)}</span><i class="${bad?'bad':g.pass?'good':''}">${bad?'✖ '+bad:g.pass?'✔ '+g.pass:''}<small>${items.length}</small></i></button>`
 }
 const tabs=`<div class="atViews"><button data-view="group" ${view==='group'?'aria-current="true"':''}>기능별</button><button data-view="service" ${view==='service'?'aria-current="true"':''}>외부 서비스별</button></div>`
 const pick=(name,id,items)=>{
  const now=id?standing(services.find(s=>s.id===id)).now:''
  return `<button data-service="${esc(id)}" ${service===id?'aria-current="true"':''}><span>${esc(name)}</span><i class="${now==='fail'?'bad':now==='ok'?'good':''}">${id?stateWords[now]:''}<small>${items.length}</small></i></button>`
 }
 $('groups').innerHTML=tabs+(view==='group'
  ?side('전체',everything,-1)+groups.map((g,i)=>side(g.group,g.items,i)).join('')
  :pick('외부 API 전체','',reaching(''))+services.map(s=>pick(s.name,s.id,reaching(s.id))).join(''))
 board()
}
// Speech inside a reply is base64 WAV text. It is looked for everywhere in the reply, so every
// API that answers with sound can be heard here, without a mark in the catalog.
const isWav=v=>typeof v==='string'&&v.length>200&&v.startsWith('UklGR')
function wavSeconds(wav){
 try{
  const head=atob(wav.slice(0,60)),rate=head.charCodeAt(28)|head.charCodeAt(29)<<8|head.charCodeAt(30)<<16|head.charCodeAt(31)<<24
  return rate>0?(wav.length*3/4-44)/rate:0
 }catch{return 0}
}
const wavNote=wav=>`(음성 ${wavSeconds(wav).toFixed(1)}초 · 위에서 들어 보기)`
function sounds(data,path=[],found=[]){
 if(!data||typeof data!=='object')return found
 for(const [key,v] of Object.entries(data)){
  if(isWav(v)){
   // What the sound says: the text beside it. In a practice turn "voice" reads the question,
   // "audio" reads the answer given to what was heard.
   const text=name=>typeof data[name]==='string'&&data[name]&&!isWav(data[name])?data[name].slice(0,200):''
   const about=key==='voice'&&text('question')?['질문',text('question')]
    :text('answer')?['답',text('answer')]:text('text')?['글',text('text')]:text('question')?['질문',text('question')]:['','']
   found.push({path:[...path,key].join('.'),wav:v,kind:about[0],text:about[1],heard:key==='audio'?text('heard'):''})
  }else sounds(v,[...path,key],found)
 }
 return found
}
function listen(received){
 const list=sounds(received)
 if(!list.length)return ''
 return `<div class="atSounds"><b>들어 보기 ${list.length}개</b>${list.map(s=>`<div><audio controls preload="none" src="data:audio/wav;base64,${s.wav}"></audio>
  <span>${s.kind?`<i>${s.kind}</i> ${esc(s.text)}`:''}${s.heard?` <small>알아들은 말: ${esc(s.heard)}</small>`:''} <code>${esc(s.path)} · ${wavSeconds(s.wav).toFixed(1)}초</code></span></div>`).join('')}</div>`
}
function card(group,item){
 const r=results[item.id]||{},open=r.state==='fail'||r.state==='skip'
 const show=v=>esc(typeof v==='string'?v:JSON.stringify(v,null,1))
 let filled
 try{filled={path:preview(item.path),...preview(JSON.parse(edits[item.id]??JSON.stringify(request(item))))}}catch{filled='보낼 내용이 JSON이 아닙니다.'}
 const lacking=asked(item).filter(name=>!(name in known)).map(name=>[name,maker(group,item,name)])
 return `<details class="atItem" id="item-${esc(item.id)}" data-state="${r.state||''}" ${open?'open':''}>
 <summary><b class="atMark" title="${words[r.state]||'아직 실행 전'}">${marks[r.state]||'·'}</b><span class="atName">${esc(item.name)}${uses(item).length?` <small class="atOut" title="외부: ${esc(uses(item).map(label).join(', '))}">외부</small>`:''}</span>
  <code><em data-m="${item.method}">${item.method}</em> ${esc(item.path)}${item.label?` <u>${esc(item.label)}</u>`:''}${item.tidy?' <u>정리 단계</u>':''}</code>
  <span class="atStat">${r.status?r.status+' · ':''}${r.ms!==undefined?(r.ms/1000).toFixed(2)+'초':''}</span></summary>
 <div class="atInner"><p>${esc(item.desc)}</p>
  ${uses(item).length?`<p class="atUses">외부: ${uses(item).map(id=>`<b>${esc(label(id))}</b>`).join(' ')}</p>`:''}
  ${(item.later||[]).length?`<p class="atUses">응답 뒤에 이어서: ${item.later.map(id=>`<b>${esc(label(id))}</b>`).join(' ')} (대기열에 넣고 서버가 나중에 보냄)</p>`:''}
  ${item.note?`<p class="atNote">알아 둘 점: ${esc(item.note)}</p>`:''}
  ${item.mode==='manual'?`<p class="atNote">자동 실행에서 뺀 이유: ${esc(item.why)}</p>`:''}
  ${r.reason?`<p class="atReason" data-state="${r.state}">${words[r.state]||''}: ${esc(r.reason)}</p>`:''}
  ${r.before?.length?`<p class="atNote">${esc(r.again||'')}먼저 실행한 앞 단계 ${r.before.length}개: ${r.before.map(esc).join(' → ')}</p>`:''}
  ${r.after?.length?`<p class="atNote">이어서 실행한 정리 단계 ${r.after.length}개: ${r.after.map(esc).join(' → ')}</p>`:''}
  ${listen(r.received)}
  <div class="atCols"><label>보낼 내용 (고쳐서 다시 보낼 수 있습니다)<textarea data-edit="${esc(item.id)}" spellcheck="false" rows="6">${esc(edits[item.id]??JSON.stringify(request(item),null,1))}</textarea></label>
  <label>${r.sent?'실제로 보낸 내용 (값이 채워짐)':'값을 채운 내용 (지금 알고 있는 값)'}<pre>${show(r.sent||filled)}</pre>${lacking.length&&!r.sent?`<small>아직 없는 값: ${lacking.map(([name,from])=>esc(name)+(from?` ← ${esc(from[1].name)}`:'')).join(', ')}. 실행하면 앞 단계가 먼저 돌아 채워집니다.</small>`:''}</label>
  <label>받은 내용<pre>${r.received!==undefined?esc(typeof r.received==='string'?r.received:JSON.stringify(r.received,(k,v)=>isWav(v)?wavNote(v):v,1)):'아직 실행하지 않았습니다.'}</pre></label></div>
  <p class="atMeta">기대: 상태 코드 ${(item.expect?.status||[200]).join(', ')}${item.expect?.has?' · 응답에 '+item.expect.has.map(esc).join(', '):''}${item.expect?.type?' · 종류 '+esc(item.expect.type):''}
   · 로그인: ${({store:'매장 계정',admin:'관리센터',none:'없음'})[item.auth||group.auth]} · <span>${esc(item.id)}</span></p>
  <button data-run="${esc(item.id)}">${item.method==='WS'?'연결 확인':'이 API만 실행'}</button>${group.items.indexOf(item)>0&&item.method!=='WS'?` <button data-run="${esc(item.id)}" data-whole="1" title="값만으로는 안 되고 앞 단계가 해 둔 일이 필요할 때">처음부터 여기까지 실행</button>`:''}</div></details>`
}
// What a closed section still has to say: how many, and how they went.
function brief(items){
 const t=tally(items)
 return `${t.total}개`+(t.pass?` · 통과 ${t.pass}`:'')+(t.fail+t.skip?` · <i>실패 ${t.fail+t.skip}</i>`:'')+(t.manual?` · 수동 ${t.manual}`:'')
}
function draw(){
 counts()
 const byService=view==='service'
 const list=byService?reaching(service):shown<0?all():groups[shown].items.map(item=>[groups[shown],item])
 const only=$('failed').checked
 const chosen=services.find(s=>s.id===service)
 $('about').textContent=byService
  ?(chosen?chosen.about:'서버 밖의 엔진이나 다른 회사 서비스에 닿는 API만 모았습니다. 왼쪽에서 서비스를 고르면 그 서비스만 봅니다.')+' 테스트는 이 API가 들어 있는 그룹을 통째로 실행합니다(준비와 정리 단계가 함께 돌아야 해서).'
  :shown<0?'서버의 모든 API입니다. 왼쪽에서 그룹을 고르면 그 그룹만 봅니다.':groups[shown].about||''
 $('runGroup').disabled=!byService&&shown<0
 $('runGroup').textContent=byService?(chosen?'이 서비스 테스트':'외부 API 전체 테스트'):'이 그룹 테스트'
 const rows=list.filter(([,item])=>!only||['fail','skip'].includes(state(item.id)))
 if(!rows.length){$('items').innerHTML='<p class="atEmpty">보여 줄 항목이 없습니다.</p>';return}
 if(!byService&&shown>=0){$('items').innerHTML=rows.map(pair=>card(...pair)).join('');return}
 const parts=new Map()
 for(const [g,item] of rows)parts.set(g,[...(parts.get(g)||[]),item])
 $('items').innerHTML='<p class="atFoldAll"><button data-fold-all="1">모두 접기</button><button data-fold-all="">모두 펴기</button></p>'+[...parts].map(([g,items])=>
  `<details class="atFold" data-fold="${esc(g.group)}"${folded.has(g.group)?'':' open'}><summary><h3>${esc(g.group)}</h3><span>${brief(items)}</span></summary>${items.map(item=>card(g,item)).join('')}</details>`).join('')
}
function paint(id){
 const node=document.getElementById('item-'+id),pair=all().find(([,item])=>item.id===id)
 if(!node||!pair)return
 const wasOpen=node.open,holder=document.createElement('div')
 holder.innerHTML=card(...pair)
 if(wasOpen)holder.firstElementChild.open=true
 const fold=node.closest('.atFold')
 node.replaceWith(holder.firstElementChild)
 if(fold)fold.querySelector('summary span').innerHTML=brief([...fold.querySelectorAll('details[id]')].map(n=>({id:n.id.slice(5)})))
}
function keep(){
 try{sessionStorage.setItem('apiTestResults',JSON.stringify(results));sessionStorage.setItem('apiTestKnown',JSON.stringify(known))}catch{}
}
function table(){
 return ['| 그룹 | 결과 | 이름 | 주소 | 상태 코드 | 시간(초) | 이유 |','|---|---|---|---|---|---|---|',
  ...all().map(([g,item])=>{const r=results[item.id]||{};return `| ${g.group} | ${words[r.state]||'-'} | ${item.name} | ${item.method} ${item.path}${item.label?' ('+item.label+')':''} | ${r.status||''} | ${r.ms!==undefined?(r.ms/1000).toFixed(2):''} | ${(r.reason||'').replace(/\|/g,'/')} |`})].join('\n')
}

async function admin(){
 const box=$('adminState')
 try{
  const status=await (await fetch('/policy-auth/status')).json()
  adminUser=status.user
 }catch{adminUser=null}
 if(adminUser){box.innerHTML=`관리센터: <b>${esc(adminUser.login)}</b> 로그인됨`;return}
 box.innerHTML='<form id="adminForm">관리센터 로그인 <input name="login" placeholder="아이디" autocomplete="username" required><input name="password" type="password" placeholder="비밀번호" autocomplete="current-password" required><button>로그인</button><span role="status"></span></form>'
 $('adminForm').onsubmit=async e=>{
  e.preventDefault()
  const f=e.target,note=f.querySelector('span')
  const res=await fetch('/policy-auth/login',{method:'POST',headers:{'Content-Type':'application/json','x-cg-policy':'1'},body:JSON.stringify({login:f.login.value,password:f.password.value})})
  if(res.ok)return admin()
  note.textContent=(await res.json().catch(()=>({}))).detail||'로그인하지 못했습니다.'
 }
}

const localSample=document.body.dataset.localSample==='1'
async function start(){
 const res=await fetch('/api/api-test/catalog')
 if(!res.ok){
  $('summary').innerHTML='개발 서버에서 테스트 계정으로 로그인했을 때만 열립니다. <a href="/app?id">매장 아이디로 로그인하기</a>'
  document.querySelector('.atTools').hidden=true
  return
 }
 const loaded=await res.json()
 groups=loaded.groups
 services=loaded.services||[]
 // Values earlier steps made stay for this tab, so a single API can run again without them.
 try{known={...JSON.parse(sessionStorage.getItem('apiTestKnown')||'{}'),...builtins()}}catch{known=builtins()}
 try{results=JSON.parse(sessionStorage.getItem('apiTestResults'))||{}}catch{results={}}
 await admin()
 draw()
 if(!localSample)setupVoiceDiagnosis(()=>running)
}
const choose=e=>{
 const b=e.target.closest('[data-group],[data-view],[data-service]')
 if(!b)return
 if(b.dataset.view)view=b.dataset.view
 else if(b.dataset.service!==undefined){view='service';service=b.dataset.service}
 else shown=+b.dataset.group
 draw();scrollTo(0,0)
}
$('groups').onclick=choose
$('status').onclick=choose
// A section stays closed or open across redraws and reloads of this tab.
document.addEventListener('toggle',e=>{
 const title=e.target.dataset?.fold
 if(!title)return
 e.target.open?folded.delete(title):folded.add(title)
 try{sessionStorage.setItem('apiTestFolded',JSON.stringify([...folded]))}catch{}
},true)
$('items').onclick=async e=>{
 const every=e.target.dataset.foldAll
 if(every!==undefined){document.querySelectorAll('#items .atFold').forEach(n=>{n.open=!every});return}
 const id=e.target.dataset.run
 if(!id||running)return
 const [group,item]=all().find(([,it])=>it.id===id)
 if(item.mode==='manual'&&!confirm(`자동 실행에서 뺀 API입니다.\n\n${item.why}\n\n그래도 실행할까요?`))return
 await runOne(group,item,!!e.target.dataset.whole)
}
$('items').oninput=e=>{if(e.target.dataset.edit)edits[e.target.dataset.edit]=e.target.value}
$('failed').onchange=draw
$('stop').onclick=()=>{halt=true}
$('runAll').onclick=()=>{
 if(!confirm('모든 API를 실행합니다. 로그인한 매장과 개발 DB의 데이터가 실제로 바뀝니다. 계속할까요?'))return
 known=builtins()
 runMany(all())
}
$('runGroup').onclick=()=>{
 if(view!=='service')return shown>=0&&runMany(groups[shown].items.map(item=>[groups[shown],item]))
 // A service's items need the steps before them (sign-in values, uploaded material) and the
 // tidying after them, so their whole groups run, in the catalog's order.
 const whole=groups.filter(g=>g.items.some(item=>service?uses(item).includes(service):uses(item).length))
 if(!whole.length)return
 if(!confirm(`${service?label(service):'외부 API'}에 닿는 API가 들어 있는 그룹 ${whole.length}개를 통째로 실행합니다.\n\n${whole.map(g=>g.group).join(', ')}\n\n로그인한 매장과 개발 DB의 데이터가 실제로 바뀝니다. 계속할까요?`))return
 known=builtins()
 runMany(whole.flatMap(g=>g.items.map(item=>[g,item])))
}
$('clear').onclick=()=>{results={};edits={};known=builtins();keep();draw()}
$('copy').onclick=async()=>{await navigator.clipboard.writeText(table());$('copy').textContent='복사했습니다';setTimeout(()=>$('copy').textContent='결과 표 복사',1500)}
$('save').onclick=()=>{
 const rows=all().map(([g,item])=>({group:g.group,id:item.id,name:item.name,method:item.method,path:item.path,label:item.label,uses:uses(item),...results[item.id]}))
 const link=document.createElement('a')
 link.href=URL.createObjectURL(new Blob([JSON.stringify({at:new Date().toISOString(),host:location.host,services:services.map(s=>({id:s.id,name:s.name,...standing(s)})),rows},null,1)],{type:'application/json'}))
 link.download=`api-test-${builtins().today}.json`
 link.click()
 URL.revokeObjectURL(link.href)
}
if(localSample){
 setupVoiceDiagnosis(()=>running,true)
 // Do not request the authenticated catalog when only playing the public sample.
 function openCatalog(){
  if(location.hash==='#voice')return
  window.removeEventListener('hashchange',openCatalog)
  start()
 }
 window.addEventListener('hashchange',openCatalog)
 openCatalog()
}else start()
