"""Check what a caller actually asks before returning an approved but unrelated fact."""
import re
from functools import lru_cache
if __package__:
    from . import local_knowledge as kb, local_evidence as ev, local_attributes as attrs
else:
    import local_knowledge as kb, local_evidence as ev, local_attributes as attrs

# Condition and attribute groups, each with an explicit evidence requirement.
FIELDS=(
 (r'자동판(?:매)?기|자판기',r'자동판매기|자판기'),
 (r'제조회사|제조(?:조)?사|제조업체|어느회사|브랜드|누가만드',r'제조|회사|브랜드|생산'),
 (r'자동문|자동으로열',r'자동문|자동으로열'),
 (r'사진.{0,7}(?:필요|준비|제출|가져|첨부)|증명사진',r'사진|증명사진'),
 (r'높이|너비|길이가|가로폭|폭이얼마',r'높이|너비|길이|센티|미터|폭|cm|mm'),
 (r'유효|기간|며칠까지|며칠이나|언제까지조회|기한',r'유효|기간|며칠|기한|일간|개월|까지|이내'),
 (r'속도가|몇메가',r'속도|기가|메가|mbps'),
 (r'요금|비용|얼마(?:예|죠|에요|인가|입니)|가격|수수료|유료|무료',r'\d원|만원|천원|유료|무료|비용|추가금|요금|포함|가격|별도|무상|없습니다'),
 (r'전기차.{0,7}(급속|완속)',r'급속|완속'),
 (r'식기|세제|비누|바퀴|와이파이|커피머신|전자레인지|안전띠|난방|열선|비데|정수기|복사기|건조기|주차권|수건|샴푸|물품보관함',None),
)
FIELDS=tuple((re.compile(q),re.compile(a) if a else None) for q,a in FIELDS)
LOCATION=re.compile(r'어디|어느쪽|어느층|몇층|위치|방향|출입구|가는길|찾아가|갈곳|가려면|장소|어느창구|어딘|어떻게가|가는법')
PLACE_ONLY=re.compile(r'화장실 위치|세탁실 위치|정산기 위치|초진 접수 장소|부모 상담 장소|보행자 출입구|아침 식사 장소')
LOCATION_FACT=re.compile(r'(?:층|옆|맞은편|오른쪽|왼쪽|앞쪽|창구|데스크|입구|건너편|출구|복도|지하|본관|건물|로비|주차장)')
REJECT=re.compile('취소|환불|결제|주문해|신청해|말고|아니라|처방|증상|응급|수술|제외|승인|삭제|하지마|않|불가|비밀번호|[0-9]')
@lru_cache(maxsize=1)
def intent_checks():
    return {k:re.compile(s) for k,s in {
        '분실물 문의':'분실|깜[박빡]|잊|잃|두고|놓고|놓았|두었',
        '입실 전 짐 보관':'맡|보관|두고싶|놓아두',
        '주차 등록 방법':'주차|차량|차번호',
        '예약 시간 변경':'변경|옮|바꾸|바꿀|바꿔|당기|당겨|미루|미뤄|늦추|늦춰|늦게|조정',
        '체험 수업 준비물':'준비|가져|챙|필요|가지고',
        '체험 수업 신청':'듣|신청|체험|들어보|받고',
        '교재 구입처':'사려|사요|구입|살수|구매|파는|판매|사는|사나|파나',
        '운송장 번호 조회':'찾|조회|어디|확인|알려|보려|어느',
        '전기차 충전':'전기차|전기자동차|충전소',
        '주말 빈방':'주말|토요일|일요일',
    }.items()}

def mismatch(shop,text,answer,*,source=''):
    q,a=kb.key(text),kb.key(answer)
    lib=shop.library
    material=answer in lib.answers
    if not material and not source.startswith('언어 모델 분류'):
        return False
    labels=[k for k,v in lib.entries.items() if v and v[1]['answer']==answer]
    # A location, price or time does not establish a secondary amenity.
    for pattern,evidence in FIELDS:
        hit=pattern.search(q)
        if not hit:continue
        if evidence:
            if not evidence.search(a):
                if '요금' in hit[0] and re.search('정산|마친|요금내는|요금낸|결제후',q):continue
                if '기간' in hit[0] and '연장' in q:continue
                return True
        elif hit[0] not in a and not any(hit[0] in l for l in labels):
            if hit[0]=='와이파이' and re.search('비번|암호|무선인터넷|비밀',q):continue
            if hit[0]=='샴푸' and re.search('머리|감고|감아',a):continue
            return True
    if not labels:return False
    if len(labels)==1:
        label=labels[0]
        check=intent_checks().get(label)
        if check and not check.search(q):return True
        if PLACE_ONLY.fullmatch(label) and LOCATION_FACT.search(a) and not LOCATION.search(q):
            if re.search(r'(?:실|출구|접수|정산기)(?:안|옆|쪽)?(?:에|에는|에서|도|할때).{2,16}(?:있|되|필요|가능|파|주|제공)',q):
                return True
        if label=='초진 접수 장소' and re.search('예약|변경|비용|진단서',q):
            return True
        if label=='정산기 위치' and re.search('영수증|인쇄|출력|취소|환불|고장|안돼',q):
            return True
    return False

def weak_labels(lib,q):
    # Only the names of existing intent categories are eligible for rechecking.
    if REJECT.search(q) or ev.parse(q).attributes or any(p.search(q) for p,_ in FIELDS):return {}
    hints={
        '분실물 문의':'(?:지갑|물건|가방|카드).{0,6}(?:잊|잃|놓|깜|두고)',
        '보호자 대기':'(?:동행|부모|가족).{0,8}(?:기다|앉|대기)',
        '체험 수업 준비물':'(?:체험|첫수업).{0,9}(?:준비|챙|가져|가지고)',
        '집결지 확인':'(?:만나|모이|모여|모일).{0,6}(?:곳|장소|어디)|어디.{0,6}(?:만나|모여)',
        '세탁실 위치':'빨래.{0,7}(?:어디|장소|곳)',
        '보행자 출입구':'걸어.{0,6}(?:나가|나올|어디|출구)',
        '배송 지연':'(?:택배|배송).{0,12}(?:늦|지연|안오|안와)',
        '초진 접수 장소':'(?:처음|첫방문).{0,7}(?:접수|창구)'
    }
    choices={}
    for label,pattern in hints.items():
        if not re.search(pattern,q):continue
        row=lib.verified(lib.entries.get(label))
        if row and lib.compatible(q,row) and not mismatch(lib.shop,q,row['answer']):
            choices[label]=row['answer']
    return choices
