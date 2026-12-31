from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re
from shared.db import sqlstore
from uuid import uuid4
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
HOURS = range(10, 19)
NAMES = ("열", "열한", "열두", "한", "두", "세", "네", "다섯", "여섯")
NUMBERS = {
    "한": 1, "하나": 1, "일": 1, "두": 2, "둘": 2, "이": 2, "세": 3, "셋": 3, "삼": 3,
    "네": 4, "넷": 4, "사": 4, "다섯": 5, "오": 5, "여섯": 6, "육": 6,
    "일곱": 7, "칠": 7, "여덟": 8, "팔": 8, "아홉": 9, "구": 9,
    "열": 10, "십": 10, "열한": 11, "십일": 11, "열두": 12, "십이": 12,
}
NUMBER = "|".join(sorted(NUMBERS, key=len, reverse=True))
DATE_PATTERN = re.compile(
    r"(?P<following>(?:그)?다음날|하루뒤)|(?P<relative>글피|모레|내일|오늘)|"
    r"(?:(?P<week>다음주|이번주))?(?P<weekday>[월화수목금토일])요일|"
    r"(?:(?P<year>[0-9]{4})년)?(?P<month>[0-9]{1,2})월(?P<day>[0-9]{1,2})일|"
    r"(?P<day_only>[0-9]{1,2})일(?![0-9곱])"
)
TIME_PATTERN = re.compile(
    rf"(?P<period>오전|오후|저녁|아침)?(?P<hour>[0-9]{{1,2}}|{NUMBER})시(?!간)"
    r"(?:(?P<minutes>[0-9]{1,2})분|(?P<half>반))?"
)
CORRECTION = re.compile(r"바꿔|바꾸|변경|말고|아니|정정")
AFFIRMATION = re.compile(
    r"^(?:(?:네|예|응|넵|좋아요|맞아요|맞습니다)(?:그시간(?:으로)?)?"
    r"(?:예약(?:해|해주세요|해줘|할게요|할께요|해주십시오)|부탁해요|그렇게해주세요|확정해주세요)?"
    r"|예약(?:해|해주세요|해줘|할게요|할께요|부탁해요)|그렇게해주세요|확정해주세요|부탁해요)$"
)
SOFT_ACK = re.compile(r"^(?:아|어|음)?(?:네|예|응|넵)(?:선생님|사장님|원장님)?$")
GREETING = "안녕하세요. 온결 헤어입니다. 며칠 몇 시에 커트 예약을 도와드릴까요?"


class BookingStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlstore.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS bookings (
                id TEXT PRIMARY KEY, call_id TEXT NOT NULL UNIQUE, starts_at TEXT NOT NULL UNIQUE,
                service TEXT NOT NULL
            )""")

    def available(self, starts_at):
        with closing(sqlstore.connect(self.path)) as db:
            return db.execute(
                "SELECT 1 FROM bookings WHERE starts_at = ?", (starts_at.isoformat(),)
            ).fetchone() is None

    def reserve(self, call_id, starts_at):
        code = "OG-" + uuid4().hex[:8].upper()
        with closing(sqlstore.connect(self.path)) as db, db:
            row = db.execute(
                """INSERT INTO bookings VALUES (?, ?, ?, '커트')
                ON CONFLICT DO NOTHING RETURNING id, starts_at, service""",
                (code, call_id, starts_at.isoformat()),
            ).fetchone()
        return self._receipt(row) if row else None

    def list(self):
        with closing(sqlstore.connect(self.path)) as db:
            rows = db.execute("SELECT id, starts_at, service FROM bookings ORDER BY starts_at")
            return [self._receipt(row) for row in rows]

    @staticmethod
    def _receipt(row):
        code, starts_at, service = row
        return {"id": code, "starts_at": starts_at, "service": service}


def parse_date(match, today, anchor=None):
    if match["following"]:
        if anchor is None:
            raise ValueError("relative date without anchor")
        return anchor + timedelta(days=1)
    if match["relative"]:
        offset = {"오늘": 0, "내일": 1, "모레": 2, "글피": 3}[match["relative"]]
        return today + timedelta(days=offset)
    if match["weekday"]:
        weekday = "월화수목금토일".index(match["weekday"])
        if match["week"]:
            monday = today - timedelta(days=today.weekday())
            return monday + timedelta(days=weekday + (7 if match["week"] == "다음주" else 0))
        return today + timedelta(days=(weekday - today.weekday()) % 7)
    if match["day_only"]:
        return date(today.year, today.month, int(match["day_only"]))
    month, day = int(match["month"]), int(match["day"])
    proposed = date(int(match["year"] or today.year), month, day)
    if not match["year"] and proposed < today:
        return proposed.replace(year=today.year + 1)
    return proposed


def parse_time(match, previous_hour):
    raw = match["hour"]
    hour = int(raw) if raw.isdecimal() else NUMBERS[raw]
    minute = 30 if match["half"] else int(match["minutes"] or 0)
    period = match["period"]
    if period and hour not in range(1, 13):
        raise ValueError("hour")
    if period in ("오후", "저녁"):
        hour = hour % 12 + 12
    elif period in ("오전", "아침"):
        hour %= 12
    elif 1 <= hour <= 7 and (previous_hour is None or previous_hour >= 12):
        hour += 12
    return time(hour, minute)


def describe(day, hour):
    clock = f"{'오전' if hour < 12 else '오후'} {NAMES[hour - 10]} 시"
    return f"{day.month}월 {day.day}일, {clock}"


@dataclass
class Reply:
    text: str
    booking: dict | None = None
    proposal: dict | None = None
    sources: tuple[dict, ...] = ()
    intent: str | None = None


def normalize(transcript):
    transcript = re.sub(r"\[([0-9]+)\]", r"\1", transcript)
    words = re.sub(r"[\s,.!?…~，。？！]", "", transcript.lower())
    words = re.sub(r"^내(?=예약해(?:주세요|줘)$)", "네", words)
    words = re.sub(rf"모래(?=로|에|오전|오후|아침|저녁|[0-9]|(?:{NUMBER})시|요|도|는|$)", "모레", words)
    return words


class Conversation:
    def __init__(self, store, now=lambda: datetime.now(SEOUL)):
        self.store = store
        self.now = now
        self.call_id = uuid4().hex
        self.day = None
        self.hour = None
        self.pending = None
        self.booking = None

    def can_handle(self, transcript):
        words = normalize(transcript)
        return bool(
            DATE_PATTERN.search(words) or TIME_PATTERN.search(words) or CORRECTION.search(words)
            or re.search(r"영업시간|몇시까지|몇시에열|가격|얼마|비용|예약취소|안할게요|그만할게요", words)
            or (self.pending and (AFFIRMATION.fullmatch(words) or SOFT_ACK.fullmatch(words)))
        )

    def reply(self, transcript):
        words = normalize(transcript)
        today = self.now().date()
        dates = list(DATE_PATTERN.finditer(words))
        clocks = list(TIME_PATTERN.finditer(words))
        if self.booking:
            return Reply("이 통화에서 예약이 완료됐어요. 테스트 예약 내역에서 확인하실 수 있어요.")
        if re.search(r"영업시간|몇시까지|몇시에열", words):
            return Reply("오전 열 시부터 저녁 일곱 시까지 열어요. 커트는 오후 여섯 시까지 예약할 수 있어요.")
        if re.search(r"가격|얼마|비용", words):
            return Reply("이 데모에서 커트는 이만 원으로 안내하고 있어요.")
        if re.search(r"예약취소|안할게요|그만할게요", words):
            self.day = self.hour = self.pending = None
            return Reply("알겠습니다. 예약하지 않을게요.")
        if not dates and not clocks and self.pending and AFFIRMATION.fullmatch(words):
            return self.confirm()
        if not dates and not clocks and self.pending and SOFT_ACK.fullmatch(words):
            return self.propose(self.pending, intent="clarify_confirmation")
        if not dates and not clocks:
            self.pending = None
            if CORRECTION.search(words) or "다음주" in words or "이번주" in words:
                self.day = None
                return Reply("바꿀 날짜를 다시 알려주시겠어요? 요일이나 날짜로 말씀해 주세요.")
            return Reply("예약할 날짜와 시간을 말씀해 주세요. 예를 들면 내일 오후 세 시예요.")

        anchor = self.pending.date() if self.pending else self.day
        self.pending = None
        latest_date = dates[-1] if dates else None
        latest_time = clocks[-1] if clocks else None
        try:
            if latest_date:
                if latest_date["following"]:
                    for earlier in dates[:-1]:
                        anchor = parse_date(earlier, today, anchor)
                    if anchor is None:
                        return Reply("다음 날의 기준이 되는 날짜를 먼저 말씀해 주세요.", intent="clarify_date")
                self.day = parse_date(latest_date, today, anchor)
            if latest_time:
                self.hour = parse_time(latest_time, self.hour.hour if self.hour else None)
        except ValueError:
            self.day = self.hour = None
            return Reply("그 날짜나 시간을 확인하기 어려워요. 날짜와 시간을 다시 말씀해 주세요.")

        if self.day and not today <= self.day <= today + timedelta(days=90):
            self.day = None
            return Reply("오늘부터 90일 이내로 예약할 수 있어요. 어느 날로 도와드릴까요?")
        if self.hour and (self.hour.hour not in HOURS or self.hour.minute):
            self.hour = None
            return Reply("오전 열 시부터 오후 여섯 시까지 정각에 예약할 수 있어요. 몇 시가 좋으세요?")
        if not self.day:
            return Reply("어느 날에 오실까요? 오늘이나 내일처럼 말씀하셔도 돼요.")
        if not self.hour:
            return Reply("몇 시가 좋으세요? 오전 열 시부터 오후 여섯 시까지 가능해요.")

        starts_at = datetime.combine(self.day, self.hour, SEOUL)
        if starts_at <= self.now() or not self.store.available(starts_at):
            return self.other_times()
        self.pending = starts_at
        intent = "change_date" if anchor and latest_date and anchor != starts_at.date() else "propose"
        return self.propose(starts_at, intent)

    @staticmethod
    def propose(starts_at, intent):
        slot = describe(starts_at.date(), starts_at.hour)
        messages = {
            "change_date": f"{slot}로 바꿔드릴까요?",
            "clarify_confirmation": f"{slot}로 예약할까요?",
            "propose": f"{slot}에 커트 가능해요. 그 시간으로 예약해 드릴까요?",
        }
        return Reply(
            messages[intent], proposal={"starts_at": starts_at.isoformat(), "service": "커트"}, intent=intent,
        )

    def confirm(self):
        starts_at, self.pending = self.pending, None
        if starts_at <= self.now():
            return self.other_times()
        self.booking = self.store.reserve(self.call_id, starts_at)
        if not self.booking:
            return self.other_times()
        return Reply(f"{describe(self.day, self.hour.hour)} 커트 예약이 완료됐어요.", self.booking, intent="confirm")

    def other_times(self):
        choices = [
            h for h in HOURS
            if (slot := datetime.combine(self.day, time(h), SEOUL)) > self.now()
            and self.store.available(slot)
        ]
        if not choices:
            self.day = self.hour = None
            return Reply("그날은 가능한 시간이 없어요. 다른 날짜는 어떠세요?")
        options = " 또는 ".join(describe(self.day, hour) for hour in choices[:2])
        self.hour = None
        return Reply(f"요청하신 시간은 어려워요. {options}에 가능해요. 몇 시가 좋으세요?")

