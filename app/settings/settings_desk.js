// Settings: overview of everything a shop sets up, and the voice wizard.
import {wording} from './store_industry.js'
const voices=[['F1','여성 1'],['F2','여성 2'],['M1','남성 1']]
const tones={
 기본:['','등록한 답변을 그대로 말합니다.'],
 친절:['문의해 주셔서 감사합니다. ','감사 인사를 먼저 합니다.'],
 정중:['문의하신 내용에 대해 안내드리겠습니다. ','격식 있게 안내합니다.'],
 간결:['','인사 없이 답만 말합니다.']}
const offers={
 미용실:'서비스 가격이나 예약이 궁금하시면 말씀해 주세요.',네일아트:'네일 가격이나 예약이 궁금하시면 말씀해 주세요.',
 음식점:'예약이나 포장이 필요하시면 말씀해 주세요.',병원:'진료 예약이나 진료 시간이 궁금하시면 말씀해 주세요.',
 학원:'수강료나 상담 예약이 궁금하시면 말씀해 주세요.',여행사:'여행 상품이나 예약 변경이 궁금하시면 말씀해 주세요.',
 숙박업:'객실 예약이나 입실 시간이 궁금하시면 말씀해 주세요.',주차장:'주차 요금이나 출차 문제를 말씀해 주세요.',
 'CS 콜센터':'주문 배송이나 교환, 환불을 도와드리겠습니다.'}
const greetings=p=>({기본형:`안녕하세요. ${p.shop}입니다. 무엇을 도와드릴까요?`,
 ...(offers[p.sector]?{[p.sector+'형']:`안녕하세요. ${p.shop}입니다. ${offers[p.sector]}`}:{}),
 'AI 안내형':`안녕하세요. ${p.shop} AI 전화 도우미입니다. 편하게 말씀해 주세요.`})
const voiceName=v=>voices.find(x=>x[0]===v)?.[1]||'여성 1'
const channels=s=>[s?.email&&'이메일',s?.kakao&&'카카오톡'].filter(Boolean).join(' · ')||'받지 않음'
const row=({title,text,on,tag,action})=>`<div class="rpRow"><div><b>${esc(title)}</b><small>${esc(text)}</small></div><div class="stEnd">${tag?`<span class="stTag ${on?'on':''}">${esc(tag)}</span>`:''}${action}</div></div>`

export async function overview(body,p){
 body.innerHTML='<p role="status">설정을 불러오고 있습니다…</p>'
 const booking=ownerRoutes.has('bookings')
 const load=path=>api(...path).catch(e=>{if(e.status===401)throw e;return null})
 const [shop,config,sms,service,weekly,monthly,trial]=await Promise.all([
  load(['shop',{action:'load'}]),booking?load(['store-booking/config']):null,booking?load(['store-booking/messages']):null,
  load(['service']),load(['automation']),load(['monthly']),load(['activation',{}])]).catch(e=>{body.textContent=e.message;return []})
 if(!body.isConnected||!body.querySelector('[role=status]'))return
 const failed='불러오지 못했습니다. 새로고침해 주세요.'
 const go=(tab,label)=>`<button type="button" data-view="${tab}">${label}</button>`
 const words=config&&wording({...config,sector:p.sector})
 const modes={off:'예약을 받지 않습니다.',owner:'사장님이 승인하면 확정됩니다.',auto:'AI가 바로 확정합니다.',naver_manual:'네이버 예약을 직접 확인합니다.'}
 const list=[
  {title:'기본 정보',tab:'기본정보',ok:shop&&shop.values?.setup==='done',text:shop?shop.values?.setup==='done'?'등록한 내용을 확인했습니다.':'등록 단계를 끝까지 확인해 주세요.':failed},
  {title:'말투와 목소리',tab:'말투·목소리',ok:!!p.devStyle,text:p.devStyle?`${p.devStyle.tone} 말투 · ${voiceName(p.voice)}`:'기본 말투를 쓰고 있습니다. 우리 가게에 맞게 골라 보세요.'},
  ...(booking?[
   {title:words?.book||'예약',tab:'예약 설정',ok:config&&config.revision>0&&config.mode!=='off',text:config?config.revision>0?modes[config.mode]:'예약받을 시간과 '+words.service+' 항목을 정해 주세요.':failed},
   {title:'안내 문자',tab:'예약 알림',ok:sms?.prefs.enabled,text:sms?sms.prefs.enabled?'예약이 바뀌면 손님에게 문자를 보냅니다.':'문자를 보내지 않습니다.':failed}]:[]),
  {title:'상담 시작',tab:'개통 관리',ok:service?.running,text:service?service.running?'AI가 웹 상담을 받고 있습니다.':'아직 상담을 받지 않습니다.':failed}]
 const done=list.filter(x=>x.ok).length,next=list.find(x=>!x.ok)
 body.innerHTML=`<div id="settingsDesk" class="rp">
  <section class="rpHero"><div><h2>${done===list.length?'설정을 모두 마쳤습니다':`설정 ${list.length}개 중 <em>${done}개</em>를 마쳤습니다`}</h2><small>${esc(p.shop)} · ${esc(p.sector)}</small></div>
  ${next?`<button type="button" class="primary" data-view="${next.tab}">다음: ${esc(next.title)}</button>`:''}</section>
  ${document.documentElement.dataset.mock?'':'<section class="rpCard">'+row({title:'내 매장',text:'연결된 매장을 찾거나 새 매장을 등록합니다.',action:'<a class="btn" href="/connect">매장 찾기·등록</a>'})+'</section>'}
  <section class="rpCard"><h3>가게 설정</h3>${list.map(x=>row({title:x.title,text:x.text,on:x.ok,tag:x.ok?'완료':'설정 필요',action:go(x.tab,x.ok?'바꾸기':'설정하기')})).join('')}</section>
  <div class="rpPair"><section class="rpCard"><h3>알림 받기</h3>
   ${row({title:'주간 리포트',text:weekly?channels(weekly.settings):failed,action:'<button type="button" data-report="weekly">설정</button>'})}
   ${row({title:'월간 리포트',text:monthly?channels(monthly.settings):failed,action:'<button type="button" data-report="monthly">설정</button>'})}
   ${row({title:'이용 안내',text:trial?channels(trial.settings):failed,action:trial?'<button type="button" id="stTrial">설정</button>':''})}</section>
  <section class="rpCard"><h3>이용 정보</h3>
   ${row({title:'요금제',text:me.plan||'무료 체험',action:go('요금제·사용량','사용량 보기')})}
   ${trial?.guide?row({title:`이용 단계 ${trial.guide.stage} / 4`,text:trial.guide.title,action:'<button type="button" id="stGuide">이어서 하기</button>'}):''}
   ${row({title:'홈페이지',text:'서비스 소개를 봅니다.',action:'<a class="btn" href="/">열기</a>'})}</section></div></div>`
 if(!trial)return
 const activation=await import('./activation.js')
 if(!body.isConnected)return
 if($('stTrial'))$('stTrial').onclick=()=>activation.configure(trial,()=>overview(body,p))
 if($('stGuide'))$('stGuide').onclick=()=>activation.advance(trial.guide,'계정과 알림')
}

export async function style(body,p){
 body.innerHTML='<p role="status">말투를 불러오고 있습니다…</p>'
 const shop=await api('shop',{action:'load'}).catch(()=>null)
 if(!body.isConnected)return
 const rules=(shop?.values?shop.rules:p.rules)||[]
 const rule=rules.find(r=>r[0]==='영업시간')||rules.find(r=>r[0]!=='가게 이름')
 const question=rule?.[2]||(rule?rule[0]+' 알려 주세요.':'몇 시까지 하나요?'),answer=rule?.[1]||'매일 오전 10시부터 오후 8시까지 영업합니다.'
 const before=[p.voice,p.speed,p.devStyle||null],presets=greetings(p)
 const data={tone:p.devStyle?.tone||'기본',greeting:p.devStyle?.greeting||shop?.values?.first||presets.기본형,voice:p.voice||'F1',speed:p.speed||1}
 const first=JSON.stringify(data)
 let step=0,busy=false,note=''
 body.draftLabel='말투와 목소리';body.dirty=()=>JSON.stringify(data)!==first;body.saving=()=>busy
 const say=(tone=data.tone)=>(answer.startsWith(tones[tone][0])?'':tones[tone][0])+answer
 const pick=(on,key,value,title,text)=>`<button type="button" data-set="${key}" data-value="${esc(value)}" aria-pressed="${on}"><b>${title}</b>${text?`<small>${esc(text)}</small>`:''}</button>`
 const steps=[
  ['말투','답변을 시작하는 방식을 고릅니다. 금액과 시간은 바뀌지 않습니다.',()=>`<div class="phPicks">${Object.keys(tones).map(t=>pick(t===data.tone,'tone',t,t,tones[t][1])).join('')}</div>`],
  ['첫인사','전화를 받자마자 하는 말입니다.',()=>`<div class="suField"><div class="suChips">${Object.entries(presets).map(([k,v])=>`<button type="button" data-set="greeting" data-value="${esc(v.slice(0,120))}" aria-pressed="${v.slice(0,120)===data.greeting}">${esc(k)}</button>`).join('')}</div>
   <textarea aria-label="첫인사" rows="3" maxlength="120">${esc(data.greeting)}</textarea><small>마지막 인사는 기본정보의 인사말에서 바꿉니다.</small></div>`],
  ['목소리','AI가 말하는 목소리와 빠르기입니다.',()=>`<div class="phPicks three">${voices.map(([v,t])=>pick(v===data.voice,'voice',v,t)).join('')}</div>
   <div class="suField"><strong class="suLabel">말하는 속도</strong><div class="suChips">${[[.9,'천천히'],[1,'보통'],[1.1,'빠르게']].map(([v,t])=>`<button type="button" data-set="speed" data-value="${v}" aria-pressed="${v===data.speed}">${t}</button>`).join('')}</div></div>
   <div class="suField"><button type="button" class="suAdd" data-listen>▶ 첫인사 듣기</button><small role="status">${esc(note)}</small></div>`],
  ['확인','고른 내용을 확인하고 저장합니다.',()=>`<dl class="phSummary"><dt>말투</dt><dd>${data.tone}</dd><dt>첫인사</dt><dd>${esc(data.greeting)}</dd><dt>목소리</dt><dd>${voiceName(data.voice)}</dd><dt>속도</dt><dd>${{0.9:'천천히',1:'보통',1.1:'빠르게'}[data.speed]}</dd></dl><p class="error" role="alert"></p>`]]
 body.innerHTML=`<div id="settingsDesk"><div class="suGrid"><nav class="suRail" aria-label="말투 설정 단계"></nav><section class="suCard"></section>
  <aside class="suSide"><div class="suPhone"><div class="suWho"><img src="/portal/haru-logo.png" alt=""><div><b>AI 상담사 하루</b><small>${esc(p.shop)} · ${esc(p.sector)}</small></div></div><div class="suTalk"></div></div></aside></div></div>`
 const rail=body.querySelector('nav'),card=body.querySelector('.suCard'),talk=body.querySelector('.suTalk')
 const preview=()=>{talk.innerHTML=`<p>${esc(data.greeting)}</p><p class="me">${esc(question)}</p><p>${esc(say())}</p>`}
 function go(i){
  if(i>1&&!data.greeting.trim()){toast('첫인사를 입력해 주세요.');i=1}
  step=i;draw();card.querySelector('h2').focus({preventScroll:true})
 }
 function draw(){
  rail.innerHTML=steps.map(([name],i)=>`<button type="button" class="${i<step?'done':''}" ${i===step?'aria-current="step"':''}><b>${i<step?'✓':''}</b>${name}</button>`).join('')
  ;[...rail.children].forEach((b,i)=>{b.onclick=()=>go(i)})
  card.innerHTML=`<div class="suTitle"><h2 tabindex="-1">${steps[step][0]}</h2><p>${steps[step][1]}</p></div><div class="suBody">${steps[step][2]()}</div>
   <div class="suFoot">${step?'<button type="button" data-prev>이전</button>':''}<button type="button" class="primary" data-next>${step===steps.length-1?'저장하기':'다음'}</button></div>`
  for(const b of card.querySelectorAll('[data-set]'))b.onclick=()=>{
   data[b.dataset.set]=b.dataset.set==='speed'?+b.dataset.value:b.dataset.value
   draw();card.querySelector(`[data-set="${b.dataset.set}"][aria-pressed=true]`)?.focus()
  }
  const text=card.querySelector('textarea')
  if(text)text.oninput=()=>{data.greeting=text.value;card.querySelectorAll('[data-set]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.value===text.value));preview()}
  const listen=card.querySelector('[data-listen]')
  if(listen)listen.onclick=async()=>{
   listen.disabled=true
   try{const r=await api('dev-style',{...data,action:'listen'});if(listen.isConnected){cleanup();player=new Audio('data:audio/wav;base64,'+r.audio);await player.play()}}
   catch(e){if(listen.isConnected)card.querySelector('[role=status]').textContent=e.message}
   finally{listen.disabled=false}
  }
  if(step)card.querySelector('[data-prev]').onclick=()=>go(step-1)
  card.querySelector('[data-next]').onclick=()=>step===steps.length-1?save():go(step+1)
  preview()
 }
 async function save(){
  if(busy)return
  busy=true;card.inert=true
  try{
   await api('dev-style',{action:'save',...data,greeting:data.greeting.trim(),before})
   await refreshMe()
   if(!body.isConnected)return
   body.dirty=null
   card.innerHTML=`<div class="suTitle"><small>저장했습니다</small><h2 tabindex="-1">새 말투로 상담합니다</h2><p>전화 테스트에서 어떻게 들리는지 확인해 보세요.</p></div>
    <div class="suFoot"><button type="button" data-view="계정과 알림">설정 홈</button><button type="button" class="primary" data-view="상담 테스트">전화 테스트</button></div>`
   ;[...rail.children].forEach(b=>{b.className='done';b.removeAttribute('aria-current');b.disabled=true})
   card.querySelector('h2').focus()
  }catch(e){card.querySelector('.error').textContent=e.message}
  finally{busy=false;card.inert=false}
 }
 draw()
}
