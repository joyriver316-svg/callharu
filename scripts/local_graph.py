"""Disposable ArcadeDB projection. All calls serialized by local_shop.lock."""
import atexit
import hashlib
import json
import logging
import re
from time import monotonic

if __package__:
    from . import local_knowledge as kb
else:
    import local_knowledge as kb

log = logging.getLogger(__name__)
SCHEDULE = '영업 일정'
PARK = '주차 조건'
OWNER = '사장님 학습'
RELATIONS = '상담 주제별 근거'
RATE = re.compile(r'(\d{1,3})(시간|분)\s*무료[,，]?\s*(?:이후|초과)\s*(\d{1,3})분당\s*(\d{1,7})원[.]?')


def projection(shop):
    data = shop.data
    values = data['values']
    sector = values['sector']
    branches = {}
    for _, name, value in kb.triples(values, data['rules']):
        if name in ('영업 시작','영업 종료','휴무일','브레이크타임','영업시간'):
            group = SCHEDULE
        elif '주차' in name:
            group = PARK
        elif name in kb.INDUSTRY.get(sector, {}):
            group = sector+' 안내'
        else:
            group = '기본 안내'
        branches.setdefault(group, {})[name] = value
    rate = RATE.fullmatch(str(branches.get(PARK, {}).get('주차','')).replace(',000','000'))
    if rate and int(rate[3]) and int(rate[4]):
        branches[PARK].update({'무료 주차 시간(분)':int(rate[1])*(60 if rate[2]=='시간' else 1),
                               '과금 단위(분)':int(rate[3]),'단위 요금(원)':int(rate[4])})
    # Keep explicit exceptions separate from general opening hours or availability.
    limits={}
    for topic,pattern in [('단체 예약',r'(최소|최대)\s*(\d{1,3})\s*(?:명|인)'),
                          ('포장',r'(?:용기|포장)\s*(?:비용|비|값)?\s*(무료|\d[\d,]*원)')]:
        for m in re.finditer(pattern,shop.options.get(topic,'')):
            key='포장 비용' if topic=='포장' else '단체 '+m[1]+' 인원'
            value=m[1] if topic=='포장' else int(m[2])
            limits[key]=value if limits.get(key,value)==value else None
    if limits:
        branches['이용 조건']={k:v for k,v in limits.items() if v is not None}
    for q, row in shop.matches.items():
        branches.setdefault(OWNER, {})[q] = shop.options[row['topic']] if row['topic'] else row['answer']
    links=getattr(getattr(shop,'library',None),'relations',{})
    if links:
        branches[RELATIONS]=dict(links)
    return branches


class Graph:
    def __init__(self, path):
        import arcadedb
        self.db = arcadedb.open_database(str(path)) if path.exists() else arcadedb.create_database(str(path))
        try:
            self.schema()
        except Exception:
            self.close()
            raise

    def schema(self):
        for kind, name in [('vertex','ShopNode'),('vertex','Branch'),('vertex','Evidence'),
                           ('edge','HasBranch'),('edge','HasFact')]:
            self.db.command('sql',f'create {kind} type {name} if not exists buckets 1')

    def close(self):
        self.db.close()

    def attach(self, shop):
        shop.graph = None
        if not shop.data:
            return
        tenant = shop.path.stem
        groups = projection(shop)
        digest = hashlib.sha256(json.dumps(groups,sort_keys=True).encode()).hexdigest()
        found = list(self.db.query('sql','select stamp from ShopNode where tenant=?',tenant))
        if len(found)!=1 or found[0].get('stamp')!=digest:
            cmd = self.db.command
            with self.db.transaction():
                for node in ('Evidence','Branch','ShopNode'):
                    cmd('sql',f'delete vertex from {node} where tenant=?',tenant)
                cmd('sql','create vertex ShopNode set tenant=?, stamp=?',tenant,digest)
                for group, facts in groups.items():
                    cmd('sql','create vertex Branch set tenant=?, category=?',tenant,group)
                    for label, value in facts.items():
                        cmd('sql','create vertex Evidence set tenant=?, category=?, label=?, payload=?',
                            tenant,group,label,json.dumps(value,ensure_ascii=False))
                    cmd('sql','create edge HasFact from (select from Branch where tenant=? and category=?) '
                        'to (select from Evidence where tenant=? and category=?)',tenant,group,tenant,group)
                cmd('sql','create edge HasBranch from (select from ShopNode where tenant=?) '
                    'to (select from Branch where tenant=?)',tenant,tenant)
        shop.graph = View(self.db, tenant, digest, shop.generation)


class View:
    def __init__(self, db, tenant, digest, generation):
        self.cache = {}
        self.db, self.tenant, self.digest, self.generation = db,tenant,digest,generation

    def read(self, group=None):
        if group in self.cache:
            return self.cache[group]
        path = "out('HasBranch')" + ("[category=?]" if group else "") + ".out('HasFact')"
        params = ([group] if group else [])+[self.tenant,self.digest]
        rows = self.db.query('sql',f'select expand({path}) from ShopNode where tenant=? and stamp=?',*params)
        result = {}
        for row in rows:
            category = row.get('category')
            if row.get('tenant')==self.tenant and (group is None or category==group):
                result.setdefault(category,{})[row.get('label')] = json.loads(row.get('payload'))
        if group is None:
            return result
        self.cache[group] = result.get(group,{})
        return self.cache[group]


_graph = None
_retry = 0


def sync(shop):
    global _graph, _retry
    if not shop.data or getattr(getattr(shop,'graph',None),'generation',None)==shop.generation:
        return
    shop.graph = None
    if monotonic() < _retry:
        return
    try:
        if _graph is None:
            _graph = Graph(shop.path.parent/'arcade-v1')
            atexit.register(_graph.close)
        _graph.attach(shop)
    except Exception as exc:
        _retry = monotonic()+30
        log.warning('Graph unavailable (%s), using local search',type(exc).__name__)


def read(shop, group=None):
    view = getattr(shop,'graph',None)
    if view and view.generation==shop.generation:
        try:
            return view.read(group)
        except Exception as exc:
            shop.graph = None
            log.warning('Graph read failed (%s)',type(exc).__name__)
    return {}


_DURATION = re.compile(r'(?:(\d{1,3}|한|두|세|네|다섯)시간(?:(\d{1,2})분|(반))?|(\d{1,3})분)')
_CLOCK = re.compile(r'(오전|오후|저녁|아침)?(\d{1,2})시(?!간)(?:(\d{1,2})분|(반))?')
_WEEK = r'[월화수목금토일]요일'


def answer(topic, text, source, review=False):
    return dict(topic=topic, answer=text, source='홈 · 그래프 · '+source, review=review)


def parking(facts, duration):
    if '무료 주차 시간(분)' not in facts:
        return None
    hour, minute, half, only = duration.groups()
    hours = int(hour or 0) if not hour or hour.isdigit() else ('한','두','세','네','다섯').index(hour)+1
    minutes = hours*60 + int(only or minute or (30 if half else 0))
    if not minutes or minutes>1440:
        return None
    extra = minutes-facts['무료 주차 시간(분)']
    if extra<=0:
        return answer('주차',f'{minutes}분 주차는 무료입니다.',PARK)
    unit = facts.get('과금 단위(분)')
    if not unit or extra%unit:
        return answer('주차',facts['주차']+' 정확한 추가 요금은 담당자 확인이 필요합니다.',PARK,True)
    cost = extra//unit*facts['단위 요금(원)']
    return answer('주차',f'{minutes}분 주차 시 무료 시간을 뺀 {extra}분의 요금은 {cost:,}원입니다.',PARK)


def schedule(facts, q, match, day):
    weekly = facts.get('휴무일','')
    if not facts:
        return None
    def unknown():
        return answer('영업 일정','해당 시간의 영업 여부는 담당자 확인이 필요합니다.',SCHEDULE,True)
    if (not re.fullmatch(_WEEK,day) or not re.fullmatch(
            r'매주 '+_WEEK+r'(?:, '+_WEEK+r')*은 휴무입니다[.]?|연중무휴입니다[.]?',weekly)
            or re.search('공휴일|명절|이번주|다음주|오늘|내일|모레|특별|임시|평일|주말',q)
            or re.search('요일|주말|공휴일|격주|변경|평일|제외',facts.get('영업시간',''))):
        return unknown()
    if day in weekly:
        return answer('휴무일',day+'은 정기 휴무입니다.',SCHEDULE)
    period, h, m, half = match.groups()
    h,m = int(h),int(m or (30 if half else 0))
    if h>23 or m>=60 or (period and not 1<=h<=12) or (not period and 1<=h<=12):
        return unknown()
    if period:
        h = h%12 + (12 if period in ('오후','저녁') else 0)
    clock = f'{h:02}:{m:02}'
    start,end = facts.get('영업 시작'),facts.get('영업 종료')
    if not start or not end or start>=end:
        return unknown()
    prefix = f'{day} {clock}에는 '
    if not start<=clock<end:
        text = prefix+f'영업하지 않습니다. 정규 영업시간은 {start}부터 {end}까지입니다.'
    else:
        pause = facts.get('브레이크타임','')
        if pause not in ('없음','브레이크타임은 없습니다.'):
            t = r'((?:[01]\d|2[0-3]):[0-5]\d)'
            interval = re.fullmatch(r'(?:브레이크타임은 )?'+t+r'\s*[~～–-]\s*'+t+r'(?:입니다[.]?)?',pause)
            if not interval or not start<=interval[1]<interval[2]<=end:
                return unknown()
            if interval[1]<=clock<interval[2]:
                return answer('영업 일정',prefix+f'브레이크타임입니다. {interval[2]}부터 다시 영업합니다.',SCHEDULE)
        text = prefix+'정규 일정상 영업합니다.'
    return answer('영업 일정',text,SCHEDULE)


def evaluate(shop, query, part, history, day):
    q = re.sub(r'\s','',query)
    raw = re.sub(r'\s','',part)
    if re.search('예약|주문|접수|배달|포장|배송|수업|조식|취소|할인|발렛|충전|주차장위치|추가로',q+raw):
        return None
    durations = list(_DURATION.finditer(raw))
    # Let the existing semantic index identify car-related paraphrases.
    if len(durations)==1 and not re.search('주차|파킹',q) and re.search('자동차|자가용|차를|차세울|차둘곳',raw):
        candidate = shop.responses(_DURATION.sub('',part.replace(' ','')))
        if candidate['topic']=='주차' and not candidate['review']:
            q = '주차'+q
    if len(durations)==1 and ('주차' in q or '파킹' in q or
            (history and history[-1]=='주차' and re.match(r'(?:그럼|그러면)?(?:\d+|한|두|세|네|다섯)(?:시간|분)',raw))):
        if not re.search(r'\d{4}|[.,]\d|추가|초과|유료시간|주말|평일|요일|대당|여러대|두대|[2-9]대',raw):
            return parking(read(shop,PARK),durations[0])
        return None
    q = re.sub(r'(\d{1,2}):(\d{2})',r'\1시\2분',q)
    clocks = list(_CLOCK.finditer(q))
    days = re.findall(_WEEK,q)
    if (len(clocks)==1 and len(days)<=1 and not re.search('주차|부터|까지|이후|이전|시간|몇시',q)
            and re.search(r'영업|문열|문여|열어|여나요|닫|방문|가도|갈수|장사|운영|쉬나요|그날|그때|브레이크',q)):
        return schedule(read(shop,SCHEDULE),q,clocks[0],days[0] if days else day)
    return None


def corroborate(shop, result):
    """Resolve a semantic candidate against its current branch before citing it."""
    if not result['source'].endswith('유사 질문'):
        return result
    topic = result['topic']
    if result['source'].startswith('사장님'):
        group = OWNER
    elif topic in ('영업시간','휴무일','브레이크타임','영업 시작','영업 종료'):
        group = SCHEDULE
    elif topic=='주차':
        group = PARK
    elif topic in kb.INDUSTRY.get(shop.data['values']['sector'],{}):
        group = shop.data['values']['sector']+' 안내'
    else:
        group = '기본 안내'
    facts = read(shop,group)
    if (result['answer'] in facts.values() if group==OWNER else facts.get(topic)==result['answer']):
        return dict(result,source=result['source']+' · 그래프 확인')
    return result
