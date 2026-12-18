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
   const item={...result,engine,project:Number(config?.projectId)||0,revision:Number(config?.revision)||0,time:Date.now(),complete}
   try{localStorage.setItem(key,JSON.stringify([item,...read()].slice(0,50)))}catch{result.storageError=true}
  }
  return result
 }
 return {read,record,analyze,clear:()=>localStorage.removeItem(key)}
})()
if(typeof module!=='undefined')module.exports=CallQuality
