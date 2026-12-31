// Fields shared by manual registration and the customer booking form.
export const types={
 음식점:['식사','테이블','기본 식사','4인 테이블',60,10,'좌석 요청',['일반','유아 의자','룸 요청']],
 병원:['진료과','의료진','일반 진료','담당 의사',15,0,'진료 구분',['초진','재진'],'초진'],
 미용실:['서비스','디자이너','커트','디자이너 1',60,0,'모발 길이',['기본','긴 머리'],'긴 머리'],
 네일아트:['서비스','네일리스트','젤 네일','네일리스트 1',60,10,'기존 젤 제거',['제거 없음','젤 제거'],'젤 제거'],
 일반:['서비스','담당자','기본 서비스','담당자 1',60,0,'',[]]
}
// Wording per industry. The five templates above are what the server validates;
// industries without one use '일반' and only differ in labels and first examples.
const desk={
 미용실:{book:'서비스 예약',items:[['커트',45],['펌',120],['염색',90]]},
 네일아트:{book:'서비스 예약',items:[['젤 네일',60],['기본 케어',40],['이달의 아트',90]]},
 음식점:{book:'테이블 예약',items:[['기본 식사',60]]},
 병원:{book:'진료 예약',done:'진료 완료',items:[['일반 진료',15],['검사',30]]},
 학원:{book:'상담 예약',done:'상담 완료',labels:['상담·수업','선생님','','상담 선생님',30,0],items:[['등록 상담',30],['레벨 테스트',60],['체험 수업',60]]},
 여행사:{book:'상담 예약',done:'상담 완료',labels:['상담 내용','담당자','','여행 상담 담당',30,0],items:[['국내여행 상담',30],['해외여행 상담',40],['단체여행 상담',60]]},
 숙박업:{book:'입실 예약',done:'입실 완료',labels:['객실 유형','객실','','101호',30,0],items:[['스탠다드 입실',30],['디럭스 입실',30],['가족실 입실',30]]},
 주차장:{book:'방문 접수',done:'처리 완료',labels:['업무','담당자','','관리실',20,0],items:[['정기권 신청',20],['요금 문의',20],['시설 점검',30]]},
 'CS 콜센터':{book:'콜백 예약',done:'통화 완료',labels:['문의 유형','상담원','','상담원 1',20,0],items:[['배송 문의',15],['교환·환불',20],['고장 접수',30]]}
}
// config.sector is added in the browser from the shop profile.
export function wording(config){
 const template=kind(config), name=template==='일반'&&desk[config.sector]?config.sector:template
 const {book='예약',done='방문 완료',labels,items=[]}=desk[name]||{}
 const [service,staff,example,person,duration,cleanup]=labels||types[template]
 return {book,done,service,staff,person,duration,cleanup,items:items.length?items:[[example,duration]]}
}
// The template to offer when the shop's industry changed after the booking setup.
export function outdated(config){
 const now=kind(config), next=config.suggested
 return config.revision&&next&&next!==now&&!(now==='네일아트'&&next==='미용실')?next:''
}
const replies={
 미용실:['원하시는 날짜와 서비스를 알려 주세요.','그 시간은 예약이 찼습니다. 다른 시간을 알려 주세요.'],
 네일아트:['원하시는 날짜와 디자인을 알려 주세요.','젤 제거가 필요하시면 함께 알려 주세요.'],
 음식점:['방문하실 날짜와 인원을 알려 주세요.','그 시간은 자리가 없습니다. 다른 시간을 알려 주세요.'],
 병원:['접수처로 전화해 주시면 확인해 드리겠습니다.','신분증을 가지고 방문해 주세요.'],
 학원:['학생의 학년과 상담 가능한 시간을 알려 주세요.','체험 수업 일정을 안내해 드리겠습니다.'],
 여행사:['출발 날짜와 인원을 알려 주세요.','예약하신 상품명을 알려 주세요.'],
 숙박업:['입실 날짜와 인원을 알려 주세요.','그 날짜는 객실이 모두 찼습니다.'],
 주차장:['정산기 옆 호출 버튼을 눌러 주세요.','관리실로 방문해 주시면 처리해 드리겠습니다.'],
 'CS 콜센터':['구매하신 날짜와 상품명을 알려 주세요.','홈페이지 주문 내역에서 신청해 주세요.']
}
export const quickReplies=sector=>[...(replies[sector]||[]),'전화 주시면 자세히 안내해 드리겠습니다.']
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
  case '네일아트':return `서비스 ${rows.length}건 · 젤 제거 ${count('젤 제거')}건 · 추가 ${total('extraMin')}분`
  case '미용실':return `서비스 ${rows.length}건 · 긴 머리 ${count('긴 머리')}건 · 예상 매출 ${total('price').toLocaleString('ko-KR')}원`
  default:return `${wording(config).book} ${rows.length}건 · ${wording(config).done} ${rows.filter(b=>b.status==='completed').length}건`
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
