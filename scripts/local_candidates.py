"""Resolve competing local speech hypotheses against the current shop's approved documents."""
import re
if __package__:
    from . import local_knowledge as kb,local_experience as exp,local_asr
else:
    import local_knowledge as kb,local_experience as exp,local_asr
SPLIT=re.compile(r'(?:[!?？。]+|(?<!\d)\.(?=\s|$)|그리고|그다음에|또한|(?:^|\s)또\s+)')
PROTECT=re.compile(r'\d+(?:[.,:]\d+)*|[한두세네다섯여섯일이삼사오육칠팔구십]+(?:시간|시|분|명|만|원|박|월|일|대|개)|불가|하지마|말고|아니|않|없|거부|취소|환불|결제|승인|삭제|변경|위약금|알레르기|약물|처방|복용|수술|응급|신청|접수해|예약해|[월화수목금토일]요일|오늘|내일')
def signature(text):
    return PROTECT.findall(re.sub(r'\s+','',text))

def pieces(text):
    return [part.strip(' ,，') for part in SPLIT.split(text) if kb.key(part)]

def support(shop,piece):
    pair=shop.library.find(piece)
    row=shop.library.verified(pair)
    if not row or row.get('product'):
        return None
    return row['answer']

def choose(shop,first,second):
    """SenseVoice is primary for the final utterance, never a source of answers."""
    from difflib import SequenceMatcher
    sector=shop.data['values']['sector']
    if not isinstance(second,str) or not second.strip() or len(second)>160:
        return first,'말씀이 정확히 들리지 않았어요. 다시 한번 말씀해 주시겠어요?'
    if signature(first)!=signature(second):
        return second,'숫자나 요청 내용이 다르게 들렸어요. 해당 부분을 다시 말씀해 주세요.'
    if kb.restricted(sector,first) or kb.restricted(sector,second):
        if kb.key(first)!=kb.key(second):
            return second,'문의 내용을 한 번 더 말씀해 주세요.'
        return second,''
    if kb.key(first)==kb.key(second):
        return first,''
    left,right=pieces(first),pieces(second)
    if not right or max(len(left),len(right))>5:
        return second,'질문을 다시 말씀해 주세요.'
    if len(left)!=len(right):
        if len(left)>len(right) and all(support(shop,p) for p in left):
            return second,'질문을 한 가지씩 다시 말씀해 주세요.'
        # An incomplete preview may miss the start of an utterance.
        return second,''
    result=[]
    for i,(a,b) in enumerate(zip(left,right)):
        a,b=[exp.transcript(x,sector) for x in (a,b)]
        if kb.key(a)==kb.key(b):
            result.append(a)
            continue
        x,y=support(shop,a),support(shop,b)
        if (x and y and x!=y) or signature(a)!=signature(b):
            return second,f'{i+1}번째 질문을 다시 말씀해 주세요.'
        select=b
        if x and not y and not local_asr.risky(b):
            if SequenceMatcher(None,kb.key(a),kb.key(b)).ratio()>=.72:
                select=a
        if not x and y and local_asr.risky(a) and not local_asr.risky(b):
            return second,f'{i+1}번째 질문의 세부 조건을 다시 말씀해 주세요.'
        result.append(select)
    if result==right:
        return second,''
    final='? 그리고 '.join(result)
    if len(final)>160 or signature(final)!=signature(second):
        return second,'질문을 다시 말씀해 주세요.'
    return final,''
