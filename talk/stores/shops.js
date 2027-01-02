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
  const label=roads[road]?.[locales.indexOf(locale)-1]||roads[road]?.[0]
  if(!label)return street
  const latin=lane?label+' '+lane+'-gil':label
  switch(locale){
    case 'ru':case 'id':case 'mn':case 'ne':case 'en':return no+', '+latin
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
  shop.names.push(...Array(4).fill(shop.names[1]))
  shop.addresses=locales.map(locale=>translatedStreet(shop.street,locale))
}
