"""Conservative, whole-question routing for the local demonstration stores."""
from functools import lru_cache
from pathlib import Path
import re

DOC=Path(__file__).resolve().parents[2]/'docs/callback/콜하루_업종별_프롬프트.md'
CLARIFY={
    '염색':'뿌리 염색과 전체 염색 중 어떤 시술을 원하세요?',
    '컷':'여성 컷, 남성 컷, 어린이 컷 중 어떤 시술을 원하세요?',
    '펌':'일반 펌과 디지털 펌 중 어떤 시술을 원하세요?',
}
HOURS=('영업시간','운영시간','진료시간','상담시간')
SERVICES={
    '미용실':{'여성컷':('컷','여성 '),'남성컷':('컷','남성 '),'뿌리염색':('뿌리 염색','')},
    '네일아트':{'손젤원컬러':('손 젤 원컬러',''),'발젤원컬러':('발 젤 원컬러','')},
}


@lru_cache(maxsize=1)
def catalog():
    entries={}
    if not DOC.is_file():
        return entries
    sections=re.split(r'(?m)^# 업종 정보: (.+)\n',DOC.read_text('utf8'))
    for sector,section in zip(sections[1::2],sections[2::2]):
        if sector.startswith('('):
            continue
        lines=dict(re.findall(r'(?m)^- ([^:\n]+): (.+)$','\n'.join(section.splitlines()[:15])))
        items=entries[sector]={}
        for key in (*HOURS,'위치','주차'):
            if key not in lines:
                continue
            value=lines[key]
            if key in HOURS:
                value=value.split(', 매주')[0]
                if sector=='음식점':
                    value+=', 오후 3시부터 오후 5시까지는 쉬는 시간'
                if sector=='병원':
                    value+=', 평일 오후 1시부터 2시까지는 점심시간'
                value=re.sub(r'시 ~ ', '시부터 ',value)
                value=re.sub(r'분 ~ ', '분부터 ',value)
                value=re.sub(r'(부터 (?:오전 |오후 )?\d+시(?: \d+분)?)(?=,|$)',r'\1까지',value)
            items[key]=key+('는 ' if key in ('위치','주차') else '은 ')+value+'입니다.'
            day=re.search(r'매주 (.+요일) 휴무',lines[key])
            if day:
                items['휴무일']='매주 '+day[1]+' 휴무입니다.'
        if sector=='숙박업' and '- 입실 오후 3시, 퇴실 오전 11시' in section:
            items['입실시간']='입실은 오후 3시, 퇴실은 오전 11시입니다.'
        for service,(key,gender) in SERVICES.get(sector,{}).items():
            value=lines.get(key,'')
            price=re.search(gender+r'([\d,]+원(?:부터)?)',value)
            if price:
                name=(gender+key).strip()
                items[service]=name+('은 ' if name.endswith(('컷','색')) else '는 ')+price[1]+'입니다.'
    return entries


@lru_cache(maxsize=1)
def durations():
    result={}
    if DOC.is_file():
        for sector,services in SERVICES.items():
            section=DOC.read_text('utf8').partition('# 업종 정보: '+sector+'\n')[2].split('# 업종 정보:')[0]
            for service,(key,_) in services.items():
                match=re.search(r'(?m)^- '+re.escape(key)+r': .+ / (약 [0-9시간분 ]+)$',section)
                if match:
                    result[sector,service]=match[1]+'입니다.'
    return result


@lru_cache(maxsize=1)
def phrases():
    return frozenset(phrase for items in catalog().values() for phrase in items.values()).union(CLARIFY.values(),durations().values())


TAIL=r'(?:은|는|이|가|을|를|도|좀)?(?:좀)?(?:알려줘요?|알려주세요|말해주세요|궁금해요|어떻게되나요|어떻게돼요|몇시인가요|몇시에요|몇시예요|언제예요|언제인가요|언제에요|요)?'
PRICE=r'(?:은|는|이|가)?(?:가격|비용|요금)?(?:이|은|는|을|좀)?(?:얼마(?:인가요|예요|에요|죠|입니까|야|나요|고|이고|인지)?|알려주세요|궁금해요|어떻게돼요|어떻게되나요|이요|요)?'
DURATION=r'(?:소요)?시간(?:이|은|도|을)?(?:얼마나걸(?:려요|리나요|리는지)|알려주세요|궁금해요|어떻게돼요)?'


def route(sector,heard):
    """Return (recorded answer, remaining question). Never guess from a substring."""
    items=catalog().get(sector,{})
    text=re.sub(r'[\s?？.!~,]','',heard).replace('커트','컷')
    text=re.sub(r'^(?:안녕하세요|저기요|혹시)','',text)
    text=text.replace('여자컷','여성컷').replace('남자컷','남성컷')
    text=re.sub(r'(?:알려주실수있나요|알려주실래요|알려주시겠어요|알려줘요?)$','알려주세요',text)
    text=re.sub(r'얼마(?:인가요|입니까|예요|에요|죠|야|요)?$','얼마',text)
    text=re.sub(r'(?:얼마이며|얼마구요|얼마예요그리고|얼마에요그리고)','얼마이고',text)
    text=re.sub(r'(?:가격과시간을)?각각한문장으로(?:말해|알려)주세요$','',text)
    if sector=='미용실':
        for name,question in CLARIFY.items():
            if re.fullmatch(name+r'(?:이요|요|가격|얼마예요|얼마|가격이얼마)?',text):
                return question,''
    for service in SERVICES.get(sector,{}):
        if service not in items or not text.startswith(service):
            continue
        suffix=text[len(service):]
        if not re.search('가격|비용|요금|얼마(?!나)',suffix):
            continue
        if re.fullmatch(PRICE+r'(?:과|와|그리고|랑|하고)?'+DURATION,suffix):
            return items[service],service+' 소요 시간만 한 문장으로 알려주세요.'
        if re.fullmatch(PRICE,suffix) and not suffix.endswith(('고','인지','을')):
            return items[service],''
    for key in HOURS:
        if key not in items:
            continue
        query=text.removeprefix('하루헤어') if sector=='미용실' else text
        name='(?:영업|운영)시간' if key in HOURS[:2] else key
        if '휴무일' in items and re.fullmatch(name+r'(?:과|이랑|및|하고|그리고)(?:정기)?휴무일'+TAIL,query):
            return items[key],'정기 휴무일만 한 문장으로 알려주세요.'
        if re.fullmatch(name+TAIL,query):
            return items[key],''
    for key,pattern in [('위치',r'(?:매장)?위치(?:가어디(?:예요|에요|인가요|죠))?'),
                        ('주차',r'주차(?:장|안내|가능한가요|되나요|할수있나요)?'),
                        ('휴무일',r'(?:정기)?휴무일'),('입실시간',r'(?:입실|퇴실|체크인|체크아웃)시간')]:
        if key in items and re.fullmatch(pattern+TAIL,text):
            return items[key],''
    return None
