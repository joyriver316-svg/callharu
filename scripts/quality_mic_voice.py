"""Local S01 sentence audio, fixed PCM and first-packet timings."""
import asyncio
import base64
from hashlib import sha256
from pathlib import Path
import re
import time
import sys
import threading

import quality_mic_intent as intent
import quality_direct
import quality_store

# local_speech reuses app.advisor_speech even when launched with python -I.
root=str(Path(__file__).resolve().parents[1])
if root not in sys.path:
    sys.path.append(root)
from local_speech import spoken

GUIDES=('네, 문의하신 내용을 안내해 드릴게요.', '네, 이어서 안내해 드릴게요.')
PRACTICE='인식 연습입니다. 한 단어씩 말씀해 주세요.'
RETRY='잘 듣지 못했습니다. 한 번만 다시 말씀해 주세요.'


def fixed_texts():
    source=Path(__file__).resolve().parents[1]/'docs/callback/콜하루_업종별_프롬프트.md'
    texts={*GUIDES,PRACTICE,RETRY,'안녕하세요. 무엇을 도와드릴까요?','필요하시면 언제든 다시 체험해 주세요. 감사합니다.'}
    if source.is_file():
        texts.update(re.findall(r'^\[(?:첫 인사말|무응답 안내)\]\n([^\n]+)',source.read_text('utf8'),re.M))
    return texts | intent.phrases()


def price_of(text):
    return re.search(r'([0-9,]+원)',text) if text in intent.phrases() else None


def clip_path(text):
    key='pcm8k-v1|'+quality_direct.PROFILES['own']+'|'+text
    if price_of(text):
        key+='|checked-price-v1'
    return quality_store.DATABASE.parent/'s01-fixed'/(sha256(key.encode()).hexdigest()+'.pcm')


def prepare_clip(text):
    reading=spoken(text) if text in intent.phrases() else text
    price=price_of(text)
    if not price:
        return quality_direct.synthesize('own',reading)
    # Only validate published store prices offline. Never rerun ASR during a call.
    import numpy as np
    import soxr
    import quality_stt as stt
    expected=price[1].replace(',','')
    state=np.random.get_state()
    try:
        for seed in range(2262,2270):
            np.random.seed(seed)
            pcm=quality_direct.synthesize('own',reading)
            audio=np.frombuffer(pcm+bytes(-len(pcm)%320),'<i2')
            heard=stt.transcribe('sensevoice',soxr.resample(audio,8000,16000))
            if re.findall(r'\d+원',stt.normalize(heard))==[expected]:
                return pcm
    finally:
        np.random.set_state(state)
    print('Price verification failed, leaving uncached:',text)
    return None


def prepare():
    for text in sorted(fixed_texts()):
        path=clip_path(text)
        if path.is_file():
            continue
        pcm=prepare_clip(text)
        if not pcm:
            continue
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix('.tmp')
        tmp.write_bytes(pcm)
        tmp.replace(path)
    print('Local fixed phrases:',sum(clip_path(t).is_file() for t in fixed_texts()),'/',len(fixed_texts()))


def chunks(text):
    """Prefer sentences, then clauses. Avoid splitting numbers and short fragments."""
    text=text.strip()
    if len(text)<=20:
        return [text] if text else []
    result=[]
    while text:
        cut=None
        for match in re.finditer(r'[.!?。！？]+[”’"\)]*(?=\s|$)|\n+|[,，](?!\d)|[ \t]+',text):
            n=match.end()
            token=match.group()[0]
            if n>48 and cut:
                break
            if token in ',，':
                if n>=12 and len(text[n:].strip())>=7:
                    cut=n
                    break
            elif token in ' \t':
                if len(text)>48 and 22<=n<=48 and len(text[n:].strip())>=10 and not text[n-2].isdigit():
                    cut=n
            elif n>=7 and (not text[n:].strip() or len(text[n:].strip())>=5):
                cut=n
                break
        cut=cut or len(text)
        part=text[:cut].strip()
        if part:
            result.append(part)
        text=text[cut:].lstrip()
    return result


def generate(text):
    began=time.monotonic()
    pcm=quality_direct.synthesize('own',text)
    return pcm,round((time.monotonic()-began)*1000)


async def speak(ws,text,timing=None):
    await ws.send_json(dict(turns=[dict(role='haru',text=text)],phase='답변 음성 준비 중'))
    began=time.monotonic()
    try:
        fixed=clip_path(text).read_bytes()
    except OSError:
        fixed=None
    parts=[text] if fixed else chunks(text)
    queue=asyncio.Queue()
    for part in parts:
        queue.put_nowait((part,began))
    queue.put_nowait(None)
    await play(ws,queue,timing,fixed,len(parts))


MAX_HOLD_MS=600


def hold_budget(timing,part,duration):
    """Reserve time only if a typical next clause may outlast the first clip."""
    if timing.get('answer') is not None or 'sentence' not in timing:
        return 0
    chars=max(1,len(''.join(part.split()))-1)
    per_char=max(0,timing['sentence']-timing.get('token',0))/chars
    # The next synthesis overlaps playback, so the forecast is in audio time.
    deficit=24*per_char+120-duration
    # Protect the first response when sentence generation itself took seconds.
    cap=max(200,MAX_HOLD_MS-max(0,timing['sentence']-3000)//4)
    return min(cap,max(0,round(.6*deficit)))


async def play(ws,queue,timing,fixed=None,known=0,adaptive=False):
    """Pace unchanged PCM; when adaptive, prepare up to two future clips."""
    next_text=asyncio.Event()
    started_first=False

    async def next_audio():
        nonlocal started_first
        job=await queue.get()
        if job is None:
            next_text.set()
            return None
        if isinstance(job,Exception):
            next_text.set()
            raise job
        part,started=job[:2]
        clip=job[2] if len(job)>2 else fixed
        if started_first:
            next_text.set()
        started_first=True
        pcm,cost=(clip,0) if clip else await asyncio.to_thread(generate,spoken(part) if guide else part)
        return pcm,cost,started,part,time.monotonic()

    async def ahead():
        try:
            while True:
                chunk=await next_audio()
                await prepared.put(chunk)
                if chunk is None:
                    break
        except Exception as exc:
            await prepared.put(exc)

    total=gap=count=held=longest=0
    guide=bool(timing and timing.get("guide"))
    first_sent=None
    prepared=asyncio.Queue(maxsize=1)
    pending=asyncio.create_task(ahead() if adaptive else next_audio())
    due=None
    try:
        while True:
            chunk=await prepared.get() if adaptive else await pending
            if isinstance(chunk,Exception):
                raise chunk
            if chunk is None:
                break
            pcm,cost,started,part,ready=chunk
            count+=1
            total+=cost
            if not adaptive:
                pending=asyncio.create_task(next_audio())
            if count==1:
                if not guide and adaptive and not next_text.is_set() and timing.get('answer') is None:
                    budget=hold_budget(timing,part,len(pcm)/16)
                    if budget:
                        before=time.monotonic()
                        try:
                            await asyncio.wait_for(next_text.wait(),budget/1000)
                        except asyncio.TimeoutError:
                            pass
                        held=round((time.monotonic()-before)*1000)
                meta=dict(first=round((ready-started)*1000),parts=known or 1,fixed=bool(fixed),
                          buffer=held,adaptive=adaptive)
                if timing is not None:
                    await ws.send_json(dict(timing={**timing,**meta},phase='고정 답변 재생 중' if timing.get('route') in ('fixed','hybrid') else '고정 안내 재생 중' if guide else '답변 재생 중'))
                else:
                    await ws.send_json(dict(phase='인사 재생 중',fixed=bool(fixed)))
            now=time.monotonic()
            if due is None:
                first_sent=due=now
            else:
                # Timer jitter after a ready clip is not a synthesis stall.
                wait=max(0,round((ready-due)*1000))
                gap+=wait
                longest=max(longest,wait)
                if now-due>.04:
                    due=now
            if guide and count==2:
                timing.update(first=cost,guideGap=gap,detail=round((now-first_sent)*1000))
                await ws.send_json(dict(detailTiming=dict(timing),phase='상세 답변 재생 중'))
            for i in range(0,len(pcm),320):
                await ws.send_json(dict(audio=base64.b64encode(pcm[i:i+320].ljust(320,b'\0')).decode()))
                if timing and timing.get('qwenMode'):
                    now=time.monotonic()
                    timing['sendLag']=max(timing.get('sendLag',0),round((now-due)*1000))
                    if timing['qwenMode']=='fast' and now-due>.04:
                        # Rebase after a stall instead of bursting overdue PCM into the worklet.
                        due=now
                due+=.02
                await asyncio.sleep(max(0,due-time.monotonic()))
        if timing is not None:
            await ws.send_json(dict(synthesis=dict(total=total,gap=gap,longest=longest,parts=count,
                                                   **({'sendLag':timing['sendLag']} if 'sendLag' in timing else {}),
                                                   answer=timing.get('answer'))))
        await asyncio.sleep(.25)
    finally:
        pending.cancel()
        await asyncio.gather(pending,return_exceptions=True)


def boundary(text):
    """A period after a digit needs lookahead to distinguish a decimal."""
    for m in re.finditer(r'[.!?。！？]+[”’")]*|\n+|[,，]',text):
        n=m.end()
        if n<5:
            continue
        if text[n-1] in '.,，' and text[n-2].isdigit():
            if n==len(text) or text[n].isdigit():
                continue
        if text[n-1] in ',，' and len(text[:n].strip())<12:
            continue
        return n
    return 0


async def intent_reply(ws,sector,heard,timing,source,guide):
    plan=intent.route(sector,heard)
    if plan:
        answer,remaining=plan
        try:
            pcm=clip_path(answer).read_bytes()
        except OSError:
            pcm=None
        if pcm and len(pcm)%2==0:
            if not remaining:
                timing['route']='fixed'
                await ws.send_json(dict(turns=[dict(role='haru',text=answer)]))
                jobs=asyncio.Queue()
                jobs.put_nowait((answer,time.monotonic()))
                jobs.put_nowait(None)
                await play(ws,jobs,timing,pcm,1)
                return answer
            timing['route']='hybrid'
            detail=await generated(ws,source(remaining),timing,True,True,answer,pcm)
            return answer+' '+detail
    timing['route']='fallback'
    return await generated(ws,source(heard),timing,True,True,guide)


async def generated(ws,source,timing,live,adaptive=False,guide=None,clip=None):
    """Stream real model deltas while the first completed sentence is voiced."""
    loop=asyncio.get_running_loop()
    tokens=asyncio.Queue()
    jobs=asyncio.Queue()
    stop=threading.Event()
    began=time.monotonic()

    def infer():
        try:
            for token in source:
                if stop.is_set():
                    return
                if token:
                    loop.call_soon_threadsafe(tokens.put_nowait,token)
        except Exception:
            loop.call_soon_threadsafe(tokens.put_nowait,RuntimeError('local generation failed'))
        finally:
            loop.call_soon_threadsafe(tokens.put_nowait,None)

    async def split():
        answer=rest=''
        try:
            while True:
                item=await tokens.get()
                if isinstance(item,Exception):
                    raise item
                if item is None:
                    break
                if not answer:
                    timing['token']=round((time.monotonic()-began)*1000)
                answer+=item
                rest+=item
                while (n:=boundary(rest)):
                    part,rest=rest[:n].strip(),rest[n:].lstrip()
                    if not part:
                        continue
                    timing.setdefault('sentence',round((time.monotonic()-began)*1000))
                    if live:
                        jobs.put_nowait((part,time.monotonic()))
                        await ws.send_json(dict(turns=[dict(role='haru',text=part)]))
            answer=answer.strip()
            if not answer:
                raise RuntimeError('empty local generation')
            timing['answer']=round((time.monotonic()-began)*1000)
            timing.setdefault('sentence',timing['answer'])
            if live:
                await ws.send_json(dict(generationDone=timing['answer']))
            if live and rest.strip():
                jobs.put_nowait((rest.strip(),time.monotonic()))
                await ws.send_json(dict(turns=[dict(role='haru',text=rest.strip())]))
            return answer
        except Exception as error:
            jobs.put_nowait(error)
            raise
        finally:
            jobs.put_nowait(None)

    if live and (clip or guide in GUIDES):
        try:
            clip=clip or clip_path(guide).read_bytes()
        except OSError:
            clip=None
        if clip:
            timing.update(guide=True,guideMs=((len(clip)+319)//320)*20)
            jobs.put_nowait((guide,began,clip))
            await ws.send_json(dict(turns=[dict(role='haru',text=guide)]))
    worker=asyncio.create_task(asyncio.to_thread(infer))
    reader=asyncio.create_task(split())
    try:
        if live:
            await play(ws,jobs,timing,adaptive=adaptive)
        answer=await reader
        if not live:
            await speak(ws,answer,timing)
        return answer
    finally:
        stop.set()
        reader.cancel()
        await asyncio.gather(reader,worker,return_exceptions=True)


if __name__=='__main__':
    prepare()
