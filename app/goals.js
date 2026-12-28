import {reverseGoal} from './forecast.js'

const fmt=n=>n.toLocaleString('ko-KR',{maximumFractionDigits:1})
const won=n=>fmt(Math.round(n))+'원'
const count=n=>fmt(n)+'곳'
const month=(s,i)=>{
 const [year,m]=s.split('-').map(Number)
 return (year+Math.floor((m+i-1)/12))+'년 '+((m+i-1)%12+1)+'월'
}
const field=(key,label,value,max=999999999,step=1,min=0)=>`<label>${label}<input required name="${key}" type="number" min="${min}" max="${max}" step="${step}" value="${value}"></label>`
const card=(label,value,note)=>`<div><small>${label}</small><strong>${value}</strong><small>${note}</small></div>`

export async function mount(root){
 const page=document.createElement('div')
 page.id='goals'
 page.textContent='최근 사업 실적 확인 중…'
 root.replaceChildren(page)
 let base
 try{base=(await api('executive')).forecast}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 const price=base.paid?Math.round(base.mix.reduce((s,n,i)=>s+n*base.prices[i],0)/base.paid):base.prices[0]
 const conversion=base.signupRate??10
 const churn=base.churn??3
 const history=base.history.length?base.history[0]+' ~ '+base.history.at(-1):'완료 월 기록 없음'
 page.innerHTML=`<div class="between"><h1>사업 목표 역산</h1><div class="hqTools"><a class="goalLink" href="/leads#progress">달성 현황</a><button id="goalReset">기본값 복원</button><button id="goalSave" class="primary">목표 저장</button></div></div>
 <small>${base.month} 기준 · 유료 고객 ${count(base.paid)} · 목표 월 한 달의 영업이익을 기준으로 계산합니다.</small>
 <form id="goalForm">
 <section class="card goalHeader">${field('target','월 영업이익 목표 (원)',30000000,999999999999,1,1)}
 <div><small>달성 기간</small><div id="goalPeriods">${[1,3,6,12].map(n=>`<button type="button" data-horizon="${n}">${n}개월</button>`).join('')}</div></div>
 <div id="goalDate"></div></section>
 <div class="goalLayout">
 <section class="card goalSettings"><h3>계산 조건</h3>
 <div class="goalGrid">
 ${field('price','유료 1곳 월 매출 (원)',price)}
 ${field('cost','유료 1곳 월 원가 (원)',base.variable??0)}
 ${field('fixed','월 고정비 (원)',0,99999999999)}
 ${field('freeCost','무료 전체 월 원가 (원)',base.freeCost,99999999999)}
 ${field('conversion','가입 → 유료 (%)',conversion,100,.01)}
 ${field('churn','월 이탈률 (%)',churn,100,.01)}
 ${field('organic','광고 없이 월 전환 (곳)',0,1000000)}
 ${field('cpa','유료 1곳 광고비 (원)',30000)}
 ${field('days','월 모집일 (일)',22,31,1,1)}
 </div>
 <small>목표 3천만원, 고정비 0원, 광고 외 전환 0곳, 광고 단가 3만원, 모집일 22일은 예시입니다. 실제 조건에 맞춰 조정하세요.</small>
 <details><summary>초기값 근거</summary>
 <p>${history} · 가입 ${count(base.signups)} 중 같은 달 첫 유료 전환 ${count(base.sameMonth)}. ${base.signupRate==null?'가입 기록이 없어 전환율 10%를 가정합니다.':''} ${base.churn==null?'이탈률은 3%로 가정합니다.':'월 이탈률은 전월 유료 고객 수로 가중했습니다.'}</p>
 <p>${base.paid?'현재 유료 구성비로 월 기본료를 평균했습니다.':'유료 고객이 없어 베이직 기본료를 사용했습니다.'} ${base.example?'예시 요금표입니다.':''} ${base.partialCost?'이번 달 원가 기준입니다.':'완료 월 평균 원가 기준입니다.'} ${base.variable==null?'유료 원가 기록이 없어 0원으로 가정합니다.':''}</p></details>
 </section>
 <section id="goalResult" aria-live="polite"></section></div></form>
 <details class="card"><summary>계산 방식과 한계</summary>
 <p>매월 같은 수의 유료 고객을 새로 확보한다고 가정합니다. 매월 기존 고객에서 이탈분을 뺀 뒤 신규 고객을 더합니다. 고객 수는 기대값이므로 소수로 표시될 수 있습니다.</p>
 <p>월 영업이익 = 예상 유료 고객 수 × (고객당 매출 − 원가) − 고정비 − 무료 원가 − 광고비. 목표 월 이익을 충족하는 최소 월 신규 유료 고객 수를 찾습니다. 무료 원가는 고정 가정이므로 체험 규모에 맞춰 조정하세요.</p>
 <p>신규 고객은 모두 해당 월에 가입한 무료 체험 고객에서 전환된다고 가정합니다. 월 가입 목표는 신규 유료 목표를 전환율로 나눈 뒤 올림하고, 일일 목표도 모집일로 나눠 올림합니다.</p>
 <p>월 광고비는 광고 없이 전환할 수 있는 수를 초과하는 신규 유료 목표에 광고 단가를 곱합니다. 광고비 상한과 이탈률 상한은 다른 조건을 유지한 채 각각 한 항목만 변경했을 때의 값입니다. 이탈률은 0.01%p 단위로 계산합니다.</p>
 <p>계산 결과는 입력 조건에 따른 계획입니다. 광고 집행이나 요금제 변경은 이루어지지 않으며 가장 최근에 저장한 목표만 매일 추적합니다.</p></details>`
 const form=$('goalForm'),out=$('goalResult')
 let months=12
 function draw(){
  const v={paid:base.paid,months,...Object.fromEntries([...new FormData(form)].map(([k,val])=>[k,Number(val)]))}
  for(const b of page.querySelectorAll('[data-horizon]'))b.setAttribute('aria-pressed',+b.dataset.horizon===months)
  $('goalDate').innerHTML='<small>'+won(v.target)+' 목표</small><strong>'+month(base.month,months)+'</strong>'
  const r=form.checkValidity()?reverseGoal(v):{error:'입력 범위를 확인하세요. 비율은 0~100%로 소수 둘째 자리까지, 모집일은 1~31일로 입력하세요.'}
  const save=$('goalSave')
  save.disabled=!!r.error||!v.target
  save.onclick=async()=>{
   save.disabled=true
   try{
    await api('goals',{action:'save',month:base.month,params:v,added:r.added})
    if(page.isConnected)location.hash='progress'
   }catch(e){alert(e.message);save.disabled=false}
  }
  if(r.error){out.innerHTML='<div class="card goalError">'+esc(r.error)+'</div>';return}
  const final=r.path.at(-1)
  const gap=r.added-(base.new||0)
  const advice=!r.added?'현재 고객을 유지하면 추가 모집 없이 목표를 달성할 수 있습니다.':base.new==null?'기존 신규 유료 실적이 없어 입력 조건으로 계산했습니다.':gap>0?
   '최근 월평균 신규 유료 고객 '+count(base.new)+'보다 매월 약 '+count(gap)+' 더 필요합니다.':
   '최근 월평균 신규 유료 고객 '+count(base.new)+'을 유지하면 신규 목표를 충족합니다.'
  const risk=r.limit-v.churn<.5?'이탈률 여유가 0.5%p 미만입니다. 모집 목표를 높이거나 원가를 낮춘 경우도 확인하세요.':'월 이탈률은 현재 가정보다 '+(r.limit-v.churn).toFixed(2)+'%p까지 더 높아져도 목표를 유지합니다.'
  out.innerHTML=`<div class="goalCards">
  ${card('목표 월 필요 유료',count(r.required),'현재 '+count(v.paid))}
  ${card('월 신규 유료 목표',count(r.added),'광고로 '+count(Math.max(0,r.added-v.organic)))}
  ${card('월 무료 체험 가입',count(r.trials),'유료 전환율 '+v.conversion+'%')}
  ${card('하루 신규 가입',count(r.daily),'월 '+v.days+'일 모집 기준')}
  ${card('월 권장 광고비',won(r.budget),'월 상한 '+won(r.maxBudget))}
  ${card('허용 월 이탈률',r.limit.toFixed(2)+'%','가정 '+v.churn+'%')}</div>
  <div class="goalAdvice"><strong>목표 월 예상 영업이익 ${won(final.profit)}</strong>
  <div>${advice} ${risk}</div>
  <small>목표 월 매출 ${won(final.revenue)} · ${months}개월 광고비 합계 ${won(r.budget*months)}</small></div>
  <section class="card"><div class="between"><h3>월별 실행 계획</h3><small>매월 신규 유료 ${count(r.added)} 기준</small></div>
  <div class="hqScroll"><table><thead><tr><th>월</th><th>예상 유료</th><th>매출</th><th>영업이익</th></tr></thead><tbody>
  ${r.path.map((x,i)=>`<tr><td>${month(base.month,i+1)}</td><td>${count(x.active)}</td><td>${won(x.revenue)}</td><td class="${x.profit<0?'loss':''}">${won(x.profit)}</td></tr>`).join('')}
  </tbody></table></div></section>`
 }
 form.onsubmit=e=>e.preventDefault()
 form.oninput=draw
 $('goalPeriods').onclick=e=>{const b=e.target.closest('button');if(b){months=+b.dataset.horizon;draw()}}
 $('goalReset').onclick=()=>{form.reset();months=12;draw()}
 draw()
}
