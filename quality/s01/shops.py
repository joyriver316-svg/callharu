"""S01 practice only. Publish a store snapshot and its affected clips in one transaction."""
from contextlib import closing
from datetime import datetime, timedelta, timezone, date
import json
import re
import uuid

from quality.s01 import fixed
from quality.s01 import mic_intent as intent
from quality.s01.fixed import require

SCHEMA = """
CREATE TABLE IF NOT EXISTS s01_templates(
 sector TEXT PRIMARY KEY, revision TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS s01_shops(
 sector TEXT, shop TEXT, revision TEXT NOT NULL, name TEXT NOT NULL, facts TEXT NOT NULL,
 PRIMARY KEY(sector,shop), UNIQUE(sector,name));
CREATE TABLE IF NOT EXISTS s01_clips(
 sector TEXT, shop TEXT, item TEXT, text TEXT NOT NULL, pcm BLOB NOT NULL,
 PRIMARY KEY(sector,shop,item));
"""
KST = timezone(timedelta(hours=9))
DAYS = '월화수목금토일'
UNKNOWN = '등록된 정보가 없어 매장 확인이 필요합니다.'
HOURS = '영업시간'


def definitions(sector):
    label = next((k for k in intent.HOURS if k in intent.catalog().get(sector, {})), HOURS)
    items = {
        HOURS: (label + '은 {시작}부터 {종료}까지입니다.', ['시작','종료']),
        '휴무일': ('{휴무안내}', ['휴무안내']),
        '위치': ('위치는 {위치}입니다.', ['위치']),
        '주차': ('{주차}', ['주차']),
    }
    if sector == '숙박업':
        items['입실시간'] = ('{입퇴실안내}', ['입퇴실안내'])
    for key, (service, gender) in intent.SERVICES.get(sector, {}).items():
        name = gender + service
        items[key] = (name + ' 가격은 {' + key + '가격}입니다.', [key+'가격'])
        items[key+'시간'] = (name + ' 소요 시간은 약 {' + key + '분}입니다.', [key+'분'])
    return items


def config(db, sector):
    row = db.execute('SELECT * FROM s01_templates WHERE sector=?',(sector,)).fetchone()
    templates = {k:v[0] for k,v in definitions(sector).items()}
    if row:
        templates.update(json.loads(row['data']))
    return (row['revision'] if row else '0'), templates


def shops(db, sector):
    return {r['shop']:dict(id=r['shop'],name=r['name'],version=r['revision'],facts=json.loads(r['facts']))
            for r in db.execute('SELECT * FROM s01_shops WHERE sector=? ORDER BY name',(sector,))}


def string(value, limit=80):
    require(isinstance(value,str) and len(value.strip()) <= limit and not re.search(r'[{}<>\x00-\x1f]',value),
            f'특수문자 없이 {limit}자 이내로 입력하세요.')
    return value.strip()


def checked_templates(sector, data):
    defs = definitions(sector)
    require(isinstance(data,dict) and data.keys()==defs.keys(),'템플릿 항목을 확인하세요.')
    result = {}
    for key, (_, names) in defs.items():
        value = data[key]
        require(isinstance(value,str) and 0<len(value.strip())<=120 and
                sorted(re.findall(r'\{([^{}]+)\}',value))==sorted(names) and
                not re.search(r'[{}<>\d\x00-\x1f]',re.sub(r'\{[^{}]+\}','',value)),
                key+' 템플릿에 지정된 변수를 한 번씩 사용하고 숫자는 기준정보에 입력하세요.')
        result[key] = value.strip()
    return result


def checked_facts(sector, data):
    allowed = {'시작','종료','휴무','임시휴무','위치','주차'}
    if sector=='숙박업':
        allowed.add('입퇴실안내')
    for key in intent.SERVICES.get(sector,{}):
        allowed.update([key+'가격',key+'분'])
    require(isinstance(data,dict) and data.keys()<=allowed,'지원하지 않는 기준정보입니다.')
    fields = {k:string(v,120) for k,v in data.items()}
    facts = {k:v for k,v in fields.items() if v}
    for k,v in facts.items():
        if k.endswith(('가격','분')):
            require(re.fullmatch('[1-9][0-9]{0,7}',v) and int(v)<=(1440 if k.endswith('분') else 99999999),
                    k+' 값을 확인하세요.')
    start,end = facts.get('시작',''),facts.get('종료','')
    if start or end:
        require(all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',x) for x in (start,end)) and start<end,
                '같은 날의 시작·종료 시각을 모두 확인하세요.')
    days = facts.get('휴무','')
    require(days=='없음' or (set(days)<=set(DAYS) and len(set(days))==len(days)<7),'정기 휴무 요일을 확인하세요.')
    if '임시휴무' in facts:
        try:
            dates = sorted({date.fromisoformat(v.strip()).isoformat() for v in facts['임시휴무'].split(',')})
        except ValueError:
            require(False,'임시휴무는 YYYY-MM-DD 형식으로 입력하세요.')
        facts['임시휴무'] = ','.join(dates)
    return facts


def clock(value):
    h,m = map(int,value.split(':'))
    return ('오전 ' if h<12 else '오후 ')+str(h%12 or 12)+'시'+(f' {m}분' if m else '')


def sentences(sector, templates, facts):
    values = dict(facts)
    for k,v in facts.items():
        if k in ('시작','종료'):
            values[k] = clock(v)
        elif k=='휴무':
            values['휴무안내'] = ('정기 휴무일은 없습니다.' if v=='없음' else
                               '매주 '+', '.join(d+'요일' for d in DAYS if d in v)+' 휴무입니다.')
        elif k.endswith('가격'):
            values[k] = f'{int(v):,}원'
        elif k.endswith('분'):
            values[k] = v+'분'
    out = {'확인':UNKNOWN}
    if facts.get('휴무') not in (None,'없음'):
        out['정기휴무'] = '해당 날짜는 정기 휴무일입니다.'
    if facts.get('임시휴무'):
        out['임시휴무'] = '해당 날짜는 임시 휴무일입니다.'
    for key,(_,names) in definitions(sector).items():
        if all(n in values for n in names):
            text = templates[key]
            for n in names:
                text = text.replace('{'+n+'}',values[n])
            require(len(text)<=200,key+' 안내가 200자를 초과합니다.')
            out[key] = text
    return out


def save(data):
    sector = data.get('sector')
    require(sector in fixed.store.SECTORS,'업종을 확인하세요.')
    editing = 'templates' in data
    with closing(fixed.database()) as db,db:
        db.execute('BEGIN')
        revision,templates = config(db,sector)
        stores = shops(db,sector)
        if editing:
            require(data.get('version')==revision,'템플릿이 변경되었습니다. 다시 열어 주세요.',409)
            templates = checked_templates(sector,data['templates'])
            targets = stores
        else:
            key = data.get('id')
            require(key is None or isinstance(key,str) and key in stores,'매장을 확인하세요.')
            require(data.get('version')==stores.get(key,{}).get('version'),'기준정보가 변경되었습니다. 다시 열어 주세요.',409)
            name = string(data.get('name'),40)
            require(name and all(s==key or x['name']!=name for s,x in stores.items()),'다른 매장명을 입력하세요.')
            key = key or uuid.uuid4().hex
            facts = checked_facts(sector,data.get('facts'))
            targets = {key:dict(facts=facts)}
        changed,removed = [],[]
        for sid,shop in targets.items():
            prior = dict(db.execute('SELECT item,text FROM s01_clips WHERE sector=? AND shop=?',(sector,sid)))
            current = sentences(sector,templates,shop['facts'])
            removed.extend((sector,sid,k) for k in prior.keys()-current.keys())
            changed.extend((sector,sid,k,v) for k,v in current.items() if prior.get(k)!=v)
    # Slow local synthesis must never block readers or publish a partial change.
    with fixed.render_lock:
        clips = [(*row,fixed.render(row[-1])) for row in changed]
    require(all(r[-1] and len(r[-1])%2==0 for r in clips),'음성 합성에 실패했습니다.')
    with closing(fixed.database()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        latest = shops(db,sector)
        require(config(db,sector)[0]==revision and (latest==stores if editing else
                latest.get(key)==stores.get(key) and all(s==key or x['name']!=name for s,x in latest.items())),
                '합성 중 정보가 변경되었습니다. 다시 열어 주세요.',409)
        version = uuid.uuid4().hex
        if editing:
            db.execute('INSERT OR REPLACE INTO s01_templates VALUES(?,?,?)',(sector,version,json.dumps(templates)))
        else:
            db.execute('INSERT OR REPLACE INTO s01_shops VALUES(?,?,?,?,?)',(sector,key,version,name,json.dumps(facts)))
        db.executemany('DELETE FROM s01_clips WHERE sector=? AND shop=? AND item=?',removed)
        db.executemany('INSERT OR REPLACE INTO s01_clips VALUES(?,?,?,?,?)',clips)
    return dict(id=None if editing else key,version=version,updated=[r[2] for r in changed],removed=len(removed))


def get_shop(db,sector,sid):
    row = db.execute('SELECT facts FROM s01_shops WHERE sector=? AND shop=?',(sector,sid)).fetchone()
    require(row,'선택한 매장을 찾지 못했습니다.',404)
    return json.loads(row[0])


def question_keys(sector, question, facts, today=None):
    q = fixed.normalize(question)
    q = re.sub('^(?:안녕하세요|저기요|혹시)','',q)
    when = re.match('^(오늘|내일|모레)(?:은|는)?',q)
    if when:
        q = q[when.end():]
    hours = r'(?:영업|운영|진료|상담)시간'
    holiday = r'(?:정기)?휴무일?'
    if re.fullmatch(hours+r'(?:과|이랑|및|하고|그리고)'+holiday+intent.TAIL,q) and not when:
        return [HOURS,'휴무일']
    if (re.fullmatch(hours+intent.TAIL,q) or re.fullmatch(
            r'(?:몇시(?:부터|까지)(?:영업|운영|진료)?(?:해요|하세요|하나요|인가요|예요|에요)?|몇시에(?:문)?(?:열어요|닫아요|여나요|닫나요))',q)
            or when and re.fullmatch(r'(?:영업|운영|진료|문열|쉬|휴무|휴일)(?:해요|하세요|하나요|인가요|나요|어요|예요|에요)?',q)):
        if when:
            day = (today or datetime.now(KST).date())+timedelta(days=['오늘','내일','모레'].index(when[1]))
            if day.isoformat() in facts.get('임시휴무','').split(','):
                return ['임시휴무']
            if '휴무' not in facts:
                return ['확인']
            if DAYS[day.weekday()] in facts['휴무']:
                return ['정기휴무']
        return [HOURS]
    if when:
        return ['확인']
    if re.fullmatch(holiday+intent.TAIL+'|언제쉬(?:세요|나요|어요)',q):
        return ['휴무일']
    if re.fullmatch(r'(?:매장)?위치(?:가어디(?:예요|에요|인가요|죠))?'+intent.TAIL,q):
        return ['위치']
    if re.fullmatch(r'주차(?:장|안내|가능한가요|되나요|할수있나요)?'+intent.TAIL,q):
        return ['주차']
    return []


def parts(db,sector,sid,question,rows,context):
    facts = get_shop(db,sector,sid)
    keys = question_keys(sector,question,facts) or fixed.match(sector,rows,question)
    keys = [HOURS if k in intent.HOURS else k for k in keys]
    if not keys:
        if re.search(r'시간|가격|금액|얼마|비용|요금|위치|주소|주차|마감|영업|휴무|쉬는|열어|닫|몇시|가능|요일|휴일|소요',fixed.normalize(question)):
            keys = ['확인']
        else:
            context.extend(r[0] for r in db.execute(
                "SELECT text FROM s01_clips WHERE sector=? AND shop=? AND item NOT IN ('확인','임시휴무','정기휴무')",(sector,sid)))
            return []
    templates = config(db,sector)[1]
    result = []
    for key in keys:
        if key in intent.CLARIFY and sector=='미용실':
            # Only the original disambiguation question is safe across stores.
            row = fixed.defaults(sector)[key]
            pcm = fixed.audio(db,sector,row)
            if pcm:
                result.append((row,pcm))
                continue
        clip = db.execute('SELECT text,pcm FROM s01_clips WHERE sector=? AND shop=? AND item=?',(sector,sid,key)).fetchone()
        if not clip:
            clip = db.execute("SELECT text,pcm FROM s01_clips WHERE sector=? AND shop=? AND item='확인'",(sector,sid)).fetchone()
            require(clip,'매장 음성을 확인하세요.',409)
            return [(dict(id='확인',text=clip[0],follow=''),clip[1])]
        result.append((dict(id=key,text=clip[0],follow='',template=templates.get(key)),clip[1]))
    return result


def install(app):
    @app.get('/quality/shops')
    def listing(sector:str):
        require(sector in fixed.store.SECTORS,'업종을 확인하세요.')
        with closing(fixed.database()) as db:
            db.execute('BEGIN')
            version,templates = config(db,sector)
            stores = shops(db,sector)
            for shop in stores.values():
                shop['answers'] = dict(db.execute('SELECT item,text FROM s01_clips WHERE sector=? AND shop=?',(sector,shop['id'])))
            return dict(version=version,templates=templates,services=list(intent.SERVICES.get(sector,{})),shops=list(stores.values()))

    @app.post('/quality/shops')
    def publish(data:dict):
        return save(data)

    @app.get('/quality/shops/audio')
    def audio(sector:str,shop:str,item:str):
        with closing(fixed.database()) as db:
            row = db.execute('SELECT pcm FROM s01_clips WHERE sector=? AND shop=? AND item=?',(sector,shop,item)).fetchone()
            require(row,'저장된 음성이 없습니다.',404)
            return fixed.wav_response(row[0])
