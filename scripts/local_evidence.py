"""Clause-level fact requirements. All answers come from the active shop."""
import re
from typing import NamedTuple

# Each edge describes the action associated with a subject, not an answer.
RELATIONS={
 '음식점':{
 '분실물 문의':'(?:깜[빡박]|잃어버린|놓친|놓고온).{0,8}(?:지갑|가방|장갑|물건|안경|카드|우산|휴대폰)|두고(?:나|온|왔|갔)|놓고(?:나|왔|간)|깜[빡박].{0,5}(?:나왔|두고)|잃어버',
 '휠체어 출입':'휠체어.{0,10}(?:길|입구|진입|통행)',
 '단체 방문 문의':'(?:단체|일행|여럿).{0,6}(?:식사|많|방문|모임|가고)',
 '유아 의자':'(?:애기|아가|아이|아기|어린애).{0,8}(?:의자|체어)',
 '예약 시간 변경':'예약.{0,9}(?:늦추|늦춰|늦게|미루|미뤄|앞당|당기|당겨|바꿀|바꿔)'},
 '미용실':{
 '샴푸 필요 여부':'머리.{0,5}감(?:아|을|기|는|지)|감아야',
 '담당자 지정':'(?:디자이너|미용사|선생님).{0,7}(?:고르|정해|정하|선택|지명|원하)|원하는.{0,3}(?:디자이너|미용사)',
 '기장 추가 비용':'(?:기장|머리.{0,3}길|긴머리).{0,10}(?:비용|요금|돈|추가)',
 '펌과 염색 동시 시술':'(?:펌|파마).{0,8}염색|염색.{0,8}(?:펌|파마)',
 '앞머리만 손질':'앞머리만.{0,8}(?:손보|다듬|자르|자르려|커트|컷)'},
 '학원':{
 '교재 구입처':'(?:교재|수업책|책을).{0,12}(?:구매|구입|살수|사려|파나|파는|사면|사요)',
 '결석 보강':'(?:못간|빠진|결석).{0,12}(?:보충|보강|대체)|보충.{0,4}수업',
 '부모 상담 장소':'(?:부모|엄마).{0,6}상담.{0,10}(?:어디|위치|장소|찾아)',
 '체험 수업 준비물':'체험.{0,14}(?:필요한|가지고|준비|챙겨)',
 '체험 수업 신청':'(?:체험|한번).{0,6}수업.{0,5}(?:듣|신청|받아)|수업체험.{0,3}(?:신청|접수)',
 '결석 알림':'(?:수업|아이).{0,10}(?:못나가|결석할|못나올)'},
 '여행사':{
 '집결지 확인':'(?:어디|다같이).{0,5}모(?:이|여|일)|만나는(?:곳|장소)',
 '독실 사용':'(?:일인실|혼자쓰는방|방을혼자)',
 '버스 자리 지정':'버스.{0,5}(?:자리|좌석).{0,5}(?:고르|골라|정해|정할)',
 '출발일 변경':'(?:여행|출발).{0,8}(?:날짜|날|일).{0,6}(?:옮|바꾸|변경|미루|늦추)'},
 '숙박업':{
 '아침 식사 장소':'(?:조식|아침밥|아침식사).{0,9}(?:식당|어디|장소|어느층|몇층)',
 '조기 입실':'(?:일찍|먼저|미리|조기).{0,5}(?:입실|체크인)',
 '주말 빈방':'주말.{0,12}(?:방|객실).{0,4}(?:남|있|비어)|주말.{0,5}남는.{0,2}(?:방|객실)',
 '이불 추가 요청':'이불.{0,9}(?:추가|더|모자라)'},
 '주차장':{
 '정산기 위치':'정산(?:기|하는곳).{0,10}(?:어디|위치|찾)|어디.{0,6}정산기',
 '보행자 출입구':'(?:걸어|보행자).{0,10}(?:나가|나오|나갈|출구|출입|어디)',
 '전기차 충전':'전기차.{0,6}충전',
 '차단기 장애':'(?:차단봉|차단기).{0,8}(?:안올|안열|내려|닫혀|못나|움직이지|움직이질)',
 '할인 미적용':'할인.{0,7}(?:누락|안됐|안되|안들어|빠진|안된)'},
 'CS 콜센터':{
 '문의 답변 조회':'문의.{0,10}(?:답변|답을).{0,8}(?:어디|찾|확인|보려)',
 '반품 진행 상태':'반품.{0,8}(?:진행|현황|상태|처리됐)',
 '배송 지연':'택배.{0,12}(?:늦|안오|오지않|안왔)',
 '오배송':'(?:엉뚱한|다른)(?:상품|물건|제품).{0,6}(?:왔|왔어|받|배달|배송|들어)',
 '제품 파손':'(?:상품|물품|제품|물건).{0,9}(?:부서|깨졌|깨져|파손)'},
 '병원':{
 '진단서 발급처':'진단서.{0,12}(?:어디|창구|장소)',
 '진료 예약 절차':'진료.{0,4}예약.{0,9}(?:방법|절차|어떻게|하고싶)',
 '진료 일정 변경':'진료.{0,10}(?:날짜|시각|일정|일을).{0,6}(?:변경|옮|바꾸|미루)',
 '휠체어 출입':'휠체어.{0,10}(?:길|입구|진입|통행)',
 '서류 대리 수령':'서류.{0,6}(?:대신|대리|가족)'}
}

class Request(NamedTuple):
    subject:str
    action:str
    attributes:tuple
    conditions:tuple

DETAILS={
 '기간':(r'유효|유요기간|언제까지유|며칠(?:간|동안|이나)|보관기한|사용기한|사용기간',r'유효|기한|기간|[0-9일이삼사오육칠팔구십]+(?:일간|일동안|개월|주간)'),
 '색상':(r'표지.{0,4}(?:색|컬러)|무슨색|색깔(?!사진)',r'색|컬러|화이트|블랙'),
 '제조':(r'제조사|제조일|생산지|제조국|원산지',r'제조|생산|원산지'),
 '우편':(r'우편|등기로',r'우편|등기'),
 '수수료':(r'수수료',r'수수료|무료|비용|원입니다'),
 '시설':(r'전원소켓|콘센트',r'전원소켓|콘센트'),
 '안전띠':(r'안전띠|안전벨트',r'안전띠|안전벨트'),
 '기타':(r'열선|온수|복사기|건조기|비데|정수기|제조번호|촬영|녹화|배터리용량|전력|브랜드|자동문|외화|유아용식기',None)
}
LOST=re.compile('분실|놓고|두고|잊고|깜[빡박]|잃어|두었|그냥나왔')
STORE=re.compile('맡기|맡길|맡아|맡겨|맡겼|보관|맡고')
def parse(text):
    q=re.sub(r'\s+','',text)
    obj=re.search('가방|캐리어|지갑|분실물|운송장|송장|교재|화장실|진단서|의자|이불|비밀번호|영수증|짐',q)
    action='분실' if LOST.search(q) else '보관' if STORE.search(q) else '조회' if re.search('찾|조회|어디',q) else ''
    attrs=tuple((name,hit[0]) for name,(pattern,_) in DETAILS.items() if (hit:=re.search(pattern,q)))
    conditions=tuple(re.findall(r'\d+(?:시|분|일|개|명|원|대)|주말|평일|무료|유료|예약없이|대리인',q))
    return Request(obj[0] if obj else '',action,attrs,conditions)

def conflict(text,result):
    request=parse(text)
    answer=re.sub(r'\s+','',result['answer'])
    if request.subject in ('가방','짐','캐리어','지갑','분실물'):
        if (result['topic'] in ('짐 보관','입실 전 짐 보관') or STORE.search(answer)) and request.action!='보관':
            return '분실물 문의인지 짐을 맡기려는 것인지 알려 주세요.'
    for name,term in request.attributes:
        if not re.search(DETAILS[name][1] or re.escape(term),answer):
            return '해당 세부 조건은 등록된 안내에서 확인할 수 없습니다. 담당자 확인이 필요합니다.'
    return ''

def grounded(shop,text,result):
    """Require current evidence and a compatible action for the selected label."""
    topic=result['topic']
    answer=result['answer']
    key=re.sub(r'\s+','',text)
    if conflict(text,result):
        return False
    facts=parse(text)
    for condition in facts.conditions:
        if condition not in re.sub(r'\s+','',answer):
            return False
    if topic=='분실물 문의' and not LOST.search(key):
        return False
    if topic=='교재 구입처' and not re.search('구입|구매|사려|사요|살수|사나|사는|파나|판매',key):
        return False
    if topic=='운송장 번호 조회' and not re.search('어디|조회|확인|찾|보려',key):
        return False
    row=shop.library.verified(shop.library.entries.get(topic))
    if row and row['answer']==answer:
        return shop.library.compatible(key,row)
    if shop.options.get(topic)==answer:
        return True
    return any(row.get('answer')==answer and not row.get('topic') for row in shop.matches.values())
