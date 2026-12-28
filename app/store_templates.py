"""Shared industry vocabulary and booking requirements for web, phone and owner."""
import re

from fastapi import HTTPException

TEMPLATES = {
    '음식점': ('식사', '테이블', '좌석 요청', ['일반', '유아 의자', '룸 요청']),
    '병원': ('진료과', '의료진', '진료 구분', ['초진', '재진']),
    '미용실': ('서비스', '디자이너', '모발 길이', ['기본', '긴 머리']),
    '네일아트': ('서비스', '네일리스트', '기존 젤 제거', ['제거 없음', '젤 제거']),
    '일반': ('서비스', '담당자', '', []),
}


def suggest(profile):
    sector = profile.get('sector','')
    if '네일' in sector or (sector=='미용실' and '네일' in profile.get('shop','')):
        return '네일아트'
    return sector if sector in TEMPLATES else '일반'


def infer(text, kind):
    compact = re.sub(r'\s+', '', text)
    fields = {}
    if kind=='음식점':
        numbers = '한 두 세 네 다섯 여섯 일곱 여덟 아홉 열'.split()
        hits = re.findall(r'(?<!\d)(\d{1,3}|'+'|'.join(numbers)+r')(?:명|인(?!분)|분(?!에|쯤))',re.sub(r'시\d+분','시',compact))
        if hits and not ('시' in compact and '분' in compact and not re.search('명|인',compact)):
            fields['partySize'] = sum(int(n) if n.isdigit() else numbers.index(n)+1 for n in hits)
        if '유아의자' in compact and '필요없' not in compact:
            fields['option']='유아 의자'
        elif '룸' in compact:
            fields['option']='룸 요청'
    elif kind=='병원':
        if '초진' in compact or '처음' in compact:
            fields['option']='초진'
        elif '재진' in compact:
            fields['option']='재진'
    elif kind=='네일아트' and re.search('제거|아니|없어요|^네(요)?$',compact):
        fields['option']='제거 없음' if re.search('없|아니|안해|필요하지않',compact) else '젤 제거'
    elif kind=='미용실':
        if re.search('긴머리|장발|롱헤어',compact):
            fields['option']='긴 머리'
        elif re.search('짧|기본|단발|보통',compact):
            fields['option']='기본'
    return fields


def details(policy, party, option, *, final=True):
    kind = policy.get('template','일반')
    if kind=='음식점':
        if type(party)!=int or not policy['minParty']<=party<=policy['maxParty']:
            raise HTTPException(422,f"예약 인원은 {policy['minParty']}~{policy['maxParty']}명입니다.")
    elif party is not None:
        raise HTTPException(422,'이 예약에는 인원이 필요하지 않습니다.')
    choices = TEMPLATES[kind][3]
    if (option or (final and choices)) and option not in choices:
        raise HTTPException(422,'예약 옵션을 선택해 주세요.')
    extra = policy.get('extraMin',0) if option in ('초진','젤 제거','긴 머리') else 0
    return dict(partySize=party,option=option,extraMin=extra,template=kind)


def summary(fields):
    return ' · '.join(v for v in (f"{fields['partySize']}명" if fields.get('partySize') else '',
                                  fields.get('option')) if v)

