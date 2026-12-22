// Fields shared by manual registration and the customer booking form.
export const types={
 음식점:['식사','테이블','기본 식사','4인 테이블',60,10,'좌석 요청',['일반','유아 의자','룸 요청']],
 병원:['진료과','의료진','일반 진료','담당 의사',15,0,'진료 구분',['초진','재진'],'초진'],
 미용실:['시술','디자이너','커트','디자이너 1',60,0,'모발 길이',['기본','긴 머리'],'긴 머리'],
 네일아트:['시술','네일리스트','젤 네일','네일리스트 1',60,10,'기존 젤 제거',['제거 없음','젤 제거'],'젤 제거'],
 일반:['서비스','담당자','기본 서비스','담당자 1',60,0,'',[]]
}
export function kind(config){
 return config.policy.template || (config.revision ? '일반' : config.suggested) || '일반'
}
export function inputs(policy,values={},customer=false){
 const template=policy.template||'일반'
 const [,,,,,,label,choices,extra]=types[template]
 if(!label)return ''
 const party=template==='음식점'
 const selected=values.option||(!customer||party?choices[0]:'')
 return `<div class="${party?'sb-pair':'sb-field'}">
  ${party?`<label class="sb-field">방문 인원<input type="number" required min="${policy.minParty}" max="${policy.maxParty}" name="partySize" placeholder="${policy.minParty}~${policy.maxParty}명" value="${values.partySize||''}"></label>`:''}
  <label class="sb-field">${label}<select name="option" required>
  ${selected?'':'<option value="">선택하세요</option>'}
  ${choices.map(o=>`<option value="${o}" ${o===selected?'selected':''}>${o}${extra===o&&policy.extraMin?' (+'+policy.extraMin+'분)':''}</option>`).join('')}
  </select></label></div>`
}
export function selection(f){
 return {...(f.partySize?{partySize:Number(f.partySize.value)}:{}),...(f.option?{option:f.option.value}:{})}
}
export function info(snapshot){
 return [snapshot.partySize&&snapshot.partySize+'명',snapshot.option,snapshot.extraMin&&'+'+snapshot.extraMin+'분'].filter(Boolean).join(' · ')
}
export function daily(config,day){
 const rows=day.bookings.filter(b=>['confirmed','completed'].includes(b.status))
 const total=key=>rows.reduce((n,b)=>n+(b.snapshot[key]||0),0)
 const count=value=>rows.filter(b=>b.snapshot.option===value).length
 const {policy}=config
 switch(kind(config)){
  case '음식점':{
   const tables=policy.staff||[]
   const seats=tables.reduce((n,t)=>n+t.seats*t.units,0)
   const groups=rows.filter(b=>b.snapshot.partySize>=6).length
   return `방문 ${rows.length}팀 · ${total('partySize')}명 · 단체 ${groups}팀 · 총 ${seats}석`
  }
  case '병원':return `진료 ${rows.length}명 · 초진 ${count('초진')}명 · 재진 ${count('재진')}명`
  case '네일아트':return `시술 ${rows.length}건 · 젤 제거 ${count('젤 제거')}건 · 추가 ${total('extraMin')}분`
  case '미용실':return `시술 ${rows.length}건 · 긴 머리 ${count('긴 머리')}건 · 예상 매출 ${total('price').toLocaleString('ko-KR')}원`
  default:return ''
 }
}

// Physical seats in free tables at the displayed hour, independent of the chosen meal duration.
export function capacity(config,day,clock){
 if(kind(config)!=='음식점'||config.mode==='naver_manual')return ''
 const policy=config.policy
 const midnight=Date.parse(day.date+'T00:00:00+09:00')/1000
 const weekday=(new Date(day.date).getUTCDay()+6)%7
 if(policy.closedDates?.includes(day.date))return '<div class="sb-industry">임시 휴무일</div>'
 const open=(hours,t)=>hours?.[weekday]?.some(([a,b])=>a<=t&&t<b)
 const items=[]
 for(let m=0;m<1440;m+=30){
  const at=midnight+m*60,t=clock(at)
  if(!open(policy.hours,t))continue
  let seats=0
  for(const table of policy.staff){
   if(!open(table.hours,t)||day.blocks.some(b=>(!b.staffId||b.staffId===table.id)&&b.startAt<=at&&at<b.endAt))continue
   const used=day.bookings.filter(b=>b.staffId===table.id&&b.status==='confirmed'&&b.startAt<=at&&at<b.busyUntil).length
   seats+=Math.max(0,table.units-used)*table.seats
  }
  items.push(`<span>${t} · ${seats}석</span>`)
 }
 return items.length?`<details class="sb-capacity"><summary>시간대별 빈 테이블 좌석</summary><div>${items.join('')}</div></details>`:''
}
