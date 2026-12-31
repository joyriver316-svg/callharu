"""S01 local 16 kHz speech input, optional authenticated text trial and local voice."""
import asyncio
from quality.s01.mic_voice import speak, generated, GUIDES, PRACTICE, RETRY
from quality.s01 import mic_llm as llm
from collections import deque
import re
import time

import numpy as np
from fastapi import HTTPException, WebSocketDisconnect

from scripts.start.local import local_stream
from quality import auth as quality_auth
from quality import direct as quality_direct
from quality.s01 import fixed as quality_fixed
from quality.s01 import live as quality_live
from quality import store as quality_store
from quality.s02 import stt as quality_stt
from quality.s01 import terms as quality_terms
import pymysql

DEFAULTS={s:local_stream.HINTS.get(s,'예약/변경/취소').replace(' ','').split('/') for s in quality_store.SECTORS}
DEFAULTS['미용실']=['염색','커트','펌','예약','뿌리염색','전체염색','앞머리','디자이너','샴푸','시술','기장','변경','취소']
DEFAULTS['네일아트']=['젤네일','원컬러','제거','연장','예약','변경','취소']
OTHER={'네','예','아니요','아니에요','아니오','아니','맞아요','괜찮아요','취소','변경','예약','감사합니다','그만'}


def validated(words):
    return (isinstance(words,list) and 1<=len(words)<=24 and
            all(isinstance(w,str) and re.fullmatch('[가-힣]{1,12}',w) for w in words)
            and len(set(words))==len(words))


class Detector:
    """Keep 200 ms before speech. One 20 ms frame at a time, including quiet tails."""
    def __init__(self):
        import webrtcvad
        self.vad=webrtcvad.Vad(2)
        self.lead=deque(maxlen=10)
        self.pending=[]
        self.voiced=self.quiet=0
        self.buf=bytearray()

    def push(self,data):
        self.buf.extend(data)
        while len(self.buf)>=640:
            frame=bytes(self.buf[:640])
            del self.buf[:640]
            talking=self.vad.is_speech(frame,16000)
            if not self.pending:
                if not talking:
                    self.lead.append(frame)
                    continue
                self.pending.extend(self.lead)
                self.lead.clear()
            self.pending.append(frame)
            self.voiced+=int(talking)
            self.quiet=0 if talking else self.quiet+1
            if self.quiet>=28 or len(self.pending)>=600:
                self.tail_ms=self.quiet*20
                result=(b''.join(self.pending),self.voiced)
                self.pending=[]
                self.voiced=self.quiet=0
                return result


def compact(text):
    return re.sub('[^가-힣a-zA-Z0-9]','',text)


class Lexicon:
    """Keep the full dictionary for exact matches, bound per-decode hotword cost."""
    HINTS=500

    def __init__(self,words):
        self.all=frozenset(words)
        self.prefix={}
        if len(words)<=self.HINTS:
            self.initial=words
        else:
            # Preserve the conversation prompts, then favour short ambiguous words.
            ranked=words[:3]+sorted(words[3:],key=len)
            self.initial=ranked[:self.HINTS]
            for word in ranked:
                self.prefix.setdefault(word[0],[]).append(word)

    def retry(self,a,b):
        if not self.prefix:
            return self.initial
        hints=dict.fromkeys(self.initial[:50])
        for value in (a,b):
            if value:
                hints.update(dict.fromkeys(self.prefix.get(value[0],[])[:200]))
        hints.update(dict.fromkeys(self.initial))
        return list(hints)[:self.HINTS]


def term(text,words):
    value=compact(text)
    for suffix in ('','요','이요','이예요','이에요','입니다'):
        if value.endswith(suffix):
            candidate=value.removesuffix(suffix)
            if candidate in words:
                return candidate
    return None


def recognize(pcm,voiced,words,evidence=None,shop_sector=None):
    lexicon=words if isinstance(words,Lexicon) else Lexicon(words)
    words=lexicon.all
    audio=np.frombuffer(pcm,dtype='<i2')
    peak=int(np.max(np.abs(audio.astype(np.int32))))
    if peak<100 or voiced<4:
        return '', '입력 음량이 너무 작습니다.' if peak<100 else '말소리 구간이 0.08초보다 짧습니다.'
    if peak<6000:
        audio=np.rint(audio.astype(np.float32)*min(8,12000/peak)).astype('<i2')
    short=voiced<=65
    if short:
        audio=np.pad(audio,(1600,1600))
    with quality_stt.LOCK:
        try:
            first=local_stream.Session('',keywords=lexicon.initial).feed(audio.tobytes(),True)
            reason='Zipformer 결과 없음' if not compact(first) else '짧은 발화 교차 확인'
        except Exception:
            first=''
            reason='Zipformer 실행 오류'
        if compact(first) and len(compact(first))>6 and voiced>65:
            return first,'Zipformer'
        try:
            second=quality_stt.transcribe('sensevoice',audio)
        except Exception:
            second=''
            reason+=' · SenseVoice 실행 오류'
        a,b=compact(first),compact(second)
        t1,t2=term(first,words),term(second,words)
        if short and evidence is not None:
            evidence.update(zipformer='' if t1 else first,sensevoice='' if t2 else second)
        # A one-syllable filler must not outrank a complete store question.
        if shop_sector and a in ('','응','음','어','네') and len(b)>=3:
            from quality.s01 import shops as quality_shops
            corrected=re.sub(r'^전기(?=\s*휴무일)','정기',second)
            keys=quality_shops.question_keys(shop_sector,corrected,{})
            if (keys and keys!=['확인']) or quality_fixed.builtin(shop_sector,corrected):
                return corrected,'SenseVoice · 매장 질문 확인'
        if t1 and t1==t2:
            return t1,'Zipformer + SenseVoice · 업종 용어'
        if a==b and a:
            return first,'Zipformer + SenseVoice 일치'
        if (t1 and t2) or (a and b and (t1 or t2) and any(
                s in a+b for s in ('말고','안할','싫','아니','취소','변경','염색약'))):
            return '',f'인식 결과 불일치 · Zipformer “{first}” / SenseVoice “{second}”'
        if short and a not in OTHER and b not in OTHER and (not a or not b or a!=b):
            # Seek independent support at two slower rates, never substitute by spelling alone.
            import soxr
            votes=[t1,t2]
            retry_hints=lexicon.retry(a,b)
            for rate in (18240,20000):
                longer=soxr.resample(audio,16000,rate)
                try:
                    votes.append(term(local_stream.Session('',keywords=retry_hints).feed(longer.tobytes(),True),words))
                except Exception:
                    votes.append(None)
                try:
                    votes.append(term(quality_stt.transcribe('sensevoice',longer),words))
                except Exception:
                    votes.append(None)
                candidates=set(votes)-{None}
                if len(candidates)>1:
                    return '', '재인식한 업종 용어가 서로 다릅니다.'
                if candidates:
                    best=next(iter(candidates))
                    if votes.count(best)>=2:
                        method='Zipformer + SenseVoice' if best in votes[::2] and best in votes[1::2] else (
                            'Zipformer' if best in votes[::2] else 'SenseVoice')
                        return best,reason+' → '+method+' 재인식 · 업종 용어 일치'
    if not a and not b:
        return '',reason+' · 두 모델 모두 유효한 문장 없음'
    if short and max(len(a),len(b))<=1 and not (t1 or t2 or a in OTHER or b in OTHER):
        return '', '짧은 한 음절을 확인할 수 없습니다.'
    if not a:
        return t2 or second,reason+' → SenseVoice'
    if not b:
        return t1 or first,'Zipformer · '+reason
    if t1 or t2 or (len(a)<=3 and len(b)<=3 and a not in OTHER):
        return '',f'인식 결과 불일치 · Zipformer “{first}” / SenseVoice “{second}”'
    return first,'Zipformer · SenseVoice 확인'


class Retry:
    def __init__(self,words):
        self.words=words
        self.count=0

    def prompt(self,text):
        if text:
            self.count=0
            return ''
        self.count+=1
        if self.count==1 or not self.words:
            return RETRY
        if self.count==2:
            if len(self.words)==1:
                return self.words[0]+' 문의인가요?'
            return ', '.join(self.words[:3])+' 중 어떤 내용인가요?'
        return '원하시는 내용을 짧은 문장으로 말씀해 주세요. 예를 들어, '+self.words[0]+' 문의입니다.'


def prepare_recognition():
    with quality_stt.LOCK:
        for load in (local_stream.streaming,local_stream.alternative):
            try:
                load()
            except (ImportError,RuntimeError,OSError,ValueError):
                # Keep the normal single-recognizer fallback available.
                continue


async def conversation(ws,choice):
    sector=choice['sector']
    custom=choice.get('words')
    target=choice['target']
    practice=target=='practice'
    if (custom is not None and not validated(custom)) or choice.get('engine')!='own' or target not in ('practice','dev','local'):
        return await ws.close(1008,'인식 설정을 확인하세요.')
    words=await asyncio.to_thread(quality_terms.recognition_words,DEFAULTS,sector,custom)
    collect=choice.get('collect') is True
    retry=Retry(words)
    lexicon=await asyncio.to_thread(Lexicon,words)
    streaming=choice.get('streaming') is True
    adaptive=choice.get('adaptive') is True
    if streaming and target!='local':
        return await ws.close(1008,'스트리밍 API는 로컬 8030 상담에서 사용하세요.')
    local_llm=practice and choice.get('model') in llm.OPTIONS
    big=choice.get('model') in llm.BIG_OPTIONS
    guided=choice.get('guided') is True and (streaming or local_llm and choice['model'].endswith('_live'))
    by_intent=local_llm and choice['model'].endswith('_live') and choice.get('intent') is True
    shop=choice.get('shop')
    if shop is not None:
        if not by_intent or not isinstance(shop,str) or not re.fullmatch('[0-9a-f]{32}',shop):
            return await ws.close(1008,'매장 설정을 확인하세요.')
        from quality.s01 import shops as quality_shops
        from contextlib import closing
        try:
            with closing(quality_fixed.database()) as db:
                quality_shops.get_shop(db,sector,shop)
        except HTTPException:
            return await ws.close(1008,'매장을 다시 선택하세요.')
    profile=('fast' if choice.get('qwenMode')=='fast' else 'base') if big and by_intent else None
    preparation=None
    stats={}
    guided=guided or by_intent
    adaptive=adaptive or guided
    reply_count=0
    history=[]
    if local_llm:
        if not llm.available(big):
            return await ws.close(1011,'로컬 Qwen 모델이 설치되지 않았습니다.')
        await ws.send_json(dict(phase='음성 인식 준비 중' if by_intent else '로컬 Qwen 준비 중'))
        greeting='안녕하세요. 무엇을 도와드릴까요?'
    elif practice:
        greeting=PRACTICE
    else:
        session=quality_auth.current(ws)[1]
        if session.host!=(quality_auth.DEV if target=='dev' else quality_auth.LOCAL):
            return await ws.close(1008,'로그인 대상과 상담 서버를 맞춰 주세요.')
        def call(path,data):
            if quality_auth.current(ws)[1]!=session:
                raise HTTPException(401)
            return quality_live.call(session,path,data)
        trial=await asyncio.to_thread(call,'start',dict(sector=sector,model=choice['model']))
        greeting=trial['greeting']
    await ws.send_json(dict(ready=True,phase='인사 준비 중'))
    if local_llm:
        # Fixed-only sessions never initialize Qwen. The first unmatched turn loads it lazily.
        prepare=asyncio.to_thread(prepare_recognition) if by_intent else asyncio.to_thread(llm.prepare,sector,big,guided)
        warmup=asyncio.create_task(prepare)
        try:
            await speak(ws,greeting)
            if not warmup.done():
                await ws.send_json(dict(phase='음성 인식 준비 중' if by_intent else 'Qwen3 8B 준비 중 · 첫 실행은 수십 초 걸릴 수 있습니다.' if big else '업종 정보 준비 중'))
            await warmup
        except (ValueError,OSError,RuntimeError,ImportError):
            return await ws.close(1011,'로컬 Qwen 모델과 업종 정보를 확인하세요.')
        finally:
            await asyncio.gather(warmup,return_exceptions=True)
    else:
        await speak(ws,greeting)
    if profile=='fast' and not shop:
        # Keep recognition and fixed responses available while the system prefix loads.
        preparation=asyncio.create_task(asyncio.to_thread(llm.prefill,sector,stats))
        preparation.add_done_callback(lambda job: None if job.cancelled() else job.exception())
    while True:
        detector=Detector()
        await ws.send_json(dict(listening=True,phase='지금 말씀하세요'))
        frames=0
        while True:
            data=await ws.receive_bytes()
            if not 0<len(data)<=8192 or len(data)%2:
                return await ws.close(1008)
            frames+=len(data)
            if frames>=8*32000 and not detector.pending:
                await ws.send_json(dict(diagnostic='말소리가 감지되지 않습니다. 음소거와 입력 장치를 확인하세요.',failures=retry.count,seconds=8))
                frames=0
            result=detector.push(data)
            if result:
                break
        await ws.send_json(dict(listening=False,phase='음성 인식 중'))
        # Drain the final in-flight frames before the next listening window.
        while True:
            event=await ws.receive()
            if event['type']=='websocket.disconnect':
                return
            if event.get('text')=='paused':
                break
        pcm,voiced=result
        began=time.monotonic()
        evidence={}
        if shop:
            heard,detail=await asyncio.to_thread(recognize,pcm,voiced,lexicon,evidence,sector)
        else:
            heard,detail=await asyncio.to_thread(recognize,pcm,voiced,lexicon,evidence)
        timing=dict(vad=detector.tail_ms,stt=round((time.monotonic()-began)*1000),
                    answer=None,retry=not bool(heard))
        if not heard and collect and evidence:
            try:
                if await asyncio.to_thread(quality_terms.record,sector,evidence,lexicon.all):
                    detail+=' · 전문용어 검토 대기'
            except pymysql.MySQLError:
                detail+=' · 검토 후보 저장 실패'
        if profile:
            timing['qwenMode']=profile
        prompt=retry.prompt(heard)
        await ws.send_json(dict(diagnostic=detail,failures=retry.count,seconds=round(len(pcm)/32000,2)))
        if prompt:
            await speak(ws,prompt,timing)
            continue
        await ws.send_json(dict(turns=[dict(role='guest',text=heard)],phase='답변 준비 중'))
        guide=GUIDES[reply_count%len(GUIDES)] if guided else None
        reply_count+=1
        if local_llm:
            try:
                def source(question,context=None):
                    if profile:
                        def measured():
                            start=time.monotonic()
                            if preparation:
                                # Generator runs in the inference worker, outside the event loop.
                                if not preparation.done():
                                    asyncio.run_coroutine_threadsafe(wait_ready(),loop).result()
                                preparation.result()
                            timing['waitMs']=round((time.monotonic()-start)*1000)
                            yield from llm.tokens(sector,[] if shop else history,question,True,guided,
                                                  context if shop else None,profile=profile,stats=stats)
                        async def wait_ready():
                            await asyncio.shield(preparation)
                        loop=asyncio.get_running_loop()
                        return measured()
                    if shop:
                        return llm.tokens(sector,[],question,big,guided,context)
                    return llm.tokens(sector,history,question,big,guided)
                if by_intent:
                    answer=await quality_fixed.reply(ws,sector,heard,timing,source,guide,
                                                     collect=choice.get('collectQuestions') is True,shop=shop)
                else:
                    answer=await generated(ws,source(heard),timing,choice['model'].endswith('_live'),adaptive,guide)
            except (ValueError,RuntimeError,ImportError,OSError):
                return await ws.close(1011,'로컬 답변 생성 또는 음성 합성 실패 · 모델과 메모리를 확인하세요.')
            if profile and timing.get('token') is not None:
                await ws.send_json(dict(detailTiming=dict(stats)))
            history.append((heard,answer))
            continue
        if streaming:
            if quality_auth.current(ws)[1]!=session:
                raise HTTPException(401)
            request=dict(id=trial['id'],text=heard[:300],model=choice['model'],brief=guided)
            try:
                await generated(ws,quality_live.stream_answer(session,request),timing,True,adaptive,guide)
            except (RuntimeError,OSError,ValueError):
                return await ws.close(1011,'스트리밍 응답 중단 · 로그인과 로컬 8030 API를 확인하세요.')
            continue
        if practice:
            answer='인식한 말은 '+heard+'입니다.'
        else:
            began=time.monotonic()
            answer=(await asyncio.to_thread(call,'say',dict(id=trial['id'],text=heard[:300])))['answer']
            timing['answer']=round((time.monotonic()-began)*1000)
        await speak(ws,answer,timing)


async def run(ws,choice):
    try:
        await asyncio.wait_for(conversation(ws,choice),180)
    except WebSocketDisconnect:
        return
    except asyncio.TimeoutError:
        return await ws.close(1000)
    except HTTPException as exc:
        return await ws.close(1011,'테스트 계정 로그인과 권한을 확인하세요.' if exc.status_code in (401,403,404)
                              else '답변 서버 요청 실패 · 연결 또는 호출 한도를 확인하세요.')
    except (RuntimeError,ImportError,quality_direct.VoiceError):
        return await ws.close(1011,'이 PC의 음성 모델과 설치 상태를 확인하세요.')

