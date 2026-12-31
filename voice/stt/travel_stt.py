"""Term hints and conservative selection for Korean travel-policy speech."""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re

BALANCE_TYPO = re.compile(r"장\s*(?:끔|금|근|구|급)(?=[은는을를이도가의까지에\s.,!?]|$)")
BALANCE_UNCLEAR = re.compile(r"(?:여행|예약)\s*장\s*끔")
SNOW_TYPO = re.compile(r"(?:폭\s*소\s*(?:링|린|리)|혹\s*솔|폭\s*솔)(?=[은는을를이도가의에\s.,!?]|$)")
MONEY_CONTEXT = re.compile(r"여행|예약|(?:여행|상품)요금|계약금|결제")
PAYMENT = re.compile(r"내[야면나요]|낼|입금|지불|완납|결제|납부|언제까지|계좌|송금|기한")
WEATHER = re.compile(r"눈|기상|도로|빙판|폭풍|제설|운항")
DISRUPTION = re.compile(r"취소|결항|지연|도로|통제|출발|막혔")
CRITICAL = re.compile(r"(?P<value>[0-9][0-9,]*|[일이삼사오육칠팔구십백천만]+)\s*(?P<unit>만원|원|퍼센트|%|월|일|시|분)")
CONTRAST = re.compile(r"아니|말고|정정|바꿔")
SINO = dict(zip("일이삼사오육칠팔구", range(1, 10)))


@dataclass(frozen=True)
class TravelTranscript:
    text: str
    corrected: bool = False
    question: str | None = None


def compact(text):
    return re.sub(r"\s+", "", text)


def spoken_number(raw):
    if raw[0].isdigit():
        return int(raw.replace(",", ""))
    current = total = digit = 0
    for character in raw:
        if character in SINO:
            digit = SINO[character]
        elif character == "만":
            total += (current + digit or 1) * 10000
            current = digit = 0
        else:
            current += (digit or 1) * {"십": 10, "백": 100, "천": 1000}[character]
            digit = 0
    return total + current + digit


def critical_values(text):
    values = {}
    for match in CRITICAL.finditer(compact(text)):
        unit = match["unit"]
        if unit == "일" and match["value"] == "일":
            continue
        category, multiplier = {
            "만원": ("원", 10000), "퍼센트": ("%", 1),
        }.get(unit, (unit, 1))
        values.setdefault(category, []).append(spoken_number(match["value"]) * multiplier)
    return values


def payment_context(text):
    words = compact(text)
    return bool(MONEY_CONTEXT.search(words) and PAYMENT.search(words))


def weather_context(text):
    words = compact(text)
    return bool(WEATHER.search(words) and DISRUPTION.search(words))


def prefer_first_pass(text):
    if critical_values(text) or re.search(r"\d", text) or CONTRAST.search(text):
        return False
    words = compact(text)
    return (
        ("잔금" in words and payment_context(text))
        or ("폭설" in words and bool(DISRUPTION.search(words)))
    )


def travel_prefix(text):
    return re.sub(r"[\s.!?。？！]", "", text) in {"여행", "예약", "국내여행", "여행잔", "여행장"}


def weather_retry(text):
    return bool(SNOW_TYPO.search(text) and DISRUPTION.search(compact(text)))


def needs_zip_retry(text):
    return travel_prefix(text) or weather_retry(text) or (
        payment_context(text) and bool(re.search(r"(?:여행|예약)\s*장\s*(?:금|끔|근|급)", text))
    )


def verified_zip_retry(first, second):
    if not needs_zip_retry(first) or not prefer_first_pass(second):
        return None
    key = lambda text: re.sub(r"[\s.,!?。？！]", "", text)
    if travel_prefix(first):
        if "잔금" in compact(second) and "계약금" not in compact(second) and len(key(second)) >= 8:
            return second
        return None
    if weather_retry(first):
        loyal = SNOW_TYPO.sub("폭설", first)
        if "폭설" in compact(second) and SequenceMatcher(None, key(loyal), key(second)).ratio() >= .72:
            return second
        return None
    corrected = normalize_candidate(first)
    return second if corrected.corrected and key(corrected.text) == key(second) else None


def travel_hotwords(first):
    words = compact(first)
    if BALANCE_TYPO.search(first) or payment_context(first):
        return "여행 잔금, 잔금 납부, 여행요금, 계약금"
    if SNOW_TYPO.search(first) or WEATHER.search(words) or "폭설" in words:
        return "폭설, 기상특보, 천재지변, 결항"
    return None


def normalize_candidate(raw):
    text = raw
    if payment_context(text):
        text = BALANCE_TYPO.sub("잔금", text)
    if weather_context(text):
        text = SNOW_TYPO.sub("폭설", text)
    return TravelTranscript(text, corrected=text != raw)


def choose_travel_transcript(first, second):
    if prefer_first_pass(first):
        return TravelTranscript(first)
    a = normalize_candidate(first)
    b = normalize_candidate(second)

    primary_numbers = critical_values(first)
    secondary_numbers = critical_values(second)
    conflicts = {
        unit for unit in primary_numbers.keys() & secondary_numbers.keys()
        if primary_numbers[unit] != secondary_numbers[unit]
    }
    if conflicts:
        subject = "금액" if "원" in conflicts else "비율" if "%" in conflicts else "날짜나 시간"
        return TravelTranscript(first, question=f"{subject}을 정확히 알아듣지 못했어요. 그 부분을 다시 말씀해 주세요.")
    if primary_numbers.keys() - secondary_numbers.keys():
        b = TravelTranscript("")
    if secondary_numbers.keys() - primary_numbers.keys() and a.text:
        b = TravelTranscript("")

    if SNOW_TYPO.search(a.text):
        if "폭설" in compact(b.text) and not b.corrected:
            return b
        return TravelTranscript(first, question="폭설 말씀하신 건가요? 어떤 도움이 필요한지 함께 말씀해 주세요.")
    if a.corrected:
        if b.text and not b.corrected and compact(a.text) == compact(b.text):
            return b
        return a
    if BALANCE_UNCLEAR.search(a.text) and not payment_context(a.text):
        if "잔금" in compact(b.text) and not b.corrected:
            return b
        return TravelTranscript(first, question="여행 잔금을 말씀하신 건가요? 어떤 점이 궁금하신지도 함께 말씀해 주세요.")
    if SNOW_TYPO.search(b.text):
        if "폭설" in compact(a.text):
            return a
        return TravelTranscript(b.text, question="폭설 말씀하신 건가요? 어떤 도움이 필요한지 함께 말씀해 주세요.")
    if BALANCE_TYPO.search(b.text) and "잔금" in compact(a.text):
        return a
    return b if b.text else a

# Only repair a known confusable term when the surrounding utterance agrees.
import threading
from functools import lru_cache

_travel_lock=threading.Lock()
_REPAIRS=(
    (r"약간(?=\s*(?:조건|조항|규정|내용|근거))","약관",r"알려|확인|궁금|따르|어떻게|설명"),
    (r"약(?:과|권|관)(?:를|에)","약관에",r"따르|적용|규정|조항|명시|잔금납부|위약금|계약금"),
    (r"약과|약권|약관","약관",r"계약|취소|환불|여행|위약금|규정|근거|조항"),
    (r"복사리|폭사리|폭소리|폭설이","폭설이",r"발생|취소|결항|날씨|일정|내려|눈이"),
    (r"나쁘기(?:연|한|안(?=을|이|은|에))?|나부기한|납부기한","납부기한",r"잔금|장금|계약금"),
    (r"대학교금|대학금|계약금","계약금",r"환급|취소|여행"),
    (r"한급|환급|(?<=계약금)[13]급(?=가능|받|을|이|하|신청|여부|$)","환급",r"계약금|취소|여행"),
    (r"수박여행|숙박여행","숙박여행",r"여행"),
    (r"복선|복설|혹설|혹솔|폭선|폭썰|턱솔|폭쏠|폭섬|폭솔|폭서울|폭설", "폭설",r"여행|일정|취소|변경|출발|눈|날씨|결항|항공"),
    (r"전금(?=을|이|은|납부)|장금|잔근|장끔|잔끔|잔긍|잔금", "잔금",r"여행|납부|나쁘|기한|계약금|결제|언제|입금|내야"),
    (r"기\s*안(?=을|이|은|에|\s|$)", "기한", r"연장|잔금|납부|넘겨|출발전날"),
    (r"나\s*부\s*일|납부이(?=를)", "납부일", r"원하시는|기한|잔금|정해"),
    (r"조앙", "조항", r"약관|나눠|분할|납부"),
    (r"전금(?=은|을|이)", "잔금", r"출발전날|계약금을뺀"),
    (r"나쁘기|납부기|나부기","납부 기",r"잔금|장금|계약금"),
    (r"계약끔|계약근|계약금","계약금",r"계약|여행|납부|환불"),
    (r"위약끔|위약근|위약금","위약금",r"취소|환불|여행"),
    (r"환불|판불","환불",r"여행|취소|결제|계약"),
    (r"숙박|숙방","숙박",r"여행|당일|취소"),
    (r"천재집변|천재지변|천제지변","천재지변",r"취소|여행|폭설|일정|태풍"),
)


@lru_cache(maxsize=1)
def domain_recognizer():
    from voice.stt import voice
    from pathlib import Path
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as directory:
        path=Path(directory)/"terms.txt"
        hints=voice.policy_hotword_lines([])
        hints.extend(term+" :5.0" for term in "약관 약관에 약관을 납부기한 계약금을 계약금환급".split())
        path.write_text("\n".join(hints)+"\n",encoding="utf8")
        return voice.make_zipformer(travel=True,beams=8,hotwords_path=path)


def repair_travel(raw,alternate):
    from voice.languages import voice_numbers
    a=compact(raw)
    b=compact(alternate)
    if not a or not b or voice_numbers.parse(raw.replace("계약금3급","계약금환급"))!=voice_numbers.parse(alternate):
        return raw
    if critical_values(raw)!=critical_values(alternate):
        return raw
    if CONTRAST.findall(a)!=CONTRAST.findall(b) or re.search("약과자|약과세트|간식|먹는약|복사기|복선철도",a):
        return raw
    # A second pass may end early. Require identical surrounding words and
    # keep everything after the confirmed prefix, including any conditions.
    if re.match(r"약(?:과|권)에(?:잔금납부|위약금|계약금)",a) and b.startswith("약관에") and len(b)>=6 and ("약관"+a[2:]).startswith(b):
        return re.sub(r"약(?:과|권)","약관",raw,count=1)
    if SequenceMatcher(None,a,b).ratio()<.62:
        return raw
    for pattern,word,context in _REPAIRS:
        a=compact(raw)
        if compact(word) in b and re.search(context,a) and compact(word) not in a:
            # Leave all other words, including negation and conditions, intact.
            raw=re.sub(pattern,word,raw,count=1)
    return raw


def refine_audio(raw,pcm,rate):
    if not pcm or not any(re.search(p,raw) and compact(w) not in compact(raw) for p,w,_ in _REPAIRS):
        return raw
    from voice.stt import voice
    import numpy as np
    try:
        if rate!=16000:
            x=np.frombuffer(pcm,dtype="<i2")
            pcm=np.interp(np.arange(0,len(x),rate/16000),np.arange(len(x)),x).astype("<i2").tobytes()
        with _travel_lock:
            alt=voice.replay_complete_zipformer(domain_recognizer(),bytes(6400)+pcm+bytes(6400))
        return repair_travel(raw,alt)
    except (OSError,ValueError,RuntimeError):
        return raw
