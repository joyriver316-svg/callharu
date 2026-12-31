// Store-specific practice is opt-in. Never reuse a selection across sectors.
const shopPanel=(()=>{
 const $=id=>document.getElementById(id)
 const room=$('shopRoom'), pick=$('shopPick'), edit=$('shopEdit'), form=$('shopForm')
 const fields=$('shopFields'), status=$('shopStatus'), player=$('shopPlayer')
 let sector='', data, ticket=0, savingShop=false, pendingId=''
 const templates=()=>$('shopMode').value==='templates'
 const current=()=>data.shops.find(s=>s.id===edit.value)
 const selected=()=>$('collectQuestionLabel').hidden||sector!==$('sector').value?'':pick.value
 function notice(msg,error=false){
  status.textContent=msg
  status.classList.toggle('error',error)
 }
 function stop(){player.pause();player.removeAttribute('src');player.hidden=true}
 function input(name,label,value='',type='text',hint=''){
  const wrap=document.createElement('label'), field=document.createElement('input')
  wrap.append(label,field)
  field.type=type
  field.name=name
  field.value=value
  field.placeholder=hint
  field.maxLength=120
  if(type==='number'){field.min=1;field.max=name.endsWith('분')?1440:99999999}
  if(name==='name'){field.required=true;field.maxLength=40}
  fields.append(wrap)
 }
 function paint(){
  stop()
  fields.replaceChildren()
  $('shopClips').replaceChildren()
  edit.hidden=templates()
  $('shopHelp').textContent=templates()?'중괄호 안의 변수는 유지하세요. 저장하면 이 업종 전체 매장에서 바뀐 문장만 다시 합성합니다.':'빈 항목은 매장 확인이 필요하다고 안내합니다. 영업시간은 영업일 공통이며 임시휴무가 정기휴무보다 우선합니다.'
  if(templates()){
   for(const [key,value] of Object.entries(data.templates))input(key,key,value)
   return
  }
  const shop=current(), facts=shop?.facts||{}
  input('name','매장명',shop?.name)
  const label=document.createElement('label'), days=document.createElement('select')
  days.name='휴무'
  days.add(new Option('미등록',''))
  days.add(new Option('정기 휴무 없음','없음'))
  for(const d of '월화수목금토일')days.add(new Option('매주 '+d+'요일',d))
  days.add(new Option('여러 요일 직접 입력','복수'))
  const custom=document.createElement('input')
  custom.name='days';custom.placeholder='예) 월화';custom.maxLength=6
  days.value=facts.휴무||''
  if(days.selectedIndex<0){days.value='복수';custom.value=facts.휴무}
  days.onchange=()=>{custom.hidden=days.value!=='복수';custom.required=!custom.hidden}
  days.onchange()
  label.append('정기 휴무',days,custom);fields.append(label)
  for(const key of ['시작','종료'])input(key,'영업 '+key,facts[key],'time')
  input('임시휴무','임시휴무일 · 쉼표로 구분',facts.임시휴무,'text','YYYY-MM-DD')
  input('위치','위치',facts.위치)
  input('주차','주차 안내 문장',facts.주차)
  if(sector==='숙박업')input('입퇴실안내','입퇴실 안내 문장',facts.입퇴실안내)
  for(const key of data.services){
   input(key+'가격',key+' 가격(원)',facts[key+'가격'],'number')
   input(key+'분',key+' 소요 시간(분)',facts[key+'분'],'number')
  }
  for(const [item,text] of Object.entries(shop?.answers||{})){
   const btn=document.createElement('button')
   btn.type='button';btn.textContent='▶ '+item+' · '+text
   btn.onclick=()=>{
    player.src='/quality/shops/audio?'+new URLSearchParams({sector,shop:shop.id,item})
    player.hidden=false
    player.play().catch(()=>notice('저장된 음성을 재생할 수 없습니다.',true))
   }
   $('shopClips').append(btn)
  }
 }
 async function load(id,scope=$('sector').value){
  const n=++ticket
  sector=scope
  data=null
  pick.replaceChildren(new Option('업종 예시 · 매장 미선택',''))
  pick.disabled=true
  $('shopNote').textContent='목록 확인 중…'
  try{
   const res=await fetch('/quality/shops?'+new URLSearchParams({sector}))
   if(!res.ok)throw Error()
   const result=await res.json()
   if(n!==ticket)return
   data=result
   edit.replaceChildren(new Option('＋ 신규 매장',''))
   for(const s of data.shops){
    for(const select of [edit,pick])select.add(new Option(s.name,s.id))
   }
   pick.value=edit.value=data.shops.some(s=>s.id===id)?id:''
   $('shopNote').textContent=id&&!pick.value?'매장을 찾지 못했습니다. 다시 선택하세요.':'미선택 시 기존 고정 답변을 사용합니다.'
   pick.disabled=!!active||saving||!$('model').value.endsWith('_live')
   return true
  }catch{
   if(n===ticket){$('shopNote').hidden=false;$('shopNote').textContent='목록 조회 실패 · 연결 확인을 눌러 주세요.'}
   return false
  }
 }
 function sync(busy){
  if(location.hash!=='#s01')return
  const local=practiceMic(),enabled=!$('collectQuestionLabel').hidden
  $('shopBar').hidden=!local
  $('shopModeHint').hidden=!local||enabled
  if(!enabled&&!busy)pick.value=''
  $('shopModeHint').textContent=$('model').value.endsWith('_live')?'매장을 선택하면 자동 최적화로 전환됩니다.':'매장 상담은 Qwen 생성 중 재생 모델에서 사용할 수 있습니다.'
  $('shopNote').hidden=!enabled||!!pick.value
  if(local&&sector!==$('sector').value){load(pendingId);pendingId=''}
  pick.disabled=busy||!data||!$('model').value.endsWith('_live')
 }
 async function manage(mode,scope){
  const id=sector===scope?pick.value:''
  if(!await load(id,scope))return false
  $('shopTitle').textContent=scope+' · 매장 응답 관리'
  $('shopMode').value=mode
  paint();notice('')
  return true
 }
 edit.onchange=()=>{paint();notice('')}
 $('shopClose').onclick=()=>room.close()
 room.oncancel=e=>{if(savingShop)e.preventDefault()}
 room.onclose=stop
 pick.onchange=()=>{if(pick.value)$('micBuffer').value='intent';$('consent').checked=false;controls()}
 form.onsubmit=async e=>{
  e.preventDefault()
  if(savingShop||!data)return
  const values=Object.fromEntries(new FormData(form))
  const payload={sector}
  const savedScope=sector
  if(templates()){
   payload.templates=values;payload.version=data.version
  }else{
   const {name,days,...facts}=values
   if(facts.휴무==='복수')facts.휴무=days
   Object.assign(payload,{name,facts,id:current()?.id,version:current()?.version})
  }
  savingShop=true
  stop()
  $('toolSector').disabled=true
  $('shopControls').disabled=true
  notice('변경된 음성 합성 중 · 완료 후 적용됩니다.')
  try{
   const res=await fetch('/quality/shops',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
   const info=await res.json()
   if(!res.ok)throw Error(info.detail||'저장 실패')
   $('consent').checked=false
   if(info.id&&location.hash==='#shops'&&$('sector').querySelector('option')&&[...$('sector').options].some(o=>o.value===sector)){
    $('sector').value=sector;sectorExamples();$('micBuffer').value='intent'
   }
   if(sector!==savedScope||!['#shops','#templates'].includes(location.hash))return
   if(!await load(info.id||pick.value,savedScope))throw Error('저장 완료 · 목록을 다시 열어 주세요.')
   paint()
   notice('저장 완료 · 음성 갱신 '+info.updated.length+'개'+(info.updated.length?' ('+[...new Set(info.updated)].join(', ')+')':'')+' · 제거 '+info.removed+'개')
  }catch(e){notice(e.message,true)}
  finally{$('toolSector').disabled=false;savingShop=false;$('shopControls').disabled=false;controls()}
 }
 return {sync,selected,manage,repeat(id){pendingId=id;sector=''}}
})()
window.shopReady=true
el('refresh').addEventListener('click',()=>{if(practiceMic()&&!active)shopPanel.repeat(shopPanel.selected());controls()})
