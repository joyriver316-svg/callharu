'use strict'
const models={qwen8_live:'Qwen3 8B · 생성 중 재생',qwen8_wait:'Qwen3 8B · 생성 후 재생',qwen_live:'Qwen3 0.6B · 생성 중 재생',qwen_wait:'Qwen3 0.6B · 생성 후 재생',echo:'음성 인식만 테스트',sllm:'sLLM · Qwen3-8B',llm:'LLM · GPT-4o mini'}
const engines={api:'네이버 CLOVA',own:'자체 음성 모델',llm:'OpenAI 음성'}
const sources={intent:'의도 분류',tts:'음성 합성',speed:'속도·안정성',answer:'답변 비교',mic:'마이크',sample:'고정 예시',import:'JSON 가져오기'}
const scenarios={S01:'실시간 AI 상담',S02:'음성 인식 정확도',S03:'AI 답변 정확도',S04:'AI 응답 속도 및 호출 안정성',S05:'음성 합성 자연스러움',S06:'질문 의도 분류 정확도'}
const pages=['tests','runs','fixes','terms','tools','releases','prompts','intent-reviews',...Object.keys(scenarios).map(k=>k.toLowerCase())]
el('scenarioCount').textContent='시나리오 '+Object.keys(scenarios).length+'개'
let db={runs:[],events:[]}, saving=false, pending=null
const num=n=>'T-'+String(n).padStart(4,'0')
const dt=row=>new Date(row.created.replace(' ','T')+'Z').toLocaleString('ko-KR',{hour12:false})
const label=r=>(r.sector||'미용실')+' · '+setting(r)
const setting=r=>r.batch?'9개 업종 · 판단 기준 탐색':r.scenario==='S06'?r.questions.length+'문항 · '+r.rows.length+'개 방식':r.scenario==='S05'?voiceLabel(r):r.scenario==='S04'?r.topic+' · '+r.repeat+'회':r.scenario==='S03'?qaLabel(r):r.scenario==='S02'?sources[r.source]+' · '+stLabel(r):r.source==='mic'?(r.target==='dev'?'개발 서버 · ':r.target==='practice'?'이 PC · ':'8030 · ')+models[r.model]+(r.qwenMode==='fast'?' · 개선 후':r.qwenMode==='base'?' · 개선 전':'')+' / '+engines[r.engine]+(r.intent?(r.shop?' (매장별 답변)':' (의도별 답변)'):r.guided?' (고정 안내 + 짧은 첫 문장)':r.adaptive?' (적응형 버퍼)':(r.streaming||r.model?.endsWith('_live'))?' (즉시 재생)':r.enhanced?' (인식 개선)':''):sources[r.source]
const badge=v=>'<span class="badge '+(v==='통과'?'good':v==='실패'?'bad':'')+'">'+v+'</span>'
const percent=x=>x>0&&x<.0001?'0.01% 미만':(100*x).toFixed(2)+'%'
const choices=(id,rows)=>el(id).replaceChildren(...rows.map(([v,t])=>new Option(t,v)))
function message(text,error=false){
 el('flash').textContent=text
 el('flash').className=error?'error':''
}
function page(){
 let tab=location.hash.slice(1)||'tests'
 const route=tab
 const manage=['shops','templates','fixed','terms','cache'].includes(route)
 const analysis=['coverage','questions','failures','latency'].includes(route)
 if(manage||analysis)tab=['terms','failures'].includes(route)?'terms':'tools'
 else if(!pages.includes(tab)||tab==='tools')tab='tests'
 if((stCapture||stBusy)&&tab!=='s02'){location.hash='s02';message('녹음 또는 분석을 마친 후 이동하세요.');return}
 document.querySelectorAll('audio').forEach(player=>player.pause())
 if(tab==='s02')message('')
 if((active||saving)&&tab!=='s01'){location.hash='s01';return}
 if(window.intentBusy&&tab!=='s06'){location.hash='s06';return}
 if(typeof voiceBusy!=='undefined'&&voiceBusy&&tab!=='s05'){location.hash='s05';return}
 if(typeof speedBusy!=='undefined'&&speedBusy&&tab!=='s04'){location.hash='s04';return}
 if(typeof qaBusy!=='undefined'&&qaBusy&&tab!=='s03'){location.hash='s03';return}
 pages.forEach(id=>el('panel-'+id).hidden=tab!==id)
 el('subnav').hidden=!(manage||analysis)
 el('manageNav').hidden=!manage
 el('analysisNav').hidden=!analysis
 document.querySelectorAll('#subnav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+route))
 window.dispatchEvent(new CustomEvent('quality-page',{detail:route}))
 document.querySelectorAll('#tabs a').forEach(a=>a.classList.toggle('active',a.hash==='#'+(manage?'shops':analysis?'coverage':scenarios[tab.toUpperCase()]?'tests':tab)))
 window.scrollTo(0,0)

}
async function api(path,body){
 const response=await fetch('/quality'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 if(!response.ok)throw Error(['/intents/batch','/intents/batch/stop','/intents','/cache','/generate','/speed','/voices','/direct','/terms','/terms/excel'].includes(path)?(await response.json()).detail:response.status===422?'기록 형식이나 검증 완료 조건을 확인하세요.':'로컬 저장소 연결 실패')
 return response.json()
}
function table(rows,select=false){
 if(!rows.length)return '<p>표시할 실행이 없습니다. 테스트 목록에서 시나리오를 선택하세요.</p>'
 return `<div class="wrapTable"><table><thead><tr><th>실행 번호</th><th>저장 시각</th><th>입력 / 설정</th><th>측정 결과</th><th>판정</th><th>개선 상태</th></tr></thead><tbody>`+
 rows.map(r=>{
  const m=r.metrics?.[1], change=db.events.find(e=>e.run_id===r.id)
  return `<tr><td>${select?'<input type="checkbox" aria-label="'+num(r.id)+' 비교" value="'+r.id+'"> ':''}<button data-open="${r.id}">${r.scenario} · ${num(r.id)}</button>${r.audio?` <button class="listen" data-open="${r.id}">▶ 녹음</button>`:r.scenario==="S02"&&r.source==="mic"?" <small>녹음 없음</small>":""}</td><td>${dt(r)}</td><td>${label(r)}</td><td>${r.scenario==='S06'?intentScore(r):r.scenario==='S05'?voiceScore(r):r.scenario==='S04'?speedScore(r):r.scenario==='S03'?qaScore(r):r.scenario==='S02'?stScore(r):m?percent(m.before.relative)+' → '+percent(m.after.relative):'측정 불가'}</td><td>${badge(r.result)}</td><td>${change?.stage||'미기록'}</td></tr>`
 }).join('')+'</tbody></table></div>'
}
function filter(){
 el('list').innerHTML=table(db.runs.filter(r=>(!el('historySector').value||el('historySector').value===(r.sector||'미용실'))&&(!el('scenario').value||el('scenario').value===r.scenario)&&(!el('source').value||el('source').value===r.source)&&(!el('result').value||el('result').value===r.result)),true)
 el('compare').disabled=true
}
async function refreshHistory(){
 db=await api('')
 const {runs,events}=db, last=runs[0]
 el('kpis').innerHTML=[['전체 실행',runs.length],['통과',runs.filter(r=>r.result==='통과').length],['실패',runs.filter(r=>r.result==='실패').length],['판정 보류',runs.filter(r=>r.result==='보류').length]].map(([k,v])=>`<div>${k}<strong>${v}</strong></div>`).join('')
 el('catalog').innerHTML='<table><thead><tr><th>테스트 ID</th><th>테스트명</th><th>최근 결과</th><th>실행 횟수</th><th>최근 실행일</th><th>실행</th></tr></thead><tbody>'+
 Object.entries(scenarios).map(([id,title])=>{
  const matches=runs.filter(r=>r.scenario===id),recent=matches[0]
  return `<tr><td><small>${id}</small></td><td><b>${title}</b></td><td>${recent?`<button data-open="${recent.id}">${badge(recent.result)}　${num(recent.id)}</button>`:'미실행'}</td>
  <td><button data-history="${id}">${matches.length}건</button></td><td>${recent?dt(recent):'—'}</td><td><a class="go" href="#${id.toLowerCase()}" aria-label="${id} 테스트 실행">▶ 실행</a></td></tr>`
 }).join('')+'</tbody></table>'
 if(typeof voiceArchive==='function')voiceArchive()
 if(typeof speedLatest==='function')speedLatest()
 el('latest').innerHTML=table(runs.slice(0,5))
 filter()
 fixView()
}
function fixView(){
 const scenario=el('issue').value,second=scenario==='S02'
 const runs=db.runs.filter(r=>r.scenario===scenario)
 const ids=new Set(runs.map(r=>r.id))
 const events=db.events.filter(e=>ids.has(e.run_id))
 el('fix1').hidden=scenario!=='S01'
 el('fix6').hidden=scenario!=='S06'
 el('fix5').hidden=scenario!=='S05'
 el('fix4').hidden=scenario!=='S04'
 el('fix3').hidden=scenario!=='S03'
 el('fix2').hidden=!second
 el('eventCount').textContent=events.length+'건'
 el('fixState').textContent=(events[0]?.stage||'조치 미기록')
 choices('runId',runs.map(r=>[r.id,num(r.id)+' · '+sources[r.source]+' · '+r.result]))
 for(const [id,values] of [['stage',db.stages],['change',scenario==='S06'?db.intentChanges:scenario==='S05'?db.voiceChanges:scenario==='S04'?db.speedChanges:scenario==='S03'?db.qaChanges:second?db.sttChanges:db.changes]])choices(id,values.map(x=>[x,x]))
 el('record').disabled=!runs.length
 el('events').innerHTML=events.map(e=>`<section class="row"><small>${dt(e)}</small><b>${e.change}</b><span>${e.stage}</span><button data-open="${e.run_id}">${num(e.run_id)} 결과</button></section>`).join('')||'<p>조치 기록이 없습니다. 실행 결과를 선택해 변경 사항을 기록하세요.</p>'
}
el('issue').onchange=fixView
function describe(r){
 if(r.scenario==='S06')return intentDescribe(r)
 if(r.scenario==='S05')return voiceDescribe(r)
 if(r.scenario==='S04')return speedDescribe(r)
 if(r.scenario==='S03')return qaDescribe(r)
 if(r.scenario==='S02')return stDescribe(r)
 const [m1,m2]=r.metrics
 const why={
 connection:['상담 연결을 확인하지 못했습니다.','선택한 상담 서버 연결과 모델 사용 가능 상태를 확인하세요.'],
 device:['마이크 또는 오디오 초기화 실패','마이크 권한과 AudioWorklet 지원 여부를 확인하세요.'],
 short:['분석할 AI 음성이 0.5초 미만입니다.','하루의 답변을 들은 뒤 대화를 종료하세요.'],
 silent:['분석 구간에 유효한 음성이 없습니다.','음성 엔진을 확인하고 다른 답변으로 다시 실행하세요.'],
 interrupted:['상담 도중 연결이 종료됐습니다.','개발 앱과 네트워크 상태를 확인한 뒤 재검증하세요.'],
 render:['브라우저에서 재생 비교를 완료하지 못했습니다.','Chrome이나 Edge에서 새로고침하고 다시 실행하세요.']
 }
 const [cause,action]=why[r.reason]||(r.drops?['실시간 버퍼가 넘쳐 일부 음성이 손실됐습니다.','장치 지연과 수신 간격을 확인하고 다시 실행하세요.']:r.result==='통과'?
 ['개선 전에는 20ms 경계에 오차가 집중됐고 연속 버퍼에서는 두 주파수 모두 기준을 통과했습니다.','연속 재생을 유지하고 실제 스피커의 반향과 끊김은 별도로 확인하세요.']:
 r.result==='실패'?['개선 후에도 경계 오차가 남았습니다.','샘플레이트 변환과 프레임 순서, 버퍼 고갈 여부를 점검하세요.']:
 ['두 주파수에서 일관된 전후 차이를 확인하지 못했습니다.','같은 입력으로 다시 시험하고 원본 품질을 확인하세요.'])
 const blocked=['connection','device'].includes(r.reason)
 const stages=[
  [r.source==='mic'?'상담 연결':'입력 확인',blocked?'실패':'통과',label(r)],
  ['음성 수신',blocked?'차단':r.reason==='short'||r.reason==='silent'?'보류':r.reason==='interrupted'?'실패':'통과',r.frames+'프레임 · '+(r.samples/8000).toFixed(2)+'초'],
  ['두 방식 재생',m1?'통과':r.reason==='render'?'실패':'차단',m1?'44.1 / 48 kHz':'비교 미완료'],
  ['품질 진단',m1?r.result:'차단',r.drops?'버퍼 초과 '+r.drops+'회':'S01 · v2']]
 return `<section><div class="row"><h2>${num(r.id)}　${sources[r.source]}　${badge(r.result)}</h2><small>${dt(r)}</small></div>
 <div class="steps">${stages.map(([t,v,n],i)=>`<div>0${i+1}　${badge(v)}<b>${t}</b><span>${n}</span></div>`).join('')}</div>
 ${r.source==='mic'?'<p>상담 '+r.duration+'초 · 인식된 고객 발화 '+r.turns+'건 · 출력 '+r.deviceRate+' Hz · 버퍼 초과 '+r.drops+'회</p>':''}
 ${r.timings?.length?'<details open><summary>단계별 응답 시간 · '+r.timings.length+'회</summary>'+r.timings.map((t,i)=>'<p><b>'+(i+1)+'회 '+responseLabel(t)+' · 약 '+t.elapsed+'ms</b> '+timingLine(t)+'</p>').join('')+'<small>마지막 말소리 프레임부터 브라우저 재생 시작까지의 추정값입니다. 답변 요청은 통신을 포함합니다. 합성 합계는 재생과 겹칩니다. 구간 대기는 다음 음성 준비 지연, 재생 중단은 B 방식에서 버퍼가 빈 뒤 다시 재생된 시점까지입니다.</small></details>':''}
 <div class="pairs">${r.metrics.map(m=>`<div>${m.rate/1000} kHz · 상대 오차<strong>${percent(m.before.relative)} → ${percent(m.after.relative)}</strong>큰 차이 구간 ${m.before.affected}개 → ${m.after.affected}개</div>`).join('')}</div>
 <b>원인 분석</b><p>${cause}</p><b>개선 방안</b><p>${action}</p>
 <details><summary>검사 범위 및 판정 기준</summary><p>수신 PCM을 20ms 간격으로 재구성해 일괄 재생 기준과 비교합니다. 경계 ±1ms에 차이 에너지의 80% 이상이 집중되고 상대 오차가 0.5% 이상이며 큰 차이 구간이 3개 이상이면 경계 결함입니다. 양쪽 주파수 모두 개선 전 결함과 개선 후 0.5% 미만을 확인해야 통과합니다. 통화망 지연과 인식·답변 정확도는 평가하지 않습니다.</p></details>
 <p>관련 조치 · ${db.events.filter(e=>e.run_id===r.id).map(e=>e.change+' ('+e.stage+')').join(' → ')||'미기록'}</p>
 <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}
// Use the persisted row, never the transient microphone preview.
const jsonDialog=el('jsonDialog')
const jsonText=el('jsonText')
let jsonSnapshot=null
function showJson(id){
 const item=db.runs.find(r=>r.id===id)
 if(!item){message('저장된 실행 결과를 찾지 못했습니다.',true);return}
 const name=item.scenario+'-'+num(item.id)+'.json'
 jsonSnapshot={name,text:JSON.stringify(item,null,2)}
 el('jsonTitle').textContent=item.scenario+' · '+num(id)+' 결과 JSON'
 el('jsonMeta').textContent=dt(item)+' · '+item.result+' · '+name
 el('jsonNotice').textContent=['S02','S05'].includes(item.scenario)?'저장된 항목만 표시합니다. 녹음 파일은 JSON에 포함되지 않습니다.':'자동 저장된 실행 결과입니다. 공유 전 내용을 확인하세요.'
 jsonText.value=jsonSnapshot.text
 el('jsonFeedback').textContent=''
 jsonDialog.showModal()
 jsonText.scrollTop=0
}
el('jsonClose').onclick=()=>jsonDialog.close()
jsonDialog.onclose=()=>{
 jsonText.value=''
 jsonSnapshot=null
 el('jsonCopy').disabled=false
}
el('jsonCopy').onclick=async()=>{
 const snapshot=jsonSnapshot
 el('jsonCopy').disabled=true
 try{
  await navigator.clipboard.writeText(snapshot.text)
  if(snapshot===jsonSnapshot)el('jsonFeedback').textContent='JSON 전체를 복사했습니다.'
 }catch{
  if(snapshot!==jsonSnapshot)return
  jsonText.focus()
  jsonText.select()
  el('jsonFeedback').textContent='자동 복사가 차단되었습니다. 선택된 내용을 Ctrl+C로 복사하세요.'
 }finally{
  if(snapshot===jsonSnapshot)el('jsonCopy').disabled=false
 }
}
el('jsonDownload').onclick=()=>{
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([jsonSnapshot.text],{type:'application/json;charset=utf-8'}))
 a.download=jsonSnapshot.name
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),10000)
 el('jsonFeedback').textContent='다운로드를 요청했습니다.'
}
function showRun(id){
 const row=db.runs.find(r=>r.id===id)
 location.hash='runs'
 page()
 el('detail').innerHTML=describe(row)
 el('detail').querySelector('audio')?.addEventListener('error',()=>message('녹음을 불러올 수 없습니다. 이력을 새로고침하세요.',true))
 requestAnimationFrame(()=>el('detail').scrollIntoView({block:'start'}))
}
document.addEventListener('click',e=>{
 const d=(e.target.closest('button')||e.target).dataset
 if(d.history){
  el('scenario').value=d.history
  el('historySector').value=el('source').value=el('result').value=''
  el('detail').replaceChildren()
  filter()
  location.hash='runs'
 }
 if(d.open){
  showRun(+d.open)
  if(e.target.classList.contains('listen'))el('detail').querySelector('audio')?.play().catch(()=>message('상세 결과에서 재생 버튼을 눌러 주세요.',true))
 }
 if(d.erase)stRemove(+d.erase)
 if(d.fix){el('issue').value=db.runs.find(r=>r.id===+d.fix).scenario;fixView();el('runId').value=d.fix;location.hash='fixes'}
 if(d.json)showJson(+d.json)
 if(d.repeat){
  const item=db.runs.find(r=>r.id===+d.repeat)
  if(item.scenario==='S06'){intentRepeat(item);return}
  if(item.scenario==='S05'){voiceRepeat(item);return}
  if(item.scenario==='S04'){speedRepeat(item);return}
  if(item.scenario==='S03'){qaRepeat(item);return}
  if(item.scenario==='S02'){location.hash='s02';stRepeat(item);return}
  location.hash='s01'
  el('sector').value=item.sector||'미용실'
  sectorExamples()
  if(item.model){
   shopPanel.repeat(item.shop)
   repeatMic=item
   el('qwenMode').value=item.qwenMode==='base'?'base':'fast'
   el('streamAnswer').checked=!!item.streaming
   el('micBuffer').value=item.intent?'intent':item.guided?'guide':item.adaptive?'adaptive':'direct'
   el('micTarget').value=item.target||'local'
   el('useAssist').checked=!!item.enhanced
   el('consent').checked=false
   check()
  }else message('고정 예시로 4단계 실행을 눌러 재검증하세요.')
 }
})
el('historySector').onchange=el('scenario').onchange=el('source').onchange=el('result').onchange=filter
const selected=()=>Array.from(el('list').querySelectorAll('input:checked'),box=>db.runs.find(r=>r.id===+box.value))
el('list').onchange=()=>{el('compare').disabled=selected().length!==2}
function compare8(rows){
 const before=rows.find(r=>r.qwenMode==='base'),after=rows.find(r=>r.qwenMode==='fast')
 if(!before||!after)return ''
 if(before.sector!==after.sector||before.shop!==after.shop)return '<p>업종과 매장이 같은 두 실행을 선택하세요.</p>'
 const values=r=>{
  const ai=r.timings.filter(t=>t.token!=null)
  const mean=list=>list.length?Math.round(list.reduce((a,b)=>a+b,0)/list.length):null
  return [mean(ai.map(t=>t.token)),mean(ai.filter(t=>!t.guide||t.detail!=null).map(t=>t.elapsed+(t.detail||0))),
   mean(ai.map(t=>t.guideGap).filter(Number.isFinite)),mean(ai.map(t=>t.answer).filter(Number.isFinite)),
   r.timings.some(t=>t.sendLag!=null)?Math.max(...r.timings.map(t=>t.sendLag||0)):null,
   r.timings.some(t=>t.pauses!=null)?r.timings.reduce((n,t)=>n+(t.pauses||0),0):null,r.drops]
 }
 const a=values(before),b=values(after)
 return '<h3>8B 응답 성능 · 개선 전후</h3><p>고정 답변을 제외한 AI 응답 평균입니다. 전송 지연·재생 중단·버퍼 초과는 상담 전체 기준입니다. 안내 후 본답변 대기도 재생 중단에 포함됩니다. — 는 측정값이 없습니다. 질문 순서와 모델 로딩 여부에 따라 시간이 달라집니다. 단계별 응답 시간에서 모델 확보와 재사용 토큰 수를 확인하세요.</p><table><thead><tr><th>항목</th><th>개선 전 '+num(before.id)+'</th><th>개선 후 '+num(after.id)+'</th><th>변화</th></tr></thead><tbody>'+
 ['첫 토큰 (ms)','본답변 시작 추정 (ms)','안내 후 대기 (ms)','생성 완료 (ms)','최대 전송 지연 (ms)','재생 중단 (회)','버퍼 초과 (회)'].map((label,i)=>{
  const diff=a[i]==null||b[i]==null?'—':(b[i]>a[i]?'+':'')+(b[i]-a[i])
  return '<tr><td>'+label+'</td><td>'+(a[i]??'—')+'</td><td>'+(b[i]??'—')+'</td><td>'+diff+'</td></tr>'
 }).join('')+'</tbody></table>'
}
el('compare').onclick=()=>{
 const rows=selected().reverse()
 if(rows[0].scenario!==rows[1].scenario){message('같은 시나리오의 실행 두 건을 선택하세요.',true);return}
 const comparison=rows[0].scenario==='S06'?intentCompare(...rows):rows[0].scenario==='S05'?voiceCompare(...rows):rows[0].scenario==='S04'?speedCompare(...rows):rows[0].scenario==='S03'?qaCompare(...rows):rows[0].scenario==='S02'?stCompare(...rows):'마이크 상담은 매번 입력이 달라질 수 있어 모델 우열을 단정할 수 없습니다.'
 el('detail').innerHTML='<h2>두 실행 비교</h2><p>'+comparison+'</p>'+compare8(rows)+table(rows)+rows.map(describe).join('')
 el('detail').scrollIntoView()
}
el('action').onsubmit=async e=>{
 e.preventDefault()
 el('record').disabled=true
 try{
  await api('/changes',{run:+el('runId').value,stage:el('stage').value,change:el('change').value})
  await refreshHistory()
  el('detail').replaceChildren()
  el('current').replaceChildren()
  message(el('issue').value+' 조치 기록을 저장했습니다.')
 }catch(err){message(err.message,true)}
 finally{el('record').disabled=false}
}
async function persist(item){
 pending=item
 try{
  const {id}=await api('/runs',item)
  await refreshHistory()
  pending=null
  el('retry').hidden=true
  const row=db.runs.find(r=>r.id===id)
  const panel=el('panel-s01').hidden?el('detail'):el('current')
  const other=row.qwenMode&&db.runs.find(x=>x.qwenMode&&x.qwenMode!==row.qwenMode&&x.sector===row.sector&&x.shop===row.shop&&x.reason==='ok')
  panel.innerHTML=describe(row)+(other&&row.reason==='ok'?compare8([row,other]):row.qwenMode?'<p>같은 업종과 매장에서 반대 모드로 상담을 완료하면 최근 결과와 함께 비교합니다.</p>':'')
  message(num(id)+' · '+row.result+' · '+qualityHostLabel+'에 저장했습니다.')
  panel.scrollIntoView({block:'start'})
 }catch(err){
  message('결과 저장 실패 · '+err.message,true)
  el('retry').hidden=false
 }finally{saving=false;controls()}
}
el('retry').onclick=()=>{if(!saving&&pending){saving=true;controls();persist(pending)}}
el('import').onchange=async e=>{
 const file=e.target.files[0]
 if(!file||saving||pending)return
 try{
  if(file.size>200000)throw Error()
  const d=JSON.parse(await file.text())
  if((d.case||d.scenario)!=='S01'||d.rule!=='v2'||d.metrics.length!==2)throw Error()
  saving=true
  await persist({ref:crypto.randomUUID(),source:'import',reason:'ok',metrics:d.metrics,
   samples:d.input?.samples??d.samples,frames:d.input?.frames??d.frames})
 }catch{message('측정값이 포함된 S01 v2 JSON을 선택하세요.',true)}
 finally{e.target.value=''}
}

async function analyze(s,reason){
 saving=true
 controls()
 el('current').innerHTML='<p>수신 음성의 개선 전후 차이를 분석하고 있습니다…</p>'
 message('S01 · 4단계 진단 진행 중')
 const item={ref:crypto.randomUUID(),sector:s.sector||el('sector').value,source:s.live?'mic':'sample',target:s.target,shop:s.shop,enhanced:s.enhanced,model:s.model,engine:s.engine,
  qwenMode:s.qwenMode,intent:!!s.intent,guided:!!s.guided,adaptive:!!s.adaptive,streaming:!!s.streaming,timings:(s.timings||[]).map(({items,templates,...metrics})=>metrics),turns:s.turns||0,duration:Math.round((performance.now()-s.began)/1000),deviceRate:s.ctx?.sampleRate||0,
  drops:s.drops||0,reason,metrics:[],frames:0,samples:0}
 try{
  if(!s.live){
   const res=await fetch(stConfig?'/stt/example/'+stConfig.sectors.indexOf(item.sector):'/sample')
   if(!res.ok)throw Error()
   const audio=await new OfflineAudioContext(1,1,8000).decodeAudioData(await res.arrayBuffer())
   s.frames=haruCompare.framesFor(audio.getChannelData(0))
  }
  const pcm=s.frames.map(haruPCM)
  item.samples=pcm.reduce((n,v)=>n+v.length,0)
  item.frames=pcm.length
  if(reason==='ok'||reason==='interrupted'){
   if(item.samples<4000){if(reason==='ok')item.reason='short'}
   else if(!pcm.some(v=>v.some(x=>Math.abs(x)>32))){if(reason==='ok')item.reason='silent'}
   else{
    const samples=new Int16Array(item.samples)
    let offset=0
    for(const frame of pcm){samples.set(frame,offset);offset+=frame.length}
    // Bound OfflineAudioContext memory. Pool energies, not per-chunk percentages.
    const metrics=[]
    for(const rate of [44100,48000]){
     let power=0,errorA=0,errorB=0,edgeA=0,edgeB=0,a=0,b=0
     for(let i=0;i<samples.length;i+=96000){
      const chunk=samples.subarray(i,i+96000)
      if(!chunk.some(x=>Math.abs(x)>32))continue
      const frames=[]
      for(let j=0;j<chunk.length;j+=160){
       const bytes=new Uint8Array(chunk.buffer,chunk.byteOffset+j*2,Math.min(160,chunk.length-j)*2)
       frames.push(btoa(String.fromCharCode(...bytes)))
      }
      const {before,after}=await haruCompare.compare(frames,chunk.length,rate)
      power+=before.power
      errorA+=before.error;errorB+=after.error
      edgeA+=before.edge;edgeB+=after.edge
      a+=before.metrics.affected;b+=after.metrics.affected
     }
     if(!power)throw Error()
     const metric=(err,edge,affected)=>({relative:Math.sqrt(err/power),share:err?edge/err:0,affected})
     metrics.push({rate,before:metric(errorA,edgeA,a),after:metric(errorB,edgeB,b)})
    }
    item.metrics=metrics
   }
  }
 }catch{item.reason='render'}
 s.frames=[]
 await persist(item)
}
el('sample').onclick=()=>{if(!active&&!saving&&!pending)analyze({live:false,began:performance.now(),frames:[]},'ok')}
window.addEventListener('beforeunload',e=>{if(saving||active?.live||pending){e.preventDefault();e.returnValue=true}})
window.addEventListener('hashchange',()=>{if(location.hash!=='#runs'||el('panel-runs').hidden)page()})
window.addEventListener('focus',()=>{
 if(stBusy||stCapture||active||saving||!el('panel-fixes').hidden||selected().length)return
 refreshHistory().catch(()=>message('이력 새로고침 실패',true))
})
page()
refreshHistory().catch(()=>message('이력을 불러올 수 없습니다.',true))
const centerAuth={state:'checking',engines:[],login:'',checking:false,busy:false,epoch:0}
const accountDialog=el('accountDialog')
let initialCheck=true
function openAccount(){
 if(accountDialog.open||centerAuth.busy)return
 const change=!!centerAuth.login
 el('accountTitle').textContent=change?'테스트 계정 변경':'테스트 계정 로그인'
 el('accountSubmit').textContent=change?'계정 변경':'로그인'
 el('accountCancel').textContent=change?'기존 계정 유지':window.qualityHosted?'닫기':'로그인 없이 로컬 테스트'
 el('accountForm').reset()
 el('accountTarget').value=centerAuth.target||'dev'
 el('accountError').textContent=''
 accountDialog.showModal()
}
function displayAuth(state,info={}){
 if(window.qualityHosted&&['guest','expired','denied'].includes(state)){location.reload();return}
 const first=initialCheck
 initialCheck=false
 if(info.target)centerAuth.target=info.target
 centerAuth.state=state
 centerAuth.engines=info.engines||[]
 centerAuth.streaming=info.streaming===true
 centerAuth.login=info.login||(state==='offline'?centerAuth.login:'')
 const logged=!!centerAuth.login
 const labels={local:'로컬 모드',signedIn:'테스트 계정 연결됨',guest:'로그인 필요',expired:'로그인 만료',denied:'테스트 권한 필요',offline:'인증 서버 연결 실패'}
 el('authName').hidden=!logged
 el('authName').textContent=centerAuth.login
 el('authState').dataset.state=state
 el('authState').textContent=labels[state]+(state==='signedIn'?(centerAuth.target==='local'?' · 8030':' · 개발 서버'):'')
 el('centerLogin').hidden=false
 el('centerLogout').hidden=!logged
 el('centerLogin').textContent=logged?'계정 변경':'로그인'
 el('authHint').hidden=['signedIn','local'].includes(state)
 el('authHint').textContent=state==='offline'?'로그인 서버 연결을 확인한 뒤 상태 확인을 누르세요. 로컬 테스트는 계속 사용할 수 있습니다.':
  state==='denied'?'테스트 계정 권한을 확인하세요.':'실제 AI 답변 비교는 상단에서 로그인하세요. 로컬 테스트는 로그인 없이 가능합니다.'
 if(window.qualityHosted&&state==='offline')el('authHint').textContent='개발 서버 연결을 확인한 뒤 상태 확인을 누르세요.'
 if(first&&!logged&&state!=='local'&&!window.qualityHosted)openAccount()
 if(state==='signedIn'&&accountDialog.open&&!centerAuth.busy)accountDialog.close()
 window.dispatchEvent(new Event('center-auth'))
}
function authBusy(busy){
 centerAuth.busy=busy
 for(const id of ['centerLogin','centerLogout','accountSubmit','accountCancel','accountTarget','accountId','accountPassword','authRefresh'])el(id).disabled=busy
}
async function accountAction(path,body){
 const res=await fetch('/quality/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 const result=await res.json()
 if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'인증 요청을 처리할 수 없습니다.')
 return result
}
el('centerLogin').onclick=openAccount
el('accountCancel').onclick=()=>accountDialog.close()
accountDialog.oncancel=e=>{if(centerAuth.busy)e.preventDefault()}
accountDialog.onclose=()=>el('accountForm').reset()
el('accountForm').oninput=()=>{if(!centerAuth.busy)el('accountError').textContent=''}
el('accountTarget').onchange=()=>{el('accountPassword').value=''}
el('accountForm').onsubmit=async e=>{
 e.preventDefault()
 if(centerAuth.busy)return
 centerAuth.epoch++
 authBusy(true)
 el('accountError').textContent='계정과 테스트 권한을 확인하고 있습니다…'
 try{
  const info=await accountAction('login',{target:el('accountTarget').value,login:el('accountId').value.trim(),password:el('accountPassword').value})
  displayAuth('signedIn',info)
  accountDialog.close()
 }catch(err){el('accountError').textContent=err.message}
 finally{
  el('accountPassword').value=''
  authBusy(false)
  if(accountDialog.open)el('accountPassword').focus()
 }
}
el('centerLogout').onclick=async()=>{
 centerAuth.epoch++
 authBusy(true)
 try{
  const info=await accountAction('logout',{})
  displayAuth('guest')
  if(!info.revoked)message('센터에서 로그아웃했습니다. 로그인 서버 연결이 끊겨 서버 세션 만료는 확인하지 못했습니다.',true)
 }catch(err){message(err.message,true)}
 finally{authBusy(false)}
}
async function checkCenterAuth(){
 if(centerAuth.busy||accountDialog.open)return
 if(centerAuth.checking){centerAuth.again=true;return}
 const epoch=centerAuth.epoch
 centerAuth.checking=el('authRefresh').disabled=true
 try{
  const res=await fetch('/quality/live-status',{cache:'no-store'})
  const info=res.ok?await res.json():{}
  if(epoch!==centerAuth.epoch)return
  if(res.ok)displayAuth('signedIn',info)
  else if(res.status===401)displayAuth(['signedIn','expired'].includes(centerAuth.state)?'expired':'guest')
  else displayAuth([403,404].includes(res.status)?'denied':'offline')
 }catch{if(epoch===centerAuth.epoch)displayAuth('offline')}
 finally{
  centerAuth.checking=false
  el('authRefresh').disabled=centerAuth.busy
  if(centerAuth.again){centerAuth.again=false;checkCenterAuth()}
 }
}
let authTimer
function scheduleAuth(){
 clearTimeout(authTimer)
 if(window.qualityHosted){
  if(!document.hidden)authTimer=setTimeout(checkCenterAuth,150)
  return
 }
 if(['#shops','#templates','#fixed','#cache','#coverage','#questions','#latency','#s06'].includes(location.hash)||location.hash==='#s05'||(location.hash==='#s01'&&el('micTarget').value==='practice')){
  if(initialCheck)displayAuth('local')
  return
 }
 if(!document.hidden)authTimer=setTimeout(checkCenterAuth,150)
}
window.addEventListener('hashchange',e=>{
 if(['#s05','#s06'].includes(location.hash)||['#s05','#s06'].includes(new URL(e.oldURL).hash)||centerAuth.state==='local')scheduleAuth()
})
el('authRefresh').onclick=checkCenterAuth
window.addEventListener('focus',scheduleAuth)
window.addEventListener('pageshow',scheduleAuth)
document.addEventListener('visibilitychange',scheduleAuth)
setInterval(()=>{if(!document.hidden)scheduleAuth()},60000)
scheduleAuth()
