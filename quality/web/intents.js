'use strict'
const intentNames={hybrid:'결합형',pattern:'Python 패턴',embed:'임베딩',small:'Qwen3 0.6B',big:'Qwen3 8B',gpt:'GPT-4o mini'}
const iq=name=>el('intent'+name)
const iChecked=name=>Array.from(iq(name).querySelectorAll('input:checked:not(:disabled)'),x=>x.value)
const iTime=v=>v==null?'—':v>=1000?(v/1000).toFixed(2)+'초':v<.01?'0.01ms 미만':v.toFixed(2)+'ms'
const iRate=(r,x)=>(100*x.hits/r.questions.length).toFixed(1)+'%'
const iCost=x=>x.usd==null?'미확인':x.method==='gpt'?'$'+x.usd.toFixed(8):'$0'
let iConfig
window.intentBusy=false
function intentScore(r){
 if(r.batch)return r.total.tuned.hits+'/'+r.total.tuned.n+' 정답 · 8B '+r.total.tuned.saved+'% 절감'
 return '전체 '+r.rows.reduce((n,x)=>n+x.hits,0)+'/'+(r.rows.length*r.questions.length)+' 정답 · 오류 '+r.rows.reduce((n,x)=>n+x.errors,0)+'건'
}
function iTrace(s,r){
 if(!s.route)return ''
 const reasons={match:'단일 패턴 일치',confident:'두 기준 충족',low:'유사도 부족',close:'후보 점수 근접'}
 const why=s.error?'처리 오류':reasons[s.reason]
 const score=s.candidate==null?'':'<br>후보 '+stEscape(r.labels[s.candidate])+' '+s.similarity.toFixed(3)+' · 차이 '+s.margin.toFixed(3)
 return '<small class="iTrace">'+intentNames[s.route]+' · '+why+score+'</small>'
}
function iSummary(r){
 const h=r.rows.find(x=>x.method==='hybrid')
 if(!h)return ''
 const b=r.rows.find(x=>x.method==='big')
 const count=m=>h.samples.filter(s=>s.route===m&&!s.error).length
 const total=r.questions.length
 const cost=x=>x.bigKRW.toLocaleString('ko-KR',{maximumFractionDigits:4})+'원'
 const same=b&&!b.errors&&!h.errors
 const delta=same?'<br>8B 단독 대비 정답 '+(h.hits-b.hits>0?'+':'')+(h.hits-b.hits)+'건 · 평균 '+iTime(b.avg)+' → '+iTime(h.avg)+' · 8B 호출 '+b.bigCalls+' → '+h.bigCalls+'회':''
 const price=h.bigKRW==null?'':'<br>8B 1,000회당 '+r.routing.perThousand+'원 가정 · '+(b?'단독 '+cost(b)+' / ':'')+'결합형 '+cost(h)+' (실제 청구액과 별도)'
 return '<div class="iRoute"><b>결합형 처리 결과</b>　Python '+count('pattern')+'건 · 임베딩 '+count('embed')+'건 · 8B '+count('big')+'건 · 오류 '+h.errors+'건<br>최소 유사도 '+r.routing.threshold+' · 최소 점수 차이 '+r.routing.margin+' · 8B 요청 '+h.bigCalls+'/'+total+'회'+(!h.errors?' · 호출 생략 '+((total-h.bigCalls)*100/total).toFixed(1)+'%':'')+delta+price+'</div>'
}
function intentDescribe(r){
 if(r.batch)return batchDescribe(r)
 const names=r.rows.map(x=>intentNames[x.method])
 const rows=r.rows.map((x,i)=>{
  const rest=x.samples.slice(1).filter(s=>!s.error)
  const avg=rest.length?rest.reduce((v,s)=>v+s.ms,0)/rest.length:null
  const err=x.samples.filter(s=>s.error).length
  return '<tr><td><b>'+names[i]+'</b></td><td><b>'+iRate(r,x)+'</b> ('+x.hits+'/'+r.questions.length+')</td><td>'+iTime(x.avg)+'</td><td>'+iTime(x.samples[0].ms)+'</td><td>'+iTime(avg)+'</td><td>'+iCost(x)+'</td><td>'+err+'</td></tr>'
 }).join('')
 const questions=r.questions.map(([q,expected],j)=>{
  const answers=r.rows.map(x=>{
   const s=x.samples[j]
   const extra=s.route?'':s.similarity!=null?' · 유사도 '+s.similarity.toFixed(3):s.input!=null?' · 입력 '+s.input+' / 출력 '+s.output:''
   return '<td><span class="badge '+(s.error?'':s.correct?'good':'bad')+'">'+stEscape(s.error||r.labels[s.pred]||'미분류')+'</span><br><small>'+iTime(s.ms)+extra+'</small>'+iTrace(s,r)+'</td>'
  }).join('')
  return '<tr><td class="iQuestion">'+stEscape(q)+'<br><b>정답 · '+stEscape(r.labels[expected])+'</b></td>'+answers+'</tr>'
 }).join('')
 const advice={hybrid:'패턴 오답은 별칭을 확인하고, 임베딩 오답은 두 기준을 높여 다시 비교하세요. 8B로 넘어간 오답은 분류 지시와 후보 의도를 확인하세요.',pattern:'미분류 질문은 동의어와 패턴을 점검하세요.',embed:'유사도가 높은 오답은 두 의도의 대표 문장을 구분해 보세요.',small:'혼동된 의도의 구분 기준을 짧게 추가해 재검증하세요.',big:'첫 호출과 이후 시간을 비교하고 오답은 질문 문맥을 점검하세요.',gpt:'혼동된 의도와 분류 지시를 검토하세요.'}
 const tips=r.rows.filter(x=>x.hits<r.questions.length).map(x=>'<li><b>'+intentNames[x.method]+'</b>　'+(x.errors?'오류 또는 미실행이 있습니다. 키·모델 상태와 문항별 오류를 확인하세요.':advice[x.method])+'</li>').join('')
 return `<section class="speech iReport"><div class="row"><h2>S06 · ${num(r.id)}　${stEscape(r.sector)} ${badge(r.result)}</h2><small>${dt(r)}</small></div>
 ${iSummary(r)}
 <h3>방식별 결과</h3><div class="wrapTable"><table><thead><tr><th>방식</th><th>정확도</th><th>평균</th><th>첫 질문</th><th>이후 평균</th><th>예상 API 비용</th><th>오류·미실행</th></tr></thead><tbody>${rows}</tbody></table></div>
 <p>전체 문항 대비 정답률입니다. 미분류는 오답이며 오류·미실행은 시간 평균에서 제외합니다. 모델을 처음 사용하는 문항에는 로딩 시간이 포함됩니다. 순차 실행하므로 뒤 방식은 앞에서 준비한 모델을 재사용할 수 있습니다. 전체 정답이면 통과, 오류가 있으면 보류합니다.</p>
 <h3>문항별 비교</h3><div class="wrapTable"><table><thead><tr><th>고객 질문</th>${names.map(n=>'<th>'+n+'</th>').join('')}</tr></thead><tbody>${questions}</tbody></table></div>
 <h3>원인 후보와 개선 방안</h3>${tips?'<ul>'+tips+'</ul>':'<p>모든 문항이 일치했습니다. 같은 의도를 다른 표현으로 다시 확인하세요.</p>'}
 <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}
function intentCompare(a,b){
 if(a.batch||b.batch)return a.batch&&b.batch?batchCompare(a,b):'전체 업종 탐색 두 건을 선택하세요.'
 if(a.sector!==b.sector||JSON.stringify(a.questions)!==JSON.stringify(b.questions))return '업종·질문·정답이 다릅니다. 동일한 조건으로 재실행하세요.'
 return a.rows.map(x=>{
  const y=b.rows.find(t=>t.method===x.method)
  return y?intentNames[x.method]+'　'+iRate(a,x)+' → '+iRate(b,y)+' / '+iTime(x.avg)+' → '+iTime(y.avg)+' / '+iCost(x)+' → '+iCost(y):''
 }).filter(Boolean).join('　·　')||'공통 비교 방식이 없습니다.'
}
function iCases(){
 iq('Cases').innerHTML=iConfig.cases[iq('Sector').value].map(([q,k],i)=>'<label><input type="checkbox" value="'+i+'" checked><span>'+stEscape(q)+'</span><small>'+stEscape(iConfig.labels[k])+'</small></label>').join('')
 iq('Text').value=''
 iq('Expected').value=''
 iq('Result').replaceChildren()
 iq('Status').textContent=''
 iUpdate()
}
function iUpdate(){
 if(!iConfig||window.intentBusy)return
 const count=iChecked('Cases').length,own=!!iq('Text').value.trim(),methods=iChecked('Methods')
 const gpt=methods.includes('gpt'),n=count+Number(own)
 iq('All').checked=count===iConfig.cases[iq('Sector').value].length
 iq('All').indeterminate=count>0&&!iq('All').checked
 iq('Count').textContent=n+'문항 × '+methods.length+'개 방식'+(gpt?' · GPT 최대 '+n+'회':' · 외부 전송 없음')
 iq('Terms').hidden=!gpt
 iq('Router').hidden=!methods.includes('hybrid')
 for(const name of ['Threshold','Margin','Unit'])iq(name).disabled=iq('Router').hidden
 iq('Expected').required=own
 iq('Start').disabled=!!window.batchRunning||!n||!methods.length||(gpt&&!iq('Consent').checked)
}
async function iInit(){
 try{
  iConfig=await api('/intents')
  choices('intentSector',Object.keys(iConfig.cases).map(s=>[s,s]))
  choices('intentExpected',[['','정답 선택'],...iConfig.labels.map((t,i)=>[i,t])])
  iq('Methods').innerHTML=Object.entries(iConfig.methods).map(([m,title])=>'<label><input type="checkbox" value="'+m+'" '+(!iConfig.available[m]?'disabled':m==='gpt'||m==='small'?'':'checked')+'>'+stEscape(title)+(iConfig.available[m]?'':' · 미연결')+'</label>').join('')
  iq('Key').innerHTML='8B의 첫 실행에는 준비 시간이 포함될 수 있습니다. 같은 설정으로 다시 실행하면 준비 후 속도를 비교할 수 있습니다. '+(iConfig.available.gpt?'OpenAI 키 등록됨.':'GPT는 <a href="#s05" id="intentRegister">S05에서 OpenAI 키 등록</a> 후 사용할 수 있습니다.')
  if(iq('Register'))iq('Register').onclick=()=>{el('voiceSettings').open=true}
  iq('Fields').disabled=false
  iCases()
 }catch{iq('Status').textContent='의도 테스트 환경을 불러오지 못했습니다. 새로고침하세요.'}
}
function intentRepeat(r){
 if(r.batch){location.hash='s06';requestAnimationFrame(()=>el('batchBox').scrollIntoView());return}
 location.hash='s06'
 if(!iConfig)return
 iq('Sector').value=r.sector
 iCases()
 iq('Threshold').value=r.routing?.threshold??0.45
 iq('Margin').value=r.routing?.margin??0.12
 iq('Unit').value=r.routing?.perThousand??''
 iq('Cases').querySelectorAll('input').forEach(x=>x.checked=r.ids.includes(+x.value))
 iq('Methods').querySelectorAll('input').forEach(x=>x.checked=!x.disabled&&r.rows.some(t=>t.method===x.value))
 if(r.custom)[iq('Text').value,iq('Expected').value]=r.questions.at(-1)
 iq('Consent').checked=false
 iUpdate()
 if(iChecked('Methods').length!==r.rows.length)iq('Status').textContent='연결되지 않은 방식은 제외되었습니다.'
}
iq('Sector').onchange=iCases
iq('All').onchange=()=>{iq('Cases').querySelectorAll('input').forEach(x=>x.checked=iq('All').checked);iUpdate()}
iq('Form').oninput=e=>{if(e.target!==iq('Consent'))iq('Consent').checked=false;if(e.target!==iq('All'))iUpdate()}
iq('Form').onchange=iUpdate
iq('Form').onsubmit=async e=>{
 e.preventDefault()
 if(window.intentBusy||iq('Start').disabled||window.batchRunning)return
 const body={sector:iq('Sector').value,methods:iChecked('Methods'),ids:iChecked('Cases').map(Number),consent:iq('Consent').checked}
 if(body.methods.includes('hybrid')){
  body.threshold=+iq('Threshold').value
  body.margin=+iq('Margin').value
  if(iq('Unit').value!=='')body.perThousand=+iq('Unit').value
 }
 if(iq('Text').value.trim()){body.custom=iq('Text').value.trim();body.expected=+iq('Expected').value}
 window.intentBusy=true
 el('batchStart').disabled=true
 iq('Fields').disabled=true
 iq('Result').replaceChildren()
 iq('Status').textContent='분류 시작 중…'
 const tick=setInterval(async()=>{
  try{
   const p=await api('/intents/status')
   if(window.intentBusy&&p.method)iq('Status').textContent=intentNames[p.method]+(p.stage==='big'?' → 8B':'')+' · '+p.index+' / '+(body.ids.length+Number(!!body.custom))+'문항 분류 중…'
  }catch{}
 },1000)
 try{
  const {id}=await api('/intents',body)
  await refreshHistory()
  iq('Result').innerHTML=intentDescribe(db.runs.find(r=>r.id===id))
  iq('Status').textContent=num(id)+' · '+qualityHostLabel+'에 자동 저장했습니다.'
  iq('Status').scrollIntoView({block:'center'})
 }catch(error){iq('Status').textContent=error.message}
 finally{clearInterval(tick);window.intentBusy=false;el('batchStart').disabled=!!window.batchRunning;iq('Consent').checked=false;iq('Fields').disabled=false;iUpdate()}
}
window.addEventListener('hashchange',async()=>{
 if(location.hash==='#s06'&&iConfig&&!window.intentBusy){
  const cfg=await api('/intents').catch(()=>null)
  if(cfg&&cfg.available.gpt!==iConfig.available.gpt)await iInit()
 }
})
window.addEventListener('DOMContentLoaded',iInit)
