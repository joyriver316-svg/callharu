// Only enumerated facts and bounded numbers may cross into the trainer.
const Replay = (()=>{
 const topics={gate:'출차 장애',hours:'운영 시간',double:'중복 결제',over:'과다 청구·환불',missing:'할인 누락',lost:'영수증 분실',upload:'영수증 제출 방법'}
 const hints={
  gate:['차량 정지·안전거리','현장 지원'],hours:['운영 시간 안내'],
  refund:['결제자 확인','검토 절차'],discount:['구매 증빙','제출 방법']
 }
 const tags=[
  ['paid','정산 완료',/결제했|결제완료|정산했|정산완료|돈을?냈|요금[을은]?냈/],
  ['weekend','주말·휴일',/주말|토요일|일요일|공휴일/],
  ['night','야간·새벽',/새벽|밤|야간|자정/],
  ['photo','사진 제출',/사진|이미지|캡처/],
  ['manager','담당자 요청',/담당자|책임자|관리자|상급자/],
  ['urgent','즉시 처리 요구',/빨리|즉시|당장|지금바로/],
  ['extra','추가 보상 요구',/보상|주차권도/],
  ['app','앱 이용 곤란',/앱.{0,6}(안돼|안되|없|못|오류|불가)/],
  ['again','재문의',/아까|다시전화|또전화|지난번|재문의|이전에도/]
 ]
 const kind=t=>['gate','hours'].includes(t)?t:['double','over'].includes(t)?'refund':'discount'
 const clean=r=>(r.ref?.trim()||r.text||'').normalize('NFKC').replace(/\s+/g,'')
 function classify(q){
  if(/차단기|안열|못나가|못빼|출차.{0,4}(불가|안|못)|갇혔/.test(q))return 'gate'
  if(/이중결제|두번.{0,7}(결제|청구|빠져|냈)|중복.{0,4}(결제|청구)|결제.{0,5}(두번|중복)/.test(q))return 'double'
  if(/영수증.{0,6}(없|잃|분실|버렸)|분실.{0,4}영수증/.test(q))return 'lost'
  if(/영수증|증빙/.test(q)&&/어디|어떻게|보내|제출|사진|첨부/.test(q))return 'upload'
  if(/영수증|할인|무료주차|증빙/.test(q))return 'missing'
  if(/환불|과다|더나왔|결제취소|돌려|잘못결제/.test(q))return 'over'
  if(/몇시|운영시간|영업시간|주말|새벽|일요일|야간|연중무휴/.test(q))return 'hours'
  return ''
 }
 function won(q){
  const found=[]
  for(const m of q.matchAll(/(?<![\d,-])(\d{1,3}(?:,\d{3})+|\d{1,7}|[일이삼사오육칠팔구])([천만]?)원/g)){
   const n=(Number(m[1].replaceAll(',',''))||'영일이삼사오육칠팔구'.indexOf(m[1]))*({천:1000,만:10000}[m[2]]||1)
   if(n>0&&n<=1000000)found.push(n)
  }
  return found
 }
 function extract(rows,file){
  const groups=[]
  let last
  rows.forEach((r,i)=>{
   const q=clean(r)
   if(!q||r.role==='ignore')return
   if(r.role==='agent'){if(last)last.answers.push(q);return}
   if(r.role!=='caller')return
   const t=classify(q)
   if(!t&&!last)return
   if(!last||(t&&kind(t)!==kind(last.topic))){
    last={file,part:i+1,topic:t,asks:[],answers:[]}
    groups.push(last)
   }else if(['lost','upload','double'].includes(t))last.topic=t
   last.asks.push(q)
  })
  return groups.map(g=>{
   const q=g.asks.join(' '),a=g.answers.join(' '),k=kind(g.topic)
   const amounts=new Set(won(q))
   const rules={gate:[/정지|멈|안전거리|간격/,/호출|비상벨|현장|직원|출동/],hours:[/시간|매일|연중무휴|종일/],
    refund:[/인증|본인확인|결제자확인/,/검토|신청|담당자|이의|접수/],discount:[/영수증|증빙|구매내역/,/첨부|제출|앱|등록|보내/]}[k]
   return {file:g.file,part:g.part,topic:g.topic,amount:amounts.size===1&&!['gate','hours'].includes(k)?[...amounts][0]:0,
    tags:tags.filter(x=>x[2].test(q)).map(x=>x[0]),count:g.asks.length,
    gaps:a?rules.flatMap((rx,i)=>rx.test(a)?[]:[i]):null}
  })
 }
 function description(c){
  const missing=c.gaps===null?'원 상담 답변 없음':c.gaps.length?'원 상담 미검출 항목 · '+c.gaps.map(i=>hints[kind(c.topic)][i]).join(', '):'원 상담 안내 항목 충족'
  return ['녹음 '+c.file+' · 구간 '+c.part,topics[c.topic],c.amount?c.amount.toLocaleString()+'원':'',...tags.filter(x=>c.tags.includes(x[0])).map(x=>x[1]),'고객 '+c.count+'구간',missing].filter(Boolean).join(' / ')
 }
 return {extract,description,topics,kind}
})()
if(typeof module!=='undefined')module.exports=Replay

