const channels={all:'전체',owner:'직접 등록',web:'웹 AI 상담',phone:'수신 전화'}
const percent=(a,b)=>b?Number((100*a/b).toFixed(1))+'%':'—'
const duration=s=>s==null?'—':s<60?s+'초':s<3600?Math.floor(s/60)+'분':Math.floor(s/3600)+'시간 '+Math.floor(s%3600/60)+'분'
const dateAt=(start,i)=>new Date(Date.parse(start)+i*86400000).toISOString().slice(5,10).replace('-','/')

// The example is local to this view. It never creates bookings or sends messages.
function example(days){
 const channels={}
 for(const [key,n] of Object.entries({owner:1,web:2,phone:3,all:6})){
  const daily=Array.from({length:days},(_,i)=>n*[1,2,2,1,3,4,2][i%7])
  const requests=daily.reduce((a,b)=>a+b,0)
  const declined=n, pending=n, cancelled=n
  channels[key]={daily,requests,confirmed:requests-declined-pending,declined,pending,cancelled,
   completed:days*n,noShow:n,manual:0,processed:requests-pending,median:240,p90:1500,
   messages:{accepted:0,simulated:requests-n*3,failed:0,unknown:0,waiting:n,skipped:n}}
 }
 return channels
}

function view(data,source){
 const row=data.channels[source]
 const {requests,confirmed,completed,noShow,median,p90,daily,messages}=row
 const peak=Math.max(1,...daily)
 const stat=(label,value,note)=>`<div><span>${label}</span><strong>${value}</strong><small>${note}</small></div>`
 const bars=daily.map((count,i)=>{
  const date=dateAt(data.start,i)
  const tick=i===0||i===daily.length-1||((i+1)%Math.ceil(daily.length/4)===0 && i<daily.length-3)
  return `<div title="${date} · ${count}건" aria-label="${date} 접수 ${count}건">
    <i style="height:${100*count/peak}%">${count&&(daily.length<=14||i===daily.indexOf(peak))?`<b>${count}</b>`:''}</i>
    <small>${tick?date:''}</small></div>`
 }).join('')
 return `<div class="sr-kpis">
  ${stat('신규 접수',requests+'건','현재 승인 대기 '+row.pending+'건')}
  ${stat('확정률',percent(confirmed,requests),'확정 이력 '+confirmed+'건')}
  ${stat('첫 처리 중앙값',duration(median),'90백분위 '+duration(p90))}
  ${stat('노쇼율',percent(noShow,completed+noShow),'완료 '+completed+'건 · 노쇼 '+noShow+'건')}
 </div>
 <div class="sr-grid">
  <section><h3>일별 접수 <small>${channels[source]}</small></h3>
   ${requests?`<div class="sr-chart">${bars}</div>`:'<p class="sr-empty">이 기간에 접수된 예약이 없습니다.</p>'}
   <small>취소 ${row.cancelled}건 · 거절 ${row.declined}건 · 첫 처리 집계 ${row.processed}건</small>
  </section>
  <section><h3>접수 경로 비교 <small>전체 경로</small></h3>
   <table><thead><tr><th>경로</th><th>접수</th><th>확정률</th><th>노쇼율</th></tr></thead><tbody>
    ${['owner','web','phone'].map(k=>{
     const v=data.channels[k]
     return `<tr class="${source===k?'sr-current':''}"><th>${channels[k]}</th><td>${v.requests}건</td><td>${percent(v.confirmed,v.requests)}</td><td>${percent(v.noShow,v.completed+v.noShow)}</td></tr>`
    }).join('')}
   </tbody></table>
  </section>
 </div>
 <section><h3>고객 문자 <small>${channels[source]}</small></h3>
  <div class="sr-sms">${Object.entries({accepted:'발송 접수',simulated:'모의 완료',waiting:'처리 중',failed:'실패',unknown:'결과 미확인',skipped:'제외'}).map(([k,v])=>
   `<span>${v} <b>${messages[k]}건</b></span>`).join('')}</div>
  <small>해당 기간 접수 예약의 문자 내역입니다. 발송 접수는 휴대전화 수신 여부를 보장하지 않습니다.</small>
 </section>
 <details><summary>집계 기준 · 한국 시간</summary>
  <p>Answerly에 접수된 건만 집계하며 네이버 전체 예약은 포함하지 않습니다. 이 경로의 네이버 수동 확인 방식 접수는 ${row.manual}건입니다.</p>
  <p>확정률은 접수 중 한 번이라도 확정된 비율로, 확정 후 취소도 포함합니다. 첫 처리는 확정·거절·변경·취소 중 첫 조치까지 걸린 시간입니다. 자동 확정은 0초, 미처리는 제외합니다. 90백분위는 처리 건의 90% 이상이 해당 시간 안에 처리됐다는 뜻입니다.</p>
  <p>노쇼율은 기간 내 방문 예정이었던 예약 중 방문 완료와 노쇼를 합한 건수에서 노쇼가 차지하는 비율입니다. 집계 대상이 없으면 —로 표시합니다.</p>
 </details>`
}

export function mountReport(root,get,local){
 if(!document.getElementById('sr-style')){
  const style=document.createElement('link')
  style.id='sr-style';style.rel='stylesheet';style.href='/portal/store_report.css'
  document.head.append(style)
 }
 root.innerHTML=`<div class="sr-tools"><div>
  <select aria-label="집계 기간">${[7,14,30].map(d=>`<option value="${d}" ${d===14?'selected':''}>최근 ${d}일</option>`).join('')}</select>
  <select aria-label="접수 경로">${Object.entries(channels).map(([key,v])=>`<option value="${key}">${v}</option>`).join('')}</select>
 </div><div>${local?'<button data-sample aria-pressed="false">예시 보기</button>':''}<button data-reload>새로고침</button></div></div>
 <div class="sr-body" aria-live="polite"></div>`
 const [period,source]=root.querySelectorAll('select')
 const demo=root.querySelector('[data-sample]'), body=root.querySelector('.sr-body')
 let data, version=0, sample=false
 function draw(){
  if(!data)return
  body.innerHTML=`<div class="sr-range">${data.start} ~ ${data.end} · ${sample?'예시 데이터 · 저장되지 않음':'Answerly 접수 기준'}</div>`+
    view(sample?{...data,channels:example(Number(period.value))}:data,source.value)
 }
 async function load(){
  const seq=++version
  data=null
  body.textContent='예약 리포트를 불러오는 중…'
  try{
   const result=await get('report?days='+period.value)
   if(!root.isConnected||seq!==version)return
   data=result
   draw()
  }catch(e){if(seq===version)body.textContent='리포트를 불러오지 못했습니다. 새로고침해 주세요.'}
 }
 if(demo)demo.onclick=()=>{
  sample=!sample
  demo.textContent=sample?'예시 닫기':'예시 보기'
  demo.setAttribute('aria-pressed',String(sample))
  draw()
 }
 root.oninput=e=>e.stopPropagation()
 period.onchange=load
 source.onchange=draw
 root.querySelector('[data-reload]').onclick=load
 load()
}
