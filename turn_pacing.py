"""Turn pacing from observable cues, without identifying speakers or storing audio."""
import re


def pacing(text,pcm,rate=24000):
    import numpy as np
    q=re.sub(r"\s+","",text or "")
    if not q:return None
    cps=0
    if pcm:
        x=np.frombuffer(pcm,dtype="<i2")
        voiced=np.flatnonzero(np.abs(x.astype("int32"))>393)
        if voiced.size:
            seconds=(int(voiced[-1])-int(voiced[0])+1)/rate
            if seconds>=.65:cps=len(re.findall("[가-힣0-9]",q))/seconds
    tone="보통"
    delta=0
    if cps>=7.3:
        tone,delta="빠른 말",-60
    elif 0<cps<4.3:
        tone,delta="느린 말",85
    if re.search("분할|나눠|나누어|연장|예외|위약금|보상|이의|항의|약관|미룰|늦춰|늦출",q) or len(q)>38:
        level,base="협상·복합",660
    elif re.search("언제|얼마|몇시|어디|운영시간|납부일",q) and len(q)<23:
        level,base="단순 문의",395
    else:
        level,base="일반 문의",515
    mood="중립"
    if re.search("긴급|당장|서둘러|빨리|급해|위험|갇혔|다쳤",q) and not re.search("급하지않|안급|급한건아",q):
        mood,base="긴급 표현",240
    elif re.search("화가나|화나요|짜증|답답|몇번을|도대체|불만|왜자꾸|말했잖",q):
        mood,base="불만 표현",min(400,base)
    elif re.search("걱정|불안|막막|속상|당황|곤란|잘모르겠|망설",q):
        mood,base="걱정 표현",base+125
    elif re.search("혹시|괜찮으시|부탁드|여쭤",q):
        mood,base="조심스러운 표현",base+45
    return dict(target_ms=max(210,min(850,base+delta)),tone=tone,cps=round(cps,1),
                mood=mood,level=level,label=" · ".join((level,tone,mood)))
