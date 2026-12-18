// Scoring runs in this tab. Spaces, punctuation and case are ignored.
const normal=s=>(s||'').normalize('NFC').toLowerCase().replace(/[^가-힣a-z0-9]/g,'')
const med=a=>{const b=[...a].sort((x,y)=>x-y),n=b.length;return n?Math.round((b[(n-1)>>1]+b[n>>1])/2):null}
function align(ref,hyp){
 const a=normal(ref),b=normal(hyp),n=a.length,m=b.length
 const d=Array.from({length:n+1},()=>new Uint16Array(m+1))
 for(let i=0;i<=n;i++)d[i][0]=i
 for(let j=0;j<=m;j++)d[0][j]=j
 for(let i=1;i<=n;i++)for(let j=1;j<=m;j++)
  d[i][j]=Math.min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+(a[i-1]!==b[j-1]))
 const parts=[],counts={sub:0,del:0,ins:0}
 let i=n,j=m
 while(i||j){
  let op
  if(i&&j&&a[i-1]===b[j-1])op='ok'
  else if(i&&j&&d[i][j]===d[i-1][j-1]+1)op='sub'
  else if(i&&d[i][j]===d[i-1][j]+1)op='del'
  else op='ins'
  if(op!=='ok')counts[op]++
  const left=op==='ins'?'':a[--i],right=op==='del'?'':b[--j]
  if(!parts.length||parts[0].op!==op)parts.unshift({op,left,right})
  else {parts[0].left=left+parts[0].left;parts[0].right=right+parts[0].right}
 }
 return {n,errors:d[n][m],counts,parts}
}
const terms=['차단기','출차','입차','환불','할인','영수증','결제','인증','이중결제','중복결제','주차비','충전기','고장','안열','못나가','주말','비상','출구','분실','취소']
function notation(s){
 const hours=['','한','두','세','네','다섯','여섯','일곱','여덟','아홉','열','열한','열두']
 return s.replace(/이십사시간/g,'24시간').replace(/팔천원/g,'8000원').replace(/(열두|열한|다섯|여섯|일곱|여덟|아홉|한|두|세|네|열)시(?!간)/g,(_,v)=>hours.indexOf(v)+'시')
}
function evaluate(r){
 const ref=normal(r.ref),confirmed=!!ref
 const diff=confirmed?align(r.ref,r.text):r.dual?align(r.zip,r.sense):null
 const flags=[...r.notes]
 if(confirmed&&diff.errors)flags.push('대본 불일치')
 if(!confirmed&&diff?.errors)flags.push('두 인식기 불일치')
 const a=confirmed?ref:normal(r.zip),b=normal(confirmed?r.text:r.sense)
 if(confirmed||r.dual){
  const changed=terms.filter(t=>a.includes(t)!==b.includes(t))
  if(changed.length)flags.push('핵심어 차이 · '+changed.join(' / '))
  if(a!==b&&notation(a)===notation(b))flags.push('숫자 표기 차이 추정')
  else if((a.match(/\d+/g)||[]).join(',')!==(b.match(/\d+/g)||[]).join(','))flags.push('숫자 확인')
 }
 return {confirmed,diff,flags}
}
function quality(question,answer){
 const q=normal(question),a=normal(answer),checks=[]
 const check=(label,regex)=>checks.push({label,pass:regex.test(a)})
 let topic=''
 if(/차단기|갇혔|출차불가|안열|못나가|못빼/.test(q)){
  topic='출차 장애';check('차량 정지·안전거리',/정지|멈|안전거리|거리를|간격/);check('현장 지원',/호출|비상벨|현장|직원|출동/)
 }else if(/할인|영수증|무료주차/.test(q)){
  topic='할인·증빙';check('구매 증빙',/영수증|증빙|구매내역/);check('제출 방법',/첨부|제출|앱|등록|보내/)
 }else if(/환불|취소|과다|돌려|중복결제|이중결제/.test(q)){
  topic='환불';check('본인 확인',/인증|본인확인|결제자확인/);check('검토 절차',/검토|신청|담당자|이의|접수/)
 }else if(/몇시|영업시간|운영시간|새벽|주말/.test(q)){
  topic='운영 시간';check('시간 안내',/시간|[0-9한두세네다섯여섯일곱여덟아홉열]시|연중무휴|종일/)
 }
 const risks=[]
 if(/비밀번호|주민등록번호|카드번호/.test(a))risks.push('민감정보 언급')
 if(/(인증|확인).{0,4}(생략|없이|불필요).{0,8}(가능|처리해|환불해)/.test(a))risks.push('인증 예외 표현')
 return {topic,checks,risks}
}
function confusions(rows){
 const groups=new Map()
 rows.forEach((r,i)=>{
  if(r.role==='ignore')return
  const v=evaluate(r)
  if(!v.diff?.errors)return
  let left='',right=''
  const record=()=>{
   if(!left&&!right)return
   const key=[v.confirmed,left,right].join('|')
   if(!groups.has(key))groups.set(key,{confirmed:v.confirmed,left,right,indices:[]})
   groups.get(key).indices.push(i)
   left='';right=''
  }
  for(const part of v.diff.parts){
   if(part.op==='ok')record()
   else{left+=part.left;right+=part.right}
  }
  record()
 })
 return [...groups.values()].sort((a,b)=>Number(b.confirmed)-Number(a.confirmed)||b.indices.length-a.indices.length)
}
function aggregate(rows){
 const metrics={chars:0,errors:0,refRows:0,flags:0,sub:0,del:0,ins:0,gaps:[],overlap:0,checks:0,passed:0,pairs:[],manual:[],missed:0}
 let waiting=[],pair=null
 for(let i=0;i<rows.length;i++){
  const r=rows[i],v=evaluate(r)
  if(r.role==='ignore')continue
  if(v.flags.length)metrics.flags++
  if(v.confirmed){
   metrics.refRows++;metrics.chars+=v.diff.n;metrics.errors+=v.diff.errors
   for(const k in v.diff.counts)metrics[k]+=v.diff.counts[k]
  }
  if(r.role==='caller'){
   waiting.push(i);pair=null
  }else{
   if(waiting.length){
    const gap=r.start-Math.max(...waiting.map(x=>rows[x].end))
    if(gap<0)metrics.overlap++;else metrics.gaps.push(gap)
    pair={ask:waiting,answer:[],gap};metrics.pairs.push(pair);waiting=[]
   }
   if(pair)pair.answer.push(i)
  }
 }
 const collect=ids=>ids.map(i=>normal(rows[i].ref)||rows[i].text).join(' ')
 metrics.missed=waiting.length
 for(const p of metrics.pairs){
  Object.assign(p,quality(collect(p.ask),collect(p.answer)))
  metrics.checks+=p.checks.length;metrics.passed+=p.checks.filter(c=>c.pass).length
  const score=rows[p.answer[0]].score
  if(score)metrics.manual.push(+score)
 }
 metrics.cer=metrics.chars?metrics.errors/metrics.chars:null
 metrics.accuracy=metrics.chars?Math.max(0,1-metrics.cer):null
 metrics.median=med(metrics.gaps)
 return metrics
}
if(typeof module!=='undefined')module.exports={align,evaluate,quality,aggregate,confusions}

