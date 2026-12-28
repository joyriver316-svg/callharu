'use strict'
// Draft a set of public-facing rules. Only a reviewed diff is sent to the existing profile.
const creator=(()=>{
 const templates=[
  ['미용실','서비스·예약 안내','서비스 가격|예약 방법|디자이너|예약 변경','M9 9 20 3M9 15 20 21M8 8l8 8M8 16l8-8M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0','#2a688c','#edebff'],
  ['음식점','식당 예약 안내','영업시간|단체 예약|대표 메뉴|주차','M4 3v6a3 3 0 0 0 6 0V3M7 3v18M19 21V3q-5 2-5 10h5','#bc5723','#fff0e3'],
  ['학원','수강 상담','수강료|수업 시간|체험 수업|상담 예약','m2 9 10-5 10 5-10 5ZM6 11v6q6 5 12 0v-6M22 9v7','#097965','#def7ef'],
  ['병원','진료·방문 안내','진료 시간|접수 마감|예약 방법|주차','M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z','#b74770','#fce9f2'],
  ['숙박','객실 이용 안내','입퇴실|조식|주차|예약 취소','M3 20V5m0 11h18v4m0-4v-5q0-2-2-2h-7v7M3 13h9M9 9a2 2 0 1 1-4 0 2 2 0 1 1 4 0','#1c6b99','#def3ff'],
  ['여행사','여행 대금·취소 안내','잔금|기한 연장|취소|상담 예약','M3 9h18v11H3zM8 9V5h8v4M7 13v3m10-3v3','#276487','#d9f1ff'],
  ['주차장','요금과 출차 안내','요금|할인|출차 장애|영업시간','M4 3h16v18H4zM10 17V7h3a3 3 0 0 1 0 6h-3','#147570','#def6f0'],
  ['CS 콜센터','고객 문의 응대','배송|환불|상담원|영업시간','M3 14V11a9 9 0 0 1 18 0v6a4 4 0 0 1-4 4h-5M3 12h4v6H3zM17 12h4v6h-4z','#7a4bb0','#efe9ff'],
  ['공통','매장 기본 안내','영업시간|휴무일|위치|주차','M4 11v10h16V11M3 8l2-5h14l2 5q0 6-6 2-3 4-6 0-6 4-6-2ZM9 21v-6h6v6','#936521','#fff4cd']
 ]
 const prompts={'영업시간':'몇 시에 열고 닫나요?',휴무일:'정기 휴무일이 있나요?',주차:'어디에 주차할 수 있고 요금은 얼마인가요?',위치:'주소와 찾아오는 방법을 알려주세요.','예약 방법':'어떤 경로로 예약하고 누가 확정하나요?', '서비스 가격':'대표 서비스의 가격은 얼마인가요?',디자이너:'담당자를 지정할 수 있나요?', '예약 변경':'언제까지 어떻게 바꿀 수 있나요?', '단체 예약':'몇 명부터 단체 예약이 필요한가요?', '대표 메뉴':'인기 메뉴와 가격을 알려주세요.',수강료:'반별 수강료는 얼마인가요?', '체험 수업':'체험 수업은 어떻게 신청하나요?', '상담 예약':'언제, 어떻게 상담을 신청하나요?', '수업 시간':'요일별 수업 시간이 어떻게 되나요?', '진료 시간':'진료 요일과 시간을 알려주세요.', '접수 마감':'마지막 접수는 몇 시인가요?',입퇴실:'입실과 퇴실은 몇 시인가요?',조식:'언제 어디서 이용하며 가격은 얼마인가요?', '예약 취소':'취소 기한과 환불 규정은 어떻게 되나요?'}
 Object.assign(prompts,{잔금:'남은 비용은 언제까지 내야 하나요?', '기한 연장':'납부 기한을 연장할 수 있나요?',취소:'취소 방법과 수수료를 알려주세요.',요금:'기본 요금과 추가 요금을 알려주세요.',할인:'주차 할인은 어떻게 받나요?', '출차 장애':'출구가 열리지 않으면 어디로 연락하나요?',배송:'배송은 보통 며칠 걸리나요?',환불:'환불 조건과 신청 방법을 알려주세요.',상담원:'직원과 통화하려면 어떻게 하나요?'})
 const patterns=[
  ['주차',/주차/],['예약 변경',/예약.{0,5}변경/],['예약 취소',/취소|환불/],['단체 예약',/단체/],['체험 수업',/체험/],['조식',/조식/],['입퇴실',/체크인|체크아웃|입퇴실/],['접수 마감',/접수.{0,4}마감/],['진료 시간',/진료/],['수업 시간',/수업.{0,4}시간/],['수강료',/수강료/],['휴무일',/휴무|쉬는 날|쉽니다|쉬어요|쉬고|문을 닫/],['예약 방법',/예약/],['위치',/주소|위치|찾아오|출구/],['영업시간',/영업|운영시간|오전|오후|\d시|\d:\d\d/],['서비스 가격',/커트|염색|펌/],['가격',/가격|요금|원입니다|만원/]
 ]
 function orderedTemplates(sector){
  const match=templates.findIndex(([type])=>sector.startsWith(type))
  const preferred=match<0?templates.length-1:match
  return [preferred,...templates.map((_,i)=>i).filter(i=>i!==preferred)]
 }
 function split(text,p){
  const parsed=new Map(), unknown=[], requested=new Set()
  text=text.replace(/(휴무|쉬고|쉽니다|쉬어요|휴무고|휴무라서)\s+(?=평일|주말|주차|영업|오전|오후|예약)/g,(_,word)=>(word==='쉬고'||word==='휴무고'?'휴무입니다':word)+'. ')
  for(let s of text.split(/\n+|[.!?。]+(?=\s|$)|[,，](?=\s*(?:주차|예약|휴무|영업|운영시간|평일|주말|위치|주소|가격|오전|오후))|(?:이고|이며|하고|이고요|인데요)\s+(?=월요일|화요일|수요일|목요일|금요일|토요일|일요일|주말|평일|영업|오전|오후|주차|예약|휴무)/)){
   s=s.trim()
   if(!s)continue
   const explicit=s.match(/^([^:：]{0,31}[^\d:：\s])\s*[:：]\s*(.+)$/)
   let topic=explicit?.[1]?.trim()||p.rules.find(([t])=>s.startsWith(t))?.[0]||patterns.find(([,re])=>re.test(s))?.[0]
   if(!explicit&&/해\s*줘|해\s*주세요|받아\s*줘|알려\s*줘|맡기|만들어|안내해|받아주|응대해/.test(s)){
    const matches=patterns.filter(([,re])=>re.test(s))
    for(const [key] of matches){
     if(key==='가격'&&p.sector==='미용실')requested.add('서비스 가격')
     else if(key!=='예약 방법'||!matches.some(([k])=>k!=='예약 방법'&&k.includes('예약')))requested.add(key)
    }
    if(!matches.length)unknown.push(s)
    continue
   }

   if(!explicit){
    const sectorTemplate=templates.find(([type])=>p.sector.startsWith(type))
    const exact=sectorTemplate?.[2].split('|').find(k=>s.startsWith(k))
    if(exact)topic=exact
   }
   if(!topic){unknown.push(s);continue}
   if(topic==='시술 가격')topic='서비스 가격'
   if(topic==='서비스 가격'&&p.sector!=='미용실')topic='가격'
   const answer=explicit?explicit[2].trim():s
   parsed.set(topic,[parsed.get(topic),answer].filter(Boolean).join('. '))
  }
  return {parsed,unknown,requested}
 }
 const icon=path=>`<svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`
 const spark=icon('M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9ZM19 2v6m-3-3h6')
 const art=`<svg class="acArt" viewBox="0 0 260 130" fill="none" aria-hidden="true">
 <defs><linearGradient id="acBlue" x1="0" y1="0" x2=".5" y2="1"><stop stop-color="#0099f1"/><stop offset="1" stop-color="#156391"/></linearGradient></defs>
 <g stroke="#75cdff" stroke-linecap="round" stroke-width="4">${Array.from({length:31},(_,i)=>{let h=3+Math.sin(i*.62)**2*16;return '<path d="M'+(8+i*8)+' '+(74-h)+'v'+(h*2)+'"/>'}).join('')}</g>
 <g transform="rotate(-8 130 64)"><rect x="77" y="32" width="107" height="86" rx="38" fill="#a8dfff"/><rect x="77" y="27" width="107" height="86" rx="38" fill="white"/>
 <rect x="87" y="46" width="87" height="53" rx="25" fill="#113e57"/>
 <path d="M113 66v7m35-7v7m-24 8q7 7 14 0" stroke="#99f8ed" stroke-width="5" stroke-linecap="round"/>
 <path d="M74 72C69-7 192-7 187 72" stroke="#137ab6" stroke-width="8"/>
 <rect x="63" y="57" width="20" height="37" rx="10" fill="url(#acBlue)"/><rect x="178" y="57" width="20" height="37" rx="10" fill="url(#acBlue)"/>
 <path d="M188 86q0 22-29 22" stroke="#104d70" stroke-width="4"/><rect x="143" y="103" width="20" height="10" rx="5" fill="#1b5c82"/></g>
 <path d="M44 12q2 12 13 13-11 2-13 13-2-11-13-13 11-1 13-13" fill="#ffa738"/><path d="M218 23v14m-7-7h14" stroke="#429f9c" stroke-width="4" stroke-linecap="round"/></svg>`
 function shortcuts(p){
  return `<div class="acLinks"><button data-view="대화형 설정">질문에 답하며 설정</button><button data-view="상담 지식">자료 올리기</button>${p.sector==='미용실'?'<button data-view="기본정보">기본정보</button>':''}</div>`
 }
 function mount(body,p){
  let template=null, text='', rows=[], missed=[], notes=[], busy=false, changed=false
  const base=new Map(p.rules)
  body.draftLabel='상담사 만들기'
  body.dirty=()=>changed
  body.saving=()=>busy&&!!body.querySelector('#acSave')
  const el=id=>body.querySelector('#'+id)
  const put=(topic,answer='')=>{
   let found=rows.find(r=>r.topic===topic&&topic)
   if(!found){found={topic,value:base.get(topic)||''};rows.push(found)}
   if(answer)found.value=answer
  }
  function cards(first,end){
   return orderedTemplates(p.sector).slice(first,end).map((i,n)=>{const [type,name,fields,path,c,b]=templates[i];return `<button data-t="${i}" style="--fg:${c};--bg:${b}"><i>${icon(path)}</i><span><b>${first===0&&n===0?'<strong class="acRecommended">추천</strong>':''}${type} · ${name}</b><small>${fields.split('|').slice(0,3).join(' · ')}</small></span><em>›</em></button>`}).join('')
  }
  function start(){
   body.innerHTML=`<div class="ac">
    <section class="acHero">${art}<div class="acIntro"><span>${spark} ${esc(p.shop)} · ${esc(p.sector)}</span>
    <h2>어떤 전화를 맡기고 싶으세요?</h2>
    <p>아는 내용 한 가지만 적거나 아래에서 업종을 선택하세요. 초안을 확인한 뒤 저장할 수 있어요.</p></div>
    <div class="acComposer"><textarea id="acText" aria-label="맡길 업무와 매장 정보" rows="3" maxlength="1200" placeholder="예) 영업시간과 주차를 안내해 주세요. 평일은 오전 10시부터 오후 8시까지 영업합니다. 월요일은 휴무입니다. 주차는 2시간 무료입니다.">${esc(text)}</textarea>
    <div class="acTools"><button id="acMic">${svg('mic')} 말로 입력</button><button id="acExample">예시 넣기</button><button class="primary" id="acMake">초안 만들기 →</button></div></div>
    <small id="acStatus" role="status">문장과 키워드로 안내 규정을 정리합니다. 개인정보는 제외해 주세요.</small></section>
    ${base.size?'<div class="acSaved"><b>기존 규정에서 수정하기</b>'+Array.from(base.keys(),(k,i)=>'<button data-saved="'+i+'">'+esc(k)+'</button>').join('')+'</div>':''}
    <div class="acHeading"><h2>업종별 템플릿</h2><small>다른 양식을 골라도 업종은 유지돼요.</small></div>
    <div class="acGrid">${cards(0,6)}</div>
    <button id="acMore" aria-expanded="false">다른 양식 3개 더 보기</button>
    ${shortcuts(p)}</div>`
   const input=el('acText'),mic=el('acMic'),status=el('acStatus')
   input.oninput=()=>{text=input.value;changed=!!text.trim()||rows.length>0}
   el('acExample').onclick=()=>{
    if(input.value.trim()){status.textContent='내용을 지운 뒤 예시를 넣어 주세요.';return}
    input.value='평일 오전 10시부터 오후 8시까지 영업합니다. 월요일은 휴무입니다. 주차는 2시간 무료입니다.'
    input.oninput();input.focus();status.textContent='예시 정보입니다. 실제 매장 정보로 고쳐 주세요.'
   }
   mic.onclick=()=>{
    if(stopMic){stopMic(false);return}
    if(busy)return
    busy=true
    mic.textContent='녹음 중지';status.textContent='음성을 서버에서 인식합니다. 말씀하신 뒤 중지를 눌러 주세요.'
    function finish(msg){busy=false;mic.innerHTML=svg('mic')+' 말로 입력';status.textContent=msg}
    const fail=e=>finish(e.message)
    capture(async pcm=>{
     status.textContent='음성을 인식하고 있습니다.'
     const r=await api('listen',{sector:p.sector,pcm,dictating:true,personal:true})
     if(!input.isConnected)return
     const next=[input.value,r.text].filter(Boolean).join('\n')
     if(next.length>1200)return finish('글자 수를 줄여 주세요.')
     input.value=next;input.oninput();finish('인식된 시간과 금액을 확인해 주세요.')
    },fail,mic).catch(fail)
   }
   function begin(t){
    if(busy)return
    if(!t&&!text.trim()){status.textContent='매장 정보를 한 줄 입력하거나 아래 템플릿을 선택해 주세요.';input.focus();return}
    template=t
    rows=[];notes=[]
    const {parsed,unknown,requested}=split(text,p)
    missed=unknown
    parsed.forEach((v,k)=>put(k,v))
    if(t)t[2].split('|').forEach(k=>put(k))
    requested.forEach(k=>put(k))
    if(!rows.length)put('')
    changed=true;edit()
   }
   for(const b of body.querySelectorAll('[data-saved]'))b.onclick=()=>{
    if(busy)return
    if(text.trim()){status.textContent='입력한 문장을 먼저 초안으로 만들거나 지워 주세요.';input.focus();return}
    template=null;rows=[];missed=[];notes=[];put([...base.keys()][+b.dataset.saved]);changed=false;edit()
   }
   el('acMake').onclick=()=>begin(null)
   const grid=body.querySelector('.acGrid')
   grid.onclick=e=>{
    const b=e.target.closest('[data-t]')
    if(b)begin(templates[+b.dataset.t])
   }
   el('acMore').onclick=e=>{
    const more=e.currentTarget,open=more.getAttribute('aria-expanded')==='true'
    if(open)Array.from(grid.children).slice(6).forEach(button=>button.remove())
    else grid.insertAdjacentHTML('beforeend',cards(6,templates.length))
    more.textContent=open?'다른 양식 3개 더 보기':'추가 양식 접기'
    more.setAttribute('aria-expanded',String(!open))
    if(!open)grid.children[6].focus()
   }
  }
 function edit(){
   body.innerHTML=`<div class="ac acEdit">
    <section class="acSheet"><div class="acHead"><button id="acBack">‹ 처음으로</button><small>저장 전 초안</small></div>
    <h2>${template?template[0]+' · '+template[1]:'우리 매장 안내 설정'}</h2>
    ${text?'<details><summary>처음 입력한 내용</summary><p>'+esc(text)+'</p></details>':''}
    <div class="acJump"><small id="acHint">아는 항목 하나만 작성해도 됩니다.</small><button id="acJump">미리보기 ↓</button></div>
    <div id="acMissed"></div><div id="acRows"></div>
    <button id="acAdd">＋ 항목 추가</button>
    <div class="acTalk"><h3>${spark} 문장으로 수정하기</h3>
    <small id="acPrompt"></small>
    <div id="acNotes"></div>
    <textarea aria-label="수정할 내용" id="acChange" rows="2" maxlength="600" placeholder="예) 주차는 1시간 무료입니다."></textarea>
    <button id="acApply">초안에 반영</button></div>
    </section>
    <aside class="acSheet acPreview"><small>상담사 미리보기</small><h2>${esc(p.shop)}</h2>
    <p>${esc(p.sector)} · 규정 안내 전용</p>
    <div id="acDiff" aria-live="polite"></div>
    <small>빈 답변은 건너뜁니다. 기존 규정은 삭제되지 않으며 실제 예약·발송은 실행되지 않습니다.</small>
    ${me.sources?.length?'<small>등록 문서나 매장 정보가 먼저 적용될 수 있습니다. 저장 후 답변 근거를 확인하세요.</small>':''}
    <p id="acError" role="alert"></p><button id="acSave" class="primary">변경 내용 확인 →</button>
    </aside></div>`
   const area=el('acChange')
   el('acJump').onclick=()=>body.querySelector('.acPreview').scrollIntoView({block:'start'})
   body.querySelector('.acEdit').oninput=()=>{changed=true}
   area.oninput=preview
   el('acBack').onclick=()=>{
    show('초안 작성을 다시 시작할까요?','<p>처음 입력한 내용만 남기고 초안에서 수정한 항목을 지웁니다.</p><div class="row"><button id="acKeep">계속 편집</button><button class="danger" id="acReset">다시 시작</button></div>')
    $('acKeep').onclick=()=>modal.close()
    $('acReset').onclick=()=>{modal.close();rows=[];changed=!!text.trim();start()}
   }
   el('acApply').onclick=()=>{
    const value=area.value.trim()
    if(!value){area.focus();return}
    const {parsed,unknown,requested}=split(value,p)
    requested.forEach(k=>put(k))
    const empty=rows.find(r=>r.topic&&!r.value.trim())
    if(!parsed.size&&!requested.size&&empty&&unknown.length===1&&!/해\s*줘|주세요/.test(value)){empty.value=value}
    else{
     parsed.forEach((v,k)=>put(k,v))
     missed.push(...unknown)
    }
    changed=true;notes.push(value);area.value=''
    el('acNotes').textContent='최근 입력 · '+value
    render()
   }
   el('acAdd').onclick=()=>{changed=true;put('');render();el('acRows').lastElementChild.querySelector('input').focus()}
   function render(){
    el('acMissed').innerHTML=missed.length?'<div class="acAlert">자동 분류하지 못한 문장입니다. 필요한 내용만 직접 추가해 주세요.<p>'+esc(missed.join(' / '))+'</p></div>':''
    el('acRows').innerHTML=rows.map(({topic,value},i)=>`<div class="acField">
     <div><input aria-label="규정 이름 ${i+1}" maxlength="32" placeholder="규정 이름" value="${esc(topic)}"><button aria-label="초안에서 ${i+1}번 제외">제외</button></div>
     <textarea rows="2" maxlength="160" aria-label="안내 답변 ${i+1}" placeholder="${esc((Object.hasOwn(prompts,topic)&&prompts[topic])||'고객에게 그대로 읽어 줄 답변을 입력하세요.')}">${esc(value)}</textarea></div>`).join('')
    Array.from(el('acRows').children).forEach((node,i)=>{
     node.querySelector('input').oninput=e=>{rows[i].topic=e.target.value;preview()}
     node.querySelector('textarea').oninput=e=>{rows[i].value=e.target.value;preview()}
     node.querySelector('button').onclick=()=>{rows.splice(i,1);render()}
    })
    preview()
   }
   function diff(){
    const next=new Map(base),seen=new Set(),updates=[]
    let error=''
    for(const r of rows){
     const k=r.topic.trim(),v=r.value.trim()
     if(!v)continue
     if(!k||k.length>32||v.length>160)error='규정 이름은 1~32자, 답변은 160자까지 입력해 주세요.'
     if(seen.has(k))error='같은 이름의 규정을 한 항목으로 합쳐 주세요.'
     seen.add(k);next.set(k,v)
     if(v!==base.get(k))updates.push([k,v])
    }
    if(next.size>10)error='기존 규정을 포함해 최대 10개까지 저장할 수 있습니다.'
    if(area.value.trim())error='수정할 내용을 초안에 반영하거나 입력란을 비워 주세요.'
    const html=updates.map(([k,v])=>`<article><b>${esc(k)}</b> <small>${base.has(k)?'변경':'추가'}</small>${base.has(k)?'<del>'+esc(base.get(k))+'</del>':''}<p>${esc(v)}</p></article>`).join('')
    return {next,updates,error,html}
   }
   function preview(){
    const {next,updates,error,html}=diff()
    const empty=rows.find(r=>r.topic&&!r.value.trim())
    el('acPrompt').textContent=empty?(Object.hasOwn(prompts,empty.topic)&&prompts[empty.topic])||empty.topic+'에 대해 어떻게 안내할까요?':'바꿀 규정 이름과 답변을 함께 적어 주세요. 예) 영업시간: 평일 오전 9시부터 오후 6시까지입니다.'
    el('acDiff').innerHTML='<div class="acCount">변경 '+updates.length+'건 · 저장 후 규정 '+next.size+'/10</div>'+(html||'<p>답변을 입력하면 변경 전후를 여기서 볼 수 있어요.</p>')+
     (base.size?'<details><summary>기존 규정 '+base.size+'개</summary>'+[...base].map(([k,v])=>'<p><b>'+esc(k)+'</b> '+esc(v)+'</p>').join('')+'</details>':'')
    el('acHint').textContent=updates.length?'달라진 항목 '+updates.length+'개 · 빈 답변은 건너뜁니다.':'아는 항목 하나만 작성해도 됩니다.'
    el('acError').textContent=error||(!updates.length?'저장할 내용이 없습니다. 답변을 입력하거나 기존 문구를 수정하세요.':'')
    el('acSave').disabled=!!error||!updates.length
    el('acJump').textContent=updates.length?'검토하기 ↓':'미리보기 ↓'
   }
   el('acSave').onclick=()=>{
    const {next,updates,error,html}=diff()
    if(error||!updates.length||busy)return
    show('안내 규정 '+updates.length+'건을 저장할까요?',`<div class="acConfirm">${html}</div><p>저장하면 상담 테스트에 적용됩니다. 개통 전에는 리허설을 진행하세요.</p><div class="row"><button id="acCancel">수정하기</button><button class="primary" id="acConfirm">저장하고 상담 테스트</button></div>`)
    $('acCancel').onclick=()=>modal.close()
    $('acConfirm').onclick=async()=>{
     if(busy)return
     busy=true;modal.close()
     body.querySelector('.ac').inert=true
     try{
      await api('profile',{shop:p.shop,voice:p.voice,speed:p.speed,baseRules:p.rules,rules:Array.from(next,([topic,answer])=>({topic,answer}))})
      changed=false
      await refreshMe()
      if(!body.isConnected)return
      busy=false
      business('상담 테스트',{question:updates[0][0]+'에 대해 알려주세요',fromBuilder:true})
     }catch(e){el('acError').textContent=e.message}
     finally{busy=false;if(body.isConnected)body.querySelector('.ac').inert=false}
    }
   }
   render();window.scrollTo({top:0,behavior:'instant'})
  }
  start()
 }
 function summary(p){
  const pending=me.rows.filter(r=>r.review&&!r.done).length
  return `<div class="acSummary"><button class="primary" data-view="상담사 만들기">${spark} 상담사 만들기·수정</button>
   <button data-view="상담 규정">안내 규정 <b>${p.rules.length}</b></button>
   <button data-view="상담 지식">등록 자료 <b>${me.sources?.length||0}</b></button>
   <button data-view="확인할 상담">확인할 테스트 <b>${pending}</b></button></div>`
 }
 function guide(box,p){
  const panel=box.querySelector('#guidePanel')
  const side=document.createElement('aside')
  side.className='acSheet acPreview'
  side.innerHTML=`<small>답변 미리보기</small><h2>${esc(p.shop)}</h2><div id="acLive" aria-live="polite"></div><small>입력한 내용을 확인하고 답변 적용을 눌러 주세요.</small><button data-view="상담사 만들기">여러 규정 한 번에 수정</button><button data-view="상담 테스트">상담 테스트 →</button>`
  panel.after(side)
  function update(){
   const topic=$('guideTopic')?.selectedOptions[0]?.textContent,answer=$('guideAnswer')?.value.trim(),before=p.rules.find(([k])=>k===topic)?.[1]
   side.querySelector('#acLive').innerHTML='<b>'+esc(topic||'상담 안내')+'</b>'+(before?'<p>기존 규정 · '+esc(before)+'</p>':'')+'<article>'+esc(answer||'왼쪽 또는 위에서 답변을 입력하면 이곳에 표시됩니다.')+'</article>'
  }
  panel.addEventListener('input',update)
  panel.addEventListener('change',update)
  panel.addEventListener('click',()=>queueMicrotask(update))
  new MutationObserver(update).observe(panel,{childList:true,subtree:true})
  update()
 }
 function login(){
  const form=root.querySelector('.auth')
  const shell=document.createElement('div')
  shell.className='acWelcome'
  shell.innerHTML=`<section>${art}<span>콜하루 · AI 직원</span><h2>우리 가게 전화 안내,<br>말 한마디로 시작해요.</h2>
   <p>영업시간이나 주차 방법을 말하거나 적어 주세요. 저장하고 바로 손님처럼 물어볼 수 있어요.</p>
   <div>${templates.slice(0,3).map(([type,name,,,c,b])=>`<span style="color:${c};background:${b}">${type} · ${name}</span>`).join('')}</div></section>`
  root.append(shell);shell.append(form)
 }
 return {mount,summary,guide,login,split,prompts,art,icon}
})()


// Simple home shares the same profile, recognition and test endpoints as the studio.
function storeHome(body,p,live){
 if(typeof localShopHome==="function")return localShopHome(body,p)
 const {art,split,icon,prompts}=creator
 const dev=typeof devDesk!=='undefined'
 const ready=p.rules.length||me.sources?.some(d=>d.facts.length)
 const topics=['영업시간','주차','예약 방법',p.sector==='미용실'?'서비스 가격':'가격']
 const marks=['M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2','M8 18V6h5a4 4 0 0 1 0 8H8','M4 5h16v16H4zM8 3v5m8-5v5M4 11h16m-12 5 2 2 5-5','M3 4h10l9 9-9 9L3 12ZM8 8h.2']
 const link=(key,label)=>`<button data-view="${key}">${esc(label)}</button>`
 body.innerHTML=`<section class="talkHome">
  ${art}
  <h1>${ready?esc(p.shop)+' 전화 도우미':'어떤 전화를 맡길까요?'}</h1>
  <p id="thHelp">${ready?'달라진 소식을 알려주거나 손님처럼 물어보세요.':'자주 받는 질문에 어떻게 답할지 말하거나 적어 주세요.'}</p>
  <div class="thMode"><button id="thTeach" aria-pressed="true">가게 정보 알려주기</button><button id="thTry" aria-pressed="false">손님처럼 질문하기</button></div>
  <div id="thVoiceBar" hidden><label><input id="thVoice" type="checkbox"> 음성으로 답변 듣기</label><small id="thVoiceHint"></small></div>
  <div id="thResult" aria-live="polite"></div>
  <div class="thBox">
   <textarea id="thText" rows="3" maxlength="1200" aria-label="가게 정보 또는 테스트 질문" aria-describedby="thNote"></textarea>
   <div>${link('상담 지식','＋ 자료 추가')}<button id="thMic">${svg('mic')} 말로 입력</button>
   <button id="thSend">확인하기 ${icon('M4 12h16m-7-7 7 7-7 7')}</button></div>
  </div>
  <small id="thNote" role="status"></small>
  <div id="thIdeas"></div>
  <div id="thState"></div>
  <details class="thMore"><summary>더 많은 기능</summary>
   <div>${link('상담사 만들기','업종별 설정')}${p.sector==='미용실'?link('기본정보','기본정보'):''}${link('대화형 설정','질문에 답하며 등록')}${link('상담 테스트','상담 테스트')}${dev?link('AI 발신 연습','AI 발신 연습'):''}${link('개통 전 리허설','준비 점검')}</div>
   <div id="thJourney"></div>
   ${link('상담 규정','상세 정책 설정 (선택)')}
  </details>
 </section>`
 const input=$('thText'),result=$('thResult'),note=$('thNote'),send=$('thSend'),mic=$('thMic')
 let sample='',test=false,busy=false,topic='',preview=false,context=''
 const drafts=['','']
 const voice=$('thVoice'),voiceHint=$('thVoiceHint')
 let voicePreference=null
 function voiceState(connected){
  voice.disabled=!connected
  voice.checked=connected&&(voicePreference??true)
  voiceHint.textContent=connected?'':'서버 음성 미연결 · 글로 답변해요'
 }
 voiceState(document.documentElement.dataset.voice==='on')
 voice.onchange=()=>{voicePreference=voice.checked;if(!voice.checked)player?.pause()}
 async function checkVoice(){
  if(!dev)return
  try{
   const r=await fetch('/__models',{cache:'no-store'})
   if(r.ok)voiceState((await r.json()).connected===true)
  }catch{voiceState(false)}
 }
 const examples={'영업시간':'몇 시에 문 열어요?',주차:'주차는 가능한가요?',휴무일:'쉬는 날은 언제예요?',위치:'위치가 어디인가요?', '예약 방법':'예약 방법을 알려주세요.'}
 const example=t=>Object.hasOwn(examples,t)?examples[t]:t+'에 대해 알려주세요.'
 body.dirty=()=>!!drafts[Number(!test)].trim()||!!input.value.trim()&&input.value!==sample
 body.draftLabel='홈'
 body.saving=()=>busy
 function status(){
  const n=me.rows.filter(r=>r.review&&!r.done).length
  $('thState').innerHTML=(live?link('운영 대시보드',lastServiceStatus()):'')+
   (n?link(dev?'답변 개선':'확인할 상담','확인할 질문 '+n+'건 ›'):'')+
   (p.rules.length?link('상담사 만들기','저장한 안내 '+p.rules.length+'개 ›'):'')
  if(p.rules.length){
   body.querySelector('h1').textContent=p.shop+' 전화 도우미'
   $('thHelp').textContent='달라진 소식을 알려주거나 손님처럼 물어보세요.'
  }
  if(dev&&(p.rules.length||ready)){
   devDesk.overview($('thJourney'),p,me.rows.length?3:2)
   $('thJourney').querySelector('.journeyTop')?.remove()
  }
 }
 function lock(on){
  busy=on
  input.readOnly=on
  body.querySelectorAll('.thMode button,#thIdeas button,#thResult button,#thSend').forEach(b=>b.disabled=on)
  mic.disabled=on
 }
 function mode(on){
  if(busy)return
  if(test!==on){
   drafts[Number(test)]=input.value===sample?'':input.value
   input.value=drafts[Number(on)]
  }else if(input.value===sample)input.value=''
  context=''
  sample=''
  topic='';test=on;preview=false
  $('thVoiceBar').hidden=!on||!dev
  if(on)checkVoice()
  player?.pause()
  result.replaceChildren()
  $('thTeach').setAttribute('aria-pressed',String(!on))
  $('thTry').setAttribute('aria-pressed',String(on))
  send.innerHTML=(on?'질문하기':'확인하기')+icon('M4 12h16m-7-7 7 7-7 7')
  input.placeholder=on?'예) 주차는 몇 시간까지 무료인가요?':'예) 평일 오전 10시부터 오후 8시까지 열어요. 주차는 한 시간 무료예요.'
  note.textContent=on?'실제 전화 없이 채팅으로 테스트해요. 마이크 음성은 서버에서 인식합니다.':'저장 전에 내용을 확인할 수 있어요. 마이크 음성은 서버에서 인식합니다.'
  const list=on&&p.rules.length?p.rules.slice(-4).map(([t])=>t):topics
  $('thIdeas').innerHTML=list.map((t,i)=>`<button>${icon(marks[topics.indexOf(t)]||marks[i])}${esc(t)}</button>`).join('')
  Array.from($('thIdeas').children).forEach((b,i)=>b.onclick=()=>{
   if(on){
    if(!input.value.trim()||input.value===sample)input.value=sample=example(list[i])
   }else guide(list[i])
   input.focus()
  })
 }
 function guide(t){
  topic=t;preview=false
  result.innerHTML=`<p>${esc(prompts[t]||t+'에 대해 어떻게 안내할까요?')}</p>`
  input.placeholder='여기에 답을 적거나 말해 주세요.'
 }
 $('thTeach').onclick=()=>mode(false)
 $('thTry').onclick=()=>mode(true)
 input.oninput=()=>{if(preview){result.replaceChildren();preview=false}}
 input.onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&!busy){e.preventDefault();send.click()}
 }
 mic.onclick=()=>{
  if(stopMic){stopMic(false);return}
  if(busy)return
  player?.pause()
  lock(true);mic.disabled=false;mic.textContent='녹음 중지'
  mic.classList.add('thRecording')
  const cancel=document.createElement('button')
  cancel.textContent='취소';cancel.id='thCancelMic'
  mic.before(cancel)
  cancel.onclick=()=>{
   if(!stopMic){note.textContent='브라우저에서 마이크 권한 요청을 닫거나 거부해 주세요.';return}
   stopMic(true);finish('녹음을 취소했어요. 기존 내용은 그대로예요.')
  }
  note.textContent='최대 12초까지 말씀하세요. 녹음을 마치면 서버에서 글로 바꿔요.'
  function finish(msg){cancel.remove();mic.classList.remove('thRecording');lock(false);mic.innerHTML=svg('mic')+' 말로 입력';note.textContent=msg}
  const fail=e=>finish(e.message)
  capture(async pcm=>{
   cancel.remove();mic.classList.remove('thRecording');mic.disabled=true;note.textContent='음성을 글로 바꾸고 있어요…'
   const r=await api('listen',{sector:p.sector,pcm,dictating:true,personal:true})
   if(!r.text?.trim())return finish('잘 듣지 못했어요. 다시 말씀해 주세요.')
   const next=[input.value===sample?'':input.value,r.text].filter(Boolean).join('\n')
   if(next.length>1200)return finish('내용이 길어 추가하지 못했어요. 나눠서 입력해 주세요.')
   input.value=next;input.oninput();finish(test?'인식된 질문을 확인한 뒤 질문하기를 누르세요.':'인식된 시간과 가격을 확인한 뒤 확인하기를 누르세요.')
  },fail,mic,true).catch(fail)
 }
 async function ask(q){
  if(q.length>160){note.textContent='질문은 160자까지 가능해요. 짧게 나눠서 질문해 주세요.';return}
  lock(true);note.textContent='등록된 안내를 확인하고 있어요…'
  try{
   player?.pause()
   await checkVoice()
   const spoken=dev&&voice.checked
   if(spoken)note.textContent='서버에서 답변과 음성을 준비하고 있어요…'
   const r=await api('speak',{personal:true,question:q,chat:!spoken,context})
   if(!body.isConnected)return
   context=r.context||''
   input.value=''
   result.innerHTML=`<small>손님 · ${esc(q)}</small><p>${esc(r.answer)}</p><small class="thEvidence">${r.review?'가게 정보에서 답을 찾지 못했어요.':'참고한 안내 · '+esc((r.source||r.topic||'').replace(/^상담 규정 · /,''))}</small>${r.review?'<button id="thFix">답변 알려주기</button>':''}${link('상담 테스트','상세 테스트 ›')}`
   if($('thFix'))$('thFix').onclick=()=>{
    if(drafts[0].trim()){
     note.textContent='먼저 작성 중인 안내를 저장하거나 지운 뒤 답을 적어 주세요.'
     return
    }
    mode(false)
    const question=q.replace(/[?？.]+$/,'').trim()
    const key=question&&question.length<=32?question:split(q,p).parsed.keys().next().value
    guide(key||'매장 안내')
    result.querySelector('p').textContent='“'+q+'”에 어떻게 답할까요?'
    input.focus()
   }
   note.textContent='이어서 질문하거나 가게 정보를 추가해 보세요. 마이크 음성은 서버에서 인식합니다.'
   if(spoken&&!r.audio)note.textContent=r.notice||'음성을 준비하지 못해 글로 답변했어요.'
   if(r.audio){
    const replay=document.createElement('button')
    replay.id='thReplay';replay.textContent='▷ 다시 듣기'
    result.append(replay)
    const play=()=>{
     player?.pause()
     const audio=new Audio('data:audio/wav;base64,'+r.audio)
     player=audio
     replay.textContent='일시 정지'
     audio.onpause=()=>{if(player===audio)replay.textContent=audio.ended?'▷ 다시 듣기':'▷ 이어 듣기'}
     audio.onended=()=>{replay.textContent='▷ 다시 듣기'}
     audio.play().catch(()=>{if(player===audio){replay.textContent='▷ 다시 듣기';note.textContent='자동 재생을 시작할 수 없어요. 다시 듣기를 눌러 주세요.'}})
     replay.onclick=()=>{
      if(player!==audio||audio.ended)return play()
      if(!audio.paused)return audio.pause()
      audio.play().then(()=>replay.textContent='일시 정지').catch(()=>play())
     }
    }
    play()
   }
   result.scrollIntoView({block:'nearest'})
   await refreshMe();status()
  }catch(e){note.textContent=e.message}
  finally{lock(false)}
 }
 send.onclick=()=>{
  const text=input.value.trim()
  if(!text){note.textContent='먼저 한 문장을 말하거나 적어 주세요.';input.focus();return}
  if(test)return ask(text)
  if(/[?？]$|(?:인가요|하나요|되나요|있나요|몇 시예요|얼마예요)[.]?$/.test(text)){
   result.innerHTML='<p>손님이 묻는 질문인가요?</p><button id="thAsQuestion">이 질문으로 테스트하기</button>'
   $('thAsQuestion').onclick=()=>{input.value='';mode(true);input.value=text;ask(text)}
   preview=true
   return
  }
  // Speech transcripts often lack punctuation between independent facts.
  const normalized=text
   .replace(/(입니다|예요|이에요|합니다|무료|휴무|가능|불가|원|시까지)(?:이?라고|고)\s*(?:안내해|알려)\s*(?:줘|주세요)[.]?$/,'$1')
   .replace(/(예요|이에요|입니다|합니다|돼요|열어요|닫아요|받아요|이고요|하고요|무료고|열고|하며|까지고|까지)\s+(?=주차|예약|영업|평일|주말|[월화수목금토일]요일|커트|염색|휴무|위치|주소)/g,'$1. ')
  const {parsed,requested,unknown}=split(normalized,p)
  if(topic&&!text.includes(':')&&parsed.size<=1&&!requested.size){
   parsed.clear();parsed.set(topic,text);unknown.length=0
  }
  if(!parsed.size&&!unknown.length&&requested.size===1){
   input.value='';guide([...requested][0]);input.focus();return
  }
  for(const key of requested){
   if(!parsed.has(key)&&!p.rules.some(([t])=>t===key))parsed.set(key,'')
  }
  if(!parsed.size&&!unknown.length&&requested.size){
   note.textContent='이미 등록된 안내예요. 손님처럼 질문하거나 새 내용을 적어 주세요.'
   return
  }
  if(unknown.length){
   if(!parsed.size&&/해\s*줘|해주세요|받아줘|[?？]$/.test(text)){
    note.textContent='안내할 답을 적어 주세요. 질문을 테스트하려면 손님처럼 질문하기를 선택하세요.'
    return
   }
   parsed.set('매장 안내',[parsed.get('매장 안내'),...unknown].filter(Boolean).join(' '))
  }
  if(!parsed.size)return
  preview=true
  const old=new Map(p.rules)
  result.innerHTML=`<strong>이렇게 안내할까요?</strong>
   ${Array.from(parsed,([key,value])=>`<div class="thRow"><input aria-label="안내 주제" value="${esc(key)}"><textarea aria-label="안내 내용" rows="2">${esc(value)}</textarea><small></small></div>`).join('')}
   <p id="thError" role="alert"></p><button id="thEdit">다시 작성</button><button id="thSave">저장하고 질문해 보기</button>`
  const rows=Array.from(result.querySelectorAll('.thRow'))
  const save=$('thSave')
  function check(){
   const next=new Map(old),seen=new Set()
   let error=''
   for(const row of rows){
    const key=row.querySelector('input').value.trim(),answer=row.querySelector('textarea').value.trim()
    row.querySelector('small').textContent=old.has(key)?'기존 안내 · '+old.get(key):'새 안내'
    if(!answer)error=row.querySelector('button')?'빈칸에 답을 적거나 나중에 버튼으로 건너뛰세요.':'빈칸에 안내 내용을 적어 주세요.'
    else if(!key||key.length>32||answer.length>160)error='주제는 1~32자, 안내는 1~160자로 입력해 주세요.'
    if(seen.has(key))error='같은 주제의 안내를 한 줄로 합쳐 주세요.'
    seen.add(key);next.set(key,answer)
   }
   if(next.size>10)error='안내는 10개까지 저장할 수 있어요. 기존 주제를 수정하거나 자료 추가를 이용해 주세요.'
   $('thError').textContent=error
   save.disabled=!!error
   return {next,first:[...seen][0]}
  }
  rows.forEach(row=>{
   row.oninput=check
   const key=row.querySelector('input').value
   const answer=row.querySelector('textarea')
   if(!answer.value){
    answer.placeholder=prompts[key]||'손님에게 안내할 내용을 적어 주세요.'
    const skip=document.createElement('button')
    skip.textContent='나중에'
    skip.onclick=()=>{
     rows.splice(rows.indexOf(row),1);row.remove()
     if(rows.length)check()
     else{input.oninput();input.focus()}
    }
    row.append(skip)
   }
  })
  check()
  $('thEdit').onclick=()=>{
   input.value=rows.map(row=>row.querySelector('input').value.trim()+': '+row.querySelector('textarea').value.trim()).join('\n')
   topic='';input.oninput();input.focus()
  }
  save.onclick=async()=>{
   const {next,first}=check()
   if(save.disabled||busy)return
   lock(true)
   try{
    await api('profile',{shop:p.shop,voice:p.voice,speed:p.speed,baseRules:p.rules,rules:Array.from(next,([topic,answer])=>({topic,answer}))})
    input.value=''
    await refreshMe()
    p=me.profile
    lock(false);mode(true);status()
    result.innerHTML=`<strong>안내를 저장했어요.</strong> 아래 질문을 보내서 답변을 확인해 보세요.`
    if(!input.value.trim())input.value=sample=example(first)
    if(input.value===sample)input.select()
    result.scrollIntoView({block:'nearest'})
   }catch(e){
    if($('thError'))$('thError').textContent=input.value?e.message:'저장은 완료됐어요. 새로고침해서 다시 확인해 주세요.'
   }
   finally{lock(false)}
  }
  result.scrollIntoView({block:'start'})
 }
 mode(false);status()
}


// Both entry points render the same form. Booking guidance and the old salon
// draft remain separate records and are never written by opening this page.
async function mountBasicInfo(body,p,live){
 const booking=ownerRoutes.has('bookings')
 const local=typeof localShopHome==='function'
 const schedule=booking?fetch('/api/store-booking/guidance',{cache:'no-store',headers:{'X-Booking-Session':me.bookingSession}})
  .then(r=>r.ok?r.json():null).catch(()=>null):null
 await storeHome(body,p,live)
 if(!body.isConnected)return
 const form=body.querySelector('#lsForm')
 if(local&&!form)return
 body.classList.add('biPage')
 const tools=document.createElement('div')
 tools.className='biTools'
 const button=(page,label)=>`<button type="button" data-view="${esc(page)}">${esc(label)} →</button>`
 tools.innerHTML=`<div class="biLinks">
  ${button('상담사 만들기','업종별 예시')}${button('대화형 설정','질문으로 입력')}${button('상담 규정','상담 규정')}
  ${button('개통 전 리허설','준비 점검')}</div>`
 if(form){
  form.querySelector('section').append(tools)
 }else{
  const panel=document.createElement('section')
  panel.className='biSummary'
  panel.innerHTML=`<h2>기본정보</h2><div class="biPair"><label>상호명<input name="basicShop" maxlength="50" value="${esc(p.shop)}"></label>
   <label>업종<input readonly value="${esc(p.sector)}"></label></div>
   <button class="primary" type="button">기본정보 저장</button>`
  body.prepend(panel)
  panel.append(tools)
  const name=panel.querySelector('input'),save=panel.querySelector('button')
  const draft=body.dirty,saving=body.saving
  body.dirty=()=>name.value!==p.shop||draft?.()
  body.saving=()=>save.disabled||saving?.()
  save.onclick=async()=>{
   if(draft?.())return toast('작성 중인 안내를 먼저 적용해 주세요.')
   if(!name.value.trim())return name.focus()
   save.disabled=name.disabled=true
   try{
    await api('profile',{shop:name.value.trim(),voice:p.voice,speed:p.speed,baseProfile:p,
     rules:p.rules.map(([topic,answer])=>({topic,answer}))})
    await refreshMe()
    if(body.isConnected){p.shop=me.profile.shop;name.value=p.shop;toast('기본정보를 저장했습니다.')}
   }catch(e){toast(e.message)}finally{save.disabled=name.disabled=false}
  }
 }
 if(p.sector==='미용실'){
  const history=document.createElement('details')
  history.className='biHistory'
  history.innerHTML='<summary>이전 미용실 자료 · 임시 저장 및 적용 내역</summary><div></div>'
  tools.append(history)
  const content=history.querySelector('div')
  const open=button('이전 미용실 자료','이전 자료 편집·미리보기')
  history.ontoggle=async()=>{
   if(!history.open||content.childNodes.length)return
   content.textContent='기존 자료를 불러오고 있습니다…'
   try{
    const old=await api('salon',{action:'get'})
    if(!history.isConnected)return
    const data=old.form
    const info=Object.entries(old.fields).filter(([key])=>data[key]!==''&&data[key]!=null)
    content.innerHTML=`<p>${old.version?'적용 이력 있음':'적용 전'} · ${old.revision?'저장본 '+old.revision:'저장된 초안 없음'}</p>`+
      info.map(([key,title])=>`<div><b>${esc(title)}</b> ${esc(String(data[key]))}</div>`).join('')+
      old.sections.slice(2,4).flatMap(s=>s.lines).map(line=>`<div>${esc(line)}</div>`).join('')+open
    if(!form||!old.revision)return
    const pairs={area:'위치',parking:'주차',staff:'디자이너',note:'추가 안내',change:'예약 변경'}
    const copy=document.createElement('button')
    copy.type='button';copy.textContent='빈칸에만 가져오기'
    copy.onclick=()=>{
     if(form.elements.sector.value!=='미용실')return toast('미용실 업종에서만 가져올 수 있습니다.')
     let count=0
     for(const [key,topic] of Object.entries(pairs)){
      const input=form.elements.namedItem('r_'+topic)
      if(input&&!input.disabled&&!input.value.trim()&&data[key]&&data[key].length<=input.maxLength){
       input.value=data[key];input.dispatchEvent(new Event('input',{bubbles:true}));count++
      }
     }
     toast(count?count+'개를 채웠습니다. 확인 후 저장해 주세요.':'가져올 빈칸이 없습니다.')
    }
    content.append(copy)
    content.insertAdjacentHTML('beforeend','<small>위치·주차·디자이너·추가 안내·예약 변경만 복사합니다. 기존 자료는 그대로 유지됩니다.</small>')
   }catch{content.innerHTML='이전 자료를 불러오지 못했습니다. '+open}
  }
 }
 if(!booking)return
 const result=await schedule
 if(!body.isConnected||body.dirty?.())return
 const rows=result?.rows||[]
 const summary=document.createElement('div')
 summary.className='biBooking'
 const lines=rows.filter(r=>!r.service)
 const linked=lines.some(r=>r.topic==='영업시간')
 const edit=document.createElement('button')
 edit.type='button';edit.textContent='예약 설정 →'
 edit.onclick=()=>business(ownerRoutes.has('booking-settings')?'예약 설정':'매장 예약',{bookingSection:'settings'})
 summary.innerHTML=`<div class="between"><strong>${lines.length?'예약 설정 연동 중':'예약 설정'}</strong></div>`+
  (lines.length?lines.map(r=>`<div class="biLine"><b>${esc(r.topic)}</b><span>${esc(r.override?.[1]||r.answer)}${r.override?' · 직접 등록 우선':''}</span></div>`).join(''):
  `<small>${result?'예약 설정을 저장하면 자동으로 연결됩니다.':'예약 정보를 불러오지 못했습니다.'}</small>`)
 summary.firstElementChild.append(edit)
 if(!form){tools.append(summary);return}
 const hours=form.querySelector('#lsPart1')
 const fold=(nodes,title)=>{
  const details=document.createElement('details')
  details.className='biHistory'
  const head=document.createElement('summary')
  head.textContent=title
  nodes[0].before(details)
  details.append(head,...nodes)
  return details
 }
 if(linked){
  const fields=[...hours.children].slice(1)
  const prior=fold(fields,'기존 시간표 및 브레이크타임 안내')
  prior.querySelector('summary').insertAdjacentHTML('afterend','<small>연결된 영업시간과 휴무일은 예약 설정에서 수정하세요.</small>')
  for(const input of prior.querySelectorAll('input[name]')){
   if(input.name!=='r_브레이크타임')input.readOnly=true
  }
  prior.querySelectorAll('[data-fill="r_휴무일"]').forEach(b=>b.disabled=true)
  hours.querySelector('h2').after(summary)
  const step=body.querySelector('[aria-controls="lsPart1"]')
  if(step){step.dataset.filled='true';step.setAttribute('aria-label','영업시간 예약 연동 · 이동')}
 }else hours.append(summary)
 if(lines.some(r=>['서비스 예약','시술 예약','테이블 예약','진료 예약','상담 예약','입실 예약','방문 접수','콜백 예약','예약 방법'].includes(r.topic))){
  const input=form.elements.namedItem('r_예약 방법')
  const controls=input.previousElementSibling
  if(controls?.matches('fieldset')){
   input.readOnly=true
   controls.querySelectorAll('button').forEach(b=>b.disabled=true)
   const old=fold([controls,input],'기존 예약 방법 보기')
   if(!input.value)old.hidden=true
  }
 }
}
