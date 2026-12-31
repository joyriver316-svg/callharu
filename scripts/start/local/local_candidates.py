"""Resolve competing local speech hypotheses against the current shop's approved documents."""
import re
if __package__:
    from . import local_relevance as relevance,local_evidence as evidence,local_attributes as attributes,local_knowledge as kb,local_experience as exp,local_asr
else:
    import local_relevance as relevance,local_evidence as evidence,local_attributes as attributes,local_knowledge as kb,local_experience as exp,local_asr
SPLIT=re.compile(r'(?:[!?？。]+|(?<!\d)\.(?=\s|$)|그리고|그다음에|또한|(?:^|\s)또\s+)')
PROTECT=re.compile(r'\d+(?:[.,:]\d+)*|[한두세네다섯여섯일이삼사오육칠팔구십]+(?:시간|시|분|명|만|원|박|월|일|대|개)|불가|하지마|말고|아니|않|없|거부|취소|환불|결제|승인|삭제|변경|위약금|알레르기|약물|처방|복용|수술|응급|신청|접수해|예약해|[월화수목금토일]요일|오늘|내일')
def signature(text):
    return PROTECT.findall(re.sub(r'\s+','',text))

def pieces(text):
    return [part.strip(' ,，') for part in SPLIT.split(text) if kb.key(part)]

def support(shop,piece):
    row=attributes.lookup(shop,piece) or shop.library.verified(shop.library.find(piece))
    if not row or row.get('product') or not attributes.supported(piece,row['answer']):
        return None
    if relevance.mismatch(shop,piece,row['answer']) or evidence.conflict(piece,dict(answer=row['answer'],topic='직접 작성')):
        return None
    return row['answer']

def choose(shop,first,second):
    """SenseVoice is primary for the final utterance, never a source of answers."""
    from difflib import SequenceMatcher
    sector=shop.data['values']['sector']
    if not isinstance(second,str) or not second.strip() or len(second)>160:
        return first,'말씀이 정확히 들리지 않았어요. 다시 한번 말씀해 주시겠어요?'
    unclear=attributes.fragment_prompt(second)
    if unclear:
        return second,unclear
    if attributes.fragment_prompt(first):
        return second,'문의하신 세부 내용을 다시 말씀해 주세요.'
    if signature(first)!=signature(second):
        if re.search(r'\d|[한두세네](?:명|개|시|박)',first+second):
            return second,'숫자와 단위를 다시 말씀해 주세요.'
        return second,'요청 내용이 다르게 들렸어요. 원하는 내용을 다시 말씀해 주세요.'
    if kb.restricted(sector,first) or kb.restricted(sector,second):
        if kb.key(first)!=kb.key(second):
            return second,'문의 내용을 한 번 더 말씀해 주세요.'
        return second,''
    if kb.key(first)==kb.key(second):
        # Only a new interior question mark supplies additional boundary evidence.
        if len(pieces(second))>len(pieces(first)):
            return second,''
        return first,''
    left,right=pieces(first),pieces(second)
    # Keep the richer clause boundaries of the final recognizer. Do not align
    # fragments by position when the preview lost a connector.
    sections=[s for s in local_asr.clauses.BOUNDARY.split(second) if kb.key(s)]
    if len(sections)>len(right) and 2<=len(sections)<=5 and len(left)!=len(sections):
        if not local_asr.clauses.RETRACT.search(second) and all(support(shop,t) for t in sections):
            return second,''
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
        left_detail,right_detail=attributes.subject(a),attributes.subject(b)
        if left_detail and right_detail and left_detail[1]!=right_detail[1]:
            return second,f'{i+1}번째 질문의 세부 내용을 다시 말씀해 주세요.'
        x,y=support(shop,a),support(shop,b)
        if (x and y and x!=y) or signature(a)!=signature(b):
            return second,f'{i+1}번째 질문을 다시 말씀해 주세요.'
        select=b
        if x and not y and not local_asr.risky(b) and attributes.supported(b,x):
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

def partial_prompt(shop,first,second,prompt):
    """Keep independently verified answers when a different clause needs repetition."""
    if not isinstance(second,str) or not 0<len(second)<=160:
        return prompt
    sector=shop.data['values']['sector']
    if any(kb.restricted(sector,t) or re.search('아니라|말고|정정|빼고|제외|하지마',kb.key(t)) for t in (first,second)):
        return prompt
    left,right=([t.strip() for t in local_asr.clauses.BOUNDARY.split(s) if kb.key(t)] for s in (first,second))
    if len(left)==len(right)==1:
        a,b=[shop.library.labels(kb.key(t)) for t in (first,second)]
        if len(a)==len(b)==1 and a!=b and all(shop.library.entries.get(label) for label in (a[0],b[0])):
            return f'{a[0]} 문의인가요, {b[0]} 문의인가요?'
    if len(left)!=len(right) or not 2<=len(right)<=5:
        return prompt
    known,missing=[],[]
    for n,(a,b) in enumerate(zip(left,right),1):
        picked,ask=choose(shop,a,b)
        if not ask and not signature(picked) and not local_asr.risky(picked):
            answer=support(shop,picked)
            if answer and not attributes.fragment_prompt(picked):
                known.append(answer)
                continue
        missing.append(str(n))
    if not known or not missing:
        return prompt
    labels=['첫 번째','두 번째','세 번째','네 번째','다섯 번째']
    pending=', '.join(labels[int(n)-1] for n in missing)
    if len(missing)==1:
        item=right[int(missing[0])-1]
        tags=shop.library.labels(kb.key(item))
        if len(tags)==1 and shop.library.entries.get(tags[0]) and not signature(item):
            pending+=f' {tags[0]} 관련'
    return ' '.join(dict.fromkeys(known))+' '+pending+' 질문만 다시 말씀해 주세요.'
