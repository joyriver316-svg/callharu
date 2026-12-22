const num=x=>x.toLocaleString('ko-KR'),won=x=>num(x)+'원'
const duration=ms=>{const s=Math.ceil(ms/1000);return Math.floor(s/60)+'분 '+s%60+'초'}
const labels=['상담','음성','AI 응답'],units=['건','분','회']
const basis='한국 시간 · 기능 적용 이후 고객 상담만 집계합니다. 같은 날 30분 안에 이어진 대화는 한 건이며 해결·이관 후 새로 셉니다. 음성은 고객 입력과 합성 답변 길이의 합계로, 월 합계에서 분 단위로 올립니다. AI 응답은 상담 엔진의 답변 판단 횟수이며 단순 연결과 부재중 안내는 제외합니다.'
const field=(k,v,title,optional=false)=>`<label>${title}<input aria-label="${title}" name="${k}" type="number" step="1" min="0" max="${optional?999999999999:999999999}" ${optional?'placeholder="자동 추정"':'required'} value="${v??''}"></label>`
function owner(d){
 const best=d.best,now=d.tier,price=d.prices[best],current=d.prices[now]
 const note=current==null?'무료 한도 초과 · 유료 전환 전 확인하세요.':current===price?'현재 요금제가 가장 경제적입니다.':'현재 요금제 대비 '+won(current-price)+' 절감 가능'
 return `<section class="blHero"><div><small>사용량 기준 추천</small><h2>${d.names[best]} · 월 ${won(price)}</h2><p>${note}</p></div><span class="tag">현재 ${d.names[now]}</span></section>
 <div class="blTiles">${d.usage.map((v,i)=>`<div class="card"><small>${labels[i]} ${i===1?'시간':'사용량'}</small><strong>${i===1?duration(d.ms):num(v)+units[i]}</strong><small>${i===1?'요금 계산 '+v+'분 · ':''}기본 제공 ${num(d.plans[now][i+1])}${units[i]}</small></div>`).join('')}</div>
 <section class="card"><h3>요금제별 예상 월 비용</h3>
 <div class="blScroll"><table><thead><tr><th>요금제</th><th>기본료</th><th>상담</th><th>음성</th><th>AI 응답</th><th>초과 비용</th><th>합계</th></tr></thead>
 <tbody>${d.plans.map((r,i)=>`<tr class="${i===best?'blBest':''}"><td>${d.names[i]} ${i===best?'✓ 추천':''}</td><td>${won(r[0])}</td>${r.slice(1,4).map((v,k)=>'<td>'+num(v)+units[k]+'</td>').join('')}<td>${d.prices[i]==null?'—':won(d.prices[i]-r[0])}</td><td><b>${d.prices[i]==null?'한도 초과':won(d.prices[i])}</b></td></tr>`).join('')}</tbody></table></div>
 <details><summary>초과 단가와 사용량 계산 기준</summary><p>${basis}</p>${d.plans.slice(1).map((r,i)=>'<p>'+d.names[i+1]+' · 상담 1건 '+won(r[4])+' / 음성 1분 '+won(r[5])+' / AI 응답 1회 '+won(r[6])+'</p>').join('')}</details></section>`
}
function admin(page,d,reload){
 const total=k=>d.rows.reduce((s,x)=>s+x[k],0)
 page.querySelector('.blMain').innerHTML=`<div class="blTiles">${[['매출','sales'],['서비스 원가','expense'],['영업이익','profit']].map(([label,k])=>`<div class="card"><small>전체 ${label}</small><strong class="${total(k)<0?'blLoss':''}">${won(total(k))}</strong></div>`).join('')}</div>
 <section class="card"><div class="between"><h3>사업자 ${d.rows.length}곳</h3><input id="blSearch" aria-label="고객 검색" placeholder="상호명 또는 업종 검색"></div>
 <div class="blScroll"><table><thead><tr><th>사업자</th><th>요금제</th><th>상담</th><th>음성</th><th>AI 응답</th><th>매출</th><th>원가</th><th>영업이익</th><th>관리</th></tr></thead><tbody></tbody></table></div>
 <small>미입력 금액은 사용량과 단가로 추정합니다. 영업이익은 매출에서 서비스 원가를 뺀 값입니다. 실제 손익을 보려면 배분한 운영 경비를 포함해 원가를 입력하세요.</small>
 <details><summary>자동 집계 기준</summary><p>${basis}</p></details></section>`
 const catalog=page.querySelector('tbody')
 function draw(){
  const q=$('blSearch').value.trim().toLowerCase()
  catalog.innerHTML=d.rows.filter(x=>(x.shop+' '+x.sector).toLowerCase().includes(q)).map(x=>`<tr><td><b>${esc(x.shop)}</b><small>#${x.uid} · ${esc(x.sector)}</small></td><td>${d.names[x.tier]}</td><td>${x.usage[0]}건</td><td>${duration(x.ms)}</td><td>${x.usage[2]}회</td><td>${won(x.sales)}<small>${x.revenue==null?'추정':'입력'}</small></td><td>${won(x.expense)}<small>${x.cost==null?'추정':'입력'}</small></td><td class="${x.profit<0?'blLoss':''}"><b>${won(x.profit)}</b></td><td><button data-biz="${x.uid}">정산</button></td></tr>`).join('')||'<tr><td colspan="9">표시할 사업자가 없습니다.</td></tr>'
  caption(page)
 }
 $('blSearch').oninput=draw;draw()
 catalog.onclick=e=>{
  const x=d.rows.find(r=>r.uid===Number(e.target.dataset.biz))
  if(!x)return
  show(x.shop+' · '+d.period,`<form id="blEdit" class="stack tight"><label>계약 요금제<select name="tier">${d.names.map((n,i)=>'<option value="'+i+'" '+(x.tier===i?'selected':'')+'>'+n+'</option>').join('')}</select></label>
  <small>선택한 달부터 다음 정산 설정 전까지 적용됩니다. 추천은 ${d.names[x.best]} · ${won(x.prices[x.best])}입니다.</small>
  ${field('revenue',x.revenue,'해당 월 매출 (원)',true)}${field('cost',x.cost,'해당 월 서비스 원가 (원)',true)}
  <small>비워 두면 자동 추정합니다. 0원도 저장할 수 있습니다. 실제 결제는 진행되지 않습니다.</small>${submit('정산 저장')}</form>`)
  form('blEdit',async v=>{
   await api('billing',{period:d.period,action:'account',uid:x.uid,revision:x.revision,tier:+v.tier,revenue:v.revenue===''?null:+v.revenue,cost:v.cost===''?null:+v.cost})
   modal.close();reload()
  })
 }
 $('blRates').onclick=()=>{
  const keys=['월 기본료','상담 건수','음성 분','AI 응답 수','초과 건당','초과 분당','초과 응답당']
  show(d.period+' 요금표 · 원가',`<form id="blRateForm" class="stack tight"><small>해당 월 전체 고객에게 적용합니다. 금액은 원 단위이며 다음 달은 별도 설정합니다.</small>
  ${d.plans.map((row,i)=>`<details><summary>${d.names[i]} · ${won(row[0])}</summary><div class="blInputs">${row.map((v,j)=>i===0&&(j===0||j>3)?'':field('r'+i+j,v,keys[j])).join('')}</div></details>`).join('')}
  <b>서비스 원가 단가</b><div class="blInputs">${labels.map((n,i)=>field('u'+i,d.unit[i],n+' 1'+units[i])).join('')}</div>${submit('월 단가 저장')}</form>`)
  form('blRateForm',async v=>{
   const plans=d.plans.map((r,i)=>r.map((_,j)=>Number(v['r'+i+j]||0)))
   await api('billing',{period:d.period,action:'rates',revision:d.revision,plans,unit:labels.map((_,i)=>+v['u'+i])})
   modal.close();reload()
  })
 }
}
export async function mount(body,internal=false,period=''){
 const page=document.createElement('section')
 page.id='billingPanel';page.textContent='월 사용량 집계 중…';body.replaceChildren(page)
 try{
  const d=await api((internal?'billing':'usage')+'?period='+encodeURIComponent(period))
  if(!page.isConnected)return
  page.innerHTML=`<div class="between"><h2>${internal?'고객별 매출과 손익':'요금제 및 사용량'}</h2><div class="blTools"><select id="blMonth" aria-label="사용 월">${opts(d.months,d.period)}</select>${internal?'<button id="blRates">월 단가 설정</button>':''}<button id="blRefresh">새로고침</button></div></div>
  <small>${d.example?'예시 요금표':'월 설정 요금표'} · ${d.months[0]===d.period?'이번 달 누적':'선택한 달'} · 한국 시간 · 자동 결제 없음</small>
  <div class="blMain">${internal?'':owner(d)}</div>`
  const reload=()=>mount(body,internal,d.period)
  $('blRefresh').onclick=reload
  $('blMonth').onchange=e=>mount(body,internal,e.target.value)
  if(internal)admin(page,d,reload)
  else{
   caption(page)
   if(d.period===d.months[0]&&me){
    me.plan=d.names[d.tier]
    const badge=document.querySelector('#root>.between>.tag')
    if(badge)badge.textContent=me.profile.sector+' · '+me.plan
   }
   document.querySelector('.tabs .active')?.scrollIntoView({block:'nearest',inline:'nearest'})
  }
 }catch(e){page.textContent=e.message}
}

function caption(page){
 const titles=[...page.querySelectorAll('th')].map(t=>t.textContent)
 for(const td of page.querySelectorAll('td'))td.dataset.title=titles[td.cellIndex]
}
