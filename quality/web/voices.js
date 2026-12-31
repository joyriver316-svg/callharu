'use strict'
const voice=id=>el('voice'+id)
const voiceAxes={natural:'자연스러움',pronunciation:'발음 명료도',rhythm:'억양 및 쉼'}
const voiceKeys=()=>Array.from(voice('Choices').querySelectorAll('input:checked'),x=>x.value)
const voiceLabel=r=>voiceModes[r.mode]+' · '+r.rows.map(x=>engines[x.engine]).join(' / ')
const voiceScore=r=>r.rows.map(x=>engines[x.engine]+' '+(x.error?'수신 실패':x.mean!=null?x.mean+'점':'미평가')).join('<br>')
let voiceBusy=false, voiceLines={}
let voiceConfig={available:{},profiles:{}}
const voiceModes={dev:'개발 서버 첫 인사',file:'내 PC 파일',trial:'첫 인사 합성',direct:'직접 합성'}
voice('Mode').value=new URLSearchParams(location.search).get('mode')==='dev'?'dev':'direct'
voice('Choices').innerHTML=Object.entries(engines).map(([key,name])=>
 `<div><label><input type="checkbox" checked value="${key}"> ${name}</label>
 <small id="voiceInfo-${key}"></small>
 <input type="file" accept="audio/*" id="voice-${key}" aria-label="${name} 음성 파일"></div>`).join('')

function voiceSelectDefaults(){
 const direct=voice('Mode').value==='direct'
 for(const box of voice('Choices').querySelectorAll('[type=checkbox]'))
  box.checked=!direct||box.value==='own'||voiceConfig.available[box.value]
}
async function voiceUpdate(form,remove){
 const engine=form.dataset.provider
 if(remove&&!confirm(engines[engine]+' 인증 정보를 이 PC에서 삭제할까요?'))return
 const body=remove?{engine,remove:true}:{engine,values:Object.fromEntries(new FormData(form))}
 for(const b of form.querySelectorAll('button'))b.disabled=true
 try{
  voiceConfig=await api('/direct',body)
  form.reset()
  voice('KeyStatus').textContent=engines[engine]+(remove?' 키 삭제 완료':' 키 등록 완료 · 합성 시 인증 확인')
  voice('Choices').querySelector('[value="'+engine+'"]').checked=!remove
  voice('Consent').checked=false
  voiceOptions()
 }catch(err){voice('KeyStatus').textContent=err.message}
 finally{for(const b of form.querySelectorAll('button'))b.disabled=false}
}
for(const form of voice('Settings').querySelectorAll('form')){
 form.onsubmit=e=>{e.preventDefault();voiceUpdate(form,false)}
 form.querySelector('[data-remove]').onclick=()=>voiceUpdate(form,true)
}
function voiceArchive(){
 if(voice('Mode').value!=='saved')return
 const select=voice('Saved'),previous=select.value
 const runs=db.runs.filter(r=>r.scenario==='S05'&&r.sector===voice('Sector').value&&r.rows.some(x=>x.duration))
 choices('voiceSaved',runs.map(r=>[r.id,num(r.id)+' · '+voiceModes[r.mode]+' · '+r.text.slice(0,45)]))
 if(runs.some(r=>String(r.id)===previous)){select.value=previous;return}
 voice('Result').innerHTML=runs.length?voiceDescribe(runs[0]):'<p>이 업종에 저장된 음성이 없습니다.</p>'
}
voice('Saved').onchange=()=>{
 const row=db.runs.find(r=>r.id===+voice('Saved').value)
 if(row)voice('Result').innerHTML=voiceDescribe(row)
}

function voiceOptions(){
 const mode=voice('Mode').value,file=mode==='file',direct=mode==='direct',keys=voiceKeys()
 const dev=mode==='dev'
 const text=voice('Text').value.trim(),fresh=voice('Fresh').checked
 voice('Settings').hidden=!direct
 voice('Inputs').hidden=mode==='saved'
 voice('Archive').hidden=mode!=='saved'
 voice('Cache').hidden=!direct&&!dev
 voice('Text').readOnly=dev||mode==='trial'
 voice('Start').textContent=file?'파일 비교 시작':direct?'음성 만들기':'비교 음성 만들기'
 const pending=[]
 for(const key of Object.keys(engines)){
  voice('-'+key).hidden=!file
  voice('-'+key).disabled=!keys.includes(key)
  const info=voice('Info-'+key)
  info.hidden=!direct&&!dev
  if(info.hidden)continue
  const server=dev&&key!=='own'
  const profile=server?voiceConfig.development?.[key]:voiceConfig.profiles[key]
  const cached=!fresh&&db.runs.some(r=>r.mode===mode&&r.text===text&&r.rows.some(x=>x.engine===key&&x.profile===profile&&x.duration))
  const status=cached?'저장 음성 재사용':server?'개인 키 불필요':key==='own'?(voiceConfig.available.own?'설치됨':'설치 필요'):(voiceConfig.available[key]?'키 등록됨':'키 필요')
  info.textContent=profile?profile+' · '+status:'확인 중'
  if(!cached&&keys.includes(key))pending.push(key)
 }
 const paid=pending.some(k=>k!=='own')
 voice('Policy').hidden=mode!=='trial'&&!paid
 voice('Terms').textContent=dev?'dev.callharu.kr에 업종과 엔진 선택을 전송합니다. 체험 기록과 합성 음성이 서버에 저장되고 외부 API 비용이 발생할 수 있음에 동의합니다.':direct?'선택한 외부 제공자에게 비교 문장이 전송되고 API 비용이 발생할 수 있음에 동의합니다.':
  '기존 개발 앱에 체험 기록과 합성 음성이 저장되고 외부 API 비용이 발생할 수 있음에 동의합니다.'
 voice('Tip').textContent=file?'같은 문장을 읽은 파일을 엔진별로 선택하세요. 각 0.5~20초, WAV 권장. 문장 일치는 직접 확인하세요.':
  dev?'AI 합성 음성으로 녹음 안내와 업종별 첫 인사만 비교합니다. 자체 음성은 '+qualityHostLabel+'에서 합성합니다. 마이크와 전화는 사용하지 않습니다. 개발 서버 체험 요청 '+pending.filter(k=>k!=='own').length+'건 예정.':
  direct?'AI 합성 음성입니다. 자체 모델만 들어보거나 여러 엔진을 비교하세요. 같은 문장과 설정은 자동 재사용합니다. 외부 요청 '+pending.filter(k=>k!=='own').length+'건 예정.':
  '8030 연결이 필요합니다. 선택한 엔진마다 체험 요청 1건이 발생합니다. 마이크나 전화 연결 없이 녹음 안내와 첫 인사만 받습니다.'
 const missing=pending.filter(k=>(direct||k==='own')&&!voiceConfig.available[k])
 const reason=mode==='saved'?'저장된 실행':!voice('Sector').value?'인사말을 불러오는 중입니다.':
  !keys.length?'엔진을 선택하세요.':!direct&&keys.length<2?'엔진을 두 개 이상 선택하세요.':
  !text?'비교 문장을 입력하세요.':file&&keys.some(k=>!voice('-'+k).files.length)?'선택한 엔진의 파일을 모두 지정하세요.':
  missing.length?missing.map(k=>engines[k]).join(', ')+' 준비 상태를 확인하세요.':
  !voice('Policy').hidden&&!voice('Consent').checked?'비용 안내를 확인하고 동의해 주세요.':''
 voice('Start').disabled=voiceBusy||!!reason
 voice('Status').textContent=reason
}
function voiceReset(){
 voice('Consent').checked=voice('Fresh').checked=false
 const line=voiceLines[voice('Sector').value]||''
 voice('Text').value=voice('Mode').value==='direct'?line.replace(/^이 체험 통화는 녹음됩니다\. /,''):line
 for(const key of Object.keys(engines))voice('-'+key).value=''
 voice('Result').replaceChildren()
 voice('Saved').replaceChildren()
 voiceArchive()
 voiceOptions()
}
voice('Form').oninput=e=>{
 if(e.target===voice('Mode'))voiceSelectDefaults()
 if([voice('Sector'),voice('Mode')].includes(e.target))return voiceReset()
 if(e.target!==voice('Consent'))voice('Consent').checked=false
 voiceOptions()
}
voiceOptions()
Promise.all([api('/voices'),api('/direct').catch(()=>voiceConfig)]).then(([lines,config])=>{
 voiceConfig=config
 voiceLines=lines
 choices('voiceSector',Object.keys(lines).map(s=>[s,s]))
 voiceSelectDefaults()
 voiceReset()
}).catch(()=>voice('Status').textContent='인사말을 불러올 수 없습니다. 페이지를 새로고침하세요.')
function voiceRepeat(r){
 location.hash='s05'
 voice('Sector').value=r.sector
 voice('Mode').value=r.mode
 for(const box of voice('Choices').querySelectorAll('[type=checkbox]'))box.checked=r.rows.some(x=>x.engine===box.value)
 voiceReset()
 if(['file','direct'].includes(r.mode))voice('Text').value=r.text
 voiceOptions()
}

async function voicePCM(key){
 const file=voice('-'+key).files[0], name=engines[key]
 let audio
 try{
  audio=await new OfflineAudioContext(1,1,8000).decodeAudioData(await file.arrayBuffer())
 }catch{throw Error(name+' 파일을 읽을 수 없습니다. WAV 파일을 확인하세요.')}
 if(audio.duration<.5||audio.duration>20)throw Error(name+' 파일은 0.5~20초여야 합니다.')
 const mono=new Float32Array(audio.length)
 for(let channel=0;channel<audio.numberOfChannels;channel++){
  const samples=audio.getChannelData(channel)
  for(let i=0;i<mono.length;i++)mono[i]+=samples[i]/audio.numberOfChannels
 }
 const pcm=new DataView(new ArrayBuffer(mono.length*2))
 let peak=0
 mono.forEach((v,i)=>{
  const n=Math.max(-32768,Math.min(32767,Math.round(v*32768)))
  pcm.setInt16(2*i,n,true)
  peak=Math.max(peak,Math.abs(n))
 })
 if(peak<=80)throw Error(name+' 파일이 무음이거나 너무 작습니다.')
 const bytes=new Uint8Array(pcm.buffer)
 let raw=''
 for(let i=0;i<bytes.length;i+=8192)raw+=String.fromCharCode(...bytes.subarray(i,i+8192))
 return btoa(raw)
}

window.addEventListener('beforeunload',e=>{
 if(voiceBusy){e.preventDefault();e.returnValue=true}
})
voice('Form').onsubmit=async e=>{
 e.preventDefault()
 if(voiceBusy||voice('Start').disabled)return
 const mode=voice('Mode').value
 const data={mode,ref:crypto.randomUUID(),engines:voiceKeys(),sector:voice('Sector').value}
 voiceBusy=voice('Fields').disabled=true
 voice('Settings').hidden=true
 voice('Result').replaceChildren()
 voice('Status').textContent=mode==='file'?'전화 음질로 변환 중…':mode==='direct'?'음성을 준비하는 중입니다…':'엔진별로 첫 인사를 받는 중입니다. 잠시 기다려 주세요.'
 let saved
 try{
  if(mode==='file'){
   data.text=voice('Text').value.trim()
   data.clips={}
   for(const key of data.engines)data.clips[key]=await voicePCM(key)
  }else{
   data.consent=!voice('Policy').hidden&&voice('Consent').checked
   if(mode==='direct'||mode==='dev'){
    data.text=voice('Text').value.trim()
    data.fresh=voice('Fresh').checked
   }
  }
  saved=await api('/voices',data)
  await refreshHistory()
  voice('Result').innerHTML=voiceDescribe(db.runs.find(r=>r.id===saved.id))
  voice('Status').textContent=num(saved.id)+' 저장 완료'
  voice('Result').scrollIntoView({block:'start'})
 }catch(err){
  voice('Status').textContent=saved?'저장되었습니다. 실행 이력을 새로고침하세요.':err.message
 }finally{
  voiceBusy=voice('Fields').disabled=false
  if(mode!=='file'){
   const note=voice('Status').textContent
   voice('Consent').checked=voice('Fresh').checked=false
   voiceOptions()
   voice('Status').textContent=note
  }
 }
}

function voiceCompare(a,b){
 if(a.text!==b.text||a.sector!==b.sector||a.mode!==b.mode)return '업종, 문장 또는 방식이 달라 점수 차이를 계산하지 않았습니다.'
 const differences=[]
 for(const x of a.rows){
  const y=b.rows.find(t=>t.engine===x.engine)
  if(!x.scores||!y?.scores)continue
  const delta=(y.mean-x.mean).toFixed(2)
  differences.push(engines[x.engine]+' '+x.mean+' → '+y.mean+'점 ('+(delta>0?'+':'')+delta+')')
 }
 return differences.length?differences.join(' · '):'두 실행에서 모두 평가한 엔진이 없습니다.'
}
function voiceDescribe(r){
 const text=document.createElement('span')
 text.textContent=r.text
 const count=r.rows.filter(x=>!x.error).length
 const cards=r.rows.map(x=>{
  const name=engines[x.engine]
  if(x.error)return `<article><h3>${name}</h3><p>${x.error}</p></article>`
  const fields=Object.entries(voiceAxes).map(([key,title])=>
   `<label>${title}<select required name="${x.engine}-${key}" aria-label="${name} ${title}">
   <option value="">선택</option>${[1,2,3,4,5].map(n=>`<option value="${n}" ${x.scores?.[key]===n?'selected':''}>${n}점</option>`).join('')}</select></label>`).join('')
  const tips=[]
  if(x.scores?.natural<4)tips.push('다른 음색과 말하기 속도를 비교하세요.')
  if(x.scores?.pronunciation<4)tips.push('상호와 숫자를 소리 나는 대로 풀어 읽어 보세요.')
  if(x.scores?.rhythm<4)tips.push('의미 단위로 문장을 나누고 쉼을 조절하세요.')
  return `<article><h3>${name}</h3><small>${x.profile?x.profile+' · ':''}${x.reused?'저장 음성 · ':''}${x.duration}초 · ${x.mean!=null?'평균 '+x.mean+'점':'미평가'}</small>
  <audio controls preload="none" aria-label="${name}" src="/quality/voices/${r.id}/${x.engine}"></audio>
  ${count>=2?fields:''}<p>${tips.join(' ')}</p></article>`
 }).join('')
 return `<section class="speech" data-voice="${r.id}"><h2>S05 · ${num(r.id)} · ${r.sector} ${badge(r.result)}</h2>
 <div class="stText">${text.innerHTML}</div>
 <p>${count}개 수신 · ${voiceModes[r.mode]} · 1점 매우 낮음 ~ 5점 매우 높음</p>
 <form class="voiceRating"><div class="stPairs voiceCards">${cards}</div>
 <p>${count===1&&r.rows.length===1?'단독 미리 듣기입니다. 비교 평가하려면 엔진을 두 개 이상 선택하세요.':count<2?'비교하려면 두 개 이상의 음성이 필요합니다. 다시 테스트하세요.':count<r.rows.length?'일부 엔진이 실패해 평가 후에도 판정을 보류합니다.':'모든 엔진의 평균이 각각 4점 이상이면 통과합니다.'}</p>
 ${count>=2?'<button class="atPrimary">'+(r.rows.some(x=>x.scores)?'재평가 저장':'평가 저장')+'</button>':''}
 <span role="status"></span></form>
 <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}

document.addEventListener('submit',async e=>{
 const form=e.target
 if(!form.matches('.voiceRating'))return
 e.preventDefault()
 const run=+form.closest('[data-voice]').dataset.voice,scores={}
 for(const [name,value] of new FormData(form)){
  const [engine,axis]=name.split('-')
  scores[engine]??={}
  scores[engine][axis]=+value
 }
 const button=form.querySelector('button')
 button.disabled=true
 let saved=false
 try{
  await api('/ratings',{run,scores})
  saved=true
  await refreshHistory()
  const row=db.runs.find(r=>r.id===run)
  for(const box of document.querySelectorAll(`[data-voice="${run}"]`))box.outerHTML=voiceDescribe(row)
  const pair=Array.from(el('detail').querySelectorAll('[data-voice]'),box=>db.runs.find(r=>r.id===+box.dataset.voice))
  if(pair.length===2&&pair.some(r=>r.id===run)){
   el('detail').querySelector('p').textContent=voiceCompare(...pair)
   el('detail').querySelector('.wrapTable').outerHTML=table(pair)
  }
  for(const box of document.querySelectorAll(`[data-voice="${run}"] [role=status]`))box.textContent=' 평가 저장 완료'
  message(num(run)+' 평가 저장 완료 · '+row.result)
 }catch(err){
  form.querySelector('[role=status]').textContent=saved?'저장되었습니다. 이력을 새로고침하세요.':err.message
  button.disabled=false
 }
})
