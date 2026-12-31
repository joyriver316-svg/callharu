"""Offline timing smoke test for S01. No account, DB or microphone."""
from itertools import product
from statistics import median
from time import perf_counter
import random
import verify_short_speech as speech


def extras():
    names='여성 남성 학생 어린이 성인 청소년 중년 주니어 시니어 키즈'.split()
    styles='단발 장발 긴머리 짧은머리 곱슬 웨이브 뿌리 매직 레이어드 숏'.split()
    types='볼륨 다운 부분 전체 앞머리 옆머리 셋팅 디자인 프리미엄 기본'.split()
    services='염색 커트 펌 클리닉 샴푸 드라이 케어 코팅 탈색 트리트먼트'.split()
    words=[''.join(parts) for parts in product(names,styles,types,services)]
    random.Random(42).shuffle(words)
    return words


if __name__=='__main__':
    samples=speech.samples()
    words=extras()
    speech.recognize(samples['염색'])
    for size in (24,500,2000,10000):
        speech.WORDS=speech.asr.DEFAULTS['미용실']+words[:size]
        all_words=speech.WORDS
        if hasattr(speech.asr,'Lexicon'):
            speech.WORDS=speech.asr.Lexicon(all_words)
            hints=speech.WORDS.initial
        else:
            hints=all_words
        starts=[]
        for _ in range(5):
            before=perf_counter()
            session=speech.asr.local_stream.Session('',keywords=hints)
            starts.append((perf_counter()-before)*1000)
        times=[]
        correct=0
        for gain in (1,.12,1):
            for word,wave in samples.items():
                before=perf_counter()
                heard,why=speech.recognize(wave*gain)
                times.append((perf_counter()-before)*1000)
                correct+=heard==word
                if heard!=word:print(word,heard,why)
        print(size,len(hints),correct,'/9',round(median(starts),2),'ms setup',round(median(times),1),'ms total median',round(max(times),1),'ms max',flush=True)
    # Paired inputs, preloaded local models, no cloud calls or microphone.
    lexicons={}
    for size in (24,10000):
        words_now=speech.asr.DEFAULTS['미용실']+words[:size]
        before=perf_counter()
        lexicons[size]=speech.asr.Lexicon(words_now)
        print('index ms',size,round((perf_counter()-before)*1000,2))
    records={size:[] for size in lexicons}
    for repeat in range(4):
        for i,(word,wave) in enumerate(samples.items()):
            for size in ((24,10000) if repeat%2 else (10000,24)):
                speech.WORDS=lexicons[size]
                speech.np.random.seed(2026+repeat*3+i)
                start=perf_counter()
                heard,reason=speech.recognize(wave)
                middle=perf_counter()
                speech.asr.quality_direct.synthesize('own','인식한 말은 '+heard+'입니다.')
                end=perf_counter()
                records[size].append((heard==word,'재인식' in reason,
                    round(1000*(middle-start)),round(1000*(end-middle)),round(1000*(end-start))))
    for size,rows in records.items():
        print(size,'correct',sum(r[0] for r in rows),'/',len(rows),'retries',sum(r[1] for r in rows))
        for label,subset in [('all',rows),('first',[r for r in rows if not r[1]]),('retry',[r for r in rows if r[1]])]:
            if subset:
                print(label,'ASR, TTS, total ms (median, max)',[(median(col),max(col)) for col in list(zip(*subset))[2:]])
