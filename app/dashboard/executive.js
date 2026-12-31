const num=n=>n.toLocaleString('ko-KR',{maximumFractionDigits:1})
const won=n=>num(n)+'원', pct=n=>n==null?'—':num(n)+'%',count=n=>num(n)+'곳'
const fields={sales:'매출',cost:'AI 운영 원가',profit:'영업이익',margin:'영업이익률',joined:'신규 가입',trial:'무료 체험',paid:'유료 고객',conversion:'유료 전환율',churn:'고객 이탈률',retention:'고객 유지율'}
const money=['sales','cost','profit']
const format=(k,n)=>money.includes(k)?won(n):['joined','trial','paid'].includes(k)?count(n):pct(n)
function change(k,v,p){
 if(p==null||v==null)return '비교 자료 없음'
 const points=!money.includes(k)&&!['paid','trial','joined'].includes(k)
 const delta=points?v-p:money.includes(k)&&p>0?(v-p)*100/p:v-p
 if(v===p)return '전월과 동일'
 const suffix=points?'%p':money.includes(k)?p>0?'%':'원':'곳'
 return '전월 대비 '+(delta>0?'+':'')+num(delta)+suffix
}
function trend(rows,key,index){
 const values=rows.map(r=>r[key])
 const high=Math.max(0,...values),low=Math.min(0,...values),span=high-low||1
 const zero=high===low?0:-low/span*100
 return `<div class="hqBars" style="--zero:${zero}%">${rows.map((r,i)=>{
  const v=r[key],h=Math.abs(v||0)/span*100
  const label=r.month+' '+fields[key]+' '+(r.total?format(key,v):'기록 없음')
  return `<button aria-label="${label}" title="${label}" data-index="${i}" aria-pressed="${index===i}">
  <span><i class="${v<0?'negative':''}" style="height:${h}%;bottom:${v<0?zero-h:zero}%"></i></span>
  <small>${r.month.slice(-2)}</small></button>`
 }).join('')}</div>`
}
export async function mount(root,selected='',key='sales'){
 const page=document.createElement('section')
 page.id='executive';page.textContent='월별 실적 집계 중…';root.replaceChildren(page)
 let rows
 try{({rows}=await api('executive'))}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 let index=rows.findIndex(r=>r.month===selected)
 if(index<0)index=rows.length-1
 page.innerHTML=`<div class="between"><h1>본사 경영 대시보드</h1><div class="hqTools"><a class="fcLink" href="/leads#briefing">대표이사 브리핑 ↗</a><a class="fcLink" href="/leads#progress">목표 달성 현황 ↗</a><a class="fcLink" href="/leads#goals">목표 역산 ↗</a><a class="fcLink" href="/leads#forecast">매출 예측 ↗</a><select aria-label="기준 월" id="hqMonth">${opts(rows.map(r=>r.month).reverse(),rows[index].month)}</select><button id="hqRefresh">새로고침</button></div></div>
 <div id="hqStatus"></div><div id="hqCards"></div>
 <div class="hqSplit"><section class="card"><div class="between"><h3>월별 성장 추이</h3><select id="hqMetric" aria-label="추이 지표">${Object.entries(fields).map(([k,label])=>`<option value="${k}" ${k===key?'selected':''}>${label}</option>`).join('')}</select></div>
 <div id="hqTrend"></div></section><section class="card"><div class="between"><h3>수익성 분석</h3><a href="/leads#billing">고객별 손익 →</a></div><div id="hqBreak"></div></section></div>
 <section class="card"><div class="between"><h3>월별 실적</h3><div class="hqTools"><a href="/leads#conversion">무료 체험 전환 →</a><a href="/leads#retention">이탈 예방 →</a></div></div>
 <div class="hqScroll"><table><thead><tr><th>기준 월</th>${['joined','trial','paid','conversion','churn','retention','sales','cost','profit','margin'].map(k=>'<th>'+fields[k]+'</th>').join('')}</tr></thead>
 <tbody>${rows.map((r,i)=>`<tr data-index="${i}"><td><button>${r.month}</button></td>${['joined','trial','paid','conversion','churn','retention','sales','cost','profit','margin'].map(k=>`<td>${r.total?format(k,r[k]):'—'}</td>`).join('')}</tr>`).reverse().join('')}</tbody></table></div></section>
 <details class="card"><summary>집계 기준과 추정 범위</summary>
 <p>한국 시간 기준 월말 상태이며 이번 달은 현재까지의 누계입니다. 신규 가입은 가입일이 확인된 사업자만 집계합니다. 기존 계정은 첫 기록이 확인된 달부터 포함하며 기록이 전혀 없으면 이번 달에만 포함합니다.</p>
 <p>무료 체험은 아직 유료 이력이 없는 무료 계정입니다. 유료 전환율은 전월까지 유료 이력이 없는 사업자와 당월 신규 고객 중 처음 유료 요금제를 배정받고 월말에 유료인 비율입니다. 재가입은 제외합니다.</p>
 <p>이탈률과 유지율은 전월 유료 고객 중 이번 달에 무료로 변경하거나 유료를 유지한 비율입니다. 요금제 변경 기록이 없으면 전월 요금제가 이어집니다. 실제 해지·결제 확인이나 개선 안내 후 활동 유지율과는 다릅니다. 분모가 없으면 — 로 표시합니다.</p>
 <p>입력한 고객별 매출과 원가를 우선합니다. 빈 금액은 해당 월의 요금제와 상담 건수, 음성 분, AI 응답 횟수로 추정합니다. 영업이익은 매출에서 서비스 운영 원가를 뺀 값입니다. 별도로 입력하지 않은 인건비·공통 경비 등은 제외됩니다.</p></details>`
 function draw(){
  const r=rows[index],p=rows[index-1]?.total?rows[index-1]:null
  $('hqMonth').value=r.month
  $('hqStatus').textContent=!r.total?'이 달에 확인된 고객 기록이 없습니다.':[index===rows.length-1?'이번 달 진행 중':'월말 기준','전체 '+count(r.total),'가입일 미상 '+count(r.unknown),r.estimates?'추정 포함 '+count(r.estimates):'추정 금액 없음',r.example?'기본 예시 단가':'등록 단가'].join('  ·  ')
  const notes={joined:'유료 고객 '+count(r.paid),trial:'무료 전체 '+count(r.free),conversion:'첫 전환 '+r.converted+' / '+count(r.eligible),churn:'이탈 '+r.lost+' / '+count(r.prior),retention:'유지 '+r.kept+' / '+count(r.prior)}
  $('hqCards').innerHTML=['sales','cost','profit','margin','joined','trial','conversion','churn','retention'].map(k=>
    `<button data-key="${k}" aria-pressed="${key===k}" class="${r[k]<0?'negative':''}"><span>${fields[k]}</span><strong>${r.total?format(k,r[k]):'—'}</strong><small>${r.total?(notes[k]||change(k,r[k],p?.[k])):'기록 없음'}</small></button>`).join('')
  $('hqTrend').innerHTML=`<div class="between"><strong>${r.month} · ${r.total?format(key,r[key]):'기록 없음'}</strong><small>${r.total?change(key,r[key],p?.[key]):''}</small></div>${trend(rows,key,index)}<small>${rows[0].month} ~ ${rows.at(-1).month} · 막대를 선택하면 기준 월이 바뀝니다.</small>`
  $('hqBreak').innerHTML=!r.total?'<small>고객 기록이 있는 달을 선택하세요.</small>':`<div class="hqBalance"><b>매출 대비 원가</b><strong>${pct(r.sales?r.cost*100/r.sales:null)}</strong></div>
   <div class="hqRule"><i style="width:${r.sales?Math.min(100,r.cost*100/r.sales):0}%"></i></div>
   ${[['입력 매출',r.enteredSales],['추정 매출',r.estimatedSales],['입력 원가',r.enteredCost],['추정 원가',r.estimatedCost]].map(([label,n])=>`<div class="between"><span>${label}</span><b>${won(n)}</b></div>`).join('')}
   <small>상담 ${num(r.units[0])}건 · 음성 ${num(r.units[1])}분 · AI 응답 ${num(r.units[2])}회</small>`
  page.querySelectorAll('tr[data-index]').forEach(tr=>tr.classList.toggle('selected',+tr.dataset.index===index))
 }
 $('hqMonth').onchange=e=>{index=rows.findIndex(r=>r.month===e.target.value);draw()}
 $('hqMetric').onchange=e=>{key=e.target.value;draw()}
 $('hqRefresh').onclick=()=>mount(root,rows[index].month,key)
 page.onclick=e=>{
  const t=e.target.closest('[data-index],[data-key]')
  if(!t)return
  if(t.dataset.key){key=t.dataset.key;$('hqMetric').value=key}
  else index=+t.dataset.index
  draw()
  if(t.dataset.key)page.querySelector('[data-key="'+key+'"]').focus({preventScroll:true})
  else if(t.tagName==='BUTTON')page.querySelector('.hqBars [data-index="'+index+'"]').focus({preventScroll:true})
 }
 draw()
}
