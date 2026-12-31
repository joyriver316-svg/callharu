'use strict'
const bPercent=x=>(100*x.hits/x.n).toFixed(1)+'%'
const bScore=x=>bPercent(x)+' ('+x.hits+'/'+x.n+')'
const bLabels={big:'8B 단독',base:'기본 결합형',tuned:'탐색 결합형'}
function batchCompare(a,b){
 const x=a.total.tuned,y=b.total.tuned
 return '검증 정답률 '+bPercent(x)+' → '+bPercent(y)+' · 예상 평균 '+iTime(x.avg)+' → '+iTime(y.avg)+' · 8B 호출 절감률 '+x.saved+'% → '+y.saved+'%'
}
function bTable(headers,rows){
 return '<div class="wrapTable"><table><thead><tr>'+headers.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function bReview(r,t,index){
 const [threshold,margin]=t.limits
 const {big,base,tuned}=t.scores
 const routeCounts=['pattern','embed','big'].map(k=>intentNames[k]+' '+t.trials.tuned.filter(x=>x.route===k).length+'건').join(' · ')
 const missed=t.trials.tuned.map((x,i)=>x.correct?null:intentNames[x.route]+'에서 '+stEscape(r.labels[t.test[i].label])+' → '+stEscape(r.labels[x.pred])).filter(Boolean)
 const reason=tuned.hits<Math.max(big.hits,base.hits)?'검증 정답 수가 줄었습니다. 틀린 질문의 분류 경로를 확인하세요.':tuned.calls>base.calls?'기본값보다 8B 호출이 늘었습니다. 추가 검증이 필요합니다.':'검증 정답 수가 두 비교 방식 이상이고 8B 호출은 기본값 이하입니다.'
 const rows=t.test.map((x,i)=>{
  const a=t.trials.tuned[i]
  const label=v=>stEscape(r.labels[v])
  const route=stEscape(intentNames[a.route])
  const answer=v=>'<span class="badge '+(v.correct?'good':'bad')+'">'+label(v.pred)+'</span>'
  return [stEscape(x.q),label(x.label),answer(t.trials.big[i]),answer(t.trials.base[i]),answer(a),route,
    x.pattern!=null?'—':x.similarity.toFixed(3)+' / '+x.margin.toFixed(3),iTime(a.ms)]
 })
 return '<details class="bReview"><summary>'+stEscape(t.sector)+'　'+tuned.hits+'/'+tuned.n+' 정답 · 8B '+tuned.calls+'회 · '+(t.accepted?'후보':'보류')+'</summary>'+
 '<p>최소 유사도 '+threshold+' · 최소 점수 차이 '+margin+' · 탐색 정답 '+t.trainScore.hits+'/'+t.trainScore.n+' · 검증 정답 '+tuned.hits+'/'+tuned.n+'</p>'+
 '<p>'+reason+'</p><p>'+routeCounts+'<br>'+(missed.length?'오분류　'+missed.join(' / '):'검증 문항 모두 정답')+'</p>'+bTable(['검증 질문','정답','8B','기본','탐색','처리 경로','유사도 / 차이','예상 시간'],rows)+
 '<p><button data-sweep="'+r.id+'" data-sector-index="'+index+'">이 기준으로 개별 테스트 준비</button></p></details>'
}
function batchDescribe(r){
 const groups=Object.keys(bLabels)
 const total=groups.map(k=>{
  const x=r.total[k]
  return [bLabels[k],bScore(x),iTime(x.avg),x.calls+'회',x.saved+'%']
 })
 const rows=r.sectors.map(t=>{
  const {big,base,tuned}=t.scores
  return ['<b>'+stEscape(t.sector)+'</b>',t.limits.join(' / '),big.hits+' → '+base.hits+' → <b>'+tuned.hits+'</b>',
   iTime(big.avg)+' → '+iTime(base.avg)+' → <b>'+iTime(tuned.avg)+'</b>',
   tuned.calls+'/'+tuned.n,'<b>'+tuned.saved+'%</b>',t.accepted?'<span class="badge good">후보</span>':'<span class="badge">보류</span>']
 })
 // Descriptive only. This fallback uses validation outcomes, so it is not an independent score.
 const kept=r.sectors.map(t=>t.accepted?t.scores.tuned:t.scores.base)
 const sum=k=>kept.reduce((n,x)=>n+x[k],0)
 const mixed={n:sum('n'),hits:sum('hits'),calls:sum('calls')}
 const estimate=kept.reduce((n,x)=>n+x.avg*x.n,0)/mixed.n
 const mixedLine='보류 업종만 기본값을 유지하면 정답 '+bScore(mixed)+' · 예상 평균 '+iTime(estimate)+' · 8B '+mixed.calls+'회 ('+((1-mixed.calls/mixed.n)*100).toFixed(1)+'% 절감)입니다.'
 const base=r.total.base, tuned=r.total.tuned
 const net=tuned.hits-base.hits, saved=base.calls-tuned.calls
 const delta=(v,unit)=>v===0?'같음':Math.abs(v)+unit+(v>0?' 증가':' 감소')
 const n=r.sectors.filter(x=>x.accepted).length
 return '<section class="speech bReport"><div class="row"><h2>S06 · '+num(r.id)+'　전체 업종 검증</h2><small>'+dt(r)+'</small></div>'+
 '<div class="iRoute"><b>검증 정답률 '+bPercent(r.total.tuned)+'　·　예상 평균 '+iTime(r.total.tuned.avg)+'　·　8B 호출 '+r.total.tuned.saved+'% 절감</b><br>후보 '+n+'개 업종 · 보류 '+(r.sectors.length-n)+'개 업종 · 전체 검사 '+r.seconds+'초 (모델 준비 '+r.warmup+'초 포함)</div>'+
 bTable(['검증 방식','정답률','평균 분류 시간','8B 요청','절감률'],total)+
 (n<r.sectors.length?'<p class="iRoute"><b>기본값 유지 시뮬레이션</b><br>'+mixedLine+' 검증 결과를 보고 다시 계산한 값이므로 새 문항으로 확인하세요.</p>':'')+
 '<p><b>기본 결합형 대비</b>　정답 '+delta(net,'건')+' · 8B 요청 '+delta(-saved,'회')+' · 평균 시간 '+delta(Math.round(tuned.avg-base.avg),'ms')+'</p>'+
 '<p>8B 단독은 실측값입니다. 결합형은 문항별로 측정한 경로의 시간을 더한 예상치입니다. 준비 시간은 제외합니다. 기본 기준은 '+r.default.join(' / ')+'입니다.</p>'+
 '<h3>업종별 판단 기준</h3><p>정답 수와 평균 시간은 8B 단독 → 기본 결합형 → 탐색 결합형 순입니다. 호출 수와 절감률은 탐색 결합형 기준입니다.</p>'+
 bTable(['업종','유사도 / 차이','정답 수 (10문항)','평균 시간','8B 요청','절감률','판정'],rows)+
 '<p>업종별 '+r.grid.length+'개 조합 중 탐색용 10문항에서 고른 기준입니다. 별도 10문항에서 두 비교 방식보다 정답이 적거나 기본값보다 8B 요청이 많으면 보류합니다. 표본이 작아 운영 기준으로 자동 적용하지 않습니다.</p>'+
 '<h3>업종별 검증 질문</h3>'+r.sectors.map((t,i)=>bReview(r,t,i)).join('')+
 '<div class="row"><button data-fix="'+r.id+'">개선 이력 기록</button><button data-json="'+r.id+'">JSON 보기</button><button data-repeat="'+r.id+'">다시 테스트</button></div></section>'
}
document.addEventListener('click',e=>{
 const btn=e.target.closest('[data-sweep]')
 if(!btn||!iConfig||window.intentBusy)return
 if(window.batchRunning){message('전체 검사가 끝난 후 개별 기준을 불러올 수 있습니다.',true);return}
 const t=db.runs.find(r=>r.id===Number(btn.dataset.sweep)).sectors[Number(btn.dataset.sectorIndex)]
 location.hash='s06'
 iq('Sector').value=t.sector
 iCases()
 iq('Threshold').value=t.limits[0]
 iq('Margin').value=t.limits[1]
 iq('Methods').querySelectorAll('input').forEach(x=>x.checked=!x.disabled&&['hybrid','big'].includes(x.value))
 iq('Consent').checked=false
 iq('Unit').value=''
 iUpdate()
 iq('Status').textContent='탐색 기준을 이 화면에만 설정했습니다. 새로운 질문을 추가해 검증하세요.'
 requestAnimationFrame(()=>iq('Form').scrollIntoView({block:'start'}))
})
window.addEventListener('DOMContentLoaded',()=>{
 const ui=name=>document.getElementById('batch'+name)
 let timer,job=null,checking=false
 const latest=()=>db.runs.find(r=>r.batch)
 function show(r){
  if(!r)return
  ui('Result').innerHTML=batchDescribe(r)
  ui('Result').scrollIntoView({block:'start'})
 }
 function busy(value){
  window.batchRunning=value
  ui('Start').disabled=value||!!window.intentBusy
  ui('Stop').hidden=ui('Progress').hidden=!value
  iq('Start').disabled=value||iq('Start').disabled
  if(!value)iUpdate()
 }
 async function poll(){
  if(checking)return
  checking=true
  clearTimeout(timer)
  try{
   const p=await api('/intents/batch')
   const running=p.state==='running'
   busy(running)
   if(running){
    job=p.job
    ui('Progress').value=p.done
    ui('Status').textContent=p.done+'/180 완료 · '+(p.sector?p.index+'/9 '+p.sector+' · ':'')+p.phase+(p.question?' '+p.question+'/10':'')
    ui('Live').textContent=p.summary.map(x=>x.sector+' '+x.hits+'/'+x.n).join('　')
   }else{
    ui('Live').textContent=''
    if(p.state==='done'){
     if(!db.runs.some(r=>r.id===p.run))await refreshHistory()
     ui('Status').textContent=num(p.run)+' · 9개 업종 자동 저장 완료'
     if(job===p.job&&location.hash==='#s06')show(db.runs.find(r=>r.id===p.run))
    }else if(p.state==='failed')ui('Status').textContent='검사를 완료하지 못했습니다. 8B 모델과 임베딩을 확인하세요. '+p.error
    else if(p.state==='cancelled')ui('Status').textContent='검사를 중지했습니다. 미완료 결과는 저장하지 않았습니다.'
    else ui('Status').textContent='로컬 전용 · 외부 API 호출 없음'
    job=null
   }
   if(!running&&!latest())await refreshHistory()
   ui('Latest').hidden=!latest()
  }catch{
   ui('Status').textContent='진행 상태를 확인하지 못했습니다. 잠시 후 다시 확인합니다.'
   timer=setTimeout(poll,5000)
  }finally{
   checking=false
   if(window.batchRunning){clearTimeout(timer);timer=setTimeout(poll,2000)}
  }
 }
 ui('Start').onclick=async()=>{
  if(checking||window.intentBusy||window.batchRunning)return
  busy(true)
  ui('Result').replaceChildren()
  ui('Status').textContent='전체 검사 시작 중…'
  ui('Stop').disabled=true
  try{job=(await api('/intents/batch',{})).job}
  catch(e){busy(false);ui('Status').textContent=e.message;return}
  finally{ui('Stop').disabled=false}
  poll()
 }
 ui('Stop').onclick=async()=>{
  if(!job)return
  try{await api('/intents/batch/stop',{job});ui('Status').textContent='현재 문항을 마친 뒤 중지합니다.'}
  catch{await poll()}
 }
 ui('Latest').onclick=()=>show(latest())
 function enter(){if(location.hash==='#s06')poll()}
 window.addEventListener('hashchange',enter)
 enter()
})

