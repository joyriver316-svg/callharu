const num=n=>n.toLocaleString('ko-KR',{maximumFractionDigits:1})
const won=n=>n==null?'—':num(Math.round(n))+'원'
const delta=n=>(Math.round(n)>0?'+':'')+won(n)
const pct=(a,b)=>b>0?num(100*a/b)+'%':'—'
const metric=(name,value,note)=>`<div><small>${name}</small><strong>${value}</strong><small>${note}</small></div>`

export function project(base,inputs,scenario){
 const mix=base.mix.some(Boolean)?base.mix:[1,0,0]
 const prices=scenario?inputs.prices:base.prices
 const arpu=prices.reduce((s,p,i)=>s+p*mix[i],0)/mix.reduce((s,v)=>s+v,0)
 const saving=scenario?inputs.saving/100:0
 const churn=(scenario?inputs.afterChurn:inputs.churn)/100
 const added=scenario?inputs.afterNew:inputs.new
 const variable=inputs.variable*(1-saving)
 const contribution=arpu-variable
 const monthly=inputs.fixed+inputs.freeCost+(inputs.marketing??0)
 const target=contribution>0?Math.ceil(monthly/contribution):null
 const cac=added>0&&inputs.marketing!=null?inputs.marketing/added:null
 const ltv=churn>0?contribution/churn:null
 const [year,m]=base.month.split('-').map(Number)
 let paid=base.paid,sales=0,profit=0
 const rows=[]
 for(let t=0;t<12;t++){
  paid=paid*(1-churn)+added
  const revenue=paid*arpu,expense=paid*variable+monthly
  const income=revenue-expense
  sales+=revenue;profit+=income
  const period=year+Math.floor((m+t)/12)+'-'+String((m+t)%12+1).padStart(2,'0')
  rows.push({period,paid,revenue,expense,income,sales,profit})
 }
 return {rows,cac,ltv,arpu,target,variable,contribution,monthly,
  payback:cac!=null&&contribution>0?cac/contribution:null}
}

// With positive contribution, projected profit decreases as churn rises.
export function churnLimit(base,data,n,targetProfit){
 const profit=c=>project(base,{...data,afterChurn:c},true).rows[n-1].profit
 if(profit(0)<targetProfit)return null
 let lo=0,hi=10001
 while(hi-lo>1){
  const mid=Math.floor((lo+hi)/2)
  if(profit(mid/100)>=targetProfit)lo=mid
  else hi=mid
 }
 return lo/100
}

function insight(a,b,n,base,data){
 const end=b.rows[n-1],prior=a.rows[n-1]
 const difference=end.profit-prior.profit
 const price=(b.arpu-a.arpu)*b.rows.slice(0,n).reduce((s,x)=>s+x.paid,0)
 const savings=(a.variable-b.variable)*b.rows.slice(0,n).reduce((s,x)=>s+x.paid,0)
 const change=difference-price-savings
 const reasons=[['요금 변경',price],['원가 절감',savings],['고객 수 변화',change]].filter(([,v])=>Math.abs(v)>=.5)
 const advice=[]
 if(b.contribution<=0)advice.push('고객당 원가가 월 매출 이상입니다. 요금이나 고객당 원가를 먼저 조정하세요.')
 else if(end.paid<b.target)advice.push(n+'개월 뒤 예상 고객 수에서 '+num(Math.ceil(b.target-end.paid))+'곳을 더 확보해야 월 손익분기점에 도달합니다.')
 else if(b.target>0)advice.push(n+'개월 뒤 월 손익분기점보다 '+num(end.paid-b.target)+'곳 여유가 있습니다.')
 if(b.cac!=null&&b.ltv!=null&&b.cac>b.ltv)advice.push('획득 비용이 고객 생애가치보다 높습니다. 획득비 또는 이탈률을 낮춰 보세요.')
 if(reasons.length&&b.contribution>0){
  const limit=churnLimit(base,data,n,prior.profit)
  if(limit==null)advice.push('이탈률을 0%로 낮춰도 기준안 이익에 미달합니다. 신규 고객 수와 요금을 점검하세요.')
  else if(limit<100)advice.push('기준안 이익을 유지할 수 있는 월 이탈률 상한은 '+limit.toFixed(2)+'%입니다.'+
    (data.afterChurn>limit?' 현재 가정보다 '+(data.afterChurn-limit).toFixed(2)+'%p 낮춰야 합니다.':''))
 }
 if(!reasons.length)advice.push('변경 후 요금이나 원가 절감률을 입력하면 이익 변화를 원인별로 보여드립니다.')
 return `<b>자동 분석 · ${n}개월 누적 이익 차이 ${delta(difference)}</b>
 ${reasons.length?'<div>'+reasons.map(([k,v])=>k+' '+delta(v)).join(' · ')+'</div>':''}
 <div>${advice.join(' ')}</div>`
}

function chart(a,b,n){
 const series=[a,b].map(x=>x.rows.slice(0,n).map(r=>r.income))
 const high=Math.max(0,...series.flat()),low=Math.min(0,...series.flat())
 const y=v=>10+100*(high-v)/(high-low||1)
 const x=i=>12+576*i/(n-1)
 return `<svg viewBox="0 0 600 120" aria-label="월별 영업이익 기준안과 변경안 비교" role="img">
 ${[10,60,110].map(h=>`<path d="M12 ${h}H588" stroke="#e6edf5"/>`).join('')}
 <path d="M12 ${y(0)}H588" stroke="#aabbd0" stroke-dasharray="4 4"/>
 ${series.map((s,j)=>`<polyline points="${s.map((v,i)=>x(i)+','+y(v)).join(' ')}" fill="none" stroke="${j?'#1760dc':'#91a1b7'}" stroke-width="${j?3:5}" stroke-linejoin="round"/>
 ${s.map((v,i)=>`<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${j?'#1760dc':'#91a1b7'}"><title>${b.rows[i].period} · ${j?'변경':'기준'} ${won(v)}</title></circle>`).join('')}`).join('')}</svg>
 <div class="between"><small>${b.rows[0].period} · ${won(b.rows[0].income)}</small><small>${b.rows[n-1].period} · ${won(b.rows[n-1].income)}</small></div>`
}
function input(key,label,value,max=999999999,step=1){
 return `<label>${label}<input type="number" min="0" step="${step}" max="${max}" name="${key}" value="${value??''}" placeholder="미입력" ${key==='marketing'||key==='fixed'?'':'required'}></label>`
}

export async function mount(root){
 const page=document.createElement('section')
 page.id='forecast';page.textContent='경영 기록 분석 중…';root.replaceChildren(page)
 let d
 try{d=(await api('executive')).forecast}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 const warnings=[]
 if(d.history.length<3)warnings.push('완료 월 '+d.history.length+'개월')
 if(d.new==null||d.churn==null||d.variable==null)warnings.push('기록 없는 항목은 0 가정')
 if(d.partialCost)warnings.push('이번 달 원가 사용')
 if(!d.paid)warnings.push('신규 고객 베이직 가정')
 if(d.example)warnings.push('예시 요금표')
 let n=12
 page.innerHTML=`<div class="between"><h1>매출 예측과 수익성 분석</h1><div class="hqTools"><a class="goalLink" href="/leads#goals">목표 역산 ↗</a><button id="fcReset">기본값 복원</button></div></div>
 <small>${d.month} 기준 · 유료 ${num(d.paid)}곳 · ${d.history.length?'최근 '+d.history.length+'개월 실적 기반':'실적 부족'} · 운영 요금과 청구에는 반영되지 않습니다.</small>
 <div class="fcLayout"><form id="fcForm" class="card">
 <h3>월별 가정</h3>
 <div class="fcGrid">
 ${input('new','신규 유료 (곳)',d.new??0,1000000,.01)}
 ${input('churn','이탈률 (%)',d.churn??0,100,.01)}
 ${input('marketing','고객 획득비 (원)',null)}
 ${input('fixed','고정비 (원)',null)}
 ${input('variable','유료 1곳 원가 (원)',d.variable??0)}
 ${input('freeCost','무료 전체 원가 (원)',d.freeCost)}
 </div><small>획득비에는 광고·영업비를, 고정비에는 원가에 포함하지 않은 비용만 입력하세요.</small>
 <h3>변경안</h3><small>기준 월 요금 · ${d.prices.map(won).join(' / ')}</small>
 <div class="fcGrid">${d.plans.map((name,i)=>input('price'+i,name+' (원) · '+d.mix[i]+'곳',d.prices[i])).join('')}
 ${input('saving','AI 원가 절감 (%)',0,100,.1)}
 ${input('afterNew','변경 후 신규 (곳)',d.new??0,1000000,.01)}
 ${input('afterChurn','변경 후 이탈 (%)',d.churn??0,100,.01)}
 </div><small>절감률은 유료 고객당 원가에만 적용합니다. 고객이 없는 요금제는 매출에 반영되지 않습니다.</small>
 </form>
 <div class="fcRight"><div id="fcNotice" role="status"></div>
 <div id="fcPeriods">${[3,6,12].map(t=>`<button type="button" data-months="${t}"></button>`).join('')}</div>
 <div id="fcOutput"></div></div></div>
 <details class="card"><summary>예측 방법과 한계</summary>
 <p>다음 달부터 매월 유료 고객 수 = 전월 고객 수 × (1 − 월 이탈률) + 신규 유료 고객 수. 최근 3개 완료 월 중 기록이 있는 달의 첫 유료 전환 평균과 전월 유료 수로 가중한 이탈률을 사용합니다. 재가입과 계절성은 제외합니다.</p>
 <p>매출은 예상 고객 수에 현재 요금제 구성비로 가중한 월 기본료를 곱합니다. 초과 사용료와 할인은 제외합니다. 원가는 유료 고객당 서비스 원가와 무료 전체 원가를 사용합니다. 미입력한 획득비와 고정비는 이익 계산에서 0원으로 가정합니다.</p>
 <p>고객 획득 비용(CAC)은 월 획득비 ÷ 신규 유료 고객 수입니다. 생애가치(LTV)는 고객당 월 기본료에서 고객당 원가를 뺀 공헌이익을 월 이탈률로 나눈 추정치입니다. 이탈률이 0이면 LTV를 표시하지 않습니다.</p>
 <p>이탈률 상한은 변경안의 다른 조건을 유지하고 월 이탈률만 0.01%p 단위로 바꿔 선택 기간 누적 영업이익이 기준안 이상인 최대값을 구합니다.</p>
 <p>월 손익분기 고객 수 = (월 고정비 + 획득비 + 무료 원가) ÷ 고객당 공헌이익, 올림 기준. 입력은 이 화면에서만 유지됩니다. 과거 실적과 가정에 따른 추정치로 실제 실적과 차이가 날 수 있습니다.</p></details>`
 const form=$('fcForm'),fields=form.elements
 function draw(){
  const data=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,v===''?null:Number(v)]))
  const ok=form.checkValidity()
  $('fcOutput').hidden=$('fcPeriods').hidden=!ok
  if(!ok){$('fcNotice').textContent='표시된 값의 범위와 소수 자릿수를 확인하세요.';return}
  const note=[...warnings]
  if(data.marketing==null||data.fixed==null)note.push('미입력 획득비·고정비는 0원 처리')
  $('fcNotice').textContent=note.join(' · ')
  data.prices=d.prices.map((_,i)=>data['price'+i])
  const a=project(d,data,false),b=project(d,data,true)
  page.querySelectorAll('[data-months]').forEach(btn=>{
   const m=+btn.dataset.months,r=b.rows[m-1]
   btn.setAttribute('aria-pressed',String(n===m))
   btn.innerHTML=`<b>${m}개월 누적</b><small>예상 매출</small><strong>${won(r.sales)}</strong><small>영업이익</small><strong class="${r.profit<0?'loss':'gain'}">${won(r.profit)}</strong>`
  })
  const x=b.rows[n-1],y=a.rows[n-1]
  const cross=b.rows.find(r=>r.income>=0)
  const multiple=b.cac>0&&b.ltv!=null?num(b.ltv/b.cac)+'배':'—'
  $('fcOutput').innerHTML=`<section class="card"><div class="between"><h3>${n}개월 비교</h3><small>기준안 → 변경안</small></div>
  <div class="fcCompare">${[['기말 유료 고객',num(y.paid)+'곳',num(x.paid)+'곳'],['누적 매출',won(y.sales),won(x.sales)],['누적 영업이익',won(y.profit),won(x.profit)],['영업이익률',pct(y.profit,y.sales),pct(x.profit,x.sales)]].map(([k,u,v])=>`<div><span>${k}</span><span>${u}</span><b>${v}</b></div>`).join('')}</div>
  <div class="fcAdvice">${insight(a,b,n,d,data)}</div></section>
  <div class="fcMetrics">${metric('월 손익분기점',b.target==null?'달성 불가':num(b.target)+'곳',cross?'첫 월 균형 이상 '+cross.period.slice(2).replace('-','.'):'12개월 내 미달')}
  ${metric('획득 비용 · CAC',won(b.cac),b.payback==null?'회수 기간 미산정':'회수 '+num(b.payback)+'개월')}
  ${metric('생애가치 · LTV',won(b.ltv),'LTV / CAC '+multiple)}</div>
  <section class="card"><div class="between"><h3>월별 영업이익</h3><small>● 기준안　<b>● 변경안</b></small></div>
  ${chart(a,b,n)}
  <details><summary>월별 변경안 상세</summary>
  <div class="hqScroll"><table><thead><tr><th>월</th><th>유료 고객</th><th>매출</th><th>비용</th><th>영업이익</th></tr></thead><tbody>${b.rows.slice(0,n).map(r=>`<tr><td>${r.period}</td><td>${num(r.paid)}곳</td><td>${won(r.revenue)}</td><td>${won(r.expense)}</td><td>${won(r.income)}</td></tr>`).join('')}</tbody></table></div></details></section>`
 }
 form.onsubmit=e=>e.preventDefault()
 form.oninput=e=>{
  const k=e.target.name
  if(k==='new'||k==='churn'){
   const after=fields['after'+(k==='new'?'New':'Churn')]
   if(!after.dataset.edited)after.value=e.target.value
  }else if(k.startsWith('after'))e.target.dataset.edited='1'
  draw()
 }
 $('fcReset').onclick=()=>{form.reset();for(const el of fields)delete el.dataset.edited;draw()}
 $('fcPeriods').onclick=e=>{const btn=e.target.closest('button');if(btn){n=+btn.dataset.months;draw()}}
 draw()
}


// The chosen horizon targets that month's profit, not accumulated profit.
// Each month's additions are constant. Organic acquisitions are used first.
export function reverseGoal(v){
 const {target,months,paid,price,cost,fixed,freeCost,organic,cpa,churn,conversion,days}=v
 const margin=price-cost,overhead=fixed+freeCost
 if(margin<=0)return {error:'유료 고객당 원가가 월 매출 이상입니다. 요금이나 원가를 먼저 조정하세요.'}
 const ads=n=>Math.max(0,n-organic)*cpa
 function ending(n,loss){
  let customers=paid
  for(let i=0;i<months;i++)customers=customers*(1-loss/100)+n
  return customers
 }
 const reaches=(n,loss)=>ending(n,loss)*margin-overhead-ads(n)>=target-1e-6
 // The slope changes only when the organic capacity has been exhausted.
 let low=0,high=organic
 if(!reaches(high,churn)){
  if(ending(1,churn)-ending(0,churn)<=cpa/margin)
   return {error:'광고로 유료 고객을 늘려도 목표 월의 추가 이익이 획득비를 넘지 못합니다. 기간을 늘리거나 광고 단가를 낮춰 보세요.'}
  high=Math.max(1,organic)
  while(!reaches(high,churn)){
   if(high>=1e9)return {error:'필요한 월 신규 고객이 계산 범위를 넘습니다. 목표와 단가를 확인하세요.'}
   high=Math.min(1e9,high*2)
  }
 }
 while(low<high){
  const mid=Math.floor((low+high)/2)
  if(reaches(mid,churn))high=mid
  else low=mid+1
 }
 const added=low
 if(added&&!conversion)return {error:'신규 유료 고객이 필요합니다. 전환율이 0%이면 가입 목표를 계산할 수 없습니다.'}
 const trials=added?Math.ceil(added*10000/Math.round(conversion*100)):0
 const budget=ads(added),required=Math.ceil((target+overhead+budget)/margin)
 if(![budget,required,trials,ending(added,churn)*price,months*budget].every(x=>Number.isSafeInteger(Math.ceil(x))))
  return {error:'금액이 계산 범위를 넘습니다. 입력한 단가와 목표를 확인하세요.'}
 let left=0,right=10001
 while(left+1<right){
  const m=Math.floor((left+right)/2)
  if(reaches(added,m/100))left=m
  else right=m
 }
 const path=[]
 let active=paid
 for(let i=1;i<=months;i++){
  active=active*(1-churn/100)+added
  path.push({active,revenue:active*price,profit:active*margin-overhead-budget})
 }
 return {added,required,trials,daily:Math.ceil(trials/days),budget,limit:left/100,
  maxBudget:Math.floor(active*margin-overhead-target+1e-6),path}
}
