"""Sector-specific subject and predicate matching for approved local documents."""
import re
from functools import lru_cache
if __package__:
    from . import local_terms, local_evidence as evidence19, local_knowledge as kb, local_graph as graph
else:
    import local_terms, local_evidence as evidence19, local_knowledge as kb, local_graph as graph

# Public intent names only. Never put a shop's answers into a classifier prompt.
_RULES = {
'음식점': {
 '유아 의자':r'(?:애기|아기|유아|아이|어린이|베이비).{0,5}(?:의자|체어)|하이체어|아기.{0,12}높은의자',
 '무선 인터넷 암호':r'(와이파이|wifi|무선인터넷).{0,3}(비번|비밀|암호|패스워드)',
 '휴대폰 충전':r'(폰|전화기).{0,10}충전|충전기',
 '우산 대여':r'우산.{0,5}(대여|빌리|빌려|빌릴)',
 '단체 방문 문의':r'단체방문|여럿이|여러명이|단체로',
 '분실물 문의':r'두고온|두고왔|두고간|두고갔|놓고(?:나|왔|온)|잃어버|분실물|(?:가방|지갑|휴대폰|물건).{0,3}깜빡',
 '화장실 위치':r'화장실|화장하는곳',
 '예약 시간 변경':r'예약.{0,7}(바꾸|옮기|변경)',
},
'미용실': {
 '샴푸 필요 여부':r'머리.{0,3}감[겨고아을]|샴푸|감고가야',
 '앞머리만 손질':r'(?:앞머리|앞쪽머리)만.{0,3}(다듬|손질|자르|자를|잘라|커트|컷)',
 '담당자 지정':r'(디자이너|선생님|담당자).{0,5}(지정|선택|고를|골라)',
 '기장 추가 비용':r'(긴머리|기장|머리길이).{0,5}추가',
 '보호자 대기':r'(보호자|부모님|엄마|아버지).{0,3}(대기|기다)',
 '색상 사진 지참':r'(색상|컬러|머리색|염색).{0,3}사진',
 '펌과 염색 동시 시술':r'(파마|펌).{0,3}염색|염색.{0,3}(파마|펌)',
 '당일 커트':r'(오늘|지금|당일).{0,10}(커트|머리자|컷)',
 '커트 예약 변경':r'(커트|컷).{0,3}예약.{0,9}(변경|옮기|바꾸|바꿀|바꿔|미룰|당길)|예약.{0,5}(커트|컷).{0,9}(변경|옮기|바꾸|바꿀)',
},
'학원': {
 '교재 구입처':r'(교재|수업책|교과서|책은).{0,7}(사[는면요나고]|구입|구매|살수|파는)',
 '결석 보강':r'보충수업|보강|빠지면보충',
 '부모 상담 장소':r'부모.{0,2}상담.{0,3}(어디|장소|위치)',
 '셔틀 노선 확인':r'(셔틀|통학).{0,4}노선',
 '체험 수업 준비물':r'체험.{0,14}(준비|챙|가져)',
 '중도 입학':r'(학기중|중간|도중|중도).{0,4}(입학|등록|수강)',
 '반 배정':r'(어떤반|어느반|무슨반|반배정)',
 '체험 수업 신청':r'수업.{0,6}들어보|한번수업들어|수업을한번|체험수업신청',
 '결석 알림':r'수업.{0,3}못갈|이번주결석|결석할|수업.{0,3}빠질예정|수업.{0,4}참석.{0,2}못',
},
'여행사': {
 '집결지 확인':r'집결(장소|지)|어디서모|모이는곳|모일장소',
 '일정표 재발급':r'일정표.{0,4}(다시|또|재발)',
 '버스 자리 지정':r'버스.{0,3}(자리|좌석).{0,5}(고를|지정|선택)',
 '독실 사용':r'혼자방|독실|싱글룸',
 '식사 포함 확인':r'포함.{0,2}식사|식사.{0,6}포함',
 '수하물 규정':r'수[화하]물.{0,3}(규정|조건|기준)|짐무게기준',
 '가족 여행 상담':r'가족.{0,4}여행',
 '출발일 변경':r'출발.{0,13}(바꾸|변경|옮기)',
 '여행 확정 확인':r'(출발|여행).{0,3}확정',
},
'숙박업': {
 '입실 전 짐 보관':r'(짐|캐리어|가방).{0,5}(맡|보관)',
 '객실 헤어드라이어':r'드라이[기어]',
 '이불 추가 요청':r'(추가|여분)의?이불|이불.{0,4}더',
 '아침 식사 장소':r'(조식|아침식사).{0,3}(어디|장소|먹는곳)',
 '객실별 주차 대수':r'(객실|방).{0,6}(주차|차|몇대).{0,5}(몇대|주차|까지)',
 '세탁실 위치':r'세탁실|빨래할',
 '주말 빈방':r'주말.{0,4}(빈방|방이남|객실있)',
 '조기 입실':r'(아침|오전|얼리).{0,5}(입실|체크인)',
 '퇴실 연장':r'(퇴실|체크아웃).{0,5}(늦|연장|미뤄|미룰)|레이트체크아웃',
},
'주차장': {
 '정산기 위치':r'(사전)?정산기.{0,3}(어디|위치)|차빼기전.{0,4}돈내',
 '할인 등록 장소':r'할인.{0,5}어디|할인등록|주차할인.{0,3}받아',
 '정산 후 출차 기한':r'(정산|돈내|결제).{0,10}몇분',
 '전기차 충전':r'전기차충전',
 '영수증 수령':r'영수증.{0,6}(받|뽑|출력|발급)',
 '보행자 출입구':r'보행자.{0,3}(출입|입구|출구)|걸어서.{0,5}(나가|나오|어디)',
 '차단기 장애':r'(차단기|출구.{0,2}바).{0,5}(안|열리지|못)',
 '차량 번호 조회 장애':r'(차량|차|자동차)번호.{0,3}(안|없)',
 '할인 미적용':r'할인.{0,8}(적용|반영).{0,2}안',
},
'CS 콜센터': {
 '운송장 번호 조회':r'(운송장|송장)(번호|어디|조회)',
 '교환 접수 위치':r'교환.{0,4}(어디|신청|접수)',
 '영수증 출력':r'영수증.{0,8}(출력|뽑|인쇄)',
 '반품 진행 상태':r'반품.{0,3}(상태|진행)',
 '로그인 비밀번호 분실':r'(비번|비밀번호).{0,4}(잊|기억이?안|생각이?안|까먹)',
 '문의 답변 조회':r'문의.{0,7}답변.{0,3}(어디|확인)',
 '배송 지연':r'(예정일|배송일).{0,12}안왔|배송지연|택배.{0,6}(안와|안왔|도착을안|도착하지않)',
 '오배송':r'(주문|시킨).{0,6}다른|오배송|잘못왔',
 '제품 파손':r'(상품|제품|물건).{0,3}(깨|파손)',
},
'병원': {
 '초진 접수 장소':r'초진|처음(방문|가|왔)|첫(방문|진료)',
 '진단서 발급처':r'진단서.{0,7}(어디|창구|발급처)',
 '주차 등록 방법':r'주차등록',
 '보호자 동행':r'보호자.{0,5}(함께|같이|동행)',
 '진료비 영수증 수령':r'진료비영수증',
 '진료 예약 절차':r'진료를?예약.{0,10}(어떻게|방법|절차)',
 '진료 일정 변경':r'진료.{0,6}(바꾸|변경|옮기)',
 '서류 대리 수령':r'가족.{0,5}(서류|대신)|서류대리',
}}
for sector in ('병원','음식점'):
    _RULES[sector]['휠체어 출입']=r'휠체어.{0,14}(들어|입장|출입)'


# Matching remains scoped to the current business and active documents.
_MORE = {
 '음식점': {'유아 의자':'아가.{0,4}(의자|체어)|베이비시트|애들.{0,4}의자','휴대폰 충전':'휴대전화.{0,4}충전|스마트폰충전','무선 인터넷 암호':'와이파이.{0,3}(비번|암호|비밀|패스)','단체 방문 문의':'여러사람|단체손님|모임으로|여럿.{0,4}방문','분실물 문의':'두고나|잊고나|놓고간|놓고갔|물건을잊'},
 '미용실': {'샴푸 필요 여부':'머리.{0,2}(감아|감아야|감으|안감|안씻)|감겨주','당일 커트':'오늘.{0,4}자르|바로.{0,5}(자르|커트)','담당자 지정':'(미용사|쌤|선생님|디자이너).{0,5}(선택|고르|정해|지목|고를)','기장 추가 비용':'(어깨|기장|머리길).{0,7}(더받|추가|더내)'},
 '학원': {'결석 보강':'빠진수업|보충강의|빠진날|결석.{0,6}보충|못들은수업','교재 구입처':'(교재|책).{0,5}(파나요|구하|구해|사야|살까|살수|구매처|판매)','체험 수업 신청':'맛보기수업|청강|한번들어|수업.{0,6}체험','반 배정':'반을.{0,3}(선택|골라|고르|정하)|맞는반'},
 '여행사': {'집결지 확인':'모일곳|모여야|모이는장소|어디로모|만나는장소','버스 자리 지정':'버스.{0,4}(좌석|자리).{0,4}(정할|고르|정해)','독실 사용':'일인실|1인실|방.{0,3}혼자|혼자.{0,3}객실','출발일 변경':'(여행날|출발).{0,5}(미루|미룰|당기|바꿀|조정)'},
 '숙박업': {'입실 전 짐 보관':'(입실전|체크인전|먼저).{0,6}(캐리어|짐|가방)|(캐리어|가방|짐).{0,4}두고','객실 헤어드라이어':'머리말리|드라이어|드라이기','아침 식사 장소':'아침.{0,4}어디|조식당위치','세탁실 위치':'세탁기|빨래.{0,4}(어디|가능)','퇴실 연장':'퇴실.{0,4}미루|체크아웃.{0,4}연장'},
 '주차장': {'차단기 장애':'(차단봉|바가|출구).{0,6}(올라가질|안올라|막혔|안열)','정산기 위치':'정산.{0,6}(위치|장소|하는곳|어디|어딨)|미리.{0,5}어디서내','전기차 충전':'충전소|충전기|전기차.{0,3}충전','차량 번호 조회 장애':'번호.{0,5}(안보|검색이?안|안떠)'},
 'CS 콜센터': {'오배송':'엉뚱한.{0,3}(제품|상품|물건)|다른.{0,3}(제품|상품|물건).{0,3}(왔|도착|받)','배송 지연':'배송.{0,6}(안오|안와|늦|안왔)|택배.{0,5}(지연|안오)','운송장 번호 조회':'송장.{0,4}(어디|어떻게|조회)|배송조회번호','제품 파손':'(물건|제품|상품).{0,4}(부서|망가|깨져)','로그인 비밀번호 분실':'(비번|패스워드).{0,4}(분실|몰라|모르)'},
 '병원': {'초진 접수 장소':'첫내원|신환|첫접수|처음.{0,3}진료','진단서 발급처':'진단서.{0,5}(떼는곳|어느창구|발급처|어디)','휠체어 출입':'휠체어.{0,5}(진입|입구|이동)','서류 대리 수령':'대신.{0,4}서류|서류.{0,4}대신','진료 일정 변경':'진료.{0,5}(미루|미룰|당기|바꿀|조정)'},
}
for _sector,_items in _MORE.items():
    for _label,_pattern in _items.items():
        _RULES[_sector][_label]+='|'+_pattern

# Alternate ways to describe a subject. Each label still needs a unique owner row.
_VARIANTS = {
 '음식점':{'우산 대여':'대여용우산|빌려주는우산','유아 의자':'아동용의자|아이.{0,6}앉.{0,5}의자','예약 시간 변경':'예약.{0,10}(옮길|미루|앞당기|늦추|미룰)'},
 '미용실':{'보호자 대기':'(동행|일행|보호자|같이온|함께온|엄마|아빠|부모님|어머니|아버지).{0,10}(대기|기다|앉을)','커트 예약 변경':'(커트|컷).{0,4}예약.{0,13}(옮길|바꿀|조정|미루|당기)'},
 '학원':{'부모 상담 장소':'학부모.{0,3}상담.{0,8}(어디|장소|위치)','체험 수업 준비물':'체험.{0,10}(들고|지참)','중도 입학':'(중간|학기중|도중).{0,6}(입학|등록)'},
 '여행사':{'집결지 확인':'집합장소|만나는곳|어디.{0,3}모이','식사 포함 확인':'(밥값|식비|식대).{0,5}포함'},
 '숙박업':{'아침 식사 장소':'(조식|아침식사).{0,8}(어디|위치|장소)','이불 추가 요청':'이불.{0,4}추가','객실별 주차 대수':'(방|객실).{0,9}(차량|차).{0,5}몇대|(방|객실).{0,7}주차.{0,5}대수'},
 '주차장':{'정산기 위치':'미리.{0,4}(계산|결제).{0,6}(기계|어디)','차단기 장애':'차단기.{0,4}(안열|올라가지않)','전기차 충전':'전기자동차.{0,4}충전'},
 'CS 콜센터':{'운송장 번호 조회':'운송번호|택배조회번호','문의 답변 조회':'문의.{0,8}답.{0,3}(어디|확인)','반품 진행 상태':'반품.{0,6}(어떻게됐|처리상황)'},
 '병원':{'진료 예약 절차':'진료예약.{0,10}(하는법|하려면|잡는법)','휠체어 출입':'휠체어.{0,7}(들어|출입|이동)'}}
for _sector,_items in evidence19.RELATIONS.items():
    for _label,_pattern in _items.items():
        _RULES[_sector][_label]+='|'+_pattern

for _sector,_items in _VARIANTS.items():
    for _label,_pattern in _items.items():
        _RULES[_sector][_label]+='|'+_pattern

PRICE=re.compile(r'가격|요금|비용|금액|얼마|시술비|수강료|발급비|몇원|단가|값이')
# A facility or product match cannot supply an unregistered secondary attribute.
DETAIL=re.compile(r'재질|색상종류|장착|냉방|난방|온도|(?<!방)향이|열선|전자레인지|이용시간제한|보상기준|콘센트|복사기|비데|온수|안전벨트|안전띠|급속|전력|와트|속도|보증|인증서|성분|제조일|비치품|충전방식|제한시간|보관기간|횟수|사용기간|유효일|녹화|촬영|정수기|커피머신|번역|좌석간격|보관함|보상|자동문|외화|섬유유연제|유아용식기|식권|수수료|브랜드|제조사|모델명|상표|발급기한|직접수령|주차권|찾아가는길|약도|추가인원|현장결제|카드결제|면제|예약없이|선착순|반입|장애인용|택배비|환불액|국산|제조국|원산지|찜할|미리찜|사전확보|미리예약|기저귀|교환대|세제|세탁비|건조기|비누|카시트|대여료|주차비용|무료시간|기프트카드|교복|사진을?붙|사진첨부|사진필요|중고|특수문자|유효기간|기한|와이파이속도|적립금|포인트|택배업체|유통기한|수수료|보증금|판매하|숙제|화장실|통역')
CONDITION=re.compile(r'영문|이메일|우편|전화로|외국|통역|만[0-9]|주말|공휴일|평일|새벽|야간|무료|할인|원산지|알레르|재료|조개|경차|유모차|반려|강아지|원어민|택배사|편의점|양도|욕조|바다|전망|오션뷰|몇분|몇시|언제|몇명|몇개|몇대|몇살|나이|가능시간|소요|마감|예약없이|취소|환불|위약금|필수|포함|[0-9]+(?:원|명|개|인|박|시간|분|시)')
JOIN=re.compile(r'[?？!;,，]+|\s*(?:그리고|또한|아울러)\s*|(?:이랑|랑|하고|과|와|및|(?<=고)|(?<=며)|(?<=는데))\s+')
# Weak cues are for the classifier and review queue only.
WEAK={
 '분실물 문의':'놓고|깜빡|잃어|두고', '유아 의자':'(아가|아기|유아|애기).{0,3}(앉|체어)',
 '샴푸 필요 여부':'머리감|안감|감겨|샴푸', '담당자 지정':'미용사|디자이너',
 '결석 보강':'빠진수업|보충|결석', '교재 구입처':'교재|수업책',
 '집결지 확인':'모여|모이|만나는곳', '출발일 변경':'출발날|출발일',
 '입실 전 짐 보관':'캐리어|짐을|짐좀', '조기 입실':'일찍입실|미리입실',
 '정산기 위치':'정산기|정산하는곳', '차단기 장애':'차단봉|차단기',
 '배송 지연':'택배.{0,8}(늦|안|지연)|안오네요|안왔', '오배송':'다른물건|엉뚱한상품',
 '초진 접수 장소':'처음진료|초진|첫진료', '휠체어 출입':'휠체어',
}


class Library:
    def __init__(self, shop):
        self.shop=shop
        self.rules={k:re.compile(v) for k,v in _RULES.get(shop.data.get('values',{}).get('sector'),{}).items()}
        self.entries={}
        self.products={}
        self.answers=set()
        self.sources={}
        self.prices=set()
        self.openings=set()
        for key,row in shop.matches.items():
            if not row.get('material'):
                continue
            self.answers.add(row['answer'])
            self.openings.add(re.split(r'(?<=[.!?。！？])\s+',row['answer'].strip(),maxsplit=1)[0])
            self.sources.setdefault(row['answer'],[]).append(row)
            if row.get('product'):
                self.prices.add(row['answer'])
                self.add(self.products,kb.key(row['product']),key,row)
                continue
            if re.search(r'모두|둘다|함께.*(?:가격|얼마)|각각',key):
                continue
            labels=self.labels(kb.key(key))
            if len(labels)==1:
                self.add(self.entries,labels[0],key,row)
        self.relations={key:pair[0] for key,pair in self.entries.items() if pair}
        self.vocabulary=local_terms.vocabulary(shop,self)
        self.find=lru_cache(256)(self._find)

    @staticmethod
    def add(index,label,key,row):
        previous=index.setdefault(label,(key,row))
        if previous and previous[1]['answer']!=row['answer']:
            index[label]=None

    def labels(self,q):
        found=[k for k,v in self.rules.items() if v.search(q)]
        if '체험 수업 준비물' in found and '체험 수업 신청' in found:
            found.remove('체험 수업 신청')
        if '초진 접수 장소' in found and '진료 예약 절차' in found and not re.search('창구|접수처|접수장소|접수위치',q):
            found.remove('초진 접수 장소')
        return found

    def compatible(self,q,row):
        evidence=kb.key(row['question']+row['answer'])
        if any(detail not in evidence for detail in DETAIL.findall(q)):
            return False
        if any(v not in evidence for v in re.findall(r'두명|세명|네명|두개|세개|네개|두대|세대|유료|대여|분실비|사이즈|취소|환불|비건|채식|영어로|대리인|[0-9]+살',q)):
            return False
        if '몇층' in q and not re.search(r'(?:지하|지상)?(?:\d+|[일이삼사오육칠팔구십]+)층',row['answer']):
            return False
        if re.search('시간표|분실물보관기간|정원|운영시간|언제까지|어느요일|유효기간|할증|주말에도|무제한|현금만|사전예약|전액',q) and q not in evidence:
            return False
        if PRICE.search(q) and not PRICE.search(evidence) and not (
                re.search('요금(?:을)?(?:냈|내고|정산|결제)',q) and not PRICE.search(q.replace('요금',''))):
            return False
        if re.search('말고|빼고|아니라|제외|취소해|해줘|하지마',q):
            return False
        return all(word in evidence for word in CONDITION.findall(q))

    def _find(self,text):
        q=kb.key(text)
        if not q or not self.answers:
            return None
        if PRICE.search(q):
            hits=[k for k in self.products if k in q]
            hits=[k for k in hits if not any(k!=b and k in b for b in hits)]
            if len(hits)==1:
                name=hits[0]
                tail=q.replace(name,'',1)
                if not re.sub(r'(?:가격을|비용을|금액을|요금을|가격만|비용만|금액만|요금만|여쭤봐도될까요|여쭤볼게요|알수있나요|알수있을까요|말씀해주세요|알려주실수있을지|어느정도|되는지요|되는지|하는지|나오나요|나와요|얼마쯤|문의드립니다|문의드려요|먼저|대략|혹시나|저기요|혹시|각각|각자|한번|다시|각|두가지|가격표|알수|있을까요|있나요|말해주세요|안내해주세요|궁금합니다|어떻게|됩니까|하던가요|이에요|입니까|이죠|드나요|들어요|일까요|알려줘요|알려주실래요|알려주시겠어요|알려주실수있나요|알려주시면|부탁합니다|부탁드려요|가르쳐주세요|알고싶어요|알고싶습니다|알려주실수있을까요|내나요|받아요|값|한개|한분|한장|한그릇|한달|1박|1부|얼마|정도|비용|금액|주차요금|여행요금|이용요금|요금|가격|수강료|발급비|시술비|되죠|돼요|되나요|궁금해요|알려주세요|인가요|예요|에요|죠|해요|인지|나요|하나요|할까요|하죠|씩|좀|은|는|의|이|가|도|요)', '', tail):
                    return self.products[name]
        labels=self.labels(q)
        if len(labels)==1:
            pair=self.entries.get(labels[0])
            if pair and self.compatible(q,pair[1]):
                return pair

    def split(self,text):
        if not self.answers:
            return None
        if len(text)>160:
            return None
        if len(re.findall(r'[?？!]+',text))>1:
            return None
        # Share a price predicate only across explicit product lists.
        if PRICE.search(text.replace(' ','')):
            names=re.split(r'(?:이랑|랑|하고|과|와|및|그리고|,)\s*',text)
            names[0]=re.sub(r'^(?:혹시|저기요|그러면|그럼|아참|저기)\s*','',names[0])
            if len(names)>1 and all(kb.key(n) in self.products for n in names[:-1]) and self.find(names[-1]) and self.find(names[-1])[1].get('product'):
                return [n+' 가격' for n in names[:-1]]+[names[-1]]
        for m in JOIN.finditer(text):
            left,right=text[:m.start()].strip(),text[m.end():].strip()
            if not left or not right:
                continue
            if not left.endswith(('안','못')) and self.find(left) and (self.find(right) or self.labels(kb.key(right))):
                return [left]+(self.split(right) or [right])
        return None

    def recover(self,text):
        # A second lookup never guesses at missing numbers, conditions or new facts.
        if not self.answers:
            return None
        stripped=re.sub(r'^(?:문의 좀 할게요|여쭤볼게요|하나 더 물어볼게요|아참|아 그리고|저기요|혹시나|혹시|참)[,， ]+', '',text)
        if stripped!=text:
            pair=self.find(stripped)
            if pair:
                return self.verified(pair)
        q=kb.key(stripped)
        if PRICE.search(q) or DETAIL.search(q) or CONDITION.search(q):
            return None
        labels=self.labels(q)
        if len(labels)!=1:
            return None
        pair=self.entries.get(labels[0])
        if pair and self.compatible(q,pair[1]):
            return self.verified(pair)

    def verified(self,pair):
        if not pair:
            return None
        key,row=pair
        if self.shop.matches.get(key) is not row:
            return None
        facts=graph.read(self.shop,graph.OWNER)
        if facts and facts.get(key)!=row['answer']:
            return None
        if facts and row.get('material'):
            edges=graph.read(self.shop,graph.RELATIONS)
            if edges and any(edges.get(label)!=key for label,target in self.relations.items() if target==key):
                return None
        return row

    def candidates(self,text):
        q=kb.key(text)
        if not self.entries or DETAIL.search(q) or re.search('불가|싫|대여|취소|분실비|조식|세탁|대기|예약|보호자|전용',q) or PRICE.search(q) or CONDITION.search(q):
            return {}
        options={}
        for label,pattern in WEAK.items():
            pair=self.entries.get(label)
            if pair and re.search(pattern,q) and self.compatible(q,pair[1]):
                row=self.verified(pair)
                if row:
                    options[label]=row['answer']
        return options


    def follow(self,text,slots):
        """Resolve ordinal references within the most recent explicit price list."""
        q=re.sub('^(?:그러면|그럼|아까|근데|또|그리고|혹시)+','',kb.key(text))
        order=slots.get('상품목록',[])
        if not order:
            return text
        m=re.fullmatch(r'(첫번째|첫째|앞에거|앞에꺼|전[자]|두번째|둘째|세번째|마지막|뒤에거|뒤에꺼|후자|그거|방금거|그건|그상품)(?:은|는|가|이|거|것|걸|꺼|도|의|좀|다시|가격|요금|금액|비용|얼마|알려주세요|말해주세요|였죠|라고요|랬죠|였나요|예요|에요|인가요|죠|요)*',q)
        if m:
            ordinal=m[1]
            if ordinal.startswith(('그','방금')) and len(order)!=1:
                return ''
            n=2 if ordinal=='세번째' else 1 if ordinal in ('두번째','둘째') else -1 if ordinal in ('후자','마지막','뒤에거','뒤에꺼') else 0
            if n>=len(order):
                return ''
            q=order[n]
        elif re.fullmatch(r'(다시|다시한번|한번더|금액|가격|요금|얼마)(?:말씀|말해|알려|해주세요|주세요|인가요|였죠|죠|요|예요)*',q):
            return ' 그리고 '.join(name+' 가격' for name in order)
        else:
            q=re.sub(r'(?:은|는|이|가|도)?(?:요|요요|얼마죠|얼마예요|어때요|어떻게돼요)$','',q)
        pair=self.products.get(q)
        return pair[1]['question'] if pair else text

    def alternatives(self,row):
        # Only surface expressions from reviewed answers with the expansion opt-in.
        if row['state']!='pending' or not self.rules:
            return []
        labels=self.labels(kb.key(row['question']))
        if len(labels)!=1:
            return []
        choices={}
        for r in self.shop.data.get('inbox',[]):
            if r.get('state')!='learned' or not r.get('expand'):
                continue
            if self.labels(kb.key(r['question']))!=labels or not self.compatible(kb.key(row['question']),r):
                continue
            answer=self.shop.options.get(r['topic'],r['answer'])
            choices[answer]=dict(question=r['question'],answer=answer,title='승인한 질문 · '+self.shop.data['values']['sector'],
                                 approved={k:r[k] for k in ('id','version','topic','aliases')})
        return list(choices.values()) if len(choices)==1 else []

    def suggest(self,text):
        pair=self.find(text)
        if not pair:
            possible=self.candidates(text)
            if len(possible)==1:
                pair=self.entries[next(iter(possible))]
        row=self.verified(pair)
        if row:
            return dict(question=row['question'],answer=row['answer'],title=row['material'])

    def unsafe(self,text,hit):
        if not hit or hit['review'] or hit['answer'] not in self.answers:
            return False
        if hit['answer'] in self.prices:
            pair=self.find(text)
            return not pair or pair[1]['answer']!=hit['answer']
        q=kb.key(text)
        if not any(self.compatible(q,row) for row in self.sources.get(hit['answer'],())):
            return True
        if any(word not in kb.key(hit['answer']) for word in CONDITION.findall(q)):
            return True
        labels=self.labels(q)
        if not labels:
            # The source must be more than a shared polite ending or question particle.
            return not any(self.compatible(q,row) and self.overlap(q,kb.key(row['question']))
                           for row in self.sources[hit['answer']])
        return len(labels)!=1 or not any(self.entries.get(t) and self.entries[t][1]['answer']==hit['answer'] for t in labels)

    @staticmethod
    def overlap(query,source):
        noise=('가능','어디','있나','있어','나요','하나','세요','되나','는데','까요','인가','가요','해요','되는','할수','어요','수있','하죠','시나','됩니','알려','하는','되죠','대해','좀요','있는')
        return any(query[i:i+2] in source and query[i:i+2] not in noise for i in range(len(query)-1))
