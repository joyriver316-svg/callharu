const labels={all:'전체 고객',high:'우선 관리',watch:'관찰 필요',normal:'신호 없음',unknown:'기록 부족'}
const pct=(n,d)=>d?Number((100*n/d).toFixed(1))+'%':'—'
const date=t=>new Date(t*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric'})
function line(r,open){
 const rates=r.totals.map((n,i)=>pct(r.misses[i],n))
 return `<details class="rtItem" data-shop="${r.uid}" ${open?"open":""}><summary>
  <span><b>${esc(r.shop)}</b><small>${esc(r.sector)} · ${esc(r.tier)}</small></span>
  <span class="rtStatus ${r.level}">${labels[r.level]}</span>
  <span><small>상담 건수</small>${r.calls.join(' → ')}</span>
  <span><small>미접속</small>${r.idle==null?'—':r.idle+'일'}</span>
  <span><small>근거 부족률</small>${r.totals.some(Boolean)?rates.join(' → '):'기록 없음'}</span>
  <span class="rtSummary">${esc(r.signals.join(' · ')||'상세 보기')}</span>
 </summary>
 <div class="rtTips">${r.tips.map((t,i)=>`<p><b>${esc(r.signals[i])}</b> ${esc(t.text)} <small>· ${esc(t.page)}</small></p>`).join('')||'<p>현재 기준에 해당하는 위험 신호가 없습니다.</p>'}
 <small>근거 부족 질문 · 직전 ${r.misses[0]}/${r.totals[0]}건 → 최근 ${r.misses[1]}/${r.totals[1]}건</small></div></details>`
}

export async function mount(root,tracking=false){
 const page=document.createElement('div')
 page.id='retention'
 page.textContent='상담 추이 분석 중…'
 root.replaceChildren(page)
 let d
 try{d=await api('retention')}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 const expanded=new Set()
 let filter='all',offset=0
 page.innerHTML=`<div class="between"><h1>고객 이탈 예방</h1><button id="rtReload">새로고침</button></div>
 <div class="keepSwitch"><button id="riskTab">위험 신호</button><button id="keepTab">유지 성과</button></div>
 <div id="keepPanel" hidden></div><div id="riskPanel">
 <small>직전 14일 → 최근 14일 (${date(d.end-14*86400)} ~ ${date(d.end-1)}) · 한국 시간 기준</small>
 <div id="rtCounts"></div>
 <section class="card"><div class="between"><h3>고객별 위험 신호</h3><div class="rtFilters">
 <select id="rtTier" aria-label="요금제"><option value="">전체 요금제</option><option value="free">무료 체험</option><option value="paid">유료 고객</option></select>
 <input id="rtQuery" placeholder="상호명 · 업종 검색" aria-label="상호명 또는 업종 검색"></div></div>
 <small>행을 열면 개선 방법을 확인할 수 있습니다. 우선 관리 고객에게는 사업자 홈에도 제안이 표시됩니다.</small>
 <div id="rtRows"></div><div class="between"><small id="rtTotal"></small><div><button id="rtPrev">이전</button> <button id="rtNext">다음</button></div></div></section>
 <details class="rtInfo"><summary>위험 신호를 어떻게 판단하나요?</summary>
 <p>운영 기록을 바탕으로 우선순위를 정합니다. 점수는 실제 해지 확률이 아닙니다. 50점 이상이면 우선 관리, 1~49점은 관찰 대상입니다.</p>
 <p>상담량 · 직전 14일에 고객 상담이 10건 이상이고 최근 절반 이하로 줄면 30점, 0건이면 50점입니다.</p>
 <p>미접속 · 사업자 활동이 14일 이상 없으면 20점, 30일 이상이면 50점입니다. 고객의 상담은 사업자 접속에 포함하지 않습니다.</p>
 <p>품질 · AI 안내와 정책 근거 부족 질문 중 근거 부족 비율을 비교합니다. 양쪽 모두 10건 이상이고 15%p 이상 상승하면 30점, 최근 10건 이상에서 40% 이상이면 50점입니다. 직접 연결 요청과 운영시간 외 문의 등은 제외합니다.</p></details></div>`
 function draw(){
  const q=$('rtQuery').value.trim().toLowerCase(),tier=$('rtTier').value
  const group=d.rows.filter(r=>(!tier||r.paid===(tier==='paid'))&&(r.shop+' '+r.sector).toLowerCase().includes(q))
  const items=k=>k==='all'?group:group.filter(r=>r.level===k)
  $('rtCounts').innerHTML=Object.entries(labels).map(([k,title])=>`<button class="${k}" data-risk="${k}" aria-pressed="${filter===k}">${title}<strong>${items(k).length}곳</strong></button>`).join('')
  const list=items(filter)
  for(const el of $('rtRows').querySelectorAll('details')){
   const uid=Number(el.dataset.shop)
   if(el.open)expanded.add(uid);else expanded.delete(uid)
  }
  $('rtRows').innerHTML=list.slice(offset,offset+10).map(r=>line(r,expanded.has(r.uid))).join('')||'<p>해당 고객이 없습니다.</p>'
  $('rtTotal').textContent=list.length?`${offset+1}–${Math.min(offset+10,list.length)} / ${list.length}곳`:'0곳'
  $('rtPrev').disabled=!offset;$('rtNext').disabled=offset+10>=list.length
 }
 $('rtCounts').onclick=e=>{const b=e.target.closest('button');if(b){filter=b.dataset.risk;offset=0;draw()}}
 $('rtQuery').oninput=$('rtTier').onchange=()=>{offset=0;draw()}
 $('rtPrev').onclick=()=>{offset-=10;draw()}
 $('rtNext').onclick=()=>{offset+=10;draw()}
 function switchView(on){
  tracking=on
  $('riskTab').setAttribute('aria-pressed',!on)
  $('keepTab').setAttribute('aria-pressed',on)
  $('keepPanel').hidden=!on
  $('riskPanel').hidden=on
  if(on&&!$('keepPanel').childElementCount)followups($('keepPanel'))
 }
 $('riskTab').onclick=()=>switchView(false)
 $('keepTab').onclick=()=>switchView(true)
 $('rtReload').onclick=()=>mount(root,tracking)
 draw()
 switchView(tracking)
}


const checkpoints=[7,14,30]
const won=n=>n.toLocaleString('ko-KR')+'원'
const gap=w=>w.questions>=10?pct(w.misses,w.questions):'표본 부족'
function recoveryLine(row,step){
 const base=row.baseline,check=row.checks[step],r=check.result
 const status=!r?'관찰 중':r.recovered?'회복 확인':r.kept?'이용 유지':r.active?'유료 미유지':'활동 미확인'
 return `<details class="keepLine"><summary>
 <span><b>${esc(row.shop)}</b><small>${esc(row.tier)} · ${date(row.shown)} 안내</small></span>
 <span class="keepState ${r?.recovered?'up':''}">${status}</span>
 <span><small>7일 상담량</small>${base.calls} → ${r?r.calls+'건':'대기'}</span>
 <span><small>근거 부족률</small>${r?gap(base)+' → '+gap(r):date(check.due)+' 점검'}</span>
 <span><small>월 방어 추정</small>${r?.protected?won(r.protected):'—'}</span></summary>
 <div class="rtTips"><b>${esc(row.reason)}</b> · ${esc(row.advice)}
 <div class="keepTrack">${checkpoints.map(n=>{
   const {due,result:x}=row.checks[n]
   return `<div><b>${n}일 · ${date(due)}</b><small>${x?'상담 '+x.calls+'건 · 근거 부족 '+x.misses+'/'+x.questions+'건':'점검 예정'}</small>
   ${x?`<small>${x.kept?'이용 유지':x.active?'유료 미유지':'활동 미확인'} · ${x.volumeUp?'상담량 회복':'상담량 '+(x.gain>0?'+':'')+x.gain+'건'} · ${x.quality===null?'품질 표본 부족':x.qualityUp?'품질 개선':'품질 개선 미확인'}</small>`:''}</div>`
 }).join('')}</div></div></details>`
}
async function followups(panel){
 panel.textContent='회복 여부 확인 중…'
 let rows
 try{({rows}=await api('retention/checks'))}catch(e){panel.textContent=e.message;return}
 if(!panel.isConnected)return
 let step=30,offset=0
 panel.innerHTML=`<section class="card"><div class="between"><h3>안내 후 유지 성과</h3>
 <div class="keepRange">${checkpoints.map(n=>`<button data-step="${n}">${n}일</button>`).join('')}</div></div>
 <small>최근 90일 안내 · 선택한 시점의 점검이 끝난 고객만 성과에 포함합니다.</small>
 <div id="keepStats"></div><small id="keepBase"></small>
    <small class="keepNote">방어 매출은 회복한 유료 고객의 월 기본료 추정치입니다. 결제 실적과 다를 수 있습니다.</small></section>
 <section class="card"><div class="between"><h3>고객별 회복 추이</h3><div class="rtFilters">
 <select id="keepTier" aria-label="안내 당시 요금제"><option value="">전체 요금제</option><option value="paid">유료 고객</option><option value="free">무료 체험</option></select>
 <input id="keepQuery" placeholder="상호명 검색" aria-label="상호명 검색"></div></div>
 <div id="keepRows"></div><div class="between"><small id="keepTotal"></small><div><button id="keepPrev">이전</button> <button id="keepNext">다음</button></div></div></section>
 <details class="rtInfo"><summary>유지율과 예상 방어 매출 계산 기준</summary>
 <p>사업자 화면에 개선 제안이 표시된 날은 제외합니다. 안내 전 7일과 각 점검일 직전 7일을 한국 시간으로 비교합니다. 같은 고객의 여러 안내 중 선택 시점까지 완료된 최신 안내를 우선합니다.</p>
 <p>유지율은 점검 구간에 사업자 활동이나 고객 상담이 있었던 비율입니다. 안내 당시 유료 고객은 점검 시점에도 유료여야 합니다. 활동 미확인은 해지를 의미하지 않습니다.</p>
 <p>상담량은 2건 이상이면서 20% 이상 증가하면 회복으로 봅니다. 품질은 두 구간 모두 질문 10건 이상이고 정책 근거 부족률이 5%p 이상 낮아지면 개선으로 봅니다.</p>
 <p>월 방어 추정액은 이용을 유지하고 한 가지 이상 회복한 유료 고객의 안내·점검 당시 월 기본료 중 낮은 금액을 더합니다. 미설정 요금은 예시 요금을 사용합니다. 실제 결제액이나 안내의 순효과를 보여주는 지표는 아닙니다.</p></details>`
 function draw(){
  const group=new Map(),q=$('keepQuery').value.trim().toLowerCase(),tier=$('keepTier').value
  for(const row of rows){
   if(!row.shop.toLowerCase().includes(q)||tier&&row.paid!==(tier==='paid'))continue
   const old=group.get(row.uid)
   if(!old||(!old.checks[step].result&&row.checks[step].result))group.set(row.uid,row)
  }
  const list=[...group.values()],done=list.map(row=>row.checks[step].result).filter(Boolean)
  const count=k=>done.filter(r=>r[k]).length
  const quality=done.filter(r=>r.quality!==null).length
  const stats=[['고객 유지율',pct(count('kept'),done.length),count('kept')+' / '+done.length+'곳'],
    ['상담량 회복',count('volumeUp')+'곳','점검 '+done.length+'곳'],
    ['품질 개선',count('qualityUp')+'곳','비교 가능 '+quality+'곳'],
    ['예상 방어 매출',done.length?won(done.reduce((s,r)=>s+r.protected,0)):'—','월 기본료 · 유료 '+done.filter(r=>r.protected>0).length+'곳']]
  $('keepStats').innerHTML=stats.map(([name,v,n])=>`<div>${name}<strong>${v}</strong><small>${n}</small></div>`).join('')
  $('keepBase').textContent=step+'일 기준 · 점검 완료 '+done.length+'곳 · 관찰 중 '+(list.length-done.length)+'곳'
  panel.querySelectorAll('[data-step]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.step===step))
  $('keepRows').innerHTML=list.slice(offset,offset+10).map(r=>recoveryLine(r,step)).join('')||'<p>해당 안내 이력이 없습니다. 사업자가 홈에서 개선 제안을 확인하면 추적이 시작됩니다.</p>'
  $('keepTotal').textContent=list.length?`${offset+1}–${Math.min(list.length,offset+10)} / ${list.length}곳`:'0곳'
  $('keepPrev').disabled=!offset;$('keepNext').disabled=offset+10>=list.length
 }
 panel.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>{step=+b.dataset.step;offset=0;draw()})
 $('keepPrev').onclick=()=>{offset-=10;draw()}
 $('keepNext').onclick=()=>{offset+=10;draw()}
 $('keepQuery').oninput=$('keepTier').onchange=()=>{offset=0;draw()}
 draw()
}
