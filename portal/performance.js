const n=x=>x.toLocaleString('ko-KR')
const pct=(solved,total)=>total?Number((100*solved/total).toFixed(1))+'%':'—'
const ranges={day:'최근 14일',week:'최근 12주 · 월요일 시작',month:'최근 12개월'}
export function mount(body){
 const page=document.createElement('section')
 page.className='pf'
 body.replaceChildren(page)
 page.innerHTML=`<div class="between"><h2>상담 성과 분석</h2><div class="pfTabs"><button data-unit="day">일별</button><button data-unit="week">주별</button><button data-unit="month">월별</button></div></div>
 <small role="status"></small><div class="pfMain"></div>
 <details><summary>집계 기준과 절감액 계산</summary>
 <p>한국 시간 기준으로 오늘을 포함합니다. 같은 창에서 30분 안에 이어진 대화는 한 건입니다. 해결 확인 또는 담당자 접수 후에는 새 상담으로 셉니다. 진행 중인 기간은 현재까지의 값입니다.</p>
 <p>AI 자체 해결은 고객이 해결을 확인한 상담만 집계합니다. 절감액은 현재 설정한 시급과 건당 평균 상담 시간을 모든 기간에 동일하게 적용한 추정치입니다. 운영비는 차감하지 않습니다.</p>
 <p>질문과 원인은 분석 기능 적용 후부터 질문 단위로 집계합니다. 대표 질문은 업종별 단어로 분류한 예시입니다. 보류·이관 뒤에 해결되더라도 당시 발생한 원인은 남습니다. 확인 대기는 미해결로 판정하지 않습니다.</p>
 <p>상담 기록은 30일, 원문이 없는 일별 통계는 최대 400일 보관합니다. 기록이 없는 기간은 0으로 표시합니다.</p></details>`
 let seq=0
 const main=page.querySelector('.pfMain'),status=page.querySelector('[role=status]')
 function paint(data,unit){
  const {trend,month,faq,causes,actions}=data
  const sum=k=>trend.reduce((a,b)=>a+b[k],0)
  const max=Math.max(1,...trend.map(x=>x.total))
  const list=faq.map((f,i)=>`<div class="pfFaq"><span>${i+1}</span><div>${esc(f.question)}<small>${esc(f.topic)}</small></div><b>${n(f.count)}회</b></div>`).join('')
  const tot=causes.reduce((a,b)=>a+b[1],0)
  const detail=x=>`${x.label}${unit==='week'?' 주':''} · 상담 ${n(x.total)}건 · AI 해결 ${n(x.solved)}건 · 절감 ${n(x.saved)}원`
  main.innerHTML=`<div class="pfKpis">
  <div class="card">상담 건수<strong>${n(sum('total'))}건</strong><small>${ranges[unit]}</small></div>
  <div class="card">AI 자체 해결률<strong>${pct(sum('solved'),sum('total'))}</strong><small>해결 확인 ${sum('solved')}건</small></div>
  <div class="card pfSave"><div>이번 달 예상 인건비 절감액<strong>${n(month.saved)}원</strong></div>
   <div><small>${month.solved}건 × ${month.minutes}분 · 시급 ${n(month.wage)}원</small><button data-view="운영 대시보드">계산 기준 설정 →</button></div></div></div>
  <div class="card"><div class="between"><h3>상담 추이</h3><small><i></i> 전체　<i class="resolved"></i> AI 해결</small></div>
   <div class="pfChart">${trend.map((x,i)=>`<button type="button" data-point="${i}" aria-label="${detail(x)}" title="${detail(x)}"><span style="height:${Math.max(2,x.total*80/max)}%"><em style="height:${x.total?x.solved*100/x.total:0}%"></em><b>${x.total||''}</b></span><small>${unit==='month'?Number(x.label.slice(-2))+'월':x.label}</small></button>`).join('')}</div>
   <div class="pfPoint" aria-live="polite"></div>
   <details><summary>기간별 건수와 절감액</summary><div class="pfTable"><b>기간</b><b>상담</b><b>해결률</b><b>예상 절감액</b>
   ${[...trend].reverse().map(x=>`<span>${x.label}</span><span>${x.total}건</span><span>${pct(x.solved,x.total)}</span><span>${n(x.saved)}원</span>`).join('')}</div></details>
  </div>
  <div class="pfPair"><div class="card"><h3>자주 묻는 질문</h3><small>대표 질문 기준 · 최대 5개${data.other?' · 미분류 '+data.other+'회':''}</small>
  ${list||'<p>분류된 질문이 없습니다.</p>'}</div>
  <div class="card"><h3>AI가 직접 해결하지 못한 원인</h3><small>이관·보류·부재중 ${tot}회 · 고객 확인 대기 ${sum('unknown')}건 별도</small>
  ${causes.map(([k,v])=>`<div class="pfCause"><span>${esc(k)}</span><progress value="${v}" max="${tot}"></progress><b>${v}회</b></div>`).join('')||'<p>이관·보류·부재중 기록이 없습니다.</p>'}</div></div>
  <div class="card"><h3>보완할 정책과 운영 설정</h3>
   ${actions.map(x=>`<div class="pfAction"><div><b>${esc(x.topic)}</b> <small>${esc(x.cause)} · ${x.count}회</small><p>${esc(x.advice)}</p></div><button data-view="${x.tab}">${x.tab} →</button></div>`).join('')||'<p>현재 기록에서 보완할 항목을 찾지 못했습니다.</p>'}</div>`
  const points=main.querySelectorAll('[data-point]')
  points.forEach((button,i)=>button.onclick=()=>{
   points.forEach(b=>b.setAttribute('aria-pressed',String(b===button)))
   main.querySelector('.pfPoint').textContent=detail(trend[i])
  })
  points[points.length-1].click()
 }
 async function load(unit){
  const id=++seq
  page.querySelectorAll('[data-unit]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.unit===unit)))
  status.textContent='집계 중…'
  try{
   const d=await api('performance?period='+unit)
   if(!page.isConnected||seq!==id)return
   paint(d,unit)
   status.textContent=ranges[unit]+' · '+new Date(d.now*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})+' 기준'
  }catch(e){if(seq===id){status.textContent=e.message;main.replaceChildren()}}
 }
 page.querySelectorAll('[data-unit]').forEach(b=>b.onclick=()=>load(b.dataset.unit))
 const open=document.createElement('button')
 open.className='primary'
 open.textContent='월간 경영 리포트 →'
 open.id='monthlyOpen'
 page.querySelector('.between').append(open)
 open.onclick=async()=>{try{const m=await import('/portal/monthly.js');if(page.isConnected)m.mount(page)}catch(e){toast(e.message)}}
 if(location.hash.startsWith('#monthly'))open.click()
 else load('day')
}
