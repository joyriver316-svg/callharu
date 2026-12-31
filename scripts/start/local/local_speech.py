"""Korean readings for the loopback portal. Never rewrite the stored answer."""
from datetime import date
import re

from voice.tts.advisor_speech import numeral

_DIGITS = str.maketrans('0123456789', '공일이삼사오육칠팔구')
_ONES = ('', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉')
_TENS = ('', '열', '스물', '서른', '마흔', '쉰', '예순', '일흔', '여든', '아흔')
_COUNTERS = {'명', '사람', '개', '마리', '잔', '병', '대', '장', '살', '번', '팀', '곳', '박', '달', '채', '권', '그릇', '접시'}
_UNITS = {'%':'퍼센트', '％':'퍼센트', 'km':'킬로미터', 'm':'미터', 'cm':'센티미터',
          'kg':'킬로그램', 'g':'그램', 'ml':'밀리리터', 'L':'리터', '㎡':'제곱미터', '℃':'도'}
# Match whole tokens once so a phone number or date cannot be reinterpreted as a price.
_TOKEN = re.compile(
    r'(?<![0-9])(?:'
    r'(?P<phone>(?:(?:02|0[3-6][1-5]|01[016789]|070|080|050[2-8])[- ]?\d{3,4}[- ]?\d{4}|1[568]\d{2}[- ]?\d{4}))(?!\d| *원)|'
    r'(?P<date>\d{4}[-./] *\d{1,2}[-./] *\d{1,2})(?!\d)|'
    r'(?P<clock>(?:(?:오전|오후) *)?\d{1,2}:(?:[0-5]\d))(?![\d:])|'
    r'(?P<hour>(?:오전|오후) *\d{1,2}(?: *시(?!간)|(?=에|부터|까지|쯤))|\d{1,2} *시(?!간|즌|리즈|설|점))|'
    r'(?P<amount>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?) *'
    r'(?P<unit>시간|개월|인분|인석|인실|인승|인당|분간|만원|천원|억원|퍼센트|'
    r'명|사람|개|마리|잔|병|대|장|살|번|팀|곳|박|달|채|권|그릇|접시|'
    r'만 원|천 원|억 원|원|년|월|일|분|초|층|호|인|회|세|도|평|[%％㎡℃]|(?:km|cm|kg|ml|m|g|L)(?![a-zA-Z]))'
    r')'
)


def _count(n):
    if n == 20:
        return '스무'
    return _TENS[n // 10] + _ONES[n % 10] if 0 < n < 100 else numeral(n)


def _month(n):
    return {6: '유', 10: '시'}.get(n, numeral(n)) + '월'


def _read(m):
    raw = m[0]
    if m['phone']:
        digits = re.sub('[- ]', '', raw)
        prefix = 4 if digits.startswith('050') else 2 if digits.startswith('02') else 3
        groups = [digits[:-4], digits[-4:]] if len(digits) == 8 else [digits[:prefix], digits[prefix:-4], digits[-4:]]
        return ' '.join(groups).translate(_DIGITS)
    if m['date']:
        year, month, day = map(int, re.split(r'[-./]', raw))
        try:
            date(year, month, day)
        except ValueError:
            return raw
        return f'{numeral(year)}년 {_month(month)} {numeral(day)}일'
    if m['hour'] or m['clock']:
        period = re.search('오전|오후', raw)
        h, *minutes = map(int, re.findall(r'\d+', raw))
        if (period and not 1 <= h <= 12) or h > 24 or (h == 24 and minutes and minutes[0]):
            return raw
        if period:
            prefix = period[0] + ' '
        elif minutes or h > 12 or h == 0:
            prefix = '오전 ' if h % 24 < 12 else '오후 '
        else:
            prefix = ''
        result = prefix + _count(h % 12 or 12) + ' 시'
        if minutes and minutes[0]:
            result += ' ' + numeral(minutes[0]) + ' 분'
        tail = m.string[m.end():]
        if re.match(r' *(?:열고|열어요|닫고|닫아요|문을? (?:열|닫)|오픈|마감)', tail):
            result += '에'
        return result
    integer, _, fraction = m['amount'].replace(',', '').partition('.')
    if len(integer) > 24:
        return raw
    n, unit = int(integer), m['unit'].replace(' ', '')
    if not fraction:
        if unit == '월' and 1 <= n <= 12:
            return _month(n)
        if unit in ('년', '일'):
            return numeral(n) + unit
        if unit in _COUNTERS or (unit == '시간' and n < 24) or (unit == '개월' and 1 <= n <= 4):
            return _count(n) + ' ' + unit
    number = numeral(n)
    if number.startswith('일만'):
        number = number[1:]
    if fraction:
        number += ' 점 ' + ' '.join(numeral(int(d)) for d in fraction)
    if unit in ('만원', '천원', '억원'):
        return ('' if number == '일' and unit != '억원' else number) + unit[0] + ' 원'
    return number + ' ' + _UNITS.get(unit, unit)


def spoken(text):
    result = _TOKEN.sub(_read, text)
    result = re.sub(r'시(?=[일이삼사오육칠팔구십]+ 분)', '시 ', result)
    clock = r'(?:오전 |오후 )?[한두세네다섯여일곱덟아홉열]+ 시(?: [일이삼사오육칠팔구십]+ 분)?'
    return re.sub(f'({clock}) *[~～] *({clock})(?:까지)?', r'\1부터 \2까지', result)
