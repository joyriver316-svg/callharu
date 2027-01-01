"""Korean numeric speech: conservative parsing and per-call confirmation."""
import re
import threading
from datetime import date
from pathlib import Path
from voice.stt.travel_stt import spoken_number

RETRY_PROMPTS = {
    "일수": "출발 며칠 전인지 한 번 더 말씀해 주세요.",
    "날짜": "출발일과 취소일을 월, 일 순서로 다시 말씀해 주세요.",
    "비율": "몇 퍼센트인지 다시 말씀해 주세요.",
    "금액": "금액을 원 단위로 다시 말씀해 주세요.",
}
RETRY_OTHER = "숫자와 단위를 포함해 다시 말씀해 주세요."
RETRY_FAILED = "숫자를 정확히 확인하지 못했습니다. 담당 직원의 확인이 필요합니다."

NUM=r"(?:[0-9]+|[일이삼사오육칠팔구십백천만]+)"
DATE=re.compile(fr"(?:(\d{{4}})년)?({NUM})월({NUM})일")
DAY=re.compile(fr"({NUM})일전|(하루|이틀|사흘|나흘|닷새|엿새|일주일)전|전날|전일")
RATE=re.compile(fr"({NUM})(?:퍼센트|퍼센|프로|%)")
WON=re.compile(fr"([0-9]+만(?:[0-9]+천)?|[0-9]+천|{NUM})원")
NATIVE=("하루","이틀","사흘","나흘","닷새","엿새","일주일")
UNCLEAR=re.compile("다세전|닷세전|다새전|이틀인지|며칠인지|모르겠|헷갈|정확하지|아니라|말고|정정")
_lock=threading.Lock()
_beam=None

def clean(text):
    text=re.sub(r"(?<=[금율액])이\s+(?=[일이삼사오육칠팔구십백천만0-9])","",text)
    return re.sub(r"[\s,?!。]","",text).replace("십이월","12월").replace("시월","10월").replace("유월","6월")

def number(s):
    if s.isdigit():
        return int(s)
    if s[0].isdigit():
        return sum(int(x)*{"만":10000,"천":1000}[unit] for x,unit in re.findall(r"(\d+)(만|천)",s))
    return spoken_number(s)

def parse(text):
    s=clean(text)
    dates=[]
    for y,m,d in DATE.findall(s):
        dates.append((int(y or 0),number(m),number(d)))
    s=DATE.sub(" ",s)
    days=[]
    for value,native in DAY.findall(s):
        days.append(number(value) if value else NATIVE.index(native)+1 if native else 1)
    if re.search("출발당일|여행당일|당일에취소|당일취소|노쇼|연락없이불참",s):
        days.append(0)
    rates=[number(x) for x in RATE.findall(s)]
    costs=[number(x) for x in WON.findall(s)]
    return {k:tuple(v) for k,v in (("날짜",dates),("일수",days),("금액",costs),("비율",rates)) if v}

def gap(text):
    s=clean(text)
    matches=list(DATE.finditer(s))
    if len(matches)!=2:
        return None
    a,b=matches
    mid=s[a.end():b.start()]
    end=s[b.end():]
    prefix=s[:a.start()]
    if "출발" in prefix and "취소" in mid and "출발" not in mid:
        first,second=b,a
    elif "취소" in prefix and "출발" in mid and "취소" not in mid:
        first,second=a,b
    elif "출발" in mid and "취소" in end:
        first,second=b,a
    elif "취소" in mid and "출발" in end:
        first,second=a,b
    else:
        return None
    def todate(m):
        y,month,day=m.groups()
        return date(int(y or 2000),number(month),number(day))
    try:
        begin,finish=todate(first),todate(second)
        if bool(first[1])!=bool(second[1]):
            return None
        if not first[1] and (begin.month!=finish.month or (begin.month==2 and finish.day==29)):
            return None
        n=(finish-begin).days
        return n if 0<=n<=365 else None
    except (OverflowError,ValueError):
        return None

def second_pass(pcm):
    """Re-decode the same 16 kHz waveform, without any expected values."""
    global _beam
    from voice.stt import voice
    with _lock:
        if _beam is None:
            _beam=voice.make_zipformer(travel=True,beams=9,score=5.0,
                hotwords_path=Path(__file__).with_name("numeric_hotwords.txt"))
        return voice.replay_complete_zipformer(_beam,pcm)

def describe(values):
    bits=[]
    for k,items in values.items():
        for v in items:
            if k=="날짜":
                bits.append((str(v[0])+"년 " if v[0] else "")+f"{v[1]}월 {v[2]}일")
            elif k=="일수":
                bits.append({0:"출발 당일",1:"하루 전",2:"이틀 전",3:"사흘 전",5:"오 일 전"}.get(v,f"{v}일 전"))
            elif k=="금액":
                bits.append(f"{v//10000}만 원" if v and v%10000==0 else f"{v:,}원")
            else:
                bits.append(f"{v}퍼센트")
    return ", ".join(bits)

def check(text,alt=None):
    values=parse(text)
    other=parse(alt) if alt is not None else values
    s=clean(text)
    if not values and re.search(r"\d",s) and re.search("출발|취소|계약금|잔금|위약금|환불|비율|퍼센트",s):
        return "숫자",None
    missing=set(values)^set(other)
    bad=next((k for k,v in values.items() if v!=other.get(k) or
              (k!="날짜" and len(set(v))>1)),None)
    if bad or missing:
        unit=bad or sorted(missing)[0]
        return unit,None
    if re.search(r"\d+[.점]\d+(?:%|퍼|만|원)|[0-9]억|[일이삼사오육칠팔구십백천]억",s):
        return "금액 또는 비율",None
    for year,month,day in values.get("날짜",()):
        try:
            date(year or 2000,month,day)
        except (ValueError,OverflowError):
            return "날짜",None
    if "날짜" in values and alt is not None and gap(text)!=gap(alt):
        return "날짜",None
    if "날짜" in values and ("취소" in s or "환불" in s):
        if gap(text) is None or "일수" in values:
            return "일수",None
    if re.search("다세전|닷세전|다새전|사을전",s):
        return "일수",None
    if not values and re.search("몇인지모르|며칠인지모르|얼마인지헷갈",s):
        return "일수" if "며칠" in s else "숫자",None
    if values and UNCLEAR.search(s):
        return next(iter(values)),None
    if "비율" in values and any(n>100 for n in values["비율"]):
        return "비율",None
    if "금액" in values or "날짜" in values or "비율" in values:
        if "날짜" in values and gap(text) is not None:
            labels=describe({"날짜":values["날짜"]}).split(", ")
            roles=("출발일","취소일") if s.find("출발")<s.find("취소") else ("취소일","출발일")
            rest=describe({k:v for k,v in values.items() if k!="날짜"})
            parts=[a+"은 "+b for a,b in zip(roles,labels)]
            return "숫자",", ".join(parts+([rest] if rest else []))
        return "숫자",describe(values)
    return None,None

class Guard:
    def __init__(self):
        self.pending=None
        self.attempts=0
        self.alternate=None

    def listen(self,text,pcm,rate=16000):
        self.alternate=None
        if not pcm:
            return
        try:
            if rate!=16000:
                import numpy as np
                x=np.frombuffer(pcm,dtype="<i2")
                pcm=np.interp(np.arange(0,len(x),rate/16000),np.arange(len(x)),x).astype("<i2").tobytes()
            self.alternate=second_pass(pcm)
        except Exception:
            self.alternate=""

    def resolve(self,text):
        alt=self.alternate
        self.alternate=None
        previous=self.pending
        if previous:
            original,unit,readback=previous
            if readback and (alt is None or re.fullmatch(r"(네|예|응|맞아요|맞습니다|네맞아요|네맞습니다|그렇습니다|네그렇습니다)[.]*",clean(alt))) and re.fullmatch(r"(네|예|응|맞아요|맞습니다|네맞아요|네맞습니다|그렇습니다|네그렇습니다)[.]*",clean(text)):
                self.pending=None
                self.attempts=0
                return original,None
            # Only carry non-numeric context into a correction. Never reuse a disputed amount.
            if not parse(text):
                if re.search("다른질문|그만|됐어요",clean(text)):
                    self.pending=None
                    self.attempts=0
                    return text,None
                return self.retry(original,unit,None)
            if unit in ("금액","비율","일수","날짜") and unit not in parse(text) and not (unit in ("일수","날짜") and ("일수" in parse(text) or gap(text) is not None)):
                return self.retry(original,unit,None)
            if not re.search("취소|환불|계약금|잔금|요금|배상",text):
                s=clean(previous[0])
                tags=["숙박여행" if "숙박" in s else "당일치기" if re.search("당일여행|당일치기",s) else "",
                      "개인사정" if re.search("개인|제가|본인",s) else "여행사가" if "여행사가" in s else "",
                      "취소" if re.search("취소|환불",s) else "계약금" if "계약금" in s else "잔금" if "잔금" in s else ""]
                text=" ".join(tags+[text]).strip()
        unit,readback=check(text,alt)
        if previous and readback and parse(previous[0])==parse(text) and not UNCLEAR.search(clean(text)):
            unit=None
        if unit:
            return self.retry(text,unit,readback)
        self.pending=None
        self.attempts=0
        return text,None

    def retry(self,original,unit,readback):
        self.attempts+=1
        if self.attempts>2:
            self.pending=None
            self.attempts=0
            return "", RETRY_FAILED
        self.pending=(original,unit,readback)
        if readback:
            return "",f"제가 들은 내용은 {readback}입니다. 맞으신가요?"
        return "",RETRY_PROMPTS.get(unit, RETRY_OTHER)

def repeat_question(question,pending,heard):
    # The simulated customer may repeat its own intent; the agent receives only decoded audio.
    original,unit,readback=pending
    if readback and parse(question)==parse(original)==parse(heard) and parse(original):
        return "네, 맞습니다."
    return question.replace("닷새 전","오 일 전").replace("사흘 전","삼 일 전").replace("당일 여행","당일치기 여행")
