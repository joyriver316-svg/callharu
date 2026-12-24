import {quickReplies} from './store_industry.js'
const num=n=>n.toLocaleString('ko-KR')
const won=n=>num(n)+'원'
const clock=t=>new Date(t*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
const span=m=>m<60?m+'분':Math.floor(m/60)+'시간'+(m%60?' '+m%60+'분':'')
function waiting(seconds){
 const min=Math.floor(seconds/60)
 return min<1?'방금 접수':min<60?min+'분 대기':min<1440?Math.floor(min/60)+'시간 대기':Math.floor(min/1440)+'일 대기'
}
export function mount(body){
 const page=document.createElement('section')
 page.className='rp ops'
 body.replaceChildren(page)
 page.innerHTML=`<header class="rpHero"><div><h2 id="opsTitle">오늘 상담을 집계하고 있습니다</h2><small id="opsTime" role="status"></small></div><button id="opsReload">새로고침</button></header>
 <div id="opsCards" class="rpKpis three"></div>
 <div class="rpPair"><section class="rpCard"><div class="between"><h3>답변을 기다리는 손님</h3><button data-view="고객 문의함">고객 요청 보기</button></div><div id="opsQueue"></div></section>
 <section class="rpCard"><h3>시간대별 상담</h3><div id="opsGraph"></div></section></div>
 <details class="rpNote"><summary>어떻게 세나요?</summary>
 <p>한국 시간 자정부터 손님 상담 창에 들어온 대화만 셉니다. 30분 안에 이어진 질문은 한 건입니다. 전화 테스트와 리허설은 빠집니다.</p>
 <p>AI 해결은 손님이 직접 해결됐다고 누른 상담입니다. 아낀 인건비는 해결된 상담을 사람이 받았을 때의 추정 비용이며, 서비스 이용료는 빼지 않았습니다. 기다리는 손님은 최근 30일 기준입니다.</p></details>`
 const reload=$('opsReload'),time=$('opsTime'),queue=$('opsQueue')
 let data,seq=0,timer
 function render(d){
  data=d
  const c=d.counts
  const card=(label,value,hint)=>`<div class="rpCard"><span>${label}</span><strong>${value}</strong><small>${hint}</small></div>`
  $('opsTitle').innerHTML=d.total?`오늘 상담 ${num(d.total)}건 중 <em>${num(c.resolved)}건</em>을 AI가 해결했습니다`:'오늘은 아직 들어온 상담이 없습니다'
  $('opsCards').innerHTML=card('AI 해결률',d.rate===null?'—':d.rate+'%',c.ai?'손님 확인을 기다리는 상담 '+c.ai+'건':'손님이 해결됐다고 답한 비율')
   +card('직원에게 넘긴 상담',num(d.transfers)+'건','그중 '+d.replied+'건 답변 완료')
   +card('아낀 인건비',won(d.saved),`상담 ${span(c.resolved*d.minutes)} 분량 <button id="opsEdit">계산 기준</button>`)
  const max=Math.max(...d.hours),peak=d.hours.indexOf(max)
  // Show working hours only, widened when calls came in outside them.
  const used=d.hours.flatMap((n,i)=>n?[i]:[]),from=Math.min(8,...used),to=Math.max(20,...used)
  const graph=max?`<div class="rpBars" role="group" aria-label="시간별 상담 건수">${d.hours.slice(from,to+1).map((n,k)=>{
   const i=k+from
   return `<div tabindex="0" class="${i===peak?'peak':''}" aria-label="${i}시 ${n}건" data-tip="${i}시 · ${n}건"><i style="height:${n*100/max}%">${i===peak?'<b>'+n+'</b>':''}</i><small>${k%3===0?i+'시':''}</small></div>`
  }).join('')}</div><p>${peak}시에 가장 많았습니다.</p>`:'<p class="rpEmpty">상담이 들어오면 시간대별로 표시됩니다.</p>'
  if($('opsGraph').dataset.key!==graph){$('opsGraph').innerHTML=graph;$('opsGraph').dataset.key=graph}
  const html=d.queue.map(r=>`<div class="rpRow"><div><b>${esc(r.question)}</b><small>${esc(r.reason)} · ${waiting(d.now-r.created)}</small></div><button data-answer="${r.id}">답변</button></div>`).join('')
   +(d.pending>d.queue.length?`<p>외 ${d.pending-d.queue.length}건은 고객 요청에 있습니다.</p>`:'')||'<p class="rpEmpty">기다리는 손님이 없습니다.</p>'
  if(queue.dataset.key!==html){queue.innerHTML=html;queue.dataset.key=html}
  time.textContent=clock(d.now)+' 기준 · 자동으로 갱신됩니다'
  $('opsEdit').onclick=edit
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
 function edit(){
  show('절감액 계산 기준',`<form class="stack" id="opsForm"><p>실제 상담 인력의 평균 비용과 시간을 입력하세요. 기본값은 시급 15,000원, 한 건에 5분입니다.</p>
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
  <p>${esc(row.question)}</p><div class="suChips rpQuick">${quickReplies(me.profile.sector).map(t=>`<button type="button">${esc(t)}</button>`).join('')}</div><label>고객 상담 창으로 보낼 답변<textarea rows="3" name="reply" required maxlength="300"></textarea></label>${submit('답변 보내기')}</form>`)
  $('opsForm').querySelectorAll('.rpQuick button').forEach(b=>b.onclick=()=>{$('opsForm').elements.reply.value=b.textContent;$('opsForm').elements.reply.focus()})
  form('opsForm',async values=>{
   await api('service',{action:'reply',id:row.id,reply:values.reply})
   modal.close();toast('답변을 보냈습니다.');refresh()
  })
 }
 refresh()
}
