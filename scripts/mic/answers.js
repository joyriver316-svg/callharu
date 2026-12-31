let qaCases=[],qaBusy=false
const qaNames={qwen:'sLLM · Qwen3-8B',gpt:'LLM · GPT-4o mini',semantic:'의미 검색',keyword:'키워드 검색',sllm:'sLLM 입력',llm:'LLM 입력',other:'기타 입력'}
const qaLabel=r=>r.topic+' · '+r.rows.map(x=>qaNames[x.engine]).join(' / ')
const qaScore=r=>r.rows.filter(x=>x.state==='통과').length+' / '+r.rows.length+' 답변 통과'
const qaSelected=()=>qaCases[el('qaCase').value]
const qaBoxes=()=>Array.from(document.querySelectorAll(qaSelected()?.live?'#qaAuto input':'#qaModels input'))
function qaUpdate(){
 const c=qaSelected()
 if(!c)return
 el('qaLive').hidden=!c.live
 const qaOnline=centerAuth.engines
 el('qaConnection').textContent=centerAuth.state==='signedIn'?
  (qaOnline.length?qaOnline.map(k=>qaNames[k]).join(' / ')+' 사용 가능':'사용 가능한 모델이 없습니다.'):
  centerAuth.state==='checking'?'계정 확인 중…':'상단에서 테스트 계정 상태를 확인하세요.'
 el('qaOffline').hidden=c.live
 el('qaRun').textContent=c.live?'실제 모델 호출 및 비교':'테스트 시작'
 el('qaQuestion').textContent=c[el('qaVariant').value]
 el('qaRef').textContent=c.reference
 for(const box of qaBoxes()){
  const field=el('qa-'+box.value)
  if(field)field.parentElement.hidden=!box.checked
 }
 el('qaRun').disabled=qaBusy||!qaBoxes().some(b=>b.checked)||qaBoxes().some(b=>b.checked&&(c.live?!qaOnline.includes(b.value):el('qa-'+b.value)&&!el('qa-'+b.value).value.trim()))
}
function qaChoose(){
 choices('qaCase',qaCases.map((c,i)=>[i,(c.live?'실제 상담 · ':'로컬 예시 · ')+c.topic]).filter(([i])=>qaCases[i].sector===el('qaSector').value))
 qaUpdate()
}
window.addEventListener('center-auth',qaUpdate)
el('qaSector').oninput=qaChoose
async function qaInit(){
 try{
  qaCases=await api('/cases')
  speedInit(qaCases)
  choices('qaSector',[...new Set(qaCases.map(c=>c.sector))].map(s=>[s,s]))
  qaChoose()

 }catch{el('qaStatus').textContent='사례 목록을 불러오지 못했습니다.'}
}

function qaRepeat(r){
 location.hash='s03'
 el('qaSector').value=r.sector||'미용실'
 qaChoose()
 el('qaCase').value=qaCases.findIndex(c=>c.live===!!r.live&&c.topic===r.topic&&c.sector===el('qaSector').value)
 el('qaRetry').checked=!!r.retry
 el('qaVariant').value=r.variant
 for(const box of qaBoxes()){
  const row=r.rows.find(t=>t.engine===box.value)
  box.checked=!!row
  if(el('qa-'+box.value))el('qa-'+box.value).value=row?.answer||''
 }
 el('qaResult').replaceChildren()
 el('qaStatus').textContent=r.live?'이전 업종과 질문, 모델을 불러왔습니다. 다시 실행하면 API가 호출됩니다.':'이전 조건을 불러왔습니다. 직접 입력한 답변은 수정 후 실행하세요.'
 qaUpdate()
}
function qaDescribe(r){
 const included=r.rows.filter(t=>t.answer)
 const pass=r.rows.filter(t=>t.state==='통과').length
 const steps=[['질문 선택','통과',r.topic],['답변 수집',included.length===r.rows.length?'통과':'보류',included.length+'개 답변'],
 ['필수 정보 대조',included.length?included.some(t=>t.missing.length)?'실패':'통과':'차단',r.criteria.length+'개 항목'],['정책 충돌 검토',r.result,qaScore(r)]]
 const cards=r.rows.map(t=>{
  const header='<div class="row"><b>'+qaNames[t.engine]+'</b>'+badge(t.state)+'</div>'
  const report=r.live?apiReport(t.engine,t.attempts||(!t.answer?[{ok:false,status:t.error,legacy:true}]:[]),r.retry):''
  if(!t.answer&&r.live)return '<article>'+header+report+'<p>답변을 받지 못해 정확도 채점을 보류했습니다.</p></article>'
  if(!t.answer)return '<article>'+header+'<p>모델을 실행할 수 없습니다. 로컬 모델 파일과 실행 환경을 확인하세요.</p></article>'
  const advice=t.evidence==='근거 부족'?'일치하는 FAQ를 찾지 못했습니다. 질문의 동의어를 추가하고 원문과 바꿔 묻기를 비교하세요.':
   t.missing.length?'필수 정보가 빠졌거나 표현이 다릅니다. 검색한 질문과 기준을 대조하고 누락된 조건을 답변에 명시하세요.':
   t.alerts.length?'조건이 뒤바뀌거나 근거 없는 내용이 추가됐을 수 있습니다. 원문과 대조하고 확정 안내를 보류하세요.':
   '필수 표현을 모두 확인했습니다. 다른 질문 표현으로도 검증하세요.'
  return `<article>${header}${report}<p class="stText">${stEscape(t.answer)}</p>
  <small>${r.live?'상담 API · '+t.seconds+'초':t.score==null?'직접 입력 · 모델 호출 없음':'검색 근거 · '+stEscape(t.evidence)+' ('+t.score+')'}</small>
  ${r.criteria.map(k=>'<p>'+badge(t.missing.includes(k)?'실패':'통과')+' '+stEscape(k)+'</p>').join('')}
  <b>원인 후보와 개선 방안</b><p>${t.alerts.map(stEscape).join(' · ')} ${advice}</p></article>`
 }).join('')
 return `<section><div class="row"><h2>${num(r.id)}　S03 · ${r.sector||'미용실'} · ${r.topic}　${badge(r.result)}</h2><small>${dt(r)}</small></div>
 <div class="steps">${steps.map(([title,status,n],i)=>'<div>0'+(i+1)+'　'+badge(status)+'<b>'+title+'</b>'+n+'</div>').join('')}</div>
 <b>고객 질문</b><p>${stEscape(r.question)}</p><b>기준 답변</b><p>${stEscape(r.reference)}</p>
 <div class="stPairs">${cards}</div>
 <p class="tip">두 필수 표현을 모두 찾고 충돌 경고가 없으면 통과합니다. 표현이 다른 정답이나 복잡한 부정문은 직접 검토하세요. 검색 점수는 정확도 비율이 아니며 방식 간 수치를 비교할 수 없습니다.</p>
 <p>관련 조치 · ${db.events.filter(e=>e.run_id===r.id).map(e=>e.change+' ('+e.stage+')').join(' → ')||'미기록'}</p>
 <div class="row"><button data-fix="${r.id}">개선 이력 기록</button><button data-json="${r.id}">JSON 보기</button><button data-repeat="${r.id}">다시 테스트</button></div></section>`
}
function qaCompare(a,b){
 if(a.question!==b.question||a.rule!==b.rule||a.reference!==b.reference)return '질문이나 기준이 달라 직접 비교할 수 없습니다.'
 return a.rows.flatMap(x=>{
  const y=b.rows.find(t=>t.engine===x.engine)
  return y?[qaNames[x.engine]+' '+x.state+' → '+y.state]:[]
 }).join(' / ')||'같은 질문 · 공통으로 선택한 모델 없음'
}
el('qaForm').oninput=()=>{el('qaResult').replaceChildren();el('qaStatus').textContent='';qaUpdate()}
el('qaForm').onsubmit=async e=>{
 e.preventDefault()
 if(qaBusy||el('qaRun').disabled)return
 const engines=qaBoxes().filter(b=>b.checked).map(b=>b.value)
 const answers={}
 for(const k of engines)if(el('qa-'+k))answers[k]=el('qa-'+k).value
 qaBusy=el('qaFields').disabled=true
 el('qaStatus').textContent='로컬에서 답변을 비교하고 있습니다.'
 el('qaResult').replaceChildren()
 try{
  const c=qaSelected()
  const body={ref:crypto.randomUUID(),case:qaCases.filter(x=>x.live===c.live).indexOf(c),variant:el('qaVariant').value,engines}
  if(!c.live)body.answers=answers
  else{body.retry=el('qaRetry').checked;el('qaStatus').textContent='상담 API로 답변을 받는 중입니다…'}
  const {id}=await api(c.live?'/generate':'/answers',body)
  await refreshHistory()
  el('qaResult').innerHTML=qaDescribe(db.runs.find(r=>r.id===id))
  el('qaStatus').textContent=num(id)+' · 자동 저장 완료'
  el('qaResult').scrollIntoView()
 }catch(err){el('qaStatus').textContent=err.message;if(qaSelected()?.live)checkCenterAuth()}
 finally{qaBusy=el('qaFields').disabled=false;qaUpdate()}
}
qaInit()
