'use strict'

/* Half-hour choices from 6 a.m. A saved time between them stays selectable. */
const timeName=t=>{const [h,m]=t.split(':').map(Number);return (h<12?'오전 ':'오후 ')+(h%12||12)+'시'+(m?' '+m+'분':'')}
function timeOptions(value){
 const times=Array.from({length:48},(_,i)=>String((6+(i>>1))%24).padStart(2,'0')+(i%2?':30':':00'))
 if(value&&!times.includes(value))times.unshift(value)
 return '<option value="">선택</option>'+times.map(t=>`<option value="${t}" ${t===value?'selected':''}>${timeName(t)}</option>`).join('')
}
const usualHours={
 음식점:['11:00-21:00','11:00-22:00','10:00-22:00','17:00-02:00'],
 병원:['09:00-18:00','09:00-19:00','09:30-18:30','10:00-19:00'],
 학원:['13:00-22:00','14:00-22:00','10:00-22:00','09:00-18:00'],
 여행사:['09:00-18:00','10:00-19:00','09:00-21:00'],
 'CS 콜센터':['09:00-18:00','10:00-19:00','09:00-21:00'],
 주차장:['06:00-22:00','07:00-23:00','08:00-22:00'],
 숙박업:['15:00-11:00','16:00-11:00','15:00-12:00','14:00-11:00']
}

/* What each industry registers. A field is [topic, label, customer question, options].
   The topic is the key the answer engine uses, so keep it when only the wording changes. */
const shopIndustries=(()=>{
 const pick=(choices,ph)=>({choices,ph})
 const list=(lead,rows,note)=>({list:{lead,rows},ph:note})
 const must=options=>({...options,must:true})
 const parking=['주차','주차','주차할 수 있나요?',pick({무료:'무료로 주차할 수 있습니다.','1시간 무료':'한 시간 무료로 주차할 수 있습니다.',유료:'유료 주차장을 이용할 수 있습니다.',불가:'전용 주차장이 없습니다. 가까운 공영 주차장을 이용해 주세요.'},'예) 건물 지하 주차장을 두 시간 무료로 이용할 수 있습니다.')]
 const booking=(ph='예) 전화와 네이버로 예약할 수 있습니다.')=>['예약 방법','예약 방법','예약은 어떻게 하나요?',must(pick({전화:'전화로 예약할 수 있습니다.','전화·네이버':'전화와 네이버로 예약할 수 있습니다.','예약 없이 방문':'예약 없이 방문하시면 됩니다.'},ph))]
 const change=['예약 변경','예약 변경','예약 시간을 바꿀 수 있나요?',pick({'전날까지':'예약 전날까지 전화로 변경할 수 있습니다.','당일 가능':'당일에도 예약 시간 전까지 전화로 변경할 수 있습니다.'},'예) 예약 전날까지 전화로 변경할 수 있습니다.')]
 const pets=['반려동물','반려동물','반려동물과 함께 가도 되나요?',pick({가능:'반려동물과 함께 이용할 수 있습니다.',불가:'반려동물은 함께 입장할 수 없습니다.'},'예) 야외 좌석에서만 함께할 수 있습니다.')]
 const hours=(label,verb,closed='휴무일')=>[
  ['영업시간',label,`${label.replace(/ ?시간$/,'')} 시간이 어떻게 되나요?`.replace('영업 시간','영업시간'),must({hours:verb,ph:'예) 평일 오전 10시부터 오후 8시까지 '+verb})],
  ['휴무일',closed,'쉬는 날이 언제예요?',must({days:true,ph:'예) 매주 화요일은 쉽니다.'})]]
 const pause=(label='브레이크타임')=>['브레이크타임',label,label+'이 있나요?',pick({없음:label+'은 없습니다.','12~1시':label+'은 낮 12시부터 오후 1시까지입니다.','3~5시':label+'은 오후 3시부터 5시까지입니다.'},`예) ${label}은 오후 1시부터 2시까지입니다.`)]
 return {
  미용실:{place:'매장',steps:[
   ['영업시간','언제 방문할 수 있는지 알려 주세요.',hours('영업시간','영업합니다.')],
   ['서비스가격','가장 많이 물어보는 서비스부터 적어 주세요.',[
    ['서비스 가격','서비스 가격','서비스 가격은 얼마인가요?',must(list('',['커트','펌','염색'],'예) 커트 25,000원, 펌 90,000원부터입니다.'))],
    ['소요 시간','서비스 시간','서비스는 얼마나 걸리나요?',{ph:'예) 커트는 40분, 펌은 2시간 정도 걸립니다.'}],
    ['디자이너','디자이너 지정','디자이너를 지정할 수 있나요?',pick({가능:'원하는 디자이너를 지정할 수 있습니다.',불가:'디자이너 지정은 받지 않습니다.'},'예) 예약할 때 원하는 디자이너를 말씀해 주세요.')]]],
   ['예약과 방문','예약부터 방문까지 자주 묻는 내용입니다.',[booking(),
    ['당일 예약','당일 예약','오늘 바로 갈 수 있나요?',pick({가능:'빈 시간이 있으면 당일에도 예약할 수 있습니다.',불가:'당일 예약은 받지 않습니다.'},'예) 방문 두 시간 전까지 전화해 주세요.')],
    change,['예약 취소','취소와 예약금','취소하면 예약금을 돌려받나요?',{ph:'예) 전날까지 취소하면 예약금을 모두 돌려드립니다.'}],parking]]]},
  네일아트:{place:'매장',steps:[
   ['영업시간','언제 방문할 수 있는지 알려 주세요.',hours('영업시간','영업합니다.')],
   ['네일과 가격','기본 서비스와 추가 비용을 구분해 주세요.',[
    ['네일 종류','네일 종류와 가격','네일 가격은 얼마인가요?',must(list('',['기본 케어','젤 네일','이달의 아트'],'예) 젤 네일 50,000원, 기본 케어 20,000원입니다.'))],
    ['젤 제거','젤 제거','다른 곳에서 한 젤도 제거해 주나요?',pick({무료:'네일을 새로 받으시면 젤 제거는 무료입니다.',유료:'젤 제거는 추가 비용이 있습니다.'},'예) 타 매장 젤 제거는 10,000원입니다.')],
    ['소요 시간','서비스 시간','서비스는 얼마나 걸리나요?',{ph:'예) 젤 네일은 1시간 30분 정도 걸립니다.'}]]],
   ['예약과 관리','예약과 서비스 후 관리 내용입니다.',[booking(),change,
    ['보수 안내','서비스 후 보수','떨어지면 다시 해 주나요?',pick({'7일 무료':'서비스 후 7일 안에는 무료로 보수해 드립니다.',유료:'보수는 상태를 확인한 뒤 비용을 안내합니다.'},'예) 7일 안에 방문하시면 무료로 보수해 드립니다.')],parking]]]},
  음식점:{place:'매장',steps:[
   ['영업시간','마지막 주문 시간까지 적으면 좋아요.',[...hours('영업시간','영업합니다.'),pause(),
    ['마지막 주문','마지막 주문','마지막 주문은 몇 시인가요?',{ph:'예) 마지막 주문은 저녁 8시 30분입니다.'}]]],
   ['메뉴와 포장','대표 메뉴 서너 가지면 충분합니다.',[
    ['대표 메뉴','대표 메뉴','대표 메뉴가 뭔가요?',must(list('대표 메뉴는 ',['메뉴 1','메뉴 2','메뉴 3'],'예) 대표 메뉴는 김치찌개 9,000원입니다.'))],
    ['포장','포장','포장도 되나요?',pick({가능:'모든 메뉴를 포장할 수 있습니다.',불가:'포장은 하지 않습니다.'},'예) 포장할 수 있으며 20분 정도 걸립니다.')],
    ['배달','배달','배달도 하나요?',pick({가능:'배달 앱에서 주문할 수 있습니다.',불가:'배달은 하지 않습니다.'},'예) 배달의민족에서 주문할 수 있습니다.')]]],
   ['예약과 이용','단체와 가족 손님이 자주 묻는 내용입니다.',[booking(),
    ['단체 예약','단체 예약','단체로 예약할 수 있나요?',{ph:'예) 최대 20명까지 하루 전에 예약해 주세요.'}],parking,
    ['유아 의자','유아 의자','유아 의자가 있나요?',pick({있음:'유아 의자가 준비되어 있습니다.',없음:'유아 의자는 준비되어 있지 않습니다.'})],pets]]]},
  병원:{place:'병원',steps:[
   ['진료 시간','점심시간과 접수 마감을 함께 안내합니다.',[...hours('진료 시간','진료합니다.','휴진일'),pause('점심시간'),
    ['접수 마감','접수 마감','접수는 몇 시까지 하나요?',pick({'30분 전':'진료 종료 30분 전에 접수를 마감합니다.','1시간 전':'진료 종료 1시간 전에 접수를 마감합니다.'},'예) 평일 접수는 오후 5시 30분에 마감합니다.')]]],
   ['진료 안내','증상 상담과 진단은 AI가 답하지 않습니다.',[
    ['진료 과목','진료 과목','어떤 진료를 하나요?',must({ph:'예) 내과와 소아청소년과를 진료합니다.'})],
    booking('예) 전화로 예약하거나 바로 방문해 접수할 수 있습니다.'),
    ['준비 서류','방문할 때 준비물','처음 가는데 뭘 가져가나요?',pick({신분증:'신분증을 가지고 방문해 주세요.'},'예) 신분증과 진료의뢰서를 가져와 주세요.')],
    ['응급 상황','응급 상황 안내','응급 상황이면 어떻게 하나요?',pick({'119 안내':'응급 상황이면 바로 119에 전화하거나 가까운 응급실로 가 주세요.'},'응급 상황에서 안내할 내용을 적어 주세요.')]]],
   ['방문과 서류','접수처로 자주 걸려오는 문의입니다.',[
    ['서류 발급','서류 발급','진료 확인서는 어떻게 받나요?',{ph:'예) 본인이 신분증을 가지고 원무과에 방문해 주세요.'}],change,parking]]]},
  학원:{place:'학원',steps:[
   ['운영시간','전화 상담이 가능한 시간을 적어 주세요.',hours('운영시간','운영합니다.')],
   ['수업과 수강료','과목이나 반별로 나눠 적어 주세요.',[
    ['대상 학년','대상 학년','몇 학년부터 다닐 수 있나요?',must({ph:'예) 초등학교 3학년부터 중학교 3학년까지입니다.'})],
    ['수강료','과목별 수강료','수강료는 얼마인가요?',must(list('한 달 수강료는 ',['초등반','중등반','고등반'],'예) 한 달 수강료는 초등반 200,000원입니다.'))],
    ['수업 시간','수업 시간','수업은 몇 시에 하나요?',{ph:'예) 초등반은 오후 3시, 중등반은 오후 5시에 시작합니다.'}]]],
   ['등록과 통학','등록을 망설이는 학부모가 자주 묻습니다.',[
    ['체험 수업','체험 수업','체험 수업을 들을 수 있나요?',pick({무료:'첫 체험 수업은 무료입니다.',없음:'체험 수업은 운영하지 않습니다.'},'예) 무료 체험은 한 번 가능합니다.')],
    ['등록 방법','등록 방법','수강 신청은 어떻게 하나요?',{ph:'예) 방문 상담과 레벨 테스트 후 등록할 수 있습니다.'}],
    ['셔틀버스','셔틀버스','셔틀버스가 있나요?',pick({운행:'셔틀버스를 운행합니다. 노선은 상담할 때 안내해 드립니다.',없음:'셔틀버스는 운행하지 않습니다.'})],
    ['결석과 보강','결석과 보강','결석하면 보강해 주나요?',{ph:'예) 하루 전에 알려 주시면 보강 수업을 잡아 드립니다.'}],
    ['환불','수강료 환불','중간에 그만두면 환불되나요?',{ph:'우리 학원의 환불 기준을 적어 주세요.'}],parking]]]},
  여행사:{place:'여행사',steps:[
   ['상담 시간','전화 상담이 가능한 시간을 적어 주세요.',hours('상담 시간','상담합니다.')],
   ['상품과 결제','돈과 날짜는 정확하게 적어 주세요.',[
    ['대표 상품','대표 상품','어떤 여행 상품이 있나요?',must(list('대표 상품은 ',['상품 1','상품 2','상품 3'],'예) 대표 상품은 제주 2박 3일 390,000원부터입니다.'))],
    ['계약금','계약금','계약금은 얼마인가요?',{ph:'예) 예약할 때 여행요금의 10퍼센트를 내시면 됩니다.'}],
    ['잔금','잔금 납부','잔금은 언제까지 내나요?',must({ph:'예) 잔금은 출발 7일 전까지 내시면 됩니다.'})],
    ['기한 연장','납부 기한 연장','납부 기한을 연장할 수 있나요?',pick({'담당자 확인':'납부 기한 연장은 담당자가 확인한 뒤 안내해 드립니다.'},'예) 담당자가 확인한 뒤 안내해 드립니다.')]]],
   ['취소와 출발','취소 기준과 출발 전 준비 사항입니다.',[
    ['여행 취소','취소와 환불','취소하면 환불되나요?',must({ph:'우리 여행사의 취소 수수료 기준을 적어 주세요.'})],
    ['준비물','출발 전 준비물','뭘 준비해야 하나요?',{ph:'예) 해외여행은 유효기간이 6개월 이상 남은 여권이 필요합니다.'}],
    ['집합 안내','집합 장소와 시간','어디로 몇 시까지 가면 되나요?',{ph:'예) 집합 장소는 출발 3일 전에 문자로 안내합니다.'}],parking]]]},
  숙박업:{place:'숙소',steps:[
   ['입실과 퇴실','시간을 고르면 안내 문장이 만들어집니다.',[
    ['입퇴실','입실·퇴실 시간','체크인은 몇 시부터인가요?',must({stay:true,ph:'예) 오후 3시부터 입실, 다음 날 오전 11시까지 퇴실입니다.'})],
    ['늦은 입실','늦은 입실','밤늦게 도착해도 되나요?',pick({가능:'늦게 도착하셔도 입실할 수 있습니다. 미리 전화해 주세요.',불가:'정해진 시간 이후에는 입실이 어렵습니다.'},'예) 밤 10시 이후 도착하시면 미리 전화해 주세요.')],
    ['짐 보관','짐 보관','입실 전에 짐을 맡길 수 있나요?',pick({가능:'입실 전과 퇴실 후에 짐을 맡길 수 있습니다.',불가:'짐 보관은 어렵습니다.'})]]],
   ['객실과 조식','객실별 요금은 1박 기준으로 적어 주세요.',[
    ['객실 요금','객실과 1박 요금','1박에 얼마인가요?',must(list('1박 요금은 ',['스탠다드','디럭스','가족실'],'예) 1박 요금은 스탠다드 90,000원부터입니다.'))],
    ['인원 추가','인원 추가','한 명 더 가도 되나요?',{ph:'예) 기준 2명이며 추가 1명당 20,000원입니다.'}],
    ['조식','조식','아침 식사가 있나요?',pick({무료:'조식은 무료로 제공합니다.',없음:'조식은 제공하지 않습니다.'},'예) 오전 7시부터 9시까지 1층 식당에서 제공합니다.')]]],
   ['예약과 이용 규칙','취소 기준은 꼭 적어 주세요.',[booking(),
    ['예약 취소','취소와 환불','예약을 취소하면 환불되나요?',must({ph:'예) 입실 7일 전까지 취소하면 전액 환불됩니다.'})],parking,pets,
    ['취사와 바비큐','취사와 바비큐','바비큐를 할 수 있나요?',pick({가능:'바비큐를 이용할 수 있습니다. 미리 신청해 주세요.',불가:'취사와 바비큐는 할 수 없습니다.'})]]]]},
  주차장:{place:'주차장',steps:[
   ['운영시간','24시간 운영이면 버튼 하나로 끝납니다.',hours('운영시간','운영합니다.')],
   ['요금과 할인','기본 요금과 추가 요금을 나눠 적어 주세요.',[
    ['요금','주차 요금','주차 요금은 얼마인가요?',must(list('',['최초 30분','추가 10분','하루 최대'],'예) 최초 30분 무료, 추가 10분 500원입니다.'))],
    ['할인','할인 방법','주차 할인은 어떻게 받나요?',{ph:'예) 이용하신 매장에서 차량 번호로 할인을 등록해 주세요.'}],
    ['정기권','정기권','월 정기권이 있나요?',pick({없음:'정기권은 판매하지 않습니다.'},'예) 월 정기권은 120,000원이며 관리실에서 신청합니다.')],
    ['결제 방법','결제 방법','카드로 결제할 수 있나요?',pick({'카드만':'무인 정산기에서 카드로만 결제할 수 있습니다.','카드·현금':'카드와 현금으로 결제할 수 있습니다.'})]]],
   ['이용과 문제 해결','급한 전화가 많은 내용이라 꼭 확인해 주세요.',[
    ['출차 장애','차단기가 안 열릴 때','차단기가 열리지 않아요.',must(pick({'호출 버튼':'차량을 멈추고 정산기 옆 호출 버튼을 눌러 주세요.'},'예) 정산기 옆 호출 버튼을 눌러 주세요.'))],
    ['입차 제한','입차 제한','큰 차도 들어갈 수 있나요?',{ph:'예) 높이 2.1미터 이하 차량만 들어올 수 있습니다.'}],
    ['전기차 충전','전기차 충전','전기차 충전기가 있나요?',pick({있음:'전기차 충전기가 있습니다.',없음:'전기차 충전기는 없습니다.'})]]]]},
  'CS 콜센터':{place:'고객센터',remote:true,steps:[
   ['상담 시간','상담원이 연결되는 시간을 적어 주세요.',[...hours('상담 시간','상담합니다.'),pause('점심시간')]],
   ['주문과 배송','주문 번호가 필요한 문의는 담당자에게 남깁니다.',[
    ['배송','배송 기간','주문하면 언제 오나요?',must({ph:'예) 결제 후 2일에서 3일 안에 도착합니다.'})],
    ['배송비','배송비','배송비는 얼마인가요?',{ph:'예) 배송비는 3,000원이며 5만 원 이상은 무료입니다.'}],
    ['배송 조회','배송 조회','제 주문은 어디까지 왔나요?',{ph:'예) 홈페이지 주문 내역에서 배송 조회를 눌러 주세요.'}]]],
   ['교환·환불·상담','본인 확인이 필요한 처리는 접수만 받습니다.',[
    ['취소·환불','취소와 환불','환불은 어떻게 하나요?',must({ph:'예) 받은 날부터 7일 안에 홈페이지에서 신청해 주세요.'})],
    ['교환','교환','다른 상품으로 바꿀 수 있나요?',{ph:'우리 회사의 교환 기준과 배송비를 적어 주세요.'}],
    ['고장 접수','고장 접수','고장 났는데 어떻게 하나요?',{ph:'예) 구매 날짜와 증상을 남겨 주시면 담당자가 연락드립니다.'}],
    ['상담원','상담원 연결','상담원과 통화하고 싶어요.',must(pick({'연락처 접수':'성함과 연락처를 남겨 주시면 상담원이 연락드립니다.'},'예) 연락처를 남겨 주시면 상담원이 연락드립니다.'))]]]]}
 }
})()

async function localShopHome(body,profile){
 body.innerHTML='<p role="status">가게 정보를 불러오고 있습니다…</p>'
 let state
 try{state=await api('shop',{action:'load'})}
 catch(e){body.textContent=e.message;return}
 if(!body.isConnected)return
 const call=(action,more={})=>api('shop',{action,account:state.account,revision:state.revision,...more})
 const greetings={
  first:{기본형:'안녕하세요. {가게}입니다. 무엇을 도와드릴까요?',친절형:'반갑습니다. {가게}에 전화 주셔서 감사합니다. 무엇을 도와드릴까요?','AI 안내형':'안녕하세요. {가게} AI 전화 도우미입니다. 편하게 말씀해 주세요.'},
  last:{기본형:'감사합니다. 좋은 하루 보내세요.',친절형:'이용해 주셔서 감사합니다. 오늘도 행복한 하루 보내세요.',방문형:'전화 주셔서 감사합니다. 방문하시면 뵙겠습니다.'}}
 const data={shop:profile.shop,sector:profile.sector,voice:profile.voice||'F1',first:profile.devStyle?.greeting||'',last:'',...state.values}
 // The account name wins when someone signed up under another name than the saved answers.
 if(data.shop!==profile.shop){
  for(const key of ['first','last'])if(data[key])data[key]=data[key].replaceAll(data.shop,()=>profile.shop)
  data.shop=profile.shop
 }
 // The voice screen in Settings writes the same greeting, and calls use that one.
 if(profile.devStyle?.greeting)data.first=profile.devStyle.greeting
 if(profile.devStyle)data.voice=profile.voice
 const saved=(state.values?state.rules:profile.rules)||[]
 for(const [topic,answer] of saved)if(topic!=='가게 이름')data['r_'+topic]=answer
 // Shops saved before the rename keep their price list.
 for(const k of ['l_','r_'])if(data[k+'시술 가격']){data[k+'서비스 가격']??=data[k+'시술 가격'];delete data[k+'시술 가격']}
 const info=()=>shopIndustries[data.sector]||shopIndustries.미용실
 const address=()=>['위치',info().remote?'주소 (선택)':'주소와 찾아오는 길','어디에 있나요?',{must:!info().remote,ph:'예) 하루역 2번 출구에서 걸어서 3분 거리입니다.'}]
 const fields=()=>[address(),...info().steps.flatMap(s=>s[2])]
 // Anything saved under another name stays editable as the owner's own question.
 const own={[data.sector]:saved.filter(([t])=>!['가게 이름','추가 안내','시술 가격'].includes(t)&&!fields().some(f=>f[0]===t))
  .map(([topic,answer,question])=>({topic,question:question||topic,answer}))}
 const customs=()=>own[data.sector]||=[]
 const known=()=>new Set(fields().map(f=>f[0]).concat('추가 안내'))
 const entries=()=>Object.keys(data).filter(k=>/^[rl]_/.test(k))
 for(const k of entries())if(!known().has(k.slice(2)))delete data[k]
 // Only facts about the place survive a change of industry. The rest comes back if the owner switches back.
 const shared=['위치','영업시간','휴무일','주차'],drafts={}
 function changeSector(next){
  drafts[data.sector]={}
  for(const k of entries())if(!shared.includes(k.slice(2))){drafts[data.sector][k]=data[k];delete data[k]}
  data.sector=next
  data.setup=''
  Object.assign(data,drafts[next])
  const verb=fields().find(f=>f[3].hours)?.[3].hours
  if(verb&&data['r_영업시간'])data['r_영업시간']=data['r_영업시간'].replace(/(영업|진료|운영|상담)합니다\./,verb)
 }
 const filled=topic=>Boolean(data['r_'+topic]?.trim())
 const fillName=text=>text.replace('{가게}',()=>data.shop.trim()||'우리 가게')
 const styles={}
 for(const key of ['first','last']){
  if(!data[key])data[key]=fillName(greetings[key].기본형)
  styles[key]=Object.keys(greetings[key]).find(k=>fillName(greetings[key][k])===data[key])||''
 }
 let step=0,dirty=false,busy=false,serial=0,context='',hadSector=state.values?.sector
 body.dirty=()=>dirty
 body.saving=()=>busy
 body.draftLabel='우리 가게 정보'

 const steps=()=>[
  {title:'기본 정보',help:'업종을 고르면 다음 단계가 업종에 맞게 바뀝니다.',fields:[address()],done:()=>Boolean(data.shop.trim())&&(info().remote||filled('위치'))},
  ...info().steps.map(([title,help,list])=>({title,help,fields:list,done:()=>list.filter(f=>f[3].must).every(f=>filled(f[0]))})),
  {title:'추가 질문',help:'앞에서 다루지 않은 질문을 자유롭게 더해 주세요. 없으면 넘어가도 됩니다.',fields:[],kind:'custom',optional:true,done:()=>customs().some(c=>c.answer.trim())||filled('추가 안내')},
  {title:'인사말',help:'전화를 받을 때와 끊을 때 하는 말입니다.',fields:[],kind:'greeting',done:()=>Boolean(data.first.trim()&&data.last.trim())},
  {title:'확인과 테스트',help:'등록한 내용을 확인하고 손님처럼 질문해 보세요.',fields:[],kind:'review',done:()=>data.setup==='done'}
 ]
 function rules(){
  const rows=[{topic:'가게 이름',answer:data.shop.trim()+'입니다.',question:'가게 이름이 뭔가요?'}]
  for(const [topic,,question] of fields())if(filled(topic))rows.push({topic,answer:data['r_'+topic].trim(),question})
  for(const c of customs())if(c.question.trim()&&c.answer.trim())rows.push({topic:c.topic||c.question.trim().replace(/[?？.]+$/,'').slice(0,40),answer:c.answer.trim(),question:c.question.trim()})
  if(filled('추가 안내'))rows.push({topic:'추가 안내',answer:data['r_추가 안내'].trim(),question:'그 밖에 알아둘 게 있나요?'})
  return rows
 }
 function problem(){
  if(!data.shop.trim())return [0,`${info().place} 이름을 입력해 주세요.`]
  const last=steps().length-1
  if(!data.first.trim()||!data.last.trim())return [last-1,'인사말을 입력해 주세요.']
  const half=customs().some(c=>Boolean(c.question.trim())!==Boolean(c.answer.trim()))
  if(half)return [last-2,'추가 질문은 질문과 답변을 모두 입력해 주세요.']
  const topics=rules().map(r=>r.topic)
  if(new Set(topics).size!==topics.length)return [last-2,'같은 질문이 두 번 등록되어 있습니다.']
  if(topics.length>50)return [last-2,'질문은 50개까지 등록할 수 있습니다.']
  const long=fields().find(([t])=>(data['l_'+t]||'').length>300||(data['r_'+t]||'').length>300)
  if(long)return [steps().findIndex(s=>s.fields.some(f=>f[0]===long[0])),long[1]+' 내용이 너무 깁니다. 줄여 주세요.']
 }
 async function save(next){
  if(busy)return
  if(stopMic)return toast('녹음을 마친 후 저장해 주세요.')
  const wrong=problem()
  if(wrong){open(wrong[0]);return toast(wrong[1])}
  if(hadSector&&data.sector!==hadSector&&!confirm(`업종을 ${hadSector}에서 ${data.sector}(으)로 바꿀까요?\n주소·영업시간·휴무일·주차만 남고 이전 업종에 입력한 내용은 지워집니다. 이전 업종의 상담 자료는 일시 중지됩니다.`))return
  if(next===steps().length-1)data.setup='done'
  const values=Object.fromEntries(Object.entries(data).filter(([k,v])=>typeof v==='string'&&(v.trim()||!/^[rl]_/.test(k))))
  busy=true;serial++;label('저장 중…')
  root.querySelectorAll('.suFoot button').forEach(b=>b.disabled=true)
  try{
   const r=await call('save',{values,rules:rules()})
   state.revision=r.revision;hadSector=data.sector;dirty=false
   label('저장됨')
   if(me.profile.devStyle&&(me.profile.devStyle.greeting!==data.first||me.profile.voice!==data.voice)){
    await refreshMe()
    const {voice,speed,devStyle}=me.profile
    await api('dev-style',{action:'save',tone:devStyle.tone,greeting:data.first,voice:data.voice,speed,before:[voice,speed,devStyle]})
    await refreshMe()
   }
   if(me.profile.shop!==data.shop||me.profile.sector!==data.sector){
    await refreshMe().catch(()=>{})
    if($('ownerAccount'))$('ownerAccount').textContent=me.profile.shop
   }
   if(next!=null)open(next)
  }catch(e){label('저장 실패');toast(e.message)}
  finally{busy=false;root.querySelectorAll('.suFoot button').forEach(b=>b.disabled=false)}
 }
 const label=text=>{root.querySelector('#suState').textContent=text}
 function changed(){dirty=true;context='';label('저장 전');rail();preview()}

 /* Sentences are always visible and editable; the controls above them only write the first draft. */
 const clock=timeName
 const readClock=text=>[...(text||'').matchAll(/(오전|오후) (\d{1,2})시(?: (\d{1,2})분)?/g)].slice(0,2)
  .map(([,half,h,m])=>String(h%12+(half==='오후'?12:0)).padStart(2,'0')+':'+String(m||0).padStart(2,'0'))
 const won=t=>/^\d[\d,]*$/.test(t.trim())?Number(t.replaceAll(',','')).toLocaleString('ko-KR')+'원':t.trim()
 const rowsOf=topic=>(data['l_'+topic]||'').split('\n').filter(Boolean).map(r=>r.split('\t'))
 const timePair=(topic,a,b,o)=>{
  const [from='',to='']=readClock(data['r_'+topic])
  const usual=usualHours[data.sector]||['10:00-20:00','10:00-21:00','11:00-20:00','09:00-19:00']
  return `<div class="suChips suHours">${usual.map(p=>{const [x,y]=p.split('-');return `<button type="button" data-hours="${p}">${o.stay?`${clock(x)} 입실 · ${clock(y)} 퇴실`:`${clock(x)} ~ ${clock(y)}`}</button>`}).join('')}${o.hours?'<button type="button" data-always>24시간</button>':''}</div>
   <div class="suTimes" data-times><span>직접 고르기</span><select data-from aria-label="${a} 시간">${timeOptions(from)}</select><i>${o.stay?a:'부터'}</i><select data-to aria-label="${b} 시간">${timeOptions(to)}</select><i>${o.stay?b:'까지'}</i></div>`
 }
 const itemRow=(name='',price='',hint='')=>`<div class="suItem"><input data-name aria-label="항목" maxlength="30" value="${esc(name)}" placeholder="${esc(hint||'항목')}"><input data-price aria-label="금액" maxlength="30" value="${esc(price)}" placeholder="금액"><button type="button" data-drop aria-label="항목 삭제">×</button></div>`
 function fieldHtml([topic,title,,o]){
  let tools=''
  if(o.hours)tools=timePair(topic,'시작','종료',o)
  if(o.stay)tools=timePair(topic,'입실','퇴실',o)
  if(o.days)tools='<div class="suChips suDays">'+[...'월화수목금토일'].map(d=>`<button type="button" data-day="${d}요일">${d}</button>`).join('')+'<button type="button" data-day="공휴일">공휴일</button><button type="button" data-open>연중무휴</button></div>'
  if(o.choices)tools='<div class="suChips">'+Object.entries(o.choices).map(([k,text])=>`<button type="button" data-text="${esc(text)}">${esc(k)}</button>`).join('')+'</div>'
  if(o.list){
   const rows=rowsOf(topic)
   tools='<div class="suItems">'+(rows.length?rows.map(r=>itemRow(...r)):o.list.rows.map(h=>itemRow('','',h))).join('')+'</div><button type="button" class="suAdd" data-more>＋ 항목 추가</button>'
  }
  return `<div class="suField" data-topic="${esc(topic)}"><strong class="suLabel" id="t_${esc(topic).replaceAll(' ','_')}">${esc(title)}${o.must?'':' <small>선택</small>'}</strong>${tools}
   <label class="suSay">${tools?'<span>AI가 할 말</span>':''}<textarea rows="1" maxlength="300" aria-label="${esc(title)} 안내" placeholder="${esc(o.ph||'손님에게 안내할 내용을 적어 주세요.')}">${esc(data['r_'+topic]||'')}</textarea></label></div>`
 }
 const grow=t=>{t.style.height='auto';t.style.height=t.scrollHeight+2+'px'}
 function wireField(node,[topic,,,o]){
  const say=node.querySelector('textarea')
  const press=()=>{
   for(const b of node.querySelectorAll('[data-text]'))b.setAttribute('aria-pressed',b.dataset.text===say.value)
   for(const b of node.querySelectorAll('[data-day]'))b.setAttribute('aria-pressed',/쉽니다|휴/.test(say.value)&&say.value.includes(b.dataset.day))
   const pair=readClock(say.value).join('-')
   for(const b of node.querySelectorAll('[data-hours]'))b.setAttribute('aria-pressed',b.dataset.hours===pair)
   node.querySelector('[data-open]')?.setAttribute('aria-pressed',say.value.includes('연중무휴'))
   node.querySelector('[data-always]')?.setAttribute('aria-pressed',say.value.startsWith('24시간'))
  }
  const write=text=>{say.value=data['r_'+topic]=text;grow(say);press();changed()}
  say.oninput=()=>{data['r_'+topic]=say.value;grow(say);press();changed()}
  node.onclick=e=>{
   const b=e.target.closest('button')
   if(!b)return
   if(b.dataset.text)write(say.value===b.dataset.text?'':b.dataset.text)
   if('always' in b.dataset){node.querySelectorAll('select').forEach(t=>t.value='');write('24시간 '+o.hours)}
   if(b.dataset.hours){
    const pair=b.dataset.hours.split('-')
    node.querySelectorAll('select').forEach((t,i)=>t.value=pair[i])
    fromTimes()
   }
   if('open' in b.dataset)write('연중무휴입니다.')
   if(b.dataset.day){
    const on=[...node.querySelectorAll('[data-day]')].filter(x=>(x.getAttribute('aria-pressed')==='true')!==(x===b)).map(x=>x.dataset.day)
    write(on.length?(on[0]==='공휴일'?'':'매주 ')+on.join(', ')+'은 쉽니다.':'')
   }
   if('more' in b.dataset){
    node.querySelector('.suItems').insertAdjacentHTML('beforeend',itemRow())
    node.querySelector('.suItem:last-child input').focus()
   }
   if('drop' in b.dataset){b.parentElement.remove();items()}
  }
  const times=node.querySelector('[data-times]')
  if(times)times.onchange=fromTimes
  function fromTimes(){
   const from=times.querySelector('[data-from]').value,to=times.querySelector('[data-to]').value
   if(!from||!to)return
   write(o.stay?`${clock(from)}부터 입실, 다음 날 ${clock(to)}까지 퇴실입니다.`:from===to?'24시간 '+o.hours:`${clock(from)}부터 ${to<from?'다음 날 ':''}${clock(to)}까지 ${o.hours}`)
  }
  function items(){
   const rows=[...node.querySelectorAll('.suItem')].map(r=>[r.querySelector('[data-name]').value.trim(),won(r.querySelector('[data-price]').value)]).filter(r=>r[0])
   data['l_'+topic]=rows.map(r=>r.join('\t')).join('\n')
   write(rows.length?o.list.lead+rows.map(r=>r.filter(Boolean).join(' ')).join(', ')+'입니다.':'')
  }
  const table=node.querySelector('.suItems')
  if(table){
   table.oninput=items
   table.onchange=e=>{if('price' in e.target.dataset)e.target.value=won(e.target.value)}
  }
  press();grow(say)
 }

 body.innerHTML=`<div id="shopSetup">
  <header class="suHead"><div><h1></h1><p></p></div><span id="suState" role="status">${state.values?'저장됨':'입력 전'}</span></header>
  <div class="suGrid"><nav class="suRail" aria-label="등록 단계"></nav>
  <form class="suCard" novalidate><div class="suTitle"><h2 tabindex="-1"></h2><p></p></div><div class="suBody"></div>
  <div class="suFoot"><button type="button" data-prev>이전</button><button type="submit" class="primary"></button></div></form>
  <aside class="suSide" aria-label="답변 미리보기"></aside></div></div>`
 const root=$('shopSetup'),form=root.querySelector('form'),main=root.querySelector('.suBody'),side=root.querySelector('.suSide')

 function rail(){
  const all=steps(),ready=all.slice(0,-1).filter(s=>!s.optional),done=ready.filter(s=>s.done()).length
  root.querySelector('.suHead h1').textContent=data.shop.trim()||'우리 가게'
  root.querySelector('.suHead p').textContent=data.sector+' · 필수 단계 '+ready.length+'개 중 '+done+'개 완료'
  const nav=root.querySelector('.suRail')
  nav.innerHTML=all.map((s,i)=>`<button type="button" data-step="${i}" class="${s.done()?'done':''}" ${i===step?'aria-current="step"':''}><b>${s.done()?'✓':''}</b><span>${esc(s.title)}${s.optional?'<small>선택</small>':''}</span></button>`).join('')
  for(const b of nav.children)b.onclick=()=>open(+b.dataset.step)
 }
 const who=end=>`<div class="suWho"><img src="/portal/haru-logo.png" alt=""><div><b>AI 상담사 하루</b><small>${esc(data.shop.trim()||'우리 가게')} · ${esc(data.sector)}</small></div>${end||''}</div>`
 function preview(){
  const now=steps()[step]
  if(now.kind==='review')return
  const rows=now.kind==='greeting'?[]:now.kind==='custom'?customs().map(c=>[c.question,c.answer]):now.fields.map(([t,,q])=>[q,data['r_'+t]])
  if(!step)rows.unshift(['거기 어디예요?',data.shop.trim()&&data.shop.trim()+'입니다.'])
  // Answered questions, plus the next one still waiting for an answer.
  const waiting=rows.find(r=>r[0]?.trim()&&!r[1]?.trim())
  const talk=now.kind==='greeting'?`<p>${esc(data.first)}</p><p class="me">네, 알겠습니다.</p><p>${esc(data.last)}</p>`
   :rows.filter(r=>r[0]?.trim()&&(r[1]?.trim()||r===waiting)).map(([q,a])=>`<p class="me">${esc(q)}</p><p class="${a?.trim()?'':'empty'}">${esc(a?.trim()||'입력하면 답변이 만들어집니다.')}</p>`).join('')
  side.innerHTML=`<div class="suPhone">${who()}<div class="suTalk">${talk||'<small>질문을 추가하면 여기에 보입니다.</small>'}</div></div>`
 }

 function basics(){
  main.innerHTML=`<div class="suField" role="group" aria-label="업종"><strong class="suLabel">업종</strong><div class="suKinds">${sectors.filter(s=>shopIndustries[s]).map(s=>`<button type="button" data-kind="${esc(s)}" aria-pressed="${s===data.sector}">${svg(s)}<span>${esc(s)}</span></button>`).join('')}</div></div>
   <div class="suField"><label class="suLabel" for="suShop">${info().place} 이름</label><input id="suShop" name="shop" maxlength="50" value="${esc(data.shop)}" placeholder="예) 하루 ${esc(info().place)}" autocomplete="organization"></div>${fieldHtml(address())}`
  for(const b of main.querySelectorAll('[data-kind]'))b.onclick=()=>{
   if(b.dataset.kind===data.sector)return
   changeSector(b.dataset.kind)
   changed();basics();main.querySelector('[aria-pressed=true]').focus()
  }
  main.querySelector('[name=shop]').oninput=e=>{
   data.shop=e.target.value
   for(const key of ['first','last'])if(styles[key])data[key]=fillName(greetings[key][styles[key]])
   changed()
  }
  wireField(main.querySelector('[data-topic]'),address())
 }
 function custom(){
  main.innerHTML=`<div class="suCustom">${customs().map((c,i)=>`<div class="suQa" data-i="${i}"><label>손님 질문<input data-key="question" maxlength="100" value="${esc(c.question)}" placeholder="예) 와이파이가 되나요?"></label><label>AI가 할 말<textarea data-key="answer" rows="1" maxlength="300" placeholder="예) 네, 비밀번호는 계산대에 있습니다.">${esc(c.answer)}</textarea></label><button type="button" data-drop>삭제</button></div>`).join('')}</div>
   <button type="button" class="suAdd" id="suMore">＋ 질문 추가</button>
   <div class="suField"><label class="suLabel" for="suNote">그 밖의 안내 <small>선택</small></label><textarea id="suNote" rows="2" maxlength="300" placeholder="예) 엘리베이터가 있습니다.">${esc(data['r_추가 안내']||'')}</textarea>
   <div class="suChips"><button type="button" id="suDictate">${svg('mic')} 말로 입력</button><label class="suFile">안내문 불러오기 (.txt)<input type="file" accept=".txt,text/plain"></label></div></div>
   <div class="suLinks"><span>가격표나 안내서가 있다면</span><button type="button" data-view="상담 자료">상담 자료로 등록하기 →</button></div>`
  for(const card of main.querySelectorAll('.suQa')){
   const c=customs()[card.dataset.i]
   card.oninput=e=>{c[e.target.dataset.key]=e.target.value;if(e.target.matches('textarea'))grow(e.target);changed()}
   card.querySelector('[data-drop]').onclick=()=>{customs().splice(customs().indexOf(c),1);changed();custom()}
   grow(card.querySelector('textarea'))
  }
  $('suMore').onclick=()=>{customs().push({question:'',answer:''});custom();main.querySelector('.suQa:last-child input').focus()}
  const note=$('suNote')
  note.oninput=()=>{data['r_추가 안내']=note.value;changed()}
  main.querySelector('[type=file]').onchange=async e=>{
   const file=e.target.files[0]
   if(!file)return
   e.target.value=''
   if(file.size>4096)return toast('짧은 텍스트 파일을 선택해 주세요.')
   const text=[note.value,(await file.text()).trim()].filter(Boolean).join('\n')
   if(text.length>300)return toast('추가 안내는 300자까지 입력할 수 있습니다.')
   note.value=text;note.oninput()
  }
  dictate($('suDictate'),note)
 }
 function greeting(){
  main.innerHTML=`<div class="suField" role="group" aria-label="목소리"><strong class="suLabel">목소리</strong><div class="suChips">${[['F1','여성 1'],['F2','여성 2'],['M1','남성 1']].map(([v,t])=>`<button type="button" data-voice="${v}" aria-pressed="${v===data.voice}">${t}</button>`).join('')}</div></div>`+
   [['first','첫인사'],['last','마지막 인사']].map(([key,title])=>`<div class="suField"><strong class="suLabel">${title}</strong><div class="suChips">${Object.keys(greetings[key]).map(k=>`<button type="button" data-style="${k}" data-key="${key}" aria-pressed="${styles[key]===k}">${k}</button>`).join('')}</div>
   <textarea data-say="${key}" aria-label="${title}" rows="2" maxlength="120">${esc(data[key])}</textarea><button type="button" class="suAdd" data-play="${key}">▶ 미리 듣기</button></div>`).join('')
  main.onclick=null
  for(const b of main.querySelectorAll('[data-voice]'))b.onclick=()=>{data.voice=b.dataset.voice;changed();greeting()}
  for(const b of main.querySelectorAll('[data-style]'))b.onclick=()=>{styles[b.dataset.key]=b.dataset.style;data[b.dataset.key]=fillName(greetings[b.dataset.key][b.dataset.style]);changed();greeting()}
  for(const t of main.querySelectorAll('[data-say]'))t.oninput=()=>{
   data[t.dataset.say]=t.value;styles[t.dataset.say]=''
   main.querySelectorAll(`[data-key="${t.dataset.say}"]`).forEach(b=>b.setAttribute('aria-pressed','false'))
   changed()
  }
  for(const b of main.querySelectorAll('[data-play]'))b.onclick=()=>play(data[b.dataset.play],b)
 }
 async function play(text,button){
  if(stopMic)return toast('녹음을 마친 후 들어 주세요.')
  if(!state.revision)return toast('먼저 저장해 주세요.')
  cleanup()
  const id=++serial
  if(button)button.disabled=true
  try{
   const sound=async line=>(await call('voice',{voice:data.voice,text:line})).audio
   const [first,...tail]=localParts(text)
   await localSequence(await sound(first),tail,sound,()=>id===serial&&root.isConnected)
  }catch(e){if(id===serial)toast('음성을 재생하지 못했습니다. '+e.message)}
  finally{if(button)button.disabled=false}
 }
 function dictate(button,target){
  button.onclick=()=>{
   if(stopMic){stopMic(false);return}
   const old=button.innerHTML
   button.textContent='중지'
   const finish=err=>{button.innerHTML=old;if(err)toast(err.message)}
   capture(async pcm=>{
    try{
     const r=await api('listen',{sector:data.sector,pcm,dictating:true,personal:true})
     const next=target.matches('textarea')?[target.value,r.text].filter(Boolean).join(' '):r.text
     if(next.length>target.maxLength)return toast('입력 가능한 길이를 초과했습니다.')
     target.value=next;target.oninput?.();target.focus()
    }finally{finish()}
   },finish,button,true).catch(finish)
  }
 }
 function review(){
  const all=steps()
  main.innerHTML=all.slice(0,-1).map((s,i)=>{
   const rows=i===0?[['업종',data.sector],['이름',data.shop],['위치',data['r_위치']]]
    :s.kind==='custom'?[...customs().map(c=>[c.question,c.answer]),...(filled('추가 안내')?[['그 밖의 안내',data['r_추가 안내']]]:[])]
    :s.kind==='greeting'?[['첫인사',data.first],['마지막 인사',data.last]]:s.fields.map(f=>[f[1],data['r_'+f[0]],f[3].must])
   const missing=rows.filter(r=>!r[1]?.trim())
   return `<section class="suSum"><div class="between"><h3>${esc(s.title)}</h3><button type="button" data-go="${i}">수정</button></div><dl>${rows.filter(r=>r[1]?.trim()).map(r=>`<dt>${esc(r[0])}</dt><dd>${esc(r[1])}</dd>`).join('')}</dl>${missing.length?`<small class="${missing.some(r=>r[2])?'need':''}">미입력 · ${missing.map(r=>esc(r[0])).join(', ')}</small>`:rows.length?'':'<small>추가한 질문이 없습니다.</small>'}</section>`
  }).join('')
  for(const b of main.querySelectorAll('[data-go]'))b.onclick=()=>open(+b.dataset.go)
  side.innerHTML=`<div class="suPhone">${who(`<button type="button" data-view="확인할 상담">답변 학습${state.pending?' · '+state.pending+'건':''}</button>`)}
   <div class="suTalk" id="suTalk" aria-live="polite"><p>${esc(data.first)}</p></div>
   <div class="suIdeas">${rules().slice(1).map(r=>`<button type="button">${esc(r.question)}</button>`).join('')}</div>
   <form id="suAsk"><input name="question" aria-label="직접 질문" required maxlength="160" placeholder="손님처럼 질문해 보세요"><button type="button" id="suMic" aria-label="말로 질문">${svg('mic')}</button><button class="primary">질문</button></form>
   <label class="check"><input type="checkbox" id="suSound"> 음성으로 듣기</label></div>`
  const ask=$('suAsk'),talk=$('suTalk')
  for(const b of side.querySelectorAll('.suIdeas button'))b.onclick=()=>test(b.textContent)
  ask.onsubmit=e=>{e.preventDefault();test(ask.elements.question.value)}
  dictate($('suMic'),ask.elements.question)
  async function test(q){
   if(!q.trim()||busy)return
   if(dirty)return toast('변경한 내용을 먼저 저장해 주세요.')
   if(stopMic)return toast('녹음을 마친 후 질문해 주세요.')
   busy=true;cleanup();serial++
   ask.elements.question.value=''
   talk.insertAdjacentHTML('beforeend',`<p class="me">${esc(q)}</p><div class="suReply"><p>답변을 확인하고 있어요…</p></div>`)
   const box=talk.lastElementChild
   talk.scrollTop=talk.scrollHeight
   try{
    const hit=document.documentElement.dataset.storeBooking==='local'?(await api('store-booking/guide-answer',{account:state.account,question:q.trim()})).hit:null
    const r=hit||await call('ask',{question:q.trim(),context})
    if(!root.isConnected)return
    context=r.context||''
    box.innerHTML=`<p>${esc(r.answer)}</p><small>${esc(r.review?'등록 정보 확인 필요':r.source||r.topic)}</small>`
    if(r.pending)localReviewButton(box,r.pending)
    localFeedback(box,r,call)
    if($('suSound').checked)play(r.answer)
   }catch(e){box.textContent=e.message}
   finally{busy=false;talk.scrollTop=talk.scrollHeight}
  }
 }

 function open(i){
  const all=steps()
  if(stopMic)return toast('녹음을 마친 후 이동해 주세요.')
  const moved=i!==step
  step=i
  const now=all[i],last=i===all.length-1
  root.dataset.kind=now.kind||'form'
  const [title,help]=form.querySelector('.suTitle').children
  title.textContent=now.title;help.textContent=now.help
  main.onclick=null
  if(!i)basics()
  else if(now.kind)({custom,greeting,review})[now.kind]()
  else{
   main.innerHTML=now.fields.map(fieldHtml).join('')+(now.fields.some(f=>f[0]==='예약 방법')?'<div class="suLinks"><span>실제 예약 일정은 따로 관리합니다.</span><button type="button" data-view="예약 설정">예약 설정 →</button></div>':'')
   main.querySelectorAll('[data-topic]').forEach((node,n)=>wireField(node,now.fields[n]))
  }
  form.querySelector('[data-prev]').hidden=!i
  const next=form.querySelector('.suFoot [type=submit]')
  next.textContent=last?'저장':i===all.length-2?'저장하고 테스트하기':'저장하고 다음'
  next.hidden=last&&!dirty
  rail();preview()
  if(moved){
   title.focus({preventScroll:true})
   root.querySelector('[aria-current]').scrollIntoView({block:'nearest',inline:'center'})
   main.scrollTop=0
   scrollTo({top:0,behavior:'instant'})
  }
 }
 form.onsubmit=e=>{e.preventDefault();save(Math.min(step+1,steps().length-1))}
 form.querySelector('[data-prev]').onclick=()=>open(step-1)
 open(data.setup==='done'?steps().length-1:0)
}
