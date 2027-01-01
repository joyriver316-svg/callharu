import json,sys,time,statistics,csv,hashlib
from contextlib import closing
from pathlib import Path
from app import callharu_portal as a
from app.stores import studio_knowledge as k, studio_questions as sq
from scripts.start.local import dev_maria
from shared.db import sqlstore
out=Path('.home/search-p1')
out.mkdir(exist_ok=True)
mode=sys.argv[1]

def demo_policy():
    # Read only the benchmark fixture. Keep all other test connections isolated.
    dev_maria.ensure_server()
    with closing(sqlstore.Maria(dict(dev_maria.config(), prefix='portal_'))) as db:
        db.run('START TRANSACTION READ ONLY')
        row=db.execute("SELECT id,name,facts FROM studio_sources WHERE name=? ORDER BY id LIMIT 1",
                       ('Callharu_미용실_표준정책_데모.pdf',)).fetchone()
        if not row:
            raise RuntimeError('개발 서버에 미용실 표준정책 데모 자료가 없습니다.')
        return row

sid,name,raw=demo_policy()
facts=json.loads(raw)
assert len(facts)==68 and '매주 월요일' in facts[10]['text']
cases=[]
def add(cat,n,words,questions):
 for q in questions.split('|'):cases.append((cat,n,words,q))
for i,variants in enumerate(['남성 커트|남자 컷|남자 머리 자르기','여성 커트|여자컷|여자 머리 자르기','어린이 커트|아동 컷|아이 머리 자르기','앞머리 커트|앞머리 컷|앞머리 다듬기','남성 일반펌|남자 일반 파마|남자 일반펌','여성 일반펌|여자 일반 파마|여자 일반펌','열펌|열 파마|열퍼머','전체 염색|전체 컬러|머리 전체 염색','뿌리 염색|뿌염|뿌리 부분 염색','탈색|헤어 탈색|머리 탈색','다운펌|다운 파마|다운 펌','헤어 클리닉|모발 클리닉|헤어클리닉','샴푸 및 드라이|샴푸 드라이|샴푸랑 드라이'],14):
 x,y,z=variants.split('|')
 price,minutes=facts[i]['text'].split()[-2:]
 add('가격',i,price,f'{x} 가격 알려주세요|{y} 얼마예요?|{z} 비용이 궁금해요|혹시 {x} 얼마 받아요?')
 add('시간',i,minutes,f'{x} 소요 시간은요?|{y} 얼마나 걸려요?|{z} 몇 분 잡아야 해요?')
 add('복합',i,price+' '+minutes,f'{y} 비용이랑 걸리는 시간 알려줘요')
for n,words,qs in [
(10,'월요일 휴무','휴일이 언제 인가요?|쉬는 날이 언제예요?|정기 휴무 알려줘|무슨 요일에 쉬어요?|언제 문 닫는 날인가요?|휴무일이 궁금해요|월요일에도 영업하나요?|월요일 가도 돼요?|매주 언제 쉬나요?|월요일 문 여세요?'),
(10,'공휴일 확인','공휴일도 영업해요?|빨간 날 문 열어요?|법정 공휴일에 갈 수 있어요?|공휴일 휴무인가요?|공휴일은 쉬시나요?|공휴일에도 방문 가능한가요?'),
(9,'10:00 20:00','화요일 몇 시에 열어요?|수요일은 언제까지 해요?|금요일 영업시간|목요일 마감 시간은?|화요일 몇시까지 하나요?|평일 오픈 시간은요?'),
(9,'토요일 19:00','토요일 몇 시에 닫아요?|토요일은 몇 시까지 해요?|토요일 영업 종료는?|토요일 문 여나요?|토요일 오픈 시간은?|토요일 영업해요?'),
(9,'일요일 11:00 18:00','일요일 영업해요?|일요일 몇 시에 열죠?|일요일 몇시까지 해요?|일요일 마감 언제예요?|일요일 오픈해요?|일요일 영업시간 궁금해요'),
(6,'여의도동','주소 알려주세요|어디에 있어요?|위치가 어디죠?|매장 어디예요?|찾아가는 길 알려줘|가게 주소는요?'),
(39,'전화 네이버 방문','예약 방법은요?|네이버로 예약돼요?|전화로 예약 가능해요?|방문 예약도 되나요?|예약 어떻게 하나요?|어디서 예약하나요?'),
(41,'대기','당일 방문 가능한가요?|예약 없이 가도 돼요?|바로 방문해도 돼요?|오늘 그냥 가도 돼요?|워크인 되나요?|예약 안 하고 방문해도 되나요?'),
(43,'2시간 권장','예약 취소 기한은요?|언제까지 예약 변경해요?|예약을 바꾸려면 몇 시간 전에 말하죠?|예약 시간 변경 언제까지 되나요?|예약 취소 언제까지 하나요?|예약을 취소하려면 언제 연락해요?'),
(44,'15분','지각하면 어떻게 돼요?|예약에 늦으면요?|15분 늦어도 되나요?|예약 시간보다 늦을 것 같아요|예약 지각 규정은?|20분 늦으면 어떻게 되죠?'),
(55,'2시간 무료','주차 무료인가요?|주차장 어디예요?|무료 주차 시간 알려주세요|차는 어디에 대나요?|차 가지고 가도 돼요?|주차할 수 있나요?'),
(56,'반려동물 사전','반려동물 동반 돼요?|강아지 데려가도 돼요?|고양이랑 방문 가능해요?|반려견 동반 되나요?|애견 출입 가능해요?|반려동물 데리고 갈 수 있나요?'),
(58,'카드 현금 계좌이체','결제 방법은요?|카드 되나요?|현금영수증 발급 가능해요?|계좌이체 가능해요?|현금으로 내도 되나요?|결제 수단 알려주세요'),
(51,'10%','첫 방문 할인 있나요?|신규 고객 혜택은요?|처음 가는데 할인돼요?|첫방문 펌 할인 얼마예요?|처음 염색 할인 있나요?|첫 방문 할인율은요?'),
(52,'중복 불가','할인 중복 되나요?|다른 할인과 같이 써도 돼요?|중복 할인 가능해요?|커트도 할인돼요?|제품 구매 할인되나요?|기장 추가금도 할인돼요?'),
(30,'20,000 40,000','기장 추가금 얼마예요?|어깨 아래 추가 비용은요?|긴 머리 염색 추가금은?|가슴 아래 기장 추가 얼마죠?|길이 추가 요금이 궁금해요|펌 기장 추가 가격은?'),
(28,'포함','부가세 포함인가요?|부가가치세 따로 내나요?|VAT 포함이에요?|가격에 세금 포함됐나요?|부가세 별도인가요?|요금에 부가세 들어가요?'),
(11,'30분 2시간','커트 마지막 접수는?|펌 마지막 예약 시간은요?|염색 몇 시간 전까지 접수해요?|커트 마감 몇 분 전까지 되나요?|펌 접수 마감은 언제죠?|라스트 오더 언제인가요?'),
(45,'직원 확인','예약금 환불 가능한가요?|취소 수수료 있나요?|예약금 돌려받을 수 있어요?|예약 취소 수수료 얼마죠?|예약금 환급은요?|위약금 얼마인가요?'),
(-1,'','와이파이 비밀번호는요?|발레파킹 비용은요?|새벽 두 시에 배달되나요?|네일아트 가격은?|속눈썹 연장도 해요?|학생 할인율은요?|생일 쿠폰 있나요?|두피 마사지 얼마인가요?|영어 상담 되나요?|상품권 판매해요?')]:
 add('미등록' if n<0 else '정책',n,words,qs)
assert len(set(c[-1] for c in cases))==len(cases)
signature=hashlib.sha256((raw+json.dumps(cases)).encode()).hexdigest()
if mode=='before':(out/'hash').write_text(signature)
assert signature==(out/'hash').read_text()
doc=dict(id=sid,name=name,kind='문서',facts=facts)
if hasattr(k,'prepare'):k.prepare(doc)
items=[dict(x,ref=f'{sid}-{i}') for i,x in enumerate(facts[0].get('expectedQuestions',[])) if not hasattr(sq,'usable') or sq.usable(x['topic'])]
def run(q):
 return a.consult(dict(sector='미용실',rules=[]),[doc],sq.match_expected(q,items),q)
for *_,q in cases:run(q)
times=[];rows=[]
for cat,n,words,q in cases:
 samples=[]
 for _ in range(7):
  t=time.perf_counter_ns();r=run(q);samples.append((time.perf_counter_ns()-t)/1e6)
 times.extend(samples)
 ok=r['review'] if n<0 else not r['review'] and facts[n]['place'] in r['source'] and all(w in r['answer'] for w in words.split())
 rows.append([cat,q,n,words,int(ok),r['answer'],r['source'],round(statistics.median(samples),4)])
with (out/(mode+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['유형','질문','근거번호','필수어','정답','응답','근거','중앙값ms']);w.writerows(rows)
print(len(rows),sum(r[4] for r in rows),statistics.mean(times),statistics.median(times),statistics.quantiles(times,n=100)[94])
for cat in dict.fromkeys(r[0] for r in rows):print(cat,sum(r[4] for r in rows if r[0]==cat),sum(r[0]==cat for r in rows))
print('misses',[r[1] for r in rows if not r[4]][:15])
