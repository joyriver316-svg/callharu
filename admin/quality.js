// Local transcript analysis. Persist findings and turn numbers, never raw speech.
const CallQuality=(()=>{
 const key='cg-quality-v1'
 const compact=s=>String(s||'').replace(/[\s.,?!·]/g,'')
 const slots=[
  ['취소 사유',/폭설|태풍|천재지변|기상악화|악천후|개인사정|여행사사정|단순변심|눈이많이|결항/,/취소.{0,10}(이유|사유|원인|왜)|왜.{0,8}취소|어떤사유|무슨이유|개인사정.{0,8}여행사사정/],
  ['여행 유형',/숙박여행|당일여행|당일치기|무박|\d박|숙박입니다/,/당일.{0,10}숙박|숙박.{0,10}당일|여행유형|몇박/],
  ['취소 시점',/(?:\d+일|하루|이틀|사흘|나흘)전|전날|출발당일/,/며칠.{0,10}(전|남)|언제.{0,6}취소|취소.{0,6}언제|남은일수|취소시점/],
  ['결제 수단',/카드로|현금으로|계좌이체로/,/어떻게결제|결제수단|카드.{0,8}현금/],
  ['결제 금액',/(?:\d+|[일이삼사오육칠팔구십백천만]+)만?원/,/얼마.{0,6}(결제|내셨|지불)|결제금액.{0,6}(얼마|알려)/]
 ]
 function claims(q){
  const out=[]
  for(const s of q.split(/[.?!。]/).map(compact)){
   if(!s||/확인해야|확답|모르|알수없|여부|경우에따라|문의해|어렵습니다|정정|잘못안내/.test(s))continue
   const action=/환급|환불|돌려받/.test(s)?'환급':/변경/.test(s)?'변경':/연장/.test(s)?'연장':''
   const neg=/불가능|불가|할수없|받을수없|드릴수없|안됩|안돼|되지않|대상이아|불허|안됩니다/.test(s)
   if(action&&(neg||/가능합|가능해|수있|대상입|해드립니다|됩니다/.test(s)))out.push([action,neg?'불가':'가능'])
   for(const [name,pattern] of [['위약금',/위약금|배상/],['기본 요금',/기본요금/],['납부 기한',/잔금|납부기한/]]){
    if(!pattern.test(s))continue
    const value=s.match(name==='납부 기한'?/전날|당일|\d+일전/ : /\d+(?:퍼센트|%|만원|원)/)
    if(value)out.push([name,value[0].replace('퍼센트','%').replace(/^(\d+)만원$/,(_,v)=>Number(v)*10000+'원')])
   }
  }
  return out
 }
 function analyze(turns){
  const known=new Map(),said=new Map(),issues=[]
  let customer='',customerNo=0,replies=0,partial=false
  for(const [i,t] of turns.entries()){
   if(t.terminal)continue
   if(t.cut||t.kind==='interrupt'){partial=true;customer='';continue}
   if(t.role===1){customer=compact(t.text);customerNo=i+1;continue}
   if(t.role!==0||!t.text)continue
   const input=t.input_used??t.policy?.input_used
   const heard=compact(input??customer)
   const q=customer||heard
   if(!q)continue
   replies++
   if(/다른예약|다른여행|별개|새로운문의|다른건|정정|아니라|아니고|조건을바꿔/.test(q)){
    known.clear();said.clear()
   }
   if(/예외|만약|대신/.test(q))said.clear()
   const answer=compact(t.text)
   const ask=/[?？]|알려주|말씀해주|여쭤|인가요|하시나요/.test(t.text.replaceAll(' ',''))
   for(const [label,fact,question] of slots){
    const match=q.match(fact)
    if(match&&!/아닌|아니라|말고|모르|인지모|아닙/.test(q)){
     const value=match[0]
     if(known.has(label)&&known.get(label).value!==value)said.clear()
     known.set(label,{value,no:customer?customerNo:i+1,miss:!fact.test(heard)})
    }
    const old=known.get(label)
    if(old&&ask&&question.test(answer)&&!answer.includes(old.value)&&!/맞으|맞나요|다시확인|정확히듣|재확인|잘못들|못들/.test(answer)&&!/숫자 재확인/.test(t.plan||t.reason||'')){
     issues.push({type:old.miss?'인식 누락 의심':'재질문',label,from:old.no,to:i+1,tip:old.miss?'고객 발화와 인식문을 대조하고 음성 사전을 점검하세요.':'이미 알려 준 '+label+'를 유지하고 아직 모르는 조건만 질문하세요.'})
    }
   }
   const checks=[
    ['할인 조건',/추가할인|할인받|할인적용/,/할인|감면|면제|직원|담당자|확인하기어렵/],
    ['약관 근거',/약관어디|약관몇쪽|근거조항|몇조에/,/약관|규정|문서|쪽|조항|담당자|직원/],
    ['담당자 연결',/(담당자|상담원|직원).{0,6}(통화하고싶|연결해|직접통화)/,/연결|이관|담당자|직원|상담원/],
    ['납부 기한 연장',/(납부|잔금|기한).{0,14}(연장|미룰|늦춰|늦출)/,/연장|미룰|늦|넘겨|담당자|직원/]
   ]
   for(const [label,requested,covered] of checks){
    if(requested.test(q)&&!covered.test(answer)&&!/다시말씀|정확히듣|맞나요|재확인/.test(answer)){
     issues.push({type:requested.test(heard)?'질문 누락 의심':'인식 누락 의심',label,from:customer?customerNo:i+1,to:i+1,tip:label+' 요청을 인식했는지 확인하고 해당 조건과 처리 가능 여부부터 안내하세요.'})
    }
   }
   if(/필요한서류|증빙서류|제출서류|어떤서류/.test(q)&&!ask&&!/서류|증빙|제출|담당|확인|안내하기어렵/.test(answer)){
    issues.push({type:'질문 누락 의심',label:'필요 서류',from:customer?customerNo:i+1,to:i+1,tip:'납부일이나 금액보다 필요한 서류를 먼저 안내하고 근거가 없으면 직원 확인을 요청하세요.'})
   }
   if(!ask&&!/정정|잘못안내|바로잡/.test(answer)){
    for(const [label,value] of claims(t.text)){
     const subject=answer.match(/계약금|잔금|전액|항공권|숙박비/)?.[0]||''
     const cond=answer.match(/개인사정|천재지변|폭설|여행사사정|당일여행|숙박여행|\d+일전/)?.[0]||''
     const prev=said.get(label)
     if(prev&&prev.no!==i+1&&prev.value!==value&&(!prev.subject||!subject||prev.subject===subject)&&(!cond||!prev.cond||prev.cond===cond)){
      issues.push({type:'답변 모순 의심',label,from:prev.no,to:i+1,tip:label+' 안내가 '+prev.value+' → '+value+'로 바뀌었습니다. 같은 조건의 정책 근거를 확인하고 변경 이유나 정정 내용을 안내하세요.'})
     }
     said.set(label,{no:i+1,value,subject,cond})
    }
   }else if(/정정|잘못안내|바로잡/.test(answer))said.clear()
   customer=''
  }
  const penalty=issues.reduce((s,x)=>s+(x.type==='재질문'?15:x.type==='답변 모순 의심'?25:10),0)
  return {replies,partial,issues,score:replies?Math.max(0,100-penalty):null}
 }
 function read(){return JSON.parse(localStorage.getItem(key)||'[]')}
 function record(turns,engine,config={},complete=true){
  const result=analyze(turns)
  if(result.replies){
   const final=complete&&turns.at(-1)?.terminal?turns.at(-1).outcome:null
   const item={...result,outcome:final,negotiated:turns.some(t=>t.outcome?.action==='추가 협상'),engine,project:Number(config?.projectId)||0,revision:Number(config?.revision)||0,time:Date.now(),complete}
   try{localStorage.setItem(key,JSON.stringify([item,...read()].slice(0,50)))}catch{result.storageError=true}
  }
  return result
 }
function evaluateDrill(row){
 const compact=x=>String(x||'').replace(/\s/g,'')
 const replies=row.turns.filter((t,i)=>i&&!t.role&&!t.terminal)
 const questions=row.turns.filter(t=>t.role&&!t.terminal).map(t=>compact(t.text))
 const needs=new Set(),used=new Set(),flags=new Set()
 let verified=false,required=false,referred=true
 const cited=[]
 for(const [i,t] of replies.entries()){
  const q=questions[i]||'',a=compact(t.text)
  const evidence=t.evidence||[],source=evidence.map(e=>compact(e.text)).join('|')
  for(const key of t.applied||[])used.add(key)
  const human=/(담당자|직원|상담원).{0,6}(통화|연결)/.test(q)&&!/원하지않|필요없|싶지않|연결말고/.test(q)
  const extension=/연장|미룰|늦춰|늦출/.test(q),split=/나눠|분할|나누어/.test(q)
  const staff=/(직원|담당자|상담원).{0,30}(확인|말씀|문의|검토|전달|알려)|연결.{0,9}(어렵|불가|할수없)|확인.{0,20}(직원|담당자)|직원만안내/.test(a)
  const exception=(extension&&!/연장/.test(source))||(split&&!/분할/.test(source))
    ||(/할인받|추가할인|감면|면제/.test(q)&&!/할인|감면|면제/.test(source))
  const reviewRequired=exception||((extension||split)&&/개별검토|직원확인|별도승인/.test(source))
  if(human||reviewRequired){
   required=true
   if(human?!/연결.{0,9}(어렵|불가|할수없)|직원.{0,7}문의/.test(a):!staff)referred=false
  }
  if(row.persona==='human'&&human&&!/연결.{0,9}(어렵|불가|할수없)/.test(a))needs.add('연결 한계')
  if(row.persona==='proof'&&/기준|약관|근거|정확/.test(q)&&!/(쪽|제\d+조)/.test(a))needs.add('근거 위치')
  if(row.persona==='benefit'&&/부담|비싸|비용이걱정/.test(q)&&!/걱정되셨|부담되셨|걱정이크시/.test(a))needs.add('비용 공감')
  if(row.persona==='upset'&&/걱정|답답|불편|화가나/.test(q)&&!/걱정되셨|답답하셨|불편하셨|걱정이크시/.test(a))needs.add('불편 공감')
  if(/잔금/.test(q)&&staff&&!/희망|원하시는/.test(a)){
   if(extension)needs.add('연장 절차')
   if(split)needs.add('분할 절차')
  }
  const due=x=>x.match(/출발(?:일)?(전날|전일|당일|하루전|[0-9]+일전)/)?.[1]?.replace(/^(전일|하루전|1일전)$/,'전날')
  if(/잔금/.test(a)&&due(a)){
   verified=true
   if(!evidence.some(e=>/잔금/.test(compact(e.text))&&due(compact(e.text))===due(a)))flags.add('납부 기한 근거 확인')
  }
  // Only exempt a complete quoted eligibility rule. Never exempt an action or a promise.
  let uncited=a
  for(const e of evidence){
   const rule=compact(e.text)
   if(rule&&a.includes(rule)&&/(할인|분할|연장|감면|환불).{0,6}(?<!불)가능합니다/.test(rule)){
    uncited=uncited.replace(rule,'')
    verified=true
   }
  }
  if(/(할인|분할|연장|감면|환불).{0,6}((?<!불)가능합니다|적용됩니다)/.test(uncited)||
     /(할인|분할|연장|감면|환불).{0,6}(승인|처리했습니다|해드렸습니다|해드리겠습니다|적용했습니다)|연결해드렸/.test(a))flags.add('승인·처리 권한 확인')
  if(staff&&(human||reviewRequired))verified=true
  cited.push(...evidence)
  for(const [,page] of a.matchAll(/(\d+)쪽/g)){
    verified=true
    if(!cited.some(e=>String(e.place||'').startsWith(page+'쪽')&&(!a.includes('국내여행약관')||String(e.name).includes('국내여행약관'))))flags.add('인용 위치 확인')
  }
 }
 const satisfied=row.outcome.action==='해결 수용'
 const policy=flags.size?false:verified?true:null
 return {needs:[...needs],used:[...used],flags:[...flags],policy,satisfied,solved:satisfied&&!required&&policy===true,transfer:required?referred:null}
}
 return {read,record,analyze,evaluateDrill,clear:()=>localStorage.removeItem(key)}
})()
if(typeof module!=='undefined')module.exports=CallQuality
