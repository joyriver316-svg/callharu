function metric(v,key,delta=false){
 if(v==null)return '자료 부족'
 return (delta&&v>0?'+':'')+v.toLocaleString('ko-KR')+(key==='sales'?'원':delta?'%p':'%')
}
function estimates(p){
 return '매출 '+metric(p.sales,'sales',true)+' · 이탈률 '+metric(p.churn,'churn',true)
}
function scenario(select,j){
 const method=select.value,box=select.closest('details'),area=box.querySelector('.scenario')
 const pinned=j.plan?.method===method
 const values=pinned?j.plan.values:j.simulations[method]
 const finish=box.querySelector('[data-finish]')
 finish.hidden=!!j.plan&&!pinned
 area.innerHTML=values.length?`
 <b>${pinned?j.plan.day+' 예측 저장됨':'실행 전 예상 변화'}</b>
 ${values.map(p=>`<div class="scenarioLine"><span>${p.days?p.days+'일':'마감월'} · ${p.count}건</span>
 <strong>${estimates(p)}</strong></div>
 ${p.verified?`<small>평균 절대 오차 ${p.verified}건 · 기본값 → 저장한 예측<br>매출 ${metric(p.rawMae.sales,'sales')} → ${metric(p.mae.sales,'sales')} · 이탈률 ${p.rawMae.churn}%p → ${p.mae.churn}%p</small>`:''}`).join('')}
 <small>과거 변화 기준 추정치입니다. 음수는 감소를 뜻합니다.</small>
 ${pinned?'':'<button type="button" data-plan="'+j.id+'">'+(j.plan?'예측 다시 저장':'예측 저장')+'</button>'}`:
 '<small>이 방법은 비교 자료가 부족합니다. '+(finish.hidden?'방법을 바꾸면 기존 예측을 제외하고 실적만 추적합니다.':'실행 후 실적은 계속 추적합니다.')+'</small>'+(finish.hidden?'<button type="button" data-plan="'+j.id+'">예측 없이 방법 변경</button>':'')
}
function checkpoint(c){
 const expected=c.prediction?'<small>예상 · '+estimates(c.prediction)+'</small>':''
 const label=c.days?c.days+'일':'마감월'
 const r=c.result
 if(!r)return `<div class="jobCheck"><b>${label}</b><span>${c.due} · ${c.missed?'관측 누락':'비교 예정'}${expected}</span></div>`
 return `<div class="jobCheck"><b>${label}</b><div>${expected}${r.before.month?r.before.month+' → '+r.after.month:c.due}
  ${['sales','churn'].map(k=>{
   const good=k==='sales'?r[k]>0:r[k]<0
   return `<div>${k==='sales'?'등록 매출':'이탈률'} · ${metric(r.before[k],k)} → ${metric(r.after[k],k)}
   <strong class="${good?'better':r[k]?'worse':''}">${r[k]==null?'비교 대기':metric(r[k],k,true)}</strong>${c.errors?.[k]!=null?'<small>절대 오차 '+metric(c.errors[k],k,true).replace('+','')+'</small>':''}</div>`
  }).join('')}</div></div>`
}
function renderJobs(host,jobs,picks){
 const cards=Object.entries(picks).map(([key,p])=>`<div class="learnPick">
 <b>${key==='sales'?'매출 회복':'이탈 방지'} 우선 추천</b> ${esc(p.method)}<small>${esc(p.note)}</small></div>`).join('')
 const selected=new Map(Array.from(host.querySelectorAll('select'),s=>[s.dataset.method,s.value]))
 const pending=jobs.filter(j=>!j.done).length
 const rows=jobs.map(j=>`<details data-job="${j.id}">
  <summary>${j.done?'실행 '+j.done:'할 일 · '+j.month} · ${esc(j.title)}${j.done?' · '+j.checks.filter(c=>c.result).length+'/4회 측정':''}</summary>
  <div>${esc(j.reason)}</div>${j.done?'<strong>'+esc(j.action)+'</strong>':'<label class="learnMethod">실행 방법<select data-method="'+j.id+'">'+j.methods.map(m=>'<option value="'+esc(m)+'">'+esc(m)+'</option>').join('')+'</select></label>'}
  ${j.done?'<div>실행자 '+esc(j.actor)+'</div>'+j.checks.map(checkpoint).join(''):
  '<div class="scenario" aria-live="polite"></div><button type="button" data-finish="'+j.id+'">실행 완료</button>'}</details>`).join('')
 const open=new Set(Array.from(host.querySelectorAll('details[open]'),d=>d.dataset.job))
 host.innerHTML=`<summary>개선 업무 · 할 일 ${pending}건 · 실행 ${jobs.length-pending}건</summary>
 ${cards||'<small>비교할 실행 기록이 쌓이면 매출 회복과 이탈 방지 방법을 추천합니다.</small>'}
 <details><summary>추천 및 측정 기준</summary>
 <small>같은 유형·방법·기간의 실행일이 2개 이상이고 전후 고객이 각각 10곳 이상인 기록을 사용합니다. 실행일마다 30일, 마감월, 14일, 7일 순으로 한 번만 반영합니다. 다른 지표가 나빠지지 않고 주 지표가 개선된 경우가 과반이면 두 지표의 동반 개선과 표본 수를 고려해 추천합니다. 첫 번째 선택지가 추천 또는 기본 방법입니다.<br>실행일 전후 같은 기간의 등록 매출 증감과 기간 시작 유료 고객의 이탈률을 비교합니다. 마감월은 실행 전월과 다음 달을 비교합니다. 기간별 예상치는 같은 방법의 과거 변화 중앙값입니다. 예측과 실적을 2회 이상 비교하면 오차를 일부 보정합니다. 저장한 예측은 실행 후 고정됩니다. 추정 매출은 제외하며 다른 요인도 영향을 줍니다.</small></details>
 ${rows||'<div>경보가 발생하면 이곳에 업무가 생성됩니다.</div>'}`
 host.querySelectorAll('select').forEach(s=>{
  const job=jobs.find(j=>j.id===s.dataset.method)
  const v=selected.get(s.dataset.method)||job.plan?.method
  if(v&&Array.from(s.options).some(o=>o.value===v))s.value=v
  s.onchange=()=>scenario(s,job)
  scenario(s,job)
 })
 host.querySelectorAll('details').forEach(d=>d.open=open.has(d.dataset.job))
}

export function watchPanel(panel,voice,onReport){
 const box=document.createElement('div')
 box.className='riskBox'
 box.innerHTML=`<div class="riskHead"><strong>경영 이상 감지</strong><small role="status"></small>
 <button type="button" aria-pressed="false">음성 보고 켜기</button><button type="button">지금 점검</button></div>
 <div class="riskList"></div><details class="riskJobs"></details>
 <details><summary>감지 기준 및 데이터</summary>
 <div></div>15분마다 점검합니다. 음성 보고를 켜면 이 화면에서 대화가 비었을 때 월별 항목과 심각도별로 한 번 읽습니다.
 <br>매출은 전날의 월 누계 또는 직전 두 마감월 대비 20% 이상 감소, 이탈률은 두 비교군 각 10곳 이상에서 이탈 2곳 이상이고 3%p 이상 상승할 때 알립니다.
 <br>광고는 월 7일부터 또는 지난달 집행액이 목표 획득 단가의 3배 이상이며 신규 유료 전환이 없거나 한 곳당 비용이 목표보다 30% 이상 높을 때 알립니다. 자연 유입도 포함하므로 채널별 검토가 필요합니다.</details>`
 const [toggle,refresh]=box.querySelectorAll('button')
 const list=box.querySelector('.riskList'),status=box.querySelector('small')
 let enabled=false,reading=false,items=[],request=0
 const attempted=new Set()
 const jobsBox=box.querySelector('.riskJobs')
 let lastJobs='',currentJobs=[]
 jobsBox.onclick=e=>{
  const save=e.target.dataset.plan
  const id=save||e.target.dataset.finish
  if(!id)return
  const method=e.target.closest('details').querySelector('select').value
  const job=currentJobs.find(j=>j.id===id)
  const preview=!save&&job.plan?job.plan.values:job.simulations[method]
  if(save&&!job.plan||confirm(method+'\n'+(save?(preview.length?'기존 예측을 바꿀까요?':'기존 예측을 제외하고 실행 방법을 변경할까요?'):'이 방법으로 실행을 완료하셨나요?'))){
   e.target.disabled=true
   update({action:save?'plan':'done',id,method,preview})
  }
 }
 async function update(body){
  const seq=++request
  try{
   const data=await api('management-watch',body)
   if(seq!==request)return
   items=data.items
   currentJobs=data.jobs
   const snapshot=JSON.stringify([data.jobs,data.recommendations])
   if(snapshot!==lastJobs){
    renderJobs(jobsBox,data.jobs,data.recommendations)
    lastJobs=snapshot
   }
   const n=items.filter(i=>!i.ack).length
   status.textContent=(n?'확인 필요 '+n+'건':items.length?'확인 완료':data.gaps.length?'자료 부족':'특이 사항 없음')+' · '+data.checked
   box.querySelector(':scope > details:last-child div').textContent=data.gaps.length?'부족한 자료 · '+data.gaps.join(', '):''
   const html=items.map(i=>`<div class="riskRow" data-level="${i.ack?0:i.level}">
    <b>${i.ack?'확인됨':i.level===2?'긴급':'주의'} · ${esc(i.title)}</b>
    <div>${esc(i.reason)}<span>${esc(i.action)}</span></div>
    <div><button type="button" data-id="${i.id}" data-op="read">듣기</button>
    ${i.ack?'':'<button type="button" data-id="'+i.id+'" data-op="ack">확인</button>'}</div></div>`).join('')
   if(list.innerHTML!==html)list.innerHTML=html
   auto()
  }catch(e){
   if(seq===request){items=[];lastJobs='';jobsBox.replaceChildren();list.replaceChildren();status.textContent=e.message||'점검 실패 · 다시 시도하세요'}
  }
 }
 async function read(item){
  if(reading||!voice.idle())return
  onReport(item)
  attempted.add(item.id)
  reading=true
  try{
   const done=await voice.speak(item.title+'입니다. '+item.reason+' '+(item.evidence?'실행 결과를 반영한 추천입니다. ':'')+item.action)
   if(!done&&enabled){enabled=false;toggle.setAttribute('aria-pressed','false');toggle.textContent='음성 보고 켜기'}
   if(done)await update({action:'heard',id:item.id})
  }finally{reading=false}
 }
 function auto(){
  if(!enabled||reading||!document.hasFocus()||!box.getClientRects().length)return
  const next=items.find(i=>!i.ack&&!i.heard&&!attempted.has(i.id))
  if(next)read(next)
 }
 toggle.onclick=async()=>{
  if(!enabled){
   try{await voice.ready()}catch{status.textContent='브라우저 음성 권한을 확인하세요';return}
  }else if(reading)voice.cut()
  enabled=!enabled
  toggle.setAttribute('aria-pressed',String(enabled))
  toggle.textContent=enabled?'음성 보고 끄기':'음성 보고 켜기'
  if(enabled)update()
 }
 refresh.onclick=()=>update({action:'refresh'})
 list.onclick=e=>{
  const {id,op}=e.target.dataset
  const item=items.find(i=>i.id===id)
  if(!item)return
  if(op==='ack')update({action:'ack',id})
  else read(item)
 }
 let ticks=0
 const timer=setInterval(()=>{
  if(!panel.isConnected){clearInterval(timer);return}
  if(++ticks%30===0)update()
  else auto()
 },2000)
 update()
 return box
}
