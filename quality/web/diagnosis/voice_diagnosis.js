// S01: an offline replay, not a microphone capture. Only summary metrics survive a run.
function setupVoiceDiagnosis(isBusy,localSample=false){
 const lab=$('voiceLab'), link=$('voiceLink'), catalog=document.querySelector('.atBody')
 link.hidden=false
 lab.innerHTML=`
 <div class="vdHead"><div><small>S01　 /　 미용실 · 커트 가격 문의</small>
 <h1>음성 잡음 진단</h1>
 <p>같은 음성을 기존 20ms 분할 재생과 새 AudioWorklet 연속 버퍼로 재생해 차이를 측정합니다.</p></div>
 <div class="vdActions"><button id="vdRun" class="atPrimary">4단계 전후 비교</button>
 <button id="vdStop" hidden>중단</button><button id="vdExport" disabled>결과 저장</button></div></div>
 <div class="vdHint">예시 음원 · 마이크와 실제 전화 사용 없음 · 외부 AI 호출 없음 · 이 탭에 최근 10건 보관</div>
 <ol id="vdSteps"></ol>
 <section id="vdFinding" aria-live="polite"></section>
 <section id="vdListen" hidden><h2>개선 전후 듣기 · 48 kHz</h2>
 <p>20ms 구간마다 연속 기준과의 최대 차이를 같은 눈금으로 표시합니다. 주황색은 개선 전, 청록색은 개선 후입니다.</p>
 <canvas id="vdPlot" width="1200" height="128" aria-label="위쪽은 개선 전, 아래쪽은 개선 후의 오차"></canvas>
 <div id="vdClips"></div>
 <button id="vdStream">20ms 실시간 재생</button>
 <span role="status" id="vdLive"></span>
 <p>이 기기에서 20ms 간격으로 예시를 보내 실제 상담용 재생기를 확인합니다. 첫 프레임 전송부터 출력 시작 알림까지 측정합니다. 장치 준비 시간은 별도로 표시합니다.</p></section>
 <section><h2>이 탭의 실행 이력</h2><p id="vdSaved" role="status"></p><div id="vdHistory"></div></section>`
 if(localSample){
  const mic=document.createElement('a')
  mic.href='http://127.0.0.1:8033/#s01'
  mic.textContent='AI 품질 관리 센터 · 상담 및 이력 ↗'
  lab.querySelector('.vdActions').prepend(mic)
 }
 const el=id=>$('vd'+id)
 const names=[localSample?'로컬 예시 조회':'개별 API','음원 연동','상담 재생','품질 진단']
 const urls=[], key='haru.voice.s01.v2'
 let history=[], controller, report
 try{const saved=JSON.parse(sessionStorage.getItem(key));if(Array.isArray(saved))history=saved.slice(0,10)}catch{}
 function historyView(){
  el('History').innerHTML=history.map(h=>`<div class="vdRow"><time>${esc(new Date(h.time).toLocaleString('ko-KR'))}</time>
   <b>${esc(h.state)}</b><span>${esc(h.detail)}</span></div>`).join('')||'아직 실행한 진단이 없습니다.'
 }
 function steps(rows){
  el('Steps').innerHTML=names.map((title,i)=>{
   const [state,detail]=rows[i]||['대기','']
   return `<li data-state="${esc(state)}"><small>0${i+1}　${esc(state)}</small><h2>${title}</h2><span>${esc(detail)}</span></li>`
  }).join('')
 }
 let stopLive=null
 function listenLive(frames){
  if(stopLive){stopLive();return}
  lab.querySelectorAll('audio').forEach(a=>a.pause())
  const button=el('Stream'), status=el('Live')
  const ctx=new AudioContext()
  let index=0, timer, first, restarts=0, overflows=0, stopped=false
  const init=performance.now()
  let start
  function finish(text='재생 중단'){
   if(stopped)return
   stopped=true
   clearTimeout(timer)
   player.close()
   ctx.close().catch(()=>{})
   stopLive=null
   button.textContent='20ms 실시간 재생'
   status.textContent=text
  }
  const player=haruLiveOutput(ctx,()=>finish('AudioWorklet을 불러오지 못했습니다.'),event=>{
   if(stopped)return
   if(event==='ready'){
    clearTimeout(timer)
    start=performance.now()
    tick()
   }
   if(event==='start'){
    if(first===undefined)first=Math.round(performance.now()-start)
    else restarts++
   }
   if(event==='overflow')overflows++
   if(event==='empty'&&index===frames.length){
    report.stream={setupMs:Math.round(start-init),firstOutputNotificationMs:first,restarts,overflows,rate:ctx.sampleRate}
    clearTimeout(timer)
    timer=setTimeout(()=>finish(`장치 준비 ${report.stream.setupMs}ms · 출력 시작 알림 ${first}ms · 재버퍼링 ${restarts}회 · 버퍼 초과 ${overflows}회`),120)
   }
  })
  stopLive=finish
  button.textContent='재생 중단'
  status.textContent='예시 음원을 실시간으로 전송 중입니다.'
  function tick(){
   if(stopped)return
   player.push(frames[index++])
   timer=index===frames.length
    ?setTimeout(()=>finish('재생 완료를 확인하지 못했습니다.'),3000)
    :setTimeout(tick,Math.max(0,start+20*index-performance.now()))
  }
  timer=setTimeout(()=>finish('오디오 장치 준비 시간이 초과됐습니다.'),5000)
  ctx.resume().catch(()=>finish('브라우저 재생 권한을 확인하세요.'))
 }
 window.addEventListener('pagehide',()=>stopLive?.())

 function resetAudio(){
  stopLive?.()
  el('Live').textContent=''
  el('Stream').onclick=null
  el('Listen').hidden=true
  el('Clips').replaceChildren()
  urls.splice(0).forEach(u=>URL.revokeObjectURL(u))
 }
 function route(){
  const active=location.hash==='#voice'
  if(active&&isBusy()){location.hash='';alert('진행 중인 API 테스트가 끝난 뒤 열어 주세요.');return}
  if(!active){stopLive?.();controller?.abort();lab.querySelectorAll('audio').forEach(a=>a.pause())}
  catalog.hidden=active
  lab.hidden=!active
  link.href=active?'#catalog':'#voice'
  link.textContent=active?'API 목록으로':'음성 품질 진단'
  window.scrollTo(0,0)
 }
 steps([])
 historyView()
 el('Finding').innerHTML='<h2>진단 준비</h2><p>공개 예시에서 미용실 답변을 찾고 8kHz 전화 음성으로 변환합니다. 현재 브라우저에서 44.1kHz와 48kHz 출력을 각각 검사합니다.</p>'
 window.addEventListener('hashchange',route)
 route()

 function showAudio(result){
  const c=el('Plot'), g=c.getContext('2d')
  g.clearRect(0,0,c.width,c.height)
  for(const [offset,color,bars] of [[0,'#c45c22',result.before.peaks],[64,'#087b76',result.after.peaks]]){
   const w=c.width/bars.length
   g.fillStyle=color
   g.fillRect(0,offset+62,c.width,1)
   bars.forEach((v,i)=>{const h=Math.min(61,v*100);g.fillRect(i*w,offset+62-h,Math.max(1,w-1),h)})
  }
  for(const [label,clip] of [['개선 전 · 분할 재생',result.before.output],['개선 후 · 연속 버퍼',result.after.output],['비교 기준 · 일괄 재생',result.whole],['개선 전 차이음',result.before.delta],['개선 후 차이음',result.after.delta]]){
   const url=URL.createObjectURL(wave(clip,48000))
   urls.push(url)
   const box=document.createElement('div'), audio=document.createElement('audio')
   audio.controls=true
   audio.src=url
   audio.onplay=()=>{stopLive?.();lab.querySelectorAll('audio').forEach(other=>{if(other!==audio)other.pause()})}
   box.append(label,audio)
   el('Clips').append(box)
  }
  el('Listen').hidden=false
 }
 function wave(samples,rate){
  const bytes=new ArrayBuffer(44+samples.length*2),view=new DataView(bytes)
  const put=(at,s)=>[...s].forEach((ch,i)=>view.setUint8(at+i,ch.charCodeAt(0)))
  put(0,'RIFF');put(8,'WAVEfmt ');put(36,'data')
  for(const [at,n] of [[4,bytes.byteLength-8],[16,16],[24,rate],[28,rate*2],[40,bytes.byteLength-44]])view.setUint32(at,n,true)
  for(const [at,n] of [[20,1],[22,1],[32,2],[34,16]])view.setUint16(at,n,true)
  samples.forEach((x,i)=>view.setInt16(44+i*2,Math.round(Math.max(-1,Math.min(1,x))*32767),true))
  return new Blob([bytes],{type:'audio/wav'})
 }
 async function read(path,signal,binary=false){
  const res=await fetch(path,{signal,cache:'no-store',redirect:'error'})
  if(!res.ok)throw Error(path+' · HTTP '+res.status)
  if(!binary)return res.json()
  if(!res.headers.get('Content-Type')?.startsWith('audio/'))throw Error('음원 형식이 올바르지 않습니다.')
  const data=await res.arrayBuffer()
  if(!data.byteLength||data.byteLength>2000000)throw Error('음원 크기를 확인하세요.')
  return data
 }
 const {framesFor,compare}=haruCompare
 const pct=x=>x>0&&x<.0001?'0.01% 미만':(x*100).toFixed(2)+'%'
 const recommendations=[
  localSample?'로컬 home/voices.json과 예시 음원을 확인하세요.':'매장 테스트 계정 로그인과 개발 서버 연결, 미용실 가격 예시 등록 여부를 확인하세요.',
  '음원 경로와 파일 형식, 브라우저 디코딩 지원을 확인하세요. 재생 방식에 대한 판정은 보류합니다.',
  '브라우저의 오프라인 오디오 지원과 프레임 형식, 출력 길이를 확인하세요.',
  '입력과 브라우저 조건을 확인한 후 다시 실행하세요.'
 ]
 function finding(state,reason,action,metrics=[]){
  const m=metrics.map(({rate,before,after})=>`<div class="vdPair">
   <h3>${rate/1000} kHz</h3><b>개선 전</b><b>개선 후</b>
   <span>상대 오차</span><span>${pct(before.relative)}</span><strong>${pct(after.relative)}</strong>
   <span>큰 차이 구간</span><span>${before.affected}개</span><strong>${after.affected}개</strong>
   <span>경계 집중도</span><span>${pct(before.share)}</span><strong>${after.relative<.00001?'미미한 차이':pct(after.share)}</strong>
   <span>품질 판정</span><span>${before.state}</span><strong>${after.state}</strong>
  </div>`).join('')
  el('Finding').innerHTML=`<h2>${esc(state)}</h2><p>${esc(reason)}</p><div class="vdGrid">${m}</div>
  <div class="vdAdvice"><b>개선 및 재검증</b><p>${esc(action)}</p></div>
  <details><summary>측정 기준과 한계</summary>
  <p>상대 오차는 연속 출력 대비 두 출력 차이의 RMS 비율입니다. 차이 에너지 중 프레임 경계 ±1ms에 모인 비중이 경계 집중도입니다. 최대 차이가 전체 진폭의 1% 이상인 20ms 구간을 셉니다.</p>
  <p>S01 임시 기준 v2 · 상대 오차 0.5% 미만은 통과, 그 이상이며 경계 집중도 80% 이상이고 큰 차이가 3구간 이상이면 경계 차이로 분류합니다. 두 주파수 판정이 다르면 보류합니다.</p>
  <p>고정 예시를 20ms 간격으로 입력한 오프라인 비교입니다. 두 방식 모두 초기 대기 80ms는 제외했습니다. 차이음은 각 출력에서 일괄 재생 기준을 뺀 소리입니다. 실시간 WebSocket 전송, 음성 인식·합성 API, 장치 반향, 실제 청감은 별도 확인이 필요합니다.</p></details>`
 }
 async function run(){
  if(controller||isBusy())return
  controller=new AbortController()
  const signal=controller.signal
  const timer=setTimeout(()=>controller?.abort('timeout'),30000)
  el('Run').disabled=el('Export').disabled=true
  el('Stop').hidden=false
  resetAudio()
  const rows=[], metrics=[], started=performance.now()
  let index=0, state='',detail='', reason='',action='',input={}
  const update=(s,d)=>{rows[index]=[s,d];steps(rows)}
  const next=d=>{signal.throwIfAborted();update('통과',d);index++;update('실행 중','측정하고 있습니다.')}
  update('실행 중',localSample?'로컬 예시 확인':'매장 권한과 예시 API 확인')
  el('Finding').textContent='현재 실행에서 수집한 결과만 분석합니다.'
  try{
   let row
   if(localSample){
    const sample=await read('/sample/voice.json',signal)
    if(sample.sector==='미용실'&&sample.question==='커트 비용은 얼마인가요?'){
     row=['가격',sample.question,sample.reply,'/haru-audio/'+sample.file]
    }
   }else{
    await read('/api/api-test/catalog',signal)
    const options=await read('/api/haru-options',signal)
    row=options.examples?.['미용실']?.[1]?.find(r=>r[1]==='커트 비용은 얼마인가요?')
   }
   if(!row?.[2]||!/^\/haru-audio\/haru-\d\d\.mp3$/.test(row[3]))throw Error('가격 답변 또는 예시 음원 주소가 없습니다.')
   next('HTTP 200 · '+row[1])
   const data=await read(row[3],signal,true)
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),v=>v.toString(16).padStart(2,'0')).join('')
   const decoded=await new OfflineAudioContext(1,1,8000).decodeAudioData(data)
   if(decoded.duration<.5||decoded.duration>20||decoded.sampleRate!==8000)throw Error('예상 음원 길이 또는 샘플레이트가 아닙니다.')
   const pcm=decoded.getChannelData(0)
   if(!pcm.some(x=>Math.abs(x)>.001))throw Error('예시 음원에 소리가 없습니다.')
   const frames=framesFor(pcm)
   input={path:row[3],sha256:hash,samples:pcm.length,frames:frames.length}
   next(decoded.duration.toFixed(2)+'초 · 8 kHz · '+frames.length+'프레임')
   for(const rate of [44100,48000]){
    update('실행 중',rate/1000+' kHz 출력 비교')
    const result=await compare(frames,pcm.length,rate)
    signal.throwIfAborted()
    metrics.push(result.metrics)
    if(rate===48000){showAudio(result);el('Stream').onclick=()=>listenLive(frames)}
   }
   next('44.1 / 48 kHz · 두 방식 재생 완료')
   const passed=metrics.every(v=>v.after.state==='통과')
   const improved=passed&&metrics.every(v=>v.before.state==='경계 차이')
   if(improved){
    state='프레임 경계 잡음 개선 확인'
    reason='기존 방식에서는 20ms 경계에 오차가 집중됐습니다. 새 방식은 다음 프레임까지 샘플과 재생 위치를 이어 두 출력 모두 기준을 통과했습니다.'
    action='개선 전후 음성과 차이음을 들어 보세요. 실제 통화에서는 수신 간격과 버퍼 고갈, 끼어들기 지연을 추가로 확인하세요.'
    update('통과','두 주파수 모두 경계 차이 해소')
   }else if(passed){
    state='개선 후 기준 통과 · 기존 결함 재현 불충분'
    reason='기존 방식에서 경계 차이가 일관되게 재현되지 않아 개선 효과를 확정할 수 없습니다.'
    action='같은 음원과 브라우저에서 재검증하세요.'
    update('판정 보류','기존 결함 재현 불충분')
   }else{
    const failed=metrics.some(v=>v.after.state==='경계 차이')
    state=failed?'개선 후에도 경계 차이 검출':'개선 판정 보류'
    reason='개선 후 출력이 두 주파수에서 모두 기준을 충족하지 못했습니다.'
    action='프레임 순서, 재생 위치와 샘플레이트 변환, 버퍼 고갈을 확인하세요.'
    update(failed?'실패':'판정 보류','추가 확인 필요')
   }
   detail='48 kHz 오차 '+pct(metrics[1].before.relative)+' → '+pct(metrics[1].after.relative)
   const last=history.find(h=>h.hash===hash&&h.browser===navigator.userAgent&&Number.isFinite(h.relative))
   if(last){
    const change=(metrics[1].after.relative-last.relative)*100
    detail+=' · 직전 동일 입력 대비 '+(change>0?'+':'')+change.toFixed(2)+'%p'
   }
  }catch(e){
   const stopped=signal.aborted&&signal.reason!=='timeout'
   state=stopped?'중단':names[index]+' 검사 미완료'
   detail=stopped?'사용자가 중단했습니다.':signal.aborted?'30초 시간 초과':e.message
   reason=detail
   action=stopped?'필요할 때 다시 실행하세요.':recommendations[index]
   update(stopped?'중단':index>=2?'판정 보류':'실패',detail)
   for(let i=index+1;i<4;i++)rows[i]=['차단','선행 검사 미완료']
   steps(rows)
  }finally{
   clearTimeout(timer)
   controller=null
   el('Stop').hidden=true
   el('Run').disabled=el('Export').disabled=false
   el('Run').textContent='동일 조건 재검증'
  }
  finding(state,reason,action,metrics)
  const time=new Date().toISOString()
  report={case:'S01',source:localSample?'local-sample':'server',rule:'v2',startupBufferMs:80,time,comparison:detail,elapsedMs:Math.round(performance.now()-started),input,
   steps:rows.map(([status,note],i)=>({name:names[i],status,note})),metrics,state,reason,action}
  history=[{time,state,detail,hash:input.sha256,browser:navigator.userAgent,relative:metrics[1]?.after.relative},...history].slice(0,10)
  try{sessionStorage.setItem(key,JSON.stringify(history))}catch{}
  historyView()
  if(localSample&&state!=='중단'){
   const row={ref:crypto.randomUUID(),source:'sample',reason:metrics.length===2?'ok':'render',
    samples:input.samples||0,frames:input.frames||0,metrics:metrics.length===2?metrics:[]}
   el('Saved').textContent='품질 관리 센터에 저장 중…'
   try{
    const res=await fetch('/sample/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(row)})
    if(!res.ok)throw Error()
    const {id}=await res.json()
    el('Saved').innerHTML='<a href="http://127.0.0.1:8033/#runs">T-'+String(Number(id)).padStart(4,'0')+' · 품질 관리 센터에서 보기 ↗</a>'
   }catch{el('Saved').textContent='센터 저장 실패 · 결과 저장 후 실행 이력에서 JSON을 가져오세요.'}
  }
 }
 el('Stop').onclick=()=>controller?.abort()
 el('Run').onclick=run
 el('Export').onclick=()=>{
  if(!report)return
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}))
  a.download='callharu-S01-'+Date.now()+'.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
}
