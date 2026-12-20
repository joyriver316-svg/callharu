(()=>{
'use strict'
const $=id=>document.getElementById(id)
const offline=window.DIAGNOSIS_REPORT
const params=new URLSearchParams(location.search)
const names={rational:'합리형',benefit:'혜택 추구형',proof:'근거 확인형',upset:'불만 표출형',human:'담당자 요청형',other:'유형 미확인'}
const sorted=(rows,key)=>[...rows].sort((a,b)=>String(a[key]).localeCompare(String(b[key])))
const metricNames={policy:'정책 준수',satisfied:'고객 만족',solved:'자체 해결',transfer:'적정 이관 안내'}
const phaseText=x=>x.phase==='after'?'학습 후':'학습 전'
const roundText=x=>x.prior?'재문의':'신규'
const pct=v=>v==null?'—':Number(v.toFixed(1))+'%'
const ms=v=>v==null?'—':Math.round(v).toLocaleString('ko-KR')+' ms'
const mean=a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:null
function rate(rows,key){
 const values=rows.map(r=>key==='weak'?r.needs.length>0:r[key]).filter(v=>typeof v==='boolean')
 const count=values.filter(Boolean).length
 return {n:values.length,count,value:values.length?100*count/values.length:null,text:values.length?count+'/'+values.length:'—'}
}
function group(rows,key){
 const out=new Map()
 for(const r of rows){
  const name=key(r)
  if(!out.has(name))out.set(name,[])
  out.get(name).push(r)
 }
 return out
}
function rank(rows,values){
 const counts=new Map()
 for(const row of rows)for(const name of new Set(values(row))){
  if(!counts.has(name))counts.set(name,[])
  counts.get(name).push(row)
 }
 return [...counts].sort((a,b)=>b[1].length-a[1].length)
}
function el(tag,text,cls){
 const n=document.createElement(tag)
 if(text!=null)n.textContent=text
 if(cls)n.className=cls
 return n
}
function button(label,handler){
 const b=el('button',label);b.type='button';b.onclick=handler;return b
}
function link(label,url){
 const a=el('a',label);a.href=url;return a
}
function line(...nodes){
 const div=el('div',null,'line');div.append(...nodes);return div
}
function bar(value,cls=''){
 const t=el('div',null,'track'),f=el('span',null,'fill '+cls)
 f.style.width=Math.max(0,Math.min(100,value||0))+'%';t.append(f);return t
}
let directory=[],data,serial=0,mode=params.get('source')==='tests'?'tests':null
const isTest=()=>mode==='tests'
function activePid(){return Number($('project').value)||directory.find(x=>x.company===$('enterprise').value)?.id}
function ordered(rows){return sorted(rows,'created').reverse()}
function getDetails(row){
 if(!isTest())return row.signals
 const audits=[]
 if(row.policy===false)audits.push('정책 근거 점검')
 if(row.transfer===false&&!row.needs.includes('연결 한계'))audits.push('이관 안내 누락')
 if(row.quality!=null&&row.quality<100)audits.push('문맥 오류 의심')
 return [...new Set([...row.needs,...audits])]
}
function causes(row){
 const s=new Set(row.signals)
 if(row.transfer===false)s.add('이관 안내 누락')
 if(row.policy===false)s.add('정책 근거 점검')
 if(row.quality!=null&&row.quality<100)s.add('문맥 오류 의심')
 if(row.topics.some(t=>!row.p.found[t]&&t!=='담당자 연결'))s.add('적용 문구 미확인')
 if(row.needs?.includes('근거 위치'))s.add('근거 위치 안내 부족')
 if(row.needs?.some(t=>t.includes('공감')))s.add('공감 표현 부족')
 if(s.size===0&&row.needs?.length)s.add('요청 조건 미충족')
 return s.size?[...s]:['원인 추가 검토']
}
function detail(title,rows){
 $('drillTitle').textContent=title+' · '+rows.length+'건'
 const body=$('drillBody');body.replaceChildren()
 const items=ordered(rows)
 if(!offline&&items[0]?.phase&&new Set(items.map(x=>x.p.id)).size===1&&new Set(items.map(x=>x.persona)).size===1){
  const r=items[0]
  body.append(link(names[r.persona]+' 다시 시험하기 ↗','/?project='+r.p.id+'&persona='+r.persona+'#personaBox'))
 }
 let n=0
 function more(){
  const next=Math.min(n+30,items.length)
  for(;n<next;n++){
   const r=items[n],a=el('article')
   a.append(el('div',r.p.label+' · v'+r.revision+' · '+r.created,'sub'))
   if(r.phase){
    a.append(line(el('b',names[r.persona]+' · '+r.cycle+'회차 · '+roundText(r)+' · '+phaseText(r)),
     el('span',r.satisfied?'해결 수용':'담당자 요청','pill '+(r.satisfied?'good':'warn'))))
    a.append(el('p','시험 환경　'+(r.source==='isolated'?'격리 음성 시험':'화면 실행')+'　·　응답 '+ms(mean(r.gaps))+'　·　문맥 '+(r.quality??'—')+'점'))
    a.append(el('p',Object.entries(metricNames).map(([k,label])=>label+' '+(r[k]==null?'—':r[k]?'충족':'미충족')).join('　')))
    a.append(el('p','보완　'+(getDetails(r).join(' · ')||'없음')+'　/　반영　'+(r.used.join(' · ')||'없음')))
   }else{
    a.append(line(el('b','C-'+r.id+' · '+r.state),link('통화 이력 열기 ↗','/calls?project='+r.p.id+'&call='+r.id)))
   }
   if(r.signals.includes('음성 인식 확인'))a.append(el('p','음성 인식 차이 의심 · 주요 용어나 약관명이 인식문에 남지 않았습니다.','warn'))
   if(r.topics.length)a.append(el('p','관련 문의　'+r.topics.join(' · ')))
   if(r.phase?!r.satisfied:!r.closed)a.append(el('p','원인 후보　'+causes(r).join(' · '),'warn'))
   body.append(a)
  }
  if(n<items.length){const btn=button('더 보기',()=>{btn.remove();more()});body.append(btn)}
 }
 more();$('drill').showModal();body.scrollTop=0
}
function card(title,value,foot,change,good){
 const box=el('div',null,'card'),v=line(el('strong',value))
 if(change)v.append(el('span',change,'pill '+(good==null?'':good?'good':'warn')))
 box.append(el('h3',title),v,el('small',foot));$('kpis').append(box)
}
function kpis(a,b,unresolved){
 $('kpis').replaceChildren()
 if(!isTest()){
  const counts=group(b,r=>r.state)
  const count=s=>counts.get(s)?.length||0
  card('고객 상담',b.length+'건','선택 기간에 접수된 통화')
  card('미처리 상담',unresolved.length+'건','확인 필요 '+count('확인 필요')+' · 처리 중 '+count('처리 중'))
  card('담당자 처리 완료',count('처리 완료')+'건','현재 처리 상태 기준')
  card('AI 안내 완료',count('AI 안내 완료')+'건','고객 수용 여부는 별도 확인')
  return
 }
 for(const key of ['solved','satisfied','policy','transfer']){
  const x=rate(a,key),y=rate(b,key)
  const delta=x.value==null||y.value==null?null:y.value-x.value
  const change=delta==null?'':delta===0?'동일':(delta>0?'+':'')+Number(delta.toFixed(1))+'%p'
  card(metricNames[key]+(key==='policy'||key==='transfer'?'율':'률'),pct(y.value),'전 '+pct(x.value)+' ('+x.text+')　후 '+y.text,change,delta?delta>0:null)
 }
}
function matrix(a,b){
 const lab=isTest(),table=$('matrix')
 $('listTitle').textContent=lab?'유형별 재훈련 결과':'고객 요청 유형별 처리 현황'
 $('listNote').textContent=lab?'학습 전 → 후 · 유형을 눌러 상세 보기':'발화 기반 추정 · 유형별 상세 보기'
 const head=el('thead'),body=el('tbody'),tr=el('tr')
 for(const h of lab?['고객 유형','보완 항목','자체 해결률','응답 간격','남은 보완점']:['요청 유형','전체','미처리','미처리율','주요 원인'])tr.append(el('th',h))
 head.append(tr);table.replaceChildren(head,body)
 const groups=Object.entries(names).map(([key,label])=>{
  const subset=rows=>rows.filter(r=>r.persona===key)
  const before=subset(a),after=subset(b)
  const pending=after.filter(r=>!r.closed)
  return {label,before,after,pending,weight:lab?after.flatMap(getDetails).length:pending.length}
 }).filter(g=>g.after.length).sort((x,y)=>y.weight-x.weight)
 for(const {label,before,after,pending} of groups){
  const tr=el('tr'),td=el('td')
  td.append(button(label,()=>detail(label,[...before,...after])))
  tr.append(td)
  const paired=fn=>fn(before)+' → '+fn(after)
  const count=rows=>rows.flatMap(getDetails).length
  const values=lab?[paired(count),paired(rows=>pct(rate(rows,'solved').value)),paired(rows=>ms(mean(rows.flatMap(r=>r.gaps))))]:
    [after.length+'건',pending.length+'건',pct(100*pending.length/after.length)]
  for(const v of values)tr.append(el('td',v))
  const issues=lab?rank(after,getDetails):rank(pending,causes)
  const last=el('td')
  last.append(el('span',issues[0]?.[0]||'없음','pill '+(issues.length?'warn':'good')))
  if(issues.length>1)last.append(' +'+(issues.length-1))
  tr.append(last);body.append(tr)
 }
 const summary=$('breakdown')
 summary.replaceChildren()
 if(lab){
  const gap=rows=>ms(mean(rows.flatMap(r=>r.gaps)))
  const quality=rows=>{const v=mean(rows.map(r=>r.quality).filter(Number.isFinite));return v==null?'—':Number(v.toFixed(1))+'점'}
  summary.append('평균 간격 '+gap(a)+' → '+gap(b)+'　·　문맥 '+quality(a)+' → '+quality(b)+'　·　보완 '+a.flatMap(getDetails).length+' → '+b.flatMap(getDetails).length+'건')
  const suspected=rows=>rows.filter(r=>r.signals.includes('음성 인식 확인'))
  const check=suspected([...a,...b])
  if(check.length)summary.append(button('음성 인식 확인 '+suspected(a).length+' → '+suspected(b).length+'통',()=>detail('음성 인식 확인',check)))
 }else summary.textContent='직접 상담 요청과 해결 실패는 별도로 해석하세요. 상담 이력에서 조치 내용을 확인할 수 있습니다.'
}
function trend(a,b){
 const lab=isTest(),key=$('trendMetric').value
 $('trendMetric').hidden=$('legend').hidden=!lab
 $('trendTitle').textContent=lab?'회차별 개선 추이':'접수일별 미처리율'
 const groups=[...group(sorted([...a,...b],'created'),r=>lab?r.series+':'+r.cycle:r.created.slice(0,10)).values()].slice(-8)
 const box=el('div',null,'bars')
 for(const rows of groups){
  const item=el('div'),r=rows[0],date=r.created.slice(5,10).replace('-','.')
  if(lab){
   const at=phase=>rate(rows.filter(x=>x.phase===phase),key)
   const x=at('before'),y=at('after')
   const label=date+' '+r.created.slice(11,16)+' · '+r.cycle+'회차'
   const value=el('b',pct(x.value)+' → '+pct(y.value))
   const tracks=el('div',null,'double')
   tracks.append(bar(x.value,'before'),bar(y.value,'after'))
   item.append(line(el('span',label),value),tracks,el('small','전 '+x.text+'　후 '+y.text+' · '+(r.source==='isolated'?'격리 시험':'화면 실행')))
  }else{
   const unresolved=rows.filter(r=>!r.closed)
   const v=100*unresolved.length/rows.length
   item.append(line(el('span',date),el('b',pct(v)+' · '+unresolved.length+'/'+rows.length)),bar(v,'after'))
  }
  box.append(item)
 }
 $('trend').replaceChildren(box)
 $('trendNote').textContent=lab?'최근 최대 8회 · '+(key==='weak'?'낮을수록 좋습니다.':'평가 대상 수를 함께 확인하세요.'):'통화가 있는 최근 8일 · 현재 처리 상태 기준'
}
function unresolvedList(rows){
 $('causeNote').textContent=(isTest()?'미수용 ':'미처리 ')+rows.length+'건'
 $('causeHelp').textContent=rows.length?'한 통화에 원인이 여러 개일 수 있습니다. 항목을 눌러 근거를 확인하세요.':''
 const area=$('causes');area.replaceChildren()
 for(const [label,items] of rank(rows,causes)){
  const b=button('',()=>detail(label,items))
  b.append(line(el('span',label),el('b',items.length+'건')),bar(100*items.length/rows.length))
  area.append(b)
 }
 if(!rows.length)area.append(el('div','미해결 상담이 없습니다.','blank'))
}
function recommendations(rows){
 const list=$('recommendations');list.replaceChildren()
 const suggestions=[]
 for(const p of data.projects){
  const subset=rows.filter(r=>r.p===p)
  for(const [key,items] of rank(subset,r=>r.topics)){
   const found=p.found[key]
   suggestions.push({p,key,found,items})
  }
 }
 suggestions.sort((a,b)=>Number(!!a.found)-Number(!!b.found)||b.items.length-a.items.length)
 $('rank').textContent=(isTest()?($('causePhase').value==='before'?'학습 전 · ':'학습 후 · '):'')+'추가 검토 '+suggestions.filter(s=>!s.found).length+' · 기존 점검 '+suggestions.filter(s=>s.found).length
 for(const [i,s] of suggestions.entries()){
  const d=el('details'),title=el('summary')
  d.open=i===0
  title.append(s.key,el('span',s.found?'기존 점검':'추가 검토','pill '+(s.found?'':'warn')),el('small',s.items.length+'건'))
  const grounds=s.found?'관련 문구가 있습니다. 문서 #'+s.found+'의 적용 범위와 상담 권한을 확인하세요.':'적용 중인 조항에서 관련 조건을 찾지 못했습니다.'
  const text=data.advice[s.key]
  const row=el('div',null,'tools')
  const copy=button('검토 항목 복사',async()=>{
   try{await navigator.clipboard.writeText(s.key+' 검토 항목\n'+text);copy.textContent='복사됨'}
   catch{copy.textContent='위 문구를 선택해 복사하세요'}
  })
  row.append(button('관련 상담 '+s.items.length+'건',()=>detail(s.key,s.items)),copy)
  if(!offline)row.append(link('정책 관리 ↗','/policies?project='+s.p.id),link('AI 정책 설계 ↗','/policies?project='+s.p.id+'&designer='+encodeURIComponent(s.key)))
  d.append(title,el('p',s.p.label+' · '+grounds),el('div',text,'note'),row)
  list.append(d)
 }
 if(!suggestions.length)list.append(el('div',rows.length?'추천할 정책 주제가 분명하지 않습니다. 원인별 상담을 검토하세요.':'현재 보완 추천이 없습니다.','blank'))
}
function empty(title,text,label,href){
 $('emptyTitle').textContent=title;$('emptyText').textContent=text
 $('emptyLink').hidden=!href;$('emptyLink').textContent=label||'';if(href)$('emptyLink').href=href
 $('content').hidden=true;$('empty').hidden=false
}
function render(){
 if(!data)return
 const total=key=>data.projects.flatMap(p=>p[key].map(r=>({...r,p})))
 const calls=total('calls'),tests=total('tests')
 if(mode==null)mode=calls.length?'calls':'tests'
 const lab=isTest()
 for(const [id,label,n] of [['calls','고객 상담',calls.length],['tests','모의 시험',tests.length]]){
  $(id).textContent=label+' '+n+'통';$(id).setAttribute('aria-pressed',String(mode===id))
 }
 const rows=lab?tests.filter(r=>(!$('origin').value||r.source===$('origin').value)
  &&(!$('round').value||String(r.prior)===$('round').value)&&(!$('persona').value||r.persona===$('persona').value)):calls
 $('training').href='/?project='+activePid()+($('persona').value&&lab?'&persona='+$('persona').value:'')+'#personaBox'
 const a=rows.filter(r=>r.phase==='before'),b=lab?rows.filter(r=>r.phase==='after'):rows
 $('causePhase').hidden=!lab
 const issues=(lab&&$('causePhase').value==='before'?a:b).filter(r=>!(lab?r.satisfied:r.closed))
 $('testFilters').hidden=!lab
 $('info').hidden=$('rules').hidden=false
 const skipped=data.projects.reduce((s,p)=>s+p.skipped,0)
 const parts=[data.projects.length===1?data.projects[0].label+' · v'+data.projects[0].revision:data.projects[0].company+' · '+data.projects.length+'개 프로젝트']
 if(lab){
  parts.push('비교 '+a.length+'쌍')
  const external=rows.filter(r=>r.source==='isolated').length
  if(external)parts.push('격리 시험 '+external+'통 포함')
  if(skipped)parts.push('짝 미완성 '+skipped+'통 제외')
  if(rows.some(r=>r.revision!==r.p.revision))parts.push('이전 정책 버전 포함')
 }else parts.push('고객 통화 이력 기준')
 $('scope').textContent=parts.join(' · ')
 if(!rows.length){
  const txt=lab?(tests.length?'필터 조건을 바꿔 주세요.':'AI 엔진 비교에서 취약점 자동 재훈련을 켜고 시험을 완료하세요.'):'미처리 원인은 고객 통화가 등록되면 표시됩니다. 모의 시험은 별도로 집계합니다.'
  empty(lab?'조건에 맞는 모의 시험이 없습니다.':'이 기간에 등록된 고객 상담이 없습니다.',txt,lab?'유형별 시험 열기':'고객 통화 이력',offline?null:lab?$('training').href:'/calls?project='+activePid())
  return
 }
 $('empty').hidden=true;$('content').hidden=false
 kpis(a,b,issues);matrix(a,b);trend(a,b);unresolvedList(issues);recommendations(issues)
}
async function get(url){
 const resp=await fetch(url,{cache:'no-store'})
 if(resp.status===401)throw Error('로그인이 필요합니다.')
 if(resp.status===403)throw Error('담당 프로젝트 권한을 확인하세요.')
 if(!resp.ok)throw Error('진단 데이터를 불러오지 못했습니다.')
 return resp.json()
}
function failure(e){
 data=null
 $('status').textContent=''
 $('info').hidden=$('rules').hidden=$('filters').hidden=true
 empty(e.message,'시스템 관리자 또는 프로젝트 담당자 계정으로 접속하세요.','상담 AI 관리로 이동','/policies')
}
async function load(){
 const ticket=++serial
 if($('drill').open)$('drill').close()
 $('refresh').disabled=true
 $('info').hidden=$('content').hidden=$('empty').hidden=$('rules').hidden=true
 data=null
 $('status').textContent='진단 집계 중…'
 const pid=activePid(),all=!$('project').value
 $('policies').href=all?'/policies':'/policies?project='+pid
 $('training').hidden=all
 $('training').href='/?project='+pid+'#personaBox'
 try{
  const result=await get('/project-options/'+pid+'/diagnosis?days='+$('period').value+'&company='+all)
  if(ticket!==serial)return
  data=result
  const notices=[]
  if(data.projects.some(p=>p.limited))notices.push('프로젝트별 최근 2,000통까지 집계했습니다.')
  if(data.projects.some(p=>p.archiveError))notices.push('격리 시험 파일을 읽지 못했습니다.')
  $('status').textContent=notices.join(' ')
  render()
 }catch(e){if(ticket===serial)failure(e)}
 finally{if(ticket===serial)$('refresh').disabled=false}
}
function projects(id){
 const choices=directory.filter(p=>p.company===$('enterprise').value)
 $('project').replaceChildren(...choices.map(p=>new Option((p.projectName||p.category)+' · '+p.id,p.id)))
 if(choices.length>1)$('project').prepend(new Option('전체 프로젝트',''))
 $('project').value=choices.find(p=>p.id===id)?.id??(choices.length>1?'':choices[0].id)
}
async function init(){
 for(const [id,name] of Object.entries(names))if(id!=='other')$('persona').append(new Option(name,id))
 $('closeDrill').onclick=()=>$('drill').close()
 for(const id of ['origin','persona','round','trendMetric','causePhase'])$(id).onchange=render
 for(const id of ['calls','tests'])$(id).onclick=()=>{mode=id;render()}
 if(offline){
  data=offline;mode='tests'
  $('filters').hidden=false
  for(const id of ['selectors','calls','links','origin'])$(id).hidden=true
  $('subtitle').textContent='가을여행사 · 국내여행 문의 · 격리 음성 시험'
  render();return
 }
 $('refresh').onclick=$('period').onchange=$('project').onchange=load
 $('enterprise').onchange=()=>{projects();load()}
 try{
  directory=await get('/project-customer-options')
  const requested=Number(params.get('project'))
  const selected=requested?directory.find(x=>x.id===requested):directory[0]
  if(requested&&!selected){empty('프로젝트를 열 수 없습니다.','선택한 프로젝트의 담당 권한을 확인하세요.','내 프로젝트 보기','/diagnosis');return}
  if(!selected){empty('진단할 프로젝트가 없습니다.','상담 AI 관리에서 프로젝트를 등록하거나 담당자 권한을 확인하세요.','상담 AI 관리','/policies');return}
  for(const name of new Set(directory.map(p=>p.company)))$('enterprise').append(new Option(name,name))
  $('enterprise').value=selected.company;projects(requested)
  $('filters').hidden=false
  await load()
 }catch(e){failure(e)}
 window.addEventListener('storage',e=>{if(e.key==='cg-session-event')location.reload()})
}
init()
})()
