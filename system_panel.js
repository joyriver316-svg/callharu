const SystemPanel=(()=>{
 const id=k=>document.getElementById(k)
 const groups={
  status:['시스템 상태','상태 카드의 갱신 주기와 저장 공간 경고 기준을 설정합니다.','상태 점검',{
   refresh:['자동 새로고침',{0:'수동',15:'15초',30:'30초',60:'1분',300:'5분'}],disk:['여유 공간 경고 기준 (%)',1,90]}],
  engine:['AI 엔진','AI 모의 통화의 기본값입니다. 직접 질문과 고객 상담은 로컬 전용입니다. 예외·분쟁은 횟수에 관계없이 자동 전환될 수 있습니다.','로컬 판단 테스트',{
   mode:['기본 상담 방식',{auto:'자동 전환 · 로컬 우선',direct:'내 목소리 · 로컬 전용',hybrid:'하이브리드 · OpenAI'}],
   repeat:['반복 환불·취소 문의 전환 시점',{2:'2회차부터',3:'3회차부터',4:'4회차부터',5:'5회차부터'}]}],
  voice:['음성 및 대화','실시간 통화에 적용합니다. 전화 음성은 걸려 오는 전화의 음성 인식과 합성을 맡을 곳이며, 저장 후 몇 초 안에 다음 응답부터 바뀝니다. 맞장구 구분을 끄면 고객이 말하는 즉시 설명을 멈춥니다. 목표 시간은 응답률 집계 기준입니다. 음성 테스트는 고정 예문 두 개를 합성해 인식합니다.','한국어 음성 테스트',{
   speech:['전화 음성',{naver:'네이버 클로바',local:'서버 설치 모델'}],
   target:['목표 응답 시간 (ms)',300,5000],interval:['음성 분석 간격',{50:'50ms',100:'100ms',150:'150ms',200:'200ms'}],
   backchannel:['프로젝트 마이크 · 맞장구 시 설명 유지'],barge:['고객 AI 끼어들기 기본 허용'],noise:['마이크 소음 억제']}],
  privacy:['개인정보 보호','기업별 보관 기간이 우선합니다. 0일은 녹음을 저장하지 않습니다. 보관 기간을 줄이면 만료 녹음이 삭제됩니다. 대화 기록은 유지됩니다.','마스킹 · 만료 점검',{
   days:['고객 통화 녹음 기본 보관 기간 (일)',0,3650]}],
  cost:['비용 관리','운영 비용 화면의 계산 기본값입니다. 예산 경고는 월 예상액에 표시됩니다. 월 예산은 이 서버가 수집한 API 사용량에 적용합니다. 도달 시 다음 요청부터 로컬로 전환합니다. 0원은 제한 해제입니다.','예상 비용 계산',{
   fx:['환율 (원 / 달러)',1,100000],calls:['월 통화 건수',0,1000000000],minutes:['평균 통화 시간 (분)',1,1440],carrier:['분당 통신료 (원)',0,1000000],
   budget:['월 예산 (원)',0,1000000000000],warn:['예산 경고 기준 (%)',1,100]}]
 }
 let data,timer,section='status',epoch=0
 function result(text,error=false){
  id('sysResult').textContent=text
  id('sysResult').classList.toggle('bad',error)
 }
 const labels={openai:'OpenAI',gemini:'Gemini',claude:'Claude'}
 function cloudRows(group){
  const box=document.createElement('div')
  box.id='sysProviders'
  box.innerHTML='<strong>API 연결 관리</strong> <small>연결 정보는 행별로 저장합니다. Gemini·Claude는 비교에 사용할 100만 토큰당 입력·출력 단가($)도 설정하세요.</small>'
  for(const [k,name] of Object.entries(labels)){
   const row=document.createElement('div')
   row.className='providerLine'
   row.innerHTML='<div><b>'+name+(k==='openai'?' · 기본':'')+'</b><small id="src-'+k+'"></small></div>'+
    '<input id="mod-'+k+'" aria-label="'+name+' 모델 ID" placeholder="모델 ID" maxlength="120" autocomplete="off" '+(k==='openai'?'readonly':'')+'>'+
    '<input id="key-'+k+'" aria-label="'+name+' API 키" type="password" autocomplete="new-password" spellcheck="false" maxlength="1024"><div></div>'
   if(k!=='openai'){
    const rates=document.createElement('div')
    rates.className='sysRates'
    for(const [i,label] of ['입력','출력'].entries()){
     const input=document.createElement('input')
     Object.assign(input,{type:'number',min:0,max:10000,step:'any',placeholder:label+' $',id:'rate-'+k+i})
     input.setAttribute('aria-label',name+' '+label+' 단가')
     rates.append(input)
    }
    row.insertBefore(rates,row.lastElementChild)
   }
   for(const [act,title] of [['test','연결 테스트'],['save','저장'],['remove','삭제']]){
    const b=document.createElement('button')
    b.type='button';b.textContent=title;b.setAttribute('aria-label',name+' '+title)
    b.onclick=()=>connection(k,act)
    b.id='api-'+act+'-'+k
    row.lastElementChild.append(b)
   }
   row.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT')e.preventDefault()})
   box.append(row)
  }
  box.insertAdjacentHTML('beforeend','<small>저장된 키는 Windows 계정으로 암호화됩니다. 테스트는 입력한 키를 우선 사용합니다. 삭제 시 서버 환경 변수가 있으면 다시 사용합니다.</small><div id="apiResult" role="status"></div>')
  group.append(box)
 }
 function showProfile(k,p){
  id('mod-'+k).value=p.model
  if(k!=='openai')for(const i of [0,1])id('rate-'+k+i).value=p.rates?.[i]??''
  const input=id('key-'+k)
  input.value=''
  input.placeholder=p.configured?'키 유지 · 교체 시 입력':'API 키 입력'
  id('src-'+k).textContent=p.source
  id('api-remove-'+k).disabled=p.source!=='암호화 저장'&&(!p.model||k==='openai')
 }
 async function connection(k,action){
  const token=epoch,output=id('apiResult'),p=data.status.providers[k]
  if(action==='remove'&&!confirm(labels[k]+'의 저장된 연결 정보를 삭제하시겠습니까?'))return
  const key=id('key-'+k).value.trim(),model=id('mod-'+k).value.trim()
  if(action!=='remove'&&!model){id('mod-'+k).focus();output.textContent='모델 ID를 입력하세요.';return}
  id('sysBusy').disabled=true
  output.textContent=action==='test'?'연결 확인 중…':'변경 중…'
  try{
   let rates=null
   if(k!=='openai'&&action==='save'){
    const fields=[0,1].map(i=>id('rate-'+k+i))
    if(fields.some(x=>x.value!=='')){
     if(fields.some(x=>!x.value||!x.checkValidity()))throw Error('두 단가를 모두 입력하세요.')
     rates=fields.map(x=>Number(x.value))
    }
   }
   const r=await account('system/provider',{provider:k,action,version:p.version,model,rates,key:action==='remove'?'':key})
   if(token!==epoch)return
   if(action==='test'){output.textContent=r.message+(key||model!==p.model?' · 저장 전':'');return}
   data.status.providers[k]=r;showProfile(k,r)
   output.textContent=labels[k]+(action==='save'?' 연결 정보를 저장했습니다.':' 연결 정보를 삭제했습니다.')
   await refresh(token)
  }catch(e){output.textContent=e.message}
  finally{if(token===epoch)id('sysBusy').disabled=false}
 }
 function spend(s){
  const v=s.spend,box=id('sysSpend')
  const money=n=>n.toLocaleString('ko-KR',{maximumFractionDigits:2})+'원'
  box.textContent=v.month+' 누적 API 추정액  '+money(v.spent)+' / '+(v.budget?money(v.budget):'제한 없음')+'  ·  '+
    (v.blocked?'예산 도달 · 로컬 전환':v.budget&&v.spent>=v.budget*data.values.warn/100?'예산 주의':'정상')+
    (v.unknown?' · 사용량 미확인 '+v.unknown+'건 제외':'')
  box.classList.toggle('warn',v.blocked||!!v.unknown)
 }
 function cards(s){
  spend(s)
  const wrap=id('sysCards')
  wrap.replaceChildren()
  for(const [label,value,ok] of [['로컬 판단 모델',s.local+(s.model?' · '+s.model:''),s.local==='준비 완료'],['한국어 음성',s.voice,s.voice==='준비 완료'],['OpenAI API 키',s.key?'등록됨':'미등록',s.key],['GPU 사용률',s.gpu==null?'조회 불가':s.gpu+'%',s.gpu!=null],['저장 공간 여유',s.gb+' GB · '+s.free+'%',!s.low]]){
   const box=document.createElement('div'),title=document.createElement('small'),v=document.createElement('strong')
   title.textContent=label;v.textContent=value
   box.className=ok?'':'warn';box.append(title,v);wrap.append(box)
  }
  id('sysTime').textContent='최근 확인 '+new Date().toLocaleTimeString('ko-KR')
 }
 function setValues(values){
  for(const [k,v] of Object.entries(values)){
   const field=id('sys-'+k)
   if(typeof v==='boolean')field.checked=v
   else field.value=v
  }
 }
 function values(){
  const cfg={}
  for(const [k,v] of Object.entries(data.values)){
   const field=id('sys-'+k)
   cfg[k]=field.type==='checkbox'?field.checked:typeof v==='number'?Number(field.value):field.value
  }
  return cfg
 }
 function changed(){
  const dirty=JSON.stringify(values())!==JSON.stringify(data.values)||!id('sysForm').checkValidity()
  id('sysSave').disabled=!dirty
  id('sysStamp').textContent=dirty?'저장 전 변경 사항이 있습니다.':data.updated?data.actor+' · '+data.updated+' 저장':'기본 설정 사용 중'
 }
 function tab(key){
  section=key
  for(const k in groups){
   id('sysTab-'+k).setAttribute('aria-pressed',String(k===key))
   id('sysGroup-'+k).hidden=k!==key
  }
  id('sysTest').textContent=groups[key][2]
  id('sysCloud').hidden=true
  result('')
 }
 function build(){
  for(const [key,[name,help,button,fields]] of Object.entries(groups)){
   const b=document.createElement('button')
   b.type='button';b.id='sysTab-'+key;b.textContent=name;b.onclick=()=>tab(key)
   id('sysTabs').append(b)
   const group=document.createElement('section'),note=document.createElement('p'),grid=document.createElement('div')
   group.id='sysGroup-'+key;grid.className='sysGrid';note.textContent=help
   for(const [k,[label,min,max]] of Object.entries(fields)){
    const select=typeof min==='object',field=document.createElement(select?'select':'input'),row=document.createElement('label')
    field.id='sys-'+k
    if(select)for(const [v,t] of Object.entries(min))field.add(new Option(t,v))
    else if(min===undefined){field.type='checkbox';row.className='sysToggle'}
    else Object.assign(field,{type:'number',min,max,required:true})
    row.append(label,field);grid.append(row)
   }
   group.append(note,grid)
   if(key==='engine')group.insertAdjacentHTML('beforeend','<small>자동 전환과 하이브리드는 OpenAI에 음성·문맥을 전송하며 비용이 발생할 수 있습니다. 연결 테스트는 서버 키로 세션만 엽니다.</small>')
   if(key==='engine')cloudRows(group)
   if(key==='cost')group.insertAdjacentHTML('afterbegin','<div id="sysSpend"></div><small>매월 1일 한국 시간 기준 · 통화 양쪽 및 예측 요청 포함 · 통신료와 고정비 제외 · 기능 적용 후 수신한 사용량부터 집계</small>')
   if(key==='privacy')group.insertAdjacentHTML('beforeend','<small>항상 적용 · 감지된 개인정보는 기록에서 마스킹하고 해당 녹음 구간을 음소거합니다.</small>')
   if(key==='cost')group.insertAdjacentHTML('beforeend','<label class="sysUsd">계산 예시용 분당 API 비용 ($) <input id="sysUsd" type="number" min="0" max="1000" step="any" value="0.05"></label>')
   id('sysSections').append(group)
  }
  id('sysForm').oninput=e=>{if(e.target.closest('#sysProviders')){id('apiResult').textContent='';return}changed();result('')}
  id('sysForm').onsubmit=e=>{e.preventDefault();run('save')}
  id('sysReset').onclick=()=>{for(const k in groups[section][3])setValues({[k]:data.defaults[k]});changed();result('현재 탭을 기본값으로 변경했습니다. 저장하면 적용됩니다.')}
  id('sysUndo').onclick=()=>{setValues(data.values);changed();result('변경을 취소했습니다.')}
  id('sysTest').onclick=()=>run(section)
  id('sysCloud').onclick=()=>run('cloud')
  id('sysRefresh').onclick=()=>refresh(epoch)
 }
 async function refresh(token){
  try{
   const latest=await account('system')
   if(token!==epoch)return
   cards(latest.status)
   if(data&&latest.revision!==data.revision)result('다른 화면에서 설정을 변경했습니다. 페이지를 다시 불러오세요.',true)
  }catch(e){if(token===epoch)result(e.message,true)}
 }
 function apply(next){
  data=next;cards(data.status);setValues(data.values);changed()
  clearInterval(timer)
  if(data.values.refresh)timer=setInterval(()=>{if(!document.hidden)refresh(epoch)},data.values.refresh*1000)
 }
 async function run(kind){
  const token=epoch,save=kind==='save'
  for(const [key,g] of Object.entries(groups)){
   for(const k in g[3])if(!id('sys-'+k).checkValidity()){tab(key);id('sys-'+k).reportValidity();return}
  }
  if(kind==='cost'&&!id('sysUsd').reportValidity())return
  const body={values:values(),revision:data.revision,section:kind,usd:Number(id('sysUsd').value)}
  id('sysBusy').disabled=true
  result(save?'저장 중…':'테스트 중…')
  try{
   if(save){
    let next=await account('system',body)
    if(token!==epoch)return
    if(next.confirm!==undefined){
     if(!confirm('기본 보관 기간을 '+body.values.days+'일로 줄이면 만료된 녹음 '+next.confirm+'건이 영구 삭제됩니다. 저장하시겠습니까?'))return result('저장을 취소했습니다.')
     next=await account('system',{...body,confirm:next.confirm})
     if(next.confirm!==undefined)throw Error('삭제 대상이 변경됐습니다. 다시 확인하세요.')
    }
    if(token!==epoch)return
    id('sysBusy').disabled=false
    apply(next);result('저장했습니다. 새 통화 화면을 열면 변경된 설정이 적용됩니다.')
   }else{
    const r=await account('system/test',body)
    if(token===epoch)result(r.message)
   }
  }catch(e){if(token===epoch)result(e.message,true)}
  finally{if(token===epoch)id('sysBusy').disabled=false}
 }
 async function show(active,admin){
  const token=++epoch
  clearInterval(timer)
  id('sysPanel').hidden=!active
  if(!active){for(const k in labels)if(id('key-'+k))id('key-'+k).value='';return}
  id('sysContent').hidden=true
  id('sysMsg').textContent=admin?'설정 불러오는 중…':'시스템 관리자만 설정을 조회하고 변경할 수 있습니다.'
  if(!admin)return
  try{
   const next=await account('system')
   if(epoch!==token)return
   if(!id('sysTab-status'))build()
   id('sysMsg').textContent='';id('sysContent').hidden=false;id('sysBusy').disabled=false
   apply(next)
   for(const k in labels)showProfile(k,data.status.providers[k])
   id('apiResult').textContent=''
   tab('status')
  }catch(e){id('sysMsg').textContent=e.message}
 }
 return {show}
})()
