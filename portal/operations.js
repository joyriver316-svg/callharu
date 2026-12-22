const num=n=>n.toLocaleString('ko-KR')
const won=n=>num(n)+'원'
const clock=t=>new Date(t*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
function waiting(seconds){
 const min=Math.floor(seconds/60)
 return min<1?'방금 접수':min<60?min+'분 대기':min<1440?Math.floor(min/60)+'시간 대기':Math.floor(min/1440)+'일 대기'
}
export function mount(body){
 const page=document.createElement('section')
 page.className='ops'
 body.replaceChildren(page)
 page.innerHTML=`<div class="between opsHead"><h2>오늘의 상담</h2><div><small id="opsTime" role="status">집계 중…</small><button data-view="성과 분석">성과 분석 →</button><button id="opsReload">새로고침</button></div></div>
 <div id="opsCards"></div>
 <div class="opsGrid"><div class="card"><div class="between"><h3>시간대별 상담</h3><small>한국 시간</small></div><div id="opsGraph"></div>
 <div class="between opsSub"><h3>예상 절감 시간</h3><button id="opsEdit" disabled>계산 기준 설정</button></div><div id="opsCost"></div></div>
 <div class="card"><div class="between"><h3>답변이 필요한 문의</h3><button data-view="개통 관리">전체 보기 →</button></div>
 <small>최근 30일 · 오래 기다린 순서로 최대 5건</small><div id="opsQueue"></div></div></div>
 <details><summary>집계 기준과 보관 기간</summary>
 <p>한국 시간 자정부터 고객 상담 창에서 접수한 대화만 집계합니다. 같은 창의 후속 질문은 30분 이내에 한 건으로 묶고, 해결 확인이나 담당자 접수 후에는 새 상담으로 셉니다. 리허설과 홈 테스트는 제외합니다.</p>
 <p>AI 자체 해결률은 오늘 전체 상담 중 고객이 직접 해결을 확인한 비율입니다. 부재중 안내와 확인 전 답변은 해결 건수에 포함하지 않습니다. 미처리는 최근 30일간 담당자에게 접수된 미답변 문의입니다.</p>
 <p>기능 도입 전 AI 답변은 소급 집계하지 않습니다. 절감액은 확인된 해결 건을 사람이 대신 처리했을 때의 추정 인건비이며 운영비는 차감하지 않습니다.</p></details>`
 const reload=$('opsReload'),time=$('opsTime'),edit=$('opsEdit'),queue=$('opsQueue')
 let data,seq=0,timer
 function render(d){
  data=d
  const c=d.counts
  const card=(label,value,hint,tone='')=>`<div class="card ${tone}"><span>${label}</span><strong>${value}</strong><small>${hint}</small></div>`
  $('opsCards').innerHTML=card('오늘 상담',num(d.total)+'건','음성 포함 '+d.voice+'건 · 질문 '+d.turns+'회','blue')
   +card('AI 자체 해결률',d.rate===null?'—':d.rate+'%','고객 확인 '+c.resolved+'건','green')
   +card('담당자 연결 요청',num(d.transfers)+'건','오늘 접수 중 '+d.replied+'건 답변')
   +card('미처리 고객 문의',num(d.pending)+'건','최근 30일',d.pending?'orange':'')
   +card('예상 인건비 절감액',won(d.saved),'오늘 · '+c.resolved+'건 기준','saving')
  const max=Math.max(1,...d.hours)
  $('opsGraph').innerHTML=`<div class="opsChart" aria-label="시간별 상담 건수">${d.hours.map((n,i)=>`<div title="${i}시 · ${n}건" aria-label="${i}시 ${n}건"><i style="height:${n?Math.max(6,n*82/max):2}%" class="${n?'active':''}">${n?'<b>'+n+'</b>':''}</i><span>${i%4===0?i+'시':''}</span></div>`).join('')}</div>
  <small>AI 답변 후 확인 대기 ${c.ai}건 · 답변 보류 ${c.review}건 · 부재중 안내만 ${c.away}건</small>`
  $('opsCost').innerHTML=`<strong>${num(c.resolved*d.minutes)}분</strong><small>해결 ${c.resolved}건 × ${d.minutes}분 · 시급 ${won(d.wage)}</small>`
  const html=d.queue.map(r=>`<div class="opsItem"><div><small>${esc(r.reason)} · ${waiting(d.now-r.created)}</small><p>${esc(r.question)}</p></div><button data-answer="${r.id}">답변</button></div>`).join('')||'<p class="opsEmpty">기다리는 고객이 없습니다.</p>'
  if(queue.dataset.key!==html){queue.innerHTML=html;queue.dataset.key=html}
  edit.disabled=false
  time.textContent=clock(d.now)+' · 5초마다 갱신'
 }
 function next(){
  clearTimeout(timer)
  if(page.isConnected)timer=setTimeout(refresh,5000)
 }
 async function refresh(){
  if(!page.isConnected)return
  const id=++seq
  reload.disabled=true
  try{
   const d=await api('operations')
   if(id===seq&&page.isConnected)render(d)
  }catch(e){
   if(e.status===401){page.textContent=e.message;return}
   time.textContent='갱신 실패 · 다시 시도 중'
  }finally{reload.disabled=false}
  next()
 }
 reload.onclick=refresh
 edit.onclick=()=>{
  show('절감액 계산 기준',`<form class="stack" id="opsForm"><p>실제 상담 인력의 평균 비용과 시간을 입력하세요. 기본값은 시급 15,000원, 건당 5분입니다.</p>
  <label>시간당 인건비 (원)<input required type="number" name="wage" min="0" max="1000000" value="${data.wage}"></label>
  <label>평균 상담 시간 (분)<input required type="number" name="minutes" min="1" max="180" value="${data.minutes}"></label>
  ${submit('저장하고 다시 계산')}</form>`)
  form('opsForm',async values=>{
   const d=await api('operations',{wage:Number(values.wage),minutes:Number(values.minutes)})
   modal.close()
   if(page.isConnected){seq++;render(d);next()}
  })
 }
 queue.onclick=e=>{
  const row=data.queue.find(r=>r.id===Number(e.target.dataset.answer))
  if(!row)return
  show('담당자 답변',`<form class="stack" id="opsForm"><small>${clock(row.created)} · ${esc(row.reason)}</small>
  <p>${esc(row.question)}</p><label>고객 상담 창으로 보낼 답변<textarea rows="3" name="reply" required maxlength="300"></textarea></label>${submit('답변 보내기')}</form>`)
  form('opsForm',async values=>{
   await api('service',{action:'reply',id:row.id,reply:values.reply})
   modal.close();toast('답변을 보냈습니다.');refresh()
  })
 }
 refresh()
}
