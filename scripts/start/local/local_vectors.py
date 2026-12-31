"""Offline multilingual lookup. Return only approved text belonging to this shop."""
from functools import lru_cache
from pathlib import Path
import logging
import os
import threading
import re

ROOT = Path(__file__).resolve().parents[3] / '.models' / 'policy-embed'
log = logging.getLogger(__name__)

# Retrieval examples describe meaning only. No store-specific values or generated answers.
EXAMPLES = {
    '위치': '매장으로 가는 방법과 길 안내|내비게이션 목적지 주소|가게는 어느 지역에 있습니까',
    '주차': '자동차를 어디에 세워 두면 되나요|자가용 이용 및 주차 안내',
    '휴무일': '정기적으로 쉬는 요일|문을 열지 않는 날',
    '영업 시작': '문을 열고 손님을 받기 시작하는 시간',
    '영업 종료': '영업을 끝내고 문을 닫는 시간',
    '예약 방법': '미리 자리를 확보하는 방법',
    '브레이크타임': '영업 중 잠시 쉬는 시간',
    '대표 메뉴': '가장 인기 있는 요리가 뭔가요',
    '포장': '매장에서 사서 집으로 음식을 가져가 먹을 수 있나요',
    '반려동물': '애완동물이나 강아지와 함께 방문해도 되나요',
    '디자이너': '머리를 해 주실 선생님을 고를 수 있나요',
    '당일 예약': '오늘 방문할 자리를 지금 예약할 수 있습니까',
    '진료 과목': '진료하는 전문 분야가 어떻게 되나요',
    '준비 서류': '병원에 갈 때 지참해야 하는 준비물',
    '접수 마감': '진료를 위한 접수 종료 시각',
    '수강료': '한 달 학원 교육 비용', '셔틀버스': '학생 등하원 차량 운행',
    '체험 수업': '수강 신청 전 미리 수업을 체험할 수 있나요',
    '입퇴실': '객실을 이용할 수 있는 시작과 종료 시각',
    '조식': '숙소에서 아침 식사를 주시나요',
    '출차 장애': '출차 중 출구가 막혀 나가지 못해요',
    '기한 연장': '돈을 내는 날짜를 뒤로 미루고 싶어요',
    '잔금': '나머지 여행 경비는 언제까지 납부하나요',
    '여행 취소': '여행 예약을 취소하는 방법',
    '배송': '주문한 상품을 받는 데 걸리는 기간',
    '할인': '차량별 주차료 감면과 할인',
    '취소·환불': '상품을 되돌려 보내는 방법',
    '상담원': '사람과 직접 통화하려면 어떻게 하나요',
}

# Concept overlap backs up the neural similarity of short Korean service questions.
CONCEPTS = (
    '위치|내비|네비|목적지|주소|도로명|지도|오시는길|길안내|동네',
    '주차|자동차|자가용|차둘곳|차세울|파킹',
    '포장|싸갈|가져가서먹|테이크아웃',
    '반려|애완|애견|강아지|멍멍이|동물동반',
    '디자이너|선생님|스타일리스트|미용사',
    '샴푸|머리감|머리도감', '당일|오늘바로',
    '아기의자|유아용의자|식탁의자|아기앉|아기의자|아이의자',
    '진료과|진료분야|분야.{0,3}진료','검진|건강검사','접수',
    '준비서류|지참|갈때필요|준비물',
    '교재|책값|교과서','수강료|교육비|학원비|수업료',
    '체험수업|청강|한번들어|미리들어','셔틀|통학|등하원|학원차|태우러',
    '입퇴실|체크인|체크아웃|방에언제|객실이용',
    '아침밥|아침식사|조식|아침먹','짐|캐리어|여행가방|수하물',
    '출차장애|차단기|출구|나가려','할인|감면|싸게','카드|신용카드',
    '잔금|나머지돈|남은금액|잔액','연장|미루|미뤄|늘릴|연기',
    '여권|패스포트','여행취소|여행을취소',
    '배송|택배|물건받|배달기간','상담원|담당자|사람이랑|직원연결',
    '반품|환불|돌려보내|반송','탈퇴|계정삭제|계정을없|가입해지',
)
CONCEPTS = tuple(map(re.compile, CONCEPTS))


def concepts(text):
    q = norm(text)
    return {i for i,p in enumerate(CONCEPTS) if p.search(q)}


# Probe for details absent from a superficially related answer.
REQUIRE = [
    (r'가격|비용|얼마(?!나)|요금|금액|대여료|수수료|이용료|배송비|보관료|교육비|책값|시술비',r'원|무료|유료|부과|별도|금액|비용|포함'),
    (r'높이|전고',r'높이|전고|미터|\d[mM]'),(r'충전',r'충전'),(r'주차.*몇대',r'\d대|대수'),
    (r'추가요금|초과',r'추가|초과'),(r'주차.*(?:위치|어디|몇층)',r'층|건물|옆|주차장|앞|뒤|지하'),
    (r'얼마나걸|몇분걸|소요시간|며칠걸',r'(?:[0-9한두세네]|반)(?:분|시간|일|주)|당일|이튿날|즉시'),
    (r'할인|감면|싸게',r'할인|감면|저렴'),(r'퍼센트|할인율|몇프로',r'%|퍼센트|할인율'),
    (r'환불|반품',r'취소|환불|반품'),(r'날짜|며칠|언제부터',r'시간|시|일|주|월|전날|당일'),
    (r'어디|주소|어느동네|어느쪽',r'주소|길|로|층|구|시|동|군|위치|에서|전화|센터|프런트'),
    (r'정기권|장애인|노선|계좌|브랜드|출판사|유효기간|현금|전기차|공휴일|연장|염색|펌|커트|객실|욕조|cctv|엘리베이터|와이파이|배달|예약취소|라스트오더|주문마감|전화번호|교재|체험|조식|검진|여권|수영장|택배비', None),
]
def norm(s):
    return re.sub(r'\s+', '', s.lower())


def supported(q, topic, text):
    evidence = norm(topic + ' ' + text)
    if re.search('몇개|몇명|몇인|몇대|몇층|몇석',q) and not re.search(r'\d|[한두세네다섯여섯] (개|명|대|층|석)',text):
        return False
    if re.search(r'몇시|언제까지|언제부터', q) and not re.search(
            r'[0-9한두세네다섯여섯일곱여덟아홉열]시|\d:\d|새벽|정오|자정|당일|전날|\d일|연중무휴', evidence):
        return False
    for entity in ('셔틀|통학|등하원', '교재|책값|교과서', '최대|상한|종일|일일권', '결과|소견서'):
        if re.search(entity, q) and not re.search(entity, evidence):
            return False
    if '접수' in q and '접수' not in evidence:
        return False
    if '분야' in q and '진료과' not in evidence:
        return False
    if '방에' in q and topic in ('영업 시작','영업 종료'):
        return False
    if re.search('할인|감면',q) and '요금' in q:
        q = q.replace('요금','')
    if '잔금' in evidence and '남은금액' in q:
        q = q.replace('남은금액','잔금')
    if re.search('배송비|배달비|보관료|추가요금|연장요금',q) and not re.search('무료|유료|[0-9만천]원',text):
        return False
    if re.search('옆건물|다른가게|근처편의점|주변가게|이름이뭐|성함', q) and topic != '가게 이름':
        return False
    for pattern, proof in REQUIRE:
        hits = re.findall(pattern,q)
        if not hits:
            continue
        if proof is None:
            if any(word not in evidence for word in hits):
                return False
        elif not re.search(proof,evidence):
            return False
    return True


_load_lock = threading.Lock()


def encoder():
    with _load_lock:
        return _encoder()


@lru_cache(maxsize=1)
def _encoder():
    try:
        if os.getenv('CALLHARU_PRIVATE_APP')=='1':
            import json
            import numpy as np
            from model_link import link
            def encode(texts):
                rows=[]
                for i in range(0,len(texts),16):
                    rows.extend(json.loads(link.call(dict(op='embed',texts=texts[i:i+16]))))
                return np.asarray(rows,dtype=np.float32)
            return encode
        from labs.policy import Embedder
        return Embedder(ROOT)
    except Exception:
        log.exception('Local embeddings unavailable. Using rule search.')
        return None


def refusal():
    return dict(topic='담당자 확인', review=True, source='홈 · 근거 부족',
                answer='등록된 정보만으로는 확인하기 어렵습니다. 담당자 확인이 필요합니다.')


class Index:
    def __init__(self, saved, options, previous=None):
        self.matrix = None
        if not saved:
            return
        model = encoder()
        if model is None:
            return
        self.targets = []
        self.labels = []
        self.groups = []
        self.vectors = {}
        def add(topic, text, phrases, owner=False):
            for phrase in dict.fromkeys(phrases):
                if phrase:
                    self.labels.append(phrase)
                    self.groups.append(concepts(topic+' '+phrase))
                    self.targets.append((topic, text, owner))
        samples = {t:q for t,_,q in saved['rules']}
        for t,a in options.items():
            add(t,a,[t,samples.get(t),*EXAMPLES.get(t,'').split('|')])
        for row in saved.get('inbox', []):
            if row['state'] == 'learned':
                t = row['topic']
                add(t or '직접 작성', options[t] if t else row['answer'],
                    [row['question'],*row['aliases']], True)
        if not self.labels:
            return
        try:
            import numpy as np
            old = getattr(previous,'vectors',{})
            missing = list(dict.fromkeys(x for x in self.labels if x not in old))
            if missing:
                self.vectors.update(zip(missing,model(missing).astype(np.float32)))
            self.vectors.update((x,old[x]) for x in self.labels if x in old)
            self.matrix = np.stack([self.vectors[x] for x in self.labels])
        except Exception:
            log.exception('Vector indexing failed. Using rule search.')

    def lookup(self, question):
        if self.matrix is None:
            return None
        q = norm(question)
        if len(q)<3 or re.search(r'\d|해줘|하지마|않|못|없(?!애)|불가|제외|아니|말고|취소해|비밀번호|개인정보',q):
            return None
        try:
            focus = concepts(question)
            vector = encoder()([question])[0].astype('float32')
            scores = self.matrix @ vector
            if focus:
                for i, group in enumerate(self.groups):
                    if group & focus:
                        scores[i] += .19
                    elif group:
                        scores[i] -= .12
        except Exception:
            log.exception('Vector query failed')
            return None
        top = int(scores.argmax())
        topic, text, owner = self.targets[top]
        score = float(scores[top])
        runner = max((float(v) for i,v in enumerate(scores) if self.targets[i][1]!=text), default=-1)
        shared = self.groups[top] & focus
        threshold = .57 if shared else .73
        if score < threshold or score-runner < .08 or not supported(q,topic,text):
            return None
        if focus and not shared:
            return None
        if topic == '주차' and not re.search('주차|파킹|방문|세우|세울|둘곳|타고|끌고|가져|가지고|댈',q):
            return None
        if topic == '휴무일' and not re.search('쉬|휴|닫|영업|운영|요일',q):
            return None
        if topic in ('영업 시작','영업 종료') and not re.search('열|시작|오픈|닫|끝|마감|영업',q):
            return None
        # A question or answer tied to a quantity must not become a general policy.
        if owner and re.search(r'\d', self.labels[top]):
            return None
        return dict(topic=topic, answer=text, review=False,
                    source=('사장님 확인' if owner else '홈')+' · '+topic+' · 유사 질문')


def search(index, question, result):
    q = norm(question)
    if result['topic'] in ('첫인사','마지막 인사'):
        return result
    if not result['review'] and supported(q,result['topic'],result['answer']):
        return result
    hit = index.lookup(question) if index else None
    return hit or (result if result['review'] else refusal())

