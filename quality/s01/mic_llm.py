"""Local-only Qwen3 token generation. No network or persistent conversation logs."""
from functools import lru_cache
from pathlib import Path
import re
import threading
import time

from quality import direct as quality_direct

MODEL=quality_direct.MODEL.parent/'qwen3-0.6b'/'qwen.gguf'
BIG=MODEL.parent.parent/'qwen3-8b'/'qwen.gguf'
SMALL_OPTIONS=('qwen_live','qwen_wait')
BIG_OPTIONS=('qwen8_live','qwen8_wait')
OPTIONS=SMALL_OPTIONS+BIG_OPTIONS
LOCK=threading.Lock()


def available(big=False):
    from importlib.util import find_spec
    return (BIG if big else MODEL).is_file() and find_spec('llama_cpp') is not None


@lru_cache(maxsize=1)
def model(big=False):
    from llama_cpp import Llama
    return Llama(model_path=str(BIG if big else MODEL),n_ctx=2048,n_threads=3,n_threads_batch=4,
                 n_batch=256,verbose=False)


def clean(text):
    return re.sub(r'[<>\x00-\x1f]',' ',text).strip()[:300]


@lru_cache(maxsize=12)
def prefix(sector,brief=False):
    doc=Path(__file__).resolve().parents[2]/'docs/callback/콜하루_업종별_프롬프트.md'
    section=doc.read_text('utf8').partition(f'# 업종 정보: {sector}\n')[2].split('\x60\x60\x60')[0]
    facts='\n'.join(section.splitlines()[:15])
    style=('안내 인사는 이미 재생했습니다. 질문에 나온 시술명이나 주어를 반복하지 마세요. '
           '첫 문장은 핵심 답만 10자 안팎으로 말하세요. 나머지 질문에도 빠짐없이 짧게 답하세요. '
           '가격, 단위, 시간, 요일은 자료대로 정확히 말하고 범위는 부터, 까지로 읽으세요. '
           if brief else '손님의 질문에 답하는 짧은 첫 문장과 추가 안내를 두세 문장으로 말하세요. ')
    system=(f'당신은 {sector}의 전화 상담원 하루입니다. 한국어 존댓말만 사용하세요. {style}'
            '예약 문의는 희망 날짜와 시간을 물어보세요. 예약을 확정하지 마세요. '
            '아래 자료에 없는 사실은 매장 확인이 필요하다고 안내하세요. /no_think\n'+facts)
    return f'<|im_start|>system\n{system}<|im_end|>\n'


def prepare(sector,big=False,brief=False):
    with LOCK:
        llm=model(big)
        # create_completion reuses a matching token prefix on subsequent turns.
        if getattr(llm,'prepared_sector',None)!=(sector,brief):
            llm.reset()
            llm.eval(llm.tokenize(prefix(sector,brief).encode(),special=True))
            llm.prepared_sector=(sector,brief)


def batch_threads(engine,count):
    # llama-cpp-python's context controls prompt batches separately from generation.
    setter=getattr(getattr(engine,'_ctx',None),'set_n_threads',None)
    if setter:
        setter(3,count)


def prefill(sector,stats):
    with LOCK:
        start=time.monotonic()
        engine=model(True)
        stats['loadMs']=round((time.monotonic()-start)*1000)
        start=time.monotonic()
        batch_threads(engine,6)
        try:
            ids=engine.tokenize(prefix(sector,True).encode(),special=True)
            # Keep only the matching system prefix. Never reuse a previous caller's turns.
            matched=engine.longest_token_prefix(engine._input_ids,ids)
            engine.n_tokens=matched
            if matched<len(ids):
                engine.eval(ids[matched:])
            engine.prepared_sector=(sector,True)
            stats['prefixMs']=round((time.monotonic()-start)*1000)
            stats['cachedTokens']=matched
        finally:
            batch_threads(engine,4)


def tokens(sector,history,heard,big=False,brief=False,context=None,*,profile=None,stats=None):
    if context is None:
        prompt=prefix(sector,brief)
    else:
        facts='\n'.join(clean(x) for x in context)
        prompt=(f'<|im_start|>system\n당신은 {sector} 전화 상담원입니다. 존댓말로 짧게 답하세요. '
                '매장 정보는 아래 자료만 사용하세요. 오늘 영업 여부나 예약을 확정하지 마세요. '
                '자료에 없으면 매장 확인이 필요하다고 답하세요. /no_think\n'+facts+'<|im_end|>\n')
    for question,answer in history[-2:]:
        prompt+=f'<|im_start|>user\n{clean(question)[:120]}<|im_end|>\n<|im_start|>assistant\n{clean(answer)[:160]}<|im_end|>\n'
    prompt+=f'<|im_start|>user\n{clean(heard)}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
    with LOCK:
        start=time.monotonic()
        llm=model(big)
        if stats is not None:
            stats.setdefault('loadMs',round((time.monotonic()-start)*1000))
        if profile=='fast':
            batch_threads(llm,6)
        try:
            yield from complete(llm,prompt)
        finally:
            if profile=='fast':
                batch_threads(llm,4)


def complete(llm,prompt):
    for event in llm.create_completion(prompt,temperature=0,max_tokens=120,stream=True,
                                           stop=['<|im_end|>','<|im_start|>','<think>']):
        token=event['choices'][0]['text']
        if token:
            yield re.sub(r'[*#\x60]','',token)
