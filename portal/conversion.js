const stages=['회원가입','정책 등록','상담 테스트','서비스 개통','유료 전환']
const day=t=>t?new Date(t*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul'}):'기록 없음'
const percent=(a,b)=>b?Number((a*100/b).toFixed(1))+'%':'—'
const latest=r=>stages[r.stages.lastIndexOf(true)]
export async function mount(body,state={mode:'all',query:'',sector:'',days:0}){
 const page=document.createElement('section')
 page.id='conversion';page.textContent='체험 현황 집계 중…';body.replaceChildren(page)
 let d
 try{d=await api('conversions')}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 const sectors=[...new Set(d.rows.map(r=>r.sector))].sort()
 page.innerHTML=`<div class="between"><h1>무료 체험 전환 관리</h1><div class="cvTools">
 <select id="cvDays" aria-label="가입 기간">${[0,7,30,90].map(n=>'<option value="'+n+'" '+(state.days===n?'selected':'')+'>'+(n?'최근 '+n+'일 가입':'전체 가입자')+'</option>').join('')}</select>
 <select id="cvSector" aria-label="업종"><option value="">전체 업종</option>${opts(sectors,state.sector)}</select>
 <button id="cvRefresh">새로고침</button></div></div>
 <div id="cvSwitch"><button aria-pressed="true">전환 현황</button><button aria-pressed="false" id="imShow">체험 알림 성과</button><a class="rtLink" href="/leads#retention">이탈 예방 →</a></div>
 <div id="imPanel" hidden></div><div id="cvOverview">
 <small>가입 기간별 현재 현황 · ${day(d.now)} 기준 · 유료 전환은 유료 요금제 배정 기준입니다.</small>
 <div id="cvNumbers"></div><section class="card"><h3>단계별 도달 현황</h3><div id="cvStages"></div><small>각 단계의 기록이 있는 사업자 수와 가입자 대비 비율입니다. 단계를 건너뛰거나 과거 기록이 없는 경우도 있습니다.</small></section>
 <div class="cvPair"><section class="card"><h3>우선 상담 추천</h3><div id="cvTop"></div></section>
 <section class="card"><h3>진행 정체 원인</h3><small>7일 이상 활동이 없는 무료 고객 · 확인 사유 우선</small><div id="cvCauses"></div></section></div>
 <section class="card"><div class="between"><h3 id="cvTitle"></h3><input id="cvQuery" placeholder="상호명 검색" aria-label="상호명 검색" value="${esc(state.query)}"></div><div id="cvRows"></div><div class="cvFoot"></div></section>
 <details><summary>집계 및 추천 기준</summary>
 <p>단계는 누적 도달 기준이며, 상담 테스트에는 음성 리허설도 포함합니다. 기존 계정의 가입일은 추정하지 않아 가입 기간 필터에서 제외합니다. 활동 시각이 없으면 정체로 분류하지 않습니다. 유료 이력이 있으면 무료로 변경해도 추천하지 않습니다.</p>
 <p>개통 중 30점, 테스트 10점, 최근 7일 활동 10점, 이번 달 상담 1~4건 10점 또는 5건 이상 20점, 무료 한도 80% 이상 30점입니다. 개통 중이며 최근 활동한 60점 이상 고객을 추천합니다. 점수는 영업 우선순위입니다.</p>
 <p>정체는 이탈 확정이 아닙니다. 추정 항목은 이용 기록으로 파악한 현재 상태입니다. 담당자가 사유를 확인해 저장하면 추천에서 제외됩니다.</p></details></div>`
 const overview=page.querySelector('#cvOverview'),impact=page.querySelector('#imPanel')
 const tools=page.querySelector('.cvTools')
 for(const tab of page.querySelectorAll('#cvSwitch button'))tab.onclick=()=>{
  const active=tab.id==='imShow'
  overview.hidden=active;impact.hidden=!active;tools.hidden=active
  for(const b of page.querySelectorAll('#cvSwitch button'))b.setAttribute('aria-pressed',String(b===tab))
  if(active&&!impact.childElementCount)impactPanel(impact)
 }
 const el=id=>page.querySelector('#cv'+id)
 let group=[],index=0,reason=''
 function draw(){
  group=d.rows.filter(r=>(!state.sector||r.sector===state.sector)&&(!state.days||r.joined&&r.joined>=d.now-state.days*86400))
  const paid=group.filter(x=>x.stages[4]),top=group.filter(x=>x.recommend),idle=group.filter(x=>x.stalled)
  const stats=[['all','전체 가입',group.length+'곳'],['paid','유료 전환율',percent(paid.length,group.length)],['top','우선 상담',top.length+'곳'],['idle','진행 정체',idle.length+'곳']]
  el('Numbers').innerHTML=stats.map(([k,label,value])=>`<button data-mode="${k}" aria-pressed="${state.mode===k}">${label}<strong>${value}</strong></button>`).join('')
  el('Stages').innerHTML=stages.map((title,i)=>{
   const n=group.filter(r=>r.stages[i]).length
   return `<button data-mode="${i}" aria-pressed="${state.mode===String(i)}">${title}<div><b>${n}곳</b> ${percent(n,group.length)}</div><progress max="${group.length||1}" value="${n}"></progress></button>`
  }).join('')
  el('Top').innerHTML=top.slice(0,3).map(r=>`<button class="cvLine" data-uid="${r.uid}"><span>${esc(r.shop)}<small>${esc(r.action)} · 상담 ${r.usage[0]}건</small></span><b>${r.score}점 ›</b></button>`).join('')||'<p>추천 기준을 충족한 고객이 없습니다.</p>'
  const counts=new Map()
  for(const r of idle){const key=cause(r);counts.set(key,(counts.get(key)||0)+1)}
  el('Causes').innerHTML=[...counts].sort((a,b)=>b[1]-a[1]).map(([k,n])=>`<button class="cvLine" data-reason="${esc(k)}">${esc(k)}<b>${n}곳 ›</b></button>`).join('')||'<p>정체된 고객이 없습니다.</p>'
  list()
 }
 function cause(r){return r.reason?'확인 · '+r.reason:'추정 · '+r.issue}
 function list(){
  const mode=state.mode
  const rows=group.filter(r=>(mode==='all'||(mode==='paid'?r.stages[4]:mode==='idle'?r.stalled:mode==='top'?r.recommend:r.stages[+mode]))&&(!reason||reason===cause(r))&&r.shop.toLowerCase().includes(state.query.trim().toLowerCase()))
  const title=({all:'전체',paid:'유료 전환',top:'우선 상담',idle:'진행 정체'})[mode]||stages[+mode]
  el('Title').textContent=(reason||title)+' · '+rows.length+'곳'
  el('Rows').innerHTML=rows.slice(index,index+10).map(r=>`<div class="cvRow"><div><b>${esc(r.shop)}</b><small>#${r.uid} · ${esc(r.sector)} · ${r.tier}</small></div>
  <div>${latest(r)}<small>${r.idle===null?'활동 기록 없음':r.idle===0?'24시간 내 활동':r.idle+'일 전 활동'}</small></div>
  <div>${esc(r.reason?'확인 · '+r.reason:r.issue)}<small>${esc(r.action)}</small></div>
  <button data-uid="${r.uid}">${r.recommend?r.score+'점 · ':''}상세</button></div>`).join('')||'<p>해당 고객이 없습니다.</p>'
  page.querySelector('.cvFoot').innerHTML=`<button data-mode="all">필터 초기화</button><button data-step="-10" ${index?'':'disabled'}>이전</button>${Math.floor(index/10)+1} / ${Math.max(1,Math.ceil(rows.length/10))}<button data-step="10" ${index+10>=rows.length?'disabled':''}>다음</button>`
 }
 function detail(r){
  show(r.shop+' · 체험 현황',`<form class="stack tight" id="cvForm"><small>가입 ${day(r.joined)} · 마지막 활동 ${day(r.last)}</small>
   <b>${r.stages.map((v,i)=>v?stages[i]:'').filter(Boolean).join(' → ')}</b>
   <p>이번 달 상담 ${r.usage[0]}건 · 음성 과금 ${r.usage[1]}분 · AI 응답 ${r.usage[2]}회</p>
   ${r.score===null?'':`<div class="guide">우선순위 ${r.score}점 · ${esc(r.signals.join(' / ')||'이용 신호 없음')}</div>`}
   <b>${esc(r.issue)} · ${esc(r.action)}</b>
   <label>고객에게 확인한 중단 사유<select name="reason"><option value="">미확인 · 추천 대상 재검토</option>${opts(d.reasons.slice(1),r.reason)}</select></label>
   <small>고객이 직접 밝힌 사유만 등록하세요. 상담 기록과 요금제는 변경되지 않습니다.</small>${submit('사유 저장')}</form>`)
  form('cvForm',async v=>{await api('conversions',{uid:r.uid,changed:r.changed,reason:v.reason});modal.close();mount(body,state)})
 }
 el('Query').oninput=e=>{state.query=e.target.value;index=0;list()}
 el('Refresh').onclick=()=>mount(body,state)
 el('Sector').onchange=el('Days').onchange=()=>{state.days=+el('Days').value;state.sector=el('Sector').value;index=0;reason='';draw()}
 page.onclick=e=>{
  const b=e.target.closest('button')
  if(!b)return
  const v=b.dataset
  if(v.uid)return detail(d.rows.find(x=>x.uid===+v.uid))
  if(v.step){index+=Number(v.step);return list()}
  if(v.mode||v.reason){
   if(b.closest('.cvFoot')){state.days=0;state.sector='';el('Days').value='0';el('Sector').value=''}
   state.mode=v.mode||'idle';reason=v.reason||'';state.query=el('Query').value='';index=0;draw()
   el('Title').scrollIntoView({block:'nearest'})
  }
 }
 draw()
}

const measures=['재접속률','정책 등록률','서비스 개통률','유료 전환율']
function optimizationPanel(plans,selected){
 const rows=Object.values(plans).filter(r=>!selected||r.label===selected)
 function split(axis,name){
  const best=axis.best
  const data=Object.entries(axis.samples).map(([label,[wins,n]])=>esc(label)+' '+wins+'/'+n).join(' · ')
  return `<div><small>${name}</small><b>${best?esc(best)+' 80%':'균등 50 : 50'}</b><small>${data||'기본 안내 표본 수집 중'}</small></div>`
 }
 return `<section class="card optSummary"><div class="between"><h3>유료 전환 자동 최적화</h3><small>최근 90일 · 다음 발송 목표 비중</small></div>
 ${rows.length?rows.map(r=>`<div class="optRow"><strong>${esc(r.label)}</strong>
 ${split(r.copy,'안내 문구')}${split(r.time,'발송 시간')}
 <div><small>맞춤 재안내</small><b>${r.recovery}곳</b></div></div>`).join(''):'<p>기본형과 대안형, 두 시간대를 각각 50%씩 배정합니다. 유료 전환율 차이가 확인되면 우수 후보의 비중을 80%로 높입니다.</p>'}
 <details><summary>자동 배정과 재안내 기준</summary>
 <p>상단 조회 기간과 지표에 관계없이 최근 90일 발송 중 7일 관찰을 마친 사업자의 최신 안내를 사용합니다. 숫자는 유료 전환 수 / 분석 대상 수입니다. 문구와 시간을 따로 비교해 각 후보가 10곳 이상이고 95% 신뢰구간이 겹치지 않으면 우수 후보에 80%, 다른 후보에 20%를 배정합니다. 차이가 사라지면 균등 배정합니다.</p>
 <p>7일 이상 같은 단계에 머물고 진전이 없으면 홈과 다음 수신 동의 알림에서 작은 실행 과제를 제안합니다. 추가 발송은 없습니다. 맞춤 재안내는 기본형과 대안형 비교에서 제외합니다.</p></details></section>`
}

function impactPanel(box){
 let days=30,metric=0,selected='',version=0
 async function loadReport(){
  const v=++version
  box.innerHTML='<small>발송 결과 집계 중…</small>'
  try{
   const d=await api('trial-impact?days='+days)
   if(v!==version||!box.isConnected)return
   if(!d.groups.some(g=>g.label===selected))selected=''
   box.innerHTML=`<section class="card">
    <div class="between"><h3>안내 발송 후 7일 성과</h3><div class="cvTools">
    <select aria-label="안내 단계" id="imAction"><option value="">전체 단계</option>${d.groups.map(g=>`<option ${g.label===selected?'selected':''} value="${esc(g.label)}">${esc(g.label)} · ${g.size}곳</option>`).join('')}</select>
    <select aria-label="발송 기간" id="imPeriod">${[30,60,90].map(n=>`<option value="${n}" ${days===n?'selected':''}>최근 ${n}일 발송</option>`).join('')}</select>
    <button id="imRefresh">새로고침</button></div></div>
    <small>전체 발송 접수 ${d.total}건 · 7일 관찰 중 ${d.pending}건 · 분석 완료 ${d.size}곳</small>
    <div id="imMetrics"></div><small>지표를 선택하면 해당 성과를 기준으로 문구와 발송 시간을 비교합니다.</small></section>
    <div id="imStrategy"></div><div id="imAnalysis"></div>
    <details><summary>집계와 추천 기준</summary>
    <p>추적을 시작한 뒤 발송이 접수된 안내만 집계합니다. 실제 열람 여부는 확인할 수 없습니다. 같은 미접속 기간의 두 채널은 1건으로 묶고, 사업자별로 7일 관찰이 끝난 가장 최근 안내를 사용합니다.</p>
    <p>재접속은 사업자 화면 방문입니다. 정책 등록과 개통은 발송 전 이미 완료한 사업자를 제외합니다. 유료 전환은 유료 요금제 배정 기준입니다.</p>
    <p>사업자별로 문구와 시간대(한국 시간)를 나누어 발송합니다. 같은 안내 단계에서 각 후보가 10곳 이상이고 95% 윌슨 신뢰구간이 겹치지 않을 때만 추천합니다. 관찰된 차이로 인과관계를 확정할 수 없습니다.</p></details>`
   box.querySelector('#imPeriod').onchange=e=>{days=+e.target.value;loadReport()}
   box.querySelector('#imRefresh').onclick=loadReport
   box.querySelector('#imAction').onchange=e=>{selected=e.target.value;draw()}
   function draw(){
    const list=d.groups.filter(g=>!selected||g.label===selected)
    box.querySelector('#imStrategy').innerHTML=optimizationPanel(d.optimization,selected)
    const stats=selected?list[0].metrics:d.metrics
    const metrics=box.querySelector('#imMetrics')
    metrics.innerHTML=stats.map(([hits,n],i)=>`<button aria-pressed="${metric===i}" data-metric="${i}">${measures[i]}<strong>${percent(hits,n)}</strong><small>${n?hits+' / '+n+'곳':'대상 없음'}</small></button>`).join('')
    metrics.onclick=e=>{const b=e.target.closest('button');if(b){metric=+b.dataset.metric;draw();metrics.children[metric].focus()}}
    box.querySelector('#imAnalysis').innerHTML=list.map(g=>`<section class="card">
      <div class="between"><h3>${esc(g.label)} 안내 <small>· ${g.size}곳</small></h3><b>${measures[metric]} 기준</b></div>
      <div class="imPair">${compare('안내 문구',g.copy)}${compare('발송 시간 · 한국',g.time)}</div></section>`).join('')||
      `<section class="card"><h3>${d.pending?'7일간 이용 변화를 관찰하고 있습니다':'아직 분석할 안내가 없습니다'}</h3><p>체험 알림을 신청한 사업자에게 안내가 발송되면 7일 후부터 추천을 확인할 수 있습니다.</p></section>`
   }
   draw()
  }catch(e){if(v===version)box.textContent=e.message}
 }
 function compare(title,{options,winners}){
  const pick=winners[metric]
  const waiting=options.length<2||options.some(o=>o.metrics[metric][1]<10)
  return `<div><b>${title}</b><small>${pick!=null?'추천 후보 확인':waiting?'표본 수집 중':'뚜렷한 차이 없음'}</small>
   ${options.map(({label,metrics},i)=>{
    const [hits,n]=metrics[metric]
    return `<div class="imRow ${pick===i?'imBest':''}"><span>${pick===i?'<em>추천</em> ':''}${esc(label)}</span><b>${percent(hits,n)}</b>
      <progress value="${hits}" max="${n||1}"></progress><small>${hits} / ${n}곳</small></div>`
   }).join('')}</div>`
 }
 loadReport()
}
