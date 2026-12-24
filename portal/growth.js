const pct=(n,d)=>d?Math.round(100*n/d)+'%':'—'
export async function growth(body,days=7){
 if(!body.isConnected)return
 body.innerHTML='<section id="growth" aria-live="polite">기록을 불러오는 중…</section>'
 const el=body.firstElementChild
 try{
  const [{daily,errors,gaps,pending,total},info]=await Promise.all([api('growth?days='+days),api('automation')])
  if(!el.isConnected)return
  const sum=k=>daily.reduce((a,d)=>a+d[k],0)
  const trials=sum('trials'),hits=sum('correct')
  const card=(label,value,caption)=>`<article><small>${label}</small><b>${value}</b><small>${caption}</small></article>`
  const list=(rows,fill)=>rows.map(x=>`<div class="growthRow"><div><strong>${esc(x.question)}</strong>
   <small>${fill?esc(x.name)+' · '+esc(x.aspect):'당시 '+esc(x.reason)+' '+x.count+'회 · '+(x.active&&x.reason==='답변 추가 필요'&&!gaps.some(g=>g.ref===x.ref)?'현재 답변 등록됨':'당시 보완 후 오류 '+x.remaining+'회')}</small></div>
   ${fill||x.active?`<button data-ref="${esc(x.ref)}" data-fill="${fill}">${fill?'답변 추가':'재검증'}</button>`:''}</div>`).join('')
  const quiet=!trials&&!errors.length&&!total
  el.innerHTML=`<div class="between"><h2>음성 검증</h2><div class="period">
   ${[7,30].map(n=>'<button data-days="'+n+'" aria-pressed="'+(days===n)+'">최근 '+n+'일</button>').join('')}</div></div>
   ${quiet?`<div class="growthQuiet"><h3>아직 음성 검증 기록이 없습니다</h3><p>매장 문서를 올리면 예상 질문을 만들고, 여러 목소리로 물어 AI가 제대로 알아듣는지 확인합니다.</p></div>`:''}
   <div class="growthCards" ${quiet?'hidden':''}>
    ${card('검증 답변 정확도',pct(hits,trials),trials?trials+'건 중 '+hits+'건 일치':'아직 검증 기록이 없어요')}
    ${card('자동 학습',sum('learned')+'건','보완이 적용된 발화')}
    ${card('반복 오류',errors.length+'개','같은 질문·원인 2회 이상')}
    ${card('보완할 정책',total?gaps.length+'개':'—',total?'현재 예상 질문 '+total+'개 기준':'정책 문서 분석 후 표시')}
   </div>
   <section id="growthSchedule"></section>
   <div class="growthGrid ${quiet?'quiet':''}"><section><div class="between"><h3>날짜별 음성 검증</h3><button id="growthTest">${total?'음성 검증 열기':me.profile.sector==='미용실'?'추가 상담 자료 등록':'상담 지식 등록'}</button></div>
    <div class="dayList"><table><thead><tr><th>날짜</th><th>검증</th><th>개선 전 → 후</th><th>학습</th></tr></thead><tbody>
    ${daily.map((d,i)=>`<tr><td>${i?d.day.slice(5).replace('-','/'):'오늘'}</td><td>${d.trials||'—'}</td>
    <td>${d.trials?`<div>${pct(d.initial,d.trials)} → <b>${pct(d.correct,d.trials)}</b></div><progress aria-label="${d.day} 개선 후 정답 수" value="${d.correct}" max="${d.trials}"></progress>`:'—'}</td><td>${d.trials?d.learned:'—'}</td></tr>`).join('')}
    </tbody></table></div>
    <small>${trials?'한국 시간 기준 · 실제 고객 통화는 제외합니다.':'음성 검증을 실행하면 오늘부터 기록이 쌓입니다.'}</small>
   </section><div class="growthIssues">
    <section><h3>보완할 정책 <em>${gaps.length}</em></h3>
    <div id="growthGaps">${list(gaps,true)||'<p>'+(total?'모든 예상 질문에 답변할 수 있어요.':'문서를 등록하고 예상 질문을 만들어 주세요.')+'</p>'}</div>
    ${pending?'<small>분석 대기 문서 '+pending+'건 · 홈에서 분석을 마쳐 주세요.</small>':''}</section>
    <section><h3>반복 오류 <em>${errors.length}</em></h3>
    <div id="growthErrors">${list(errors,false)||'<p>이 기간에 같은 원인으로 반복된 오류가 없습니다.</p>'}</div></section>
   </div></div>
   <details><summary>집계 기준</summary>음성 검증에서 인식한 의도와 정책의 기준 답변이 모두 맞으면 정답입니다. 정확도는 기간 전체 발화를 기준으로 계산합니다. 한 발화에 여러 보완이 적용돼도 학습은 한 건입니다. 반복 오류는 같은 질문의 두 목소리에서 발생한 오류도 포함하며, 이후 정책을 보완해도 당시 기록은 유지됩니다. 보완할 정책은 현재 근거가 부족하거나 상충하는 예상 질문입니다.</details>`
  automation(el,info,days,body)
  el.querySelectorAll('[data-days]').forEach(b=>b.onclick=()=>growth(body,Number(b.dataset.days)))
  el.querySelector('#growthTest').onclick=()=>total?business('상담 테스트',{}):business('상담 지식')
  el.querySelectorAll('[data-ref]').forEach(b=>b.onclick=()=>business('상담 테스트',{ref:b.dataset.ref,fill:b.dataset.fill==='true'}))
 }catch(e){
  el.innerHTML=esc(e.message)+' <button>다시 시도</button>'
  el.querySelector('button').onclick=()=>growth(body,days)
 }
}
function automation(el,info,days,body){
 const {settings:s}=info
 const period=location.hash.match(/^#weekly\/(\d{4}-\d{2}-\d{2})$/)?.[1]||''
 const week=['월','화','수','목','금','토','일']
 const time=n=>String(n).padStart(2,'0')+':00'
 const active=['email','kakao'].filter(k=>s[k])
 const row=el.querySelector('#growthSchedule')
 row.innerHTML=`<div><b>자동 점검 · 주간 리포트</b><small>${s.daily?'매일 '+time(s.hour):'점검 꺼짐'} · ${active.length?'매주 '+week[s.weekday]+' '+time(s.sendhour)+' 발송':'수신 꺼짐'}</small></div>
 <div><button id="reportPreview">리포트 열기</button> <button id="scheduleEdit">설정</button></div>`
 row.querySelector('#reportPreview').onclick=async()=>{
  try{const m=await import('/portal/weekly.js');await m.weekly({...info,period},async()=>{await refreshMe();if(body.isConnected)growth(body,days)})}
  catch(e){toast(e.message)}
 }
 if(period||location.hash==='#weekly'){
  history.replaceState(null,'','/app#growth')
  row.querySelector('#reportPreview').click()
 }
 row.querySelector('#scheduleEdit').onclick=()=>weeklySettings(s,()=>growth(body,days))
}
export function weeklySettings(s,reload=()=>{}){
 const week=['월','화','수','목','금','토','일']
 const time=n=>String(n).padStart(2,'0')+':00'
 const hours=Array.from({length:24},(_,i)=>time(i))
 const select=(name,title,list)=>`<label>${title}<select name="${name}">${list.map((v,i)=>'<option value="'+i+'" '+(s[name]===i?'selected':'')+'>'+v+'</option>').join('')}</select></label>`
  const channel=(k,title,hint)=>`<div><label class="check"><input type="checkbox" data-enable="${k}" ${s[k]?'checked':''}>${title} 받기</label>
   <div id="group-${k}" ${s[k]?'':'hidden'}><div class="verify"><input aria-label="${title} 수신처" name="${k}" placeholder="${hint}" value="${esc(s[k])}"><button data-code="${k}" type="button">인증번호 받기</button></div>
   <input name="${k}Code" aria-label="${title} 인증번호" maxlength="6" inputmode="numeric" placeholder="인증번호 6자리 · 10분 이내" ${s[k]?'hidden':''}></div></div>`
  show('주간 리포트 및 자동 점검 설정',`<form id="autoForm" class="stack tight">
   <div class="autoTimes"><label class="check"><input name="daily" type="checkbox" ${s.daily?'checked':''}>매일 음성 점검</label>${select('hour','점검 시간',hours)}</div>
   <small>한국 시간 기준 · 서버가 켜져 있을 때 하루 최대 3개 질문을 두 가지 음성으로 검증합니다. 오늘 시간이 지났다면 저장 후 점검합니다.</small>
   <div class="autoTimes">${select('weekday','주간 리포트',week.map(d=>'매주 '+d+'요일'))}${select('sendhour','발송 시간',hours)}</div>
   ${channel('email','이메일','이메일 주소')}${channel('kakao','카카오톡','010-0000-0000')}
   <small>인증한 수신처에만 다음 예약부터 발송합니다. 알림톡은 발송 요금이 발생할 수 있습니다. 수신을 해제하고 저장하면 해당 주소가 삭제됩니다.</small>
   <small id="codeNote" role="status"></small>${submit('설정 저장')}</form>`)
  const f=$('autoForm')
  const enabled=k=>f.querySelector('[data-enable="'+k+'"]').checked
  for(const k of ['email','kakao']){
   f.querySelector('[data-enable="'+k+'"]').onchange=()=>$('group-'+k).hidden=!enabled(k)
   f.elements[k].oninput=()=>{f.elements[k+'Code'].hidden=false;f.elements[k+'Code'].value=''}
   f.querySelector('[data-code="'+k+'"]').onclick=async e=>{
    const b=e.currentTarget,note=$('codeNote')
    b.disabled=true;note.textContent='인증번호 발송 중…'
    try{
     await api('automation/code',{channel:k,[k]:f.elements[k].value})
     f.elements[k+'Code'].hidden=false
     note.textContent='발송을 요청했습니다. 인증번호를 입력하고 저장하세요.'
    }catch(err){note.textContent=err.message}finally{b.disabled=false}
   }
  }
  form('autoForm',async d=>{
   for(const k of ['email','kakao']){
    if(!enabled(k))d[k]=''
    else if(!d[k].trim())throw Error('선택한 채널의 수신처를 입력하세요.')
   }
   await api('automation',{...d,daily:!!d.daily,hour:+d.hour,weekday:+d.weekday,sendhour:+d.sendhour})
   modal.close();toast('자동 점검 및 리포트 설정을 저장했습니다.');reload()
  })
}
