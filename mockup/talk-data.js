// All locations, availability, bookings and call events are fictional.
const locales = ['ko','en','ja','zh-Hans','zh-Hant','vi','th']
const languageNames = ['한국어','English','日本語','简体中文','繁體中文','Tiếng Việt','ไทย']
const copy = {
  home:'주변 탐색|Explore|周辺検索|附近|附近', list:'목록|List|リスト|列表|清單',
  map:'지도|Map|地図|地图|地圖', showMap:'지도 보기|View map|地図を見る|查看地图|查看地圖',
  mine:'내 예약|Bookings|予約一覧|我的预约|我的預約', log:'이용 내역|Activity|利用履歴|使用记录|使用紀錄',
  mock:'체험 모드|Demo|体験版|体验模式|體驗模式',
  hint:'예시 데이터로 체험하며 실제 통화나 예약은 진행되지 않습니다.|Sample data only. No real calls or bookings.|サンプルデータです。実際の通話や予約は行われません。|仅供体验，不会实际通话或预约。|僅供體驗，不會實際通話或預約。',
  place:'지역 선택|Choose area|エリア選択|选择地区|選擇地區',
  area0:'강남역 주변|Gangnam Station|江南駅周辺|江南站附近|江南站附近',area1:'역삼역 주변|Yeoksam Station|駅三駅周辺|驿三站附近|驛三站附近',
  current:'현재 위치 예시|Sample location|現在地の例|示例位置|範例位置',
  denied:'위치 권한 없이도 지역을 선택할 수 있어요.|Pick an area without sharing your location.|位置情報なしでもエリアを選べます。|无需定位即可选择地区。|無須定位即可選擇地區。',
  find:'매장명, 주소, 업종 검색|Search places, addresses or categories|店名・住所・業種を検索|搜索店名、地址或类别|搜尋店名、地址或類別',
  shopDetails:'매장 정보|Place details|店舗情報|店铺信息|店家資訊',
  all:'전체|All|すべて|全部|全部', food:'음식점|Dining|食事|餐厅|餐廳', cafe:'카페|Café|カフェ|咖啡店|咖啡店',
  hair:'미용실|Salon|美容室|美发店|髮廊', park:'주차장|Parking|駐車場|停车场|停車場',clinic:'병원|Clinic|病院|医院|醫院',
  nearby:'주변 매장|Nearby|周辺の店舗|附近店铺|附近店家',
  ai:'AI 상담|AI help|AI対応|AI 咨询|AI 諮詢', aiOn:'AI 상담 가능|AI available|AI相談可|支持 AI 咨询|支援 AI 諮詢',
  regular:'일반 전화|Phone only|電話のみ|仅电话|僅電話', open:'영업 중|Open|営業中|营业中|營業中',
  closed:'영업 종료|Closed|営業時間外|已打烊|已打烊', until:'영업 종료|Closes|閉店|打烊|打烊',always:'24시간 영업|Open 24 hours|24時間営業|24 小时营业|24 小時營業',
  next:'내일 영업 시작|Opens tomorrow|明日開店|明日开门|明日開門',
  distance:'거리순|Nearest|距離順|距离|距離',orderAI:'AI 우선|AI first|AI優先|AI 优先|AI 優先',
  voice:'AI 보이스톡|AI voice|AI音声相談|AI 语音|AI 語音', phone:'전화하기|Call|電話する|打电话|打電話',
  call:'일반 전화|Phone call|店舗に電話|普通电话|一般電話', direct:'AI 전화|Call AI|AIに電話|致电 AI|致電 AI',
  callback:'AI 전화 받기|AI callback|AI折り返し|AI 回电|AI 回電',askBack:'콜백 요청|Request callback|折り返しを依頼|请求回电|請求回電',
  callOptions:'전화 방법 선택|Calling options|通話方法|通话方式|通話方式',
  staffOnly:'한국어만 가능|Korean only|韓国語のみ|仅限韩语|僅限韓語',
  supportedOnly:'선택 언어로 AI 상담이 가능한 매장만 표시합니다.|Only places with AI support in English are shown.|日本語でAI相談ができる店舗のみ表示しています。|仅显示支持中文 AI 咨询的店铺。|僅顯示支援中文 AI 諮詢的店家。',
  aiNote:'선택한 언어와 상담 목적을 AI에 전달해요.|The AI receives your language and topic.|言語と相談内容をAIに伝えます。|会将语言和咨询主题发送给 AI。|將語言和諮詢主題傳給 AI。',
  callNote:'매장 직원에게 직접 연결합니다.|Connect to the shop staff.|店舗のスタッフに繋ぎます。|直接联系店员。|直接聯絡店員。',
  backNote:'예시 번호로 AI가 전화를 거는 과정입니다.|Simulate a callback to this sample number.|例の番号への折り返しを体験します。|模拟 AI 回拨示例号码。|模擬 AI 回撥範例號碼。',
  sim:'연결 체험|Simulate call|接続を体験|体验通话|體驗通話', connected:'연결 체험 중|Simulated call|接続体験中|模拟通话中|模擬通話中',
  queued:'콜백 접수|Callback requested|受付済み|已申请回电|已申請回電',
  revoke:'요청 취소|Withdraw request|依頼を取り消す|取消申请|取消申請',
  cancelled:'취소|Cancelled|取消済み|已取消|已取消',done:'이용 완료|Completed|利用済み|已完成|已完成',
  hang:'종료|End|終了|结束|結束', mute:'음소거|Mute|ミュート|静音|靜音',unmute:'음소거 해제|Unmute|解除|取消静音|取消靜音',
  voiceNote:'마이크 없이 예시 질문을 선택해 보세요.|Choose a sample question. No mic needed.|マイクなしで質問を選べます。|无需麦克风，选择示例问题。|無需麥克風，選取範例問題。',
  muted:'음소거를 해제하면 질문할 수 있어요.|Unmute to ask a question.|ミュートを解除してください。|请先取消静音。|請先取消靜音。',
  welcome:'안녕하세요. 무엇을 도와드릴까요?|Hi! How can I help?|こんにちは。ご用件は何ですか？|您好！有什么可以帮您？|您好！有什麼可以幫您？',
  bookingHello:'이 예약에 대해 무엇이 궁금하신가요?|How can I help with this booking?|この予約について何をお手伝いしましょうか？|您想了解这个预约的哪些信息？|您想了解這筆預約的哪些資訊？',
  topic:'상담 목적 (선택)|Topic (optional)|相談内容（任意）|咨询主题（可选）|諮詢主題（選填）',
  hours:'영업시간|Hours|営業時間|营业时间|營業時間', address:'위치 안내|Address|アクセス|位置|位置',check:'예약 확인|Check booking|予約確認|确认预约|確認預約',
  qHours:'언제 영업하나요?|When are you open?|営業時間は？|营业时间是？|營業時間是？', qAddr:'어디에 있나요?|Where are you?|場所はどこですか？|地址是？|地址是？',
  qBooking:'예약 일정을 알려주세요.|When is my booking?|予約日時を教えてください。|请告知预约时间。|請告知預約時間。',
  close:'닫기|Close|閉じる|关闭|關閉', back:'뒤로|Back|戻る|返回|返回', ok:'확인|OK|確認|确定|確定',
  empty:'조건에 맞는 매장이 없어요.|No matching places.|該当する店舗がありません。|没有匹配的店铺。|找不到符合的店家。',
  reset:'검색 조건 초기화|Reset filters|条件をリセット|重置条件|重設條件',
  zoomIn:'확대|Zoom in|拡大|放大|放大', zoomOut:'축소|Zoom out|縮小|缩小|縮小',center:'지도 중심으로|Recenter|中心に戻す|回到中心|回到中心',
  demoMap:'예시 지도|Illustrative map|サンプル地図|示例地图|範例地圖',
  language:'언어 선택|Language|言語設定|选择语言|選擇語言',
  upcoming:'예정|Upcoming|予定|即将到来|即將到來',confirmed:'예약 확정|Confirmed|予約確定|预约成功|預約成功',
  waiting:'확인 중|Pending|確認中|待确认|待確認',detail:'예약 상세|Booking details|予約詳細|预约详情|預約詳情',
  haircut:'헤어 커트 · 1명|Haircut · 1 guest|カット · 1名|剪发 · 1人|剪髮 · 1人',
  table:'테이블 예약 · 2명|Table for two|テーブル · 2名|餐位 · 2人|訂位 · 2人',
  change:'변경 요청|Request change|変更依頼|请求更改|申請變更',cancel:'취소 요청|Request cancellation|キャンセル依頼|请求取消|申請取消',
  review:'점포 확인 전까지 기존 예약이 유지됩니다.|Your original booking stays valid until the shop confirms.|店舗が確認するまで元の予約が維持されます。|店铺确认前原预约仍有效。|店家確認前仍保留原預約。',
  newTime:'희망 시간|Preferred time|希望時間|期望时间|希望時間',submit:'요청 보내기|Send request|依頼を送信|发送申请|送出申請',
  requestPending:'요청 확인 중|Request pending|依頼を確認中|申请待确认|申請確認中',
  noHistory:'아직 이용 내역이 없어요.|No activity yet.|利用履歴はありません。|暂无使用记录。|尚無使用紀錄。',
  noBooking:'해당 예약이 없어요.|No bookings here.|予約はありません。|暂无预约。|尚無預約。',
  view:'매장 보기|View place|店舗を見る|查看店铺|查看店家',
  recent:'이번 체험에서 진행한 상담과 콜백 요청입니다.|Calls and callbacks in this demo session.|今回の体験の通話と折り返し依頼です。|本次体验的通话及回电记录。|本次體驗的通話及回電紀錄。',
  sampleBookings:'회원가입 없이 확인하는 예시 예약입니다.|Sample bookings without sign-up.|登録不要の予約サンプルです。|无需注册即可查看示例预约。|無須註冊即可查看範例預約。'
}
// Kept in the same order as the last two locales. All labels, including sample dialogue,
// use the same keys so translated categories also work in search.
const viTh = {
  staffOnly:'Chỉ tiếng Hàn|ภาษาเกาหลีเท่านั้น',
  supportedOnly:'Chỉ hiện các cửa hàng có AI hỗ trợ tiếng Việt.|แสดงเฉพาะร้านที่มี AI ให้คำปรึกษาเป็นภาษาไทย',
  home:'Khám phá|สำรวจ', list:'Danh sách|รายการ', map:'Bản đồ|แผนที่', showMap:'Bản đồ|ดูแผนที่',
  mine:'Lịch hẹn|การจอง', log:'Lịch sử|ประวัติ', mock:'Dùng thử|ทดลอง',
  hint:'Dữ liệu mẫu. Không thực hiện cuộc gọi hay đặt chỗ thật.|ข้อมูลตัวอย่าง ไม่มีการโทรหรือจองจริง',
  place:'Chọn khu vực|เลือกพื้นที่', area0:'Ga Gangnam|สถานีคังนัม',area1:'Ga Yeoksam|สถานีย็อกซัม',
  current:'Vị trí mẫu|ตำแหน่งตัวอย่าง',denied:'Bạn có thể chọn khu vực mà không cần chia sẻ vị trí.|เลือกพื้นที่ได้โดยไม่ต้องแชร์ตำแหน่ง',
  find:'Tên, địa chỉ, loại cửa hàng|ชื่อ ที่อยู่ หรือประเภทร้าน',
  shopDetails:'Thông tin cửa hàng|ข้อมูลร้าน',
  all:'Tất cả|ทั้งหมด',food:'Quán ăn|ร้านอาหาร',cafe:'Cà phê|คาเฟ่',hair:'Làm tóc|ร้านทำผม',park:'Bãi xe|ที่จอดรถ',clinic:'Phòng khám|คลินิก',
  nearby:'Gần đây|ใกล้ฉัน', ai:'Hỏi AI|ถาม AI',aiOn:'Hỗ trợ AI|มี AI ให้คำปรึกษา',
  regular:'Chỉ gọi điện|โทรเท่านั้น',open:'Đang mở|เปิดอยู่',closed:'Đã đóng|ปิดแล้ว',until:'Đóng lúc|ปิดเวลา',
  always:'Mở 24 giờ|เปิด 24 ชั่วโมง',next:'Mai mở lúc|พรุ่งนี้เปิดเวลา',
  distance:'Gần nhất|ใกล้สุด',orderAI:'AI trước|AI ก่อน',
  voice:'Nói với AI|คุยกับ AI',phone:'Gọi điện|โทร',call:'Gọi cửa hàng|โทรหาร้าน',direct:'Gọi AI|โทรหา AI',
  callback:'AI gọi lại|ให้ AI โทรกลับ',askBack:'Yêu cầu gọi lại|ขอให้โทรกลับ',callOptions:'Chọn cách gọi|เลือกวิธีโทร',
  aiNote:'AI sẽ nhận thông tin về ngôn ngữ và chủ đề bạn đã chọn.|AI จะได้รับข้อมูลภาษาและหัวข้อที่คุณเลือก',
  callNote:'Kết nối trực tiếp với nhân viên cửa hàng.|ติดต่อพนักงานร้านโดยตรง',
  backNote:'Mô phỏng AI gọi lại vào số mẫu này.|จำลองการที่ AI โทรกลับไปยังหมายเลขตัวอย่างนี้',
  sim:'Gọi thử|ลองโทร',connected:'Đang gọi thử|กำลังจำลองการโทร',
  queued:'Đã yêu cầu gọi lại|รับคำขอโทรกลับแล้ว',revoke:'Rút yêu cầu|ถอนคำขอ',cancelled:'Đã hủy|ยกเลิกแล้ว',done:'Hoàn tất|เสร็จแล้ว',
  hang:'Kết thúc|วางสาย',mute:'Tắt mic|ปิดไมค์',unmute:'Bật mic|เปิดไมค์',
  voiceNote:'Chọn câu hỏi mẫu, không cần mic.|เลือกคำถามตัวอย่างได้โดยไม่ต้องใช้ไมค์',
  muted:'Bật mic để đặt câu hỏi.|เปิดไมค์เพื่อถามคำถาม',
  welcome:'Xin chào! Tôi có thể giúp gì cho bạn?|สวัสดีค่ะ มีอะไรให้ช่วยไหมคะ',
  bookingHello:'Bạn cần hỗ trợ gì về lịch hẹn này?|ต้องการสอบถามอะไรเกี่ยวกับการจองนี้คะ',
  topic:'Chủ đề (không bắt buộc)|หัวข้อ (ไม่บังคับ)',
  hours:'Giờ mở cửa|เวลาทำการ',address:'Địa chỉ|ที่อยู่',check:'Lịch hẹn|เช็กการจอง',
  qHours:'Giờ mở cửa thế nào?|เปิดกี่โมง',qAddr:'Địa chỉ ở đâu?|ร้านอยู่ที่ไหน',qBooking:'Tôi đã đặt lịch lúc nào?|จองไว้วันไหนกี่โมง',
  close:'Đóng|ปิด',back:'Quay lại|ย้อนกลับ',ok:'Xác nhận|ตกลง',
  empty:'Không có kết quả phù hợp.|ไม่พบร้านที่ตรงกับเงื่อนไข',reset:'Xóa bộ lọc|ล้างตัวกรอง',
  zoomIn:'Phóng to|ขยาย',zoomOut:'Thu nhỏ|ย่อ',center:'Về giữa bản đồ|กลับไปกลางแผนที่',demoMap:'Bản đồ mẫu|แผนที่ตัวอย่าง',
  language:'Chọn ngôn ngữ|เลือกภาษา',upcoming:'Sắp tới|เร็ว ๆ นี้',confirmed:'Đã xác nhận|ยืนยันแล้ว',waiting:'Chờ xác nhận|รอยืนยัน',
  detail:'Chi tiết lịch hẹn|รายละเอียดการจอง',haircut:'Cắt tóc · 1 người|ตัดผม · 1 คน',table:'Đặt bàn · 2 người|จองโต๊ะ · 2 คน',
  change:'Yêu cầu đổi|ขอเปลี่ยน',cancel:'Yêu cầu hủy|ขอยกเลิก',
  review:'Lịch hẹn cũ vẫn có hiệu lực cho đến khi cửa hàng xác nhận.|การจองเดิมยังมีผลจนกว่าร้านจะยืนยัน',
  newTime:'Giờ mong muốn|เวลาที่ต้องการ',submit:'Gửi yêu cầu|ส่งคำขอ',requestPending:'Đang xử lý|กำลังตรวจสอบ',
  noHistory:'Chưa có hoạt động.|ยังไม่มีประวัติการใช้งาน',noBooking:'Không có lịch hẹn.|ไม่พบการจอง',
  view:'Xem cửa hàng|ดูร้าน',recent:'Cuộc gọi và yêu cầu gọi lại trong phiên dùng thử này.|ประวัติการโทรและคำขอโทรกลับในการทดลองนี้',
  sampleBookings:'Lịch hẹn mẫu, không cần đăng ký.|การจองตัวอย่าง ดูได้โดยไม่ต้องสมัครสมาชิก'
}
for(const [key,pair] of Object.entries(viTh)) copy[key]+='|'+pair
const categories = ['all','food','cafe','hair','park','clinic']
// Percentage coordinates are for the schematic map only.
const shops = [
  ['하루헤어 강남점','hair',true,120,36,35,'강남대로 402','10:00','20:00','blue'],
  ['소담 한식당','food',true,180,64,45,'테헤란로 109','11:00','22:00','red'],
  ['카페 오브','cafe',false,240,28,59,'강남대로 378','08:00','21:00','green'],
  ['강남역 공영주차장','park',true,320,61,70,'테헤란로 8길 12','00:00','24:00','blue'],
  ['미소의원','clinic',true,410,74,23,'테헤란로 127','09:00','18:00','mint',true],
  ['브릭 커피','cafe',true,520,17,19,'강남대로 438','09:00','22:00','brown'],
  ['다온 살롱','hair',false,630,84,59,'테헤란로 138','10:00','19:00','purple',true],
  ['우드 키친','food',false,780,25,81,'서초대로 73길 8','11:30','21:30','orange'],
  ['오늘 커피 역삼','cafe',true,85,36,40,'테헤란로 149','08:00','20:00','green'],
  ['온유의원','clinic',false,165,67,29,'테헤란로 201','09:00','18:00','mint'],
  ['역삼 센터주차장','park',false,220,68,66,'테헤란로 26길 8','00:00','24:00','blue'],
  ['코지 테이블','food',true,350,22,71,'역삼로 205','11:00','22:00','orange',true],
  ['보니 헤어','hair',true,470,25,17,'논현로 521','10:00','20:00','purple']
].map(([name,cat,ai,dist,x,y,street,start,end,color,closed],id)=>({
  id,name,cat,ai,dist,x,y,street,start,end,color,closed,area:id<8?0:1
}))
// Display aliases for the fictional shops only. Korean originals remain canonical.
const shopTranslations = {
  '하루헤어 강남점':'Haru Hair Gangnam|ハルヘア江南店|Haru 美发江南店|Haru 美髮江南店|Salon Haru Gangnam|ฮารุแฮร์ สาขาคังนัม',
  '소담 한식당':'Sodam Korean Kitchen|韓国料理ソダム|Sodam 韩餐厅|Sodam 韓式餐廳|Quán Hàn Sodam|ร้านอาหารเกาหลีโซดัม',
  '카페 오브':'Café Ove|カフェ・オーブ|Ove 咖啡馆|Ove 咖啡館|Cà phê Ove|คาเฟ่โอฟ',
  '강남역 공영주차장':'Gangnam Station Public Parking|江南駅公営駐車場|江南站公共停车场|江南站公有停車場|Bãi đỗ xe công cộng ga Gangnam|ที่จอดรถสาธารณะสถานีคังนัม',
  '미소의원':'Miso Clinic|ミソクリニック|微笑诊所|微笑診所|Phòng khám Miso|คลินิกมิโซ',
  '브릭 커피':'Brick Coffee|ブリックコーヒー|布里克咖啡|布里克咖啡|Cà phê Brick|บริกคอฟฟี่',
  '다온 살롱':'Daon Salon|ダオンサロン|Daon 美发沙龙|Daon 髮廊|Salon Daon|ดาอนซาลอน',
  '우드 키친':'Wood Kitchen|ウッドキッチン|伍德餐厅|伍德餐廳|Bếp Wood|วูดคิทเชน',
  '오늘 커피 역삼':'Oneul Coffee Yeoksam|オヌルコーヒー駅三店|今日咖啡驿三店|今日咖啡驛三店|Cà phê Oneul Yeoksam|โอนึลคอฟฟี่ สาขาย็อกซัม',
  '온유의원':'Onyu Clinic|オンユクリニック|Onyu 诊所|Onyu 診所|Phòng khám Onyu|คลินิกอนยู',
  '역삼 센터주차장':'Yeoksam Center Parking|駅三センター駐車場|驿三中心停车场|驛三中心停車場|Bãi xe trung tâm Yeoksam|ที่จอดรถย็อกซัมเซ็นเตอร์',
  '코지 테이블':'Cozy Table|コージーテーブル|舒适餐厅|舒適餐廳|Nhà hàng Cozy Table|โคซี่เทเบิล',
  '보니 헤어':'Bonnie Hair|ボニーヘア|Bonnie 美发|Bonnie 美髮|Salon Bonnie|บอนนี่แฮร์'
}
const roads = {
  '강남대로':['Gangnam-daero','江南大路','江南大路','江南大路','Gangnam-daero','ถนนคังนัมแดโร'],
  '테헤란로':['Teheran-ro','テヘラン路','德黑兰路','德黑蘭路','Teheran-ro','ถนนเทเฮรันโร'],
  '서초대로':['Seocho-daero','瑞草大路','瑞草大路','瑞草大路','Seocho-daero','ถนนซอโชแดโร'],
  '역삼로':['Yeoksam-ro','駅三路','驿三路','驛三路','Yeoksam-ro','ถนนย็อกซัมโร'],
  '논현로':['Nonhyeon-ro','論峴路','论岘路','論峴路','Nonhyeon-ro','ถนนนนฮยอนโร']
}
function translatedStreet(street,locale){
  const [,road,lane,no]=street.match(/^([^ ]+) (?:(\d+)길 )?(\d+)$/)||[]
  const label=roads[road]?.[locales.indexOf(locale)-1]
  if(!label)return street
  const latin=lane?label+' '+lane+'-gil':label
  switch(locale){
    case 'en':return no+', '+latin
    case 'vi':return 'Số '+no+', '+latin
    case 'ja':return label+(lane?lane+'キル':'')+' '+no
    case 'zh-Hans':return label+(lane?lane+'街':'')+no+'号'
    case 'zh-Hant':return label+(lane?lane+'街':'')+no+'號'
    case 'th':return no+' '+label+(lane?' ซอย '+lane:'')
    default:return street
  }
}
for(const shop of shops){
  shop.names=[shop.name,...(shopTranslations[shop.name]?.split('|')||[])]
  shop.addresses=locales.map(locale=>translatedStreet(shop.street,locale))
}
const bookings = [
  {shop:0,days:2,time:'15:30',item:'haircut',status:'confirmed'},
  {shop:1,days:4,time:'18:00',item:'table',status:'waiting'},
  {shop:12,days:-9,time:'11:00',item:'haircut',status:'done'},
  {shop:11,days:-12,time:'12:30',item:'table',status:'cancelled'}
]
