"""Local Korean price-list recognition. No source images are persisted."""
import asyncio
import base64
import re
from threading import BoundedSemaphore
from fastapi import HTTPException

_SLOTS = BoundedSemaphore(1)


async def _read(w, h, raw):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    from winrt.windows.storage.streams import DataWriter
    engine=OcrEngine.try_create_from_language(Language("ko"))
    if not engine:raise HTTPException(503,'Windows 한국어 OCR 설치를 확인하세요.')
    writer=DataWriter()
    writer.write_bytes(raw)
    bitmap=SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.GRAY8,w,h)
    try:
        result=await asyncio.wait_for(engine.recognize_async(bitmap),20)
        words=[]
        for line in result.lines:
            for word in line.words:
                box=word.bounding_rect
                words.append(dict(t=word.text,x=box.x,y=box.y,w=box.width,h=box.height))
        return words
    finally:
        bitmap.close()
        writer.close()


def recognize(photo):
    if not isinstance(photo, dict):
        raise HTTPException(422,'이미지를 다시 선택해 주세요.')
    w,h = photo.get('width'),photo.get('height')
    raw = photo.get('pixels')
    if (not all(type(n) is int and 32<=n<=2048 for n in (w,h))
            or not isinstance(raw,str) or len(raw)!=4*((w*h+2)//3)):
        raise HTTPException(422,'사진 크기를 확인해 주세요.')
    try:
        pixels=base64.b64decode(raw,validate=True)
        if len(pixels)!=w*h:
            raise ValueError()
    except ValueError:
        raise HTTPException(422,'사진을 읽을 수 없습니다.') from None
    if not _SLOTS.acquire(blocking=False):
        raise HTTPException(429,'다른 사진을 읽고 있습니다. 잠시 후 다시 시도하세요.')
    try:
        return asyncio.run(_read(w,h,pixels))
    except (ImportError,AttributeError,OSError,RuntimeError,ValueError,TimeoutError):
        raise HTTPException(503,'한국어 사진 인식을 사용할 수 없습니다. Windows OCR 설치를 확인하거나 직접 입력하세요.') from None
    finally:
        _SLOTS.release()


# Use geometry: Windows OCR often returns all names before the price column.
_SERVICE = re.compile(r'커트|컷|펌|매직|클리닉|드라이|염색|탈색|샴푸|두피|케어|브릿지|스타일링|붙임머리|스파|클리퍼|뿌리볼륨|트리트먼트|블리치')
_COMMON = {'전체 염색','뿌리 염색','열펌','볼륨매직','남성 일반펌','여성 일반펌','앞머리 커트',
           '탈색','어린이 커트','남성 커트','여성 커트','헤어 클리닉','다운펌','일반펌','디지털펌',
           '셋팅펌','샴푸 및 드라이','매직','두피 케어','남성 펌','여성 펌','부분 염색'}
_PRICE = re.compile(r'(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d{4,8}|\d{1,3}(?:\.\d)?만(?:\d천)?)(?![\d,.])')


def _row(words):
    raw=' '.join(x['t'] for x in sorted(words,key=lambda x:x['x']))
    s=re.sub(r'\s','',raw).replace('₩','').replace('，',',')
    if len(s)>150 or re.search(r'010[-.]?\d{4}|전화|회원권|계좌|할인|추가금|예약금|주차|영업시간|기장추가|시스템|비밀번호|@|https?://',s):
        return None
    costs=list(_PRICE.finditer(s))
    duration=re.search(r'(\d{1,3})분',s)
    cut=costs[0].start() if costs else len(s)
    title=s[:cut].strip('.-·:~|•')
    title=re.sub(r'\d+분$','',title)
    if not costs and (not _SERVICE.search(title) or re.search('가격표|안내|문의|메뉴',title)):return None
    if not costs and re.search(r'\d',title):return None
    # Leave illegible names blank; never generate a treatment from its price.
    if not re.fullmatch(r'[가-힣a-zA-Z0-9&()+/·-]{1,32}',title):title=''
    title=re.sub('^(남성|여성|남자|여자|어린이|앞머리|전체|뿌리|헤어)(?=.+)',r'\1 ',title)
    title=title.replace('샴푸및드라이','샴푸 및 드라이')
    price=''
    if len(costs)==1:
        token=costs[0][0].replace(',','')
        if '만' in token:
            a,b=token.split('만')
            price=round(float(a)*10000)+(int(b[0])*1000 if b else 0)
        else:price=int(token)
        if not 1000<=price<=99999999:price=''
    return dict(name=title,price=price,minutes=int(duration[1]) if duration else '',
                minimum=bool(re.search('부터|이상|~|～',s[cut:])),raw=raw[:120],
                multi=len(costs)>1)


def _lines(words,height):
    groups=[]
    for word in sorted(words,key=lambda w:w['y']+w['h']/2):
        center=word['y']+word['h']/2
        if not groups or center-groups[-1][0]>.64*max(groups[-1][1],word['h']):
            groups.append((center,word['h'],[]))
        groups[-1][2].append(word)
    for center,size,line in groups:
        row=_row(line)
        if row:yield center/height,size/height,row


def combine(scans):
    from collections import Counter
    groups=[]
    for words,height in scans:
        for y,size,row in _lines(words,height):
            group=next((g for g in groups if abs(g[0]-y)<.65*max(size,g[1])),None)
            if not group:
                group=(y,size,[])
                groups.append(group)
            group[2].append(row)
    results=[]
    for y,_,rows in sorted(groups,key=lambda g:g[0]):
        def vote(k):
            choices=Counter(r[k] for r in rows if r[k]!='')
            return choices.most_common(1)[0][0] if choices else ''
        names=Counter(r['name'] for r in rows if r['name'])
        name=max(names,key=lambda v:(v in _COMMON,bool(_SERVICE.search(v)),names[v]),default='')
        price=vote('price')
        minutes=vote('minutes')
        flags=[]
        if len({r['price'] for r in rows if r['price']!=''})>1 or any(r['multi'] for r in rows):
            price=''
        if len(names)>1 or names[name]<2 or not _SERVICE.search(name):flags.append('서비스명 확인')
        if not price:flags.append('가격 확인')
        elif sum(r['price']==price for r in rows)<2:flags.append('금액 대조')
        if len({r['minutes'] for r in rows if r['minutes']})>1:minutes=''
        if not name and not price and not any(r['multi'] for r in rows):continue
        results.append(dict(name=name,price=price,minutes=minutes,minimum=any(r['minimum'] for r in rows),
                            warning=' · '.join(flags),raw=next((r['raw'] for r in rows if r['name']==name and r['price']==price),rows[0]['raw'])))
    if len(results)>60:raise HTTPException(422,'서비스가 60개를 넘습니다. 가격표를 나누어 촬영하세요.')
    if not results:raise HTTPException(422,'서비스명과 가격을 찾지 못했어요. 가격표 부분만 정면에서 찍어 주세요.')
    return results


def scan(photos):
    if not isinstance(photos,list) or not 1<=len(photos)<=3:
        raise HTTPException(422,'가격표 한 장을 선택해 주세요.')
    return dict(items=combine([(recognize(pic),pic['height']) for pic in photos]))
