'use strict'
const stNames={zipformer:'Zipformer',sensevoice:'SenseVoice'}
const st=id=>el('st'+id)
const stEscape=x=>String(x??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const stPct=x=>(100*x).toFixed(1)+'%'
const stLabel=r=>r.models.map(k=>stNames[k]).join(' · ')
const stScore=r=>r.rows.filter(x=>x.cer!==undefined).map(x=>stNames[x.model]+' '+stPct(x.cer)).join(' / ')||'측정 불가'
let stConfig,stInput='sample',stCapture,stBusy=false,stBlob='',stAudio=null
const stModels=()=>[...document.querySelectorAll('.stChoices input:checked')].map(box=>box.value)
function stControls(){
 const busy=stBusy||!!stCapture
 for(const key of ['Sector','Sample','Mic','Prompt','Answer','Keep','Discard'])st(key).disabled=busy
 st('Record').disabled=stBusy
 st('Run').disabled=busy||!stConfig||!stModels().length||(stInput==='mic'&&!stAudio)||!st('Answer').value.trim()
 for(const box of document.querySelectorAll('.stChoices input'))box.disabled=busy||!stConfig?.installed.includes(box.value)
}
function stClear(){
 stAudio=null
 stCue('녹음 시작을 누르고 ‘지금 말씀하세요’가 뜨면 읽어 주세요. 개인정보는 제외하세요.')
 st('Play').pause()
 st('Play').removeAttribute('src')
 st('Play').load()
 if(stBlob)URL.revokeObjectURL(stBlob)
 stBlob=''
 st('Clock').textContent='0.0 / 12초'
 st('State').textContent=''
 st('Result').replaceChildren()
 stControls()
}
function stPrompt(){
 stClear()
 const i=Number(st('Prompt').value)
 st('Answer').value=[...stConfig.prompts,...stConfig.extra][i]||''
 if(stInput==='sample')st('Play').src='/stt/example/'+i
 stControls()
}
function stChoose(source){
 if(!stConfig||stBusy||stCapture)return
 stInput=source
 const mic=source==='mic'
 st('Mic').setAttribute('aria-pressed',String(mic))
 st('Sample').setAttribute('aria-pressed',String(!mic))
 st('Recorder').hidden=!mic
 st('Answer').readOnly=!mic
 const sector=st('Sector').value
 const entries=stConfig.questions.map((q,i)=>[i,q]).filter(([i])=>stConfig.sectors[i]===sector)
 const n=stConfig.prompts.length
 if(mic){
  entries.push([n,'시간 및 인원'],[n+1,'취소와 변경 구분'],[n+3,'직접 입력'])
  if(sector==='미용실')entries.push([n+2,'금액 및 서비스'])
 }
 choices('stPrompt',entries)
 if(mic&&sector==='미용실')st('Prompt').value=String(n)
 stPrompt()
}
function sectorExamples(){
 if(!stConfig||active||saving)return
 clear()
 el('current').replaceChildren()
 const intro=document.createElement('p')
 intro.textContent='이렇게 물어보세요.'
 el('lines').append(intro)
 stConfig.questions.forEach((q,i)=>{
  if(stConfig.sectors[i]!==el('sector').value)return
  const item=document.createElement('blockquote')
  item.textContent=q
  el('lines').append(item)
 })
}
el('sector').onchange=sectorExamples
st('Sector').onchange=()=>stChoose(stInput)
async function stInit(){
 stControls()
 try{
  const res=await fetch('/stt/options')
  stConfig=await res.json()
  const opts=[...new Set(stConfig.sectors)].map(x=>[x,x])
  choices('historySector',[['','전체 업종'],['전체 업종','9개 업종 일괄 검사'],...opts])
  choices('sector',opts)
  choices('stSector',opts)
  sectorExamples()
  for(const box of document.querySelectorAll('.stChoices input')){
   box.checked=stConfig.installed.includes(box.value)
  }
  stChoose('sample')
  if(!stModels().length)st('State').textContent='한국어 모델 설치 경로를 확인하세요.'
 }catch{st('State').textContent='모델 목록을 불러오지 못했습니다.'}
}
function stCue(text,state=''){
 st('Cue').textContent=text
 st('Cue').dataset.state=state
}
async function stRecord(){
 if(stCapture){
  const cap=stCapture
  if(!cap.ready){stFinish(true);return}
  if(!cap.stopping){
   cap.stopping=true
   cap.tap.port.postMessage('flush')
   cap.flush=setTimeout(()=>{if(cap===stCapture)stFinish()},300)
  }
  return
 }
 stClear()
 message('')
 const cap=stCapture={chunks:[],size:0,peak:0}
 stControls()
 st('Record').textContent='준비 취소'
 stCue('마이크 연결 중입니다. 잠시 기다려 주세요.','wait')
 try{
  const ctx=cap.ctx=new AudioContext()
  await Promise.all([ctx.resume(),ctx.audioWorklet.addModule('/portal/speech_capture.js')])
  if(cap!==stCapture)return
  const stream=await navigator.mediaDevices.getUserMedia({audio:{
   channelCount:1,echoCancellation:false,noiseSuppression:false,autoGainControl:false
  }})
  if(cap!==stCapture){stream.getTracks().forEach(t=>t.stop());return}
  cap.stream=stream
  const track=stream.getAudioTracks()[0]
  const settings=track.getSettings()
  cap.effects=['autoGainControl','noiseSuppression','echoCancellation'].some(k=>settings[k])
  stCue('입력 준비 중입니다. 초록색 안내가 뜨면 읽어 주세요.','wait')
  const tap=cap.tap=new AudioWorkletNode(ctx,'speech-capture',{outputChannelCount:[1]})
  cap.src=ctx.createMediaStreamSource(stream)
  cap.src.connect(tap)
  tap.connect(ctx.destination) // Silent output keeps the graph active without monitoring.
  tap.port.onmessage=({data:part})=>{
   if(cap!==stCapture)return
   if(!part){stFinish();return}
   const chunk=part.subarray(0,12*ctx.sampleRate-cap.size)
   cap.chunks.push(chunk)
   cap.size+=chunk.length
   const peak=Math.max(...chunk.map(Math.abs))
   cap.peak=Math.max(peak,cap.peak)
   st('Meter').value=Math.max(st('Meter').value*.9,Math.min(1,peak*3))
   const elapsed=cap.size/ctx.sampleRate
   st('Clock').textContent=elapsed.toFixed(1)+' / 12초'
   // Keep the lead-in so a word spoken just before the cue is preserved.
   if(!cap.ready&&elapsed>=.65&&!track.muted){
    cap.ready=true
    st('Record').textContent='녹음 종료'
    st('Record').classList.add('on')
    stCue('지금 말씀하세요 · 녹음 중','ready')
   }
   if(elapsed>=12)stFinish()
  }
  cap.timer=setTimeout(()=>{if(cap===stCapture)stFinish()},14000)
  track.onended=()=>{if(cap===stCapture)stFinish()}
 }catch(err){
  if(cap===stCapture){
   stFinish(true)
   stCue(err.name==='NotAllowedError'?'마이크 권한을 허용한 뒤 다시 시작하세요.':'마이크와 브라우저 연결을 확인하세요. '+err.name,'wait')
  }
 }
}
function stFinish(cancel=false){
 const cap=stCapture
 if(!cap)return
 stCapture=null
 clearTimeout(cap.timer)
 clearTimeout(cap.flush)
 cap.src?.disconnect()
 cap.tap?.port.close()
 cap.stream?.getTracks().forEach(t=>t.stop())
 cap.tap?.disconnect()
 cap.ctx?.close().catch(()=>{})
 st('Record').textContent='다시 녹음'
 st('Record').classList.remove('on')
 st('Meter').value=0
 stCue('녹음이 취소되었습니다.')
 if(!cancel&&cap.ready){
  const buffer=cap.ctx.createBuffer(1,cap.size,cap.ctx.sampleRate)
  let offset=0
  for(const part of cap.chunks){buffer.copyToChannel(part,0,offset);offset+=part.length}
  stAudio=buffer
  stBlob=URL.createObjectURL(stWave(buffer))
  st('Play').src=stBlob
  stCue((cap.peak<.003?'소리가 거의 없습니다. 마이크 입력 장치를 확인하세요.':cap.peak>=.999?'입력 한도에 도달했습니다. 마이크에서 조금 떨어져 다시 녹음하세요.':'녹음 완료 · 재생해서 첫 단어와 음량을 확인하세요.')+(cap.effects?' 브라우저 음성 보정이 일부 켜져 있습니다.':''))
 }else if(!cancel)stCue('마이크 입력이 준비되지 않았습니다. 장치 연결을 확인하세요.','wait')
 stControls()
}
function stWave(buffer){
 const pcm=buffer.getChannelData(0),bytes=new ArrayBuffer(44+pcm.length*2),view=new DataView(bytes)
 for(const [offset,text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])Array.from(text).forEach((c,i)=>view.setUint8(offset+i,c.charCodeAt(0)))
 for(const [offset,value] of [[4,bytes.byteLength-8],[16,16],[24,buffer.sampleRate],[28,buffer.sampleRate*2],[40,bytes.byteLength-44]])view.setUint32(offset,value,true)
 for(const [offset,value] of [[20,1],[22,1],[32,2],[34,16]])view.setUint16(offset,value,true)
 pcm.forEach((x,i)=>view.setInt16(44+i*2,Math.round(Math.max(-1,Math.min(1,x))*32767),true))
 return new Blob([bytes],{type:'audio/wav'})
}
async function stPCM(){
 let buf=stAudio
 if(stInput==='sample'){
  const res=await fetch('/stt/example/'+st('Prompt').value)
  if(!res.ok)throw Error('예시 음원 조회 실패')
  buf=await new OfflineAudioContext(1,1,16000).decodeAudioData(await res.arrayBuffer())
 }
 const ctx=new OfflineAudioContext(1,Math.min(192000,Math.round(16000*buf.duration)),16000)
 const src=ctx.createBufferSource()
 src.buffer=buf
 src.connect(ctx.destination)
 src.start()
 const pcm=(await ctx.startRendering()).getChannelData(0)
 const parts=haruCompare.framesFor(pcm)
 return btoa(parts.map(x=>atob(x)).join(''))
}
async function stRun(){
 if(stBusy||stCapture||!stModels().length)return
 stBusy=true
 stControls()
 st('Play').pause()
 st('State').textContent=qualityHostLabel+'에서 인식하고 있습니다. 첫 실행은 모델을 불러옵니다.'
 st('Result').replaceChildren()
 try{
  const body={sector:st('Sector').value,source:stInput,example:Number(st('Prompt').value),models:stModels(),ref:crypto.randomUUID(),
   saveAudio:stInput==='mic'&&st('Keep').value==='audio',keep:st('Keep').value!=='metrics',reference:st('Answer').value,pcm:await stPCM()}
  const response=await fetch('/stt/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok)throw Error(data.detail||'분석 요청 실패')
  await refreshHistory()
  const row=db.runs.find(r=>r.id===data.id)
  st('State').textContent=num(row.id)+' · '+row.result+(row.audio?' · 녹음과 결과 저장 완료':' · 결과 저장 완료')
  st('Result').innerHTML=stDescribe({...row,...data.preview})
  st('Result').scrollIntoView({block:'start'})
 }catch(err){st('State').textContent='확인 필요 · '+err.message}
 finally{stBusy=false;stControls()}
}
function stPlayer(r){
 if(r.source!=='mic')return ''
 if(!r.audio)return '<p class="tip">이 실행에는 저장된 녹음이 없습니다.</p>'
 return `<div class="savedAudio" data-recording="${r.id}"><b>마이크 녹음</b>
 <audio controls preload="none" aria-label="${num(r.id)} 인식 입력" src="/quality/audio/${r.id}"></audio>
 <button data-erase="${r.id}">녹음 삭제</button></div>`
}
document.addEventListener('play',e=>{
 if(e.target.tagName==='AUDIO')document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()})
},true)
async function stRemove(id){
 if(!confirm(num(id)+'의 녹음만 삭제할까요? 정답과 인식 문장, 측정값은 유지됩니다.'))return
 try{
  await api('/audio/'+id+'/remove',{})
  for(const box of document.querySelectorAll('[data-recording="'+id+'"]')){
   box.querySelector('audio').pause()
   box.replaceWith('저장된 녹음을 삭제했습니다.')
  }
  await refreshHistory()
  message(num(id)+' 녹음을 삭제했습니다.')
 }catch(err){message(err.message,true)}
}
function stDescribe(r){
 const rows=r.rows.filter(t=>t.cer!==undefined)
 const complete=rows.length===r.models.length
 const steps=[['음성 입력',r.silent?'보류':'통과',r.duration+'초 · '+r.db+' dBFS'],['모델 인식',r.silent?'차단':complete?'통과':'보류',rows.length+' / '+r.models.length+'개 완료'],
  ['정답 대조',rows.length?'통과':'차단','정규화 기준 '+r.length+'자'],['품질 진단',r.result,'문자 오류율 · 핵심어']]
 const notes=[]
 if(r.silent)notes.push('소리가 거의 없습니다. 입력 장치와 음소거 상태를 확인하고 다시 녹음하세요.')
 else{
  if(r.clip>.001)notes.push('최대 진폭에 가까운 샘플이 '+stPct(r.clip)+'입니다. 입력이 잘렸을 수 있으니 마이크 감도를 낮춰 다시 비교하세요.')
  if(r.db< -35)notes.push('녹음 레벨이 낮습니다. 마이크 거리를 줄여 같은 문장을 다시 녹음하세요.')
  if(!complete)notes.push('인식 엔진 실행 오류가 있습니다. 로컬 모델 파일과 sherpa-onnx 설치를 확인하세요.')
  if(rows.some(x=>x.critical))notes.push('핵심어 또는 숫자가 정답과 다릅니다. 금액·시간·인원·취소 여부를 대조하고 예약을 확정하기 전에 고객에게 되물어 보세요.')
  if(rows.some(x=>x.rawCer>x.cer))notes.push('숫자 표기를 통일한 뒤 오류가 줄었습니다. 금액·시간의 한글과 숫자 표기를 통일한 후 의미를 검토하세요.')
  if(rows.length===2&&rows[0].cer!==rows[1].cer)notes.push('이 입력은 '+stNames[rows[0].cer<rows[1].cer?rows[0].model:rows[1].model]+'의 오류율이 낮습니다. 같은 녹음에서 차이가 나므로 모델별 발음 처리와 어휘 차이를 우선 확인하세요. 다른 발화에서도 반복 검증하세요.')
  if(rows.length>0&&rows.every(x=>x.cer>0))notes.push('선택한 모델 모두에 차이가 있습니다. 먼저 녹음을 듣고 정답과 실제 발화가 일치하는지 확인하세요. 반복되는 업종 용어는 사전 보정 후보입니다.')
  if(rows.some(x=>x.counts['누락']))notes.push('누락된 글자가 있습니다. 문장 양끝이 잘렸는지 확인하고 녹음 시작과 끝에 여유를 두고 재검증하세요.')
  if(rows.length&&rows.every(x=>x.cer===0))notes.push('정규화 후 모든 글자가 일치합니다. 다음에는 다른 화자나 시간·금액 문장으로 확인하세요.')
 }
 const cards=r.rows.map(t=>{
  if(t.state==='오류')return '<article><b>'+stNames[t.model]+'</b><p>처리 오류 · 인식 실패를 문자 오류로 계산하지 않았습니다.</p></article>'
  const edits=t.edits?.map(([op,i,a,b])=>`<mark>${i}번째 ${op} · ${stEscape(a||'∅')} → ${stEscape(b||'∅')}</mark>`).join('')
  return `<article><div class="row"><h3>${stNames[t.model]}</h3>${badge(t.state)}</div>
   <strong>문자 오류율 ${stPct(t.cer)}</strong>
   <p>표기 보정 전 ${stPct(t.rawCer)} · 처리 ${t.ms}ms</p>
   <div class="stText">${stEscape(t.text??'인식 문장 미보관')||'인식된 문장이 없습니다.'}</div>
   <p>대체 ${t.counts['대체']} · 누락 ${t.counts['누락']} · 추가 ${t.counts['추가']}</p>
   ${edits||''}<p>${t.critical?'핵심어 차이 있음':'핵심어 차이 없음'}</p>
   ${t.critical&&t.originalTerms?`<p>정답　${stEscape(t.originalTerms.join(' · ')||'없음')}<br>인식　${stEscape(t.heardTerms.join(' · ')||'없음')}</p>`:''}
   </article>`
 }).join('')
 return `<section><div class="row"><h2>${num(r.id)}　S02 · ${r.sector||'미용실'} · ${sources[r.source]}　${badge(r.result)}</h2><small>${dt(r)}</small></div>
  <div class="steps">${steps.map(([title,state,n],i)=>`<div>0${i+1}　${badge(state)}<b>${title}</b><span>${n}</span></div>`).join('')}</div>
  ${stPlayer(r)}
  <b>정답 문장</b><p class="stText">${stEscape(r.reference??'문장 미보관 · 측정값만 저장됨')}</p>
  <div class="stPairs">${cards}</div><div class="stNote"><b>오인식 원인 후보와 개선 방안</b>${notes.map(x=>'<p>'+x+'</p>').join('')}</div>
  <details><summary>채점 방식과 한계</summary>
  <p>띄어쓰기·문장부호와 영문 대소문자를 제외한 뒤 일부 한글 금액·시간·인원을 숫자로 통일합니다. 오류 위치는 정규화한 정답 기준입니다. 문자 오류율(CER)은 대체·누락·추가 수의 합을 정답 글자 수로 나눈 값입니다. 낮을수록 좋고 100%를 넘을 수 있습니다.</p>
  <p>임시 통과 기준은 선택한 모든 모델의 CER 10% 이하 및 지정 핵심어 일치입니다. 숫자, 취소, 환불, 커트 등 지정 표현을 검사하며 의미 전체를 판정하지 않습니다. 처리 시간에는 첫 모델 로딩이 포함될 수 있습니다. 한 문장만으로 모델 전반의 성능을 판단할 수 없습니다.</p></details>
  <p>관련 조치 · ${db.events.filter(e=>e.run_id===r.id).map(e=>e.change+' ('+e.stage+')').join(' → ')||'미기록'}</p>
  <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}
function stCompare(a,b){
 if(!a.inputHash||a.inputHash!==b.inputHash||a.reference!==b.reference||a.rule!==b.rule)
  return '동일 음성·정답·채점 기준을 확인할 수 없어 오류율 변화를 계산하지 않습니다.'
 const changes=[]
 for(const x of a.rows){
  const y=b.rows.find(t=>t.model===x.model)
  if(x.cer===undefined||y?.cer===undefined)continue
  const delta=y.cer-x.cer
  changes.push(stNames[x.model]+' '+(delta===0?'동일':(100*Math.abs(delta)).toFixed(1)+'%p '+(delta<0?'감소':'증가')))
 }
 return '동일 예시 · '+num(a.id)+' → '+num(b.id)+' 문자 오류율 변화　'+(changes.join(' / ')||'공통 측정 모델 없음')
}
function stRepeat(r){
 st('Sector').value=r.sector||'미용실'
 stChoose(r.source)
 for(const box of document.querySelectorAll('.stChoices input'))box.checked=!box.disabled&&r.models.includes(box.value)
 if(r.source==='sample'){st('Prompt').value=r.example;stPrompt()}
 else{st('Prompt').value=String(stConfig.prompts.length+3);st('Answer').value=r.reference||''}
 stControls()
 message(r.source==='sample'?'같은 예시와 모델을 선택했습니다. 비교를 실행하세요.':'정답을 확인하고 다시 녹음하세요. 이전 녹음은 저장되지 않습니다.')
}
st('Sample').onclick=()=>stChoose('sample')
st('Mic').onclick=()=>stChoose('mic')
st('Prompt').onchange=stPrompt
st('Record').onclick=stRecord
st('Discard').onclick=stClear
st('Run').onclick=stRun
st('Answer').oninput=stControls
document.querySelectorAll('.stChoices input').forEach(box=>box.onchange=stControls)
window.addEventListener('pagehide',()=>{stFinish(true);stClear()})
window.addEventListener('beforeunload',e=>{if(stBusy||stCapture){e.preventDefault();e.returnValue=true}})
window.addEventListener('DOMContentLoaded',stInit)
