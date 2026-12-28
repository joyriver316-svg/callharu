const fmt=n=>n.toLocaleString('ko-KR')
const won=n=>fmt(n)+'원'
const card=(name,value,note)=>`<div><small>${name}</small><strong>${value}</strong><small>${note}</small></div>`

const strategies={ads:'광고비 증액',convert:'전환율 개선',retain:'이탈 방지'}
const rateText=n=>n==null?'—':fmt(n)+'%'
function goalImpact(c,r){
 const {entries,weights,samples}=c.impact
 const delta=(v,s)=>v==null?'—':(v>0?'+':'')+fmt(Math.round(v*100)/100)+s
 const metric=(m,k)=>rateText(m.after[k])+(m.before?.[k]!=null&&m.after[k]!=null?' <small>'+delta(m.after[k]-m.before[k],'%p')+'</small>':'')
 const list=entries.map((item,i)=>{
  const todo=item.checks.find(x=>!x.metrics&&!x.missed)
  const vote=item.vote
  const status=vote?vote[0]+'일 · '+(vote[1]>0?'우선순위 상향':vote[1]<0?'우선순위 하향':'유지'):todo?'다음 '+todo.due:'학습 보류'
  return `<details class="giEntry" ${i===0?'open':''}>
  <summary>${item.day} · ${strategies[item.key]} <small>목표 #${item.goal} · ${status}</small></summary>
  <small>실행 당시 월 전환율 ${rateText(item.monthly.conversion)} · 이탈률 ${rateText(item.monthly.churn)} · 영업이익 ${won(item.profit)}</small>
  <div class="giRow"><span>점검일</span><span>전환율</span><span>이탈률</span><span>월 영업이익</span></div>
  ${item.checks.map(({days,due,metrics:m,missed})=>`<div class="giRow">
  <b>${days}일 <small>${due.slice(5)}</small></b>
  ${m?`<span>${metric(m,'conversion')}</span><span>${metric(m,'churn')}</span><span>${won(m.profit)} <small>${delta(m.delta,'원')}${m.estimated?' · 추정':''}</small></span>`:`<small class="giPending">${missed?'기록 없음':'점검 예정'}</small>`}</div>`).join('')}
  </details>`
 }).join('')
 return `<section class="card" id="goalImpact">
 <div class="between"><h3>추천 실행 성과</h3><small>최근 120일 · ${entries.length}건 · 7 / 14 / 30일 자동 점검</small></div>
 <div class="giFactors">${Object.keys(strategies).map(k=>`<span>${strategies[k]} <b>${samples[k]?delta((weights[k]-1)*100,'%'):'기본'}</b> <small>${samples[k]}건</small></span>`).join('')}</div>
 ${list?'<div class="giList">'+list+'</div>':'<p>오늘 할 일에서 추천 전략을 실행한 뒤 체크하세요. 실행일의 실적을 기준으로 추적을 시작합니다.</p>'}
 <details><summary>성과 비교와 추천 반영 기준</summary>
 <p>광고 전략은 기간 중 신규 가입자, 나머지 전략은 시작 당시 무료 체험 고객 중 점검일에 유료인 비율을 전환율로 봅니다. 이탈률은 당시 유료 고객 중 점검일에 유료가 아닌 비율입니다. 증감은 실행 직전 같은 길이의 기간과 비교합니다. 과거 기록이나 대상이 없으면 증감을 생략합니다.</p>
 <p>영업이익은 실행일과 점검일의 월 실적 차이입니다. 실행 시 고정비를 유지하고 미입력 광고비에는 계획액을 씁니다. 월중 수치는 잠정치이며 전략만의 효과로 단정할 수 없습니다.</p>
 <p>한국 시간으로 점검일이 지난 후, 전후 각 고객군이 5곳 이상이고 추정 비용·매출이 없을 때 학습합니다. 다른 전략이 겹친 기간은 제외하고 같은 전략은 중복되지 않는 기간만 사용합니다.</p>
 <p>광고·전환 전략은 전환율 상승, 이탈 방지는 이탈률 하락과 함께 이익이 늘고 다른 지표가 악화되지 않으면 우대합니다. 주 지표와 이익이 모두 악화되면 낮춥니다. 보정 폭은 ±15% 이내이며 실제 단가 표시는 바뀌지 않습니다.</p>
 </details></section>`
}

function coachPanel(c,g,r){
 const jobs=[...new Set([...c.tasks,...c.done.filter(k=>strategies[k])])]
 const pick=c.options.find(o=>o.key===c.best)
 const best=pick?strategies[c.best]:c.late?'새 목표 설정':!c.needed?'현재 흐름 유지':!c.need?'기존 예산 우선':'추가 지출 보류'
 const reason=pick?'유료 1곳당 '+won(pick.unit)+' · '+(Object.values(c.impact.samples).some(Boolean)?'실행 성과 반영':'비용 우선')+'. '+(pick.gain<c.need?'이 전략만으로는 약 '+fmt(c.need-pick.gain)+'곳이 더 필요합니다.':'예상 부족분을 채울 수 있습니다.'):
  c.late?'목표일이 지났습니다. 기간과 비용을 다시 계산하세요.':!c.needed?'현재 추세에서 추가 조치가 필요하지 않습니다.':!c.need?'기존 광고 예산으로 부족분을 충당할 수 있습니다.':'대상이 없거나 단가가 미입력됐거나 3개월 순효과가 양수인 전략이 없습니다.'
 const daily=fmt(pick?.daily||0)
 const job={
  reset:'최근 실적으로 목표 기간과 월 이익을 다시 설정하세요.',
  spend:'아래 광고비에 이번 달 실제 집행액을 입력하세요. 집행 전이면 0원을 입력하세요.',
  budget:'남은 광고 예산으로 유료 '+fmt(c.funded)+'곳을 확보할 수 있는지 채널별 단가를 확인하세요.',
  ads:'유료 '+daily+'곳 확보 기준으로 오늘 추가 광고비 '+won((pick?.daily||0)*g.cpa)+' 집행 후 체크하세요.',
  convert:'체험 고객 '+daily+'곳의 이탈 단계를 확인하고 첫 상담 테스트를 안내하세요.',
  retain:'사용량이 감소한 유료 고객부터 '+daily+'곳의 상담 오류와 불편 사항을 점검하세요.',
  review:'광고 획득 단가와 고객 관리 비용을 확인하고 비교 조건을 조정하세요.',
  check:'마감 전에 오늘 가입 수와 신규 유료 전환 수를 확인하세요.',
  funnel:'가장 많이 이탈한 가입 단계를 찾아 안내 문구 한 가지를 개선하세요.',
  watch:'전환율과 이탈률이 목표 범위에 있는지 확인하세요.'
 }
 const links={reset:'goals',convert:'conversion',retain:'retention',funnel:'conversion',check:'executive',watch:'executive'}
 const field=(key,name,cost=false)=>`<label>${name}<input type="number" required name="${key}" min="0" max="${cost?999999999:100}" step="${cost?1:.01}" value="${c.settings[key]}"></label>`
 return `<section id="goalCoach" class="card">
 <div class="between"><h3>AI 사업 목표 달성 코치</h3><small>추가 확보·유지 목표 ${fmt(c.need)}곳 · ${c.custom?'저장한 조건':'예시 조건'} 기준</small></div>
 <div class="gcAdvice"><b>${best}</b> ${reason}</div>
 <div class="gcLayout"><div class="gcCompare">
 <div class="gcLine"><small>전략</small><small>유료 순증</small><small>1곳당 비용</small><small>3개월 순효과</small></div>
 ${c.options.map(o=>`<div class="gcLine ${o.key===c.best?'gcBest':''}"><b>${strategies[o.key]}</b>${o.contacts?`<span>${o.gain<0.01?"0.01 미만":fmt(o.gain)+"곳"}</span><span>${won(o.unit)}</span><span>${won(o.net)}</span>`:`<small class="gcNone">${!c.need?'추가 목표 없음':o.key==='ads'?'광고 단가 미입력':!o.pool?'대상 없음':'개선 여지 없음'}</small>`}</div>`).join('')}
 <small>월 전환 부족 ${fmt(r.short)}곳 · 이익 목표 기준 부족 ${fmt(c.pace)}곳 · 기존 광고비로 ${fmt(c.funded)}곳 충당 예상</small>
 </div><div class="gcToday"><div class="between"><b>오늘 할 일</b><small>${jobs.filter(k=>c.done.includes(k)).length} / ${jobs.length} 완료</small></div>
 ${jobs.map(k=>`<div><label><input type="checkbox" data-job="${k}" ${c.done.includes(k)?'checked':''}><span>${strategies[k]?strategies[k]+(k===c.best?" · "+job[k]:" 실행 완료"):job[k]}</span></label>${links[k]?`<a href="/leads#${links[k]}" aria-label="${job[k]} 화면 열기">열기 ↗</a>`:''}</div>`).join('')}
 </div></div>
 <details><summary>비교 조건과 계산 근거</summary>
 <form id="gcSettings">${field('lift','전환율 개선 (%p)')}${field('trialCost','체험 1곳 관리비 (원)',true)}${field('prevention','이탈률 감소 (%p)')}${field('paidCost','유료 1곳 관리비 (원)',true)}<button>저장 후 비교</button></form>
 <p>전환 부족과 이익 목표 부족 중 큰 값에서 미집행 광고비로 확보 가능한 수를 뺍니다. 달성이 늦어지거나 추세가 부족하면 이익 차이를 고객당 월 이익과 남은 개월 수로 나눈 뒤 월평균 유료 순증을 뺍니다. 추세가 없으면 순증은 0입니다.</p>
 <p>광고는 유료 1곳당 ${won(g.cpa)}, 전환은 체험 ${fmt(c.options[1].pool)}곳에 최대 +${c.options[1].points}%p, 유지는 유료 ${fmt(r.paid)}곳에 최대 −${c.options[2].points}%p로 가정합니다. 개선 폭은 목표 전환율의 남은 여지와 월 이탈률로 제한합니다.</p>
 <p>${c.options.map(o=>strategies[o.key]+' '+won(o.cost)).join(' · ')}의 추가 비용을 각각 가정합니다. 이탈을 반영한 유료 1곳의 3개월 이익 ${won(c.value)}에 예상 효과를 곱하고 추가 비용을 뺍니다. 순효과가 양수인 전략의 1곳당 비용을 성과 가중치로 나눠 낮은 순으로 추천합니다. 소수는 기대값이며 각 전략은 독립적인 가정입니다.</p>
 <small>체크 내역은 관리자 간 공유되며 매일 한국 시간 기준으로 구분합니다. 광고 집행이나 고객 발송은 하지 않습니다.</small>
 </details></section>`
}

export async function mount(root){
 const page=document.createElement('div')
 page.id='progress'
 page.textContent='일별 실적 확인 중…'
 root.replaceChildren(page)
 let busy=false
 async function load(body){
  if(busy)return
  busy=true
  try{
   const data=await api('goals',body)
   if(!page.isConnected)return
   if(body?.action==='task'){
    const today=page.querySelector('.gcToday')
    const temp=document.createElement('div')
    temp.innerHTML=coachPanel(data.coach,data.goals[0],data.history[0])
    today.replaceWith(temp.querySelector('.gcToday'))
    $('goalImpact').outerHTML=goalImpact(data.coach,data.history[0])
   }else draw(data)
  }catch(e){
   if(!page.querySelector('h1'))page.textContent=e.message
   else page.querySelector('[role=status]').textContent=e.message
  }finally{busy=false}
 }
 function draw({goals,history,coach}){
  const g=goals[0],r=history[0]
  page.innerHTML=`<div class="between"><h1>사업 목표 달성 현황</h1><div class="hqTools"><a class="goalLink" href="/leads#briefing">대표이사 브리핑</a><button id="pgRefresh">새로고침</button><a class="goalLink" href="/leads#goals">목표 역산 ↗</a></div></div><div role="status"></div>`
  $('pgRefresh').onclick=()=>load()
  if(!g){
   page.insertAdjacentHTML('beforeend','<section class="card"><h3>첫 목표를 설정해 주세요.</h3>월 영업이익을 역산한 뒤 목표 저장을 누르면 매일 실적을 비교합니다.</section>')
   return
  }
  const month=r.day.slice(0,7)
  const phase=month===g.month?'준비 기간':r.day>g.deadline?'목표일 경과':'진행 중'
  const tip=r.behind?'오늘까지 '+fmt(r.behind)+'곳 부족합니다. ':r.remaining?'가입 속도가 계획에 맞습니다. ':'월 가입 목표를 채웠습니다. '
  const next=r.short?'유료 전환이 '+fmt(r.short)+'곳 부족할 전망입니다. '+(r.extra?'아래에서 전략별 비용을 비교하세요.':'기존 예산과 전환 경로를 확인하세요.'):'현재 추세라면 월 신규 유료 목표에 도달합니다.'
  page.insertAdjacentHTML('beforeend',`
  <section class="card pgTop">
   <div class="between"><b>${phase} · ${g.deadline}까지 월 영업이익 ${won(g.target)}</b><small>${r.day} 기준 · 한국 시간</small></div>
   <div class="pgCards">
    ${card('영업이익 달성률',fmt(r.percent)+'%',won(r.profit)+' 추정')}
    ${card('예상 달성일',r.eta,'월평균 유료 순증 '+fmt(r.growth)+'곳')}
    ${card('이번 달 남은 가입',fmt(r.remaining)+'곳',fmt(r.joined)+' / '+fmt(g.trials)+'곳 가입')}
    ${card('추가 광고비 추정',won(r.extra),'월 계획 '+won(g.budget))}
   </div>
   <progress max="100" value="${Math.max(0,Math.min(100,r.percent))}" aria-label="영업이익 달성률"></progress>
   <div class="pgTip"><b>${r.daily?'오늘부터 하루 '+fmt(r.daily)+'곳 모집':'가입 목표 달성'}</b> ${tip}${next}</div>
   <small>${phase==='준비 기간'?'다음 달부터 목표 기간이 시작됩니다. 이번 달은 같은 월 목표로 미리 비교합니다. ':''}신규 유료 ${fmt(r.converted)} / ${fmt(g.added)}곳 · 전체 유료 ${fmt(r.paid)}곳</small>
  </section>
  ${coachPanel(coach,g,r)}
  ${goalImpact(coach,r)}
  <section class="card">
   <div class="between"><div><h3>이번 달 광고비</h3><small>${r.spent===null?'집행액 미입력 · 월 계획 전액 사용 가정':'누적 집행액 '+won(r.spent)+' 반영'} · 자동 집행 없음</small></div>
    <form id="pgSpend"><input aria-label="누적 광고비 원" type="number" placeholder="누적 집행액 (원)" min="0" max="999999999999" value="${r.spent??''}"><button>반영</button></form>
   </div>
   <details><summary>추정 근거와 계산 조건</summary>
    <p>이번 달 매출 ${won(r.sales)} − 서비스 원가 ${won(r.cost)} − 고정비 ${won(g.fixed)} − 광고비 ${won(r.spent??g.budget)}. 매출·원가 추정 포함 고객 ${fmt(r.estimates)}곳. 집행액을 비우고 반영하면 계획액을 사용합니다.</p>
    <p>최근 3개 완료 월 중 기록이 있는 달의 유료 순증과 고객당 월 이익 ${won(g.price-g.cost)}을 적용한 월말 추정입니다. 순증이 없으면 날짜를 예측하지 않습니다. 월중 달성은 잠정치입니다.</p>
    <p>가입 진도는 달력 일수로 균등 배분합니다. 현재 신규 유료 수에 남은 날의 예상 가입 수 × 전환율 ${g.conversion}%를 더해 월말 실적을 추정합니다. 부족한 유료 고객 수 × 광고 단가 ${won(g.cpa)}에서 미집행 예산을 뺍니다. 기존 가입자의 추가 전환은 제외합니다.</p>
   </details>
  </section>
  <section class="card"><div class="between"><h3>일별 실적</h3><small>월 누계 · 최근 31일 기록</small></div>
   <div class="hqScroll"><table><thead><tr><th>기준일</th><th>달성률</th><th>영업이익</th><th>가입</th><th>신규 유료</th><th>부족 가입</th><th>추가 광고비</th><th>예상 달성일</th><th>추천 전략</th></tr></thead>
   <tbody>${history.map(d=>`<tr><td>${d.day}</td><td>${fmt(d.percent)}%</td><td>${won(d.profit)}</td><td>${fmt(d.joined)}</td><td>${fmt(d.converted)}</td><td>${fmt(d.remaining)}</td><td>${won(d.extra)}</td><td>${d.eta}</td><td>${strategies[d.strategy]||"—"}</td></tr>`).join('')}</tbody></table></div>
   <small>서버 가동 중 15분마다 갱신하며 같은 날의 마지막 값을 보관합니다.</small>
  </section>
  <details class="card"><summary>저장한 목표 · 최근 ${goals.length}건</summary>
   ${goals.map((v,i)=>`<p>${i?'이전':'현재'} #${v.id} · ${v.deadline}까지 월 ${won(v.target)} · 가입 ${fmt(v.trials)}곳 · 신규 유료 ${fmt(v.added)}곳 · 월 광고비 ${won(v.budget)}</p>`).join('')}
  </details>`)
  const context={month,id:g.id,day:r.day}
  $('goalCoach').onchange=async e=>{
   const box=e.target
   if(!box.dataset.job)return
   const desired=box.checked
   box.checked=!desired
   if(!busy)await load({...context,action:'task',task:box.dataset.job,done:desired})
  }
  $('gcSettings').onsubmit=e=>{
   e.preventDefault()
   const settings=Object.fromEntries([...new FormData(e.currentTarget)].map(([k,n])=>[k,Number(n)]))
   load({...context,action:'assumptions',settings})
  }
  $('pgSpend').onsubmit=e=>{
   e.preventDefault()
   const input=e.currentTarget.querySelector('input')
   load({action:'spend',id:g.id,month,amount:input.value===''?null:input.valueAsNumber})
  }
 }
 await load()
 const refresh=setInterval(()=>{
  if(!page.isConnected){clearInterval(refresh);return}
  const input=page.querySelector('#pgSpend input')
  if(!document.hidden&&!page.querySelector("details[open]")&&(!input||input.value===input.defaultValue&&input!==document.activeElement))load()
 },900000)
}
