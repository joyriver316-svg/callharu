const sp=id=>el('speed'+id)
const spRate=(a,b)=>b?(100*a/b).toFixed(1)+'% ('+a+'/'+b+')':'해당 없음'
const spTime=ms=>ms==null?'—':(ms/1000).toFixed(2)+'초'
const spCost=n=>'$'+n.toFixed(6)
const speedScore=r=>r.rows.map(t=>qaNames[t.engine].split(' · ')[1]+' '+spTime(t.mean)).join(' / ')
let speedBusy=false,speedCases=[]
function speedOptions(){
 const item=speedCases[sp('Sector').value]
 if(!item)return
 const n=Number(sp('Count').value)*2
 const ready=['qwen','gpt'].every(k=>centerAuth.engines.includes(k))
 sp('Question').textContent=item[sp('Variant').value]
 sp('Plan').textContent='기본 '+n+'회 · 최대 '+n*(sp('Retry').checked?2:1)+'회 유료 API 호출 가능 · 결과는 로컬에 자동 저장됩니다.'
 sp('Run').disabled=speedBusy||!ready
 if(!speedBusy)sp('Status').textContent=ready?'두 모델 연결 가능':'상단 로그인 상태와 두 모델 연결을 확인하세요.'
}
function speedInit(cases){
 sp('Guide').innerHTML=metricGuide()
 speedLatest()
 speedCases=cases.filter(c=>c.live)
 choices('speedSector',speedCases.map((c,i)=>[i,c.sector]))
 speedOptions()
}
window.addEventListener('center-auth',speedOptions)
sp('Form').oninput=()=>{sp('Result').replaceChildren();speedOptions()}
function speedRepeat(r){
 location.hash='s04'
 sp('Sector').value=r.case
 sp('Count').value=r.repeat
 sp('Variant').value=r.variant
 sp('Retry').checked=r.retry
 sp('Result').replaceChildren()
 speedOptions()
}
function spTable(rows,cols){
 return '<div class="wrapTable"><table><thead><tr>'+cols.map(c=>'<th>'+c+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function speedLatest(){
 const recent=new Map()
 for(const r of db.runs)if(r.scenario==='S04'&&!recent.has(r.sector))recent.set(r.sector,r)
 sp('Latest').innerHTML=recent.size?spTable([...recent.values()].flatMap(r=>r.rows.map(t=>[
  '<button data-open="'+r.id+'">'+r.sector+' · '+num(r.id)+'</button>',qaNames[t.engine],spTime(t.mean),spRate(t.first,t.count),t.errors503,t.timeouts,spRate(t.recovered,t.retries),spCost(t.usd)
 ])),['업종 · 실행','모델','평균 응답','최초 성공률','503','타임아웃','재시도 성공률','예상 비용']):'<p>첫 측정을 완료하면 업종별로 두 모델의 최근 결과를 비교할 수 있습니다.</p>'
}
const providerName=k=>k==='qwen'?'SiliconFlow':'OpenAI'
function diagnosis(x){
 const code=x.providerStatus
 if(code){
  const known={
   400:['요청 형식 오류','모델 이름과 요청 파라미터를 확인하세요.'],
   401:['공급자 인증 실패','서비스 운영자가 공급자 키의 유효기간과 설정을 확인해야 합니다.'],
   402:['결제 또는 크레딧 확인 필요','공급자 대시보드에서 결제 상태와 잔액을 확인하세요.'],
   403:['공급자 접근 거부','모델 사용 권한과 계정 제한을 확인하세요.'],
   404:['공급자 리소스 없음','모델 이름과 API 주소를 확인하세요.'],
   422:['입력 조건 오류','메시지 형식과 길이 제한을 확인하세요.'],
   429:['호출량 또는 이용 한도 제한','연속 호출을 멈추고 공급자의 요청 한도와 잔여 할당량을 확인하세요.'],
   503:['공급자 서비스 이용 불가','공급자 상태를 확인한 뒤 호출 간격을 늘려 다시 측정하세요.']
  }
  if(x.timeout)return ['공급자 응답 시간 초과','지연 추세와 시간 제한을 확인하세요.']
  return known[code]||(code>=500?['공급자 서버 오류','공급자 상태와 발생 시각을 확인하고 간격을 두고 재측정하세요.']:['공급자 요청 거절','공급자 로그에서 세부 사유를 확인하세요.'])
 }
 if(!x.signal)return ['이전 기록에 세부 원인 없음','같은 조건으로 다시 테스트해 진단 정보를 수집하세요.']
 const signals={
  provider_timeout:['콜하루에서 공급자 응답 대기 시간 초과','공급자 지연과 상담 API의 20초 제한을 확인하세요.'],
  provider_connection:['콜하루와 공급자 사이 연결 오류','서비스 운영자가 네트워크와 TLS 연결을 확인해야 합니다.'],
  configuration:['공급자 인증 설정 누락','서비스 운영자에게 모델 키 설정 확인을 요청하세요.'],
  provider_format:['공급자의 답변이 비었거나 해석할 수 없음','응답 형식과 출력 제한을 확인하세요.'],
  local_timeout:['로컬에서 상담 API 대기 시간 초과','상담 서버 연결과 응답 지연을 확인하세요.'],
  local_connection:['로컬과 상담 API 간 연결 실패','선택한 상담 서버 연결을 확인하세요.'],
  invalid:['상담 응답 형식 오류','응답에 필요한 필드와 답변 내용이 있는지 확인하세요.']
 }
 if(signals[x.signal])return signals[x.signal]
 if([401,403].includes(x.status))return ['상담 API 인증 또는 권한 오류','센터에 다시 로그인하고 테스트 권한을 확인하세요.']
 if(x.status===429)return ['상담 API 호출 제한','반복 실행을 멈추고 제한이 풀린 뒤 다시 실행하세요.']
 return ['상담 API 오류 · 세부 원인 미제공','실행 시각과 오류 코드를 기준으로 상담 서비스 로그를 확인하세요.']
}
function apiReport(engine,attempts,retry,round=''){
 if(!attempts?.length||attempts[0].ok)return ''
 const first=attempts[0],second=attempts[1]
 const outcome=second?(second.ok?'재시도 성공':'재시도 실패'):
  !first.signal?'재시도 기록 없음':!first.retryable?'재시도 대상 아님':!retry?'재시도 꺼짐':'재시도 미실행'
 return '<div class="apiReport"><b>'+providerName(engine)+' '+round+' · '+outcome+'</b>'+attempts.map((x,i)=>{
  const title=(i?'재시도':'최초 호출')+' · '+(x.stage==='start'?'대화 준비':x.stage==='say'?'답변 요청':'단계 미기록')+(x.ms!=null?' · '+spTime(x.ms):'')
  if(x.ok)return '<p>'+title+' · 정상 응답</p>'
  const [cause,tip]=diagnosis(x)
  const status=x.legacy?'기존 기록 '+x.status:x.status?'상담 API HTTP '+x.status:'상담 API 코드 없음'
  const upstream=x.stage==='start'?'공급자 호출 전':x.providerStatus?'공급자 HTTP '+x.providerStatus:'공급자 코드 확인 불가'
  return '<p>'+title+'<br><strong>'+status+' · '+upstream+'</strong><br>원인 · '+cause+'<br>개선 · '+tip+'</p>'
 }).join('')+'</div>'
}
function metricGuide(){
 const items=[
 ['평균 응답 시간','성공한 답변을 받기까지 걸린 평균 시간입니다. 낮을수록 빠릅니다.'],
 ['P95 응답 시간','성공 응답의 95%가 이 시간 안에 도착했습니다. 표본이 5개 이하면 가장 느린 응답과 같습니다.'],
 ['최초 호출 성공률','재시도 없이 성공한 회차 ÷ 실행 회차입니다. 기본 안정성을 보여줍니다.'],
 ['최종 성공률','재시도로 복구한 회차까지 포함한 성공 회차 ÷ 실행 회차입니다.'],
 ['503 오류','콜하루 상담 API가 HTTP 503을 반환한 시도 수입니다. 공급자 코드와 다를 수 있습니다.'],
 ['타임아웃','시간 초과가 확인된 시도 수입니다. 같은 시도가 503에도 집계될 수 있습니다.'],
 ['재시도 성공률','복구한 회차 ÷ 실제 재시도 수입니다. 재시도가 없으면 해당 없음으로 표시합니다.'],
 ['예상 비용','재시도를 포함한 추정 토큰 수와 모델 단가로 계산한 USD 금액입니다. 실제 청구액과 다를 수 있습니다.']
 ]
 return '<details class="metricGuide"><summary>비교 항목 8개 · 지표 읽는 법</summary>'+spTable(items,['측정 항목','확인할 내용'])+'</details>'
}

function spIssue(x){
 if(x.ok)return 'HTTP 200'
 return [x.status?'상담 '+x.status:'상담 코드 없음',x.providerStatus?'공급자 '+x.providerStatus:'',x.timeout?'타임아웃':''].filter(Boolean).join(' · ')
}
function speedDescribe(r){
 const attempts=[],notes=[]
 for(const t of r.rows){
  const name=qaNames[t.engine], advice=[]
  t.rounds.forEach((round,i)=>round.forEach((x,j)=>attempts.push([i+1,name,j?'재시도':'최초',x.stage==='say'?'답변':'대화 준비',spIssue(x),spTime(x.ms),x.inputs+' / '+x.outputs,spCost(x.usd)])))
  t.rounds.forEach((round,i)=>{
   if(!round[0].ok)advice.push(apiReport(t.engine,round,r.retry,(i+1)+'회차'))
  })
  notes.push('<div><b>'+name+'</b>'+(advice.join('')||' · 최초 호출 모두 성공')+'</div>')
 }
 const metrics=spTable(r.rows.map(t=>[qaNames[t.engine],spTime(t.mean),spTime(t.p95),spRate(t.first,t.count),spRate(t.final,t.count),t.errors503,t.timeouts,spRate(t.recovered,t.retries),spCost(t.usd)]),['모델','평균','P95','최초 성공률','최종 성공률','503','타임아웃','재시도 성공률','예상 비용'])
 const logs=spTable(attempts.sort((a,b)=>a[0]-b[0]),['회차','모델','시도','단계','결과','소요 시간','추정 입력 / 출력 토큰','예상 비용'])
 return `<section><div class="row"><h2>${num(r.id)}　S04 · ${r.sector}　${badge(r.result)}</h2><small>${dt(r)}</small></div>
 <b>${stEscape(r.question)}</b><p>모델별 ${r.rows[0].count} / ${r.repeat}회 실행 · 재시도 ${r.retry?'최대 1회':'없음'} · 총 예상 비용 ${spCost(r.rows.reduce((s,t)=>s+t.usd,0))}</p>
 ${metrics}${metricGuide()}<p class="tip">시간은 성공 응답 기준 · 503과 시간 초과는 중복될 수 있습니다. 비용은 추정치입니다. 표본이 작으면 평균과 P95가 크게 달라질 수 있습니다.</p>
 <div class="stNote"><b>진단과 개선 방안</b>${notes.join('')}</div>
 <p>최초 전부 성공 시 통과, 재시도 복구 또는 조기 중단 시 보류, 미복구 시 실패입니다. 속도는 별도 수치로 비교합니다.</p>
 <details><summary>시도별 기록 · ${attempts.length}건</summary>${logs}<p>100만 토큰당 USD 입력 / 출력　${r.rows.map(t=>qaNames[t.engine]+' '+t.prices.join(' / ')).join('　')}</p></details>
 <p>관련 조치 · ${db.events.filter(e=>e.run_id===r.id).map(e=>e.change+' ('+e.stage+')').join(' → ')||'미기록'}</p>
 <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}
function speedCompare(a,b){
 if(a.sector!==b.sector||a.question!==b.question||a.repeat!==b.repeat||a.retry!==b.retry)return '측정 조건이 다릅니다. 같은 업종·질문·횟수·재시도 조건으로 비교하세요.'
 return a.rows.map((x,i)=>{
  const y=b.rows[i]
  return qaNames[x.engine]+'　평균 '+spTime(x.mean)+' → '+spTime(y.mean)+' · 최초 성공 '+spRate(x.first,x.count)+' → '+spRate(y.first,y.count)+' · 비용 '+spCost(x.usd)+' → '+spCost(y.usd)
 }).join('<br>')
}
sp('Form').onsubmit=async e=>{
 e.preventDefault()
 if(speedBusy||sp('Run').disabled)return
 const body={ref:crypto.randomUUID(),case:+sp('Sector').value,variant:sp('Variant').value,repeat:+sp('Count').value,retry:sp('Retry').checked}
 speedBusy=sp('Fields').disabled=true
 sp('Result').replaceChildren()
 const start=Date.now()
 const tick=()=>sp('Status').textContent='두 모델 측정 중 · '+Math.floor((Date.now()-start)/1000)+'초 경과'
 tick()
 const timer=setInterval(tick,1000)
 let status
 try{
  const {id}=await api('/speed',body)
  await refreshHistory()
  sp('Result').innerHTML=speedDescribe(db.runs.find(r=>r.id===id))
  sp('Result').scrollIntoView()
  status=num(id)+' · 자동 저장 완료'
 }catch(error){status=error.message;checkCenterAuth()}
 finally{
  clearInterval(timer)
  speedBusy=sp('Fields').disabled=false
  speedOptions()
  sp('Status').textContent=status
 }
}
window.addEventListener('beforeunload',e=>{if(speedBusy){e.preventDefault();e.returnValue=true}})
