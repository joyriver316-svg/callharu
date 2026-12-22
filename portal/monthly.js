const format=x=>x.toLocaleString('ko-KR')
const channels={email:'이메일',kakao:'카카오톡'}
const rate=x=>x==null?'—':x+'%'
export async function mount(page,period=location.hash.match(/^#monthly\/(\d{4}-\d{2})$/)?.[1]||''){
 page.innerHTML='<p>월간 실적 집계 중…</p>'
 let d
 try{d=await api('monthly?period='+encodeURIComponent(period))}catch(e){page.textContent=e.message;return}
 if(!page.isConnected)return
 const {current:m,previous:b,settings:s,months,change}=d
 const partial=months[0]===d.period
 const status=Object.keys(channels).filter(k=>s[k]).map(k=>channels[k]).join(' · ')||'수신 꺼짐'
 const metric=(title,value,sub)=>`<div><small>${title}</small><strong>${value}</strong><small>${sub}</small></div>`
 page.innerHTML=`<section class="mr">
  <div class="between"><h2>월간 경영 리포트</h2><div class="mrTools"><select id="mrPeriod" aria-label="리포트 월">${months.map((v,i)=>'<option '+(v===d.period?'selected':'')+' value="'+v+'">'+v+(i?'':' · 진행 중')+'</option>').join('')}</select><button id="mrSend">수신 설정</button><button data-view="성과 분석">추이 보기</button></div></div>
  <small>매월 1일 오전 9시 · 한국 시간 · ${status} ${d.offline?' · 로컬 전용 환경에서는 발송 중지':''} ${partial?' · 이번 달 누적과 지난달 전체 비교':''}</small>
  <div class="mrMetrics">
   ${metric('상담 건수',format(m.total)+'건','전월 '+format(b.total)+'건')}
   ${metric('AI 자체 해결률',rate(m.rate),change==null?'전월 비교 자료 부족':'전월 '+rate(b.rate)+' · '+(change>0?'+':'')+change+'%p')}
   ${metric('불만 접수',m.complaints+'회','전월 '+b.complaints+'회')}
   ${d.profit?metric(d.profit.actual?'인건비 절감 · 직접 입력':'예상 인건비 절감',won(d.profit.labor),d.priorProfit&&d.priorProfit.actual===d.profit.actual?'전월 '+won(d.priorProfit.labor):'아래 수익성 분석 기준'):metric('예상 인건비 절감',format(m.saved)+'원','전월 '+format(b.saved)+'원')}
  </div>
  ${profitability(d)}
  <div class="pfPair"><div class="card"><h3>불만 접수 주제</h3>
   ${d.complaints.map(x=>`<div class="pfFaq"><div>${esc(x.topic)}</div><b>${x.count}회</b></div>`).join('')||'<p>기록된 불만 접수가 없습니다.</p>'}</div>
   <div class="card"><h3>담당자 확인이 필요했던 이유</h3>${d.causes.map(([name,count])=>`<div class="pfFaq"><div>${esc(name)}</div><b>${count}회</b></div>`).join('')||'<p>보류·이관 내역이 없습니다.</p>'}</div></div>
  ${coach(d.coach)}
  <div class="card"><h3>보완할 정책과 운영 설정</h3>
   ${d.actions.map((a,i)=>`<div class="pfAction"><div><b>${esc(a.topic)}</b> <small>${esc(a.cause)} · ${a.count}회</small><p>${esc(a.advice)}</p></div>
    ${a.tab==='상담 규정'&&a.topic!=='기타'?'<button class="primary" data-draft="'+i+'">효과 시뮬레이션</button>':'<button data-view="'+a.tab+'">'+a.tab+' →</button>'}</div>`).join('')||'<p>보완 항목이 없습니다. 진행 중인 달도 선택할 수 있습니다.</p>'}</div>
  <small>상담 품질은 고객이 해결을 확인한 ${m.solved}건을 전체 상담으로 나눈 비율입니다. 불만은 불만 접수로 분류된 질문만 셉니다. ${d.profit?'':'절감액은 현재 시급 '+format(m.wage)+'원과 건당 '+m.minutes+'분을 적용한 추정치입니다.'}</small>
  <details><summary>월간 발송 이력</summary>${d.runs.map(r=>`<p>${esc(r.period)} · ${channels[r.kind.slice(6)]} · ${esc(r.state)} · ${esc(r.detail)}</p>`).join('')||'<p>아직 발송 이력이 없습니다.</p>'}</details></section>`
 ownerTitle('월간 경영 리포트 · '+d.period)
 const address='/app#monthly/'+d.period
 if(location.hash.startsWith('#monthly'))history.replaceState(null,'',address)
 else history.pushState(null,'',address)
 $('costEdit').onclick=()=>editCosts(d,()=>mount(page,d.period))
 $('ccReload').onclick=()=>mount(page,d.period)
 $('mrPeriod').onchange=e=>mount(page,e.target.value)
 $('mrSend').onclick=()=>configure(s,()=>mount(page,d.period),d.offline)
 page.querySelectorAll('[data-draft]').forEach(btn=>btn.onclick=async()=>{
  const {topic}=d.actions[+btn.dataset.draft]
  const payload={period:d.period,revision:d.revision,topic}
  btn.disabled=true;btn.textContent='문구 작성 중…'
  try{
   const r=await api('monthly/policy',{...payload,action:'draft'})
   if(!btn.isConnected)return
   show(esc(topic)+' · 개선 문구 검토',`<form id="mrEdit" class="stack tight">
    <small>기존 상담 규정</small><p>${esc(d.rules[topic]||'새 규정으로 추가됩니다.')}</p>
    <label>${r.ai?'AI 추천':'기본 제안'} · 직접 수정 가능<textarea name="text" required maxlength="160" rows="3">${esc(r.text)}</textarea></label>
    ${r.text===d.rules[topic]?'<small>160자 이내로 줄여 반영하세요. '+esc(r.extra)+'</small>':''}
    <div class="ccAssume"><label>근거 부족 상담의 해결 가정<select name="share"><option value="25">25%</option><option value="50" selected>50%</option><option value="75">75%</option><option value="100">100%</option></select></label><button type="button" id="ccPreview">예상 효과 계산</button></div>
    <div id="ccResult" role="status"></div>
    <small>문서 원문은 유지됩니다. 적용 시 기존 개통 검증이 해제되어 고객 상담은 재리허설 전까지 중단됩니다.</small>
    <label class="check"><input type="checkbox" required name="approved">기존 정책과 대조하고 적용을 승인합니다.</label>${submit('상담 규정에 적용')}</form>`)
   preview(payload)
   form('mrEdit',async data=>{
    await api('monthly/policy',{...payload,action:'apply',share:+data.share,approved:!!data.approved,text:data.text})
    await refreshMe()
    show('상담 규정 적용 완료','<p>홈에서 변경된 답변을 테스트하고 최종 리허설을 진행하세요.</p><button id="mrHome" class="primary">홈에서 재검증 →</button>')
    $('mrHome').onclick=()=>{modal.close();business('홈')}
    if(page.isConnected)mount(page,d.period)
   })
  }catch(e){toast(e.message)}finally{btn.disabled=false;btn.textContent='효과 시뮬레이션'}
 })
}
export function configure(s,reload,offline){
 show('월간 리포트 수신 설정',`<form id="mrForm" class="stack">
 ${offline?'<strong>로컬 환경에서는 외부 인증과 발송이 중지됩니다.</strong>':''}<small>주간 리포트와 별도로 매월 1일 오전 9시에 지난달 실적을 발송합니다. 수신을 중지하려면 주소를 지우고 저장하세요.</small>
 ${Object.entries(channels).map(([k,name])=>`<div><label>${name}</label><div class="verify"><input name="${k}" aria-label="${name}" value="${esc(s[k])}" placeholder="${k==='email'?'이메일 주소':'휴대폰 번호'}"><button type="button" data-verify="${k}">인증번호 받기</button></div>
 <input name="${k}Code" aria-label="${name} 인증번호" maxlength="6" inputmode="numeric" hidden placeholder="인증번호 6자리 · 10분 이내"></div>`).join('')}
 <small role="status">관리자 발송 설정이 필요하며 알림톡은 요금이 발생할 수 있습니다.</small>${submit('수신 설정 저장')}</form>`)
 const f=$('mrForm')
 for(const btn of f.querySelectorAll('[data-verify]')){
  const k=btn.dataset.verify,code=f.elements[k+'Code'],input=f.elements[k],note=f.querySelector('[role=status]')
  input.oninput=()=>{code.value='';code.hidden=true}
  btn.onclick=async()=>{
   btn.disabled=true
   try{await api('automation/code',{channel:k,[k]:input.value});code.hidden=false;code.focus();note.textContent='인증번호를 입력하고 저장하세요.'}
   catch(e){note.textContent=e.message}finally{btn.disabled=false}
  }
 }
 form('mrForm',async data=>{await api('automation',{...data,monthly:true});modal.close();toast('월간 수신 설정을 저장했습니다.');reload()})
}

const money=x=>x==null?'—':(x>0?'+':'')+format(x)+'원'
const date=t=>new Date(t*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul'})
function comparison(x){
 const f=x.forecast
 return `<div class="ccCompare"><div class="between"><b>${esc(x.topic)}</b><small>${date(x.applied)} 적용 · ${x.closed?'집계 종료':x.started?'30일 집계 중':'서비스 상담 대기'}</small></div>
 <div class="ccGrid">
 <div><small>${f.period} 기준</small><strong>${rate(f.rate)}</strong>${f.solved} / ${f.total}건 해결</div>
 <div><small>예상 해결률</small><strong>${rate(f.expected)}</strong>추가 ${money(f.added)}</div>
 <div><small>적용 후 해결률</small><strong>${rate(x.rate)}</strong>${x.total?x.solved+' / '+x.total+'건 해결':'집계 자료 없음'}</div></div>
 ${x.total?`<p>실적 기준 추정 절감액 <b>${format(x.saved)}원</b> · 기존 해결률 대비 <b>${money(x.added)}</b></p>
 <small>기준 월과 같은 ${f.total}건으로 환산 시 추가 절감 ${money(x.comparable)} · ${date(x.started)}부터 집계${x.total<10?' · 표본 10건 미만':''}</small>`:''}
 <small>근거 부족 ${f.eligible}건 · 해결 가정 ${f.share}% · 건당 ${f.minutes}분 · 시급 ${format(f.wage)}원</small></div>`
}
function coach(rows){
 return `<section class="card ccPanel"><div class="between"><h3>AI 상담 경영 코치</h3><button id="ccReload">새로고침</button></div>
 ${rows.length?comparison(rows[0])+(rows.length>1?'<details><summary>이전 적용 결과</summary>'+rows.slice(1).map(comparison).join('')+'</details>':'')+
 '<small>모든 월의 최근 적용순입니다. 재개 후 해당 버전의 첫 상담부터 최대 30일간 전체 고객 상담을 비교합니다. 표본 수와 문의 구성이 달라질 수 있어 정책만의 효과로 단정할 수 없습니다.</small>':
 '<p>아래 보완 항목에서 <b>효과 시뮬레이션</b>을 선택하세요. 적용 후 이곳에서 예상치와 고객이 확인한 실적을 비교할 수 있습니다.</p>'}</section>`
}
function preview(payload){
 const f=$('mrEdit'),result=$('ccResult'),btn=$('ccPreview'),apply=f.querySelector('[type=submit]')
 let seq=0
 function reset(){
  seq++;apply.disabled=true;f.elements.approved.checked=false
  result.textContent='문구와 가정을 확인한 뒤 예상 효과를 계산하세요.'
 }
 f.elements.text.oninput=f.elements.share.onchange=reset
 reset()
 btn.onclick=async()=>{
  reset()
  const id=seq
  result.textContent='대표 질문으로 답변 확인 중…';btn.disabled=true
  try{
   const x=await api('monthly/policy',{...payload,action:'simulate',share:+f.elements.share.value,text:f.elements.text.value})
   if(seq!==id||!f.isConnected)return
   result.innerHTML=`<div class="ccGrid"><div><small>기존 해결률</small><strong>${rate(x.rate)}</strong></div><div><small>예상 해결률</small><strong>${rate(x.expected)}</strong></div><div><small>추가 절감</small><strong>${money(x.added)}</strong></div></div>
   <small>${x.period} · 전체 ${x.total}건 중 해당 정책 부족 ${x.eligible}건 · 예상 추가 해결 ${x.extra}건</small>
   <p>${esc(x.question)}<br><b>${esc(x.answer)}</b></p>
   <small>${!x.matched?'수정 문구가 직접 답변으로 선택되지 않았거나 추가 확인이 필요해 개선분을 0으로 계산했습니다.':!x.eligible?'집계 대상이 없습니다. 코치 도입 이후 근거 부족으로 끝난 상담만 포함합니다.':'선택한 비율로 해결을 가정한 추정치입니다. 답변의 정확성과 조건은 직접 확인하세요.'} 건당 ${x.minutes}분 · 시급 ${format(x.wage)}원</small>`
   apply.disabled=false
  }catch(e){result.textContent=e.message}finally{btn.disabled=false}
 }
}

const costLabels={model:'AI 모델 사용료',voice:'음성 처리 비용',line:'전화 회선비',subscription:'서비스 이용료'}
const won=v=>format(v)+'원'
const roiLabel=v=>v==null?'산출 불가':format(v)+'%'
function profitability(d){
 const x=d.profit,prev=d.priorProfit
 const head=`<div class="between"><h3>AI 상담 수익성 분석</h3><button id="costEdit" class="${x?'':'primary'}">${x?'비용 수정':'월 비용 입력'}</button></div>`
 if(!x)return `<section class="card pnl">${head}<p>${d.period} 청구액을 입력하면 순절감액과 투자수익률을 계산합니다.</p></section>`
 const label=x.actual?'직접 입력':'상담 기준 추정'
 const diff=prev&&prev.actual===x.actual?'전월 대비 '+money(x.net-prev.net):'인건비 절감 − 총비용'
 const item=(title,value,sub,style='')=>`<div class="${style}"><small>${title}</small><strong>${value}</strong><small>${sub}</small></div>`
 return `<section class="card pnl">${head}
 <div class="pnlNumbers">
 ${item('인건비 절감액',won(x.labor),label)}
 ${item('월 총비용',won(x.total),'청구액 직접 입력')}
 ${item(x.actual?'순절감액':'예상 순절감액',won(x.net),diff,x.net<0?'loss':'gain')}
 ${item('투자수익률 · ROI',roiLabel(x.roi),x.total?'순절감 ÷ 총비용 × 100':'총비용 0원',x.net<0?'loss':'')}
 </div>
 <div class="pnlItems">${Object.entries(costLabels).map(([k,v])=>`<span>${v} <b>${won(x.costs[k])}</b></span>`).join('')}</div>
 ${x.actual?'':`<small>비용 최초 저장 시 기준 · 해결 확인 ${d.current.solved}건 × ${x.minutes}분 × 시급 ${won(x.wage)} ÷ 60</small>`}
 </section>`
}
function editCosts(d,refresh){
 const x=d.profit,wage=x?.wage??d.current.wage,minutes=x?.minutes??d.current.minutes
 const est=Math.round(d.current.solved*minutes*wage/60)
 const field=(name,label,value)=>`<label>${label}<input type="text" inputmode="numeric" autocomplete="off" maxlength="15" name="${name}" placeholder="원" required value="${value??''}"></label>`
 show(d.period+' · 월 비용 입력',`<form class="stack tight" id="costForm">
 <small>선택한 달에 해당하는 청구액을 원 단위로 입력하세요. 무료 항목은 0원, 묶음 요금은 한 항목에만 입력하세요.</small>
 <div class="pnlForm">${Object.entries(costLabels).map(([k,v])=>field(k,v,x?.costs[k])).join('')}</div>
 <label class="check"><input type="checkbox" name="actual" ${x?.actual?'checked':''}>확인된 인건비 절감액 직접 입력</label>
 <div id="costLabor">${field('labor','실제 인건비 절감액',x?.actual?x.labor:'')}</div>
 <small id="estimateNote">해결 확인 ${d.current.solved}건 × ${minutes}분 × 시급 ${won(wage)} ÷ 60 = ${won(est)} 추정</small>
 <div id="costPreview" role="status"></div>${submit('저장하고 분석하기')}</form>`)
 const el=$('costForm'),f=el.elements
 function parse(input){
  const s=input.value.trim()
  return /^(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)$/.test(s)&&s.replaceAll(',','').length<=12?Number(s.replaceAll(',','')):NaN
 }
 function update(){
  const manual=f.actual.checked
  $('costLabor').hidden=f.labor.disabled=!manual
  $('estimateNote').hidden=manual
  const costs=Object.fromEntries(Object.keys(costLabels).map(k=>[k,parse(f[k])]))
  const total=Object.values(costs).reduce((a,b)=>a+b,0),labor=manual?parse(f.labor):est
  const net=labor-total,valid=Number.isFinite(net)
  const roi=total?Math.sign(net)*Math.round(Math.abs(net)*1000/total)/10:null
  $('costPreview').textContent=valid?'총비용 '+won(total)+' · '+(manual?'':'예상 ')+'순절감 '+won(net)+' · ROI '+roiLabel(roi):'모든 금액을 12자리 이내의 정수로 입력하세요.'
  return valid?{...costs,labor:manual?labor:null,revision:x?.revision??0,period:d.period}:null
 }
 el.oninput=update;update()
 form('costForm',async()=>{
  const payload=update()
  if(!payload)throw Error('입력 금액을 확인해 주세요.')
  await api('monthly/costs',payload)
  if(el.isConnected){modal.close();refresh()}
 })
}
