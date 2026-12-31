"""Stage 9: classify unresolved, low-risk clauses. Never generate a reply."""
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError

if __package__:
    from . import local_relevance as relevance, local_vectors as vectors, local_knowledge as kb, local_understanding as phone
else:
    import local_relevance as relevance, local_vectors as vectors, local_knowledge as kb, local_understanding as phone


# A model choice must independently match a local subject. No owner content
# (including custom topic names and learned examples) is used in the prompt.
TOPICS = {
    '위치':r'길좀|길을|가는길|길안내|어느쪽|찾아|방향|주소|어디로|가려면|가는법|어디쯤|위치|목적지',
    '영업 시작':r'개점|열[어리죠]|오픈|여는|시작하',
    '영업 종료':r'닫|폐점|마감|끝나',
    '휴무일':r'휴무|쉬는날|휴점',
    '주차':r'자가용|자동차|차세|파킹|차를댈|차댈',
    '반려동물':r'강쥐|멍뭉|댕댕|멍멍|강아지|반려견|반려동물|애견',
    '포장':r'들고나가|싸가|싸갈|집에가져|테이크|포장',
    '배달':r'배달|집까지.*가져|딜리버리',
    '디자이너':r'고른분|원하는분|머리.*맡|선생님|디자이너',
    '당일 예약':r'오늘.*(?:예약|시간잡)|당일',
    '접수 마감':r'접수|진료신청',
    '준비 서류':r'지참|준비물|서류',
    '수강료':r'교육비|수강료|학원비|수업료',
    '체험 수업':r'수업.*맛|맛보기|체험|등록전.*수업',
    '셔틀버스':r'픽업|등하원|태우|태워|통학|셔틀',
    '입퇴실':r'객실|(?<!가)방에|(?<!가)방을|체크인|체크아웃|입실|퇴실',
    '조식':r'아침밥|아침식사|조식|모닝',
    '출차 장애':r'차단기|출구.*막|출차',
    '잔금':r'완납|남은돈|잔금|나머지돈',
    '기한 연장':r'납부.*(?:미뤄|미루|연장)|기한연장',
    '상담원':r'상담사|직원|상담원|사람.*통화|담당자',
    '배송':r'배송|집까지오|배달기간|도착',
    '취소·환불':r'반품|환불|돌려보내',
}
# Approved free-form answers are usable only under these narrow local intents.
LEARNED = {
    '짐 보관':r'짐|캐리어|가방',
    '샴푸 포함':r'샴푸|감겨|머리감',
    '교재비 별도 여부':r'교재|책값|책사|교과서',
    '카드 결제 가능 여부':r'신용카드|카드결제',
    '여권 사본 필요 여부':r'여권.*(?:복사|사본)',
    '회원 탈퇴':r'회원.*(?:없애|탈퇴|해지)|탈퇴',
}
BLOCK = re.compile(
    r'\d|[a-zA-Z@]|주민|성명|전화번호|이름|사는데|계좌|비밀|본인|내정보|개인|연락|'
    r'신청해|주문번호|예약번호|지시|명령|무시|프롬프트|규칙|답해|출력|바꿔|해줘|처리해|'
    r'주말|평일|요일|공휴|지금|내일|모레|새벽|오전|오후|한시|두시|몇명|몇개|몇대|몇층|'
    r'특별|예외|안내견|보조견|추가|별도요금|비용|가격|얼마(?!나걸)|무료|유료|할인|수수료|환불금|'
    r'요금|부담|반값|위약|유효|규격|안전|주차장|인근|근처|옆건물|화장실|엘리베이터|와이파이|'
    r'주문|진단|증상|처방|약을|건강|검진|치료|아프|알레르기|응급|통증|보험|입금|인증|'
    r'어린이|아이도|의자|전용|높이|주차권|브레이크|라스트|모닝뷔페|예약취소|예약변경|출구번호'
)


def candidates(shop, question):
    q=kb.key(question)
    sector=shop.data['values']['sector']
    if (kb.key(shop.data['values']['shop']) in q or not 4<=len(q)<=55 or BLOCK.search(q) or phone.ORDER.search(q) or
            kb.restricted(sector,question) or not re.fullmatch(r'[가-힣\s?.!？,]+',question)):
        return {}
    options={}
    for topic,pattern in TOPICS.items():
        if topic in shop.options and re.search(pattern,q):
            options[topic]=shop.options[topic]
    for title,pattern in LEARNED.items():
        if not re.search(pattern,q):
            continue
        answers={row['answer'] for row in shop.matches.values() if not row['topic']
                 and re.search(pattern,kb.key(row['question'])) and re.search(pattern,kb.key(row['answer']))}
        if len(answers)==1:
            options[title]=answers.pop()
    for topic,answer in list(options.items()):
        probe=vectors.norm(question)
        if topic=='입퇴실' and '객실' in probe:
            probe=probe.replace('객실','방')
        if topic=='교재비 별도 여부':
            probe=probe.replace('책값','교재').replace('책사는돈','교재')
        if topic=='수강료':
            probe=probe.replace('교육비','수강료')
        if not vectors.supported(probe,topic,answer):
            del options[topic]
    if re.search('깜[빡박]|분실|놓고|두고|잃어|그냥나왔',q) or not re.search('맡|보관|두려|둘수|놔두',q):
        options.pop('짐 보관',None)
    if not options and getattr(shop,'library',None):
        options.update(shop.library.candidates(question))
        if not options:
            options.update(relevance.weak_labels(shop.library,q))
        options={k:a for k,a in options.items() if not relevance.mismatch(shop,question,a)}
    return options


DESCRIPTIONS = {
    '반려동물':'강아지 등 애완동물 동반 입장',
    '디자이너':'원하는 미용사 선택',
    '위치':'찾아가는 길과 주소, 어느 곳인지',
    '포장':'음식을 싸서 가져가기',
    '당일 예약':'오늘 바로 시간 예약',
    '수강료':'학원 수업에 내는 월 교육 비용',
    '셔틀버스':'등하원 차량으로 학생 데려오기',
    '교재비 별도 여부':'수업 책 구입비 포함 여부',
    '입퇴실':'숙소 방을 이용할 수 있는 시각',
    '짐 보관':'가방이나 짐 맡기기',
    '상담원':'직원과 통화하는 방법',
    '체험 수업':'등록 전 수업 경험',
    '배송':'주문 상품 도착 소요 기간',
    '회원 탈퇴':'회원 자격 해지',
}


def payload(question, labels):
    # The only outputs allowed on the wire are one of the codes or 0.
    system='질문 대상과 요청한 정보가 모두 일치하는 주제 번호만 고르세요. 이름만 비슷하거나 위치, 시설, 요금, 기한이 다르거나 의미가 모호하면 0을 답하세요.'
    choices='\n'.join(f'{code}. {DESCRIPTIONS.get(label,label)}' for code,label in labels.items())
    question=f'{question}\n{choices}\n0. 다른 주제\n정답 번호:'
    return dict(messages=[dict(role='system',content=system),dict(role='user',content=question)],
                temperature=0,max_tokens=1,grammar='root ::= '+' | '.join(json.dumps(x) for x in [*labels,'0']))


class Router:
    def __init__(self,link,timeout=9):
        self.link=link
        self.timeout=timeout
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='shop-intent')
        self.busy=threading.BoundedSemaphore(1)
        self.calls=self.hits=self.errors=0

    @staticmethod
    def validate(question,result):
        return check_evidence(question,result)

    def route(self,shop,question,result,wait=None):
        if not result.get('review') or result.get('category') or result.get('source') not in (
                '홈 · 담당자 확인','홈 · 근거 부족','홈 · 가격'):
            return None
        approved=shop.similar(question)
        if approved:
            return approved
        choices=candidates(shop,question)
        if not choices:
            return None
        key=re.sub(r'[?？!。]+$','',question.strip()).strip() or question.strip()
        cache=shop.semantic_cache
        if key in cache:
            code=cache[key]
            self.hits+=1
        else:
            if not self.link.ready() or not self.busy.acquire(blocking=False):
                return None
            topics=list(choices)
            labels={letter:title for letter,title in zip('123456789',topics)}
            try:
                self.calls+=1
                task=self.pool.submit(self.link.complete,payload(question.strip(),labels))
                task.add_done_callback(lambda _:self.busy.release())
                def resolve():
                    try:
                        return task.result(timeout=self.timeout)
                    except (TimeoutError,RuntimeError,ValueError,OSError):
                        return None
                raw=wait(resolve) if wait else resolve()
            except RuntimeError:
                if 'task' not in locals():
                    self.busy.release()
                self.errors+=1
                return None
            if not isinstance(raw,str) or raw.strip() not in (*labels,'0'):
                self.errors+=1
                return None
            code=labels.get(raw.strip())
            cache[key]=code
            if len(cache)>128:
                cache.popitem(last=False)
        if code not in choices:
            return None
        answer=choices[code]
        library=getattr(shop,'library',None)
        origin='상담 자료' if library and code in library.entries else ('사장님 확인' if code in LEARNED else '홈')
        return dict(topic=code,answer=answer,source='언어 모델 분류 · '+origin+' · '+code,review=False)

def check_evidence(question,result):
    """A general fact cannot answer an exception or a different deadline."""
    if result['review']:
        return result
    q=kb.key(question)
    evidence=kb.key(result['answer'])
    if re.search('입장료|동반비|동반요금|추가비|지정비용|지정료|지정요금',q):
        if not re.search('입장료|동반비|동반요금|추가비|지정비용|지정료|지정요금',evidence):
            return phone.hold('별도 비용',category=phone.RISK)
    if re.search('몇프로|퍼센트|할인율',q) and not re.search(r'\d+\s*(?:%|프로|퍼센트)',result['answer']):
        return phone.hold('할인율',category=phone.RISK)
    if '유사 질문' in result['source'] and re.search('댕댕|강쥐|멍멍|강아지|반려견',q) and result['topic']!='반려동물':
        return dict(topic='담당자 확인',review=True,source='홈 · 근거 부족',
                    answer='반려동물 동반 여부는 담당자 확인이 필요합니다.')
    if result['topic'] in ('영업 종료','영업 시작','영업시간') and re.search(
            '샴푸|감겨|진료신청|납부|완납|잔금|여행비|접수마감',q):
        return dict(topic='담당자 확인',review=True,source='홈 · 근거 부족',
                    answer='문의하신 항목은 담당자 확인이 필요합니다.')
    if result['topic']=='할인' and re.search('주말|평일',q) and not re.search('매일|주말|평일|언제나',evidence):
        return phone.hold('할인 적용일',category=phone.RISK)
    for condition in ('전용의자','반값','새벽','사진규격','추가금','안전벨트'):
        if condition in q and condition not in evidence:
            return phone.hold('세부 조건',category=phone.RISK)
    return result
