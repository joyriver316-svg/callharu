// The trial call by industry, as text (docs/callback/design.md): the same prompt and the same
// language model as the phone call, and how long each answer took. Development server only.
const $=id=>document.getElementById(id)
let talk=null
async function api(path,body){
 const res=await fetch('/api/callback-test/'+path,body?{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 const data=await res.json().catch(()=>({}))
 if(!res.ok)throw Object.assign(Error(data.detail||'요청을 처리하지 못했습니다.'),{status:res.status})
 return data
}
function say(who,text,note){
 const p=document.createElement('p')
 p.className=who;p.textContent=text
 if(note){const s=document.createElement('small');s.textContent=note;p.append(s)}
 $('lines').append(p);$('lines').scrollTop=$('lines').scrollHeight
}
async function fresh(){
 $('lines').textContent='';talk=null
 try{
  const made=await api('start',{sector:$('sector').value,model:$('by').value})
  talk=made.id
  $('prompt').textContent=made.prompt
  $('length').textContent='기본 프롬프트 '+made.characters.toLocaleString()+'자'
  say('haru',made.greeting)
  $('text').focus()
 }catch(e){say('note',e.message)}
}
$('ask').onsubmit=async e=>{
 e.preventDefault()
 const text=$('text').value.trim(),button=$('ask').querySelector('button')
 if(!text||!talk||button.disabled)return
 button.disabled=true;$('text').value=''
 say('guest',text)
 try{
  const got=await api('say',{id:talk,text})
  say('haru',got.answer,got.seconds.toFixed(2)+'초')
 }catch(e){say('note',e.message)}
 button.disabled=false;$('text').focus()
}
const time=at=>new Date(at*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
async function calls(){
 const box=$('calls')
 try{
  const {calls}=await api('calls')
  box.textContent=''
  if(!calls.length){box.textContent='아직 체험 전화가 없습니다.';return}
  for(const c of calls){
   const item=document.createElement('details'),head=document.createElement('summary')
   head.textContent=`${time(c.started)} · ${c.sector} · 끝자리 ${c.phone} · ${c.seconds}초`
   item.append(head)
   if(c.audio){
    const audio=document.createElement('audio')
    audio.controls=true;audio.preload='none';audio.src='/api/callback-test/calls/'+c.id+'/audio'
    item.append(audio)
   }
   const lines=document.createElement('div')
   lines.className='cbLines small'
   for(const t of c.turns){const p=document.createElement('p');p.className=t.role;p.textContent=t.text;lines.append(p)}
   item.append(lines);box.append(item)
  }
 }catch(e){box.textContent=e.message}
}
$('fresh').onclick=fresh
$('sector').onchange=fresh
$('by').onchange=fresh
$('reload').onclick=calls
api('sectors').then(info=>{
 for(const name of info.sectors)$('sector').append(new Option(name))
 for(const o of $('by').options){o.textContent+=' ('+info.names[o.value]+')';o.disabled=!info.models[o.value]}
 if($('by').selectedOptions[0].disabled)$('by').value=([...$('by').options].find(o=>!o.disabled)||$('by').options[0]).value
 $('model').textContent=''
 $('notice').textContent=info.key
  ?(info.calls?'홈페이지의 "전화 받기"로 등록된 번호에 체험 전화를 걸 수 있습니다.':'글자 테스트만 됩니다. 이 서버에서는 체험 전화를 걸 수 없습니다.')
  :'이 서버에 SiliconFlow 키(SILICONFLOW_API_KEY)가 없어 답변을 받을 수 없습니다.'
 $('callsCard').hidden=!info.calls   // the recordings are on the server that took the calls
 fresh();if(info.calls)calls()
}).catch(e=>{$('notice').textContent=e.status===401?'고객 화면에 테스트 계정으로 로그인한 뒤 다시 열어 주세요.':e.status===404?'테스트 계정만 쓸 수 있는 화면입니다.':e.message})
