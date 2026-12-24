const n=x=>x.toLocaleString('ko-KR')
const pct=(solved,total)=>total?Number((100*solved/total).toFixed(1))+'%':'—'
const ranges={day:'최근 14일',week:'최근 12주',month:'최근 12개월'}
// Owner wording for the cause names stored by the server.
export const reasons={'정책 근거 부족':'등록된 답이 없음','고객의 직접 요청':'손님이 직원을 원함','불만·항의':'불만 접수','승인·권한 제한':'사장님 결정이 필요함','운영시간 외':'상담 시간이 아님'}
// Missing answers are about a topic; the other causes share one setting, so name the reason first.
export const issue=x=>x.cause==='정책 근거 부족'||!reasons[x.cause]?`<b>${esc(x.topic)}</b><small>${esc(reasons[x.cause]||x.cause)} · ${n(x.count)}회</small>`:`<b>${reasons[x.cause]}</b><small>${esc(x.topic)} 문의에서 ${n(x.count)}회</small>`
export const bars=(rows,empty)=>{
 const top=Math.max(1,...rows.map(r=>r.count))
 return rows.length?`<ol class="rpRank">${rows.map(r=>`<li><span>${esc(r.name)}</span><b>${n(r.count)}회</b><i style="width:${r.count*100/top}%"></i></li>`).join('')}</ol>`:`<p class="rpEmpty">${empty}</p>`
}
export const causeBars=causes=>bars(causes.map(([k,count])=>({name:reasons[k]||k,count})),'AI가 놓친 상담이 없습니다.')
const missing=x=>x.cause==='정책 근거 부족'&&typeof localLibrary!=='undefined'&&localLibrary
export function mount(body){
 const page=document.createElement('section')
 page.className='rp pf'
 body.replaceChildren(page)
 page.innerHTML=`<header class="rpHero"><div><h2 id="pfTitle">상담 기록을 모으고 있습니다</h2><small role="status"></small></div>
 <div class="rpTools"><div class="pfTabs" role="group" aria-label="기간"><button data-unit="day">일별</button><button data-unit="week">주별</button><button data-unit="month">월별</button></div><button id="monthlyOpen">월간 리포트</button></div></header>
 <div class="rpMain"></div>
 <details class="rpNote"><summary>어떻게 세나요?</summary>
 <p>한국 시간으로 오늘까지 셉니다. 30분 안에 이어진 대화는 한 건이며, 해결 확인이나 직원 접수 뒤에는 새 상담으로 셉니다.</p>
 <p>AI 해결은 손님이 해결됐다고 답한 상담만 셉니다. 아낀 인건비는 지금 정한 시급과 상담 시간으로 계산한 추정치이며, 서비스 이용료는 빼지 않았습니다.</p>
 <p>많이 물어본 내용은 질문 속 단어로 분류한 대표 질문입니다. 나중에 해결된 상담도 처음 넘긴 이유는 그대로 남습니다.</p>
 <p>상담 원문은 30일, 하루 합계는 최대 400일 보관합니다. 기록이 없는 기간은 0으로 표시합니다.</p></details>`
 let seq=0
 const main=page.querySelector('.rpMain'),status=page.querySelector('[role=status]'),title=page.querySelector('#pfTitle')
 function paint(data,unit){
  const {trend,month,faq,causes,actions}=data
  const sum=k=>trend.reduce((a,b)=>a+b[k],0)
  const total=sum('total'),solved=sum('solved'),max=Math.max(1,...trend.map(x=>x.total))
  const name=x=>unit==='month'?Number(x.label.slice(-2))+'월':x.label+(unit==='week'?' 주':'')
  const detail=x=>`${name(x)} · 상담 ${n(x.total)}건 · AI 해결 ${n(x.solved)}건`
  title.innerHTML=total?`${ranges[unit]} 상담 ${n(total)}건 중 <em>${n(solved)}건</em>을 AI가 해결했습니다`:`${ranges[unit]} 동안 들어온 상담이 없습니다`
  const card=(label,value,hint)=>`<div class="rpCard"><span>${label}</span><strong>${value}</strong><small>${hint}</small></div>`
  const todo=actions.map((x,i)=>`<div class="rpRow"><div>${issue(x)}<p>${esc(x.advice)}</p></div>${missing(x)?`<button class="primary" data-teach="${i}">답변 등록하기</button>`:`<button data-view="${x.tab}">${x.tab==='개통 관리'?'상담 설정 보기':'규정 보기'}</button>`}</div>`).join('')
  main.innerHTML=`<div class="rpKpis three">${card('AI 해결률',pct(solved,total),'손님 확인을 기다리는 상담 '+n(sum('unknown'))+'건')}
   ${card('직원이 필요했던 상담',n(total-solved-sum('unknown'))+'건','넘기거나 답하지 못한 상담')}
   ${card('이번 달 아낀 인건비',n(month.saved)+'원',`해결 ${n(month.solved)}건 × ${month.minutes}분 · 시급 ${n(month.wage)}원`)}</div>
  <section class="rpCard"><div class="between"><h3>상담 추이</h3><small class="rpKey"><i></i>전체 <i class="solved"></i>AI 해결</small></div>
   <div class="pfChart">${trend.map((x,i)=>`<button type="button" data-point="${i}" aria-label="${detail(x)}" data-tip="${detail(x)}"><span style="height:${x.total*100/max}%"><em style="height:${x.total?x.solved*100/x.total:0}%"></em></span><small>${unit==='month'?name(x):x.label}</small></button>`).join('')}</div>
   <p class="pfPoint" aria-live="polite"></p>
   <details><summary>표로 보기</summary><div class="pfTable"><b>기간</b><b>상담</b><b>AI 해결률</b><b>아낀 인건비</b>
   ${[...trend].reverse().map(x=>`<span>${name(x)}</span><span>${n(x.total)}건</span><span>${pct(x.solved,x.total)}</span><span>${n(x.saved)}원</span>`).join('')}</div></details></section>
  <div class="rpPair"><section class="rpCard"><h3>${esc(me.profile.sector)} 손님이 많이 물어본 내용</h3>${bars(faq.map(f=>({name:f.question,count:f.count})),'아직 모인 질문이 없습니다.')}</section>
  <section class="rpCard"><h3>AI가 해결하지 못한 이유</h3>${causeBars(causes)}</section></div>
  <section class="rpCard"><h3>이렇게 고치면 좋아집니다</h3>${todo||'<p class="rpEmpty">지금은 고칠 내용이 없습니다.</p>'}</section>`
  const points=main.querySelectorAll('[data-point]')
  points.forEach((button,i)=>button.onclick=()=>{
   points.forEach(b=>b.setAttribute('aria-pressed',String(b===button)))
   main.querySelector('.pfPoint').textContent=detail(trend[i])
  })
  points[points.length-1].click()
  main.querySelectorAll('[data-teach]').forEach(b=>b.onclick=()=>{
   const x=actions[b.dataset.teach]
   const question=faq.find(f=>f.topic===x.topic)?.question||x.topic+' 안내해 주세요.'
   business('상담 자료',{imported:{title:'',entries:[{question}]}})
  })
 }
 async function load(unit){
  const id=++seq
  page.querySelectorAll('[data-unit]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.unit===unit)))
  status.textContent='집계 중…'
  try{
   const d=await api('performance?period='+unit)
   if(!page.isConnected||seq!==id)return
   paint(d,unit)
   status.textContent=new Date(d.now*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})+' 기준'+(unit==='week'?' · 월요일 시작':'')
  }catch(e){if(seq===id){title.textContent='상담 성과를 불러오지 못했습니다';status.textContent=e.message;main.replaceChildren()}}
 }
 page.querySelectorAll('[data-unit]').forEach(b=>b.onclick=()=>load(b.dataset.unit))
 const open=page.querySelector('#monthlyOpen')
 open.onclick=async()=>{try{const m=await import('/portal/monthly.js');if(page.isConnected)m.mount(page)}catch(e){toast(e.message)}}
 if(location.hash.startsWith('#monthly'))open.click()
 else load('day')
}
