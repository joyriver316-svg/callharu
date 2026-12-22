"""Conservative local ASR repair. The caller's shop is the only source of evidence."""
import re
if __package__:
    from . import local_clauses as clauses,local_experience as experience,local_knowledge as kb
    from .local_intents import DETAIL,PRICE,CONDITION
else:
    import local_clauses as clauses,local_experience as experience,local_knowledge as kb
    from local_intents import DETAIL,PRICE,CONDITION

SOFT='일부 단어가 다르게 들렸어요.'
# Frequent acoustic substitutions in noun phrases. Never rewrite values or decisions.
LEXICON={
 '음식점':[(r'아예\s*안칠(?=.{0,6}의자)','아이 앉힐'),(r'유아\s*이자(?=가|는|도|있)','유아 의자'),(r'하이\s*체워','하이체어'),(r'휴대폰\s*충정','휴대폰 충전')],
 '미용실':[(r'디자이너?\s*지정','디자이너 지정'),(r'디자인어','디자이너'),(r'샴프(?=하|를|가|해|하고)','샴푸'),(r'암머리(?=.{0,6}커트)','앞머리')],
 '학원':[(r'수업\s*교제','수업 교재'),(r'학부모\s*상당(?=.{0,5}어디)','학부모 상담'),(r'셔틀\s*노선또','셔틀 노선도'),(r'결석\s*보관(?=수업)','결석 보강')],
 '여행사':[(r'항공\s*수험을(?=.{0,4}(규정|기준))','항공 수하물'),(r'집결찌|집결진(?=은|이|을)','집결지'),(r'일정\s*표를','일정표를')],
 '숙박업':[(r'객실\s*드라이키','객실 드라이기'),(r'채크\s*아웃','체크아웃'),(r'채크\s*인','체크인'),(r'조씩(?=.{0,6}어디)','조식')],
 '주차장':[(r'정상\s*기(?=.{0,6}어디)','정산기'),(r'사전\s*정상기','사전 정산기'),(r'차단키','차단기'),(r'출짜(?=.{0,5}기한)','출차')],
 'CS 콜센터':[(r'(?:물이|문이)\s*답변','문의 답변'),(r'운송짱|운송창(?=.{0,3}번호)','운송장'),(r'영수증이\s*인쇄하','영수증을 인쇄하')],
 '병원':[(r'휠체어\s*지닙','휠체어 진입'),(r'초진\s*접쑤','초진 접수'),(r'진료비\s*영수중','진료비 영수증'),(r'진단써','진단서')]
}
RISK=re.compile(r'\d|[한두세네몇](?:분|시|박|인|장|대|개|명)|안되|안돼|못|불가|제외|말고|아니|빼고|없|않|취소|변경|주문|접수|예약|신청|환불|결제|승인|알레르|약물|처방|증상|복용|진단명')
def risky(t):
    q=kb.key(t)
    return any(p.search(q) for p in (RISK,DETAIL,CONDITION,PRICE))

def repair(shop,text):
    sector=shop.data['values']['sector']
    lib=shop.library
    if not lib.answers or risky(text) or kb.restricted(sector,text):
        return text
    for pattern,word in LEXICON.get(sector,()):
        fixed=re.sub(pattern,word,text)
        if fixed==text or risky(fixed):
            continue
        row=lib.verified(lib.find(fixed))
        if row and not row.get('product') and not kb.restricted(sector,fixed):
            return fixed
    return text

def question(shop,raw,uncertain=False,alternate='',warning=''):
    sector=shop.data['values']['sector']
    text=experience.transcript(raw,sector)
    if not uncertain:
        fixed=repair(shop,text) if not re.search(r'[?？!].+|그리고',text) else text
        return clauses.transcript(shop,fixed,False),''
    # A second decoding can clear only a soft disagreement on one supported subject.
    if warning==SOFT and isinstance(alternate,str) and 0<len(alternate)<=160:
        pair=[repair(shop,x) for x in (text,experience.transcript(alternate,sector))]
        if not any(risky(t) or kb.restricted(sector,t) or re.search(r'그리고|[?？!].+',t) for t in pair):
            rows=[shop.library.verified(shop.library.find(x)) for x in pair]
            if all(rows) and rows[0] is rows[1] and not rows[0].get('product'):
                if experience.meaning(pair[0])==experience.meaning(pair[1]):
                    return pair[0],''
        split=r'[?？!]+\s*(?:그리고\s*)?|\s+그리고\s+'
        groups=[[s for s in re.split(split,t.strip(' ?？!')) if s] for t in pair]
        if len(groups[0])==len(groups[1]) and 2<=len(groups[0])<=5:
            different=[i for i,(a,b) in enumerate(zip(*groups)) if kb.key(a)!=kb.key(b)]
            if len(different)==1:
                index=different[0]
                prompt=f'{index+1}번째 질문만 다시 말씀해 주세요.'
                known=[]
                for j,item in enumerate(groups[0]):
                    if j==index:
                        continue
                    if risky(item) or kb.restricted(sector,item):
                        break
                    row=shop.library.verified(shop.library.find(item))
                    if not row or row.get('product'):
                        break
                    known.append(row['answer'])
                else:
                    prompt=' '.join([*dict.fromkeys(known),prompt])
                return text,prompt
    q=kb.key(text)
    if re.search('취소|변경|환불|신청|주문',q):
        return text,'어떤 요청인지 다시 말씀해 주세요. 아직 처리된 내용은 없습니다.'
    if re.search('금액|가격|비용|원입니다|요금',q):
        return text,'가격을 확인할 항목과 금액을 다시 말씀해 주세요.'
    if re.search(r'\d|[한두세네](?:명|시|분|개)',q):
        return text,'숫자와 단위를 다시 말씀해 주세요.'
    labels=shop.library.labels(q)
    if len(labels)==1 and shop.library.entries.get(labels[0]) and not risky(text):
        return text,labels[0]+' 관련 질문을 다시 말씀해 주세요.'
    return text,'말씀이 정확히 들리지 않았어요. 다시 한번 말씀해 주시겠어요?'
