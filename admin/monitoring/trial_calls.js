// The trial conversations and their steps (admin/monitoring/trial_calls.py).
const $=id=>document.getElementById(id)
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
const sec=v=>v==null?'-':v.toFixed(2)+'초'
const when=at=>new Date(at*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'})
const ways={phone:'전화',mic:'마이크',text:'글자'},engines={api:'API(네이버)',own:'자체 엔진',llm:'LLM(OpenAI)'}
const kinds={start:'시작',stt:'음성 인식',llm:'답변 모델',tts:'음성 변환',response:'응답 시간',barge:'끼어들기',dropped:'버린 소리',passed:'넘어감',fixed:'정해진 문장',silence:'침묵',end:'끝'}
async function get(path){
 const res=await fetch(path,{headers:{'X-CG-Policy':'1'}})
 const data=await res.json().catch(()=>({}))
 $('signin').hidden=res.status!==401
 if(!res.ok)throw Error(data.detail||'불러오지 못했습니다.')
 return data
}
async function list(){
 const body=$('list').tBodies[0]
 body.textContent='';$('empty').textContent='불러오고 있습니다.'
 try{
  const {calls}=await get('/project-trials/list')
  $('empty').textContent=calls.length?'':'아직 체험 대화가 없습니다.'
  for(const c of calls){
   const tr=el('tr')
   for(const [text,cls] of [['#'+c.id],[when(c.started)],[c.sector],[ways[c.way]||'-'],[c.model||'-'],[engines[c.engine]||'-'],[c.seconds+'초','n'],[c.turns,'n'],
     [sec(c.response),'n'+(c.response>4?' slow':'')],[sec(c.stt),'n'],[sec(c.llm),'n'],[sec(c.tts),'n'],[c.failed||'','n'+(c.failed?' bad':'')],[c.ended||'']])tr.append(el('td',text,cls))
   tr.onclick=()=>{for(const r of body.rows)r.removeAttribute('aria-selected');tr.setAttribute('aria-selected','true');open(c.id)}
   body.append(tr)
  }
 }catch(e){$('empty').textContent=e.message}
}
function about(e){
 // (what was used, what it carried) for one step
 if(e.kind==='start')return [e.stt+' / '+e.tts,(ways[e.way]||'')+' · 모델 '+e.model+' · 음성 '+(engines[e.engine]||e.engine)]
 if(e.kind==='stt')return [e.engine,(e.text?'"'+e.text+'"':'(알아듣지 못함)')+' · 소리 '+e.audio+'초'+(e.error?' · '+e.error:'')]
 if(e.kind==='tts')return [e.engine,'"'+e.text+'"'+(e.audio?' · 소리 '+e.audio+'초':'')+(e.error?' · '+e.error:'')]
 if(e.kind==='llm')return [e.model+' ('+e.host+')',e.ok?'"'+e.answer+'"':'실패: '+e.error]
 if(e.kind==='response')return ['','손님 말이 끝난 때부터 하루 소리가 나오기까지 (말 끝 판정 '+e.tail+'초 포함)']
 if(e.kind==='end')return ['',e.reason+' · 전체 '+e.seconds+'초']
 return ['',(e.text?'"'+e.text+'" · ':'')+(e.note||'')+(e.audio?' · 소리 '+e.audio+'초':'')]
}
async function open(id){
 let c
 try{c=await get('/project-trials/'+id)}catch(e){alert(e.message);return}
 const r=c.record||{}
 $('detail').hidden=false
 $('title').textContent='#'+c.id+' · '+c.sector+' · '+when(c.started)
 $('facts').textContent=''
 for(const [k,v] of [['방법',ways[c.way]||'-'],['모델',c.model||'-'],['음성',engines[c.engine]||'-'],['끝자리',c.phone],['길이',c.seconds+'초'],['평균 응답',sec(c.response)],['끝난 이유',c.ended||'-']]){
  const s=el('span');s.append(el('b',k+' '),v);$('facts').append(s)
 }
 $('audio').hidden=!c.audio
 if(c.audio)$('audio').src='/project-trials/'+id+'/audio'
 $('vars').textContent=r.variables?Object.entries(r.variables).map(([k,v])=>'{'+k+'} = '+v).join('\n'):'(이 대화는 로그를 남기기 전의 것입니다)'
 $('prompt').textContent=r.prompt||''
 const body=$('steps').tBodies[0]
 body.textContent=''
 if(!(r.events||[]).length)for(const t of c.turns||[]){
  const tr=el('tr');tr.append(el('td','','n'),el('td',t.role==='guest'?'손님':'하루'),el('td',''),el('td',t.text),el('td','','n'));body.append(tr)
 }
 for(const e of r.events||[]){
  const tr=el('tr'),[used,text]=about(e),kind=el('td'),what=el('td',text)
  kind.append(el('span',kinds[e.kind]||e.kind,'kind '+e.kind))
  if(e.ok===false)what.className='bad'
  if(e.kind==='llm'){
   const d=el('details');d.append(el('summary','보낸 내용과 설정'))
   d.append(el('pre','설정: '+JSON.stringify(e.settings)+'\n기다린 한도: '+e.timeout+'초 · 응답 코드: '+(e.status??'-')+(e.usage?'\n토큰: '+JSON.stringify(e.usage):'')+'\n\n[system] 기본 프롬프트 (위 참고)\n'+(e.sent||[]).map(m=>'['+m.role+'] '+m.content).join('\n')))
   what.append(d)
  }
  tr.append(el('td',e.at.toFixed(1)+'초','n'),kind,el('td',used),what,el('td',e.seconds!=null&&e.kind!=='end'&&e.kind!=='silence'?sec(e.seconds):'','n'+(e.kind==='response'&&e.seconds>4?' slow':'')))
  body.append(tr)
 }
 $('detail').scrollIntoView({behavior:'smooth',block:'start'})
}
$('reload').onclick=list
list()
